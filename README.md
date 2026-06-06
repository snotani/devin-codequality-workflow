# Devin Code-Quality Workflow

An automation that turns code-quality issues into reviewed pull requests with
**instant Slack feedback** and **full human control** at every step:

```
audit repo → small GitHub issues → @Devin !check <issue>
   → 👀 ack + session link
   → 🔎 summary           ── you reply: fix
   → ⏳ branch + edit + pre-commit
   → ✅ PR + summary       ── you reply: review
   → 🔍 code review
```

This repo holds everything needed to **stand up and reproduce** that workflow on
the [Devin v3 API](https://docs.devin.ai/api-reference/v3):

- `playbooks/check_fix_review.md` — the `!check` playbook (the check → fix → review procedure).
- `automations/audit.json` — the "scan code quality → open small issues" automation config.
- `src/` — Python scripts (v3 API) to create the playbook, run the audit, and **simulate the whole flow without Slack**.
- `Dockerfile` / `requirements.txt` — run it anywhere.

---

## How it works (architecture)

Three Devin platform primitives do the work — there is no app server.

1. **Native Slack integration (`@Devin`)** — the trigger + transport. Posting
   `@Devin !check <issue link>` in a channel starts a Devin **session bound to
   that Slack thread**. The @mention is acknowledged at the app layer in ~10s
   (👀 + session link), independent of VM boot — that's the instant feedback.
   Your thread replies (`fix`, `review`) are routed back into the *same* session.

2. **Playbook + Slack macro (`!check`)** — the behavior. The playbook is a
   markdown procedure (ack → summarize → fix → review). In Slack, `!check`
   attaches it by its macro name. It hard-codes the repo, the emoji-led comms
   style, and the repo's quality standards (no TS `: any`, Python type hints,
   `pre-commit` must pass).

3. **Phase gating via "wait for user"** — the state machine. After summarizing,
   the session pauses (`status_detail: waiting_for_user`) and consumes no
   compute. Your `fix` reply resumes it; it builds the PR and pauses again; your
   `review` reply resumes it for the review. One session, one thread, gated by
   your replies.

The **audit** side is a separate **Automation**: a stored trigger (`scan code
quality` in Slack) → a session that runs fast static search (`grep`/`rg`/`find`,
**no** `npm audit`/`pip-audit`/`tsc`) and opens small, single-file `tech-debt`
GitHub issues.

### Known constraints (by design)

- **Status is emoji-in-text, not custom reactions.** A running session is
  sandboxed and can't call the Slack API, so per-phase states are posted as
  emoji-prefixed messages (👀/🔎/⏳/✅/🔍). The Slack app only adds native
  reactions to mark a run completed/failed.
- **The issue number must be in the trigger** (`!check …/issues/9`). The session
  only sees the literal trigger text, so naming the issue makes it deterministic.
- **The native "Open web app" card isn't removable**, so the playbook also posts
  its own plain-text `https://app.devin.ai/sessions/<id>` link first.

---

## Prerequisites

- Python 3.11+ (or Docker).
- A Devin **service-user token** (prefix `cog_`) from **Settings → Devin API**,
  with permissions to manage org sessions and playbooks.
- Your **organization id** (prefix `org-`).

> Note: these scripts use the **v3** (org-scoped) API, which is what service-user
> `cog_` tokens authenticate against. The older v1 endpoints reject `cog_` tokens.

---

## Setup

```bash
git clone https://github.com/snotani/devin-codequality-workflow.git
cd devin-codequality-workflow

cp .env.example .env        # then fill in DEVIN_API_KEY and DEVIN_ORG_ID
pip install -r requirements.txt
```

Load the env vars (the scripts also auto-read `.env` if `python-dotenv` is used
by your shell tooling; otherwise export them):

```bash
export $(grep -v '^#' .env | xargs)
```

---

## Usage

All scripts are modules under `src/` — run them with `python -m`.

### 1. Create the `!check` playbook

```bash
python -m src.create_playbook
# -> prints the new playbook_id and the Slack usage line.
```

Copy the printed `playbook_id` into `.env` as `PLAYBOOK_ID` if you want
`simulate_workflow` to attach it.

### 2. Simulate the full workflow (no Slack)

Drives create-session → summary → `fix` → PR → `review` over the API, streaming
Devin's messages to your terminal:

```bash
python -m src.simulate_workflow https://github.com/snotani/superset-cognition/issues/9
```

Controls (env vars): `AUTO_FIX=0` stops after the summary; `AUTO_REVIEW=0` stops
after the PR. With `PLAYBOOK_ID` set, the session uses the real `!check`
playbook; without it, the workflow instructions are embedded in the prompt.

### 3. Run the audit ad-hoc

```bash
python -m src.audit_issues --watch
# Creates a session that opens small tech-debt issues on the target repo.
```

---

## Run with Docker

```bash
docker build -t devin-workflow .

# Simulate the workflow for issue #9:
docker run --rm --env-file .env devin-workflow \
  -m src.simulate_workflow https://github.com/snotani/superset-cognition/issues/9

# Create the playbook:
docker run --rm --env-file .env devin-workflow -m src.create_playbook

# Run the audit:
docker run --rm --env-file .env devin-workflow -m src.audit_issues --watch
```

---

## Setting up the real Slack flow

1. Run `python -m src.create_playbook` (gives you the `!check` macro).
2. In the Devin app (**Settings → Automations**), create the audit automation
   using `automations/audit.json` as the spec (trigger phrase + action prompt).
3. Invite the Devin Slack app to your channel.
4. Use it:
   - Audit: post `scan code quality` → Devin opens small issues.
   - Fix: post `@Devin !check <issue link>` → 👀 → 🔎 → `fix` → ✅ PR → `review` → 🔍.

---

## Repository layout

```
.
├── playbooks/check_fix_review.md   # the !check playbook (title/macro frontmatter + body)
├── automations/audit.json          # audit automation trigger + action prompt
├── src/
│   ├── devin_client.py             # v3 API wrapper (playbooks, sessions, messages)
│   ├── create_playbook.py          # create the !check playbook
│   ├── simulate_workflow.py        # headless check → fix → review simulation
│   └── audit_issues.py             # run the audit ad-hoc
├── Dockerfile
├── requirements.txt
└── .env.example
```
