"""Create the local API token(s) in .env if they are missing (roadmap 9.7).

Usage (from the project folder):
    python scripts/create_api_token.py            # admin token
    python scripts/create_api_token.py --viewer   # also a read-only viewer token

Existing tokens are never overwritten. A new token is printed once so you
can paste it into the dashboard; keep it private. .env is git-ignored.
"""

import secrets
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def existing_keys(text):
    keys = set()
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            if value.strip():
                keys.add(key.strip())
    return keys


def main():
    names = ["BACKEND_API_TOKEN"]
    if "--viewer" in sys.argv[1:]:
        names.append("BACKEND_VIEWER_TOKEN")
    text = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""
    present = existing_keys(text)
    additions = []
    for name in names:
        if name in present:
            print(f"{name} already exists in .env; left unchanged.")
            continue
        token = secrets.token_urlsafe(32)  # 43 characters
        additions.append(f"{name}={token}")
        print(f"Added {name}. Paste this into the dashboard to log in (shown once):")
        print(f"  {token}")
    if additions:
        prefix = "" if not text or text.endswith("\n") else "\n"
        with ENV_FILE.open("a", encoding="utf-8") as handle:
            handle.write(prefix + "\n".join(additions) + "\n")


if __name__ == "__main__":
    main()
