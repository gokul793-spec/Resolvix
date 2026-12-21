"""Persistent ChromaDB policy index backed by Sentence Transformers."""

import logging
import os
from dataclasses import dataclass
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


class PolicyRetriever:
    """Loads TXT policies and retrieves relevant chunks from a persistent index."""

    def __init__(
        self,
        knowledge_base: Path | None = None,
        persist_directory: Path | None = None,
        max_distance: float | None = None,
    ) -> None:
        project_root = Path(__file__).resolve().parents[3]
        self.knowledge_base = knowledge_base or project_root / "app" / "knowledge_base"
        self.persist_directory = persist_directory or Path(
            os.getenv("RESOLVIX_CHROMA_PATH",project_root / "chroma_data")
        )
        self.max_distance = (
            max_distance
            if max_distance is not None
            else float(os.getenv("RESOLVIX_RAG_MAX_DISTANCE", _DEFAULT_MAX_DISTANCE))
        )
        if not 0 <= self.max_distance <= 2:
            raise ValueError("RESOLVIX_RAG_MAX_DISTANCE must be between 0 and 2.")

        self._client = None
        self._collection = None
        self._encoder = None
        self._indexed = False

    def _load_chunks(self) -> list[tuple[str, str, str, str, int]]:
        chunks: list[tuple[str, str, str, str, int]] = []
        if not self.knowledge_base.exists():
            logger.warning("Policy knowledge base does not exist: %s", self.knowledge_base)
            return chunks

        for path in sorted(self.knowledge_base.rglob("*.txt")):
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                logger.exception("Could not read policy document %s", path)
                raise
            relative_parent = path.parent.relative_to(self.knowledge_base)
            category = relative_parent.parts[0] if relative_parent.parts else path.stem
            relative_name = path.relative_to(self.knowledge_base).as_posix()
            for number, chunk in enumerate(split_text(content)):
                chunks.append((path.name, category, chunk, relative_name, number))
        return chunks

    def _get_collection(self):
        if self._collection is None:
            import chromadb

            self.persist_directory.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.persist_directory))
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
        vectors = self._get_encoder().encode(texts, normalize_embeddings=True)
        return vectors.tolist()

    def _ensure_indexed(self) -> None:
        if self._indexed:
            return

        collection = self._get_collection()
        chunks = self._load_chunks()
        expected_ids = [f"{relative_name}:{number}" for _, _, _, relative_name, number in chunks]
        existing = collection.get(include=[])
        existing_ids = set(existing["ids"])
        expected_id_set = set(expected_ids)
        stale_ids = existing_ids - expected_id_set
        if stale_ids:
            collection.delete(ids=sorted(stale_ids))

        if chunks:
            documents = [chunk for _, _, chunk, _, _ in chunks]
            collection.upsert(
                ids=expected_ids,
                documents=documents,
                embeddings=self._embed(documents),
                metadatas=[
                    {
                        "document_name": name,
                        "category": category,
                        "chunk_number": number,
                    }
                    for name, category, _, _, number in chunks
                ],
            )
        self._indexed = True
        logger.info("Indexed %d policy chunks from %s", len(chunks), self.knowledge_base)

    def retrieve(self, query: str, limit: int = 5) -> list[RetrievedPolicy]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero.")
        if not query.strip():
            return []
        self._ensure_indexed()
        collection = self._get_collection()
        if collection.count() == 0:
            logger.info("No policy chunks are available for retrieval.")
            return []

        results = collection.query(
            query_embeddings=self._embed([query]),
            n_results=min(limit, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        relevant: list[RetrievedPolicy] = []
        for content, metadata, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            if distance > self.max_distance:
                continue
            relevant.append(
                RetrievedPolicy(
                    content=content,
                    document_name=metadata["document_name"],
                    category=metadata["category"],
                    chunk_number=int(metadata["chunk_number"]),
                    relevance=round(max(0.0, min(1.0, 1.0 - distance)), 4),
                )
            )
        logger.info("Retrieved %d relevant policy chunks", len(relevant))
        return relevant
