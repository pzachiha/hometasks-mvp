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

    if "tasks" not in sa.inspect(bind).get_table_names():
        raise RuntimeError("Migration stopped: tasks table does not exist")

    additions = [
        ("due_date", sa.Date(), True, None),
        ("recurrence_unit", sa.String(length=16), False, sa.text("'week'")),
        ("recurrence_interval", sa.Integer(), False, sa.text("1")),
        ("weekdays", sa.JSON(), False, sa.text("'[]'::json")),
        ("auto_rotate", sa.Boolean(), False, sa.text("false")),
    ]

    for name, column_type, nullable, default in additions:
        current_columns = {
            column["name"] for column in sa.inspect(bind).get_columns("tasks")
        }

        if name not in current_columns:
            op.add_column(
                "tasks",
                sa.Column(
                    name,
                    column_type,
                    nullable=nullable,
                    server_default=default,
                ),
            )


def downgrade():
    # Не удаляем столбцы, чтобы не потерять данные.
    pass