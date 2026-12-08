"""Bluesky reader (no network): customer-language classification, contact routes and the ingest gate."""
from __future__ import annotations

import unittest

from signal_engine.discovery.platform import agent_ingest as ai
from signal_engine.discovery.platform import bsky_reader as bs


def post(text, handle="owner.bsky.social", rid="3abc", reply_disabled=False):
    return {"uri": f"at://did:plc:x/app.bsky.feed.post/{rid}", "author": {"handle": handle},
            "record": {"text": text, "createdAt": "2026-12-07T10:00:00Z"}, "replyCount": 0,
            "viewer": {"replyDisabled": reply_disabled}}


class Classify(unittest.TestCase):
    def test_asks_problems_and_adverts(self):
        self.assertEqual(bs.classify("Can anyone recommend someone to connect our Shopify store to Xero? Our invoices take hours."), "ask")
        self.assertEqual(bs.classify("Our small business still copies every booking into a spreadsheet by hand."), "problem")
        self.assertIsNone(bs.classify("We help small businesses automate invoices. Book a call!"))
        self.assertIsNone(bs.classify("WooCommerce Xero Integration 1.9 is now available https://example.com"))
        self.assertIsNone(bs.classify("Anyone recommend a good sci-fi book?"))          # no business context

    def test_contact_routes(self):
        self.assertEqual(bs.contact_state(post("x"), "Can anyone recommend a CRM for my shop?")["state"], "public_reply")
        self.assertEqual(bs.contact_state(post("x", reply_disabled=True), "Need help with our CRM")["state"], "none")
        c = bs.contact_state(post("x", reply_disabled=True), "Looking for help with my shop's CRM, DM me")
        self.assertEqual((c["state"], c["public_reply"]), ("private_invited", False))

    def test_candidate_and_url(self):
        c = bs.to_candidate(post("Can anyone recommend someone to automate our invoices? My small business is drowning."), "bluesky_ask", "q")
        self.assertEqual(c["url"], "https://bsky.app/profile/owner.bsky.social/post/3abc")
        self.assertEqual((c["source_api"], c["signal"], c["published_at"]), ("bluesky", "ask", "2026-12-07"))


class Ingest(unittest.TestCase):
    def cand(self):
        return bs.to_candidate(post("Can anyone recommend someone to automate our invoices? My small business is drowning."), "bluesky_ask", "q")

    def test_api_verified_and_contact_recorded(self):
        rec = ai.to_record(self.cand())
        self.assertEqual((rec.source_key, rec.verification), ("bluesky", "api_verified"))
        out = ai.verify_source(rec, fetch_bsky=lambda u: {"text": "same text", "contact": {"state": "public_reply", "method": "Reply"}})
        self.assertEqual(out.meta["contact"]["state"], "public_reply")

    def test_deleted_post_rejected_and_spoofed_host_not_api(self):
        with self.assertRaises(ai.Rejected):
            ai.verify_source(ai.to_record(self.cand()), fetch_bsky=lambda u: None)
        c = self.cand()
        c["url"] = "https://www.linkedin.com/posts/x-1"
        self.assertNotEqual(ai.to_record(c).verification, "api_verified")


class RealisticExamples(unittest.TestCase):
    """False-negative guard: realistic owner posts must survive the filter; adverts must not."""
    BUYERS = [
        "Can anyone recommend someone who could connect our Shopify store to Xero? Doing it by hand every Friday. shop is mysoapco.co.uk",
        "Does anyone know a freelancer who builds booking systems? Our salon still takes appointments by phone and we miss half the calls.",
        "Happy to pay someone to sort out our CRM - HubSpot keeps duplicating contacts. Details here: https://example.org/brief",
        "Is there a tool that turns emailed invoices into QuickBooks entries? I run a small plumbing business and it eats my evenings.",
        "Kennt jemand einen Freelancer, der unsere Rechnungen aus Shopify automatisch in DATEV bringt?",
        "Quelqu'un peut me conseiller un outil pour automatiser les factures de mon entreprise ?",
        "Looking for help building a simple chatbot for my B&B website so guests get answers at night. Any recommendations?",
        "We're a 6-person accountancy and still copy client data between three systems. Who can integrate these for us?",
    ]
    PROBLEMS = [
        "Spent four hours today copying Etsy orders into a spreadsheet. There has to be a better way for my shop.",
        "Our restaurant's online bookings and the till never match. Every Monday I reconcile by hand.",
    ]
    ADVERTS = [
        "We help small businesses automate invoices! Book a free call: https://agency.example",
        "[For Hire] Zapier & Make expert, DM me for a quote",
        "WooCommerce Xero Integration 1.9.16 is now available https://plugins.example",
        "Pro tip for small business owners: set up a text-back for missed calls. Read our new guide https://x.example",
        "Our app connects your Shopify store to QuickBooks in minutes. Free trial today!",
    ]

    def test_buyers_kept_as_asks(self):
        for t in self.BUYERS:
            self.assertEqual(bs.classify(t), "ask", t)

    def test_problems_kept(self):
        for t in self.PROBLEMS:
            self.assertEqual(bs.classify(t), "problem", t)

    def test_adverts_dropped(self):
        for t in self.ADVERTS:
            self.assertIsNone(bs.classify(t), t)
