"""add task schedule fields

Revision ID: c41d9e8a7b20
Revises: <ПОСЛЕДНЯЯ_РЕВИЗИЯ>
Create Date: 2026-12-07 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c41d9e8a7b20'
down_revision = 'b72c89f30dcc'  # <-- ЗАМЕНИ НА ID ПОСЛЕДНЕЙ МИГРАЦИИ!
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('due_date', sa.Date(), nullable=True))
    op.add_column('tasks', sa.Column('recurrence_unit', sa.String(length=16), nullable=False, server_default='week'))
    op.add_column('tasks', sa.Column('recurrence_interval', sa.Integer(), nullable=False, server_default='1'))
    op.add_column('tasks', sa.Column('weekdays', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('tasks', sa.Column('auto_rotate', sa.Boolean(), nullable=False, server_default='false'))


def downgrade() -> None:
    op.drop_column('tasks', 'auto_rotate')
    op.drop_column('tasks', 'weekdays')
    op.drop_column('tasks', 'recurrence_interval')
    op.drop_column('tasks', 'recurrence_unit')
    op.drop_column('tasks', 'due_date')