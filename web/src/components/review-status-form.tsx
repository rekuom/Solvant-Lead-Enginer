"use client";
import { useActionState } from "react";
import { setBuyerStatus } from "@/app/(app)/actions";
import { BUYER_STATUS } from "@/lib/buyers";

/** Reclassify a lead. Promoting to buyer needs complete evidence, or a deliberate override with a written reason. */
export function ReviewStatusForm({ id, current, hasEvidence }: { id: string; current: string; hasEvidence: boolean }) {
  const [state, action, pending] = useActionState(setBuyerStatus, { error: "" });
  return (
    <form action={action} className="flex flex-wrap items-center gap-2 text-xs">
      <input type="hidden" name="id" value={id} />
      <select name="status" className="input w-auto py-1 text-xs" defaultValue={current === "rejected" ? "review" : current}>
        {["genuine_buyer", "potential_buyer", "agency_partnership", "recruitment", "promotion", "irrelevant", "review"].map((s) => (
          <option key={s} value={s}>{BUYER_STATUS[s].label}</option>
        ))}
      </select>
      {!hasEvidence ? <input name="reason" className="input w-64 py-1 text-xs" placeholder="Reason (needed to mark as buyer without evidence)" maxLength={300} /> : null}
      <button className="btn py-1 text-xs" disabled={pending}>Save</button>
      {state.error ? <span className="text-red-600">{state.error}</span> : state.ok ? <span className="text-emerald-700">{state.ok}</span> : null}
    </form>
  );
}
