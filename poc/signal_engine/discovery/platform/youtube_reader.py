"""YouTube buyer-intent collector — official YouTube Data API v3 only.

Finds recent videos on business-automation topics, reads their public comment threads and keeps comments where a business
asks for outside help (explicit buyer) or describes a solvable problem (potential buyer). Creators advertising and people
asking for jobs are labelled, never treated as buyers. Output is for the discovery agent's buying-intent gate.

Access: the API key is a network secret injected by the session proxy as the `X-Goog-Api-Key` header for
www.googleapis.com — this code never sees it. Without it every call fails with 403 and the run reports NOT CONFIGURED.

Quota (default 10,000 units/day per project): search.list = 100 units, commentThreads.list = 1, comments.list = 1,
videos.list = 1. A run is hard-capped by --max-units (default 1,500) and stops before exceeding it.

YouTube API Services Developer Policies: comment text is stored only as a short excerpt, never the author's name or
channel; stored YouTube data is refreshed (re-read through the API) or redacted within 30 days, and a comment deleted on
YouTube is redacted at the next re-check (see `recheck` and solvant.redact_stale_youtube()). Contact is a public reply
to the comment from the owner's own YouTube account; YouTube has no private messages.

  python -m signal_engine.discovery.platform.youtube_reader latest --days 30 [--out out/agent/youtube-YYYYMMDD.json] [--max-units 1500]
  python -m signal_engine.discovery.platform.youtube_reader recheck          # refresh stored comments (<= 30 days), redact gone ones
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
from typing import Callable, Iterable, Optional

API = "https://www.googleapis.com/youtube/v3"
UA = {"User-Agent": "SolvantDiscovery/1.0 (read-only)", "Accept": "application/json"}
COST = {"search": 100, "commentThreads": 1, "comments": 1, "videos": 1}
# (strategy, query): tutorials and explainers where small-business owners ask "can someone set this up for me"
QUERIES = [
    ("yt_crm", "connect shopify to xero tutorial"), ("yt_crm", "hubspot integration small business tutorial"),
    ("yt_crm", "zoho crm automation tutorial"), ("yt_whatsapp", "whatsapp chatbot for business tutorial"),
    ("yt_ai_cs", "ai receptionist small business"), ("yt_ai_cs", "ai customer service chatbot website tutorial"),
    ("yt_invoice", "automate invoices quickbooks tutorial"), ("yt_booking", "automate booking appointments small business"),
    ("yt_stock", "shopify inventory sync multiple channels"), ("yt_workflow", "zapier automation small business tutorial"),
    ("yt_workflow", "n8n automation for small business"), ("yt_workflow", "make.com automation tutorial business"),
]
# a commenter asking for the work to be done (buyer), not asking how to learn it
ASK = re.compile(r"\b(can you (build|set ?up|do|make|create|help me with) (this|it|one|that|something)|how much (would|do|will) (you|it) (charge|cost)|"
                 r"do you (offer|do|provide|take on) (this|services?|clients?|projects?|consult\w*)|(i|we) (want|need|would like) to hire|"
                 r"hire (you|someone|somebody)|looking for (someone|somebody|a developer|an expert|help) (to|who)|"
                 r"can (someone|anyone) (build|set ?up|do|help me (set|build))|need (someone|help) to (set ?up|build|automate)|"
                 r"(will|happy to|willing to) pay|paid (help|project|work)|i need this for my (business|company|shop|store|clinic|salon|agency)|"
                 r"is this (available|something you) (as a service|offer)|how (do|can) i (contact|reach|work with) you)\b", re.I)
BUSINESS = re.compile(r"\b(my|our) ([\w-]+ )?(business|company|shop|store|clinic|practice|salon|agency|restaurant|hotel|firm|team|clients?|"
                      r"customers?|orders?|invoices?|bookings?|appointments?|crm|inventory|website|ecommerce|e-commerce)\b|"
                      r"\b(small business|sme|landlord|bookkeep\w*|accountan\w*|real estate|property management)\b", re.I)
VENDOR = re.compile(r"\b(i|we) (build|offer|provide|create|help businesses|automate)\b|\bdm me\b|\bcheck (out )?my (channel|profile|site)\b|"
                    r"\bour (agency|service|app|tool)\b|\bfiverr\b|\bupwork\.com\b|\bwhatsapp me\b|\bcontact me (for|at)\b", re.I)
HIRING = re.compile(r"\b(are you hiring|hire me|looking for (a )?(job|work|internship)|open to work|i can (work|help) for free)\b", re.I)


class NotConfigured(RuntimeError):
    pass


class QuotaGuard:
    def __init__(self, max_units: int):
        self.max_units, self.used = max_units, 0

    def spend(self, endpoint: str) -> None:
        c = COST[endpoint]
        if self.used + c > self.max_units:
            raise StopIteration(f"quota cap {self.max_units} reached")
        self.used += c


def _get(endpoint: str, params: dict, guard: Optional[QuotaGuard] = None, opener: Callable = urllib.request.urlopen) -> dict:
    if guard:
        guard.spend(endpoint)
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    try:
        with opener(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        body = exc.read()[:400].decode("utf-8", "replace") if hasattr(exc, "read") else ""
        if exc.code == 403 and ("API key" in body or "PERMISSION_DENIED" in body or "keyInvalid" in body or "forbidden" in body.lower()):
            raise NotConfigured("YouTube Data API key missing or not authorised for www.googleapis.com") from None
        if exc.code == 403 and "commentsDisabled" in body:
            return {"items": [], "commentsDisabled": True}
        if exc.code == 404:
            return {"items": []}
        raise


def classify(text: str) -> str:
    """explicit_buyer | potential_buyer | vendor | hiring | irrelevant (the agent confirms each with the buyer gate)."""
    if VENDOR.search(text):
        return "vendor"
    if HIRING.search(text):
        return "hiring"
    if ASK.search(text):
        return "explicit_buyer"
    if BUSINESS.search(text) and re.search(r"\b(manual\w*|hours|struggl\w*|nightmare|keeps? (breaking|failing)|doesn'?t (sync|work)|"
                                           r"can'?t (get|figure)|problem|issue|help)\b", text, re.I):
        return "potential_buyer"
    return "irrelevant"


def comment_url(video_id: str, comment_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}"


def to_candidate(thread: dict, video: dict, strategy: str, query: str) -> Optional[dict]:
    top = ((thread.get("snippet") or {}).get("topLevelComment") or {})
    sn = top.get("snippet") or {}
    text = re.sub(r"\s+", " ", sn.get("textOriginal") or sn.get("textDisplay") or "").strip()
    label = classify(text)
    if label == "irrelevant":
        return None
    vid = (thread.get("snippet") or {}).get("videoId") or video.get("id")
    return {"url": comment_url(vid, top.get("id") or thread.get("id")), "title": text[:120], "evidence_quote": text[:600],
            "published_at": (sn.get("publishedAt") or "")[:10] or None, "page_read": True, "query": f"{strategy}: {query}",
            "kind": "customer" if label in ("explicit_buyer", "potential_buyer") else ("employment" if label == "hiring" else "customer"),
            "source_api": "youtube", "source_id": top.get("id") or thread.get("id"), "signal": label,
            "video": {"id": vid, "title": (video.get("snippet") or {}).get("title", "")[:150]},
            "contact": {"state": "public_reply", "method": "Reply to the public comment from your own YouTube account (YouTube has no private messages)",
                        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
            "facts": {"replies": (thread.get("snippet") or {}).get("totalReplyCount"), "likes": sn.get("likeCount")},
            # the agent completes the gate; creators advertising are labelled promotion, job seekers recruitment
            **({"qualification": {"intent": "seller_offer", "relevance": "not_relevant", "score": 0, "reason": "Vendor advertising in a comment"}}
               if label == "vendor" else {})}


def latest(days: int = 30, queries: Iterable[tuple[str, str]] = QUERIES, max_units: int = 1500, videos_per_query: int = 5,
           get: Callable = _get, delay: float = 0.3) -> tuple[list[dict], list[dict], dict]:
    """Returns (candidates, search log, stats). Stops cleanly at the quota cap."""
    guard = QuotaGuard(max_units)
    since = (datetime.now(timezone.utc) - timedelta(days=days))
    cands, log, seen, seen_videos = [], [], set(), set()
    stats = {"videos": 0, "comments_examined": 0, "comments_disabled": 0, "units": 0, "stopped": None}
    try:
        for strategy, q in queries:
            res = get("search", {"part": "snippet", "q": q, "type": "video", "order": "date", "maxResults": videos_per_query,
                                 "publishedAfter": (since - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ"), "relevanceLanguage": "en"}, guard)
            kept = 0
            for v in res.get("items", []):
                vid = (v.get("id") or {}).get("videoId")
                if not vid or vid in seen_videos:   # a video found by two queries is read once (saves quota)
                    continue
                seen_videos.add(vid)
                stats["videos"] += 1
                th = get("commentThreads", {"part": "snippet", "videoId": vid, "maxResults": 100, "order": "time", "textFormat": "plainText"}, guard)
                if th.get("commentsDisabled"):
                    stats["comments_disabled"] += 1
                for t in th.get("items", []):
                    sn = ((t.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
                    if (sn.get("publishedAt") or "") < since.strftime("%Y-%m-%dT%H:%M:%SZ"):
                        continue
                    stats["comments_examined"] += 1
                    c = to_candidate(t, {"id": vid, "snippet": v.get("snippet") or {}}, strategy, q)
                    if c and c["url"] not in seen:
                        seen.add(c["url"])
                        cands.append(c)
                        kept += c["signal"] in ("explicit_buyer", "potential_buyer")
                time.sleep(delay)
            log.append({"strategy": strategy, "query": q, "lang": "en", "kept": kept})
    except StopIteration as stop:
        stats["stopped"] = str(stop)
    stats["units"] = guard.used
    return cands, log, stats


def fetch_comment(url: str, get: Callable = _get) -> Optional[dict]:
    """Re-read one comment (1 unit). None when deleted or hidden. Used for verification and the 30-day refresh."""
    m = re.search(r"[?&]lc=([\w.-]+)", url)
    if not m:
        return None
    d = get("comments", {"part": "snippet", "id": m.group(1), "textFormat": "plainText"})
    items = d.get("items") or []
    if not items:
        return None
    sn = items[0].get("snippet") or {}
    text = re.sub(r"\s+", " ", sn.get("textOriginal") or sn.get("textDisplay") or "").strip()
    return {"title": text[:120], "text": text[:1500], "created": (sn.get("publishedAt") or "")[:10], "closed": False,
            "contact": {"state": "public_reply", "method": "Reply to the public comment from your own YouTube account (YouTube has no private messages)",
                        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}}


def recheck(limit: int = 100, rpc_fn=None, fetch=fetch_comment) -> dict:
    """Refresh stored YouTube comments well inside the 30-day limit; deleted ones are recorded 'removed' and redacted."""
    if rpc_fn is None:
        from .rest import rpc as rpc_fn
    tok = os.environ.get("SIGNAL_INGEST_TOKEN", "")
    due = [d for d in (rpc_fn("source_checks_due", {"p_token": tok, "p_limit": limit}) or []) if "youtube.com/watch" in d.get("url", "")]
    checks = []
    for d in due:
        try:
            c = fetch(d["url"])
            checks.append({"url": d["url"], "status": "open" if c else "removed", "detail": "" if c else "comment deleted or hidden on YouTube",
                           **({"contact": c["contact"]} if c else {})})
        except NotConfigured:
            raise
        except Exception as exc:
            checks.append({"url": d["url"], "status": "unreachable", "detail": type(exc).__name__})
    res = rpc_fn("record_source_checks", {"p_token": tok, "p_checks": checks}) if checks else {}
    redacted = rpc_fn("redact_stale_youtube", {"p_token": tok}) or {}
    by: dict = {}
    for c in checks:
        by[c["status"]] = by.get(c["status"], 0) + 1
    return {"checked": len(checks), "by_status": by, "database": res, "redacted": redacted}


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["recheck"]:
            print(json.dumps(recheck()))
            return 0
        if argv[:1] != ["latest"]:
            print(__doc__)
            return 2
        days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 30
        units = int(argv[argv.index("--max-units") + 1]) if "--max-units" in argv else 1500
        cands, log, stats = latest(days, max_units=units)
    except NotConfigured as exc:
        print(f"youtube: NOT CONFIGURED ({exc}). Add the YouTube Data API key as a network secret (host www.googleapis.com, header X-Goog-Api-Key).")
        return 0
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w") as fh:
            json.dump({"candidates": cands, "searches": log}, fh, ensure_ascii=False, indent=1)
    labels = {k: sum(c["signal"] == k for c in cands) for k in ("explicit_buyer", "potential_buyer", "vendor", "hiring")}
    print(json.dumps({"youtube": stats, "candidates": len(cands), **labels}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
