"use client";
import { useEffect, useMemo, useState } from "react";

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-slate-500" role="status">
      <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" className="opacity-25" />
        <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </svg>
      {label}
    </span>
  );
}
export function PageLoader({ label = "Loading…" }: { label?: string }) {
  return <div className="flex justify-center py-16"><Spinner label={label} /></div>;
}

/** Shows a spinner only if the work takes longer than ~300ms. */
export function useBusy() {
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!busy) { setSlow(false); return; }
    const t = setTimeout(() => setSlow(true), 300);
    return () => clearTimeout(t);
  }, [busy]);
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    try { return await fn(); } finally { setBusy(false); }
  }
  return { busy, slow, run };
}

export function Alert({ kind = "error", children, onClose }: { kind?: "error" | "info" | "success" | "warn"; children: React.ReactNode; onClose?: () => void }) {
  const styles = { error: "border-red-200 bg-red-50 text-red-800", info: "border-blue-200 bg-blue-50 text-blue-800", success: "border-emerald-200 bg-emerald-50 text-emerald-800", warn: "border-amber-200 bg-amber-50 text-amber-900" }[kind];
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`flex items-start justify-between gap-3 rounded-lg border px-3 py-2 text-sm ${styles}`}>
      <div>{children}</div>
      {onClose && <button onClick={onClose} className="text-lg leading-none opacity-60 hover:opacity-100" aria-label="Dismiss">×</button>}
    </div>
  );
}

export function Modal({ open, title, onClose, children, footer, wide }: { open: boolean; title: string; onClose: () => void; children: React.ReactNode; footer?: React.ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4 pt-16" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={`card w-full ${wide ? "max-w-3xl" : "max-w-md"} p-5`}>
        <div className="mb-3 flex items-center justify-between">
          <h2>{title}</h2>
          <button onClick={onClose} className="text-xl leading-none text-slate-400 hover:text-slate-700" aria-label="Close">×</button>
        </div>
        <div>{children}</div>
        {footer && <div className="mt-5 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  );
}

export function ConfirmModal({ open, title, message, confirmLabel = "Confirm", danger, onConfirm, onClose }: { open: boolean; title: string; message: React.ReactNode; confirmLabel?: string; danger?: boolean; onConfirm: () => void | Promise<void>; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Modal open={open} title={title} onClose={onClose}
      footer={<>
        <button className="btn-secondary" onClick={onClose}>Cancel</button>
        <button className={danger ? "btn-danger" : "btn-primary"} disabled={busy}
          onClick={async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } }}>
          {busy ? <Spinner /> : confirmLabel}
        </button>
      </>}>
      <div className="text-sm text-slate-600">{message}</div>
    </Modal>
  );
}

const BADGE: Record<string, string> = {
  Draft: "bg-slate-100 text-slate-700", Cleaned: "bg-sky-100 text-sky-800", Analyzed: "bg-violet-100 text-violet-800",
  Finalized: "bg-emerald-100 text-emerald-800", Stale: "bg-amber-100 text-amber-800",
  PASS: "bg-emerald-100 text-emerald-800", FAIL: "bg-red-100 text-red-800", "N/A": "bg-slate-100 text-slate-600",
};
export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${BADGE[status] || BADGE.Draft}`}>{status}</span>;
}

export function Tabs({ tabs, value, onChange }: { tabs: { key: string; label: string; count?: number }[]; value: string; onChange: (k: string) => void }) {
  return (
    <div className="flex flex-wrap gap-1 border-b border-slate-200" role="tablist">
      {tabs.map((t) => (
        <button key={t.key} role="tab" aria-selected={value === t.key} onClick={() => onChange(t.key)}
          className={`-mb-px rounded-t-lg border-b-2 px-3 py-2 text-sm font-medium transition ${value === t.key ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
          {t.label}
          {t.count ? <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">{t.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-8 text-center text-sm text-slate-500">{children}</div>;
}

/** Client-side sortable + paginated table. */
export function DataTable({ columns, rows, pageSize = 15, numericCols = [], boldRows = [], indentRows = [], dense, emptyText = "No rows." }: {
  columns: string[]; rows: any[][]; pageSize?: number; numericCols?: number[]; boldRows?: number[]; indentRows?: number[]; dense?: boolean; emptyText?: string;
}) {
  const [sort, setSort] = useState<{ col: number; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const order = useMemo(() => {
    const idx = rows.map((_, i) => i);
    if (!sort) return idx;
    const parse = (v: any) => { const n = parseFloat(String(v).replace(/[^0-9.\-eE]/g, "")); return isNaN(n) || !/\d/.test(String(v)) ? null : n; };
    return idx.sort((a, b) => {
      const va = rows[a][sort.col], vb = rows[b][sort.col];
      const na = parse(va), nb = parse(vb);
      if (na !== null && nb !== null) return (na - nb) * sort.dir;
      return String(va).localeCompare(String(vb), undefined, { numeric: true }) * sort.dir;
    });
  }, [rows, sort]);
  useEffect(() => setPage(0), [rows]);
  const pages = Math.max(1, Math.ceil(order.length / pageSize));
  const visible = order.slice(page * pageSize, page * pageSize + pageSize);
  return (
    <div>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full">
          <thead>
            <tr>
              {columns.map((c, i) => (
                <th key={i} className={`th cursor-pointer select-none ${numericCols.includes(i) ? "text-right" : ""}`} onClick={() => setSort((s) => (s && s.col === i ? { col: i, dir: (-s.dir) as 1 | -1 } : { col: i, dir: 1 }))}>
                  {c}{sort?.col === i ? (sort.dir === 1 ? " ▲" : " ▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((ri) => (
              <tr key={ri} className={`hover:bg-slate-50 ${boldRows.includes(ri) ? "bg-amber-50 font-semibold" : ""}`}>
                {rows[ri].map((v, ci) => (
                  <td key={ci} className={`td ${dense ? "py-1" : ""} ${numericCols.includes(ci) ? "text-right tabular-nums" : ""} ${ci === 0 && indentRows.includes(ri) ? "pl-8" : ""}`}>{v === null || v === undefined || v === "" ? <span className="text-slate-300">—</span> : String(v)}</td>
                ))}
              </tr>
            ))}
            {!visible.length && <tr><td className="td text-center text-slate-400" colSpan={columns.length}>{emptyText}</td></tr>}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
          <span>{order.length} rows · page {page + 1} of {pages}</span>
          <div className="flex gap-1">
            <button className="btn-secondary btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
            <button className="btn-secondary btn-sm" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
