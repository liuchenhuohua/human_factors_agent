"""Persist background jobs and progress events.

Revision ID: 20261123_0002
Revises: 20261115_0001
Create Date: 2026-11-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261123_0002"
down_revision: str | None = "20261115_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("background_jobs"):
        op.create_table(
            "background_jobs",
            sa.Column("id", sa.Text(), primary_key=True),
            sa.Column("owner_id", sa.Text(), nullable=False),
            sa.Column("status", sa.Text(), nullable=False),
            sa.Column("created_at", sa.Text(), nullable=False),
            sa.Column("updated_at", sa.Text(), nullable=False),
            sa.Column("payload", sa.Text(), nullable=False),
            sa.ForeignKeyConstraint(["owner_id"], ["user_accounts.id"]),
        )
    _create_index_if_missing(
        "background_jobs_owner_created",
        "background_jobs",
        ["owner_id", "created_at"],
    )
    _create_index_if_missing(
        "background_jobs_status",
        "background_jobs",
        ["status"],
    )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("background_jobs"):
        op.drop_table("background_jobs")


def _create_index_if_missing(
    index_name: str,
    table_name: str,
    columns: list[str],
) -> None:
    indexes = {
        index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table_name)
    }
    if index_name not in indexes:
        op.create_index(index_name, table_name, columns, unique=False)
