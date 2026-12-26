"""Section-aware Retrieval-Augmented Generation (RAG) engine for HR & IT policies.

Uses TF-IDF cosine similarity (zero external API keys required) so the project
runs reliably offline, while returning grounded citations and confidence scores.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

POLICIES_DIR = Path(__file__).resolve().parent / "data" / "policies"


@dataclass(frozen=True)
class PolicyChunk:
    chunk_id: str
    source: str
    section: str
    content: str
    score: float = 0.0

    @property
    def citation(self) -> str:
        return f"[{self.source} § {self.section}]"


class PolicyRAGEngine:
    """Indexes markdown policy documents by section and retrieves top-k grounded chunks."""

    def __init__(self, policies_dir: Path = POLICIES_DIR, min_confidence: float = 0.12) -> None:
        self.policies_dir = policies_dir
        self.min_confidence = min_confidence
        self.chunks: List[PolicyChunk] = []
        self._vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._matrix = None
        self._build_index()

    def _build_index(self) -> None:
        chunks: List[PolicyChunk] = []
        for path in sorted(self.policies_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            current_section = "Overview"
            buffer: List[str] = []
            idx = 0

            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("## "):
                    if buffer:
                        content = "\n".join(buffer).strip()
                        if content:
                            chunks.append(
                                PolicyChunk(
                                    chunk_id=f"{path.stem}-{idx}",
                                    source=path.name,
                                    section=current_section,
                                    content=content,
                                )
                            )
                            idx += 1
                    current_section = stripped.removeprefix("## ").strip()
                    buffer = []
                elif stripped.startswith("# "):
                    continue
                elif stripped:
                    buffer.append(stripped)

            if buffer:
                content = "\n".join(buffer).strip()
                if content:
                    chunks.append(
                        PolicyChunk(
                            chunk_id=f"{path.stem}-{idx}",
                            source=path.name,
                            section=current_section,
                            content=content,
                        )
                    )

        self.chunks = chunks
        if self.chunks:
            corpus = [f"{c.source.replace('_', ' ')} {c.section} {c.content}" for c in self.chunks]
            self._matrix = self._vectorizer.fit_transform(corpus)

    def retrieve(self, query: str, top_k: int = 3) -> List[PolicyChunk]:
        if not self.chunks or self._matrix is None or not query.strip():
            return []

        q_vec = self._vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self._matrix).flatten()
        ranked_indices = np.argsort(sims)[::-1][:top_k]

        results: List[PolicyChunk] = []
        for i in ranked_indices:
            score = float(sims[i])
            if score < self.min_confidence:
                continue
            c = self.chunks[int(i)]
            results.append(
                PolicyChunk(
                    chunk_id=c.chunk_id,
                    source=c.source,
                    section=c.section,
                    content=c.content,
                    score=round(score, 3),
                )
            )
        return results

    def to_dict_list(self, chunks: List[PolicyChunk]) -> List[Dict[str, object]]:
        return [
            {**asdict(c), "citation": c.citation}
            for c in chunks
        ]
