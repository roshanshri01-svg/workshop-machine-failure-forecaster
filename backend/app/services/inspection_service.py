"""Smart Inspection Planner service — zero fabricated technician or maintenance history."""

from __future__ import annotations

import math
from typing import Any

from sqlalchemy.orm import Session

from app.services.data_service import list_predictions

RISK_ORDER = {"critical": 4, "high": 3, "moderate": 2, "low": 1, "normal": 0, "inconclusive": 0}


def build_inspection_plan(
    session: Session,
    technician_count: int,
    inspection_duration_minutes: int,
    shift_hours: float,
) -> dict[str, Any]:
    """Prioritize inspections purely from real SQLite model alerts and user assumptions."""
    preds = list_predictions(session)
    if not preds:
        return {"assumptions": {}, "queue": [], "note": "No predictions available in database."}

    # Sort primarily by model risk level, then risk score desc, then documented failure tie-break
    ranked = sorted(
        preds,
        key=lambda p: (
            RISK_ORDER.get(p["risk_level"], 0),
            float(p["risk_score"] or 0.0),
            1 if p["failure_documented"] else 0,
        ),
        reverse=True,
    )

    capacity_per_shift = max(1, math.floor((technician_count * shift_hours * 60.0) / inspection_duration_minutes))

    queue = []
    for idx, p in enumerate(ranked, start=1):
        shift_num = math.ceil(idx / capacity_per_shift)
        if p["risk_level"] == "critical":
            action = "Immediate physical bearing inspection & vibration re-check (verify shaft coupling vs. localized defect)."
            urgency_h = 2.0
        elif p["risk_level"] == "high":
            action = "Priority inspection within current/next shift; inspect housing & lubrication."
            urgency_h = 8.0
        elif p["risk_level"] == "moderate":
            action = "Schedule condition check and continue trend monitoring."
            urgency_h = 24.0
        else:
            action = "Routine monitoring only."
            urgency_h = 72.0

        queue.append({
            "priority_rank": idx,
            "machine_code": p["machine_code"],
            "run_code": p["run_code"],
            "failure_documented": p["failure_documented"],
            "risk_level": p["risk_level"],
            "risk_score": p["risk_score"],
            "predicted_rul_hours": p["predicted_rul_hours"] if p["failure_documented"] else None,
            "urgency_window_hours": urgency_h,
            "estimated_shift": shift_num,
            "recommended_action": action,
            "source_snapshot_id": p["snapshot_id"],
            "is_user_assumption": True,
        })

    return {
        "assumptions": {
            "technician_count": technician_count,
            "inspection_duration_minutes": inspection_duration_minutes,
            "shift_hours": shift_hours,
            "estimated_capacity_per_shift": capacity_per_shift,
            "is_user_assumption": True,
        },
        "note": (
            "Priority order derives from out-of-fold ML alerts on authentic NASA IMS records. "
            "Shift assignments reflect strictly user-entered scheduling assumptions — zero fabricated "
            "technician identities, work orders, or maintenance history records are used."
        ),
        "queue": queue,
    }
