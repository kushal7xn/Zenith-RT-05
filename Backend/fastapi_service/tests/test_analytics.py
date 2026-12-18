from pathlib import Path
import runpy

from app.core.analytics import ESCALATION_ORDER, evidence_ids_for, weekly_metrics
from app.core.config import parse_cors_origins


def test_empty_week():
    report = weekly_metrics(0, 0, [], [], [])
    assert report["week_over_week_delta"] == 0
    assert report["issues"] == report["severities"] == []


def test_weekly_counts():
    taxonomy = [{"issue_type_id": i, "issue_type": str(i)} for i in range(12)]
    report = weekly_metrics(66, 70, [(2, "ok")], taxonomy, [(i, "ok") for i in range(12)])
    assert report["week_over_week_delta"] == -4
    assert report["severities"] == [{"severity": "critical", "count": 2}]
    assert [item["count"] for item in report["issues"]] == list(range(11, 1, -1))
    assert weekly_metrics(None, 0, [], [], [])["week_over_week_delta"] is None


def test_evidence():
    assert evidence_ids_for(None) == evidence_ids_for(" ; ") == []
    assert evidence_ids_for(" A ; ; B;") == ["A", "B"]


def test_escalation_order():
    assert ESCALATION_ORDER.split(",") == [
        "safety_flag.desc.nullslast", "escalate.desc.nullslast", "confidence.desc.nullslast"
    ]


def test_department_routing():
    import pandas as pd

    route = runpy.run_path(str(Path(__file__).resolve().parents[3] / "ai/department_router.py"))["route"]
    rows = pd.DataFrame({"issue_type_id": ["IT10", "other"], "severity": ["low", "high"]})
    result = route(rows, {"IT10": {"department": "Facilities"}})
    assert result.department.tolist() == ["Facilities", "Store Ops"]
    assert result.safety_flag.tolist() == [True, False]
    assert result.escalate.all()


def test_cors_loopback_aliases():
    assert parse_cors_origins("http://localhost:3000") == [
        "http://localhost:3000", "http://127.0.0.1:3000"
    ]
    assert parse_cors_origins("https://example.org") == ["https://example.org"]
