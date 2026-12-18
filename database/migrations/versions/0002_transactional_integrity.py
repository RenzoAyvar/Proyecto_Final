"""Enforce transactional academic and profile integrity.

Revision ID: 0002_transactional_integrity
Revises: 0001_identity_academic
"""

from typing import Sequence

from alembic import op


revision: str = "0002_transactional_integrity"
down_revision: str | None = "0001_identity_academic"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION identity.assert_user_profile_role(p_user_id uuid)
        RETURNS void
        LANGUAGE plpgsql
        AS $$
        DECLARE
            v_user_role identity.user_role;
            has_student_profile boolean;
            has_teacher_profile boolean;
        BEGIN
            SELECT role
            INTO v_user_role
            FROM identity.users
            WHERE id = p_user_id
            FOR NO KEY UPDATE;

            IF NOT FOUND THEN
                RETURN;
            END IF;

            SELECT EXISTS (
                SELECT 1 FROM academic.students WHERE user_id = p_user_id
            ) INTO has_student_profile;
            SELECT EXISTS (
                SELECT 1 FROM academic.teachers WHERE user_id = p_user_id
            ) INTO has_teacher_profile;

            IF (v_user_role = 'admin' AND (has_student_profile OR has_teacher_profile))
                OR (v_user_role = 'teacher' AND (has_student_profile OR NOT has_teacher_profile))
                OR (v_user_role = 'student' AND (has_teacher_profile OR NOT has_student_profile))
            THEN
                RAISE EXCEPTION 'User role and academic profile are inconsistent'
                    USING ERRCODE = 'check_violation',
                          CONSTRAINT = 'ck_users_role_profile';
            END IF;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION identity.enforce_user_profile_role()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_TABLE_SCHEMA = 'identity' THEN
                IF TG_OP = 'DELETE' THEN
                    PERFORM identity.assert_user_profile_role(OLD.id);
                ELSE
                    PERFORM identity.assert_user_profile_role(NEW.id);
                END IF;
            ELSIF TG_OP = 'INSERT' THEN
                PERFORM identity.assert_user_profile_role(NEW.user_id);
            ELSIF TG_OP = 'DELETE' THEN
                PERFORM identity.assert_user_profile_role(OLD.user_id);
            ELSE
                PERFORM identity.assert_user_profile_role(OLD.user_id);
                IF NEW.user_id IS DISTINCT FROM OLD.user_id THEN
                    PERFORM identity.assert_user_profile_role(NEW.user_id);
                END IF;
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    for schema, table, trigger in (
        ("identity", "users", "trg_users_profile_role"),
        ("academic", "students", "trg_students_profile_role"),
        ("academic", "teachers", "trg_teachers_profile_role"),
    ):
        op.execute(
            f"""
            CREATE CONSTRAINT TRIGGER {trigger}
            AFTER INSERT OR UPDATE OR DELETE ON {schema}.{table}
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION identity.enforce_user_profile_role()
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM identity.users AS users
                LEFT JOIN academic.students AS students ON students.user_id = users.id
                LEFT JOIN academic.teachers AS teachers ON teachers.user_id = users.id
                WHERE (users.role = 'admin' AND (students.id IS NOT NULL OR teachers.id IS NOT NULL))
                   OR (users.role = 'teacher' AND (students.id IS NOT NULL OR teachers.id IS NULL))
                   OR (users.role = 'student' AND (teachers.id IS NOT NULL OR students.id IS NULL))
            ) THEN
                RAISE EXCEPTION 'Existing user roles and academic profiles are inconsistent';
            END IF;
        END;
        $$
        """
    )

    op.execute(
        """
        CREATE FUNCTION academic.serialize_evaluation_writes()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            -- One transaction-scoped lock serializes evaluation writers before row locks.
            PERFORM pg_advisory_xact_lock(1162104148, 1);
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_evaluations_serialize_writes
        BEFORE INSERT OR UPDATE OR DELETE ON academic.evaluations
        FOR EACH STATEMENT
        EXECUTE FUNCTION academic.serialize_evaluation_writes()
        """
    )

    op.execute(
        """
        CREATE FUNCTION academic.assert_evaluation_weight_total(
            p_course_id uuid,
            p_period_id uuid
        )
        RETURNS void
        LANGUAGE plpgsql
        AS $$
        DECLARE
            total_weight numeric;
        BEGIN
            UPDATE academic.courses AS course
            SET name = course.name
            WHERE course.id = p_course_id AND course.period_id = p_period_id;

            IF NOT FOUND THEN
                RETURN;
            END IF;

            SELECT COALESCE(SUM(weight), 0.00)
            INTO total_weight
            FROM academic.evaluations
            WHERE course_id = p_course_id
              AND period_id = p_period_id
              AND is_active;

            IF total_weight <> 100.00 THEN
                RAISE EXCEPTION 'Active evaluation weights must total 100.00'
                    USING ERRCODE = 'check_violation',
                          CONSTRAINT = 'ck_evaluations_course_period_weight_total';
            END IF;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION academic.enforce_evaluation_weight_total()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP IN ('UPDATE', 'DELETE') THEN
                PERFORM academic.assert_evaluation_weight_total(OLD.course_id, OLD.period_id);
            END IF;
            IF TG_OP IN ('INSERT', 'UPDATE') THEN
                PERFORM academic.assert_evaluation_weight_total(NEW.course_id, NEW.period_id);
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_evaluations_weight_total
        AFTER INSERT OR UPDATE OR DELETE ON academic.evaluations
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW
        EXECUTE FUNCTION academic.enforce_evaluation_weight_total()
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM academic.evaluations
                WHERE is_active
                GROUP BY course_id, period_id
                HAVING SUM(weight) <> 100.00
            ) THEN
                RAISE EXCEPTION 'Existing active evaluation weights do not total 100.00';
            END IF;
        END;
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_evaluations_weight_total ON academic.evaluations")
    op.execute("DROP FUNCTION academic.enforce_evaluation_weight_total()")
    op.execute("DROP FUNCTION academic.assert_evaluation_weight_total(uuid, uuid)")
    op.execute("DROP TRIGGER trg_evaluations_serialize_writes ON academic.evaluations")
    op.execute("DROP FUNCTION academic.serialize_evaluation_writes()")

    op.execute("DROP TRIGGER trg_teachers_profile_role ON academic.teachers")
    op.execute("DROP TRIGGER trg_students_profile_role ON academic.students")
    op.execute("DROP TRIGGER trg_users_profile_role ON identity.users")
    op.execute("DROP FUNCTION identity.enforce_user_profile_role()")
    op.execute("DROP FUNCTION identity.assert_user_profile_role(uuid)")
