"""Freelancer.com projects through the OFFICIAL Freelancer API (developers.freelancer.com), for the daily discovery task.

Permitted use: read-only search of active projects through the official API's public project endpoints (no account needed;
an app OAuth token, if the owner ever adds one as the `Freelancer-OAuth-V1` network secret, is injected by the proxy and adds
owner-country details). Proposals stay in-platform: a human bids on Freelancer.com; off-platform contact is never assumed.
The robots rules and the site's no-scraping terms are respected: no web pages are read, only the API.

Without a token the API does not return the owner's country, so every project is kept for qualification. A prefilter keeps
only projects whose title or skills are in Solvant's scope, that are not salaried/content/admin work, have fewer than
MAX_BIDS bids and a budget ceiling of at least about USD 300 (hourly rates count as a 20-hour job).

  python -m signal_engine.discovery.platform.freelancer_feed --days 7 [--out out/agent/freelancer-YYYYMMDD.json]

Output: candidate objects in the agent_ingest format (kind "marketplace", source_api "freelancer").
API field names follow the public API reference; unknown fields are ignored, and the first live run is checked.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

API = "https://www.freelancer.com/api/projects/0.1"
QUERIES = ["n8n", "make.com", "zapier", "workflow automation", "ai agent", "chatbot", "crm integration", "api integration",
           "hubspot", "xero integration", "shopify automation", "data extraction", "document automation", "airtable", "mvp"]
TARGET_COUNTRIES = {"united kingdom", "ireland", "united arab emirates", "germany", "france", "netherlands", "belgium", "spain",
                    "portugal", "italy", "switzerland", "austria", "denmark", "sweden", "norway", "finland", "poland", "czech republic",
                    "luxembourg", "greece", "romania", "estonia", "latvia", "lithuania", "malta", "cyprus"}
UA = {"User-Agent": "SolvantDiscovery/1.0", "Accept": "application/json"}


MAX_BIDS = 80
MIN_USD = 300
# rough conversion only to drop clearly tiny budgets; the buyer's own amount and currency are what is stored and shown
_FX = {"USD": 1, "EUR": 1.08, "GBP": 1.27, "AUD": .65, "CAD": .73, "NZD": .6, "SGD": .74, "HKD": .13, "CHF": 1.1, "AED": .27,
       "INR": .012, "SEK": .095, "NOK": .093, "DKK": .145, "PLN": .25, "ZAR": .055}
_SCOPE = re.compile(r"\b(n8n|make\.com|zapier|power automate|automat\w*|integrat\w*|apis?|chat ?bots?|ai agents?|agents?|"
                    r"workflows?|crm|hubspot|salesforce|airtable|xero|quickbooks|shopify|llm|gpt|openai|claude|rag|"
                    r"scrap\w*|data extraction|dashboards?|saas|mvp|whatsapp|ocr|webhooks?)\b", re.I)
_NOT_SCOPE = re.compile(r"\b(full[- ]time|part[- ]time|salary|setter|cold[- ]call\w*|telecaller|video edit\w*|reels?|logo|"
                        r"blog|articles?|content writ\w*|seo|social media (manager|marketing)|virtual assistant|data entry|"
                        r"typing|lead generation|sales (rep|agent)|3d|game)\b", re.I)


_NOT_SCOPE_SKILL = re.compile(r"^(sales|lead generation|business development|marketing|email marketing|b2b marketing|digital marketing|"
                              r"social media\w*|copy typing|data entry|telemarketing|business consultant|customer service)", re.I)


def usd_ceiling(p: dict) -> Optional[float]:
    b, cur = p.get("budget") or {}, (p.get("currency") or {}).get("code")
    hi = b.get("maximum") or b.get("minimum")
    if not hi or cur not in _FX:
        return None
    return float(hi) * _FX[cur] * (20 if p.get("type") == "hourly" else 1)


def in_scope(p: dict) -> bool:
    """Solvant-relevant, not salaried/content/admin work, not hopelessly crowded, not a tiny budget."""
    title = p.get("title") or ""
    skills = " ".join(j.get("name", "") for j in (p.get("jobs") or []))
    first_skill = ((p.get("jobs") or [{}])[0] or {}).get("name", "")
    if not _SCOPE.search(f"{title} {skills}") or _NOT_SCOPE.search(title) or _NOT_SCOPE_SKILL.search(first_skill):
        return False
    if ((p.get("bid_stats") or {}).get("bid_count") or 0) >= MAX_BIDS:
        return False
    usd = usd_ceiling(p)
    return usd is None or usd >= MIN_USD


class NotConfigured(RuntimeError):
    pass


# PAUSED 2026-12-01. Freelancer.com User Agreement s.33: no "robot, spider, scraper or other automated means to access the
# Website via any means, including for the avoidance of doubt access to our API ... without our express written permission".
# Automated collection stays off until the owner holds that written permission and sets FREELANCER_API_PERMITTED=1.
def permitted() -> bool:
    return os.environ.get("FREELANCER_API_PERMITTED") == "1"


def _get(path: str, params: list[tuple[str, str]]) -> dict:
    if not permitted():
        raise NotConfigured("paused: Freelancer.com's terms require express written permission for automated API access")
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise NotConfigured("Freelancer API token missing or not authorised") from None
        raise


def search(query: str, since_unix: int, limit: int = 50) -> list[dict]:
    params = [("query", query), ("limit", str(limit)), ("compact", "true"), ("full_description", "true"), ("job_details", "true"),
              ("user_details", "true"), ("user_country_details", "true"), ("from_time", str(since_unix)), ("sort_field", "time_updated")]
    d = _get("/projects/active/", params)
    res = d.get("result") or {}
    users = res.get("users") or {}
    out = []
    for p in res.get("projects") or []:
        p = dict(p)
        owner = users.get(str(p.get("owner_id"))) or {}
        p["_owner_country"] = ((owner.get("location") or {}).get("country") or {}).get("name")
        out.append(p)
    return out


def get_project(project_id: int) -> Optional[dict]:
    d = _get(f"/projects/{int(project_id)}/", [("full_description", "true"), ("job_details", "true")])
    return d.get("result") or None


def to_candidate(p: dict, query: str) -> Optional[dict]:
    if p.get("status") not in (None, "active", "open"):
        return None
    seo = p.get("seo_url")
    if not seo or not p.get("id"):
        return None
    ts = p.get("time_submitted") or p.get("submitdate")
    published = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat() if ts else None
    budget = p.get("budget") or {}
    cur = (p.get("currency") or {}).get("code") or ""
    btxt = None
    if budget.get("minimum") or budget.get("maximum"):
        btxt = f"{cur} {budget.get('minimum') or '?'}–{budget.get('maximum') or '?'} ({p.get('type') or 'fixed'})".strip()
    country = p.get("_owner_country")
    desc = (p.get("description") or p.get("preview_description") or "").strip()
    jobs = ", ".join(j.get("name", "") for j in (p.get("jobs") or [])[:6])
    bids = (p.get("bid_stats") or {}).get("bid_count")
    return {
        "url": f"https://www.freelancer.com/projects/{seo}", "title": (p.get("title") or "")[:300],
        "evidence_quote": desc[:600], "published_at": published, "page_read": True, "query": f"freelancer api: {query}",
        "kind": "marketplace", "source_api": "freelancer", "source_id": str(p["id"]), "budget": btxt,
        "business": {"type": "unknown", "country": country},
        "facts": {"skills": jobs, "bid_count": bids, "upgrades": [k for k, v in (p.get("upgrades") or {}).items() if v][:5]},
        "board_listing": True,
    }


def in_target_market(c: dict) -> bool:
    """UK/Europe/UAE owners first; an unknown owner country is kept (the gate ranks it), a known other country is dropped
    unless --all-countries is passed (keeps the daily review list focused)."""
    country = ((c.get("business") or {}).get("country") or "").strip().lower()
    return not country or country in TARGET_COUNTRIES


def collect(days: int = 7, queries: Iterable[str] = QUERIES, per_query: int = 50, delay_s: float = 1.0,
            all_countries: bool = False) -> tuple[list[dict], dict]:
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    seen, cands, stats = set(), [], {"requests": 0, "projects": 0, "errors": 0}
    for q in queries:
        try:
            projects = search(q, since, per_query)
            stats["requests"] += 1
        except NotConfigured:
            raise
        except Exception:
            stats["errors"] += 1
            continue
        for p in projects:
            if not in_scope(p):
                stats["out_of_scope"] = stats.get("out_of_scope", 0) + 1
                continue
            c = to_candidate(p, q)
            if c and not all_countries and not in_target_market(c):
                stats["outside_target"] = stats.get("outside_target", 0) + 1
                continue
            if c and c["source_id"] not in seen:
                seen.add(c["source_id"])
                cands.append(c)
        stats["projects"] = len(cands)
        time.sleep(delay_s)
    return cands, stats


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 7
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    try:
        cands, stats = collect(days, all_countries="--all-countries" in argv)
    except NotConfigured as exc:
        print(f"freelancer feed: NOT CONFIGURED ({exc}). See docs/platform/account-activation.md")
        return 0
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w") as fh:
            json.dump(cands, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"freelancer_projects": len(cands), **stats}))
    if not out:
        print(json.dumps(cands, ensure_ascii=False, indent=1)[:20000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
