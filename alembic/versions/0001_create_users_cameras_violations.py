"""create users cameras violations

Revision ID: 0001
Revises: 
Create Date: 2026-11-24 17:26:24.411493
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('cameras',
    sa.Column('camera_id', sa.Uuid(), nullable=False),
    sa.Column('label', sa.String(length=100), nullable=False),
    sa.Column('location', sa.String(length=200), nullable=False),
    sa.Column('stream_url', sa.String(length=500), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'inactive')", name=op.f('ck_cameras_status')),
    sa.PrimaryKeyConstraint('camera_id', name=op.f('pk_cameras'))
    )
    op.create_table('users',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('admin', 'supervisor', 'field_worker')", name=op.f('ck_users_role')),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('violations',
    sa.Column('violation_id', sa.Uuid(), nullable=False),
    sa.Column('camera_id', sa.Uuid(), nullable=False),
    sa.Column('violation_type', sa.String(length=30), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('evidence_ref', sa.String(length=500), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('reviewed_by', sa.Uuid(), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('review_note', sa.Text(), nullable=True),
    sa.CheckConstraint("(status = 'new' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR (status <> 'new' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)", name=op.f('ck_violations_review_consistency')),
    sa.CheckConstraint("status IN ('new', 'confirmed', 'false_alarm')", name=op.f('ck_violations_status')),
    sa.CheckConstraint("violation_type IN ('missing_ppe', 'zone_entry', 'fall_indicator')", name=op.f('ck_violations_violation_type')),
    sa.CheckConstraint('confidence >= 0 AND confidence <= 1', name=op.f('ck_violations_confidence_range')),
    sa.ForeignKeyConstraint(['camera_id'], ['cameras.camera_id'], name=op.f('fk_violations_camera_id_cameras')),
    sa.ForeignKeyConstraint(['created_by'], ['users.user_id'], name=op.f('fk_violations_created_by_users')),
    sa.ForeignKeyConstraint(['reviewed_by'], ['users.user_id'], name=op.f('fk_violations_reviewed_by_users')),
    sa.PrimaryKeyConstraint('violation_id', name=op.f('pk_violations'))
    )
    op.create_index('ix_violations_camera_id', 'violations', ['camera_id'], unique=False)
    op.create_index('ix_violations_occurred_at', 'violations', ['occurred_at'], unique=False)
    op.create_index('ix_violations_status', 'violations', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_violations_status', table_name='violations')
    op.drop_index('ix_violations_occurred_at', table_name='violations')
    op.drop_index('ix_violations_camera_id', table_name='violations')
    op.drop_table('violations')
    op.drop_table('users')
    op.drop_table('cameras')
