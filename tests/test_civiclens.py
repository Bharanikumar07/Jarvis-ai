"""Comprehensive test suite for CivicLens backend, database, AI pipeline, OCR, and APIs."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from ai.duplicate_detector import DuplicateDetector
from ai.ocr_service import OcrService
from ai.pipeline import CivicLensPipeline
from ai.stt_service import VoiceTranscriptionService
from app import create_app
from backend.security import mask_pii, validate_petition_input
from database.db import db_session


class TestCivicLensUnit(unittest.TestCase):
    def test_pii_masking_and_validation(self) -> None:
        raw = "Call me at 9876543210 or test@example.com, Aadhaar 1234-5678-9012"
        masked = mask_pii(raw)
        self.assertNotIn("9876543210", masked)
        self.assertNotIn("test@example.com", masked)
        self.assertNotIn("1234-5678-9012", masked)

        ok, _ = validate_petition_input("No water in street", "Velachery")
        self.assertTrue(ok)
        ok_short, _ = validate_petition_input("hi", "Velachery")
        self.assertFalse(ok_short)

    def test_bilingual_classification_urgency_and_human_review(self) -> None:
        pipe = CivicLensPipeline()

        ta_res = pipe.process("நான்கு நாட்களாக தண்ணீர் வரவில்லை", area="Velachery")
        self.assertEqual(ta_res.language_detected, "ta")
        self.assertEqual(ta_res.department, "Water Supply")
        self.assertEqual(ta_res.urgency, "High")
        self.assertFalse(ta_res.needs_human_review)

        crit_res = pipe.process("Live wire hanging near school bus stop", area="T. Nagar")
        self.assertEqual(crit_res.department, "Electricity")
        self.assertEqual(crit_res.urgency, "Critical")

        vague_res = pipe.process("Check this issue please", area="Tambaram")
        self.assertTrue(vague_res.needs_human_review)
        self.assertLess(vague_res.confidence, 0.60)

    def test_duplicate_detection_never_merges(self) -> None:
        det = DuplicateDetector()
        existing = [
            {
                "tracking_id": "CL-2041",
                "raw_text": "No water in Velachery 2nd street for 4 days",
                "translated_text": "No water in Velachery 2nd street for 4 days",
                "area": "Velachery",
                "department": "Water Supply",
            },
            {
                "tracking_id": "CL-2046",
                "raw_text": "Streetlights not working on Tambaram main road",
                "translated_text": "Streetlights not working on Tambaram main road",
                "area": "Tambaram",
                "department": "Electricity",
            },
        ]
        res = det.find_duplicates(
            text="No drinking water in Velachery 2nd street",
            translated_text="No drinking water in Velachery 2nd street",
            area="Velachery",
            department="Water Supply",
            existing_rows=existing,
        )
        self.assertIn("CL-2041", res.matching_ids)
        self.assertNotIn("CL-2046", res.matching_ids)

    def test_ocr_error_handling_for_corrupt_image(self) -> None:
        ocr = OcrService()
        with tempfile.TemporaryDirectory() as tmp:
            bad_img = Path(tmp) / "corrupt.png"
            bad_img.write_bytes(b"not-a-valid-png")
            with self.assertRaises(ValueError):
                ocr.extract_text(bad_img)

    def test_whisper_stt_pipeline_mocked(self) -> None:
        stt = VoiceTranscriptionService()
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "sample.wav"
            audio.write_bytes(b"RIFF0000WAVEfmt ")
            mock_model = MagicMock()
            mock_seg = MagicMock()
            mock_seg.text = "நான்கு நாட்களாக தண்ணீர் வரவில்லை"
            mock_info = MagicMock()
            mock_info.language = "ta"
            mock_model.transcribe.return_value = ([mock_seg], mock_info)
            stt._model = mock_model

            res = stt.transcribe_file(audio)
            self.assertEqual(res.detected_language, "ta")
            self.assertIn("தண்ணீர்", res.transcript)


class TestCivicLensAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_civiclens.db"
        self.app = create_app(db_path=self.db_path, auto_seed=True)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_seed_count_over_200_and_health(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertGreaterEqual(data["petition_count"], 220)
        self.assertIn("IndicBERT", data["models"])

    def test_submit_and_track_petition(self) -> None:
        resp = self.client.post(
            "/api/classify",
            json={"text": "Open manhole near Velachery bus stop", "area": "Velachery"},
        )
        self.assertEqual(resp.status_code, 201)
        created = resp.get_json()
        tid = created["tracking_id"]
        self.assertTrue(tid.startswith("CL-"))
        self.assertEqual(created["urgency"], "Critical")

        track_resp = self.client.get(f"/api/petitions/{tid}/track")
        self.assertEqual(track_resp.status_code, 200)
        tracked = track_resp.get_json()
        self.assertEqual(tracked["tracking_id"], tid)
        self.assertGreaterEqual(len(tracked["status_history"]), 1)

    def test_clerk_override_status_and_audit_log(self) -> None:
        ov_resp = self.client.post(
            "/api/clerk/petitions/CL-2044/override",
            headers={"X-Role": "clerk"},
            json={"department": "Sanitation", "urgency": "Medium", "note": "Verified by clerk"},
        )
        self.assertEqual(ov_resp.status_code, 200)
        self.assertEqual(ov_resp.get_json()["dept"], "Sanitation")
        self.assertFalse(ov_resp.get_json()["needs_human_review"])

        audit_resp = self.client.get("/api/clerk/petitions/CL-2044/audit", headers={"X-Role": "clerk"})
        self.assertEqual(audit_resp.status_code, 200)
        actions = [a["action_type"] for a in audit_resp.get_json()["audit_logs"]]
        self.assertIn("clerk_override", actions)

        # Invalid token must be rejected
        bad_auth = self.client.get(
            "/api/clerk/petitions", headers={"Authorization": "Bearer wrong-token"}
        )
        self.assertEqual(bad_auth.status_code, 403)

    def test_hotspots_duplicates_and_analytics_forecast_separation(self) -> None:
        hs = self.client.get("/api/hotspots")
        self.assertEqual(hs.status_code, 200)
        self.assertGreaterEqual(len(hs.get_json()["hotspots"]), 5)

        dups = self.client.get("/api/duplicates")
        self.assertEqual(dups.status_code, 200)
        self.assertGreaterEqual(len(dups.get_json()["duplicate_groups"]), 1)

        an = self.client.get("/api/analytics")
        self.assertEqual(an.status_code, 200)
        body = an.get_json()
        self.assertIn("actual_statistics", body)
        self.assertIn("forecast_results", body)
        self.assertTrue(body["forecast_results"]["is_forecast"])
        self.assertGreaterEqual(body["actual_statistics"]["total_petitions"], 220)

    def test_ocr_endpoint_with_valid_image_mocked_tesseract(self) -> None:
        img = Image.new("RGB", (120, 40), color=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)

        with patch("ai.ocr_service.OcrService.extract_text") as mock_ocr:
            mock_ocr.return_value = MagicMock(text="No water in Adyar", backend="tesseract (eng)", pages_processed=1)
            resp = self.client.post(
                "/api/ocr",
                data={"file": (buf, "complaint.png")},
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get_json()["text"], "No water in Adyar")


if __name__ == "__main__":
    unittest.main(verbosity=2)
