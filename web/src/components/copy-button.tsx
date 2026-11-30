"use client";
import { useState } from "react";

export function CopyButton({ text, label = "Copy proposal" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="btn" disabled={!text}
      onClick={async () => { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 2000); }}>
      {done ? "Copied ✓" : text ? label : "No proposal draft yet"}
    </button>
  );
}
