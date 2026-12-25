"use client";
import { useState } from "react";
import { num } from "@/lib/api";

export type Flag = { rid: number; [k: string]: any };

/** List of flagged values with per-row decisions and "apply to all" bulk buttons. */
export default function FlaggedList({ items, total, columns, renderCells, onKeep, onExclude, onEdit, onRescale, keepLabel = "Keep as valid", busy, max = 50 }: {
  items: Flag[]; total?: number; columns: string[]; renderCells: (i: Flag) => React.ReactNode[];
  onKeep?: (rids: number[] | "all") => void; onExclude?: (rids: number[] | "all") => void;
  onEdit?: (rid: number, value: string) => void; onRescale?: (rids: number[] | "all") => void;
  keepLabel?: string; busy?: boolean; max?: number;
}) {
  const [editing, setEditing] = useState<number | null>(null);
  const [val, setVal] = useState("");
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? items : items.slice(0, max);
  const n = total ?? items.length;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-slate-500">{n} flagged · apply to all similar issues:</span>
        {onKeep && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => onKeep("all")}>{keepLabel} (all)</button>}
        {onRescale && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => onRescale("all")}>Rescale all</button>}
        {onExclude && <button disabled={busy} className="btn-secondary btn-sm text-red-700" onClick={() => onExclude("all")}>Remove all rows</button>}
      </div>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full">
          <thead><tr><th className="th">Row</th>{columns.map((c) => <th key={c} className="th">{c}</th>)}<th className="th">Decision</th></tr></thead>
          <tbody>
            {shown.map((i) => (
              <tr key={i.rid} className="hover:bg-slate-50">
                <td className="td text-xs text-slate-400">#{i.rid}</td>
                {renderCells(i).map((c, k) => <td key={k} className="td">{c}</td>)}
                <td className="td whitespace-nowrap">
                  {editing === i.rid ? (
                    <span className="inline-flex gap-1">
                      <input className="input w-28 py-1 text-xs" autoFocus value={val} onChange={(e) => setVal(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (onEdit!(i.rid, val), setEditing(null))} />
                      <button className="btn-primary btn-sm" onClick={() => { onEdit!(i.rid, val); setEditing(null); }}>Save</button>
                      <button className="btn-ghost btn-sm" onClick={() => setEditing(null)}>×</button>
                    </span>
                  ) : (
                    <span className="inline-flex gap-1">
                      {onKeep && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => onKeep([i.rid])}>Keep</button>}
                      {onRescale && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => onRescale([i.rid])}>Rescale → {num(i.suggested)}</button>}
                      {onEdit && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => { setEditing(i.rid); setVal(String(i.value ?? "")); }}>Edit</button>}
                      {onExclude && <button disabled={busy} className="btn-secondary btn-sm text-red-700" onClick={() => onExclude([i.rid])}>Remove row</button>}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {items.length > max && <button className="text-xs text-brand-600 hover:underline" onClick={() => setShowAll(!showAll)}>{showAll ? "Show fewer" : `Show all ${items.length} listed`}</button>}
      {n > items.length && <p className="text-xs text-slate-400">Only the first {items.length} are listed; bulk buttons apply to all {n}.</p>}
    </div>
  );
}
