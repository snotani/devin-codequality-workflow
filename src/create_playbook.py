"""Create the "Check → Fix → Review" playbook from a markdown file.

The playbook markdown uses a small YAML-ish frontmatter block for ``title`` and
``macro``; everything after the closing ``---`` is the playbook body.

Usage:
    python -m src.create_playbook [path/to/playbook.md]

Requires DEVIN_API_KEY in the environment.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .devin_client import DevinClient

DEFAULT_PLAYBOOK = Path(__file__).resolve().parent.parent / "playbooks" / "check_fix_review.md"


def parse_playbook(path: Path) -> tuple[str, str, str | None]:
    """Return (title, body, macro) parsed from a playbook markdown file."""
    text = path.read_text(encoding="utf-8")
    title: str | None = None
    macro: str | None = None
    body = text
    if text.startswith("---"):
        _, frontmatter, body = text.split("---", 2)
        for line in frontmatter.strip().splitlines():
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            value = value.strip().strip('"').strip("'")
            if key.strip() == "title":
                title = value
            elif key.strip() == "macro":
                macro = value
    body = body.strip()
    if not title:
        title = path.stem.replace("_", " ").title()
    return title, body, macro


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PLAYBOOK
    title, body, macro = parse_playbook(path)
    client = DevinClient()
    result = client.create_playbook(title=title, body=body, macro=macro)
    print("Created playbook:")
    print(f"  id:    {result.get('playbook_id')}")
    print(f"  title: {result.get('title')}")
    print(f"  macro: {result.get('macro')}")
    print(
        "\nUse it in Slack with:  @Devin "
        f"{result.get('macro') or '!check'} https://github.com/<owner>/<repo>/issues/<N>"
    )
    print(f"Or set PLAYBOOK_ID={result.get('playbook_id')} to drive it via src.simulate_workflow")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
