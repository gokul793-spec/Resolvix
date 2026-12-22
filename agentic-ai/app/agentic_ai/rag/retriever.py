
"""Persistent ChromaDB policy index backed by Sentence Transformers."""

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from app.agentic_ai.rag.chunking import split_text

logger = logging.getLogger(__name__)

_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_DEFAULT_MAX_DISTANCE = 0.55


@dataclass(frozen=True)
class RetrievedPolicy:
    content: str
    document_name: str
    category: str
    chunk_number: int
    relevance: float
    version: str = "unversioned"
    approval_status: str = "unverified"
    effective_from: str | None = None
    effective_until: str | None = None


class PolicyRetriever:
    """Loads TXT policies and retrieves relevant chunks from a persistent index."""

    def __init__(
        self,
        knowledge_base: Path | None = None,
        persist_directory: Path | None = None,
        max_distance: float | None = None,
    ) -> None:
        project_root = Path(__file__).resolve().parents[3]

        self.knowledge_base = (
            knowledge_base or project_root / "app" / "knowledge_base"
        )
        self.metadata_path = self.knowledge_base / "policy_metadata.json"

        self.persist_directory = persist_directory or Path(
            os.getenv(
                "RESOLVIX_CHROMA_PATH",
                str(project_root / "chroma_data"),
            )
        )

        self.max_distance = (
            max_distance
            if max_distance is not None
            else float(
                os.getenv(
                    "RESOLVIX_RAG_MAX_DISTANCE",
                    _DEFAULT_MAX_DISTANCE,
                )
            )
        )

        if not 0 <= self.max_distance <= 2:
            raise ValueError(
                "RESOLVIX_RAG_MAX_DISTANCE must be between 0 and 2."
            )

        self._client = None
        self._collection = None
        self._encoder = None
        self._indexed_signature = None

    def _load_policy_metadata(self) -> dict[str, dict[str, object]]:
        if not self.metadata_path.exists():
            return {}

        payload = json.loads(
            self.metadata_path.read_text(encoding="utf-8")
        )

        documents = payload.get("documents") if isinstance(payload, dict) else None

        if not isinstance(documents, dict):
            raise ValueError(
                "policy_metadata.json must contain a 'documents' object."
            )

        if any(not isinstance(value, dict) for value in documents.values()):
            raise ValueError(
                "Each policy metadata entry must be an object."
            )

        return documents

    def _document_metadata(
        self,
        relative_name: str,
        content: str,
        configured: dict[str, object],
    ) -> dict[str, str | None] | None:

        status = configured.get("approval_status", "unverified")

        if not isinstance(status, str) or status not in {
            "approved",
            "draft",
            "unverified",
        }:
            raise ValueError(
                f"Invalid approval_status for policy {relative_name}."
            )

        effective_dates: dict[str, date | None] = {}

        for field in ("effective_from", "effective_until"):
            value = configured.get(field)

            if value is not None and not isinstance(value, str):
                raise ValueError(
                    f"{field} for policy {relative_name} must be an ISO date."
                )

            try:
                effective_dates[field] = (
                    date.fromisoformat(value) if value else None
                )
            except ValueError as exc:
                raise ValueError(
                    f"{field} for policy {relative_name} must be an ISO date."
                ) from exc

        starts = effective_dates["effective_from"]
        ends = effective_dates["effective_until"]

        if starts and ends and ends < starts:
            raise ValueError(
                f"effective_until precedes effective_from for {relative_name}."
            )

        today = datetime.now(timezone.utc).date()

        if (
            status == "draft"
            or (starts is not None and starts > today)
            or (ends is not None and ends < today)
        ):
            return None

        version = configured.get("version")

        if version is not None and not isinstance(version, str):
            raise ValueError(
                f"version for policy {relative_name} must be a string."
            )

        return {
            "version": version
            or hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
            "approval_status": status,
            "effective_from": starts.isoformat() if starts else None,
            "effective_until": ends.isoformat() if ends else None,
        }

    def _load_chunks(
        self,
    ) -> list[tuple[str, str, str, str, int, dict[str, str | None]]]:

        chunks = []

        if not self.knowledge_base.exists():
            logger.warning(
                "Policy knowledge base does not exist: %s",
                self.knowledge_base,
            )
            return chunks

        policy_metadata = self._load_policy_metadata()
        paths = sorted(self.knowledge_base.rglob("*.txt"))

        existing_documents = {
            path.relative_to(self.knowledge_base).as_posix()
            for path in paths
        }

        missing_documents = set(policy_metadata) - existing_documents

        if missing_documents:
            raise ValueError(
                "Policy metadata references a missing document: "
                f"{sorted(missing_documents)[0]}"
            )

        for path in paths:
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                logger.exception(
                    "Could not read policy document %s",
                    path,
                )
                raise

            relative_parent = path.parent.relative_to(self.knowledge_base)
            category = (
                relative_parent.parts[0]
                if relative_parent.parts
                else path.stem
            )

            relative_name = path.relative_to(
                self.knowledge_base
            ).as_posix()

            metadata = self._document_metadata(
                relative_name,
                content,
                policy_metadata.get(relative_name, {}),
            )

            if metadata is None:
                continue

            for number, chunk in enumerate(split_text(content)):
                chunks.append(
                    (
                        path.name,
                        category,
                        chunk,
                        relative_name,
                        number,
                        metadata,
                    )
                )

        return chunks

    def _get_collection(self):
        if self._collection is None:
            import chromadb

            self.persist_directory.mkdir(
                parents=True,
                exist_ok=True,
            )

            self._client = chromadb.PersistentClient(
                path=str(self.persist_directory)
            )

            self._collection = self._client.get_or_create_collection(
                name="shopsphere_policies",
                metadata={"hnsw:space": "cosine"},
            )

        return self._collection

    def _get_encoder(self):
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer

            self._encoder = SentenceTransformer(_EMBEDDING_MODEL)

        return self._encoder

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._get_encoder().encode(
            texts,
            normalize_embeddings=True,
        )
        return vectors.tolist()

    def _source_signature(self) -> tuple:
        if not self.knowledge_base.exists():
            return (datetime.now(timezone.utc).date().isoformat(),)

        paths = sorted(self.knowledge_base.rglob("*.txt"))

        if self.metadata_path.exists():
            paths.append(self.metadata_path)

        return (
            datetime.now(timezone.utc).date().isoformat(),
            *(
                (
                    path.relative_to(self.knowledge_base).as_posix(),
                    path.stat().st_mtime_ns,
                    path.stat().st_size,
                )
                for path in paths
            ),
        )

    def _ensure_indexed(self) -> None:
        signature = self._source_signature()

        if signature == self._indexed_signature:
            return

        collection = self._get_collection()
        chunks = self._load_chunks()

        expected_ids = [
            f"{relative_name}:{number}"
            for _, _, _, relative_name, number, _ in chunks
        ]

        existing = collection.get(include=[])
        existing_ids = set(existing["ids"])
        expected_id_set = set(expected_ids)

        stale_ids = existing_ids - expected_id_set

        if stale_ids:
            collection.delete(ids=sorted(stale_ids))

        if chunks:
            documents = [
                chunk for _, _, chunk, _, _, _ in chunks
            ]

            collection.upsert(
                ids=expected_ids,
                documents=documents,
                embeddings=self._embed(documents),
                metadatas=[
                    {
                        "document_name": name,
                        "category": category,
                        "chunk_number": number,
                        **metadata,
                    }
                    for name, category, _, _, number, metadata in chunks
                ],
            )

        self._indexed_signature = signature

        logger.info(
            "Indexed %d policy chunks from %s",
            len(chunks),
            self.knowledge_base,
        )

    def retrieve(
        self,
        query: str,
        limit: int = 5,
        *,
        category: str | None = None,
    ) -> list[RetrievedPolicy]:

        if limit <= 0:
            raise ValueError("limit must be greater than zero.")

        if not query.strip():
            return []

        self._ensure_indexed()
        collection = self._get_collection()

        total = collection.count()

        if total == 0:
            return []

        # Targeted expansion for common customer phrases.
        lower_query = query.lower()
        expansion = ""

        if any(
            term in lower_query
            for term in (
                "order",
                "package",
                "shipment",
                "delivery",
                "track",
                "arrived",
            )
        ):
            expansion += (
                " order status tracking shipment delivery estimate "
                "delayed not received"
            )

        if "broken" in lower_query:
            expansion += (
                " broken damaged defective product item received"
            )

        elif "wrong" in lower_query or "incorrect" in lower_query:
            expansion += (
                " wrong item incorrect product not what I ordered"
            )

        elif any(
            term in lower_query
            for term in (
                "damage",
                "damaged",
                "defective",
                "missing",
            )
        ):
            expansion += (
                " damaged broken defective item arrived damaged delivery"
            )

        expanded_query = f"{query} {expansion}".strip()

        query_options = {
            "query_embeddings": self._embed([expanded_query]),
            "n_results": min(limit, total),
            "include": [
                "documents",
                "metadatas",
                "distances",
            ],
        }

        if category:
            query_options["where"] = {"category": category}

        results = collection.query(**query_options)

        relevant: list[RetrievedPolicy] = []

        for content, metadata, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            metadata = metadata or {}

            if distance > self.max_distance:
                continue

            relevant.append(
                RetrievedPolicy(
                    content=content,
                    document_name=metadata["document_name"],
                    category=metadata["category"],
                    chunk_number=int(metadata["chunk_number"]),
                    relevance=round(
                        max(0.0, min(1.0, 1.0 - distance)),
                        4,
                    ),
                    version=metadata.get("version", "unversioned"),
                    approval_status=metadata.get(
                        "approval_status",
                        "unverified",
                    ),
                    effective_from=metadata.get("effective_from"),
                    effective_until=metadata.get("effective_until"),
                )
            )

        logger.info(
            "Retrieved %d relevant policy chunks",
            len(relevant),
        )

        return relevant
