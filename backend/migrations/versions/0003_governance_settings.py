"""add model deployment requests and platform settings

Revision ID: 0003_governance_settings
Revises: 0002_workspace_status
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_governance_settings"
down_revision = "0002_workspace_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "model_deployment_requests" not in existing:
        op.create_table(
            "model_deployment_requests",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("model_id", sa.Integer(), sa.ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("requested_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("review_comment", sa.Text(), nullable=True),
            sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_model_deployment_requests_model_id", "model_deployment_requests", ["model_id"])
        op.create_index("ix_model_deployment_requests_dataset_id", "model_deployment_requests", ["dataset_id"])
        op.create_index("ix_model_deployment_requests_status", "model_deployment_requests", ["status"])

    if "platform_settings" not in existing:
        op.create_table(
            "platform_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(length=100), nullable=False, unique=True),
            sa.Column("value", sa.JSON(), nullable=True),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("is_sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_platform_settings_key", "platform_settings", ["key"], unique=True)


def downgrade() -> None:
    op.drop_table("platform_settings")
    op.drop_table("model_deployment_requests")
