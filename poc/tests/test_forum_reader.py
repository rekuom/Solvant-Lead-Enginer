"""forum_reader: listing filter and topic parsing (no network)."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from signal_engine.discovery.platform import forum_reader as fr

NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


class ForumReader(unittest.TestCase):
    def test_filter_keeps_fresh_buyer_topics_only(self):
        topics = [
            {"id": 1, "slug": "a", "title": "Looking to Hire an n8n Expert to Build a Lead Workflow", "created_at": "2026-11-18T10:00:00Z", "posts_count": 1},
            {"id": 2, "slug": "b", "title": "[For Hire] n8n automation builder", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 3, "slug": "c", "title": "[HIRING] Full-Time CRM Engineer | $2,000/month", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 6, "slug": "f", "title": "Volunteer AI ambassadors wanted", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 7, "slug": "g", "title": "Bubble Developer available: MVPs, booking platforms & app fixes", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 8, "slug": "h", "title": "Open to Opportunities - Full-Stack Developer / Tech Lead", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 9, "slug": "i", "title": "Taking on new clients for n8n builds", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 4, "slug": "d", "title": "Looking for BD & Referral Partners — Commission-Based", "created_at": "2026-11-18T10:00:00Z"},
            {"id": 5, "slug": "e", "title": "Hiring: Make.com + Airtable specialist", "created_at": "2026-10-01T10:00:00Z"},
        ]
        out = fr.filter_topics(topics, "community.n8n.io", days=3, now=NOW)
        self.assertEqual([(o["url"], o["kind"]) for o in out],
                         [("https://community.n8n.io/t/a/1", "project_or_partner"), ("https://community.n8n.io/t/c/3", "employment")])

    def test_topic_text_strips_html(self):
        d = {"title": "T", "created_at": "2026-11-17T00:00:00Z", "closed": True,
             "post_stream": {"posts": [{"cooked": "<p>Need a <b>Gumroad</b> &amp; Airtable integration</p>"}]}}
        self.assertEqual(fr.topic_text(d)["text"], "Need a Gumroad & Airtable integration")

    def test_only_approved_forums_are_read(self):
        self.assertIn("error", fr.thread(["https://www.reddit.com/r/x/comments/1/a"])[0])


class Watch(unittest.TestCase):
    """Frequent watch: only open, non-seller, non-employment buyer topics, each once (no network)."""

    def test_watch_keeps_open_buyers_only(self):
        from unittest import mock
        from signal_engine.discovery.platform import forum_reader as fr
        listed = [{"url": "https://community.make.com/t/a/1", "title": "Integration from WPForms to Capsule CRM", "kind": "project_or_partner"},
                  {"url": "https://community.make.com/t/a/1", "title": "Integration from WPForms to Capsule CRM", "kind": "project_or_partner"},
                  {"url": "https://community.make.com/t/b/2", "title": "Synexa | AI document automation", "kind": "project_or_partner"},
                  {"url": "https://community.n8n.io/t/c/3", "title": "Booking bot", "kind": "project_or_partner"},
                  {"url": "https://community.n8n.io/t/d/4", "title": "Ops lead", "kind": "employment"}]
        texts = {"https://community.make.com/t/a/1": {"text": "My client uses WPForms. Looking for someone I can brief to set up the scenarios.", "closed": False},
                 "https://community.make.com/t/b/2": {"text": "Hi! We’re Synexa, an automation studio based in Madrid.", "closed": False},
                 "https://community.n8n.io/t/c/3": {"text": "We need help with the backend logic.", "closed": True}}
        seen = []

        def fake_thread(urls, max_threads=25):
            seen.extend(urls)
            return [{"url": u, "title": "t", **texts[u], "seller": bool(fr.SELLER_BODY.search(texts[u]["text"])),
                     "contact": fr.contact_state("community.n8n.io", {"closed": texts[u]["closed"]}, texts[u]["text"], get=lambda x: {"user": {"username": "a"}})}
                    for u in urls]
        with mock.patch.object(fr, "latest", return_value=listed), mock.patch.object(fr, "thread", side_effect=fake_thread):
            out = fr.watch(2)
        self.assertEqual([t["url"] for t in out], ["https://community.make.com/t/a/1"])
        self.assertEqual(len(seen), 3)    # deduplicated; the employment topic is never opened

    def test_seller_adverts_detected_in_first_post(self):
        from signal_engine.discovery.platform import forum_reader as fr
        for t in ["I’m Katerina, an integration engineer specializing in Make apps. What I can help with",
                  "Hi Makers, we’re Occelatus Labs, a small automation studio founded in 2026.",
                  "I’m Iris, founder of Brugts Services. Free call.",
                  "My name is Mustafa, and I’m looking for small n8n automation projects"]:
            self.assertTrue(fr.SELLER_BODY.search(t), t)
        for t in ["My client has started using WPForms; so looking for someone that I can brief",
                  "We are currently building out an automated booking flow and we need some help"]:
            self.assertFalse(fr.SELLER_BODY.search(t), t)


class ContactState(unittest.TestCase):
    """Contact route = what the source permits now; a closed thread with an invited private message stays reachable."""
    ACTIVE = staticmethod(lambda u: {"user": {"username": "buyer"}})

    def state(self, closed, text, get=None):
        d = {"closed": closed, "details": {"created_by": {"username": "buyer"}}}
        return fr.contact_state("community.n8n.io", d, text, get=get or self.ACTIVE)

    def test_states(self):
        self.assertEqual(self.state(False, "We need help building this.")["state"], "public_reply")
        c = self.state(True, "Drop a comment below or send me a message with your portfolio.")
        self.assertEqual((c["state"], c["public_reply"]), ("private_invited", False))
        self.assertIn("@buyer", c["method"])
        self.assertEqual(self.state(True, "We need help building this.")["state"], "none")
        self.assertIn("E-mail", self.state(True, "Contact: ops@example.co.uk")["method"])

    def test_invitation_needs_an_active_poster(self):
        import urllib.error
        def gone(u):
            raise urllib.error.HTTPError(u, 404, "nf", {}, None)
        def down(u):
            raise TimeoutError()
        self.assertEqual(self.state(True, "DM me if interested", get=gone)["state"], "none")
        self.assertEqual(self.state(True, "DM me if interested", get=down)["state"], "unverified")
        suspended = lambda u: {"user": {"username": "buyer", "suspended_till": "2027-01-01"}}
        self.assertEqual(self.state(True, "DM me if interested", get=suspended)["state"], "none")


class Signals(unittest.TestCase):
    def test_problem_titles_and_solicitation(self):
        from signal_engine.discovery.platform import forum_reader as fr
        self.assertTrue(fr.PROBLEM.search("Keeping stock numbers in sync between Shopify and Etsy"))
        self.assertTrue(fr.PROBLEM.search("How do you stop subscription renewals automatically when a customer refunds"))
        self.assertFalse(fr.PROBLEM.search("Remove Price In Horizon Theme"))
        self.assertTrue(fr.SIGNAL_SELLER.search("[Offer] $49 Fix File for your products"))
        self.assertTrue(fr.SIGNAL_SELLER.search("Looking for 5 multi-location stores to test bundle stock sync (free, I'm the developer)"))
        self.assertTrue(fr.SOLICIT.search("We are happy to pay someone to set this up"))
        self.assertFalse(fr.SOLICIT.search("How do others deal with locked PDFs in a loop?"))
