"""training profiles: which subjects a technician is trained in

Revision ID: a1c5e8f20b44
Revises: 9e4b7c2d5a33
"""
from alembic import op
import sqlalchemy as sa


revision = 'a1c5e8f20b44'
down_revision = '9e4b7c2d5a33'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('training_profiles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('subjects', sa.JSON(), nullable=False),
    sa.Column('is_default', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.add_column('users', sa.Column('training_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_users_training', 'users', 'training_profiles', ['training_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint('fk_users_training', 'users', type_='foreignkey')
    op.drop_column('users', 'training_id')
    op.drop_table('training_profiles')
