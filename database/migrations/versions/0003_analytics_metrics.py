from alembic import op

revision = "0003_analytics_metrics"
down_revision = "0002_transactional_integrity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS analytics.academic_metrics (
            course_id uuid PRIMARY KEY,
            average_score numeric(4,2) NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def downgrade():
    op.execute("DROP TABLE IF EXISTS analytics.academic_metrics")
