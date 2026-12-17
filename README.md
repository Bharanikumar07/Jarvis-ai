# CivicLens — AI Citizen Petition Triage & Tracking

AI-powered citizen grievance and petition triage system built independently in `pettion/civiclens/` alongside (and completely separate from) JARVIS.

## Features Implemented

- **Preserved Frontend (`index.html`, `css/style.css`, `js/app.js`)**: Existing Tamil/English UI, interactive hero lens, citizen intake & tracking, clerk desk, Leaflet + OpenStreetMap hotspot map (with SVG fallback), and outcomes analytics connected to the Flask REST API.
- **SQLite Database (`database/db.py`, `database/seed.py`)**: 9 relational tables (`citizens`, `departments`, `locations`, `petitions`, `assignments`, `status_history`, `duplicate_groups`, `ai_predictions`, `audit_logs`) seeded automatically with **220+ synthetic Tamil, English, and Tanglish petitions** using fictional citizen details.
- **AI Triage Pipeline (`ai/`)**:
  - 8 departments: `Water Supply`, `Electricity`, `Roads and Transportation`, `Sanitation`, `Public Health`, `Public Safety`, `Municipal Administration`, `Other`.
  - 4 urgency levels: `Critical`, `High`, `Medium`, `Low`.
  - Low-confidence predictions (`< 60%`) automatically route to clerk review (`needs_human_review = true`).
  - Location-aware duplicate detection (`ai/duplicate_detector.py`) that groups matching IDs without ever auto-merging.
  - Whisper (`faster-whisper`) Tamil/English voice transcription (`POST /api/voice`) and Tesseract OCR + `pypdf` document extraction (`POST /api/ocr`).
  - Honest runtime status reporting at `GET /api/health` (clearly distinguishes live HuggingFace/Tesseract/Whisper inference from built-in fallbacks).
- **Security & Human Review (`backend/security.py`)**: PII masking (phone/email/Aadhaar), input validation, secure upload checks, clerk override & audit trails, and role-based header checks (`X-Role` / `Authorization`).

---

## Setup & Startup (Windows 11)

CivicLens runs completely independently from JARVIS:

```powershell
cd "C:\Users\bharani kumar gv\OneDrive\Desktop\Jarvis\pettion\civiclens"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open in your browser:
- Main app: `http://127.0.0.1:5000`
- With in-page assistant docked: `http://127.0.0.1:5000/?jarvis`

*(Optional: to enable live HuggingFace weights for `IndicBERT`, `IndicTrans2`, and `multilingual-e5`, install `transformers`, `sentence-transformers`, and `torch`, and set `CIVICLENS_ENABLE_HF_MODELS=1` in `.env`.)*

---

## Running Tests

```powershell
cd "C:\Users\bharani kumar gv\OneDrive\Desktop\Jarvis\pettion\civiclens"
python -m unittest discover -s tests -v
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full database schema and REST API reference.
