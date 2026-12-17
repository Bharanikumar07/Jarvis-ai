"""Synthetic dataset generator (220+ Tamil, English, and Tanglish petitions)."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from backend.config import LOCATIONS_CATALOG, STATUS_STAGES
from database.db import db_session, init_db

# Canonical demo petitions matching the frontend preview IDs first (CL-2041..CL-2046)
_FEATURED_PETITIONS = [
    (
        "CL-2041",
        "No water in Velachery 2nd street for 4 days",
        "No water in Velachery 2nd street for 4 days",
        "en",
        "Velachery",
        "Water Supply",
        "High",
        0.93,
        2,
        "Supply outage affecting Velachery 2nd street for four days.",
        "Phrases 'no water' and '4 days' indicate prolonged Water Supply disruption.",
    ),
    (
        "CL-2042",
        "Live wire hanging near T. Nagar bus stop after rain",
        "Live wire hanging near T. Nagar bus stop after rain",
        "en",
        "T. Nagar",
        "Electricity",
        "Critical",
        0.96,
        1,
        "Exposed live electrical wire near T. Nagar bus stop after rain.",
        "Keywords 'live wire' and 'rain' signal immediate electrocution hazard.",
    ),
    (
        "CL-2043",
        "Pothole outside Adyar signal causing skids",
        "Pothole outside Adyar signal causing skids",
        "en",
        "Adyar",
        "Roads and Transportation",
        "Medium",
        0.88,
        1,
        "Road pothole near Adyar signal causing two-wheeler skids.",
        "Road surface damage with skid/accident risk for Roads and Transportation.",
    ),
    (
        "CL-2044",
        "Something smells and the street looks bad",
        "Something smells and the street looks bad",
        "en",
        "Tambaram",
        "Sanitation",
        "Low",
        0.46,
        0,
        "Vague street odor complaint in Tambaram.",
        "Vague wording. Confidence is below 60%, flagged for clerk review.",
    ),
    (
        "CL-2045",
        "குப்பை அகற்றப்படவில்லை ஒரு வாரமாக",
        "Garbage has not been cleared for one week",
        "ta",
        "Anna Nagar",
        "Sanitation",
        "High",
        0.87,
        1,
        "Uncollected garbage in Anna Nagar for one week.",
        "Tamil phrase 'குப்பை அகற்றப்படவில்லை' (garbage not cleared) with 'ஒரு வாரமாக' (1 week).",
    ),
    (
        "CL-2046",
        "Streetlights not working on Tambaram main road",
        "Streetlights not working on Tambaram main road",
        "en",
        "Tambaram",
        "Electricity",
        "Medium",
        0.90,
        3,
        "Streetlight outage along Tambaram main road.",
        "Repeated lighting failure on main road routed to Electricity.",
    ),
]

_TEMPLATES = [
    ("Water Supply", "High", "en", "No drinking water supply in {area} {street} since {days} days", "No drinking water supply in {area} {street} since {days} days", 0.91),
    ("Water Supply", "Critical", "en", "Contaminated brown sewage mixing into drinking water pipeline at {area}", "Contaminated brown sewage mixing into drinking water pipeline at {area}", 0.95),
    ("Water Supply", "High", "ta", "{area} பகுதியில் {days} நாட்களாக குடிநீர் வரவில்லை", "Drinking water has not come in {area} area for {days} days", 0.89),
    ("Water Supply", "Medium", "mixed", "{area} {street} la water pressure romba low ah iruku", "Water pressure is very low in {area} {street}", 0.78),
    ("Electricity", "Critical", "en", "Sparking transformer and burning smell near {area} school gate", "Sparking transformer and burning smell near {area} school gate", 0.96),
    ("Electricity", "High", "en", "Frequent power cut for 8 hours daily in {area} {street}", "Frequent power cut for 8 hours daily in {area} {street}", 0.89),
    ("Electricity", "Medium", "ta", "{area} தெருவில் மின் விளக்கு எரியவில்லை", "Streetlight is not working on {area} street", 0.86),
    ("Roads and Transportation", "High", "en", "Deep pothole near {area} bus stop causing bike accidents", "Deep pothole near {area} bus stop causing bike accidents", 0.90),
    ("Roads and Transportation", "Medium", "ta", "{area} முக்கிய சாலை மிகவும் சேதமடைந்துள்ளது", "{area} main road is heavily damaged", 0.84),
    ("Roads and Transportation", "Low", "en", "Faded zebra crossing markings outside {area} park", "Faded zebra crossing markings outside {area} park", 0.81),
    ("Sanitation", "High", "en", "Overflowing storm drain and garbage pile outside {area} market", "Overflowing storm drain and garbage pile outside {area} market", 0.90),
    ("Sanitation", "Medium", "ta", "{area} தெருவில் கழிவுநீர் தேங்கி துர்நாற்றம் வீசுகிறது", "Sewage is stagnating with foul smell on {area} street", 0.87),
    ("Public Health", "Critical", "en", "Dengue mosquito breeding in stagnant water behind {area} hospital", "Dengue mosquito breeding in stagnant water behind {area} hospital", 0.94),
    ("Public Health", "High", "ta", "{area} பகுதியில் கொசு தொல்லை மற்றும் காய்ச்சல் பரவல்", "Mosquito menace and fever spread in {area} area", 0.88),
    ("Public Safety", "Critical", "en", "Open uncovered manhole on flooded road in {area} {street}", "Open uncovered manhole on flooded road in {area} {street}", 0.96),
    ("Public Safety", "High", "en", "Broken traffic signal and reckless speeding at {area} junction", "Broken traffic signal and reckless speeding at {area} junction", 0.88),
    ("Municipal Administration", "Medium", "en", "Delay of 3 weeks in birth certificate correction at {area} ward office", "Delay of 3 weeks in birth certificate correction at {area} ward office", 0.83),
    ("Municipal Administration", "Low", "en", "Request for property tax receipt update in {area} zone", "Request for property tax receipt update in {area} zone", 0.80),
    ("Other", "Low", "en", "Need clarity on local community hall booking timings in {area}", "Need clarity on local community hall booking timings in {area}", 0.52),
    ("Other", "Low", "mixed", "{area} side la issue iruku please check pannunga", "There is an issue near {area}, please check", 0.44),
]

_STREETS = ["1st Main Road", "2nd Cross Street", "Gandhi Nagar", "Bazaar Road", "Lake View Road", "Station Road"]
_FICTIONAL_NAMES = [
    "Karthik R.", "Meena S.", "Aravind N.", "Priya K.", "Suresh V.",
    "Divya M.", "Ramesh P.", "Kavitha L.", "Vikram T.", "Anitha D.",
]


def seed_database(target_count: int = 220, db_path: Optional[Path] = None) -> int:
    """Populate SQLite with 220+ synthetic petitions if empty. Returns total petition count."""
    init_db(db_path)

    with db_session(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) FROM petitions").fetchone()[0]
        if existing >= target_count:
            return int(existing)

        if existing > 0:
            return int(existing)

        rng = random.Random(2026)
        now = datetime.now(timezone.utc)

        dept_rows = {r["name"]: (r["id"], r["sla_hours"]) for r in conn.execute("SELECT id, name, sla_hours FROM departments")}
        loc_rows = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM locations")}

        # Create fictional citizens
        citizen_ids = []
        for idx, name in enumerate(_FICTIONAL_NAMES, start=1):
            code = f"CIT-{1000 + idx}"
            parts = name.split()
            masked = " ".join(p[0] + "*" * max(1, len(p) - 1) for p in parts)
            conn.execute(
                "INSERT INTO citizens (citizen_code, masked_name, preferred_language, created_at) VALUES (?, ?, ?, ?)",
                (code, masked, "ta" if idx % 3 == 0 else "en", now.isoformat()),
            )
            citizen_ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        # Insert featured records CL-2041 .. CL-2046
        created_petitions = []
        for i, feat in enumerate(_FEATURED_PETITIONS):
            tid, raw_text, trans_text, lang, area, dept, urg, conf, st_step, summary, why = feat
            dept_id, sla_hours = dept_rows[dept]
            loc_id = loc_rows[area]
            created_at = now - timedelta(hours=36 - i * 4)
            due_at = created_at + timedelta(hours=sla_hours)
            status = STATUS_STAGES[st_step]
            needs_review = 1 if conf < 0.60 else 0
            is_escalated = 1 if (urg in ("Critical", "High") and st_step < 3 and now > due_at) else 0

            conn.execute(
                """
                INSERT INTO petitions (
                    tracking_id, citizen_id, location_id, department_id,
                    raw_text, translated_text, language, input_channel,
                    urgency, confidence, status, status_step, needs_human_review,
                    duplicate_count, summary, explanation, is_escalated,
                    created_at, updated_at, due_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'text', ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    citizen_ids[i % len(citizen_ids)],
                    loc_id,
                    dept_id,
                    raw_text,
                    trans_text,
                    lang,
                    urg,
                    conf,
                    status,
                    st_step,
                    needs_review,
                    summary,
                    why,
                    is_escalated,
                    created_at.isoformat(),
                    created_at.isoformat(),
                    due_at.isoformat(),
                ),
            )
            pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            created_petitions.append((pid, tid, dept_id, loc_id, urg, created_at))
            _insert_prediction_and_history(conn, pid, dept, urg, conf, summary, why, lang, status, created_at)

        # Generate remaining synthetic petitions up to target_count (e.g., 220 total)
        loc_names = [loc["name"] for loc in LOCATIONS_CATALOG]
        for idx in range(len(_FEATURED_PETITIONS), target_count):
            tid = f"CL-{2041 + idx}"
            dept, urg, lang, raw_tpl, trans_tpl, base_conf = _TEMPLATES[idx % len(_TEMPLATES)]
            area = loc_names[idx % len(loc_names)]
            street = _STREETS[idx % len(_STREETS)]
            days = (idx % 6) + 2

            raw_text = raw_tpl.format(area=area, street=street, days=days)
            trans_text = trans_tpl.format(area=area, street=street, days=days)
            conf = round(max(0.35, min(0.98, base_conf + rng.uniform(-0.06, 0.04))), 2)
            needs_review = 1 if conf < 0.60 else 0

            # Spread timestamps over the last 21 days for meaningful trend/forecast analytics
            age_hours = rng.randint(2, 21 * 24)
            created_at = now - timedelta(hours=age_hours)
            dept_id, sla_hours = dept_rows[dept]
            loc_id = loc_rows[area]
            due_at = created_at + timedelta(hours=sla_hours)

            # Weight recent complaints toward Received/Assigned and older toward Resolved
            if age_hours > 120:
                st_step = rng.choices([1, 2, 3], weights=[15, 25, 60])[0]
            elif age_hours > 36:
                st_step = rng.choices([0, 1, 2, 3], weights=[20, 35, 30, 15])[0]
            else:
                st_step = rng.choices([0, 1, 2], weights=[50, 35, 15])[0]

            status = STATUS_STAGES[st_step]
            is_escalated = 1 if (urg in ("Critical", "High") and st_step < 3 and now > due_at) else 0
            channel = "voice" if (lang == "ta" and idx % 4 == 0) else ("ocr" if idx % 11 == 0 else "text")
            summary = f"{dept} complaint reported in {area} ({urg} urgency)."
            why = f"Classified into {dept} ({int(conf * 100)}% confidence) based on {lang.upper()} complaint context."

            conn.execute(
                """
                INSERT INTO petitions (
                    tracking_id, citizen_id, location_id, department_id,
                    raw_text, translated_text, language, input_channel,
                    urgency, confidence, status, status_step, needs_human_review,
                    duplicate_count, summary, explanation, is_escalated,
                    created_at, updated_at, due_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    citizen_ids[idx % len(citizen_ids)],
                    loc_id,
                    dept_id,
                    raw_text,
                    trans_text,
                    lang,
                    channel,
                    urg,
                    conf,
                    status,
                    st_step,
                    needs_review,
                    summary,
                    why,
                    is_escalated,
                    created_at.isoformat(),
                    created_at.isoformat(),
                    due_at.isoformat(),
                ),
            )
            pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            created_petitions.append((pid, tid, dept_id, loc_id, urg, created_at))
            _insert_prediction_and_history(conn, pid, dept, urg, conf, summary, why, lang, status, created_at)

        # Create realistic duplicate groups (same department + same location) without auto-merging
        buckets: dict[tuple[int, int], list[tuple[int, str, datetime]]] = {}
        for pid, tid, dept_id, loc_id, _urg, cat in created_petitions:
            buckets.setdefault((dept_id, loc_id), []).append((pid, tid, cat))

        group_num = 1
        for (dept_id, loc_id), items in buckets.items():
            if len(items) < 2:
                continue
            subset = items[: min(4, len(items))]
            primary_tid = subset[0][1]
            group_code = f"DUP-{100 + group_num}"
            group_num += 1
            conn.execute(
                """
                INSERT INTO duplicate_groups (
                    group_code, department_id, location_id, primary_tracking_id,
                    member_count, similarity_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (group_code, dept_id, loc_id, primary_tid, len(subset), 0.84, now.isoformat()),
            )
            gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            all_tids = [t for _, t, _ in subset]
            for pid, tid, _ in subset:
                others = [x for x in all_tids if x != tid]
                conn.execute(
                    """
                    UPDATE petitions
                    SET duplicate_group_id = ?, duplicate_count = ?, matching_ids = ?
                    WHERE id = ?
                    """,
                    (gid, len(others), json.dumps(others), pid),
                )

        total = conn.execute("SELECT COUNT(*) FROM petitions").fetchone()[0]
        return int(total)


def _insert_prediction_and_history(
    conn,
    pid: int,
    dept: str,
    urg: str,
    conf: float,
    summary: str,
    why: str,
    lang: str,
    status: str,
    created_at: datetime,
) -> None:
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
            dept,
            urg,
            conf,
            summary,
            why,
            lang,
            "IndicBERT+IndicTrans2+multilingual-e5 (seeded)",
            1 if conf < 0.60 else 0,
            created_at.isoformat(),
        ),
    )
    conn.execute(
        """
        INSERT INTO status_history (petition_id, old_status, new_status, changed_by, note, changed_at)
        VALUES (?, 'Submitted', ?, 'CivicLens System', 'Initial intake recorded', ?)
        """,
        (pid, status, created_at.isoformat()),
    )
    if status != "Received":
        conn.execute(
            """
            INSERT INTO audit_logs (petition_id, actor_role, actor_name, action_type, previous_value, new_value, details, created_at)
            VALUES (?, 'clerk', 'Seed Clerk', 'route_and_assign', 'Received', ?, ?, ?)
            """,
            (pid, status, f"Routed to {dept}", created_at.isoformat()),
        )
