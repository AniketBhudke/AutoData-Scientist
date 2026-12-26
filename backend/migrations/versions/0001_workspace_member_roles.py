"""add workspace member roles and status

Revision ID: 0001_workspace_roles
Revises:
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0001_workspace_roles"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("workspace_members") as batch:
        batch.add_column(sa.Column("role", sa.String(length=20), nullable=False,
                                   server_default="analyst"))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False,
                                   server_default=sa.true()))
        batch.add_column(sa.Column("created_at", sa.DateTime(), nullable=False,
                                   server_default=sa.text("CURRENT_TIMESTAMP")))


def downgrade() -> None:
    with op.batch_alter_table("workspace_members") as batch:
        batch.drop_column("created_at")
        batch.drop_column("is_active")
        batch.drop_column("role")
