"""repair missing task schedule columns

Revision ID: a82f6c91d340
Revises: f31a8c2d9e40
"""

from alembic import op
import sqlalchemy as sa


revision = "a82f6c91d340"
down_revision = "f31a8c2d9e40"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()

    if "tasks" not in sa.inspect(bind).get_table_names():
        raise RuntimeError(
            "Migration stopped: tasks table does not exist"
        )

    additions = [
        ("due_date", sa.Date(), True, None),
        ("recurrence_unit", sa.String(length=16), False, sa.text("'week'")),
        ("recurrence_interval", sa.Integer(), False, sa.text("1")),
        ("weekdays", sa.JSON(), False, sa.text("'[]'::json")),
        ("auto_rotate", sa.Boolean(), False, sa.text("false")),
    ]

    for name, column_type, nullable, default in additions:
        current_columns = {
            column["name"]
            for column in sa.inspect(bind).get_columns("tasks")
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

    task_columns = {
        column["name"]
        for column in sa.inspect(bind).get_columns("tasks")
    }

    if "assigned_to_telegram_id" not in task_columns:
        raise RuntimeError(
            "Migration stopped: tasks.assigned_to_telegram_id is missing. "
            "Existing data was not deleted."
        )


def downgrade():
    # Не удаляем столбцы, в которых могут находиться данные.
    pass