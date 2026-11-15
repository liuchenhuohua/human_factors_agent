import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from app.domain.identity import StoredIdentity, StoredSession, UserAccount
from app.domain.project import utc_now


class SQLiteIdentityStore:
    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._lock = Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS user_accounts (
                        id TEXT PRIMARY KEY,
                        email TEXT NOT NULL UNIQUE,
                        password_digest TEXT NOT NULL,
                        is_admin INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS auth_sessions (
                        token_digest TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(user_id) REFERENCES user_accounts(id)
                    );
                    CREATE INDEX IF NOT EXISTS auth_sessions_user_id
                        ON auth_sessions(user_id);
                    CREATE TABLE IF NOT EXISTS project_owners (
                        project_id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        claimed_at TEXT NOT NULL,
                        FOREIGN KEY(user_id) REFERENCES user_accounts(id)
                    );
                    CREATE INDEX IF NOT EXISTS project_owners_user_id
                        ON project_owners(user_id);
                    """
                )

    def create_account(self, email: str, password_digest: str) -> StoredIdentity:
        with self._lock, closing(self._connect()) as connection:
            try:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    is_admin = (
                        connection.execute(
                            "SELECT COUNT(*) AS count FROM user_accounts"
                        ).fetchone()["count"]
                        == 0
                    )
                    identity = StoredIdentity(
                        id=uuid4(),
                        email=email,
                        password_digest=password_digest,
                        is_admin=is_admin,
                    )
                    connection.execute(
                        """
                        INSERT INTO user_accounts
                            (id, email, password_digest, is_admin, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            str(identity.id),
                            identity.email,
                            identity.password_digest,
                            int(identity.is_admin),
                            identity.created_at.isoformat(),
                        ),
                    )
            except sqlite3.IntegrityError as error:
                raise ValueError("An account with this email already exists") from error
        return identity

    def find_by_email(self, email: str) -> StoredIdentity | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM user_accounts WHERE email = ?",
                (email,),
            ).fetchone()
        return self._stored_identity(row) if row else None

    def get_account(self, user_id: UUID) -> UserAccount | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM user_accounts WHERE id = ?",
                (str(user_id),),
            ).fetchone()
        return self._user_account(row) if row else None

    def save_session(
        self,
        token_digest: str,
        user_id: UUID,
        expires_at: datetime,
    ) -> None:
        with self._lock, closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO auth_sessions
                        (token_digest, user_id, expires_at, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        token_digest,
                        str(user_id),
                        expires_at.isoformat(),
                        utc_now().isoformat(),
                    ),
                )

    def get_session(self, token_digest: str) -> StoredSession | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT token_digest, user_id, expires_at FROM auth_sessions "
                "WHERE token_digest = ?",
                (token_digest,),
            ).fetchone()
        if row is None:
            return None
        return StoredSession(
            token_digest=row["token_digest"],
            user_id=UUID(row["user_id"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
        )

    def delete_session(self, token_digest: str) -> None:
        with self._lock, closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "DELETE FROM auth_sessions WHERE token_digest = ?",
                    (token_digest,),
                )

    def assign_project(self, project_id: UUID, user_id: UUID) -> None:
        with self._lock, closing(self._connect()) as connection:
            with connection:
                existing = connection.execute(
                    "SELECT user_id FROM project_owners WHERE project_id = ?",
                    (str(project_id),),
                ).fetchone()
                if existing is not None and existing["user_id"] != str(user_id):
                    raise PermissionError("Project is already owned by another account")
                connection.execute(
                    """
                    INSERT INTO project_owners (project_id, user_id, claimed_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(project_id) DO NOTHING
                    """,
                    (str(project_id), str(user_id), utc_now().isoformat()),
                )

    def claim_project_if_unowned(self, project_id: UUID, user_id: UUID) -> bool:
        with self._lock, closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute(
                    """
                    INSERT INTO project_owners (project_id, user_id, claimed_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(project_id) DO NOTHING
                    """,
                    (str(project_id), str(user_id), utc_now().isoformat()),
                )
                if cursor.rowcount == 1:
                    return True
                row = connection.execute(
                    "SELECT user_id FROM project_owners WHERE project_id = ?",
                    (str(project_id),),
                ).fetchone()
        return row is not None and row["user_id"] == str(user_id)

    def project_ids(self, user_id: UUID) -> set[UUID]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT project_id FROM project_owners WHERE user_id = ?",
                (str(user_id),),
            ).fetchall()
        return {UUID(row["project_id"]) for row in rows}

    @staticmethod
    def _user_account(row: sqlite3.Row) -> UserAccount:
        return UserAccount(
            id=UUID(row["id"]),
            email=row["email"],
            is_admin=bool(row["is_admin"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @classmethod
    def _stored_identity(cls, row: sqlite3.Row) -> StoredIdentity:
        account = cls._user_account(row)
        return StoredIdentity(
            **account.model_dump(),
            password_digest=row["password_digest"],
        )

