"""YouTube collector (no network): comment classification, quota cap, not-configured path and the ingest gate."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from signal_engine.discovery.platform import agent_ingest as ai
from signal_engine.discovery.platform import youtube_reader as yt

RECENT = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
OLD = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")


def thread(cid, text, when=RECENT, vid="vid123"):
    return {"id": cid, "snippet": {"videoId": vid, "totalReplyCount": 0,
            "topLevelComment": {"id": cid, "snippet": {"textOriginal": text, "publishedAt": when, "likeCount": 1}}}}


class Classify(unittest.TestCase):
    def test_realistic_comments(self):
        cases = {
            "Can you set this up for my salon? We lose bookings every weekend. How much would you charge?": "explicit_buyer",
            "We need someone to build this Shopify to Xero sync for our shop, happy to pay": "explicit_buyer",
            "Do you offer this as a service? I need this for my business, invoices take me hours.": "explicit_buyer",
            "Our CRM doesn't sync with our booking tool and we copy everything manually, nightmare for my business": "potential_buyer",
            "We build AI chatbots for businesses, DM me for a free demo": "vendor",
            "Great tutorial, check out my channel for more n8n videos": "vendor",
            "Are you hiring? I can work for free to learn": "hiring",
            "Great video, thanks!": "irrelevant",
            "How do I install n8n on Windows?": "irrelevant",
        }
        for text, label in cases.items():
            self.assertEqual(yt.classify(text), label, text)

    def test_candidate_has_link_date_and_public_reply_route(self):
        c = yt.to_candidate(thread("Ugx1", "Can you build this for my clinic? Happy to pay."), {"id": "vid123", "snippet": {"title": "AI receptionist"}}, "yt_ai_cs", "q")
        self.assertEqual(c["url"], "https://www.youtube.com/watch?v=vid123&lc=Ugx1")
        self.assertEqual((c["signal"], c["source_api"], c["contact"]["state"]), ("explicit_buyer", "youtube", "public_reply"))
        self.assertNotIn("author", c)                                  # no author identity stored
        v = yt.to_candidate(thread("Ugx2", "We build chatbots, DM me"), {"id": "vid123"}, "s", "q")
        self.assertEqual(v["qualification"]["intent"], "seller_offer")


class Collect(unittest.TestCase):
    def fake(self, calls):
        def get(endpoint, params, guard=None):
            if guard:
                guard.spend(endpoint)
            calls.append(endpoint)
            if endpoint == "search":
                return {"items": [{"id": {"videoId": "v1"}, "snippet": {"title": "Zapier tutorial"}}]}
            return {"items": [thread("c1", "Can someone set this up for my small business? Will pay.", vid="v1"),
                              thread("c2", "Nice video", vid="v1"), thread("c3", "Can you build this for my shop?", when=OLD, vid="v1")]}
        return get

    def test_quota_cap_and_recent_only(self):
        calls = []
        cands, log, stats = yt.latest(days=30, queries=[("s", "a"), ("s", "b"), ("s", "c")], max_units=202, get=self.fake(calls), delay=0)
        self.assertEqual(calls.count("search"), 2)                     # third search would exceed the 202-unit cap
        self.assertTrue(stats["stopped"])
        self.assertLessEqual(stats["units"], 202)
        self.assertEqual([c["url"] for c in cands], ["https://www.youtube.com/watch?v=v1&lc=c1"])   # old and irrelevant dropped
        self.assertEqual(stats["comments_examined"], 2)

    def test_not_configured_is_reported_not_faked(self):
        def denied(endpoint, params, guard=None):
            raise yt.NotConfigured("no key")
        with self.assertRaises(yt.NotConfigured):
            yt.latest(get=denied, delay=0)


class Gate(unittest.TestCase):
    def cand(self):
        return yt.to_candidate(thread("Ugx9", "Can you set this up for my dental practice? How much would you charge?"), {"id": "vid9"}, "yt", "q")

    def test_api_verified_and_deleted_comment_rejected(self):
        rec = ai.to_record(self.cand())
        self.assertEqual((rec.source_key, rec.verification), ("youtube_comments", "api_verified"))
        out = ai.verify_source(rec, fetch_youtube=lambda u: {"text": "same", "contact": {"state": "public_reply", "method": "Reply"}})
        self.assertEqual(out.meta["contact"]["state"], "public_reply")
        with self.assertRaises(ai.Rejected):
            ai.verify_source(ai.to_record(self.cand()), fetch_youtube=lambda u: None)

    def test_recheck_marks_deleted_comments_and_redacts(self):
        calls = []

        def rpc(fn, args):
            calls.append((fn, args))
            if fn == "source_checks_due":
                return [{"url": "https://www.youtube.com/watch?v=v&lc=gone"}, {"url": "https://community.make.com/t/x/1"}]
            return {"redacted": 1} if fn == "redact_stale_youtube" else {"recorded": 1}
        out = yt.recheck(rpc_fn=rpc, fetch=lambda u: None)
        self.assertEqual(out["by_status"], {"removed": 1})              # forum lead untouched by the YouTube recheck
        self.assertEqual([f for f, _ in calls], ["source_checks_due", "record_source_checks", "redact_stale_youtube"])
