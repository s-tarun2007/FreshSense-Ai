"""Generate initial Compose secrets without replacing an existing configuration."""

import os
import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
if path.exists():
    print("Existing .env retained")
else:
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as output:
        for name in ("SESSION_SECRET", "MONGO_PASSWORD", "MONGO_ROOT_PASSWORD"):
            output.write(f"{name}={secrets.token_urlsafe(40)}\n")
    print("Created .env for local deployment")
