from __future__ import annotations

from uuid import uuid4

def test_analytics_authentication_and_role_restrictions(service_context) -> None:
    context = service_context
    for path in (
        "/api/analytics/summary",
        "/api/analytics/distribution",
        "/api/analytics/by-course",
        "/api/analytics/by-period",
        "/api/analytics/evolution",
    ):
        assert context.analytics.get(path).status_code == 401
    for path in (
        "/api/analytics/summary",
        "/api/analytics/distribution",
        "/api/analytics/by-course",
        "/api/analytics/by-period",
        "/api/analytics/evolution",
    ):
        assert context.analytics.get(path, headers=context.student_headers).status_code == 403


def test_analytics_summary_distribution_filters_and_empty_results(service_context) -> None:
    context = service_context
    summary = context.analytics.get(
        f"/api/analytics/summary?period_id={context.period_id}",
        headers=context.admin_headers,
    )
    assert summary.status_code == 200
    assert summary.json() == {
        "average": 15.0,
        "approval_rate": 100.0,
        "disapproval_rate": 0.0,
        "students_enrolled": 1,
        "grades_count": 1,
    }
    period_summary = context.analytics.get(
        f"/api/analytics/summary?period_id={context.period_id}",
        headers=context.teacher_headers,
    )
    assert period_summary.json()["average"] == 15.0
    assert period_summary.json()["students_enrolled"] == 1
    course_summary = context.analytics.get(
        f"/api/analytics/summary?course_id={context.other_course_id}",
        headers=context.admin_headers,
    )
    assert course_summary.json()["average"] == 8.0
    assert course_summary.json()["approval_rate"] == 0.0
    assert course_summary.json()["disapproval_rate"] == 100.0

    distribution = context.analytics.get(
        f"/api/analytics/distribution?period_id={context.period_id}",
        headers=context.admin_headers,
    )
    assert distribution.json()["distribution"] == {"0-10": 0, "11-15": 1, "16-20": 0}
    filtered = context.analytics.get(
        f"/api/analytics/distribution?course_id={context.course_id}",
        headers=context.admin_headers,
    )
    assert filtered.json()["distribution"] == {"0-10": 0, "11-15": 1, "16-20": 0}
    empty = context.analytics.get(
        f"/api/analytics/summary?course_id={uuid4()}",
        headers=context.admin_headers,
    )
    assert empty.json()["average"] is None
    assert empty.json()["approval_rate"] == empty.json()["disapproval_rate"] == 0
    assert empty.json()["students_enrolled"] == empty.json()["grades_count"] == 0
    empty_distribution = context.analytics.get(
        f"/api/analytics/distribution?course_id={uuid4()}",
        headers=context.admin_headers,
    )
    assert empty_distribution.json()["distribution"] == {"0-10": 0, "11-15": 0, "16-20": 0}
    assert context.analytics.get(
        "/api/analytics/summary?period_id=not-a-uuid",
        headers=context.admin_headers,
    ).status_code == 422
    assert context.analytics.get(
        "/api/analytics/distribution?course_id=not-a-uuid",
        headers=context.admin_headers,
    ).status_code == 422


def test_analytics_course_period_and_evolution_results(service_context) -> None:
    context = service_context
    by_course = context.analytics.get(
        f"/api/analytics/by-course?period_id={context.period_id}",
        headers=context.admin_headers,
    )
    assert by_course.status_code == 200
    assert by_course.json()["items"] == [
        {
            "course_id": str(context.course_id),
            "code": by_course.json()["items"][0]["code"],
            "name": "Owned Course",
            "average": 15.0,
            "grades_count": 1,
        }
    ]
    by_period = context.analytics.get(
        f"/api/analytics/by-period?period_id={context.other_period_id}",
        headers=context.admin_headers,
    )
    assert [item["average"] for item in by_period.json()["items"]] == [8.0]
    scoped_period = context.analytics.get(
        f"/api/analytics/by-period?course_id={context.course_id}",
        headers=context.admin_headers,
    )
    assert [item["average"] for item in scoped_period.json()["items"]] == [15.0]
    assert context.analytics.get(
        f"/api/analytics/by-period?period_id={uuid4()}",
        headers=context.admin_headers,
    ).json()["items"] == []
    evolution = context.analytics.get(
        f"/api/analytics/evolution?course_id={context.course_id}",
        headers=context.teacher_headers,
    )
    assert len(evolution.json()["items"]) == 1
    assert evolution.json()["items"][0]["average"] == 15.0
    assert context.analytics.get(
        f"/api/analytics/by-course?course_id={uuid4()}",
        headers=context.admin_headers,
    ).json()["items"] == []
    assert context.analytics.get(
        f"/api/analytics/evolution?course_id={uuid4()}",
        headers=context.admin_headers,
    ).json()["items"] == []
