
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
    inspector = sa.inspect(bind)

    tables = set(inspector.get_table_names())

    if "tasks" not in tables:
        raise RuntimeError(
            "Migration stopped: tasks table does not exist"
        )

    columns = {
        column["name"]
        for column in inspector.get_columns("tasks")
    }

    # Добавляем только отсутствующие столбцы.
    additions = [
        ("due_date", sa.Date(), True, None),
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
                    server_default=sa.text(default) if default else None,
                ),
            )

    # Проверяем, что модель может использовать новое поле исполнителя.
    inspector = sa.inspect(bind)
    columns = {
        column["name"]
        for column in inspector.get_columns("tasks")
    }

    if (
        "assigned_to_telegram_id" not in columns
        and "assigned_to" in columns
    ):
        raise RuntimeError(
            "Migration stopped: tasks still has assigned_to "
            "instead of assigned_to_telegram_id. "
            "No existing task data was changed."
        )

    if "assigned_to_telegram_id" not in columns:
        raise RuntimeError(
            "Migration stopped: assigned_to_telegram_id is missing. "
            "No existing task data was changed."
        )


def downgrade():
    # Не удаляем столбцы: в них могут появиться новые данные.
    pass
