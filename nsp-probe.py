#!/usr/bin/env python3
"""
Read-only capability probe for the NoSpamProxy web portal APIs.

Place this file next to mcp-server.py (v3), use the same .env / environment
(NSP_BASE_URL, NSP_API_KEY or NSP_BEARER_TOKEN) and run:

    python nsp-probe.py

Only GET requests are sent. The report (nsp-probe-report.json) contains
status codes, timings, counts, field names and value *types* - no message
contents, addresses, subjects or credentials. Error texts are truncated and
e-mail addresses / IPs are redacted.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ["NSP_RETRIES"] = "0"

try:
    from dotenv import load_dotenv
    load_dotenv(HERE / ".env")
except Exception:
    pass

server_file = Path(os.getenv("NSP_SERVER_FILE", HERE / "mcp-server.py"))
spec = importlib.util.spec_from_file_location("nsp_server", server_file)
srv = importlib.util.module_from_spec(spec)
sys.modules["nsp_server"] = srv
spec.loader.exec_module(srv)  # type: ignore[union-attr]
CLIENT, CONFIG, TRACKING = srv.CLIENT, srv.CONFIG, srv.TRACKING

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
IPV4 = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
CONCURRENCY = int(os.getenv("PROBE_CONCURRENCY", "6"))
SEM = asyncio.Semaphore(CONCURRENCY)
REPORT: dict[str, Any] = {"generated": datetime.now(timezone.utc).isoformat(), "version": 1}


def redact(text: str, limit: int = 400) -> str:
    return IPV4.sub("<ip>", EMAIL.sub("<email>", text))[:limit]


def shape(value: Any, depth: int = 0) -> Any:
    """Field names and value types only - never values."""
    if isinstance(value, dict):
        if depth > 2:
            return "object"
        return {k: shape(v, depth + 1) for k, v in value.items() if not k.startswith("@odata.context")}
    if isinstance(value, list):
        return [shape(value[0], depth + 1)] if value else []
    return type(value).__name__ if value is not None else "null"


async def call(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    async with SEM:
        t0 = time.perf_counter()
        try:
            data = await CLIENT.request("GET", path, params=params)
            ms = round((time.perf_counter() - t0) * 1000)
            out: dict[str, Any] = {"ok": True, "ms": ms}
            if isinstance(data, dict):
                vals = data.get("value")
                if isinstance(vals, list):
                    out["rows"] = len(vals)
                    out["shape"] = shape(vals[0]) if vals else None
                else:
                    out["shape"] = shape(data)
                for k in ("@odata.count", "@odata.nextLink"):
                    if k in data:
                        out[k] = data[k] if k == "@odata.count" else True
                out["_data"] = data
            else:
                out["text_len"] = len(str(data))
                out["_text"] = str(data)
            return out
        except Exception as exc:
            return {"ok": False, "ms": round((time.perf_counter() - t0) * 1000),
                    "status": getattr(exc, "status_code", None), "error": redact(str(exc))}


def clean(r: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in r.items() if not k.startswith("_")}


async def metadata(base: str) -> tuple[ET.Element | None, dict[str, Any]]:
    r = await call(f"{base}/$metadata")
    text = r.get("_text")
    info = clean(r)
    if not text:
        return None, info
    try:
        return ET.fromstring(text.encode("utf-8")), info
    except ET.ParseError as exc:
        info["parse_error"] = str(exc)
        return None, info


def containers(root: ET.Element) -> tuple[list[str], list[str], list[str]]:
    sets, singles, ops = [], [], []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "EntitySet":
            sets.append(el.get("Name"))
        elif tag == "Singleton":
            singles.append(el.get("Name"))
        elif tag in ("FunctionImport", "ActionImport"):
            ops.append(f"{tag}:{el.get('Name')}")
    return sets, singles, ops


async def probe_set(base: str, name: str) -> dict[str, Any]:
    page, cnt = await asyncio.gather(
        call(f"{base}/{name}", {"$top": 1, "$count": "true"}),
        call(f"{base}/{name}/$count"),
    )
    res = clean(page)
    if cnt.get("ok"):
        try:
            res["count_endpoint"] = int(str(cnt.get("_text", "")).strip().lstrip("\ufeff"))
        except ValueError:
            res["count_endpoint"] = "unparsable"
        res["count_ms"] = cnt["ms"]
    else:
        res["count_endpoint_error"] = cnt.get("status") or cnt.get("error")
    return res


async def probe_inventory(base: str, key: str) -> None:
    root, info = await metadata(base)
    section: dict[str, Any] = {"metadata": info}
    REPORT[key] = section
    if root is None:
        return
    sets, singles, ops = containers(root)
    section["operations"] = ops
    results = await asyncio.gather(*(probe_set(base, s) for s in sets))
    section["entity_sets"] = dict(zip(sets, results))
    if singles:
        sres = await asyncio.gather(*(call(f"{base}/{s}") for s in singles))
        section["singletons"] = {n: clean(r) for n, r in zip(singles, sres)}
    print(f"  {key}: {len(sets)} sets, {len(singles)} singletons, "
          f"{sum(1 for r in results if r.get('ok'))} sets readable")


def since(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


async def capability_tests() -> None:
    S = f"{TRACKING}/MessageTrackSummaries"
    d1, d7 = since(1), since(7)
    ns = "NoSpamProxy.MessageTracking.Data.DeliveryStatus"  # guessed namespace; result tells us
    tests: dict[str, tuple[str, dict[str, Any]]] = {
        "count_inline": (S, {"$top": 1, "$count": "true", "$filter": f"Sent ge {d1}"}),
        "filter_status_string": (S, {"$top": 1, "$filter": "Status eq 'Success'"}),
        "filter_status_enum_qualified": (S, {"$top": 1, "$filter": f"Status eq {ns}'Success'"}),
        "filter_status_has": (S, {"$top": 1, "$filter": "Status has 'Success'"}),
        "filter_status_in": (S, {"$top": 1, "$filter": "Status in ('Success','PermanentlyBlocked')"}),
        "orderby_id_desc": (S, {"$top": 2, "$orderby": "Id desc", "$select": "Id"}),
        "orderby_sent_desc": (S, {"$top": 2, "$orderby": "Sent desc", "$select": "Id,Sent"}),
        "keyset_id_lt": (S, {"$top": 2, "$orderby": "Id desc", "$filter": "Id lt 999999999999", "$select": "Id"}),
        "skip_deep_5000": (S, {"$top": 1, "$skip": 5000, "$select": "Id"}),
        "contains_subject": (S, {"$top": 1, "$filter": "contains(Subject,'a')", "$select": "Id"}),
        "startswith_rule": (S, {"$top": 1, "$filter": "startswith(RuleName,'A')", "$select": "Id"}),
        "tolower": (S, {"$top": 1, "$filter": "contains(tolower(Subject),'a')", "$select": "Id"}),
        "search": (S, {"$top": 1, "$search": "test"}),
        "any_addresses": (S, {"$top": 1, "$filter": "Addresses/any(a: contains(a/Address,'a'))", "$select": "Id"}),
        "expand_filters_actions": (S, {"$top": 1, "$expand": "Filters,Actions", "$select": "Id"}),
        "expand_nested_select": (S, {"$top": 1, "$expand": "Filters($select=Name,Scl)", "$select": "Id"}),
        "expand_deliveryattempts": (S, {"$top": 1, "$expand": "DeliveryAttempts", "$select": "Id"}),
        "apply_groupby_status": (S, {"$apply": f"filter(Sent ge {d7})/groupby((Status),aggregate($count as n))"}),
        "apply_groupby_rule": (S, {"$apply": f"filter(Sent ge {d7})/groupby((RuleName),aggregate($count as n))"}),
        "apply_aggregate_size": (S, {"$apply": f"filter(Sent ge {d7})/aggregate(Size with sum as total)"}),
        "apply_groupby_filters_name": (f"{TRACKING}/Filters", {"$apply": "groupby((Name),aggregate($count as n))"}),
        "attachments_nav_filter": (f"{TRACKING}/Attachments", {"$top": 1, "$filter": f"MessageTrackSummary/Sent ge {d7}"}),
        "attachments_expand_summary": (f"{TRACKING}/Attachments", {"$top": 1, "$expand": "MessageTrackSummary($select=Sent)"}),
        "filters_by_trackid": (f"{TRACKING}/Filters", {"$top": 1, "$orderby": "MessageTrackId desc"}),
        "operations_unfiltered": (f"{TRACKING}/Operations", {"$top": 1}),
        "user_domain_stats": (f"{TRACKING}/UserAndDomainStatistics", {"$top": 1}),
        "config_rules_expand": (f"{CONFIG}/Rules", {"$top": 1, "$expand": "*"}),
        "config_issues_count": (f"{CONFIG}/Issues", {"$count": "true", "$top": 0}),
        "config_orderby_skip": (f"{CONFIG}/Rules", {"$top": 1, "$skip": 1, "$orderby": "Index"}),
    }
    names = list(tests)
    results = await asyncio.gather(*(call(p, q) for p, q in tests.values()))
    out: dict[str, Any] = {}
    for name, r in zip(names, results):
        c = clean(r)
        data = r.get("_data") or {}
        if name in ("apply_groupby_status", "apply_aggregate_size") and r.get("ok"):
            # Keep only aggregate fields; a server ignoring $apply would return full rows.
            allowed = {"Status", "n", "total"}
            rows = data.get("value") or []
            c["result"] = [{k: v for k, v in row.items() if k in allowed} for row in rows[:20]
                           if isinstance(row, dict)]
            c["apply_ignored"] = any(isinstance(row, dict) and set(row) - allowed - {"@odata.id"}
                                     for row in rows)
        if name == "apply_groupby_rule" and r.get("ok"):
            c["groups"] = len(data.get("value", []))
        out[name] = c
    REPORT["capabilities"] = out
    print(f"  capabilities: {sum(1 for r in results if r.get('ok'))}/{len(results)} supported")


async def page_size_tests() -> None:
    S = f"{TRACKING}/MessageTrackSummaries"
    out = {}
    for top in (100, 250, 500, 1000, 2000):
        r = await call(S, {"$top": top, "$orderby": "Id desc",
                           "$select": "Id,Sent,Status,RuleName,Scl"})
        out[str(top)] = {k: r.get(k) for k in ("ok", "ms", "rows", "@odata.nextLink", "status", "error") if k in r}
    full = await call(S, {"$top": 100, "$orderby": "Id desc"})
    out["100_no_select"] = {k: full.get(k) for k in ("ok", "ms", "rows")}
    REPORT["page_sizes"] = out
    print("  page sizes:", {k: (v.get("rows"), v.get("ms")) for k, v in out.items()})


async def volume() -> None:
    S = f"{TRACKING}/MessageTrackSummaries"
    out = {}
    for days in (1, 7, 30):
        r = await call(f"{S}/$count", {"$filter": f"Sent ge {since(days)}"})
        out[f"{days}d"] = int(str(r.get("_text", "")).strip().lstrip("\ufeff")) if r.get("ok") and str(r.get("_text", "")).strip().lstrip("\ufeff").isdigit() else clean(r)
    REPORT["message_volume"] = out
    print("  volume:", out)


async def main() -> None:
    print(f"Probing {srv.SETTINGS.base_url} (read-only) ...")
    t0 = time.perf_counter()
    try:
        await CLIENT.token()
        REPORT["auth"] = "ok"
    except Exception as exc:
        REPORT["auth"] = redact(str(exc))
        print("Authentication failed:", REPORT["auth"])
    await probe_inventory(CONFIG, "configuration")
    await probe_inventory(TRACKING, "message_tracking")
    await capability_tests()
    await page_size_tests()
    await volume()
    REPORT["duration_s"] = round(time.perf_counter() - t0, 1)
    await CLIENT.close()
    target = HERE / "nsp-probe-report.json"
    target.write_text(json.dumps(REPORT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Done in {REPORT['duration_s']} s -> {target}")


if __name__ == "__main__":
    asyncio.run(main())
