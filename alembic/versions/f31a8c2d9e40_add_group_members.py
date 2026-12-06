"""add group_members for multiple groups per user

Revision ID: f31a8c2d9e40
Revises: 69c14cf3da6b
"""

from alembic import op
import sqlalchemy as sa


revision = "f31a8c2d9e40"
down_revision = "69c14cf3da6b"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    tables = set(inspector.get_table_names())

    if "users" not in tables or "groups" not in tables:
        raise RuntimeError(
            "Migration stopped: users or groups table does not exist"
        )

    if "group_members" not in tables:
        op.create_table(
            "group_members",
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True
            ),
            sa.Column(
                "group_id",
                sa.Integer(),
                sa.ForeignKey("groups.id", ondelete="CASCADE"),
                primary_key=True
            )
        )

    inspector = sa.inspect(bind)
    columns = {
        column["name"]
        for column in inspector.get_columns("group_members")
    }

    # Не пытаемся угадывать назначение неизвестных столбцов.
    # Если таблица уже существует, но имеет другую структуру,
    # миграция остановится без удаления данных.
    if not {"user_id", "group_id"}.issubset(columns):
        raise RuntimeError(
            "Migration stopped: existing group_members table "
            "does not contain user_id and group_id. "
            "No existing data was deleted."
        )

    # Проверяем уникальность пары user_id + group_id.
    inspector = sa.inspect(bind)

    primary_key = inspector.get_pk_constraint("group_members")
    primary_columns = set(primary_key.get("constrained_columns") or [])

    unique_pairs = [
        set(item.get("column_names") or [])
        for item in inspector.get_unique_constraints("group_members")
    ]

    pair_is_unique = (
        {"user_id", "group_id"} == primary_columns
        or {"user_id", "group_id"} in unique_pairs
    )

    if not pair_is_unique:
        op.create_unique_constraint(
            "uq_group_members_user_group",
            "group_members",
            ["user_id", "group_id"]
        )

    # Проверяем внешние ключи.
    inspector = sa.inspect(bind)
    foreign_keys = inspector.get_foreign_keys("group_members")

    has_user_fk = any(
        fk.get("constrained_columns") == ["user_id"]
        and fk.get("referred_table") == "users"
        and fk.get("referred_columns") == ["id"]
        for fk in foreign_keys
    )

    has_group_fk = any(
        fk.get("constrained_columns") == ["group_id"]
        and fk.get("referred_table") == "groups"
        and fk.get("referred_columns") == ["id"]
        for fk in foreign_keys
    )

    if not has_user_fk:
        op.create_foreign_key(
            "fk_group_members_user_id_users",
            "group_members",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE"
        )

    if not has_group_fk:
        op.create_foreign_key(
            "fk_group_members_group_id_groups",
            "group_members",
            "groups",
            ["group_id"],
            ["id"],
            ondelete="CASCADE"
        )

    # Переносим старые связи из users.group_id.
    inspector = sa.inspect(bind)
    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    if "group_id" in user_columns:
        bind.execute(
            sa.text("""
                INSERT INTO group_members (user_id, group_id)
                SELECT id, group_id
                FROM users
                WHERE group_id IS NOT NULL
                ON CONFLICT DO NOTHING
            """)
        )


def downgrade():
    # Не удаляем group_members при откате:
    # в ней могут находиться новые связи пользователей с группами.
    pass
