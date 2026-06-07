from __future__ import annotations

import json
import subprocess


def resolve_subscription_id(subscription_id: str | None) -> str | None:
    if subscription_id:
        return subscription_id
    try:
        completed = subprocess.run(
            ["az", "account", "show", "--query", "id", "-o", "json"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return str(json.loads(completed.stdout))
    except (FileNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        return None
