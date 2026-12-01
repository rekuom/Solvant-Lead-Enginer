import Link from "next/link";
import { requireMember } from "@/lib/session";
import { Badge, PageHeader, StatCard, fmtDate } from "@/components/ui";
import { RunDiscovery } from "@/components/run-discovery";
import { BUYER_STATUS, CONTACTED_STAGES, buyerName, contactRoute, platformName, privateInvited, routeVerified, type Gate } from "@/lib/buyers";

export const metadata = { title: "Dashboard" };

type Counts = Record<string, number>;
type Row = { id: string; title: string | null; organisation: string | null; budget_text: string | null; url: string; published_at: string | null;
  discovered_at: string; buyer_status: string; buyer_gate: Gate; stage: string; verification: string; source_state: string | null; meta: Record<string, any> | null };

export default async function Dashboard() {
  const { supabase } = await requireMember();
  const [{ data: counts }, { data: rows }] = await Promise.all([
    supabase.rpc("buyer_dashboard"),
    // qualified buyers only: genuine first, then potential; the commercial score only orders leads that passed the gate
    supabase.from("opportunities").select("id,title,organisation,budget_text,url,published_at,discovered_at,buyer_status,buyer_gate,stage,verification,source_state,meta")
      .in("buyer_status", ["genuine_buyer", "potential_buyer"]).is("duplicate_of", null).not("stage", "in", "(lost,archived)")
      .or("source_state.is.null,source_state.not.in.(closed,removed),meta->contact->>state.eq.private_invited")
      .order("buyer_status").order("rank_score", { ascending: false }).limit(100),
  ]);
  const c = (counts ?? {}) as Counts;
  const n = (k: string) => Number(c[k] ?? 0);
  const buyers = (rows ?? []) as Row[];
  return (
    <div className="space-y-5">
      <PageHeader title="Qualified buyers" subtitle="Businesses asking for work Solvant can deliver. Each one shows the evidence and the original request."
        actions={<RunDiscovery />} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Total qualified buyers" value={n("qualified")} href="/" />
        <StatCard label="New buyers today" value={n("new_today")} href="/" />
        <StatCard label="Ready to contact" value={n("ready_to_contact")} href="/" tone="green"
          hint={`${n("ready_public_reply")} public reply · ${n("ready_private_invited")} private message invited · ${n("ready_marketplace")} need a marketplace account${n("unverified_route") ? ` · ${n("unverified_route")} route not verified` : ""}`} />
        <StatCard label="Already contacted" value={n("contacted")} href="/" />
      </div>

      {buyers.length ? (
        <ul className="space-y-3">
          {buyers.map((o) => {
            const g = o.buyer_gate ?? {};
            const st = BUYER_STATUS[o.buyer_status];
            return (
              <li key={o.id} className="panel p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Link href={`/opportunities/${o.id}`} className="min-w-0 flex-1 truncate text-base font-semibold hover:underline">{buyerName(g, o.organisation)}</Link>
                  {st ? <Badge tone={st.tone} title={st.help}>{st.label}</Badge> : null}
                  {CONTACTED_STAGES.has(o.stage) ? <Badge tone="green">Contacted</Badge> : (() => {
                    const r = contactRoute(o.url), ok = routeVerified(o);
                    if (!ok || r === "unknown") return <Badge tone="gray" title="The contact route has not been confirmed at the source recently">Route not verified</Badge>;
                    if (privateInvited(o)) return <Badge tone="green" title={o.meta?.contact?.method || "The poster invited a private message"}>Message invited</Badge>;
                    return r === "direct" ? <Badge tone="green" title="Reply publicly on the forum: no marketplace account needed">Contact directly</Badge>
                      : <Badge tone="amber" title="Proposals happen on the platform">Needs {platformName(o.url)} account</Badge>;
                  })()}
                </div>
                <p className="mt-1 text-sm"><b>Needs:</b> {g.what || o.title}</p>
                {g.why ? <p className="muted mt-0.5 text-sm"><b>Why a customer:</b> {g.why}</p> : null}
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                  <span><b>Budget:</b> {o.budget_text || "Not stated"}</span>
                  <span><b>Posted:</b> {fmtDate(g.posted || o.published_at || o.discovered_at)}</span>
                  <span><b>Contact:</b> {o.meta?.contact?.method || g.contact || "See original"}</span>
                  <a href={o.url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium text-brand-600 underline">
                    Original on {platformName(o.url)} ↗
                  </a>
                </div>
              </li>
            );
          })}
        </ul>
      ) : <p className="panel muted p-4 text-sm">No qualified buyers right now. New records are checked before they appear here.</p>}

      <p className="muted text-xs">
        Kept out of this list: <Link className="underline" href="/review">{n("review")} to review</Link> ·{" "}
        <Link className="underline" href="/review?tab=partners">{n("partners")} agency partners</Link> ·{" "}
        <Link className="underline" href="/review?tab=excluded">{n("excluded")} recruitment, promotion, rejected or not relevant</Link>
      </p>
    </div>
  );
}
