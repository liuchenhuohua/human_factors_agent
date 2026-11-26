"""Add distributed leases to background jobs.

Revision ID: 20261126_0003
Revises: 20261123_0002
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "20261126_0003"
down_revision: str | None = "20261123_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("background_jobs")}
    additions = {
        "kind": sa.Column("kind", sa.Text(), nullable=False, server_default=""),
        "lease_owner": sa.Column("lease_owner", sa.Text(), nullable=True),
        "lease_token": sa.Column(
            "lease_token", sa.Integer(), nullable=False, server_default="0"
        ),
        "lease_expires_at": sa.Column("lease_expires_at", sa.Text(), nullable=True),
        "heartbeat_at": sa.Column("heartbeat_at", sa.Text(), nullable=True),
    }
    for name, column in additions.items():
        if name not in columns:
            op.add_column("background_jobs", column)

    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, payload FROM background_jobs WHERE kind = ''")
    ).mappings().all()
    for row in rows:
        try:
            kind = str(json.loads(row["payload"])["kind"])
        except (KeyError, TypeError, ValueError):
            continue
        connection.execute(
            sa.text("UPDATE background_jobs SET kind = :kind WHERE id = :id"),
            {"kind": kind, "id": row["id"]},
        )

    indexes = {
        index["name"] for index in sa.inspect(op.get_bind()).get_indexes("background_jobs")
    }
    if "background_jobs_claimable" not in indexes:
        op.create_index(
            "background_jobs_claimable",
            "background_jobs",
            ["kind", "status", "lease_expires_at", "created_at"],
        )


def downgrade() -> None:
    indexes = {
        index["name"] for index in sa.inspect(op.get_bind()).get_indexes("background_jobs")
    }
    if "background_jobs_claimable" in indexes:
        op.drop_index("background_jobs_claimable", table_name="background_jobs")
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("background_jobs")
    }
    for name in (
        "heartbeat_at",
        "lease_expires_at",
        "lease_token",
        "lease_owner",
        "kind",
    ):
        if name in columns:
            op.drop_column("background_jobs", name)
