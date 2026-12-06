"""add task schedule fields

Revision ID: c41d9e8a7b20
Revises: b72c89f30dcc
"""

from alembic import op
import sqlalchemy as sa


revision = "c41d9e8a7b20"
down_revision = "b72c89f30dcc"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    columns = {
        column["name"]
        for column in inspector.get_columns("tasks")
    }

    additions = [
        (
            "due_date",
            sa.Date(),
            True,
            None,
        ),
        (
            "recurrence_unit",
            sa.String(length=16),
            False,
            "'week'",
        ),
        (
            "recurrence_interval",
            sa.Integer(),
            False,
            "1",
        ),
        (
            "weekdays",
            sa.JSON(),
            False,
            "'[]'",
        ),
        (
            "auto_rotate",
            sa.Boolean(),
            False,
            "false",
        ),
    ]

    for name, column_type, nullable, default in additions:
        if name not in columns:
            op.add_column(
                "tasks",
                sa.Column(
                    name,
                    column_type,
                    nullable=nullable,
                    server_default=(
                        sa.text(default) if default else None
                    ),
                ),
            )


def downgrade():
    pass
