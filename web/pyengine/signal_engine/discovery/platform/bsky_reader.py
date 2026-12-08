"""Bluesky (AT Protocol) reader for the discovery task — official public AppView API, read-only, no account.

Endpoints: app.bsky.feed.searchPosts (search) and app.bsky.feed.getPostThread (re-check one post) on api.bsky.app.
Respect for the network's expectations (Bluesky developer guidance): only public posts, minimal excerpts, deletions are
honoured (a re-check that finds the post gone marks the lead removed), no unsolicited DMs — the permitted route is a public
reply unless the author explicitly invites a message, and none when replies are restricted.

Customer language, not developer keywords: each query is a short set of words (Bluesky matches every word), in English
and the main European languages. Output is for the agent to qualify with the buying-intent gate; nothing is stored here.

  python -m signal_engine.discovery.platform.bsky_reader latest --days 7 [--out out/agent/bsky-YYYYMMDD.json]
  python -m signal_engine.discovery.platform.bsky_reader post URL           # re-check one post (exists, replies allowed)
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

API = "https://api.bsky.app/xrpc"
UA = {"User-Agent": "SolvantDiscovery/1.0 (low-volume lead research; read-only)", "Accept": "application/json"}
DELAY_S = 1.0
# (strategy tag, query) — short customer phrases; Bluesky requires every word to match, so two or three words each
QUERIES = [
    ("bluesky_ask", "recommend bookkeeper"), ("bluesky_ask", "recommend CRM"), ("bluesky_ask", "recommend developer"),
    ("bluesky_ask", "anyone know developer"), ("bluesky_ask", "need someone build"), ("bluesky_ask", "pay someone automate"),
    ("bluesky_ask", "looking for automation"), ("bluesky_ask", "zapier help"), ("bluesky_ask", "chatbot for my business"),
    ("bluesky_ask", "integrate shopify"), ("bluesky_ask", "booking system recommend"), ("bluesky_ask", "freelancer recommend website"),
    ("bluesky_problem", "automate invoices"), ("bluesky_problem", "manual data entry"), ("bluesky_problem", "spreadsheet business"),
    ("bluesky_problem", "missed calls"), ("bluesky_problem", "xero"), ("bluesky_problem", "quickbooks"), ("bluesky_problem", "crm nightmare"),
    ("bluesky_eu", "kennt jemand automatisieren"), ("bluesky_eu", "recommandez logiciel"), ("bluesky_eu", "recomiendan software"),
    ("bluesky_eu", "iemand automatiseren"),
]
# a request: a question or an explicit ask for outside help
ASK = re.compile(r"\?|\b(recommend\w*|anyone (know|use|tried|got|have)|does anyone|looking for|need (someone|help|an?|some)|can (someone|anyone)|"
                 r"who can|where (can|do) (i|we) find|is there (an?|any) (tool|app|way|software|service|plugin)|any (tips|ideas|suggestions)|"
                 r"hire|hiring (someone|a)|pay someone|happy to pay|willing to pay|suggestions?|advice|"
                 r"kennt jemand|empfehl\w*|suche|quelqu'un|recommand\w*|conseil\w*|busco|alguien|recomend\w*|iemand|aanrad\w*|tips)\b", re.I)
_BIZ_NOUN = (r"business|biz|shop|store|online store|company|startup|clinic|practice|dental|surgery|agency|salon|spa|restaurant|cafe|bakery|"
             r"bar|pub|hotel|b&b|guest ?house|holiday lets?|airbnb|rentals?|properties|lettings|estate agency|accountancy|bookkeeping|"
             r"law firm|firm|studio|gym|charity|nonprofit|school|nursery|workshop|warehouse|brand|label|team|staff|employees|"
             r"clients?|customers?|orders?|invoices?|quotes?|bookings?|appointments?|payroll|crm|inventory|stock|pos|till|website|"
             r"etsy|shopify|woocommerce|amazon store|ebay store")
BUSINESS = re.compile(rf"\b(my|our|the|a|an) ([\w-]+ )?({_BIZ_NOUN})\b|\b(small business|smb|sme|sole trader|self[- ]employed|freelance business|"
                      r"landlord|tenants?|clients?|customers?|invoic\w*|bookkeep\w*|payroll|my etsy|my shopify|e-?commerce|"
                      r"firma|unternehmen|kunden|rechnung\w*|laden|praxis|entreprise|factur\w*|boutique|cabinet|negocio|empresa|clientes|"
                      r"tienda|bedrijf|klanten|factur\w*|winkel)\b", re.I)
# sellers, adverts, job ads and own-content promotion; a link alone is NOT a reason to drop (buyers link their site or stack)
NOT_BUYER = re.compile(r"\[for hire\]|#forhire|\bhire me\b|\b(we|i) (help|build|automate|create|offer|design)\b|\bour (app|tool|platform|service|"
                       r"agency|software|solution|course|team can)\b|\bdm (me|us) (for|to get)\b|\bcheck out (our|my)\b|\blink in bio\b|"
                       r"\bsign up\b|\bfree trial\b|\bbook a (free )?(call|demo|consultation)\b|#hiring\b|\bwe'?re hiring\b|"
                       r"\bjob (alert|opening)\b|\bapply (now|here|today)\b|\b(read|see) (our|my) (new |latest )?(guide|blog|post|article)\b|"
                       r"\bwebinar\b|\bnewsletter\b|\bpromo code\b|\bdiscount\b|\d+% off\b|#ad\b|\bsponsored\b|"
                       r"\bis now (available|live|in)\b|\bnew release\b|\bjust saw\b|\bpro tip\b|\bhere'?s (your|one|a) (tip|guide)\b", re.I)
_PM = re.compile(r"\b(dm|message|email|e-mail|contact) me\b|\bmy (dms|inbox) (are|is) open\b|\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b", re.I)


def _get(path: str, params: dict) -> dict:
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return json.load(r)


def post_url(p: dict) -> str:
    return f"https://bsky.app/profile/{p['author']['handle']}/post/{p['uri'].rsplit('/', 1)[-1]}"


def contact_state(p: dict, text: str) -> dict:
    """Public reply unless the author restricted replies (threadgate) — then only an explicit invitation counts."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    restricted = bool((p.get("viewer") or {}).get("replyDisabled") or p.get("threadgate"))
    invite = _PM.search(text or "")
    if invite:
        return {"state": "private_invited", "method": f"Message @{p['author']['handle']} on Bluesky (invited in the post; needs a Bluesky account)",
                "evidence": invite.group(0)[:80], "checked_at": now, "public_reply": not restricted}
    if not restricted:
        return {"state": "public_reply", "method": "Reply to the public post on Bluesky (needs a Bluesky account; no unsolicited DMs)", "checked_at": now}
    return {"state": "none", "method": "Replies restricted by the author and no private contact invited", "checked_at": now}


def classify(text: str) -> Optional[str]:
    """'ask' (explicit request in a business context), 'problem' (business problem, no request) or None (drop)."""
    if NOT_BUYER.search(text) or not BUSINESS.search(text):
        return None
    return "ask" if ASK.search(text) else "problem"


def to_candidate(p: dict, strategy: str, query: str) -> Optional[dict]:
    rec = p.get("record") or {}
    text = re.sub(r"\s+", " ", rec.get("text") or "").strip()
    kind = classify(text)
    if not kind:
        return None
    return {"url": post_url(p), "title": text[:120], "evidence_quote": text[:600], "published_at": (rec.get("createdAt") or "")[:10] or None,
            "page_read": True, "query": f"{strategy}: {query}", "kind": "customer", "source_api": "bluesky",
            "source_id": p.get("uri"), "signal": kind, "author": p["author"].get("handle"), "contact": contact_state(p, text),
            "facts": {"replies": p.get("replyCount"), "likes": p.get("likeCount"), "langs": rec.get("langs")}}


def search(query: str, since: str, limit: int = 50) -> list[dict]:
    return _get("app.bsky.feed.searchPosts", {"q": query, "limit": limit, "sort": "latest", "since": since}).get("posts", [])


def latest(days: int = 7, queries: Iterable[tuple[str, str]] = QUERIES, delay: float = DELAY_S) -> tuple[list[dict], list[dict]]:
    """Run every query once; return (candidates, search log). The search log feeds the feedback report (strategy yield)."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    seen, cands, log = set(), [], []
    for strategy, q in queries:
        try:
            posts = search(q, since)
        except Exception as exc:   # one failing query must not stop the run
            log.append({"strategy": strategy, "query": q, "lang": "multi", "kept": 0, "error": type(exc).__name__})
            continue
        kept = 0
        for p in posts:
            c = to_candidate(p, strategy, q)
            if c and c["url"] not in seen:
                seen.add(c["url"])
                cands.append(c)
                kept += 1
        log.append({"strategy": strategy, "query": q, "lang": "multi", "kept": kept, "returned": len(posts)})
        time.sleep(delay)
    return cands, log


def fetch_post(url: str) -> Optional[dict]:
    """Re-check one post from the official API: None when deleted; otherwise text, date and the current contact state."""
    m = re.match(r"https://bsky\.app/profile/([^/]+)/post/([A-Za-z0-9]+)", url)
    if not m:
        return None
    uri = f"at://{m.group(1)}/app.bsky.feed.post/{m.group(2)}"
    try:
        d = _get("app.bsky.feed.getPostThread", {"uri": uri, "depth": 0, "parentHeight": 0})
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            return None
        raise
    p = (d.get("thread") or {}).get("post")
    if not p or (d.get("thread") or {}).get("$type", "").endswith("notFoundPost"):
        return None
    text = re.sub(r"\s+", " ", (p.get("record") or {}).get("text") or "").strip()
    return {"title": text[:120], "text": text[:1500], "created": ((p.get("record") or {}).get("createdAt") or "")[:10],
            "closed": False, "contact": contact_state(p, text)}


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["post"] and len(argv) > 1:
        print(json.dumps(fetch_post(argv[1]), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] != ["latest"]:
        print(__doc__)
        return 2
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 7
    cands, log = latest(days)
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w") as fh:
            json.dump({"candidates": cands, "searches": log}, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"bluesky_candidates": len(cands), "asks": sum(c["signal"] == "ask" for c in cands),
                      "problems": sum(c["signal"] == "problem" for c in cands), "queries": len(log),
                      "returned": sum(x.get("returned", 0) for x in log)}))
    if not out:
        for c in cands:
            print(json.dumps({k: c[k] for k in ("url", "published_at", "signal", "evidence_quote")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
