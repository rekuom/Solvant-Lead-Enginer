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
