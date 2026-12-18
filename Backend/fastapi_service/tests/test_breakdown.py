from app.core.breakdown import summarize


def test_empty():
    assert summarize([], [], [])["issues"] == []


def test_priority_and_week_change():
    weeks = [{"week_start": "2026-03-30", "week_end": "2026-04-05"},
             {"week_start": "2026-04-06", "week_end": "2026-04-12"}]
    row = dict(created_at="2026-04-05T23:45:00+00:00", store_id="A",
               issue_type_id="a", issue_type="A", department="Ops",
               severity="high", safety_flag=False, escalate=True)
    safety = dict(row, issue_type_id="b", safety_flag=True)
    flag = dict(store_id="A", issue_type_id="a", as_of_week_start="2026-04-06")
    data = summarize([row, row, safety], weeks, [flag])
    assert data["issues"][0]["id"] == "b"
    assert data["issues"][1]["stores"] == 1
    assert data["weeks"][0]["high"] == 3
    assert data["changes"][0]["previous"] == 2
    assert data["changes"][0]["current"] == 0
