"""Read-only connection to the local Reflexio research API."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlencode
from uuid import UUID


BASE_URL = "http://127.0.0.1:8766"
MAX_RESPONSE_BYTES = 1_500_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_json(path: str) -> dict | list:
    if not path.startswith("/") or ".." in path:
        raise ValueError("Invalid local research API path")
    request = urllib.request.Request(
        BASE_URL + path,
        headers={"Accept": "application/json", "User-Agent": "Folio-local-bridge/1"},
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=2.0) as response:
            if response.status != 200:
                raise ValueError("Reflexio returned an unavailable response")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError("Reflexio response exceeded the local limit")
            if response.headers.get_content_type() != "application/json":
                raise ValueError("Reflexio returned an unexpected response type")
            result = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Reflexio request was rejected ({exc.code})") from exc
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Reflexio is not reachable on its configured local port") from exc
    if not isinstance(result, (dict, list)):
        raise ValueError("Reflexio returned an unexpected response")
    return result


def status() -> dict:
    """Return only safe, minimal run metadata; never dispatch paid research."""
    try:
        readiness = _get_json("/health/ready")
        runs_payload = _get_json("/v1/runs?" + urlencode({"limit": 10}))
        if not isinstance(readiness, dict) or not isinstance(runs_payload, list):
            raise ValueError("Reflexio returned an unexpected response")
        runs = []
        for run in runs_payload[:10]:
            if not isinstance(run, dict):
                continue
            run_id = str(run.get("run_id", ""))
            try:
                run_id = str(UUID(run_id))
            except ValueError:
                continue
            target = run.get("target") if isinstance(run.get("target"), dict) else {}
            entity_ids = target.get("entity_ids", [])
            if not isinstance(entity_ids, list):
                entity_ids = []
            runs.append({
                "id": run_id,
                "created_at": str(run.get("created_at", ""))[:40],
                "status": str(run.get("status", "unknown"))[:40],
                "research_policy_id": str(run.get("research_policy_id", ""))[:80],
                "entities": [str(value)[:80] for value in entity_ids[:20]],
            })
        return {
            "state": "ready" if readiness.get("status") == "ready" else "starting",
            "worker_available": bool(readiness.get("worker_available")),
            "runs": runs,
        }
    except ValueError:
        return {"state": "unavailable", "worker_available": False, "runs": []}


def report(run_id: str) -> dict:
    """Read a completed report by validated run UUID; no mutations are exposed."""
    try:
        safe_id = str(UUID(run_id))
    except (ValueError, AttributeError) as exc:
        raise ValueError("Invalid Reflexio report identifier") from exc
    result = _get_json(f"/v1/runs/{safe_id}/report")
    if not isinstance(result, dict) or not isinstance(result.get("markdown"), str):
        raise ValueError("Reflexio report is not available yet")
    return {
        "run_id": safe_id,
        "markdown": result["markdown"][:1_000_000],
        "analytical_quality": str(result.get("analytical_quality", "unassessed"))[:40],
    }
