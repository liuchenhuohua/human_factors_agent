import sqlalchemy as sa


metadata = sa.MetaData()

projects = sa.Table(
    "projects",
    metadata,
    sa.Column("id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

evidence_reviews = sa.Table(
    "evidence_reviews",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

experiment_plans = sa.Table(
    "experiment_plans",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

study_preparations = sa.Table(
    "study_preparations",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

dataset_registries = sa.Table(
    "dataset_registries",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

analysis_workspaces = sa.Table(
    "analysis_workspaces",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

recommendation_reports = sa.Table(
    "recommendation_reports",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column("payload", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
)

user_accounts = sa.Table(
    "user_accounts",
    metadata,
    sa.Column("id", sa.Text(), primary_key=True),
    sa.Column("email", sa.Text(), nullable=False, unique=True),
    sa.Column("password_digest", sa.Text(), nullable=False),
    sa.Column("is_admin", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.Text(), nullable=False),
)

auth_sessions = sa.Table(
    "auth_sessions",
    metadata,
    sa.Column("token_digest", sa.Text(), primary_key=True),
    sa.Column(
        "user_id",
        sa.Text(),
        sa.ForeignKey("user_accounts.id"),
        nullable=False,
    ),
    sa.Column("expires_at", sa.Text(), nullable=False),
    sa.Column("created_at", sa.Text(), nullable=False),
)
sa.Index("auth_sessions_user_id", auth_sessions.c.user_id)

project_owners = sa.Table(
    "project_owners",
    metadata,
    sa.Column("project_id", sa.Text(), primary_key=True),
    sa.Column(
        "user_id",
        sa.Text(),
        sa.ForeignKey("user_accounts.id"),
        nullable=False,
    ),
    sa.Column("claimed_at", sa.Text(), nullable=False),
)
sa.Index("project_owners_user_id", project_owners.c.user_id)

background_jobs = sa.Table(
    "background_jobs",
    metadata,
    sa.Column("id", sa.Text(), primary_key=True),
    sa.Column(
        "owner_id",
        sa.Text(),
        sa.ForeignKey("user_accounts.id"),
        nullable=False,
    ),
    sa.Column("kind", sa.Text(), nullable=False, server_default=""),
    sa.Column("status", sa.Text(), nullable=False),
    sa.Column("created_at", sa.Text(), nullable=False),
    sa.Column("updated_at", sa.Text(), nullable=False),
    sa.Column("lease_owner", sa.Text(), nullable=True),
    sa.Column("lease_token", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("lease_expires_at", sa.Text(), nullable=True),
    sa.Column("heartbeat_at", sa.Text(), nullable=True),
    sa.Column("payload", sa.Text(), nullable=False),
)
sa.Index(
    "background_jobs_owner_created",
    background_jobs.c.owner_id,
    background_jobs.c.created_at,
)
sa.Index("background_jobs_status", background_jobs.c.status)
sa.Index(
    "background_jobs_claimable",
    background_jobs.c.kind,
    background_jobs.c.status,
    background_jobs.c.lease_expires_at,
    background_jobs.c.created_at,
)


DOMAIN_TABLES = (
    user_accounts,
    projects,
    evidence_reviews,
    experiment_plans,
    study_preparations,
    dataset_registries,
    analysis_workspaces,
    recommendation_reports,
    auth_sessions,
    project_owners,
)
