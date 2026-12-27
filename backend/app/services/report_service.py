"""Authentic CSV & PDF report export service with full provenance and limitations."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.services.data_service import list_datasets, list_experiments, list_predictions
from app.services.ml_service import STAGE5_LIMITATIONS


def generate_csv_report(session: Session, scope: str = "overview", model_version: str = "random_forest_cls_v1") -> tuple[str, bytes]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

    writer.writerow(["# Workshop Machine Failure Forecaster — Authentic Data Report"])
    writer.writerow(["# Generated UTC", now_utc])
    writer.writerow(["# Scope", scope])
    writer.writerow(["# Requested Model Version", model_version])
    writer.writerow(["# Limitations", STAGE5_LIMITATIONS])
    writer.writerow([])

    if scope == "models":
        writer.writerow([
            "experiment_name", "model_version", "task_type", "precision", "recall",
            "f1_score", "false_alarms_per_day", "prediction_lead_time_hours",
            "rul_mae_hours", "rul_rmse_hours", "test_scope",
        ])
        for e in list_experiments(session):
            writer.writerow([
                e["experiment_name"], e["model_version"], e["task_type"], e["precision"],
                e["recall"], e["f1_score"], e["false_alarms_per_day"],
                e["prediction_lead_time_hours"], e["rul_mae_hours"], e["rul_rmse_hours"],
                e["test_scope"],
            ])
        fname = f"wmff_models_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    elif scope == "provenance":
        writer.writerow(["dataset_key", "name", "version", "status", "source_url", "license", "archive_sha256"])
        for d in list_datasets(session):
            writer.writerow([
                d["dataset_key"], d["name"], d["version"], d["status"],
                d["source_url"], d["license_name"], d["archive_sha256"],
            ])
        fname = f"wmff_provenance_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    else:
        writer.writerow([
            "machine_code", "run_code", "failure_documented", "damage_type", "model_version",
            "risk_level", "risk_score", "anomaly_score", "is_anomaly", "predicted_rul_hours",
            "rul_validated", "snapshot_id", "source_member_path", "source_file_sha256", "measured_at",
        ])
        for p in list_predictions(session):
            writer.writerow([
                p["machine_code"], p["run_code"], p["failure_documented"], p["damage_type"],
                p["model_version"], p["risk_level"], p["risk_score"], p["anomaly_score"],
                p["is_anomaly"], p["predicted_rul_hours"], p["rul_validated"],
                p["snapshot_id"], p["source_member_path"], p["source_file_sha256"], p["measured_at"],
            ])
        fname = f"wmff_overview_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"

    return fname, buf.getvalue().encode("utf-8")


def generate_pdf_report(session: Session, scope: str = "overview", model_version: str = "random_forest_cls_v1") -> tuple[str, bytes]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="Workshop Machine Failure Forecaster Report")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph("Workshop Machine Failure Forecaster", styles["Title"]))
    story.append(Paragraph(f"Report Scope: <b>{scope}</b> | Model: <b>{model_version}</b> | Generated UTC: {now_utc}", styles["Normal"]))
    story.append(Spacer(1, 10))
    story.append(Paragraph("<b>Provenance & Limitations:</b> " + STAGE5_LIMITATIONS, styles["BodyText"]))
    story.append(Spacer(1, 12))

    datasets = list_datasets(session)
    nasa = next((d for d in datasets if d["dataset_key"] == "nasa_ims"), None)
    if nasa:
        story.append(Paragraph(
            f"<b>Primary Dataset:</b> {nasa['name']} ({nasa['source_url']})<br/>"
            f"<b>Archive SHA-256:</b> {nasa['archive_sha256']}",
            styles["BodyText"],
        ))
        story.append(Spacer(1, 10))

    if scope == "models":
        data = [["Experiment", "Prec", "Rec", "F1", "FA/d", "Lead(h)", "MAE(h)"]]
        for e in list_experiments(session):
            data.append([
                e["experiment_name"],
                str(e["precision"] if e["precision"] is not None else "-"),
                str(e["recall"] if e["recall"] is not None else "-"),
                str(e["f1_score"] if e["f1_score"] is not None else "-"),
                str(e["false_alarms_per_day"] if e["false_alarms_per_day"] is not None else "-"),
                str(e["prediction_lead_time_hours"] if e["prediction_lead_time_hours"] is not None else "-"),
                str(e["rul_mae_hours"] if e["rul_mae_hours"] is not None else "-"),
            ])
        col_widths = [180, 48, 48, 48, 52, 56, 56]
    elif scope == "provenance":
        data = [["Key", "Status", "License", "SHA-256 (prefix)"]]
        for d in datasets:
            data.append([d["dataset_key"], d["status"], (d["license_name"] or "")[:36], (d["archive_sha256"] or "-")[:20]])
        col_widths = [110, 130, 160, 110]
    else:
        data = [["Bearing", "Doc Fail", "Alert", "Risk", "RUL (h)", "Timestamp"]]
        for p in list_predictions(session):
            rul_txt = f"{p['predicted_rul_hours']}*" if p["failure_documented"] else "Unvalidated"
            data.append([
                p["machine_code"],
                p["damage_type"] or "No",
                p["risk_level"],
                str(p["risk_score"]),
                rul_txt,
                (p["measured_at"] or "")[:19],
            ])
        col_widths = [76, 110, 62, 54, 72, 114]

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#101B2D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(tbl)

    doc.build(story)
    fname = f"wmff_{scope}_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.pdf"
    return fname, buf.getvalue()
