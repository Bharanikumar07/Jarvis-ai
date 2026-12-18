"""Database-backed analytics, hotspot aggregation, and forecasting for CivicLens."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List


def compute_analytics(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Compute actual DB statistics and a clearly separated 7-day forecast."""
    total = conn.execute("SELECT COUNT(*) FROM petitions").fetchone()[0]
    resolved = conn.execute("SELECT COUNT(*) FROM petitions WHERE status = 'Resolved'").fetchone()[0]
    pending = total - resolved
    needs_review = conn.execute("SELECT COUNT(*) FROM petitions WHERE needs_human_review = 1").fetchone()[0]
    escalated = conn.execute("SELECT COUNT(*) FROM petitions WHERE is_escalated = 1").fetchone()[0]
    dup_groups = conn.execute("SELECT COUNT(*) FROM duplicate_groups").fetchone()[0]
    dup_links = conn.execute("SELECT COALESCE(SUM(duplicate_count), 0) FROM petitions").fetchone()[0]

    # Department breakdown (actual)
    dept_rows = conn.execute(
        """
        SELECT d.name AS department, COUNT(p.id) AS count,
               SUM(CASE WHEN p.status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_count
        FROM departments d
        LEFT JOIN petitions p ON p.department_id = d.id
        GROUP BY d.id, d.name
        ORDER BY count DESC
        """
    ).fetchall()
    by_department = [dict(r) for r in dept_rows]

    # Urgency breakdown (actual)
    urg_map = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for r in conn.execute("SELECT urgency, COUNT(*) AS c FROM petitions GROUP BY urgency"):
        if r["urgency"] in urg_map:
            urg_map[r["urgency"]] = int(r["c"])

    # Daily trend over last 14 days (actual)
    today = datetime.now(timezone.utc).date()
    day_counts: Dict[str, int] = {(today - timedelta(days=offset)).isoformat(): 0 for offset in range(13, -1, -1)}
    rows = conn.execute("SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS c FROM petitions GROUP BY day").fetchall()
    for r in rows:
        day_str = str(r["day"])
        if day_str in day_counts:
            day_counts[day_str] = int(r["c"])

    actual_trend = [{"date": d, "count": c, "is_forecast": False} for d, c in day_counts.items()]

    # Simple linear trend forecast for next 7 days (clearly labeled as predicted)
    ys = [item["count"] for item in actual_trend]
    n = len(ys)
    if n >= 2:
        x_mean = (n - 1) / 2.0
        y_mean = sum(ys) / float(n)
        num = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(ys))
        den = sum((i - x_mean) ** 2 for i in range(n)) or 1.0
        slope = num / den
        intercept = y_mean - slope * x_mean
    else:
        slope = 0.0
        intercept = float(ys[0]) if ys else 0.0

    forecast: List[Dict[str, Any]] = []
    for step in range(1, 8):
        f_date = (today + timedelta(days=step)).isoformat()
        pred_val = max(0, round(intercept + slope * (n - 1 + step)))
        forecast.append({"date": f_date, "predicted_count": pred_val, "is_forecast": True})

    return {
        "actual_statistics": {
            "total_petitions": int(total),
            "pending_petitions": int(pending),
            "resolved_petitions": int(resolved),
            "needs_human_review": int(needs_review),
            "escalated_overdue": int(escalated),
            "duplicate_groups": int(dup_groups),
            "duplicate_links": int(dup_links),
            "by_urgency": urg_map,
            "by_department": by_department,
            "daily_trend": actual_trend,
        },
        "forecast_results": {
            "method": "14-day linear trend extrapolation (prototype forecast)",
            "is_forecast": True,
            "next_7_days": forecast,
        },
    }


def compute_hotspots_and_alerts(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Aggregate location hotspots, overdue cases, and critical escalation alerts from SQLite."""
    now_iso = datetime.now(timezone.utc).isoformat()
    loc_rows = conn.execute(
        """
        SELECT l.id, l.name, l.zone, l.lat, l.lng, l.svg_x, l.svg_y,
               COUNT(p.id) AS total_count,
               SUM(CASE WHEN p.status != 'Resolved' THEN 1 ELSE 0 END) AS active_count,
               SUM(CASE WHEN p.urgency = 'Critical' AND p.status != 'Resolved' THEN 1 ELSE 0 END) AS critical_count,
               SUM(CASE WHEN p.urgency = 'High' AND p.status != 'Resolved' THEN 1 ELSE 0 END) AS high_count,
               SUM(CASE WHEN p.status != 'Resolved' AND p.due_at < ? THEN 1 ELSE 0 END) AS overdue_count,
               SUM(CASE WHEN p.is_escalated = 1 THEN 1 ELSE 0 END) AS escalated_count
        FROM locations l
        LEFT JOIN petitions p ON p.location_id = l.id
        GROUP BY l.id
        ORDER BY (critical_count * 3 + high_count * 2 + active_count) DESC
        """,
        (now_iso,),
    ).fetchall()

    hotspots: List[Dict[str, Any]] = []
    for r in loc_rows:
        top_dept_row = conn.execute(
            """
            SELECT d.name
            FROM petitions p
            JOIN departments d ON d.id = p.department_id
            WHERE p.location_id = ?
            GROUP BY d.id
            ORDER BY COUNT(*) DESC
            LIMIT 1
            """,
            (r["id"],),
        ).fetchone()
        top_dept = top_dept_row["name"] if top_dept_row else "Other"
        crit = int(r["critical_count"] or 0)
        high = int(r["high_count"] or 0)
        if crit > 0:
            severity = "Critical"
        elif high >= 2:
            severity = "High"
        elif int(r["active_count"] or 0) >= 3:
            severity = "Medium"
        else:
            severity = "Low"

        hotspots.append(
            {
                "area": r["name"],
                "zone": r["zone"],
                "lat": r["lat"],
                "lng": r["lng"],
                "svg_x": r["svg_x"],
                "svg_y": r["svg_y"],
                "top_department": top_dept,
                "total_count": int(r["total_count"] or 0),
                "active_count": int(r["active_count"] or 0),
                "critical_count": crit,
                "high_count": high,
                "overdue_count": int(r["overdue_count"] or 0),
                "escalated_count": int(r["escalated_count"] or 0),
                "severity": severity,
            }
        )

    escalated_areas = {
        r["new_value"]
        for r in conn.execute(
            "SELECT DISTINCT new_value FROM audit_logs WHERE action_type = 'area_escalation'"
        ).fetchall()
    }

    alerts = [
        {
            "area": h["area"],
            "department": h["top_department"],
            "severity": h["severity"],
            "active_count": h["active_count"],
            "critical_count": h["critical_count"],
            "overdue_count": h["overdue_count"],
            "escalated": h["area"] in escalated_areas,
            "message": (
                f"{h['active_count']} active petitions ({h['critical_count']} critical, {h['overdue_count']} overdue)."
            ),
        }
        for h in hotspots
        if h["active_count"] > 0
    ]

    return {"hotspots": hotspots, "alerts": alerts}
