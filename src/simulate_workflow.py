"""Simulate the check → fix → review workflow over the Devin API (no Slack).

This drives the exact same flow the Slack `!check` macro triggers, but entirely
through the v3 REST API so you can run/demo it headlessly:

    1. Create a session (optionally attaching the playbook) for a GitHub issue.
    2. Stream Devin's emoji status messages to the console.
    3. When Devin pauses for input after the summary, auto-send "fix".
    4. When it pauses again after opening the PR, auto-send "review".
    5. Print the final PR URL.

Usage:
    python -m src.simulate_workflow https://github.com/<owner>/<repo>/issues/<N>

Environment:
    DEVIN_API_KEY   required — service-user token (cog_...)
    DEVIN_ORG_ID    required — organization id (org-...)
    PLAYBOOK_ID     optional — attach an existing playbook (e.g. the !check one)
    AUTO_FIX        optional — "1" (default) to auto-reply "fix"; "0" to stop after summary
    AUTO_REVIEW     optional — "1" (default) to auto-reply "review" after the PR
"""

from __future__ import annotations

import os
import sys
from typing import Any

from .devin_client import DevinClient


def _print_msg(msg: dict[str, Any]) -> None:
    who = msg.get("source", "?")
    print(f"  [{who}] {msg.get('message', '').strip()}")


def _pr_url(session: dict[str, Any]) -> str | None:
    prs = session.get("pull_requests") or []
    return prs[0].get("pr_url") if prs else None


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python -m src.simulate_workflow <github_issue_url>", file=sys.stderr)
        return 2
    issue_url = sys.argv[1]
    playbook_id = os.environ.get("PLAYBOOK_ID") or None
    auto_fix = os.environ.get("AUTO_FIX", "1") == "1"
    auto_review = os.environ.get("AUTO_REVIEW", "1") == "1"

    client = DevinClient()

    # Without a playbook, embed the workflow instructions in the prompt so the
    # session behaves the same way the Slack macro would.
    if playbook_id:
        prompt = f"!check {issue_url}"
    else:
        prompt = (
            f"Check, then (after I reply 'fix') fix the GitHub issue {issue_url}. "
            "First summarize the issue and your proposed fix, prefixing each update with an "
            "emoji (👀 reading, 🔎 summary, ⏳ working, ✅ done, 🔍 review). "
            "Then wait for me to reply 'fix' before changing code. Open a PR that closes the "
            "issue, then wait for me to reply 'review' to review it."
        )

    print(f"▶ Creating session for {issue_url} (playbook={playbook_id or 'none'})…")
    created = client.create_session(prompt=prompt, playbook_id=playbook_id, title=f"check {issue_url}")
    session_id = created["session_id"]
    print(f"  session: {created.get('url')}\n")

    # Phase 1: wait for the summary (session pauses for input).
    print("⏳ Waiting for Devin to read + summarize the issue…")
    client.wait_until_waiting(session_id, on_message=_print_msg)

    if not auto_fix:
        print("\nStopped after summary (AUTO_FIX=0). Reply 'fix' in the session to continue.")
        return 0

    # Phase 2: reply "fix" and wait for the PR (session pauses again).
    print("\n▶ Replying 'fix'…")
    client.send_message(session_id, "fix")
    session = client.wait_until_waiting(session_id, on_message=_print_msg)
    pr = _pr_url(session)
    if pr:
        print(f"\n✅ PR opened: {pr}")

    if not auto_review:
        print("\nStopped after PR (AUTO_REVIEW=0). Reply 'review' in the session to continue.")
        return 0

    # Phase 3: reply "review".
    print("\n▶ Replying 'review'…")
    client.send_message(session_id, "review")
    client.wait_until_waiting(session_id, on_message=_print_msg)
    print("\n🔍 Review step complete.")
    final_pr = _pr_url(client.get_session(session_id))
    if final_pr:
        print(f"PR: {final_pr}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
