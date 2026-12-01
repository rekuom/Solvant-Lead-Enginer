import { describe, expect, it } from "vitest";
import { contactRoute, routeVerified } from "../buyers";

const now = new Date().toISOString();
const old = new Date(Date.now() - 20 * 864e5).toISOString();

describe("contact routes", () => {
  it("separates direct forum replies from marketplace proposals", () => {
    expect(contactRoute("https://community.make.com/t/x/1")).toBe("direct");
    expect(contactRoute("https://community.n8n.io/t/x/1")).toBe("direct");
    expect(contactRoute("https://www.peopleperhour.com/freelance-jobs/x")).toBe("marketplace");
    expect(contactRoute("https://www.codeur.com/projects/1-x")).toBe("marketplace");
    expect(contactRoute("https://x.com/someone/status/1")).toBe("unknown");
  });
  it("counts a route as verified only when open and recently confirmed at the source", () => {
    expect(routeVerified({ meta: { board_check: { status: "verified_open", checked_at: now } } })).toBe(true);
    expect(routeVerified({ meta: { board_check: { status: "verified_open", checked_at: old } } })).toBe(false);
    expect(routeVerified({ meta: { board_check: { status: "reachable_unconfirmed", checked_at: now } } })).toBe(false);
    expect(routeVerified({ source_state: "closed", verification: "api_verified", meta: {} })).toBe(false);
    expect(routeVerified({ meta: { source_check: { status: "open", checked_at: now } } })).toBe(true);
    expect(routeVerified({ verification: "search_snippet_only", meta: {} })).toBe(false);
    // closed thread, but the poster invited a private message and the account was confirmed recently
    expect(routeVerified({ source_state: "closed", meta: { contact: { state: "private_invited", checked_at: now } } })).toBe(true);
    expect(routeVerified({ source_state: "closed", meta: { contact: { state: "private_invited", checked_at: old } } })).toBe(false);
    expect(routeVerified({ meta: { contact: { state: "none", checked_at: now }, source_check: { status: "open", checked_at: now } } })).toBe(false);
    expect(routeVerified({ source_state: "removed", meta: { contact: { state: "private_invited", checked_at: now } } })).toBe(false);
  });
});
