"""Thin wrapper around the Devin v3 (org-scoped) REST API.

The v3 API is authenticated with a **service-user** credential (prefix
``cog_``) and is scoped to an organization. Set:

    DEVIN_API_KEY   service-user token (cog_...)
    DEVIN_ORG_ID    organization id (org-...)

Docs: https://docs.devin.ai/api-reference/v3
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable

import requests

DEFAULT_BASE_URL = "https://api.devin.ai"


class DevinAPIError(RuntimeError):
    """Raised when the Devin API returns a non-2xx response."""


def to_devin_id(session_id: str) -> str:
    """v3 paths expect the session id prefixed with ``devin-``."""
    return session_id if session_id.startswith("devin-") else f"devin-{session_id}"


class DevinClient:
    """Minimal client for the Devin v3 organization API."""

    def __init__(
        self,
        api_key: str | None = None,
        org_id: str | None = None,
        base_url: str | None = None,
    ) -> None:
        key = api_key or os.environ.get("DEVIN_API_KEY")
        org = org_id or os.environ.get("DEVIN_ORG_ID")
        if not key:
            raise DevinAPIError(
                "No API key. Set DEVIN_API_KEY (a service-user token 'cog_...' from "
                "Settings -> Devin API) or pass api_key=..."
            )
        if not org:
            raise DevinAPIError(
                "No org id. Set DEVIN_ORG_ID (your 'org-...' id from Settings) or pass org_id=..."
            )
        self._key = key
        self._org = org
        self._base = (base_url or os.environ.get("DEVIN_API_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._session = requests.Session()
        self._session.headers.update(
            {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        )

    @property
    def _org_path(self) -> str:
        return f"/v3/organizations/{self._org}"

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self._base}{path}"
        resp = self._session.request(method, url, timeout=60, **kwargs)
        if not resp.ok:
            raise DevinAPIError(f"{method} {path} -> HTTP {resp.status_code}: {resp.text}")
        if resp.content and resp.headers.get("content-type", "").startswith("application/json"):
            return resp.json()
        return None

    # --- Playbooks -----------------------------------------------------------
    def create_playbook(self, title: str, body: str, macro: str | None = None) -> dict[str, Any]:
        """POST /v3/organizations/{org}/playbooks — create an org-level playbook."""
        payload: dict[str, Any] = {"title": title, "body": body}
        if macro:
            payload["macro"] = macro
        return self._request("POST", f"{self._org_path}/playbooks", json=payload)

    # --- Sessions ------------------------------------------------------------
    def create_session(
        self,
        prompt: str,
        playbook_id: str | None = None,
        title: str | None = None,
        tags: list[str] | None = None,
        repos: list[str] | None = None,
    ) -> dict[str, Any]:
        """POST /v3/organizations/{org}/sessions — start a new Devin session."""
        payload: dict[str, Any] = {"prompt": prompt}
        if playbook_id:
            payload["playbook_id"] = playbook_id
        if title:
            payload["title"] = title
        if tags:
            payload["tags"] = tags
        if repos:
            payload["repos"] = repos
        return self._request("POST", f"{self._org_path}/sessions", json=payload)

    def get_session(self, session_id: str) -> dict[str, Any]:
        """GET /v3/organizations/{org}/sessions/{devin_id} — status + pull_requests."""
        return self._request("GET", f"{self._org_path}/sessions/{to_devin_id(session_id)}")

    def send_message(self, session_id: str, message: str) -> dict[str, Any]:
        """POST .../sessions/{devin_id}/messages — resume the session with a reply."""
        return self._request(
            "POST",
            f"{self._org_path}/sessions/{to_devin_id(session_id)}/messages",
            json={"message": message},
        )

    def list_messages(self, session_id: str, first: int = 200) -> list[dict[str, Any]]:
        """GET .../sessions/{devin_id}/messages — all messages, chronological."""
        out: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"first": first}
            if cursor:
                params["after"] = cursor
            page = self._request(
                "GET",
                f"{self._org_path}/sessions/{to_devin_id(session_id)}/messages",
                params=params,
            )
            out.extend(page.get("items", []))
            if not page.get("has_next_page"):
                break
            cursor = page.get("end_cursor")
            if not cursor:
                break
        return out

    # --- Helpers -------------------------------------------------------------
    def wait_until_waiting(
        self,
        session_id: str,
        on_message: Callable[[dict[str, Any]], None] | None = None,
        poll_seconds: float = 5.0,
        timeout_seconds: float = 2400.0,
    ) -> dict[str, Any]:
        """Poll until the session waits for input (or ends), streaming new messages.

        Returns the final session object. "Waiting" = status_detail
        ``waiting_for_user`` or a ``suspended`` status; terminal = ``exit`` /
        ``error`` / status_detail ``finished``.
        """
        seen: set[str] = set()
        deadline = time.time() + timeout_seconds
        waiting_details = {"waiting_for_user"}
        terminal_status = {"exit", "error"}
        terminal_details = {"finished"}
        while True:
            if on_message is not None:
                for msg in self.list_messages(session_id):
                    eid = msg.get("event_id", "")
                    if eid and eid not in seen:
                        seen.add(eid)
                        on_message(msg)
            session = self.get_session(session_id)
            status = session.get("status")
            detail = session.get("status_detail")
            if detail in waiting_details or detail in terminal_details:
                return session
            if status in terminal_status or status == "suspended":
                return session
            if time.time() > deadline:
                raise DevinAPIError(
                    f"Timed out (status={status}, detail={detail}) after {timeout_seconds}s"
                )
            time.sleep(poll_seconds)
