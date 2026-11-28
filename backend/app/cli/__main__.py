import argparse

from app.cli import reset_password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Operator-managed maintenance commands.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    reset_parser = subparsers.add_parser(
        "reset-password",
        help="Reset an account password and revoke existing sessions.",
    )
    reset_parser.add_argument("email", help="Email address of the account to reset.")
    args = parser.parse_args(argv)

    if args.command == "reset-password":
        return reset_password.main([args.email])
    parser.error("unknown command")


if __name__ == "__main__":
    raise SystemExit(main())
