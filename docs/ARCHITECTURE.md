# CivicLens Architecture & API Reference

## 1. Backend Architecture

CivicLens runs independently inside `pettion/civiclens/` using **Flask + SQLite** and modular AI services:

- **`app.py`**: Initializes SQLite (`database/seed.py`), registers the `/api` Flask Blueprint (`backend/routes.py`), and serves the preserved static frontend (`index.html`, `css/style.css`, `js/app.js`).
- **`backend/config.py` & `backend/security.py`**: Manages departments, urgency levels, Chennai location coordinates, input validation, PII masking (`mask_pii`), secure file uploads (`save_secure_upload`), and lightweight role-based access (`require_roles`).
- **`ai/pipeline.py`**: Detects language (`en`, `ta`, `mixed`), translates Tamil/Tanglish via IndicTrans2 (or bilingual glossary fallback), classifies into 8 departments via IndicBERT (or bilingual lexicon fallback), detects 4 urgency levels (`Critical`, `High`, `Medium`, `Low`), generates explanations, and sets `needs_human_review` when confidence `< 0.60`.
- **`ai/duplicate_detector.py`**: Finds similar complaints by text + area without auto-merging, using `multilingual-e5` embeddings when enabled or character-ngram + token cosine similarity fallback.
- **`ai/stt_service.py` & `ai/ocr_service.py`**: Whisper (`faster-whisper`) audio transcription and Tesseract OCR + `pypdf` document extraction with structured error handling.
- **`ai/analytics_service.py`**: Aggregates live SQLite counts, hotspot/overdue escalation alerts, and a clearly separated 7-day linear-trend forecast.

## 2. Database Schema (SQLite)

Tables in `database/civiclens.db`:
- `citizens`
- `departments`
- `locations`
- `petitions`
- `assignments`
- `status_history`
- `duplicate_groups`
- `ai_predictions`
- `audit_logs`

## 3. REST API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service health, petition count, and live model availability status |
| `POST` | `/api/classify` | Classify & save petition (compatible with existing frontend) |
| `POST` | `/api/petitions` | Submit petition via JSON or `multipart/form-data` (with OCR upload) |
| `GET` | `/api/petitions/<tracking_id>/track` | Citizen tracking status, department, and status history |
| `POST` | `/api/ocr` | Extract text from uploaded image or PDF |
| `POST` | `/api/voice` | Transcribe Tamil/English audio via Whisper and run AI triage |
| `GET` | `/api/clerk/petitions` | Clerk queue with filter, department, and area query params |
| `GET` | `/api/clerk/petitions/<tracking_id>` | Full petition detail, AI prediction, and audit trail |
| `POST` | `/api/clerk/petitions/<tracking_id>/override` | Clerk manual correction of department/urgency + audit log |
| `POST` | `/api/clerk/petitions/<tracking_id>/assign` | Assign petition to department & officer |
| `POST` | `/api/clerk/petitions/<tracking_id>/status` | Update status (`Received`, `Assigned`, `In progress`, `Resolved`) |
| `GET` | `/api/clerk/petitions/<tracking_id>/audit` | Audit log entries for a petition |
| `GET` | `/api/duplicates` | Duplicate groups and member tracking IDs |
| `GET` | `/api/hotspots` | Location hotspots (lat/lng + SVG coords) & overdue alerts |
| `POST` | `/api/alerts/<area>/escalate` | Escalate active high/critical complaints in an area |
| `GET` | `/api/analytics` | Actual DB statistics + clearly separated 7-day forecast |
