import argparse
import getpass
import sys
from collections.abc import Callable

from pydantic import ValidationError

from app.config import Settings, settings
from app.domain.identity import AuthCredentials
from app.persistence import build_persistence
from app.workflows.identity_workflow import AuthenticationError, IdentityWorkflow


PasswordReader = Callable[[str], str]


def main(
    argv: list[str] | None = None,
    *,
    password_reader: PasswordReader = getpass.getpass,
    app_settings: Settings = settings,
) -> int:
    parser = argparse.ArgumentParser(
        description="Reset an account password and revoke its existing sessions."
    )
    parser.add_argument("email", help="Email address of the account to reset.")
    args = parser.parse_args(argv)

    password = password_reader("New password: ")
    confirmation = password_reader("Confirm new password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    try:
        credentials = AuthCredentials(email=args.email, password=password)
    except ValidationError:
        print("Password must contain between 12 and 256 characters.", file=sys.stderr)
        return 1

    persistence = build_persistence(app_settings)
    try:
        account = IdentityWorkflow(
            persistence.identity_store,
            session_hours=app_settings.session_hours,
        ).reset_password(credentials)
    except AuthenticationError:
        print("Account not found.", file=sys.stderr)
        return 1
    finally:
        persistence.close()

    print(f"Password reset and existing sessions revoked for {account.email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
