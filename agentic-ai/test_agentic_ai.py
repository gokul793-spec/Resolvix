import asyncio
import tempfile
import unittest
from pathlib import Path

from app.agentic_ai.rag.chunking import split_text
from app.agentic_ai.rag import PolicyRetriever, RetrievedPolicy
from app.agentic_ai.schemas import (
    Classification,
    ComplaintResult,
    ResolutionDraft,
    SourceInfo,
)
from app.agentic_ai.workflow import _claims_unconfirmed_action
from app.agentic_ai.workflow import build_workflow


class ChunkingTests(unittest.TestCase):
    def test_chunks_overlap_and_preserve_all_content(self):
        text = "First sentence. " + ("policy details " * 30) + "Final sentence."
        chunks = split_text(text, max_chars=90, overlap=20)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 90 for chunk in chunks))
        self.assertTrue(all(chunks[index][-10:] in chunks[index + 1] for index in range(len(chunks) - 1)))

    def test_rejects_invalid_overlap(self):
        with self.assertRaises(ValueError):
            split_text("policy", max_chars=10, overlap=10)


class PolicyRetrievalTests(unittest.TestCase):
    def test_persistent_index_returns_metadata_and_filters_irrelevant_results(self):
        class FakeVectors:
            def __init__(self, values):
                self.values = values

            def tolist(self):
                return self.values

        class FakeEncoder:
            def encode(self, texts, normalize_embeddings):
                return FakeVectors(
                    [
                        [1.0, 0.0]
                        if "shipping" in text.lower()
                        else [0.0, 1.0]
                        for text in texts
                    ]
                )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            policies = root / "policies"
            policies.mkdir()
            (policies / "shipping.txt").write_text(
                "Shipping carrier tracking information.", encoding="utf-8"
            )
            index_path = root / "chroma"

            retriever = PolicyRetriever(
                knowledge_base=policies,
                persist_directory=index_path,
                max_distance=0.2,
            )
            retriever._encoder = FakeEncoder()
            matches = retriever.retrieve("shipping status")
            irrelevant = retriever.retrieve("refund eligibility")

            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].document_name, "shipping.txt")
            self.assertEqual(matches[0].category, "shipping")
            self.assertEqual(matches[0].chunk_number, 0)
            self.assertEqual(irrelevant, [])

            reopened = PolicyRetriever(
                knowledge_base=policies,
                persist_directory=index_path,
                max_distance=0.2,
            )
            reopened._encoder = FakeEncoder()
            self.assertEqual(reopened.retrieve("shipping tracking"), matches)


class ResultSchemaTests(unittest.TestCase):
    def test_validates_structured_complaint_result(self):
        result = ComplaintResult(
            reply="A support specialist can review this.",
            intent="order issue",
            category="orders",
            sentiment="negative",
            priority="high",
            confidence=0.8,
            resolved=False,
            needs_ticket=True,
            needs_escalation=True,
            sources=[
                SourceInfo(
                    document_name="orders.txt",
                    category="general",
                    chunk_number=0,
                    relevance=0.9,
                )
            ],
        )
        self.assertEqual(result.sources[0].document_name, "orders.txt")

    def test_unconfirmed_refund_and_replacement_claims_are_blocked(self):
        self.assertTrue(_claims_unconfirmed_action("Your refund has been issued."))
        self.assertTrue(_claims_unconfirmed_action("We shipped your replacement."))
        self.assertFalse(_claims_unconfirmed_action("You may be eligible for a refund."))


class WorkflowSafetyTests(unittest.TestCase):
    def test_missing_policy_does_not_generate_a_policy_answer(self):
        class FakeLLM:
            async def generate(self, response_model, prompt):
                if response_model is not Classification:
                    raise AssertionError("Generation must be skipped when no policy is found.")
                return Classification(
                    intent="order question",
                    category="orders",
                    sentiment="neutral",
                    priority="medium",
                    confidence=0.9,
                )

        class EmptyRetriever:
            def retrieve(self, query):
                return []

        result = asyncio.run(
            build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "Where is my order?",
                }
            )
        )["result"]
        self.assertFalse(result.resolved)
        self.assertTrue(result.needs_escalation)
        self.assertTrue(result.needs_ticket)
        self.assertEqual(result.sources, [])

    def test_unconfirmed_refund_claim_is_replaced_with_safe_reply(self):
        class FakeLLM:
            async def generate(self, response_model, prompt):
                if response_model is Classification:
                    return Classification(
                        intent="refund request",
                        category="returns",
                        sentiment="negative",
                        priority="medium",
                        confidence=0.9,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply="Your refund has been issued.",
                        resolved=True,
                        requires_human=False,
                    )
                raise AssertionError("Evaluation must reject the action claim first.")

        class PolicyRetriever:
            def retrieve(self, query):
                return [
                    RetrievedPolicy(
                        content="Customers can request a refund.",
                        document_name="returns.txt",
                        category="general",
                        chunk_number=0,
                        relevance=0.9,
                    )
                ]

        result = asyncio.run(
            build_workflow(FakeLLM(), PolicyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "Please refund my order.",
                }
            )
        )["result"]
        self.assertFalse(result.resolved)
        self.assertTrue(result.needs_escalation)
        self.assertNotIn("issued", result.reply)
