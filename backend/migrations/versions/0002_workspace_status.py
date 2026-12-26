"""add workspace status

Revision ID: 0002_workspace_status
Revises: 0001_workspace_roles
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0002_workspace_status"
down_revision = "0001_workspace_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(sa.Column("status", sa.String(length=20), nullable=False,
                                   server_default="active"))


def downgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_column("status")
