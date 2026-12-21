import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.agentic_ai.rag.chunking import split_text
from app.agentic_ai.rag import PolicyRetriever, RetrievedPolicy
from app.agentic_ai.schemas import (
    Classification,
    ComplaintResult,
    ResolutionDraft,
    ResolutionEvaluation,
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


class FakePolicyCollection:
    def __init__(self):
        self.records = {}

    def get(self, include):
        return {"ids": list(self.records)}

    def count(self):
        return len(self.records)

    def delete(self, ids):
        for item_id in ids:
            self.records.pop(item_id, None)

    def upsert(self, ids, documents, embeddings, metadatas):
        for item_id, document, embedding, metadata in zip(ids, documents, embeddings, metadatas):
            self.records[item_id] = {
                "document": document,
                "embedding": embedding,
                "metadata": metadata,
            }

    def query(self, query_embeddings, n_results, include):
        query = query_embeddings[0]
        ranked = sorted(
            self.records.values(),
            key=lambda item: 1 - sum(
                left * right for left, right in zip(query, item["embedding"])
            ),
        )[:n_results]
        return {
            "documents": [[item["document"] for item in ranked]],
            "metadatas": [[item["metadata"] for item in ranked]],
            "distances": [[
                1 - sum(left * right for left, right in zip(query, item["embedding"]))
                for item in ranked
            ]],
        }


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
            collection = FakePolicyCollection()
            retriever._get_collection = lambda: collection
            retriever._encoder = FakeEncoder()
            reopened = None
            try:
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
                reopened._get_collection = lambda: collection
                reopened._encoder = FakeEncoder()
                self.assertEqual(reopened.retrieve("shipping tracking"), matches)
            finally:
                if reopened is not None and reopened._client is not None:
                    reopened._client.close()
                if retriever._client is not None:
                    retriever._client.close()

    def test_policy_versions_and_effective_dates_control_retrieval(self):
        class FakeVectors:
            def __init__(self, values):
                self.values = values

            def tolist(self):
                return self.values

        class FakeEncoder:
            def encode(self, texts, normalize_embeddings):
                return FakeVectors([[1.0, 0.0] for _ in texts])

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            policies = root / "policies"
            policies.mkdir()
            for name in ("active.txt", "future.txt", "expired.txt", "draft.txt"):
                (policies / name).write_text(f"Policy guidance for {name}.", encoding="utf-8")
            (policies / "policy_metadata.json").write_text(json.dumps({
                "documents": {
                    "active.txt": {
                        "version": "2.1",
                        "approval_status": "approved",
                        "effective_from": "2000-01-01",
                    },
                    "future.txt": {"effective_from": "2999-01-01"},
                    "expired.txt": {"effective_until": "2000-01-01"},
                    "draft.txt": {"approval_status": "draft"},
                }
            }), encoding="utf-8")

            retriever = PolicyRetriever(
                knowledge_base=policies,
                persist_directory=root / "chroma",
            )
            collection = FakePolicyCollection()
            retriever._get_collection = lambda: collection
            retriever._encoder = FakeEncoder()

            results = retriever.retrieve("policy guidance")

        self.assertEqual([item.document_name for item in results], ["active.txt"])
        self.assertEqual(results[0].version, "2.1")
        self.assertEqual(results[0].approval_status, "approved")
        self.assertEqual(results[0].effective_from, "2000-01-01")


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
        self.assertTrue(_claims_unconfirmed_action("Your cancellation was processed."))
        self.assertTrue(_claims_unconfirmed_action("The address change has been completed."))
        self.assertFalse(_claims_unconfirmed_action("You may be eligible for a refund."))


class WorkflowSafetyTests(unittest.TestCase):
    def test_missing_policy_does_not_generate_a_policy_answer(self):
        class FakeLLM:
            async def generate(self, response_model, prompt):
                if response_model is not Classification:
                    raise AssertionError("Generation must be skipped when no policy is found.")
                return Classification(
                    intent="product warranty",
                    category="product_information",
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
                    "message": "What is the warranty?",
                }
            )
        )["result"]
        self.assertFalse(result.resolved)
        self.assertTrue(result.needs_escalation)
        self.assertTrue(result.needs_ticket)
        self.assertEqual(result.sources, [])
        self.assertEqual(
            [step.step for step in result.agent_activity],
            ["understanding", "order_check", "policy_search", "response_review", "next_step"],
        )
        self.assertEqual(result.agent_activity[2].status, "not_found")

    def test_order_request_without_identifier_asks_before_recommending_a_ticket(self):
        model_calls = []
        lookup_calls = []
        retrieval_calls = []

        class FakeLLM:
            async def generate(self, response_model, prompt):
                model_calls.append(response_model)
                return Classification(
                    intent="delivery status",
                    category="shipping",
                    sentiment="neutral",
                    priority="low",
                    confidence=0.9,
                )

        class EmptyRetriever:
            def retrieve(self, query):
                retrieval_calls.append(query)
                return []

        def lookup(customer_id, order_id):
            lookup_calls.append((customer_id, order_id))
            return None

        result = asyncio.run(
            build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "Where is my order?",
                    "order_lookup": lookup,
                }
            )
        )["result"]

        self.assertEqual(model_calls, [Classification])
        self.assertEqual(lookup_calls, [])
        self.assertEqual(retrieval_calls, [])
        self.assertEqual(result.order_lookup_status, "identifier_required")
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.clarification_question, result.reply)
        self.assertFalse(result.needs_ticket)
        self.assertFalse(result.needs_escalation)
        self.assertEqual(
            next(step for step in result.agent_activity if step.step == "order_check").status,
            "needs_customer",
        )
        self.assertEqual(result.agent_activity[2].status, "not_needed")
        self.assertEqual(
            result.agent_activity[-1].status,
            "needs_customer",
        )

    def test_slow_order_lookup_is_bounded_and_reported_unavailable(self):
        class FakeLLM:
            async def generate(self, response_model, prompt):
                return Classification(
                    intent="delivery status",
                    category="shipping",
                    sentiment="neutral",
                    priority="low",
                    confidence=0.9,
                )

        class EmptyRetriever:
            def retrieve(self, query):
                return []

        def slow_lookup(customer_id, order_id):
            time.sleep(0.03)
            return {"order_id": order_id, "status": "delivered"}

        with patch("app.agentic_ai.workflow._ORDER_LOOKUP_TIMEOUT_SECONDS", 0.001):
            result = asyncio.run(
                build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                    {
                        "customer_id": "customer-1",
                        "conversation_id": "conversation-1",
                        "message": "Where is order TEST-123?",
                        "order_lookup": slow_lookup,
                    }
                )
            )["result"]

        self.assertEqual(result.order_lookup_status, "unavailable")
        self.assertTrue(result.needs_escalation)
        self.assertEqual(
            next(step for step in result.agent_activity if step.step == "order_check").status,
            "unavailable",
        )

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
                    "message": "Please refund order TEST-123.",
                }
            )
        )["result"]
        self.assertFalse(result.resolved)
        self.assertTrue(result.needs_escalation)
        self.assertNotIn("issued", result.reply)

    def test_follow_up_uses_history_and_only_allowlisted_order_facts(self):
        prompts = {}
        lookup_calls = []

        class FakeLLM:
            async def generate(self, response_model, prompt):
                prompts[response_model.__name__] = prompt
                if response_model is Classification:
                    return Classification(
                        intent="delivery status",
                        category="shipping",
                        sentiment="neutral",
                        priority="low",
                        confidence=0.95,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply="Order TEST-123 is in transit.",
                        resolved=True,
                        requires_human=False,
                    )
                if response_model is ResolutionEvaluation:
                    return ResolutionEvaluation(
                        approved=True,
                        policy_supported=True,
                        requires_human=False,
                        confidence=0.9,
                    )
                raise AssertionError(f"Unexpected response schema: {response_model}")

        class RelevantRetriever:
            def retrieve(self, query):
                return [
                    RetrievedPolicy(
                        content="Check verified tracking records.",
                        document_name="delivery.txt",
                        category="shipping",
                        chunk_number=0,
                        relevance=0.9,
                        version="policy-2",
                        approval_status="approved",
                        effective_from="2025-01-01",
                    )
                ]

        def lookup(customer_id, order_id):
            lookup_calls.append((customer_id, order_id))
            return {
                "order_id": order_id,
                "status": "in transit",
                "tracking_number": "TRACK-123",
                "customer_id": "must-not-reach-the-model",
            }

        result = asyncio.run(
            build_workflow(FakeLLM(), RelevantRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "TEST-123",
                    "history": [
                        {"sender": "customer", "message": "Can you check my delivery?"},
                        {"sender": "assistant", "message": "What is your order number?"},
                    ],
                    "order_lookup": lookup,
                }
            )
        )["result"]

        self.assertEqual(lookup_calls, [("customer-1", "TEST-123")])
        self.assertIn("assistant: What is your order number?", prompts["ResolutionDraft"])
        self.assertIn("'status': 'in transit'", prompts["ResolutionDraft"])
        self.assertNotIn("must-not-reach-the-model", prompts["ResolutionDraft"])
        self.assertEqual(result.order_lookup_status, "verified")
        self.assertEqual(result.sources[0].version, "policy-2")
        self.assertEqual(
            next(step for step in result.agent_activity if step.step == "order_check").status,
            "completed",
        )
        self.assertEqual(result.agent_activity[-1].status, "completed")
