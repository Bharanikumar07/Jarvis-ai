"""Honest model availability registry for CivicLens AI components."""

from __future__ import annotations

import importlib.util
import os
import shutil
from typing import Any, Dict


def _has_pkg(pkg_name: str) -> bool:
    return importlib.util.find_spec(pkg_name) is not None


def _find_tesseract() -> str | None:
    candidates = [
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def get_model_status() -> Dict[str, Any]:
    """Report actual runtime availability of PPT models and active fallbacks."""
    has_transformers = _has_pkg("transformers") and _has_pkg("torch")
    has_sentence_tf = _has_pkg("sentence_transformers")
    has_whisper = _has_pkg("faster_whisper")
    has_pytesseract = _has_pkg("pytesseract")
    tesseract_bin = _find_tesseract()
    hf_enabled = os.getenv("CIVICLENS_ENABLE_HF_MODELS", "0") == "1"

    return {
        "IndicBERT": {
            "available": bool(has_transformers and hf_enabled),
            "mode": "live-hf" if (has_transformers and hf_enabled) else "fallback-bilingual-classifier",
            "model_id": "ai4bharat/indic-bert",
            "note": (
                "Live HuggingFace model enabled."
                if (has_transformers and hf_enabled)
                else "Using bilingual Tamil/English rule+lexicon classifier fallback (set CIVICLENS_ENABLE_HF_MODELS=1 with transformers+torch for HF weights)."
            ),
        },
        "IndicTrans2": {
            "available": bool(has_transformers and hf_enabled),
            "mode": "live-hf" if (has_transformers and hf_enabled) else "fallback-tamil-translator",
            "model_id": "ai4bharat/indictrans2-indic-en-dist-200M",
            "note": (
                "Live IndicTrans2 enabled."
                if (has_transformers and hf_enabled)
                else "Using Tamil/Tanglish civic phrase translation fallback."
            ),
        },
        "multilingual-e5": {
            "available": bool(has_sentence_tf and hf_enabled),
            "mode": "live-embeddings" if (has_sentence_tf and hf_enabled) else "fallback-tfidf-ngram-cosine",
            "model_id": "intfloat/multilingual-e5-small",
            "note": (
                "Live multilingual-e5 embeddings enabled."
                if (has_sentence_tf and hf_enabled)
                else "Using character-ngram + token cosine similarity fallback."
            ),
        },
        "Whisper": {
            "available": has_whisper,
            "mode": "live-faster-whisper" if has_whisper else "unavailable-fallback-required",
            "model_id": os.getenv("CIVICLENS_WHISPER_MODEL", "tiny"),
            "note": "faster-whisper installed for Tamil/English audio transcription." if has_whisper else "faster-whisper not installed.",
        },
        "Tesseract OCR": {
            "available": bool(has_pytesseract and tesseract_bin),
            "mode": "live-tesseract" if (has_pytesseract and tesseract_bin) else "fallback-pdf-text-only",
            "binary": tesseract_bin,
            "note": (
                f"Tesseract binary found at {tesseract_bin}."
                if (has_pytesseract and tesseract_bin)
                else "Tesseract OCR binary or pytesseract missing; direct PDF text extraction still works via pypdf."
            ),
        },
    }
