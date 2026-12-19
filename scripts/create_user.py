"""Create a user account (the password is typed at the keyboard, never written in a file).

Usage:  python scripts/create_user.py <username> <admin|analyst>
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402
from mongo.client import get_database  # noqa: E402
from mongo.users import UserError, create_user  # noqa: E402


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.strip().splitlines()[-1])
        return 1
    username, role = sys.argv[1], sys.argv[2]
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1
    full_name = input("Full name shown in the app (optional): ").strip() or None
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Confirm password: "):
        print("[FAIL] The two passwords are different.")
        return 1
    try:
        create_user(get_database(settings), username, password, role, full_name)
    except UserError as exc:
        print(f"[FAIL] {exc}")
        return 1
    print(f"[OK]   User '{username}' created with role '{role}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
