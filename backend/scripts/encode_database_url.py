#!/usr/bin/env python3
"""URL-encode the password in DATABASE_URL (needed if password contains @, #, %, etc.)"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from urllib.parse import quote_plus


def main() -> None:
    env_path = Path(".env")
    text = env_path.read_text()
    match = re.search(r"^DATABASE_URL=(.+)$", text, re.M)
    if not match:
        raise SystemExit("DATABASE_URL not found in .env")

    url = match.group(1).strip()
    scheme, rest = url.split("://", 1)
    creds, hostpart = rest.rsplit("@", 1)
    user, password = creds.split(":", 1)

    # Decode first in case already partially encoded, then re-encode safely
    from urllib.parse import unquote

    encoded = f"{user}:{quote_plus(unquote(password))}@{hostpart}"
    fixed = f"{scheme}://{encoded}"
    text = text.replace(f"DATABASE_URL={url}", f"DATABASE_URL={fixed}")
    env_path.write_text(text)
    print("DATABASE_URL updated with URL-encoded password.")


if __name__ == "__main__":
    main()