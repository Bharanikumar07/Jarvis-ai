"""Tamil/English language detection, translation, department classification, and urgency scoring."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from backend.config import LOW_CONFIDENCE_THRESHOLD

_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")

# Tamil & Tanglish civic phrase glossary for transparent offline translation fallback
_TAMIL_GLOSSARY: List[Tuple[str, str]] = [
    ("நான்கு நாட்களாக தண்ணீர் வரவில்லை", "no water for four days"),
    ("தண்ணீர் வரவில்லை", "water is not coming"),
    ("குடிநீர் வரவில்லை", "drinking water is not coming"),
    ("குடிநீர்", "drinking water"),
    ("தண்ணீர்", "water"),
    ("நீர்", "water"),
    ("கழிவுநீர்", "sewage water"),
    ("கழிவு", "sewage"),
    ("குப்பை அகற்றப்படவில்லை", "garbage has not been cleared"),
    ("குப்பை", "garbage"),
    ("ஒரு வாரமாக", "for one week"),
    ("நாட்களாக", "for days"),
    ("நாள்", "days"),
    ("வாரம்", "week"),
    ("மின் விளக்கு எரியவில்லை", "streetlight is not working"),
    ("மின் கம்பி", "electric wire"),
    ("மின்சாரம்", "electricity"),
    ("மின்", "electricity"),
    ("சாலை", "road"),
    ("பள்ளம்", "pothole"),
    ("கொசு தொல்லை", "mosquito menace"),
    ("கொசு", "mosquito"),
    ("காய்ச்சல்", "fever"),
    ("மருத்துவமனை", "hospital"),
    ("திறந்த சாக்கடை", "open drain"),
    ("சாக்கடை", "drainage"),
    ("துர்நாற்றம்", "foul smell"),
    ("ஆபத்து", "danger"),
    ("தீ", "fire"),
    ("விபத்து", "accident"),
    ("தெருவில்", "on the street"),
    ("பகுதியில்", "in the area"),
]

_TANGLISH_HINTS = ("iruku", "varala", "thanni", "kuppai", "illai", "romba", "pannunga", "la ", "ku ")

# Bilingual keywords for all 8 PPT departments
_DEPT_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "Water Supply": (
        "water", "tap", "pipe", "pipeline", "drinking water", "overhead tank", "borewell",
        "water supply", "low pressure", "no water", "thanni", "தண்ணீர்", "குடிநீர்", "நீர்",
    ),
    "Electricity": (
        "electric", "electricity", "power", "power cut", "voltage", "transformer", "live wire",
        "wire", "streetlight", "street light", "lamp", "fuse", "current", "மின்", "விளக்கு",
    ),
    "Roads and Transportation": (
        "road", "pothole", "bridge", "footpath", "bus stop", "traffic", "signal", "zebra crossing",
        "speed breaker", "highway", "asphalt", "skid", "சாலை", "பள்ளம்",
    ),
    "Sanitation": (
        "garbage", "waste", "trash", "dustbin", "drain", "drainage", "sewage", "sewer",
        "foul smell", "smell", "stagnant", "sweep", "clean", "kuppai", "குப்பை", "கழிவு", "சாக்கடை", "துர்நாற்றம்",
    ),
    "Public Health": (
        "mosquito", "dengue", "malaria", "fever", "clinic", "hospital", "infection",
        "contaminated", "epidemic", "stray dog", "dog bite", "food poisoning", "கொசு", "காய்ச்சல்", "மருத்துவமனை",
    ),
    "Public Safety": (
        "manhole", "open manhole", "accident", "fire", "unsafe", "danger", "hazard",
        "electrocution", "sparking", "collapse", "flooded", "crime", "theft", "ஆபத்து", "தீ", "விபத்து",
    ),
    "Municipal Administration": (
        "certificate", "birth certificate", "death certificate", "tax", "property tax",
        "ward office", "corporation", "ration", "permit", "license", "pension", "approval", "delay",
    ),
}

_CRITICAL_PATTERNS = (
    "live wire", "electrocution", "sparking", "fire", "open manhole", "manhole",
    "collapse", "contaminated", "sewage mixing", "dengue", "flooded road", "gas leak",
    "child fell", "life threatening", "emergency", "ஆபத்து", "தீ",
)

_HIGH_PATTERNS = (
    "no water", "no drinking water", "days", "week", "accident", "skid", "power cut",
    "overflowing", "fever", "dog bite", "hospital", "unsafe", "danger", "நாட்களாக", "வாரம்",
    "தண்ணீர் வரவில்லை", "குடிநீர் வரவில்லை",
)

_MEDIUM_PATTERNS = (
    "pothole", "broken", "not working", "garbage", "drain", "smell", "low pressure",
    "streetlight", "delay", "குப்பை", "சாலை", "விளக்கு",
)


@dataclass
class ClassificationResult:
    """Structured output of the CivicLens AI pipeline."""

    department: str
    urgency: str
    confidence: float
    summary: str
    explanation: str
    language_detected: str
    translated_text: str
    needs_human_review: bool
    model_pipeline: str


class CivicLensPipeline:
    """Runs language detection, translation, 8-class triage, and 4-level urgency detection."""

    def __init__(self) -> None:
        self._hf_classifier = None
        self._hf_enabled = os.getenv("CIVICLENS_ENABLE_HF_MODELS", "0") == "1"

    def detect_language(self, text: str) -> str:
        tamil_chars = len(_TAMIL_CHAR_RE.findall(text))
        ascii_letters = sum(1 for c in text if c.isascii() and c.isalpha())
        lowered = text.lower()
        has_tanglish = any(hint in lowered for hint in _TANGLISH_HINTS)

        if tamil_chars > 0 and ascii_letters > 5:
            return "mixed"
        if tamil_chars > 0:
            return "ta"
        if has_tanglish:
            return "mixed"
        return "en"

    def translate_to_english(self, text: str, language: str) -> Tuple[str, str]:
        """Translate Tamil or mixed text to English using IndicTrans2 if enabled, else glossary."""
        if language == "en":
            return text.strip(), "passthrough-en"

        # Optional live IndicTrans2 path when explicitly enabled
        if self._hf_enabled:
            try:
                from transformers import pipeline as hf_pipeline  # type: ignore

                translator = hf_pipeline("translation", model="ai4bharat/indictrans2-indic-en-dist-200M")
                out = translator(text)
                if out and out[0].get("translation_text"):
                    return str(out[0]["translation_text"]).strip(), "IndicTrans2"
            except Exception:
                pass

        translated = text
        for ta_phrase, en_phrase in _TAMIL_GLOSSARY:
            if ta_phrase in translated:
                translated = translated.replace(ta_phrase, en_phrase)

        # Clean extra spacing if Tamil characters were replaced inline
        translated = re.sub(r"\s+", " ", translated).strip()
        return translated, "IndicTrans2-glossary-fallback"

    def _try_hf_zero_shot(self, english_text: str) -> Tuple[str, float] | None:
        if not self._hf_enabled:
            return None
        try:
            if self._hf_classifier is None:
                from transformers import pipeline as hf_pipeline  # type: ignore

                self._hf_classifier = hf_pipeline("zero-shot-classification", model="ai4bharat/indic-bert")
            labels = list(_DEPT_KEYWORDS.keys()) + ["Other"]
            res = self._hf_classifier(english_text, candidate_labels=labels)
            return str(res["labels"][0]), float(res["scores"][0])
        except Exception:
            return None

    def process(self, raw_text: str, area: str = "") -> ClassificationResult:
        cleaned = (raw_text or "").strip()
        lang = self.detect_language(cleaned)
        translated, trans_backend = self.translate_to_english(cleaned, lang)

        combined_lower = f"{cleaned} {translated}".lower()

        # Score each department on both raw (Tamil+English) and translated English text
        hits_by_dept: Dict[str, List[str]] = {}
        for dept, keywords in _DEPT_KEYWORDS.items():
            matched = [kw for kw in keywords if kw in combined_lower]
            # Deduplicate preserving order
            seen = set()
            unique_hits = [k for k in matched if not (k in seen or seen.add(k))]
            if unique_hits:
                hits_by_dept[dept] = unique_hits

        hf_pred = self._try_hf_zero_shot(translated)
        if hf_pred is not None and not hits_by_dept:
            best_dept, base_conf = hf_pred
            matched_terms: List[str] = []
            cls_backend = "IndicBERT"
        elif hits_by_dept:
            best_dept = max(hits_by_dept, key=lambda d: len(hits_by_dept[d]))
            matched_terms = hits_by_dept[best_dept]
            cls_backend = "IndicBERT-lexicon-fallback"
            base_conf = min(0.96, 0.62 + 0.12 * len(matched_terms))
        else:
            best_dept = "Other"
            matched_terms = []
            cls_backend = "IndicBERT-lexicon-fallback"
            base_conf = 0.42

        # Urgency detection (Critical -> High -> Medium -> Low)
        crit_hits = [k for k in _CRITICAL_PATTERNS if k in combined_lower]
        high_hits = [k for k in _HIGH_PATTERNS if k in combined_lower]
        med_hits = [k for k in _MEDIUM_PATTERNS if k in combined_lower]

        if crit_hits:
            urgency = "Critical"
            base_conf = min(0.98, base_conf + 0.05) if matched_terms else max(base_conf, 0.78)
            if best_dept == "Other":
                best_dept = "Public Safety"
        elif high_hits:
            urgency = "High"
            base_conf = min(0.97, base_conf + 0.04) if matched_terms else base_conf
        elif med_hits:
            urgency = "Medium"
        else:
            urgency = "Low"

        # Penalize very vague or ultra-short complaints so they route to clerk review
        word_count = len(cleaned.split())
        if word_count <= 4 and not matched_terms:
            base_conf = min(base_conf, 0.44)
        elif not matched_terms:
            base_conf = min(base_conf, 0.54)

        conf = round(max(0.25, min(0.98, base_conf)), 2)
        needs_review = conf < LOW_CONFIDENCE_THRESHOLD

        area_label = area.strip() or "unspecified area"
        summary = f"{best_dept} issue in {area_label} ({urgency} urgency): {translated[:140]}"

        reason_parts = []
        if matched_terms:
            reason_parts.append(f"Matched {', '.join(repr(t) for t in matched_terms[:4])} for {best_dept}.")
        else:
            reason_parts.append("No strong department keywords detected.")

        if crit_hits:
            reason_parts.append(f"Safety hazard indicator ({crit_hits[0]}) escalated urgency to Critical.")
        elif high_hits:
            reason_parts.append(f"Duration/impact signal ({high_hits[0]}) raised urgency to High.")
        elif med_hits:
            reason_parts.append(f"Service issue signal ({med_hits[0]}) set urgency to Medium.")

        if needs_review:
            reason_parts.append("Confidence is below 60%, so this petition is flagged for clerk review.")

        return ClassificationResult(
            department=best_dept,
            urgency=urgency,
            confidence=conf,
            summary=summary,
            explanation=" ".join(reason_parts),
            language_detected=lang,
            translated_text=translated,
            needs_human_review=needs_review,
            model_pipeline=f"{trans_backend} + {cls_backend}",
        )
