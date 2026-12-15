import os
from typing import Dict, List, Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from src.config import settings

_EMBEDDER = None
_CHROMA_CLIENT = None


def get_embedder():
    """
    Load cached SentenceTransformer without blocking on slow network downloads.
    Falls back to None (TF-IDF) if local cache is unavailable.
    """
    global _EMBEDDER
    if _EMBEDDER is not None:
        return _EMBEDDER if _EMBEDDER is not False else None
    try:
        from sentence_transformers import SentenceTransformer
        _EMBEDDER = SentenceTransformer(settings.embedding_model, local_files_only=True)
    except Exception:
        _EMBEDDER = False
    return _EMBEDDER if _EMBEDDER is not False else None


def encode_texts(texts: List[str]) -> Optional[np.ndarray]:
    embedder = get_embedder()
    if embedder is None or not texts:
        return None
    return np.asarray(embedder.encode(texts, normalize_embeddings=True))


def compute_text_similarity(text_a: str, text_b: str) -> float:
    """Compute semantic similarity using cached SentenceTransformer or TF-IDF cosine."""
    if not text_a.strip() or not text_b.strip():
        return 0.0
    vecs = encode_texts([text_a, text_b])
    if vecs is not None:
        score = float(np.dot(vecs[0], vecs[1]))
        return max(0.0, min(1.0, score))
    vec = TfidfVectorizer(stop_words="english")
    try:
        mat = vec.fit_transform([text_a, text_b])
        return float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
    except Exception:
        return 0.0


def retrieve_chunks_tfidf(
    query: str, docs_with_chunks: List[Dict], top_k: int = 5
) -> List[Dict]:
    """Deterministic TF-IDF chunk retrieval fallback directly over DB text."""
    if not docs_with_chunks or not query.strip():
        return []
    corpus = [d["text"] for d in docs_with_chunks]
    try:
        vec = TfidfVectorizer(stop_words="english")
        mat = vec.fit_transform([query] + corpus)
        sims = cosine_similarity(mat[0:1], mat[1:])[0]
        ranked_idx = np.argsort(sims)[::-1][:top_k]
        results = []
        for idx in ranked_idx:
            item = docs_with_chunks[int(idx)]
            results.append({**item, "score": round(float(sims[idx]), 4)})
        return results
    except Exception:
        return docs_with_chunks[:top_k]


class VectorService:
    """Manages ChromaDB collections safely without blocking uploads."""

    def __init__(self, persist_dir: str | None = None):
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        os.makedirs(self.persist_dir, exist_ok=True)
        self._client = self._init_client()

    def _init_client(self):
        global _CHROMA_CLIENT
        if _CHROMA_CLIENT is not None and self.persist_dir == settings.chroma_persist_dir:
            return _CHROMA_CLIENT
        try:
            import chromadb
            client = chromadb.PersistentClient(path=self.persist_dir)
            if self.persist_dir == settings.chroma_persist_dir:
                _CHROMA_CLIENT = client
            return client
        except Exception:
            return None

    def _get_collection(self, name: str):
        if self._client is None:
            return None
        try:
            return self._client.get_or_create_collection(
                name=name, metadata={"hnsw:space": "cosine"}
            )
        except Exception:
            return None

    def index_document_chunks(
        self, document_id: int, subject_id: int, filename: str, chunks: List[str]
    ) -> bool:
        """Index chunks into ChromaDB only if local embedder is available (never hangs)."""
        vecs = encode_texts(chunks)
        if vecs is None:
            return False
        collection = self._get_collection("document_chunks")
        if collection is None or not chunks:
            return False
        ids = [f"doc_{document_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "document_id": int(document_id),
                "subject_id": int(subject_id),
                "filename": filename,
                "chunk_index": i,
            }
            for i in range(len(chunks))
        ]
        collection.upsert(
            ids=ids,
            documents=chunks,
            metadatas=metadatas,
            embeddings=vecs.tolist(),
        )
        return True

    def delete_document_chunks(self, document_id: int) -> None:
        collection = self._get_collection("document_chunks")
        if collection is None:
            return
        try:
            collection.delete(where={"document_id": int(document_id)})
        except Exception:
            pass

    def retrieve_relevant_chunks(
        self,
        query: str,
        subject_id: int,
        top_k: int = 5,
        document_id: Optional[int] = None,
    ) -> List[Dict]:
        q_vec = encode_texts([query])
        collection = self._get_collection("document_chunks")
        if collection is None or q_vec is None or not query.strip():
            return []

        where_filter: Dict = {"subject_id": int(subject_id)}
        if document_id is not None:
            where_filter = {
                "$and": [
                    {"subject_id": int(subject_id)},
                    {"document_id": int(document_id)},
                ]
            }

        try:
            count = collection.count()
            if count == 0:
                return []
            res = collection.query(
                query_embeddings=q_vec.tolist(),
                n_results=min(top_k, count),
                where=where_filter,
            )
        except Exception:
            return []

        results: List[Dict] = []
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]
        ids = res.get("ids", [[]])[0]

        for idx, text in enumerate(docs):
            dist = dists[idx] if idx < len(dists) else 0.5
            score = max(0.0, min(1.0, 1.0 - float(dist)))
            meta = metas[idx] if idx < len(metas) else {}
            results.append(
                {
                    "chunk_id": ids[idx] if idx < len(ids) else "",
                    "text": text,
                    "document_id": meta.get("document_id"),
                    "filename": meta.get("filename", "Unknown"),
                    "score": round(score, 4),
                }
            )
        return results

    def index_question(self, question_id: int, subject_id: int, question_text: str) -> None:
        vecs = encode_texts([question_text])
        collection = self._get_collection("question_bank_vectors")
        if collection is None or vecs is None or not question_text.strip():
            return
        try:
            collection.upsert(
                ids=[f"q_{question_id}"],
                documents=[question_text],
                metadatas=[{"question_id": int(question_id), "subject_id": int(subject_id)}],
                embeddings=vecs.tolist(),
            )
        except Exception:
            pass