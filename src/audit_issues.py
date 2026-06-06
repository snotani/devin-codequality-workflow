"""Run the code-quality audit ad-hoc (the same work the Slack automation does).

This creates a Devin session that scans the target repo with fast static search
and opens small, single-file tech-debt GitHub issues. The prompt is loaded from
``automations/audit.json`` so it stays in sync with the documented automation.

Usage:
    python -m src.audit_issues            # uses automations/audit.json prompt
    python -m src.audit_issues --watch    # also stream the session messages

Requires DEVIN_API_KEY (cog_...) and DEVIN_ORG_ID (org-...).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .devin_client import DevinClient

AUDIT_CONFIG = Path(__file__).resolve().parent.parent / "automations" / "audit.json"


def main() -> int:
    watch = "--watch" in sys.argv[1:]
    config = json.loads(AUDIT_CONFIG.read_text(encoding="utf-8"))
    prompt = config["action"]["prompt"]

    client = DevinClient()
    print("▶ Starting audit session…")
    created = client.create_session(prompt=prompt, title="Audit code quality")
    session_id = created["session_id"]
    print(f"  session: {created.get('url')}")

    if watch:
        def _print(msg: dict[str, object]) -> None:
            print(f"  [{msg.get('source', '?')}] {str(msg.get('message', '')).strip()}")

        client.wait_until_waiting(session_id, on_message=_print)
    else:
        print("  (run with --watch to stream messages, or open the session URL)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
