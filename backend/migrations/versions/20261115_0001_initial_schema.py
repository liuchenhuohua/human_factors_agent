"""Adopt the existing project schema under Alembic management.

Revision ID: 20261115_0001
Revises:
Create Date: 2026-11-15
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261115_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _create_table_if_missing(
        "projects",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "evidence_reviews",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "experiment_plans",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "study_preparations",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "dataset_registries",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "analysis_workspaces",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "recommendation_reports",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "user_accounts",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("password_digest", sa.Text(), nullable=False),
        sa.Column("is_admin", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    _create_table_if_missing(
        "auth_sessions",
        sa.Column("token_digest", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"]),
    )
    _create_index_if_missing("auth_sessions_user_id", "auth_sessions", ["user_id"])
    _create_table_if_missing(
        "project_owners",
        sa.Column("project_id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("claimed_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"]),
    )
    _create_index_if_missing("project_owners_user_id", "project_owners", ["user_id"])


def downgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table_name in (
        "project_owners",
        "auth_sessions",
        "user_accounts",
        "recommendation_reports",
        "analysis_workspaces",
        "dataset_registries",
        "study_preparations",
        "experiment_plans",
        "evidence_reviews",
        "projects",
    ):
        if table_name in existing:
            op.drop_table(table_name)


def _create_table_if_missing(table_name: str, *columns) -> None:
    if not sa.inspect(op.get_bind()).has_table(table_name):
        op.create_table(table_name, *columns)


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
