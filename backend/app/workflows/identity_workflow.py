import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import UUID

from app.domain.identity import AuthCredentials, AuthSession, UserAccount
from app.domain.identity_ports import IdentityStore
from app.domain.project import utc_now


class AuthenticationError(ValueError):
    pass


class IdentityWorkflow:
    """Own account, opaque-session and project-access policy behind one interface."""

    _scrypt_n = 2**14
    _scrypt_r = 8
    _scrypt_p = 1

    def __init__(self, store: IdentityStore, session_hours: int = 168) -> None:
        self._store = store
        self._session_hours = session_hours

    def register(self, credentials: AuthCredentials) -> AuthSession:
        identity = self._store.create_account(
            credentials.email,
            self._hash_password(credentials.password),
        )
        return self._create_session(identity)

    def login(self, credentials: AuthCredentials) -> AuthSession:
        identity = self._store.find_by_email(credentials.email)
        if identity is None or not self._verify_password(
            credentials.password,
            identity.password_digest,
        ):
            raise AuthenticationError("Invalid email or password")
        return self._create_session(identity)

    def reset_password(self, credentials: AuthCredentials) -> UserAccount:
        identity = self._store.find_by_email(credentials.email)
        if identity is None:
            raise AuthenticationError("Account not found")
        self._store.replace_password_and_delete_sessions(
            identity.id,
            self._hash_password(credentials.password),
        )
        return UserAccount.model_validate(identity)

    def authenticate(self, access_token: str) -> UserAccount:
        session = self._store.get_session(self._token_digest(access_token))
        if session is None:
            raise AuthenticationError("Invalid or expired session")
        if session.expires_at <= utc_now():
            self._store.delete_session(session.token_digest)
            raise AuthenticationError("Invalid or expired session")
        account = self._store.get_account(session.user_id)
        if account is None:
            raise AuthenticationError("Invalid or expired session")
        return account

    def logout(self, access_token: str) -> None:
        self._store.delete_session(self._token_digest(access_token))

    def assign_project(self, user: UserAccount, project_id: UUID) -> None:
        self._store.assign_project(project_id, user.id)

    def claim_unowned_projects(
        self,
        user: UserAccount,
        project_ids: list[UUID],
    ) -> None:
        if not user.is_admin:
            return
        for project_id in project_ids:
            self._store.claim_project_if_unowned(project_id, user.id)

    def require_project_access(self, user: UserAccount, project_id: UUID) -> None:
        if project_id in self._store.project_ids(user.id):
            return
        if user.is_admin and self._store.claim_project_if_unowned(project_id, user.id):
            return
        raise PermissionError("You do not have access to this project")

    def project_ids(self, user: UserAccount) -> set[UUID]:
        return self._store.project_ids(user.id)

    def _create_session(self, identity: UserAccount) -> AuthSession:
        access_token = secrets.token_urlsafe(32)
        expires_at = utc_now() + timedelta(hours=self._session_hours)
        self._store.save_session(
            self._token_digest(access_token),
            identity.id,
            expires_at,
        )
        return AuthSession(
            access_token=access_token,
            expires_at=expires_at,
            user=UserAccount.model_validate(identity),
        )

    @classmethod
    def _hash_password(cls, password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=cls._scrypt_n,
            r=cls._scrypt_r,
            p=cls._scrypt_p,
            dklen=32,
        )
        return "$".join(
            [
                "scrypt",
                str(cls._scrypt_n),
                str(cls._scrypt_r),
                str(cls._scrypt_p),
                base64.urlsafe_b64encode(salt).decode("ascii"),
                base64.urlsafe_b64encode(digest).decode("ascii"),
            ]
        )

    @classmethod
    def _verify_password(cls, password: str, encoded: str) -> bool:
        try:
            algorithm, n, r, p, salt_text, digest_text = encoded.split("$")
            if algorithm != "scrypt":
                return False
            salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
            expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=len(expected),
            )
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _token_digest(access_token: str) -> str:
        return hashlib.sha256(access_token.encode("utf-8")).hexdigest()

