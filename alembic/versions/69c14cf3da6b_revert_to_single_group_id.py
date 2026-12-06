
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


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    task_columns = {
        col["name"] for col in inspector.get_columns("tasks")
    }

    user_columns = {
        col["name"] for col in inspector.get_columns("users")
    }

    # 1. Убираем старые внешние ключи исполнителя.
    for fk in inspector.get_foreign_keys("tasks"):
        if (
            "assigned_to" in (fk.get("constrained_columns") or [])
            or "assigned_to_telegram_id"
            in (fk.get("constrained_columns") or [])
        ):
            if fk.get("name"):
                op.drop_constraint(
                    fk["name"], "tasks", type_="foreignkey"
                )

    # 2. Преобразуем assigned_to (users.id)
    # в assigned_to_telegram_id (users.telegram_id).
    if "assigned_to" in task_columns:
        bind.execute(sa.text("""
            ALTER TABLE tasks
            ALTER COLUMN assigned_to TYPE BIGINT
        """))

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

    elif "assigned_to_telegram_id" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column(
                "assigned_to_telegram_id",
                sa.BigInteger(),
                nullable=True,
            ),
        )

    # 3. Проверяем уникальность telegram_id.
    # Если ограничения нет, создаём его.
    unique_constraints = {
        c["name"]
        for c in inspector.get_unique_constraints("users")
    }

    unique_indexes = {
        i["name"]
        for i in inspector.get_indexes("users")
        if i.get("unique")
    }

    telegram_is_unique = any(
        c.get("column_names") == ["telegram_id"]
        for c in inspector.get_unique_constraints("users")
    ) or any(
        i.get("column_names") == ["telegram_id"]
        for i in inspector.get_indexes("users")
        if i.get("unique")
    )

    if not telegram_is_unique:
        op.create_unique_constraint(
            "users_telegram_id_key",
            "users",
            ["telegram_id"],
        )

    # 4. Создаём внешний ключ на telegram_id.
    op.create_foreign_key(
        "tasks_assigned_to_telegram_id_fkey",
        "tasks",
        "users",
        ["assigned_to_telegram_id"],
        ["telegram_id"],
    )

    # 5. group_id в users должен существовать.
    if "group_id" not in user_columns:
        op.add_column(
            "users",
            sa.Column("group_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "users_group_id_fkey",
            "users",
            "groups",
            ["group_id"],
            ["id"],
        )


def downgrade() -> None:
    bind = op.get_bind()

    inspector = sa.inspect(bind)

    # Убираем связь по telegram_id.
    for fk in inspector.get_foreign_keys("tasks"):
        if "assigned_to_telegram_id" in (
            fk.get("constrained_columns") or []
        ):
            if fk.get("name"):
                op.drop_constraint(
                    fk["name"], "tasks", type_="foreignkey"
                )

    # Восстанавливаем старую связь по users.id.
    bind.execute(sa.text("""
        ALTER TABLE tasks
        ADD COLUMN assigned_to INTEGER
    """))

    bind.execute(sa.text("""
        UPDATE tasks AS t
        SET assigned_to = u.id
        FROM users AS u
        WHERE t.assigned_to_telegram_id = u.telegram_id
    """))

    op.create_foreign_key(
        "tasks_assigned_to_fkey",
        "tasks",
        "users",
        ["assigned_to"],
        ["id"],
    )

    op.drop_column("tasks", "assigned_to_telegram_id")
