"""add enterprise saas tables and user 2fa/theme columns

Revision ID: 0004_enterprise_features
Revises: 0003_governance_settings
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_enterprise_features"
down_revision = "0003_governance_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    user_cols = {c["name"] for c in inspector.get_columns("users")}

    with op.batch_alter_table("users") as batch:
        if "totp_secret" not in user_cols:
            batch.add_column(sa.Column("totp_secret", sa.String(length=64), nullable=True))
        if "totp_enabled" not in user_cols:
            batch.add_column(sa.Column("totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "theme_preference" not in user_cols:
            batch.add_column(sa.Column("theme_preference", sa.String(length=12), nullable=False, server_default="light"))

    if "notifications" not in existing:
        op.create_table(
            "notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("kind", sa.String(length=30), nullable=False, server_default="info"),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("link", sa.String(length=200), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
        op.create_index("ix_notifications_is_read", "notifications", ["is_read"])

    if "pinned_charts" not in existing:
        op.create_table(
            "pinned_charts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("chart_spec", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_pinned_charts_user_id", "pinned_charts", ["user_id"])

    if "scheduled_jobs" not in existing:
        op.create_table(
            "scheduled_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("model_id", sa.Integer(), sa.ForeignKey("model_registry.id", ondelete="SET NULL"), nullable=True),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("job_type", sa.String(length=30), nullable=False),
            sa.Column("cadence", sa.String(length=20), nullable=False, server_default="weekly"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_run_at", sa.DateTime(), nullable=True),
            sa.Column("last_status", sa.String(length=30), nullable=True),
            sa.Column("last_message", sa.Text(), nullable=True),
            sa.Column("next_run_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_scheduled_jobs_user_id", "scheduled_jobs", ["user_id"])
        op.create_index("ix_scheduled_jobs_dataset_id", "scheduled_jobs", ["dataset_id"])

    if "api_keys" not in existing:
        op.create_table(
            "api_keys",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("key_prefix", sa.String(length=20), nullable=False),
            sa.Column("key_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("scopes", sa.JSON(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_api_keys_user_id", "api_keys", ["user_id"])
        op.create_index("ix_api_keys_key_prefix", "api_keys", ["key_prefix"])
        op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)

    if "workspace_invites" not in existing:
        op.create_table(
            "workspace_invites",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False, server_default="viewer"),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("invited_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("accepted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_workspace_invites_workspace_id", "workspace_invites", ["workspace_id"])
        op.create_index("ix_workspace_invites_email", "workspace_invites", ["email"])
        op.create_index("ix_workspace_invites_token_hash", "workspace_invites", ["token_hash"], unique=True)


def downgrade() -> None:
    for tbl in ("workspace_invites", "api_keys", "scheduled_jobs", "pinned_charts", "notifications"):
        op.drop_table(tbl)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("theme_preference")
        batch.drop_column("totp_enabled")
        batch.drop_column("totp_secret")
