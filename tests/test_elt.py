from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from elt.run_elt import store_raw, transform


def test_transform_aggregates_courses_and_reports_invalid_scores() -> None:
    payload = {
        "grades": [
            {"course_id": "course-1", "score": "15.50"},
            {"course_id": "course-1", "score": "18.00"},
            {"course_id": "course-2", "score": "21.00"},
        ]
    }
    records, errors = transform(payload)
    assert records == [{"course_id": "course-1", "average_score": "16.75"}]
    assert len(errors) == 1


def test_local_raw_storage_is_reproducible_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ELT_LOCAL_DIR", str(tmp_path))
    payload = {"run_id": "test", "data": {"students": [{"student_code": "DEMO-1"}]}}
    location = store_raw("local", payload, "raw-test.json")
    path = Path(location)
    assert path.exists()
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "test"
