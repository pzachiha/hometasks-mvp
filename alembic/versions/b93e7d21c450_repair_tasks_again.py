
"""repair missing task columns

Revision ID: b93e7d21c450
Revises: a82f6c91d340
"""

from alembic import op


revision = "b93e7d21c450"
down_revision = "a82f6c91d340"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE tasks
        ADD COLUMN IF NOT EXISTS due_date DATE
    """)

    op.execute("""
        ALTER TABLE tasks
        ADD COLUMN IF NOT EXISTS recurrence_unit
        VARCHAR(16) NOT NULL DEFAULT 'week'
    """)

    op.execute("""
        ALTER TABLE tasks
        ADD COLUMN IF NOT EXISTS recurrence_interval
        INTEGER NOT NULL DEFAULT 1
    """)

    op.execute("""
        ALTER TABLE tasks
        ADD COLUMN IF NOT EXISTS weekdays
        JSON NOT NULL DEFAULT '[]'
    """)

    op.execute("""
        ALTER TABLE tasks
        ADD COLUMN IF NOT EXISTS auto_rotate
        BOOLEAN NOT NULL DEFAULT FALSE
    """)


def downgrade():
    # Не удаляем столбцы с данными при откате.
    pass
