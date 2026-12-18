"""Flask REST API blueprint for CivicLens."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from flask import Blueprint, jsonify, request

from ai.analytics_service import compute_analytics, compute_hotspots_and_alerts
from ai.duplicate_detector import DuplicateDetector
from ai.models_registry import get_model_status
from ai.ocr_service import OcrService
from ai.pipeline import CivicLensPipeline
from ai.stt_service import VoiceTranscriptionService
from backend.config import DEPARTMENTS, STATUS_STAGES, URGENCY_LEVELS
from backend.security import (
    mask_pii,
    require_roles,
    resolve_role,
    save_secure_upload,
    validate_petition_input,
)
from database.db import db_session

api_bp = Blueprint("civiclens_api", __name__, url_prefix="/api")

_pipeline = CivicLensPipeline()
_dup_detector = DuplicateDetector()
_ocr_service = OcrService()
_stt_service = VoiceTranscriptionService()


def _next_tracking_id(conn) -> str:
    rows = conn.execute("SELECT tracking_id FROM petitions").fetchall()
    max_num = 2040
    for r in rows:
        tid = str(r["tracking_id"])
        if tid.startswith("CL-"):
            try:
                max_num = max(max_num, int(tid.split("-", 1)[1]))
            except ValueError:
                pass
    return f"CL-{max_num + 1}"


def _serialize_petition(row) -> Dict[str, Any]:
    matching = []
    try:
        matching = json.loads(row["matching_ids"] or "[]")
    except Exception:
        matching = []

    return {
        "id": row["tracking_id"],
        "tracking_id": row["tracking_id"],
        "text": row["raw_text"],
        "raw_text": row["raw_text"],
        "translated_text": row["translated_text"],
        "language": row["language"],
        "input_channel": row["input_channel"],
        "area": row["area"],
        "zone": row["zone"],
        "dept": row["department"],
        "department": row["department"],
        "urg": row["urgency"],
        "urgency": row["urgency"],
        "conf": float(row["confidence"]),
        "confidence": float(row["confidence"]),
        "st": int(row["status_step"]),
        "status_step": int(row["status_step"]),
        "status": row["status"],
        "needs_human_review": bool(row["needs_human_review"]),
        "dup": int(row["duplicate_count"]),
        "duplicate_count": int(row["duplicate_count"]),
        "matching_ids": matching,
        "summary": row["summary"],
        "why": row["explanation"],
        "explanation": row["explanation"],
        "is_escalated": bool(row["is_escalated"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "due_at": row["due_at"],
    }


def _create_petition_record(
    raw_text: str,
    area: str,
    input_channel: str = "text",
    attachment_path: str = "",
    language_hint: str | None = None,
) -> Dict[str, Any]:
    masked_raw = mask_pii(raw_text)
    ai_res = _pipeline.process(masked_raw, area=area)
    if language_hint in ("ta", "en", "mixed"):
        ai_res.language_detected = language_hint

    now = datetime.now(timezone.utc)

    with db_session() as conn:
        # Resolve location (fallback to Velachery if unknown)
        loc_row = conn.execute(
            "SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (area.strip(),)
        ).fetchone()
        if loc_row is None:
            loc_row = conn.execute("SELECT id, name FROM locations ORDER BY id LIMIT 1").fetchone()
        loc_id = int(loc_row["id"])
        area_name = str(loc_row["name"])

        dept_row = conn.execute(
            "SELECT id, sla_hours FROM departments WHERE name = ?", (ai_res.department,)
        ).fetchone()
        if dept_row is None:
            dept_row = conn.execute(
                "SELECT id, sla_hours FROM departments WHERE name = 'Other'"
            ).fetchone()
        dept_id = int(dept_row["id"])
        sla_hours = int(dept_row["sla_hours"])

        # Compare against existing petitions for duplicate detection (never auto-merge)
        candidate_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT p.tracking_id, p.raw_text, p.translated_text,
                       l.name AS area, d.name AS department
                FROM petitions p
                JOIN locations l ON l.id = p.location_id
                JOIN departments d ON d.id = p.department_id
                ORDER BY p.id DESC
                LIMIT 250
                """
            ).fetchall()
        ]
        dup_match = _dup_detector.find_duplicates(
            text=masked_raw,
            translated_text=ai_res.translated_text,
            area=area_name,
            department=ai_res.department,
            existing_rows=candidate_rows,
        )

        tracking_id = _next_tracking_id(conn)
        citizen_code = f"CIT-{tracking_id.split('-')[1]}"
        conn.execute(
            "INSERT OR IGNORE INTO citizens (citizen_code, masked_name, preferred_language, created_at) VALUES (?, ?, ?, ?)",
            (citizen_code, "C*****n", ai_res.language_detected, now.isoformat()),
        )
        citizen_id = conn.execute(
            "SELECT id FROM citizens WHERE citizen_code = ?", (citizen_code,)
        ).fetchone()["id"]

        dup_group_id = None
        if dup_match.matching_ids:
            # Reuse existing group of top match or create a new group
            top_match_tid = dup_match.matching_ids[0]
            existing_grp = conn.execute(
                "SELECT duplicate_group_id FROM petitions WHERE tracking_id = ?", (top_match_tid,)
            ).fetchone()
            if existing_grp and existing_grp["duplicate_group_id"]:
                dup_group_id = int(existing_grp["duplicate_group_id"])
                conn.execute(
                    "UPDATE duplicate_groups SET member_count = member_count + 1 WHERE id = ?",
                    (dup_group_id,),
                )
            else:
                grp_code = f"DUP-{tracking_id.split('-')[1]}"
                conn.execute(
                    """
                    INSERT INTO duplicate_groups (
                        group_code, department_id, location_id, primary_tracking_id,
                        member_count, similarity_score, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        grp_code,
                        dept_id,
                        loc_id,
                        top_match_tid,
                        1 + len(dup_match.matching_ids),
                        dup_match.similarity_score,
                        now.isoformat(),
                    ),
                )
                dup_group_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        due_at = (now + timedelta(hours=sla_hours)).isoformat()
        conn.execute(
            """
            INSERT INTO petitions (
                tracking_id, citizen_id, location_id, department_id,
                raw_text, translated_text, language, input_channel, attachment_path,
                urgency, confidence, status, status_step, needs_human_review,
                duplicate_group_id, duplicate_count, matching_ids,
                summary, explanation, is_escalated,
                created_at, updated_at, due_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Received', 0, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                tracking_id,
                citizen_id,
                loc_id,
                dept_id,
                masked_raw,
                ai_res.translated_text,
                ai_res.language_detected,
                input_channel,
                attachment_path,
                ai_res.urgency,
                ai_res.confidence,
                1 if ai_res.needs_human_review else 0,
                dup_group_id,
                len(dup_match.matching_ids),
                json.dumps(dup_match.matching_ids),
                ai_res.summary,
                ai_res.explanation,
                now.isoformat(),
                now.isoformat(),
                due_at,
            ),
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            """
            INSERT INTO ai_predictions (
                petition_id, predicted_department, predicted_urgency, confidence,
                summary, explanation, language_detected, model_pipeline,
                human_review_required, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pid,
                ai_res.department,
                ai_res.urgency,
                ai_res.confidence,
                ai_res.summary,
                ai_res.explanation,
                ai_res.language_detected,
                f"{ai_res.model_pipeline} + {dup_match.backend}",
                1 if ai_res.needs_human_review else 0,
                now.isoformat(),
            ),
        )
        conn.execute(
            """
            INSERT INTO status_history (petition_id, old_status, new_status, changed_by, note, changed_at)
            VALUES (?, 'Submitted', 'Received', 'CivicLens AI Triage', 'Petition received and analyzed', ?)
            """,
            (pid, now.isoformat()),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (
                petition_id, actor_role, actor_name, action_type,
                previous_value, new_value, details, created_at
            ) VALUES (?, 'system', 'CivicLens AI', 'ai_triage', '', ?, ?, ?)
            """,
            (
                pid,
                f"{ai_res.department} / {ai_res.urgency}",
                f"Confidence {ai_res.confidence:.2f}; matches={dup_match.matching_ids}",
                now.isoformat(),
            ),
        )

        row = conn.execute(
            """
            SELECT p.*, l.name AS area, l.zone, d.name AS department
            FROM petitions p
            JOIN locations l ON l.id = p.location_id
            JOIN departments d ON d.id = p.department_id
            WHERE p.id = ?
            """,
            (pid,),
        ).fetchone()
        payload = _serialize_petition(row)
        payload["similarity_score"] = dup_match.similarity_score
        payload["model_pipeline"] = f"{ai_res.model_pipeline} + {dup_match.backend}"
        return payload


@api_bp.get("/health")
def api_health():
    with db_session() as conn:
        count = conn.execute("SELECT COUNT(*) FROM petitions").fetchone()[0]
    return jsonify(status="ok", petition_count=int(count), models=get_model_status())


@api_bp.post("/classify")
def api_classify():
    """Classify and persist a complaint (backward-compatible with existing frontend)."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    area = (data.get("area") or "Velachery").strip()
    channel = (data.get("input_channel") or "text").strip()
    dry_run = bool(data.get("dry_run", False))

    ok, err = validate_petition_input(text, area)
    if not ok:
        return jsonify(error=err), 400

    if dry_run:
        res = _pipeline.process(mask_pii(text), area=area)
        return jsonify(
            dept=res.department,
            department=res.department,
            urg=res.urgency,
            urgency=res.urgency,
            conf=res.confidence,
            confidence=res.confidence,
            dup=0,
            matching_ids=[],
            why=res.explanation,
            summary=res.summary,
            language=res.language_detected,
            translated_text=res.translated_text,
            needs_human_review=res.needs_human_review,
            model_pipeline=res.model_pipeline,
        )

    created = _create_petition_record(text, area, input_channel=channel)
    return jsonify(created), 201


@api_bp.post("/petitions")
def api_submit_petition():
    """Submit a petition via JSON or multipart/form-data (with optional attachment OCR)."""
    if request.content_type and "multipart/form-data" in request.content_type:
        text = (request.form.get("text") or "").strip()
        area = (request.form.get("area") or "Velachery").strip()
        channel = (request.form.get("input_channel") or "text").strip()
        attachment_path = ""

        uploaded = request.files.get("file")
        if uploaded and uploaded.filename:
            try:
                saved_path = save_secure_upload(uploaded)
                attachment_path = str(saved_path.name)
                if not text:
                    ocr_res = _ocr_service.extract_text(saved_path)
                    text = ocr_res.text
                    channel = "ocr"
            except (ValueError, RuntimeError) as exc:
                return jsonify(error=str(exc)), 400

        ok, err = validate_petition_input(text, area)
        if not ok:
            return jsonify(error=err), 400
        created = _create_petition_record(text, area, input_channel=channel, attachment_path=attachment_path)
        return jsonify(created), 201

    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    area = (data.get("area") or "Velachery").strip()
    ok, err = validate_petition_input(text, area)
    if not ok:
        return jsonify(error=err), 400
    created = _create_petition_record(text, area, input_channel=str(data.get("input_channel") or "text"))
    return jsonify(created), 201


@api_bp.get("/petitions/<tracking_id>/track")
def api_track_petition(tracking_id: str):
    """Citizen tracking endpoint returning status, department, history, and updates."""
    tid = tracking_id.strip().upper()
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT p.*, l.name AS area, l.zone, d.name AS department, d.officer_title
            FROM petitions p
            JOIN locations l ON l.id = p.location_id
            JOIN departments d ON d.id = p.department_id
            WHERE UPPER(p.tracking_id) = ?
            """,
            (tid,),
        ).fetchone()
        if row is None:
            return jsonify(error=f"No petition found with tracking ID '{tid}'."), 404

        history = [
            dict(h)
            for h in conn.execute(
                """
                SELECT old_status, new_status, changed_by, note, changed_at
                FROM status_history
                WHERE petition_id = ?
                ORDER BY id ASC
                """,
                (row["id"],),
            ).fetchall()
        ]
        assign_row = conn.execute(
            """
            SELECT assigned_to, assigned_at, notes
            FROM assignments
            WHERE petition_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (row["id"],),
        ).fetchone()

    data = _serialize_petition(row)
    data["officer_title"] = row["officer_title"]
    data["status_history"] = history
    data["assignment"] = dict(assign_row) if assign_row else None
    return jsonify(data)


@api_bp.post("/ocr")
def api_ocr():
    """Extract text from uploaded image or PDF document using Tesseract OCR / pypdf."""
    uploaded = request.files.get("file")
    try:
        saved_path = save_secure_upload(uploaded)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    try:
        res = _ocr_service.extract_text(saved_path)
        return jsonify(
            text=mask_pii(res.text),
            backend=res.backend,
            pages_processed=res.pages_processed,
            file_name=saved_path.name,
            ocr_extracted=True,
        )
    except FileNotFoundError as exc:
        return jsonify(error=str(exc)), 404
    except ValueError as exc:
        # Distinguish corrupt files from valid scene photos that simply have no text
        msg = str(exc)
        if "no readable text" in msg.lower():
            return jsonify(
                text="",
                backend="attachment-only",
                pages_processed=1,
                file_name=saved_path.name,
                ocr_extracted=False,
                message="Image attached. No readable text detected — please describe the issue below.",
            )
        return jsonify(error=msg), 400
    except RuntimeError as exc:
        return jsonify(
            text="",
            backend="attachment-only",
            pages_processed=1,
            file_name=saved_path.name,
            ocr_extracted=False,
            message=f"Image attached ({exc}). You can still type your complaint and submit.",
        )


@api_bp.post("/voice")
def api_voice():
    """Transcribe Tamil/English voice audio with Whisper and run the triage pipeline."""
    uploaded = request.files.get("file")
    area = (request.form.get("area") or "Velachery").strip()
    lang_hint = (request.form.get("language") or "").strip().lower() or None

    try:
        saved_path = save_secure_upload(uploaded)
        stt_res = _stt_service.transcribe_file(saved_path, language_hint=lang_hint)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 503

    ai_res = _pipeline.process(mask_pii(stt_res.transcript), area=area)
    return jsonify(
        transcript=stt_res.transcript,
        stt_language=stt_res.detected_language,
        stt_backend=stt_res.backend,
        translated_text=ai_res.translated_text,
        dept=ai_res.department,
        urg=ai_res.urgency,
        conf=ai_res.confidence,
        why=ai_res.explanation,
        needs_human_review=ai_res.needs_human_review,
    )


@api_bp.get("/clerk/petitions")
@require_roles("clerk", "officer")
def api_clerk_list_petitions():
    """Clerk dashboard queue with filtering by urgency, review flag, department, or status."""
    flt = (request.args.get("filter") or "All").strip()
    dept = (request.args.get("department") or "").strip()
    area = (request.args.get("area") or "").strip()
    limit = min(500, max(1, int(request.args.get("limit", 500))))

    clauses: List[str] = []
    params: List[Any] = []

    if flt == "Needs review":
        clauses.append("p.needs_human_review = 1")
    elif flt == "Pending":
        clauses.append("p.status != 'Resolved'")
    elif flt in URGENCY_LEVELS:
        clauses.append("p.urgency = ?")
        params.append(flt)
    elif flt in STATUS_STAGES:
        clauses.append("p.status = ?")
        params.append(flt)

    if dept:
        clauses.append("d.name = ?")
        params.append(dept)
    if area:
        clauses.append("l.name = ?")
        params.append(area)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"""
        SELECT p.*, l.name AS area, l.zone, d.name AS department
        FROM petitions p
        JOIN locations l ON l.id = p.location_id
        JOIN departments d ON d.id = p.department_id
        {where_sql}
        ORDER BY
            CASE p.urgency WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
            p.id DESC
        LIMIT ?
    """
    params.append(limit)

    with db_session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return jsonify(petitions=[_serialize_petition(r) for r in rows], count=len(rows))


@api_bp.get("/clerk/petitions/<tracking_id>")
@require_roles("clerk", "officer")
def api_clerk_petition_detail(tracking_id: str):
    tid = tracking_id.strip().upper()
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT p.*, l.name AS area, l.zone, d.name AS department
            FROM petitions p
            JOIN locations l ON l.id = p.location_id
            JOIN departments d ON d.id = p.department_id
            WHERE UPPER(p.tracking_id) = ?
            """,
            (tid,),
        ).fetchone()
        if row is None:
            return jsonify(error=f"Petition '{tid}' not found."), 404

        pred = conn.execute(
            "SELECT * FROM ai_predictions WHERE petition_id = ? ORDER BY id DESC LIMIT 1",
            (row["id"],),
        ).fetchone()
        audits = [
            dict(a)
            for a in conn.execute(
                "SELECT * FROM audit_logs WHERE petition_id = ? ORDER BY id DESC",
                (row["id"],),
            ).fetchall()
        ]
        history = [
            dict(h)
            for h in conn.execute(
                "SELECT * FROM status_history WHERE petition_id = ? ORDER BY id ASC",
                (row["id"],),
            ).fetchall()
        ]

    payload = _serialize_petition(row)
    payload["ai_prediction"] = dict(pred) if pred else None
    payload["audit_logs"] = audits
    payload["status_history"] = history
    return jsonify(payload)


@api_bp.post("/clerk/petitions/<tracking_id>/override")
@require_roles("clerk", "officer")
def api_clerk_override(tracking_id: str):
    """Manual clerk correction of AI department/urgency prediction with audit log."""
    tid = tracking_id.strip().upper()
    data = request.get_json(silent=True) or {}
    new_dept = (data.get("department") or data.get("dept") or "").strip()
    new_urg = (data.get("urgency") or data.get("urg") or "").strip()
    note = (data.get("note") or "Clerk reviewed and confirmed routing.").strip()
    actor = (data.get("actor") or "Government Clerk").strip()
    role = resolve_role()
    if role == "citizen":
        role = "clerk"

    if new_dept not in DEPARTMENTS:
        return jsonify(error=f"Invalid department '{new_dept}'."), 400
    if new_urg not in URGENCY_LEVELS:
        return jsonify(error=f"Invalid urgency '{new_urg}'."), 400

    now_iso = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT p.*, d.name AS department
            FROM petitions p
            JOIN departments d ON d.id = p.department_id
            WHERE UPPER(p.tracking_id) = ?
            """,
            (tid,),
        ).fetchone()
        if row is None:
            return jsonify(error=f"Petition '{tid}' not found."), 404

        dept_row = conn.execute(
            "SELECT id, officer_title FROM departments WHERE name = ?", (new_dept,)
        ).fetchone()
        new_step = max(int(row["status_step"]), 1)
        new_status = STATUS_STAGES[new_step]
        prev_val = f"{row['department']} / {row['urgency']}"
        new_val = f"{new_dept} / {new_urg}"

        conn.execute(
            """
            UPDATE petitions
            SET department_id = ?, urgency = ?, confidence = 1.0,
                needs_human_review = 0, status = ?, status_step = ?, updated_at = ?
            WHERE id = ?
            """,
            (dept_row["id"], new_urg, new_status, new_step, now_iso, row["id"]),
        )
        conn.execute(
            """
            INSERT INTO assignments (petition_id, department_id, assigned_to, assigned_by, notes, assigned_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (row["id"], dept_row["id"], dept_row["officer_title"], actor, note, now_iso),
        )
        conn.execute(
            """
            INSERT INTO status_history (petition_id, old_status, new_status, changed_by, note, changed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (row["id"], row["status"], new_status, actor, note, now_iso),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (
                petition_id, actor_role, actor_name, action_type,
                previous_value, new_value, details, created_at
            ) VALUES (?, ?, ?, 'clerk_override', ?, ?, ?, ?)
            """,
            (row["id"], role, actor, prev_val, new_val, note, now_iso),
        )

        updated = conn.execute(
            """
            SELECT p.*, l.name AS area, l.zone, d.name AS department
            FROM petitions p
            JOIN locations l ON l.id = p.location_id
            JOIN departments d ON d.id = p.department_id
            WHERE p.id = ?
            """,
            (row["id"],),
        ).fetchone()
    payload = _serialize_petition(updated)
    payload["assigned_to"] = dept_row["officer_title"]
    return jsonify(payload)


@api_bp.post("/clerk/petitions/<tracking_id>/assign")
@require_roles("clerk", "officer")
def api_clerk_assign(tracking_id: str):
    tid = tracking_id.strip().upper()
    data = request.get_json(silent=True) or {}
    assigned_to = (data.get("assigned_to") or "").strip()
    dept_name = (data.get("department") or "").strip()
    notes = (data.get("notes") or "Assigned via clerk dashboard.").strip()
    now_iso = datetime.now(timezone.utc).isoformat()

    with db_session() as conn:
        row = conn.execute("SELECT * FROM petitions WHERE UPPER(tracking_id) = ?", (tid,)).fetchone()
        if row is None:
            return jsonify(error=f"Petition '{tid}' not found."), 404

        if dept_name:
            dept_row = conn.execute("SELECT id, officer_title FROM departments WHERE name = ?", (dept_name,)).fetchone()
            if dept_row is None:
                return jsonify(error=f"Unknown department '{dept_name}'."), 400
            dept_id = int(dept_row["id"])
            officer = assigned_to or dept_row["officer_title"]
        else:
            dept_id = int(row["department_id"])
            officer = assigned_to or "Department Officer"

        new_step = max(int(row["status_step"]), 1)
        new_status = STATUS_STAGES[new_step]
        conn.execute(
            "UPDATE petitions SET department_id = ?, status = ?, status_step = ?, updated_at = ? WHERE id = ?",
            (dept_id, new_status, new_step, now_iso, row["id"]),
        )
        conn.execute(
            "INSERT INTO assignments (petition_id, department_id, assigned_to, assigned_by, notes, assigned_at) VALUES (?, ?, ?, 'Clerk Desk', ?, ?)",
            (row["id"], dept_id, officer, notes, now_iso),
        )
        conn.execute(
            "INSERT INTO audit_logs (petition_id, actor_role, actor_name, action_type, previous_value, new_value, details, created_at) VALUES (?, 'clerk', 'Clerk Desk', 'assign', ?, ?, ?, ?)",
            (row["id"], row["status"], new_status, f"Assigned to {officer}", now_iso),
        )
    return jsonify(ok=True, tracking_id=tid, assigned_to=officer, status=new_status)


@api_bp.post("/clerk/petitions/<tracking_id>/status")
@require_roles("clerk", "officer")
def api_clerk_update_status(tracking_id: str):
    tid = tracking_id.strip().upper()
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    note = (data.get("note") or "Status updated by official.").strip()
    actor = (data.get("actor") or "Department Officer").strip()

    if new_status not in STATUS_STAGES:
        return jsonify(error=f"Status must be one of {STATUS_STAGES}."), 400

    new_step = STATUS_STAGES.index(new_status)
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        row = conn.execute("SELECT * FROM petitions WHERE UPPER(tracking_id) = ?", (tid,)).fetchone()
        if row is None:
            return jsonify(error=f"Petition '{tid}' not found."), 404

        conn.execute(
            "UPDATE petitions SET status = ?, status_step = ?, updated_at = ? WHERE id = ?",
            (new_status, new_step, now_iso, row["id"]),
        )
        conn.execute(
            "INSERT INTO status_history (petition_id, old_status, new_status, changed_by, note, changed_at) VALUES (?, ?, ?, ?, ?, ?)",
            (row["id"], row["status"], new_status, actor, note, now_iso),
        )
        conn.execute(
            "INSERT INTO audit_logs (petition_id, actor_role, actor_name, action_type, previous_value, new_value, details, created_at) VALUES (?, 'officer', ?, 'status_update', ?, ?, ?, ?)",
            (row["id"], actor, row["status"], new_status, note, now_iso),
        )
    return jsonify(ok=True, tracking_id=tid, status=new_status, status_step=new_step)


@api_bp.get("/clerk/petitions/<tracking_id>/audit")
@require_roles("clerk", "officer")
def api_petition_audit(tracking_id: str):
    tid = tracking_id.strip().upper()
    with db_session() as conn:
        row = conn.execute("SELECT id FROM petitions WHERE UPPER(tracking_id) = ?", (tid,)).fetchone()
        if row is None:
            return jsonify(error=f"Petition '{tid}' not found."), 404
        logs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM audit_logs WHERE petition_id = ? ORDER BY id DESC", (row["id"],)
            ).fetchall()
        ]
    return jsonify(tracking_id=tid, audit_logs=logs)


@api_bp.get("/duplicates")
def api_duplicates():
    with db_session() as conn:
        groups = conn.execute(
            """
            SELECT dg.*, d.name AS department, l.name AS area
            FROM duplicate_groups dg
            JOIN departments d ON d.id = dg.department_id
            JOIN locations l ON l.id = dg.location_id
            ORDER BY dg.member_count DESC, dg.id DESC
            """
        ).fetchall()
        result = []
        for g in groups:
            members = [
                r["tracking_id"]
                for r in conn.execute(
                    "SELECT tracking_id FROM petitions WHERE duplicate_group_id = ?", (g["id"],)
                ).fetchall()
            ]
            item = dict(g)
            item["member_ids"] = members
            result.append(item)
    return jsonify(duplicate_groups=result)


@api_bp.get("/hotspots")
def api_hotspots():
    with db_session() as conn:
        return jsonify(compute_hotspots_and_alerts(conn))


@api_bp.post("/alerts/<area>/escalate")
@require_roles("clerk", "officer")
def api_escalate_area(area: str):
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        loc = conn.execute("SELECT id, name FROM locations WHERE LOWER(name) = LOWER(?)", (area.strip(),)).fetchone()
        if loc is None:
            return jsonify(error=f"Area '{area}' not found."), 404
        cur = conn.execute(
            """
            UPDATE petitions
            SET is_escalated = 1, updated_at = ?
            WHERE location_id = ? AND status != 'Resolved'
            """,
            (now_iso, loc["id"]),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (petition_id, actor_role, actor_name, action_type, previous_value, new_value, details, created_at)
            VALUES (NULL, 'officer', 'Duty Officer', 'area_escalation', '', ?, ?, ?)
            """,
            (loc["name"], f"Escalated {cur.rowcount} active petitions in {loc['name']}", now_iso),
        )
    return jsonify(ok=True, area=loc["name"], escalated=True, escalated_count=int(cur.rowcount))


@api_bp.get("/analytics")
def api_analytics():
    with db_session() as conn:
        return jsonify(compute_analytics(conn))
