import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.agentic_ai.rag.chunking import split_text
from app.agentic_ai.rag import PolicyRetriever, RetrievedPolicy
from app.agentic_ai.llm import GeminiService
from app.agentic_ai.schemas import (
    Classification,
    ComplaintResult,
    ResolutionDraft,
    ResolutionEvaluation,
    SourceInfo,
)
from app.agentic_ai.workflow import (
    _claims_unconfirmed_action,
    _extract_order_id,
    _extract_ticket_id,
    build_workflow,
)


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

    def query(self, query_embeddings, n_results, include, where=None):
        query = query_embeddings[0]
        records = list(self.records.values())
        if where:
            records = [
                item
                for item in records
                if all(item["metadata"].get(key) == value for key, value in where.items())
            ]
        ranked = sorted(
            records,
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
    def test_shop_sphere_demo_policy_categories_load(self):
        chunks = PolicyRetriever()._load_chunks()
        expected_categories = {
            "orders/order-changes.txt": "orders",
            "payments/payment-and-promotions.txt": "payments",
            "returns/returns-and-refunds.txt": "returns",
            "returns/damaged-missing-items.txt": "returns",
            "shipping/delivery-and-tracking.txt": "shipping",
        }
        documents = {}
        for _, category, chunk_text, relative_name, _, metadata in chunks:
            if relative_name not in expected_categories:
                continue
            if relative_name not in documents:
                documents[relative_name] = [category, metadata["approval_status"], []]
            documents[relative_name][2].append(chunk_text)

        self.assertEqual(
            {name: values[0] for name, values in documents.items()},
            expected_categories,
        )
        for name, (_, approval_status, document_chunks) in documents.items():
            self.assertEqual(approval_status, "approved", name)
            self.assertIn(
                "FICTIONAL SHOPSPHERE HACKATHON DEMO POLICY",
                " ".join(document_chunks),
                name,
            )

    def test_demo_queries_retrieve_the_matching_policy_rules(self):
        class FakeVectors:
            def __init__(self, values):
                self.values = values

            def tolist(self):
                return self.values

        class FakeEncoder:
            terms_by_dimension = (
                ("cancel", "cancellation", "packed", "address change", "dispatch"),
                ("return", "refund", "unused", "7 days", "7-day"),
                ("payment", "duplicate", "charged twice", "money deducted", "cvv"),
                ("damaged", "incorrect item", "missing item", "48 hours"),
                ("tracking", "delayed", "estimated delivery", "where is my order"),
            )

            def encode(self, texts, normalize_embeddings):
                vectors = []
                for text in texts:
                    lowered = text.lower()
                    vector = [
                        float(any(term in lowered for term in terms))
                        for terms in self.terms_by_dimension
                    ]
                    magnitude = sum(value * value for value in vector) ** 0.5
                    vectors.append(
                        [value / magnitude for value in vector]
                        if magnitude
                        else [0.0] * len(vector)
                    )
                return FakeVectors(vectors)

        cases = (
            (
                "cancel my order before it is packed",
                "orders",
                "orders/order-changes.txt",
                "before an order is packed",
            ),
            (
                "refund for an eligible unused return within 7 days",
                "returns",
                "returns/returns-and-refunds.txt",
                "within 7 days",
            ),
            (
                "duplicate payment charge money deducted twice",
                "payments",
                "payments/payment-and-promotions.txt",
                "duplicate charges",
            ),
            (
                "item arrived damaged within 48 hours",
                "returns",
                "returns/damaged-missing-items.txt",
                "within 48 hours",
            ),
            (
                "where is my order delayed tracking estimated delivery",
                "shipping",
                "shipping/delivery-and-tracking.txt",
                "estimated delivery",
            ),
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            retriever = PolicyRetriever(
                persist_directory=Path(temporary_directory) / "chroma",
                max_distance=0.55,
            )
            collection = FakePolicyCollection()
            retriever._get_collection = lambda: collection
            retriever._encoder = FakeEncoder()

            for query, category, expected_document, expected_rule in cases:
                with self.subTest(query=query):
                    results = retriever.retrieve(query, limit=10, category=category)
                    matching_results = [
                        result
                        for result in results
                        if result.document_name == Path(expected_document).name
                    ]
                    self.assertTrue(matching_results, [result.document_name for result in results])
                    self.assertIn(
                        expected_rule,
                        " ".join(result.content for result in matching_results).lower(),
                    )
                    self.assertTrue(
                        all(result.category == category for result in results)
                    )

    def test_changed_policy_file_is_reindexed(self):
        class FakeVectors:
            def tolist(self):
                return [[1.0, 0.0]]

        class FakeEncoder:
            def encode(self, texts, normalize_embeddings):
                return FakeVectors()

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            policies = root / "policies"
            policies.mkdir()
            policy_path = policies / "shipping.txt"
            policy_path.write_text("Original tracking guidance.", encoding="utf-8")

            collection = FakePolicyCollection()
            retriever = PolicyRetriever(
                knowledge_base=policies,
                persist_directory=root / "chroma",
            )
            retriever._get_collection = lambda: collection
            retriever._encoder = FakeEncoder()

            retriever.retrieve("tracking")
            self.assertIn(
                "Original tracking guidance.",
                [record["document"] for record in collection.records.values()],
            )

            policy_path.write_text(
                "Revised tracking guidance with the current carrier status and "
                "estimated delivery details.",
                encoding="utf-8",
            )
            retriever.retrieve("tracking")

            indexed_documents = [
                record["document"] for record in collection.records.values()
            ]
            self.assertIn(
                "Revised tracking guidance with the current carrier status and "
                "estimated delivery details.",
                indexed_documents,
            )
            self.assertNotIn("Original tracking guidance.", indexed_documents)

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

    def test_category_filter_returns_only_matching_policy_documents(self):
        class FakeVectors:
            def tolist(self):
                return [[1.0, 0.0] for _ in range(2)]

        class FakeEncoder:
            def encode(self, texts, normalize_embeddings):
                return FakeVectors()

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            policies = root / "policies"
            for category in ("returns", "shipping"):
                category_path = policies / category
                category_path.mkdir(parents=True)
                (category_path / f"{category}.txt").write_text(
                    f"{category} policy content.", encoding="utf-8"
                )

            retriever = PolicyRetriever(
                knowledge_base=policies,
                persist_directory=root / "chroma",
            )
            collection = FakePolicyCollection()
            retriever._get_collection = lambda: collection
            retriever._encoder = FakeEncoder()

            results = retriever.retrieve("return timeframe", category="returns")

        self.assertEqual([item.category for item in results], ["returns"])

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

    def test_gemini_temperature_is_validated_before_request(self):
        service = GeminiService.__new__(GeminiService)

        with self.assertRaises(ValueError):
            asyncio.run(
                service.generate(
                    ResolutionDraft,
                    "test prompt",
                    temperature=2.1,
                )
            )

    def test_unconfirmed_refund_and_replacement_claims_are_blocked(self):
        self.assertTrue(_claims_unconfirmed_action("Your refund has been issued."))
        self.assertTrue(_claims_unconfirmed_action("We shipped your replacement."))
        self.assertTrue(_claims_unconfirmed_action("Your cancellation was processed."))
        self.assertTrue(_claims_unconfirmed_action("The address change has been completed."))
        self.assertFalse(_claims_unconfirmed_action("You may be eligible for a refund."))
        self.assertFalse(_claims_unconfirmed_action("Your refund has not yet been issued."))


class WorkflowSafetyTests(unittest.TestCase):
    def test_numeric_order_follow_up_and_ticket_status_are_not_mistaken_for_ids(self):
        order_id = _extract_order_id({
            "message": "12345",
            "history": [{
                "sender": "assistant",
                "message": "What is your order number?",
            }],
        })
        ticket_id = _extract_ticket_id({
            "message": "Can you check my ticket status?",
            "history": [],
        })

        self.assertEqual(order_id, "12345")
        self.assertIsNone(ticket_id)

    def test_short_yes_and_no_answers_continue_the_previous_issue(self):
        question = "Have you tried restarting your router?"
        test_case = self
        for answer in ("yes", "no"):
            with self.subTest(answer=answer):
                prompts = {}

                class FakeLLM:
                    async def generate(self, response_model, prompt, **kwargs):
                        prompts[response_model.__name__] = prompt
                        if response_model is Classification:
                            test_case.assertIn(
                                f"<message>\n{answer}\n</message>",
                                prompt,
                            )
                            test_case.assertIn(f"assistant: {question}", prompt)
                            test_case.assertIn("Interpret short replies", prompt)
                            return Classification(
                                intent="router connection issue",
                                category="general_support",
                                issue_type="other",
                                order_lookup_required=False,
                                ticket_status_requested=False,
                                sentiment="neutral",
                                priority="medium",
                                confidence=0.9,
                            )
                        if response_model is ResolutionDraft:
                            return ResolutionDraft(
                                reply="What lights are showing on the router now?",
                                resolved=False,
                                requires_human=False,
                                clarification_needed=True,
                                clarification_question=(
                                    "What lights are showing on the router now?"
                                ),
                            )
                        raise AssertionError(
                            "A safe clarification should not need policy evaluation."
                        )

                class EmptyRetriever:
                    def retrieve(self, query, category=None):
                        return []

                result = asyncio.run(
                    build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                        {
                            "customer_id": "customer-1",
                            "conversation_id": "conversation-1",
                            "message": answer,
                            "history": [
                                {
                                    "sender": "customer",
                                    "message": "My router has no internet connection.",
                                },
                                {"sender": "assistant", "message": question},
                            ],
                        }
                    )
                )["result"]

                self.assertEqual(result.issue_type, "other")
                self.assertTrue(result.clarification_needed)
                self.assertFalse(result.needs_ticket)
                self.assertFalse(result.needs_escalation)

    def test_explicit_human_request_escalates(self):
        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="speak to a person",
                        category="support",
                        issue_type="human_support",
                        order_lookup_required=False,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="medium",
                        confidence=0.95,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply="I can connect you with a support representative.",
                        resolved=False,
                        requires_human=False,
                    )
                raise AssertionError(
                    "A safe escalation response should not need claim evaluation."
                )

        class EmptyRetriever:
            def retrieve(self, query, category=None):
                return []

        result = asyncio.run(
            build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "I want to speak to a human agent.",
                }
            )
        )["result"]

        self.assertTrue(result.needs_escalation)
        self.assertTrue(result.needs_ticket)
        self.assertIn("Human review requested", result.escalation_reasons)

    def test_safe_reply_without_policy_evidence_does_not_escalate(self):
        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="product warranty",
                        category="product_information",
                        issue_type="warranty",
                        order_lookup_required=False,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="medium",
                        confidence=0.9,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply=(
                            "I don't have verified warranty terms, but you can check "
                            "the product label for its model and coverage dates."
                        ),
                        resolved=False,
                        requires_human=False,
                    )
                raise AssertionError(
                    "Safe troubleshooting should not require policy evaluation."
                )

        class EmptyRetriever:
            def retrieve(self, query, category=None):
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
        self.assertFalse(result.needs_escalation)
        self.assertFalse(result.needs_ticket)
        self.assertIn("product label", result.reply)
        self.assertFalse(result.resolved)
        self.assertEqual(result.sources, [])
        self.assertEqual(
            [step.step for step in result.agent_activity],
            ["understanding", "order_check", "policy_search", "response_review", "next_step"],
        )
        self.assertEqual(result.agent_activity[2].status, "not_found")

    def test_unsupported_return_window_claim_is_rejected_without_approved_policy(self):
        unsafe_reply = "You can return the item within 30 days."

        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="return eligibility",
                        category="returns",
                        issue_type="returns_exchange",
                        order_lookup_required=False,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="medium",
                        confidence=0.9,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply=unsafe_reply,
                        resolved=True,
                        requires_human=False,
                    )
                raise AssertionError(
                    "Unsupported policy claims should be rejected before evaluation."
                )

        class EmptyRetriever:
            def retrieve(self, query, category=None):
                return []

        result = asyncio.run(
            build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "Can I return this?",
                }
            )
        )["result"]

        self.assertNotEqual(result.reply, unsafe_reply)
        self.assertFalse(result.resolved)
        self.assertTrue(result.needs_escalation)
        self.assertTrue(result.needs_ticket)

    def test_general_return_policy_question_uses_rag_without_order_lookup(self):
        retrieval_calls = []
        retrieval_categories = []
        resolution_prompts = []
        lookup_calls = []

        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="return policy",
                        category="returns",
                        issue_type="general_policy",
                        order_lookup_required=False,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="low",
                        confidence=0.9,
                        missing_information=["order number"],
                    )
                if response_model is ResolutionDraft:
                    resolution_prompts.append(prompt)
                    return ResolutionDraft(
                        reply=(
                            "The available guidance does not confirm ShopSphere's "
                            "return window. I won't guess at the timeframe."
                        ),
                        resolved=False,
                        requires_human=False,
                    )
                if response_model is ResolutionEvaluation:
                    raise AssertionError(
                        "A non-policy clarification should not need policy evaluation."
                    )
                raise AssertionError(f"Unexpected response schema: {response_model}")

        class ReturnPolicyRetriever:
            def retrieve(self, query, category=None):
                retrieval_calls.append(query)
                retrieval_categories.append(category)
                return [
                    RetrievedPolicy(
                        content="No universal return window is configured.",
                        document_name="returns-and-refunds.txt",
                        category="returns",
                        chunk_number=0,
                        relevance=0.9,
                    )
                ]

        def lookup(customer_id, order_id):
            lookup_calls.append((customer_id, order_id))
            return None

        result = asyncio.run(
            build_workflow(FakeLLM(), ReturnPolicyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "tell me in general",
                    "history": [
                        {
                            "sender": "customer",
                            "message": "According to your policy, how many days can I return the product I bought?",
                        },
                        {
                            "sender": "assistant",
                            "message": "What is the order number from your confirmation email?",
                        },
                    ],
                    "order_lookup": lookup,
                }
            )
        )["result"]

        self.assertEqual(lookup_calls, [])
        self.assertEqual(len(retrieval_calls), 1)
        self.assertEqual(retrieval_categories, ["returns"])
        self.assertFalse(result.clarification_needed)
        self.assertEqual(result.order_lookup_status, "not_requested")
        self.assertEqual(result.sources[0].document_name, "returns-and-refunds.txt")
        self.assertIn("No universal return window is configured.", resolution_prompts[0])
        self.assertFalse(result.needs_ticket)
        self.assertFalse(result.needs_escalation)
        self.assertIn("I won't guess", result.reply)

    def test_payment_without_order_follows_context_and_asks_one_next_question(self):
        order_lookup_calls = []
        retrieval_calls = []
        resolution_prompts = []

        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    self.assertion = prompt
                    return Classification(
                        intent="payment deducted without order",
                        category="payments",
                        issue_type="payment_failure",
                        order_lookup_required=False,
                        ticket_status_requested=False,
                        sentiment="negative",
                        priority="medium",
                        confidence=0.92,
                        issue_summary="Your payment was deducted but no order was created.",
                        missing_information=["approximate payment time"],
                    )
                if response_model is ResolutionDraft:
                    resolution_prompts.append(prompt)
                    return ResolutionDraft(
                        reply="About what time was the payment made?",
                        resolved=False,
                        requires_human=False,
                        clarification_needed=True,
                        clarification_question="About what time was the payment made?",
                    )
                return ResolutionEvaluation(
                    approved=True,
                    policy_supported=True,
                    requires_human=False,
                    confidence=0.9,
                )

        class PaymentRetriever:
            def retrieve(self, query, category=None):
                retrieval_calls.append((query, category))
                return [
                    RetrievedPolicy(
                        content="Review the transaction details before confirming an outcome.",
                        document_name="payment-and-promotions.txt",
                        category="payments",
                        chunk_number=0,
                        relevance=0.9,
                    )
                ]

        def order_lookup(customer_id, order_id):
            order_lookup_calls.append((customer_id, order_id))
            return None

        result = asyncio.run(
            build_workflow(FakeLLM(), PaymentRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "No, I didn't receive an email or text.",
                    "history": [
                        {
                            "sender": "customer",
                            "message": "Money was deducted but my order didn't go through.",
                        },
                        {
                            "sender": "assistant",
                            "message": "Did you receive an order confirmation email or SMS?",
                        },
                    ],
                    "order_lookup": order_lookup,
                }
            )
        )["result"]

        self.assertEqual(order_lookup_calls, [])
        self.assertEqual(len(retrieval_calls), 1)
        self.assertEqual(retrieval_calls[0][1], "payments")
        self.assertEqual(result.issue_type, "payment_failure")
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.reply, "About what time was the payment made?")
        self.assertIn("No, I didn't receive an email or text.", resolution_prompts[0])
        self.assertIn("Do not ask for an", resolution_prompts[0])

    def test_ticket_status_uses_owned_ticket_id_from_recent_history(self):
        lookup_calls = []
        resolution_prompts = []

        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="ticket status",
                        category="support",
                        issue_type="ticket_status",
                        order_lookup_required=False,
                        ticket_status_requested=True,
                        sentiment="neutral",
                        priority="low",
                        confidence=0.95,
                    )
                if response_model is ResolutionDraft:
                    resolution_prompts.append(prompt)
                    return ResolutionDraft(
                        reply="Your ticket TKT-998877 is currently In Progress.",
                        resolved=True,
                        requires_human=False,
                    )
                return ResolutionEvaluation(
                    approved=True,
                    policy_supported=True,
                    requires_human=False,
                    confidence=0.9,
                )

        class EmptyRetriever:
            def retrieve(self, query, category=None):
                return []

        def ticket_lookup(customer_id, ticket_id):
            lookup_calls.append((customer_id, ticket_id))
            return {
                "ticket_id": ticket_id,
                "status": "In Progress",
                "customer_id": "must-not-reach-the-model",
            }

        result = asyncio.run(
            build_workflow(FakeLLM(), EmptyRetriever()).ainvoke(
                {
                    "customer_id": "customer-1",
                    "conversation_id": "conversation-1",
                    "message": "Can you check my ticket status?",
                    "history": [
                        {
                            "sender": "customer",
                            "message": "My ticket ID is TKT-998877.",
                        }
                    ],
                    "ticket_lookup": ticket_lookup,
                }
            )
        )["result"]

        self.assertEqual(lookup_calls, [("customer-1", "TKT-998877")])
        self.assertIn("'status': 'In Progress'", resolution_prompts[0])
        self.assertNotIn("must-not-reach-the-model", resolution_prompts[0])
        self.assertEqual(result.ticket_lookup_status, "found")
        self.assertEqual(result.issue_type, "ticket_status")
        self.assertFalse(result.needs_ticket)

    def test_order_request_without_identifier_asks_before_recommending_a_ticket(self):
        model_calls = []
        lookup_calls = []
        retrieval_calls = []

        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                model_calls.append(response_model)
                if response_model is Classification:
                    return Classification(
                        intent="delivery status",
                        category="shipping",
                        issue_type="order_tracking",
                        order_lookup_required=True,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="low",
                        confidence=0.9,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply="What is the order number from your confirmation email?",
                        resolved=False,
                        requires_human=True,
                        clarification_needed=True,
                        clarification_question="What is the order number from your confirmation email?",
                    )
                if response_model is ResolutionEvaluation:
                    return ResolutionEvaluation(
                        approved=True,
                        policy_supported=True,
                        requires_human=False,
                        confidence=0.9,
                    )
                raise AssertionError(f"Unexpected response schema: {response_model}")

        class EmptyRetriever:
            def retrieve(self, query, category=None):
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

        self.assertEqual(
            model_calls,
            [Classification, ResolutionDraft],
        )
        self.assertEqual(lookup_calls, [])
        self.assertEqual(len(retrieval_calls), 1)
        self.assertEqual(result.order_lookup_status, "identifier_required")
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.clarification_question, result.reply)
        self.assertFalse(result.needs_ticket)
        self.assertFalse(result.needs_escalation)
        self.assertEqual(
            next(step for step in result.agent_activity if step.step == "order_check").status,
            "needs_customer",
        )
        self.assertEqual(result.agent_activity[2].status, "not_found")
        self.assertEqual(
            result.agent_activity[-1].status,
            "needs_customer",
        )

    def test_slow_order_lookup_is_bounded_and_reported_unavailable(self):
        class FakeLLM:
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="delivery status",
                        category="shipping",
                        issue_type="order_tracking",
                        order_lookup_required=True,
                        ticket_status_requested=False,
                        sentiment="neutral",
                        priority="low",
                        confidence=0.9,
                    )
                if response_model is ResolutionDraft:
                    return ResolutionDraft(
                        reply="I could not verify the order status.",
                        resolved=False,
                        requires_human=True,
                    )
                return ResolutionEvaluation(
                    approved=True,
                    policy_supported=True,
                    requires_human=True,
                    confidence=0.9,
                )

        class EmptyRetriever:
            def retrieve(self, query, category=None):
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
            async def generate(self, response_model, prompt, **kwargs):
                if response_model is Classification:
                    return Classification(
                        intent="refund request",
                        category="returns",
                        issue_type="refund_request",
                        order_lookup_required=True,
                        ticket_status_requested=False,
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
            def retrieve(self, query, category=None):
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
            async def generate(self, response_model, prompt, **kwargs):
                prompts[response_model.__name__] = prompt
                if response_model is Classification:
                    return Classification(
                        intent="delivery status",
                        category="shipping",
                        issue_type="order_tracking",
                        order_lookup_required=True,
                        ticket_status_requested=False,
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
            def retrieve(self, query, category=None):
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
