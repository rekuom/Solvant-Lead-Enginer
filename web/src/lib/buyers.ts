import type { Tone } from "@/lib/labels";

/** Plain-English buyer qualification shown to the owner (no internal jargon). */
export const BUYER_STATUS: Record<string, { label: string; tone: Tone; help: string }> = {
  genuine_buyer: { label: "Genuine buyer", tone: "green", help: "Explicitly asking an outside company, freelancer or consultant to deliver work Solvant provides." },
  potential_buyer: { label: "Potential buyer", tone: "blue", help: "Has a relevant problem or wants recommendations, but has not clearly said they will pay." },
  agency_partnership: { label: "Agency partner", tone: "violet", help: "An agency looking for subcontractors or delivery partners. Kept apart from direct customers." },
  recruitment: { label: "Recruitment", tone: "gray", help: "Hiring an employee or filling a vacancy. Not a customer." },
  promotion: { label: "Promotion", tone: "gray", help: "A company advertising its own product or services. Not a customer." },
  irrelevant: { label: "Not relevant / unverified", tone: "gray", help: "No clear relevant request, no reliable evidence or no accessible original." },
  review: { label: "Needs review", tone: "amber", help: "Not yet qualified: the buying-intent questions are not answered." },
  rejected: { label: "Rejected", tone: "red", help: "Rejected by you." },
};

export const CONTACTED_STAGES = new Set(["contacted", "replied", "meeting_scheduled", "proposal_sent", "negotiation", "won"]);

export type Gate = {
  who?: string; what?: string; why?: string; evidence?: string; where?: string; posted?: string; contact?: string; approach?: string;
  business?: { name?: string; website?: string; country?: string };
};

export function platformName(url: string): string {
  try {
    const h = new URL(url).hostname.replace(/^www\./, "").replace(/^community\./, "");
    const known: Record<string, string> = { "codeur.com": "Codeur", "peopleperhour.com": "PeoplePerHour", "freelancermap.de": "freelancermap",
      "make.com": "Make community", "n8n.io": "n8n community", "airtable.com": "Airtable community", "upwork.com": "Upwork", "x.com": "X" };
    return known[h] ?? h;
  } catch {
    return "source";
  }
}

export function buyerName(g: Gate, organisation?: string | null): string {
  return g.business?.name || organisation || g.who || "Buyer not named";
}

/** Mirrors solvant.contact_route(): direct = public reply on a community forum; marketplace = proposal needs an account there. */
export function contactRoute(url: string): "direct" | "marketplace" | "unknown" {
  if (/^https:\/\/(community\.make\.com|community\.n8n\.io|community\.airtable\.com|forum\.bubble\.io|community\.weweb\.io|community\.activepieces\.com|community\.latenode\.com|community\.shopify\.com|forum\.uipath\.com|community\.glideapps\.com|community\.softr\.io|community\.retool\.com|discuss\.frappe\.io|github\.com)\//i.test(url)) return "direct";
  if (/^https:\/\/(www\.)?(codeur\.com|peopleperhour\.com|freelancermap\.de|upwork\.com|freelancer\.[a-z.]+|malt\.[a-z.]+|workana\.com|twago\.[a-z.]+|guru\.com)\//i.test(url)) return "marketplace";
  return "unknown";
}

const fresh = (iso?: string) => !!iso && Date.now() - new Date(iso).getTime() <= 10 * 864e5;

/** The poster explicitly invited a private message or e-mail, and that was confirmed within 10 days (valid on closed threads). */
export function privateInvited(o: { meta?: Record<string, any> | null }): boolean {
  return o.meta?.contact?.state === "private_invited" && fresh(o.meta?.contact?.checked_at);
}

/** Mirrors solvant.contact_verified(): a route confirmed at the source within 10 days. */
export function routeVerified(o: { verification?: string | null; source_state?: string | null; meta?: Record<string, any> | null }): boolean {
  if (o.source_state === "removed") return false;
  if (privateInvited(o)) return true;
  if (o.meta?.contact?.state === "none" || o.source_state === "closed") return false;
  if (o.meta?.contact?.state === "public_reply" && fresh(o.meta?.contact?.checked_at)) return true;
  const bc = o.meta?.board_check, sc = o.meta?.source_check;
  if (bc) return ["verified_open", "verified_posted"].includes(bc.status) && fresh(bc.checked_at);
  if (sc) return sc.status === "open" && fresh(sc.checked_at);
  return ["api_verified", "reviewer_verified"].includes(o.verification ?? "");
}
