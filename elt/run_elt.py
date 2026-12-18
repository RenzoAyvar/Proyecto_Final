from __future__ import annotations

import argparse
import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("edutrack.elt")


def _write_local(directory: str, name: str, payload: dict) -> str:
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    file_path = path / name
    file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return str(file_path)


def store_raw(mode: str, payload: dict, name: str, bucket: str | None = None) -> str:
    if mode == "local":
        return _write_local(os.environ.get("ELT_LOCAL_DIR", "elt/raw"), name, payload)
    if mode == "s3":
        if not bucket:
            raise ValueError("ELT_S3_BUCKET is required in s3 mode")
        try:
            import boto3
        except ImportError as error:
            raise RuntimeError("boto3 is required for S3 storage") from error
        key = f"raw/{name}"
        boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=json.dumps(payload, default=str).encode("utf-8"))
        return f"s3://{bucket}/{key}"
    raise ValueError("ELT mode must be 'local' or 's3'")


def extract(engine: Engine) -> dict:
    with engine.connect() as connection:
        def rows(query: str):
            return [dict(row._mapping) for row in connection.execute(text(query))]

        return {
            "students": rows("SELECT id, student_code, display_name, is_active FROM academic.students"),
            "teachers": rows("SELECT id, display_name, is_active FROM academic.teachers"),
            "periods": rows("SELECT id, code, name, start_date, end_date FROM academic.periods"),
            "courses": rows("SELECT id, code, name, period_id, teacher_id, is_active FROM academic.courses"),
            "enrollments": rows("SELECT id, student_id, course_id, is_active FROM academic.enrollments"),
            "evaluations": rows("SELECT id, course_id, period_id, code, name, weight, is_mandatory, is_active FROM academic.evaluations"),
            "grades": rows("SELECT id, enrollment_id, course_id, evaluation_id, score FROM academic.grades"),
        }


def transform(payload: dict) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    errors: list[dict] = []
    scores: dict[str, list[Decimal]] = {}
    for grade in payload["grades"]:
        try:
            score = Decimal(str(grade["score"]))
            if score < 0 or score > 20:
                raise ValueError("score outside 0-20")
            scores.setdefault(str(grade["course_id"]), []).append(score)
        except Exception as error:
            errors.append({"record": str(grade), "error": str(error)})
    for course_id, course_scores in scores.items():
        average = sum(course_scores, Decimal("0")) / Decimal(len(course_scores))
        records.append({
            "course_id": course_id,
            "average_score": str(average.quantize(Decimal("0.01"))),
        })
    return records, errors


def load(engine: Engine, records: list[dict]) -> int:
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS analytics.academic_metrics (
                course_id uuid PRIMARY KEY,
                average_score numeric(4,2) NOT NULL,
                updated_at timestamptz NOT NULL DEFAULT now()
            )
        """))
        count = 0
        for record in records:
            connection.execute(text("""
                INSERT INTO analytics.academic_metrics (course_id, average_score)
                VALUES (:course_id, :average_score)
                ON CONFLICT (course_id) DO UPDATE
                SET average_score = EXCLUDED.average_score, updated_at = now()
            """), {"course_id": record["course_id"], "average_score": record["average_score"]})
            count += 1
    return count


def run(database_url: str, mode: str, bucket: str | None = None) -> dict:
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        extracted = extract(engine)
        run_id = uuid4().hex
        timestamp = datetime.now(timezone.utc).isoformat()
        payload = {"run_id": run_id, "extracted_at": timestamp, "data": extracted}
        raw_name = f"edutrack-{timestamp.replace(':', '').replace('+', '-')}-{run_id}.json"
        raw_location = store_raw(mode, payload, raw_name, bucket)
        records, errors = transform(extracted)
        loaded = load(engine, records)
        summary = {"run_id": run_id, "raw_location": raw_location, "records_loaded": loaded, "errors": len(errors), "idempotent": True}
        logger.info(json.dumps(summary))
        return summary
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EduTrack academic ELT")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--mode", choices=("local", "s3"), default=os.environ.get("ELT_MODE", "local"))
    parser.add_argument("--bucket", default=os.environ.get("ELT_S3_BUCKET"))
    args = parser.parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL or --database-url is required")
    print(json.dumps(run(args.database_url, args.mode, args.bucket), indent=2))


if __name__ == "__main__":
    main()
