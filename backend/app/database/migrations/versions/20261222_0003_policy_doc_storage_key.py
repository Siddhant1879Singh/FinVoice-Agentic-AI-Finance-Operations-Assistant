"""Add storage_key, content_type, and file_size to policy_documents.

Revision ID: 20261222_0003
Revises: 20261222_0002
Create Date: 2026-12-22 23:35:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261222_0003"
down_revision: Union[str, None] = "20261222_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("policy_documents", sa.Column("storage_key", sa.Text(), nullable=True))
    op.add_column("policy_documents", sa.Column("content_type", sa.String(length=120), nullable=True))
    op.add_column("policy_documents", sa.Column("file_size", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("policy_documents", "file_size")
    op.drop_column("policy_documents", "content_type")
    op.drop_column("policy_documents", "storage_key")
