#!/usr/bin/env python3
"""Generate a cryptographically secure JWT SECRET_KEY for .env"""

import secrets

if __name__ == "__main__":
    print(secrets.token_urlsafe(64))