"""revert to single group_id

Revision ID: 69c14cf3da6b
Revises: c41d9e8a7b20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "69c14cf3da6b"
down_revision: Union[str, None] = "c41d9e8a7b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(bind, table_name):
    return {
        column["name"]
        for column in sa.inspect(bind).get_columns(table_name)
    }


def _telegram_id_is_unique(bind):
    inspector = sa.inspect(bind)

    for constraint in inspector.get_unique_constraints("users"):
        if constraint.get("column_names") == ["telegram_id"]:
            return True

    for index in inspector.get_indexes("users"):
        if (
            index.get("unique")
            and index.get("column_names") == ["telegram_id"]
        ):
            return True

    return False


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "tasks" not in tables or "users" not in tables:
        raise RuntimeError(
            "Migration stopped: tasks or users table does not exist"
        )

    task_columns = _columns(bind, "tasks")
    user_columns = _columns(bind, "users")

    if "telegram_id" not in user_columns:
        raise RuntimeError(
            "Migration stopped: users.telegram_id is missing"
        )

    # Если есть только старая колонка — преобразуем её.
    if (
        "assigned_to" in task_columns
        and "assigned_to_telegram_id" not in task_columns
    ):
        for fk in sa.inspect(bind).get_foreign_keys("tasks"):
            if (
                "assigned_to" in (fk.get("constrained_columns") or [])
                and fk.get("name")
            ):
                op.drop_constraint(
                    fk["name"], "tasks", type_="foreignkey"
                )

        # Расширяем тип, чтобы в него помещались Telegram ID.
        op.alter_column(
            "tasks",
            "assigned_to",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=True,
        )

        bind.execute(sa.text("""
            UPDATE tasks AS t
            SET assigned_to = u.telegram_id
            FROM users AS u
            WHERE t.assigned_to = u.id
        """))

        op.alter_column(
            "tasks",
            "assigned_to",
            new_column_name="assigned_to_telegram_id",
            existing_type=sa.BigInteger(),
        )

    # Если обе колонки уже есть — заполняем новую только там,
    # где она ещё пустая. Старую колонку не удаляем.
    elif (
        "assigned_to" in task_columns
        and "assigned_to_telegram_id" in task_columns
    ):
        bind.execute(sa.text("""
            UPDATE tasks AS t
            SET assigned_to_telegram_id = u.telegram_id
            FROM users AS u
            WHERE t.assigned_to_telegram_id IS NULL
              AND t.assigned_to = u.id
        """))

    # Если нет ни одной колонки исполнителя — создаём новую.
    elif "assigned_to_telegram_id" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column(
                "assigned_to_telegram_id",
                sa.BigInteger(),
                nullable=True,
            ),
        )

    # Проверяем уникальность users.telegram_id.
    if not _telegram_id_is_unique(bind):
        op.create_unique_constraint(
            "users_telegram_id_key",
            "users",
            ["telegram_id"],
        )

    # Проверяем, существует ли внешний ключ на Telegram ID.
    task_fks = sa.inspect(bind).get_foreign_keys("tasks")

    has_assignee_fk = any(
        fk.get("constrained_columns") == ["assigned_to_telegram_id"]
        and fk.get("referred_table") == "users"
        and fk.get("referred_columns") == ["telegram_id"]
        for fk in task_fks
    )

    if not has_assignee_fk:
        op.create_foreign_key(
            "fk_tasks_assigned_to_telegram_id_users",
            "tasks",
            "users",
            ["assigned_to_telegram_id"],
            ["telegram_id"],
        )

    # Сохраняем users.group_id для совместимости со старой схемой.
    if "group_id" not in _columns(bind, "users"):
        op.add_column(
            "users",
            sa.Column("group_id", sa.Integer(), nullable=True),
        )

    user_fks = sa.inspect(bind).get_foreign_keys("users")

    has_group_fk = any(
        fk.get("constrained_columns") == ["group_id"]
        and fk.get("referred_table") == "groups"
        and fk.get("referred_columns") == ["id"]
        for fk in user_fks
    )

    if not has_group_fk:
        op.create_foreign_key(
            "fk_users_group_id_groups",
            "users",
            "groups",
            ["group_id"],
            ["id"],
        )


def downgrade() -> None:
    # Не откатываем структуру автоматически:
    # это может повредить уже сохранённые назначения задач.
    pass