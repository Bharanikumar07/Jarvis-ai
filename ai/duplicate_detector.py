"""Duplicate complaint detection using multilingual-e5 (when enabled) or TF-IDF/ngram cosine similarity."""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from backend.config import DUPLICATE_SIMILARITY_THRESHOLD

_TOKEN_RE = re.compile(r"[\w\u0B80-\u0BFF]+")


@dataclass
class DuplicateMatch:
    """Result of comparing a petition against existing complaints."""

    similarity_score: float
    matching_ids: List[str]
    same_location_matches: List[str]
    backend: str


class DuplicateDetector:
    """Finds similar complaints considering text similarity and location without auto-merging."""

    def __init__(self) -> None:
        self._hf_enabled = os.getenv("CIVICLENS_ENABLE_HF_MODELS", "0") == "1"
        self._embedder = None

    def _try_e5_similarity(self, query: str, candidates: Sequence[str]) -> Optional[List[float]]:
        if not self._hf_enabled or not candidates:
            return None
        try:
            if self._embedder is None:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._embedder = SentenceTransformer("intfloat/multilingual-e5-small")

            q_vec = self._embedder.encode([f"query: {query}"], normalize_embeddings=True)[0]
            c_vecs = self._embedder.encode([f"passage: {c}" for c in candidates], normalize_embeddings=True)
            return [float(sum(a * b for a, b in zip(q_vec, cv))) for cv in c_vecs]
        except Exception:
            return None

    @staticmethod
    def _features(text: str) -> Counter:
        lowered = (text or "").lower().strip()
        tokens = _TOKEN_RE.findall(lowered)
        counts: Counter = Counter(tokens)
        # Add character trigrams for Tamil/English morphological robustness
        compact = re.sub(r"\s+", " ", lowered)
        for i in range(max(0, len(compact) - 2)):
            counts[f"~{compact[i:i+3]}"] += 0.35
        return counts

    @staticmethod
    def _cosine(a: Counter, b: Counter) -> float:
        if not a or not b:
            return 0.0
        common = set(a.keys()) & set(b.keys())
        dot = sum(a[k] * b[k] for k in common)
        if dot <= 0.0:
            return 0.0
        norm_a = math.sqrt(sum(v * v for v in a.values()))
        norm_b = math.sqrt(sum(v * v for v in b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def find_duplicates(
        self,
        text: str,
        translated_text: str,
        area: str,
        department: str,
        existing_rows: Sequence[Dict],
        threshold: float = DUPLICATE_SIMILARITY_THRESHOLD,
    ) -> DuplicateMatch:
        """Compare a new complaint against existing DB rows and return matching tracking IDs."""
        if not existing_rows:
            return DuplicateMatch(0.0, [], [], "none")

        query_text = f"{text} {translated_text}".strip()
        candidate_texts = [
            f"{r.get('raw_text', '')} {r.get('translated_text', '')}".strip()
            for r in existing_rows
        ]

        e5_scores = self._try_e5_similarity(query_text, candidate_texts)
        if e5_scores is not None:
            backend = "multilingual-e5"
            raw_scores = e5_scores
        else:
            backend = "ngram-token-cosine-fallback"
            q_feat = self._features(query_text)
            raw_scores = [self._cosine(q_feat, self._features(ct)) for ct in candidate_texts]

        matches: List[tuple[float, str, bool]] = []
        target_area = (area or "").strip().lower()
        target_dept = (department or "").strip().lower()

        for row, base_sim in zip(existing_rows, raw_scores):
            row_area = str(row.get("area", "")).strip().lower()
            row_dept = str(row.get("department", "")).strip().lower()
            same_area = bool(target_area and row_area == target_area)
            same_dept = bool(target_dept and row_dept == target_dept)

            # Weight location and department alignment
            score = base_sim
            if same_area:
                score += 0.14
            if same_dept:
                score += 0.10
            score = min(0.99, round(score, 3))

            if score >= threshold and same_area:
                matches.append((score, str(row["tracking_id"]), same_area))

        matches.sort(key=lambda item: item[0], reverse=True)
        matching_ids = [tid for _, tid, _ in matches[:10]]
        same_loc_ids = [tid for _, tid, is_same in matches[:10] if is_same]
        best_score = matches[0][0] if matches else round(max(raw_scores, default=0.0), 3)

        return DuplicateMatch(
            similarity_score=best_score,
            matching_ids=matching_ids,
            same_location_matches=same_loc_ids,
            backend=backend,
        )
