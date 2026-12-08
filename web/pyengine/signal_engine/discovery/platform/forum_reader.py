"""Read-only helper for the scheduled discovery task: fresh 'hiring' topics from public Discourse forums.

Uses only public endpoints that the forums' robots.txt allows (category listing + single topic JSON), one listing request
per forum per run plus at most --max-threads topic reads, with a polite delay and an identifying User-Agent. No login, no
search endpoints, no crawling of pagination. Output is for the agent to qualify; nothing is stored here.

  python -m signal_engine.discovery.platform.forum_reader latest --days 7            # fresh hiring topics (titles + urls)
  python -m signal_engine.discovery.platform.forum_reader thread URL [URL...]        # topic text for qualification
  python -m signal_engine.discovery.platform.forum_reader watch --days 2             # open, non-seller buyer topics (frequent watch)
  python -m signal_engine.discovery.platform.forum_reader signals --days 7           # business owners describing solvable problems
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

UA = {"User-Agent": "SolvantDiscovery/1.0 (low-volume lead research; respects robots.txt)"}
FORUMS = [  # (host, category slug, category id) — public hiring categories (robots.txt permits listing + topic JSON)
    ("community.make.com", "hire-help", 74),
    ("community.n8n.io", "jobs", 13),
    ("forum.bubble.io", "jobs-freelance", 13),
    ("community.weweb.io", "jobs", 22),
    ("community.activepieces.com", "marketplace", 8),
    ("community.latenode.com", "find-the-perfect-partner-to-support-your-business-needs", 9),
    ("community.make.com", "hire-a-pro", 50),
    ("community.shopify.com", "job-listings", 334),
    ("forum.uipath.com", "uipath-jobs", 26),
    ("discuss.frappe.io", "job", 63),          # ERPNext/Frappe users (often UAE/KSA SMEs) hiring implementers
]
FORUM_HOSTS = {h for h, _, _ in FORUMS}
DELAY_S = 1.5
SELLER = re.compile(r"\[?\s*for\s*hire\s*\]?|\bi will\b|\boffer(ing)? (my|our) services\b|\bavailable (for|to)\b|"
                    r"\b(developer|designer|expert|freelancer|agency|engineer|consultant)s? (is |are )?available\b|"
                    r"\bopen to (new )?(work|projects|opportunit\w*|roles|clients)\b|\btaking on (new )?(clients|projects)\b|"
                    r"\bhire me\b|\[offer|\bmy services\b|\bportfolio\b|\blooking for (new )?(clients|projects|work)\b", re.I)
# not demand at all: unpaid / commission-only / internships / volunteers / sales-partner recruiting
NOT_DEMAND = re.compile(r"\binternship\b|\bvolunteer\b|\bcommission[- ](based|only)\b|\bunpaid\b|\bsweat equity\b|"
                        r"\breferral partners?\b|\bbusiness development\b|\bBD\b|\bco-?founder\b", re.I)
# employment: kept, but labelled so it lands in the separate recruitment pipeline (F), never mixed with customers
EMPLOYMENT = re.compile(r"\bfull[- ]time\b|\bsalary\b|\bper (month|year|annum)\b|/month\b|\bk/yr\b|\bbenefits\b|\bpermanent\b|"
                        r"\bjoin our team\b|\bhybrid\b|\bon-?site\b", re.I)


# a seller's advert written as a normal post (common in "Hire a Pro" sections): judged on the opening of the first post
SELLER_BODY = re.compile(r"\bwhat i can (help|do)\b|\bi speciali[sz]e in\b|\bhire me\b|\bmy services\b|\bbook a (free )?(call|consultation)\b|"
                         r"\bdm me (for|if)\b|\bi(?:['’]| a)m an? (\w+ )?(integration|automation|n8n|make|ai|software|full[- ]stack) "
                         r"(engineer|specialist|expert|developer|consultant)\b|\bwe (are|['’]re) an? (\w+ )?(agency|studio|team) (that|who|specialising|specializing)\b|"
                         r"\bportfolio\s*:|\bcase studies\b|\bwe(?:['’]| a)re [A-Z]?\w+( \w+)?, an? (\w+ )*(studio|agency|consultancy)\b|"
                         r"\bwhat we (build|do|offer)\b|\bour (new )?(all-in-one |white-label\w* )?services?\b|\bhow we work\b|\bwhite-?label|"
                         r"\bfounder of [A-Z]\w+ (services|agency|studio|labs?|consulting)\b|\bfree (discovery )?call\b|"
                         r"\bi(?:['’]| a)m looking for ([\w-]+ ){0,4}(projects|clients|tasks|opportunities)\b", re.I)


# the poster explicitly invites private contact (message, DM, e-mail) — the only basis for a "private_invited" route
PM_INVITE = re.compile(r"\b(send|drop|shoot) (me|us) an? (private |direct |quick |short )?(message|msg|dm|pm|note|line|email|e-mail)\b|"
                       r"\b(message|dm|pm|email|e-mail|contact) (me|us)( directly| privately)?\b|\breach out (to (me|us) )?(directly|privately|via)\b|"
                       r"\b(private|direct) message\b|\bin (my|the) (dms?|inbox)\b|\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b", re.I)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b", re.I)
FORUM_NAMES = {"community.make.com": "Make community", "community.n8n.io": "n8n community", "forum.bubble.io": "Bubble forum",
               "community.weweb.io": "WeWeb community", "community.activepieces.com": "Activepieces community",
               "community.latenode.com": "Latenode community", "community.shopify.com": "Shopify community", "forum.uipath.com": "UiPath forum",
               "discuss.frappe.io": "ERPNext/Frappe forum"}


def poster_active(host: str, username: str, get=None) -> Optional[bool]:
    """Public profile check: the account still exists and is not suspended or silenced. None when it cannot be read."""
    if not username:
        return None
    try:
        u = (get or _get)(f"https://{host}/u/{urllib.parse.quote(username)}.json").get("user") or {}
    except urllib.error.HTTPError as exc:
        return False if exc.code == 404 else None
    except Exception:
        return None
    return bool(u.get("username")) and not u.get("suspended_till") and not u.get("silenced_till")


def contact_state(host: str, d: dict, text: str, get=None) -> dict:
    """What the source itself permits, checked now:
    public_reply     the thread is open: reply publicly (needs a free forum account)
    private_invited  the poster explicitly invites a message or e-mail AND their account is active (valid even if the thread is closed)
    unverified       an invitation exists but the poster's account could not be confirmed
    none             the thread is closed/archived and no private contact is invited, or the poster's account is gone
    A forum domain alone never counts: anonymous visitors cannot see whether a member accepts messages, so the private route
    needs the poster's own invitation."""
    forum = FORUM_NAMES.get(host, host)
    user = ((d.get("details") or {}).get("created_by") or {}).get("username") or \
        (((d.get("post_stream") or {}).get("posts") or [{}])[0] or {}).get("username") or ""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    is_open = not (d.get("closed") or d.get("archived"))
    invite = PM_INVITE.search(text or "")
    if invite:
        active = poster_active(host, user, get)
        if active:
            how = ("E-mail address given in the post" if _EMAIL.search(invite.group(0))
                   else f"Private message to @{user} on the {forum} (invited in the post; needs a free forum account)")
            return {"state": "private_invited", "method": how, "evidence": invite.group(0)[:80], "checked_at": now, "public_reply": is_open}
        if active is False:
            return {"state": "none", "method": "The poster's account is no longer active", "evidence": invite.group(0)[:80], "checked_at": now}
        return {"state": "unverified", "method": "Invitation found, but the poster's profile could not be read", "evidence": invite.group(0)[:80],
                "checked_at": now, "public_reply": is_open}
    if is_open:
        return {"state": "public_reply", "method": f"Reply in the public thread on the {forum} (needs a free forum account)", "checked_at": now}
    return {"state": "none", "method": "Thread closed and no private contact invited", "checked_at": now}


def _get(url: str) -> dict:
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))


def filter_topics(topics: Iterable[dict], host: str, days: int, now: Optional[datetime] = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cut = now - timedelta(days=days)
    out = []
    for t in topics:
        created = datetime.fromisoformat(str(t.get("created_at", "")).replace("Z", "+00:00"))
        title = str(t.get("title") or "")
        if created < cut or SELLER.search(title) or NOT_DEMAND.search(title):
            continue
        out.append({"url": f"https://{host}/t/{t.get('slug') or 'topic'}/{t['id']}", "title": title,
                    "created": created.date().isoformat(), "posts": t.get("posts_count"),
                    "kind": "employment" if EMPLOYMENT.search(title) else "project_or_partner"})
    return out


def latest(days: int = 7) -> list[dict]:
    found = []
    for host, slug, cid in FORUMS:
        try:
            data = _get(f"https://{host}/c/{slug}/{cid}.json")
            found += filter_topics(data["topic_list"]["topics"], host, days)
        except Exception as exc:   # one forum failing must not stop the others
            found.append({"error": f"{host}: {type(exc).__name__}"})
        time.sleep(DELAY_S)
    return found


def topic_text(d: dict, host: Optional[str] = None) -> dict:
    p = (d.get("post_stream") or {}).get("posts", [{}])[0]
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p.get("cooked", "")))).strip()
    extra = {"contact": contact_state(host, d, text)} if host else {}
    # availability evidence: an open thread is not an unawarded project — record the poster's own last activity and competition
    posts = (d.get("post_stream") or {}).get("posts") or []
    op = (posts[0] if posts else {}).get("username")
    own = [q.get("created_at", "") for q in posts if q.get("username") == op]
    extra["poster_last_post"] = max(own)[:10] if own else None
    extra["other_repliers"] = len({q.get("username") for q in posts[1:] if q.get("username") != op})
    return {"title": d.get("title"), "created": str(d.get("created_at", ""))[:10], "closed": d.get("closed"), "text": text[:1500],
            "replies": max(0, int(d.get("posts_count") or 1) - 1), "seller": bool(SELLER_BODY.search(text[:600])), **extra}


def watch(days: int = 2, max_threads: int = 25) -> list[dict]:
    """Frequent lightweight check: fresh hiring topics, minus sellers, jobs and threads with no permitted contact route.
    A closed thread is kept when the poster explicitly invites private contact and their account is active.
    Two listing requests per forum and one topic read per fresh topic, with the polite delay. The ingest deduplicates."""
    fresh = list({t["url"]: t for t in latest(days) if "error" not in t and t.get("kind") != "employment"}.values())  # a topic can sit in two categories
    out = []
    for t in thread([t["url"] for t in fresh], max_threads):
        if t.get("error") or t.get("seller") or SELLER.search(t.get("text", "")[:300]):
            continue
        if (t.get("contact") or {}).get("state") == "none":   # closed and no private contact invited: nothing permitted
            continue
        if EMPLOYMENT.search(t.get("text", "")[:800]):
            continue
        out.append(t)
    return out


def fetch_topic(url: str) -> Optional[dict]:
    """Official Discourse topic JSON for an approved forum URL (used for automatic source verification)."""
    m = re.match(r"https://([^/]+)/t/(?:[^/]+/)?(\d+)", url)
    if not m or m.group(1) not in FORUM_HOSTS:
        return None
    return topic_text(_get(f"https://{m.group(1)}/t/{m.group(2)}.json"), m.group(1))


def thread(urls: list[str], max_threads: int = 25) -> list[dict]:
    out = []
    for u in urls[:max_threads]:
        m = re.match(r"https://([^/]+)/t/(?:[^/]+/)?(\d+)", u)
        if not m or m.group(1) not in FORUM_HOSTS:
            out.append({"url": u, "error": "not an approved forum thread"})
            continue
        try:
            out.append({"url": u.split("?")[0], **topic_text(_get(f"https://{m.group(1)}/t/{m.group(2)}.json"), m.group(1))})
        except Exception as exc:
            out.append({"url": u, "error": type(exc).__name__})
        time.sleep(DELAY_S)
    return out


# business-owner problem signals: categories where merchants and operators describe their own operational problems
SIGNAL_SOURCES = [("community.shopify.com", slug, cid) for slug, cid in [
    ("accounting-taxes", 223), ("shopify-flow", 304), ("shopify-apps", 186), ("retail-point-of-sale", 180),
    ("payments-shipping-fulfilment", 217), ("data-analytics", 293), ("ask-offer", 294), ("shopify-plus", 88),
    ("productivity", 285), ("ai-build-your-business", 308), ("shopify-discussion", 95)]] + [
    ("community.make.com", "questions", 66), ("community.n8n.io", "questions", 12)]
PROBLEM = re.compile(r"\b(manual(ly)?|by hand|automat\w*|sync\w*|integrat\w*|connect\w*|import\w*|export\w*|spreadsheet|excel|csv|"
                     r"google sheets?|xero|quickbooks|sage|netsuite|erp|crm|hubspot|zoho|salesforce|klaviyo|whatsapp|invoic\w*|"
                     r"bookkeep\w*|reconcil\w*|inventory|stock (levels?|numbers?|sync)|multiple (stores|locations|channels)|duplicate\w*|"
                     r"every (day|week|order)|time[- ]consuming|workflow|chat ?bot|customer (service|support|enquir\w*)|missed|data entry|"
                     r"report\w*|subscriptions?|refunds?|orders?)\b", re.I)
SOLICIT = re.compile(r"\b(hire|hiring|looking for (a|an|someone)|need (a|an) (developer|expert|freelancer|consultant|agency|partner)|"
                     r"recommend (a|an|someone|any) (developer|expert|agency|consultant|freelancer|partner)|(will|happy to|willing to) pay|"
                     r"paid (help|work|project)|budget|quote)\b", re.I)
SIGNAL_SELLER = re.compile(r"\[offer\]|\bdisclosure\b|\bi'?m the developer\b|\bour app\b|\bfree (audit|score|kit|trial)\b|\bi built\b|"
                           r"\bwe built\b|\bfor hire\b|\blooking for \d+ (stores|merchants|shops)\b", re.I)


def signals(days: int = 7, max_threads: int = 30) -> dict:
    """Business-problem signals: fresh topics whose title describes an operational problem Solvant can solve. Each is opened
    once; `solicited` marks an explicit request for outside help. The agent decides: explicit request -> buyer gate;
    problem only -> potential prospect (never a confirmed buyer). Sellers and vendor 'research' posts are dropped."""
    cut = datetime.now(timezone.utc) - timedelta(days=days)
    hits, stats = [], {}
    for host, slug, cid in SIGNAL_SOURCES:
        try:
            topics = _get(f"https://{host}/c/{slug}/{cid}/l/latest.json")["topic_list"]["topics"]
        except Exception as exc:
            stats[f"{host}/{slug}"] = f"error: {type(exc).__name__}"
            continue
        fresh = [t for t in topics if not t.get("pinned")
                 and datetime.fromisoformat(str(t["created_at"]).replace("Z", "+00:00")) > cut]
        keep = [t for t in fresh if PROBLEM.search(t.get("title") or "") and not SIGNAL_SELLER.search(t.get("title") or "")]
        stats[f"{host}/{slug}"] = {"fresh": len(fresh), "problem_titles": len(keep)}
        hits += [f"https://{host}/t/{t.get('slug') or 'topic'}/{t['id']}" for t in keep]
        time.sleep(DELAY_S)
    items = []
    for t in thread(list(dict.fromkeys(hits)), max_threads):
        if t.get("error") or t.get("seller") or SIGNAL_SELLER.search(t.get("text", "")[:400]):
            continue
        t["solicited"] = bool(SOLICIT.search(f"{t.get('title', '')} {t.get('text', '')}"))
        items.append(t)
    return {"sources": stats, "items": items}


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["latest"]:
        days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 7
        print(json.dumps(latest(days), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["watch"]:
        days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 2
        print(json.dumps(watch(days), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["signals"]:
        days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 7
        print(json.dumps(signals(days), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["thread"]:
        print(json.dumps(thread(argv[1:]), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
