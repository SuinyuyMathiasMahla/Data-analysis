"use client";
import { DataTable } from "./ui";

export function BlockTable({ block }: { block: any }) {
  return (
    <div className="mt-3">
      {block.title && <h3 className="mb-1">{block.title}</h3>}
      <DataTable columns={block.header} rows={block.rows} boldRows={block.bold_rows} indentRows={block.indent_rows} dense pageSize={50} />
    </div>
  );
}

export function DecisionBox({ decision }: { decision: any }) {
  const sig = decision.significant;
  return (
    <div className={`rounded-xl border-2 p-4 ${sig ? "border-red-300 bg-red-50" : "border-slate-300 bg-slate-100"}`}>
      <span className={`inline-block rounded-md px-3 py-1 text-sm font-bold tracking-wide text-white ${sig ? "bg-red-600" : "bg-slate-600"}`}>{decision.badge}</span>
      <p className="mt-2 text-sm font-medium text-slate-800">{decision.statement}</p>
    </div>
  );
}

const CHK: Record<string, string> = { PASS: "bg-emerald-100 text-emerald-800", FAIL: "bg-red-100 text-red-800", "N/A": "bg-slate-200 text-slate-700" };

/** Three visually separate panels: (1) calculated numbers, (2) assumption checks, (3) the decision. */
export function TestResultView({ t, onRunAlt }: { t: any; onRunAlt?: (test: string) => void }) {
  const d = t.display, r = t.result;
  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-slate-50 p-3 text-sm">
        <div><b>{r.label}</b> · outcome <b>{r.dv}</b> · grouping/predictor <b>{r.iv}</b> · alpha = {r.alpha} · N = {r.n}</div>
        <div className="mt-1 text-slate-600"><b>H0:</b> {r.h0}</div>
        <div className="text-slate-600"><b>H1:</b> {r.h1}</div>
      </div>
      <section className="rounded-xl border border-slate-200 p-4">
        <h3 className="text-slate-500">① Calculated values</h3>
        {d.numbers.map((b: any, i: number) => <BlockTable key={i} block={b} />)}
      </section>
      <section className="rounded-xl border border-slate-200 p-4">
        <h3 className="text-slate-500">② Assumption checks</h3>
        <ul className="mt-2 space-y-1.5">
          {d.assumptions.map((c: any, i: number) => (
            <li key={i} className="flex items-start gap-2 text-sm">
              <span className={`badge mt-0.5 shrink-0 ${CHK[c.status]}`}>{c.status}</span>
              <span><b>{c.name}</b> — {c.text}</span>
            </li>
          ))}
        </ul>
        {d.recommendation && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 p-2 text-sm text-amber-900">
            <span>{d.recommendation.text}</span>
            {d.recommendation.test && onRunAlt && <button className="btn-primary btn-sm" onClick={() => onRunAlt(d.recommendation.test)}>Run Fisher&apos;s exact test</button>}
          </div>
        )}
        {d.notes.map((n: string, i: number) => <p key={i} className="mt-2 text-xs text-slate-500">{n}</p>)}
      </section>
      <section className="rounded-xl border border-slate-200 p-4">
        <h3 className="mb-2 text-slate-500">③ Decision</h3>
        <DecisionBox decision={d.decision} />
        {d.post_hoc.map((b: any, i: number) => <BlockTable key={i} block={b} />)}
        {d.post_hoc_lines.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm text-slate-700">{d.post_hoc_lines.map((l: string, i: number) => <li key={i}>{l}</li>)}</ul>}
      </section>
      <p className="text-xs text-slate-400">Computed with scipy {r.libraries?.scipy}, statsmodels {r.libraries?.statsmodels}. Deterministic — the same data always gives the same result.</p>
    </div>
  );
}
