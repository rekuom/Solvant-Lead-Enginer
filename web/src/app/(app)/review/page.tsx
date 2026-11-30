import Link from "next/link";
import { requireMember, canEdit } from "@/lib/session";
import { Badge, PageHeader, fmtDate } from "@/components/ui";
import { BUYER_STATUS, buyerName, platformName, type Gate } from "@/lib/buyers";
import { setBuyerStatus } from "../actions";

export const metadata = { title: "Review" };

const TABS: Record<string, { title: string; statuses: string[]; help: string }> = {
  review: { title: "Needs review", statuses: ["review"], help: "Not yet qualified. Confirm a buyer only when the request clearly asks an outside provider to deliver work." },
  partners: { title: "Agency partners", statuses: ["agency_partnership"], help: "Agencies looking for subcontractors. Kept apart from direct customers." },
  excluded: { title: "Excluded", statuses: ["recruitment", "promotion", "irrelevant", "rejected"], help: "Recruitment, self-promotion, not relevant or unverified, and leads you rejected." },
};

export default async function Review({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const sp = await searchParams;
  const tab = TABS[sp.tab ?? "review"] ? (sp.tab ?? "review") : "review";
  const { supabase, role } = await requireMember();
  const { data } = await supabase.from("opportunities").select("id,title,organisation,url,published_at,discovered_at,buyer_status,buyer_gate,budget_text")
    .in("buyer_status", TABS[tab].statuses).is("duplicate_of", null).order("discovered_at", { ascending: false }).limit(200);
  const rows = (data ?? []) as { id: string; title: string | null; organisation: string | null; url: string; published_at: string | null; discovered_at: string;
    buyer_status: string; buyer_gate: Gate; budget_text: string | null }[];
  return (
    <div className="space-y-4">
      <PageHeader title={TABS[tab].title} subtitle={TABS[tab].help} />
      <nav className="flex gap-2 text-sm">
        {Object.entries(TABS).map(([k, t]) => (
          <Link key={k} href={k === "review" ? "/review" : `/review?tab=${k}`} className={`btn ${k === tab ? "btn-primary" : ""}`}>{t.title}</Link>
        ))}
      </nav>
      {rows.length ? (
        <ul className="divide-y line panel">
          {rows.map((o) => {
            const g = o.buyer_gate ?? {};
            const st = BUYER_STATUS[o.buyer_status];
            return (
              <li key={o.id} className="space-y-1 p-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Link href={`/opportunities/${o.id}`} className="min-w-0 flex-1 truncate font-medium hover:underline">{o.title || buyerName(g, o.organisation)}</Link>
                  {st ? <Badge tone={st.tone} title={st.help}>{st.label}</Badge> : null}
                  <a href={o.url} target="_blank" rel="noopener noreferrer nofollow" className="text-xs text-brand-600 underline">{platformName(o.url)} ↗</a>
                  <span className="muted text-xs">{fmtDate(o.published_at || o.discovered_at)}</span>
                </div>
                {g.why ? <p className="muted text-xs">{g.why}</p> : null}
                {canEdit(role) ? (
                  <form action={setBuyerStatus} className="flex flex-wrap items-center gap-2 text-xs">
                    <input type="hidden" name="id" value={o.id} />
                    <select name="status" className="input w-auto py-1 text-xs" defaultValue={o.buyer_status === "rejected" ? "review" : o.buyer_status}>
                      {["genuine_buyer", "potential_buyer", "agency_partnership", "recruitment", "promotion", "irrelevant", "review"].map((s) => (
                        <option key={s} value={s}>{BUYER_STATUS[s].label}</option>
                      ))}
                    </select>
                    <button className="btn py-1 text-xs">Save</button>
                  </form>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : <p className="panel muted p-4 text-sm">Nothing here.</p>}
    </div>
  );
}
