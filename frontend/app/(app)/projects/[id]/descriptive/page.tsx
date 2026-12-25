"use client";
import { useCallback, useEffect, useState } from "react";
import { api, downloadText, num, toCsv } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, DataTable, Empty, PageLoader, Spinner, useBusy } from "@/components/ui";

export default function Descriptive() {
  const { project, refresh } = useProject();
  const [state, setState] = useState<any>(null);
  const [sel, setSel] = useState<string[]>([]);
  const [err, setErr] = useState("");
  const { busy, slow, run } = useBusy();
  const load = useCallback(async () => {
    try {
      const s = await api(`/projects/${project.id}/descriptive`);
      setState(s);
      setSel(s.columns || s.available_columns);
    } catch (e: any) { setErr(e.message); }
  }, [project.id]);
  useEffect(() => { load(); }, [load]);
  if (!state) return err ? <Alert>{err}</Alert> : <PageLoader />;
  const r = state.result;
  const toggle = (c: string) => setSel(sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c]);
  async function generate() {
    setErr("");
    await run(async () => {
      try { setState(await api(`/projects/${project.id}/descriptive`, { method: "PUT", body: { columns: sel } })); await refresh(); }
      catch (e: any) { setErr(e.message); }
    });
  }
  const v = project.workflow.data_version;
  return (
    <div className="space-y-5">
      <div><h2>Step 3 — Descriptive analysis</h2><p className="text-sm text-slate-500">Summary statistics, frequency tables and distributions for each variable (identifier columns are excluded).</p></div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      <div className="card p-4">
        <h3 className="mb-2">Variables to include</h3>
        <div className="flex flex-wrap gap-2">
          {state.available_columns.map((c: string) => (
            <label key={c} className={`flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-sm ${sel.includes(c) ? "border-brand-500 bg-brand-50 text-brand-700" : "border-slate-300 text-slate-500"}`}>
              <input type="checkbox" className="accent-brand-600" checked={sel.includes(c)} onChange={() => toggle(c)} />{c}
            </label>
          ))}
        </div>
        <div className="mt-3 flex items-center gap-3">
          <button className="btn-primary" disabled={busy || !sel.length} onClick={generate}>{r ? (state.stale ? "Re-run descriptive analysis" : "Update") : "Run descriptive analysis"}</button>
          {slow && <Spinner label="Calculating…" />}
          <button className="btn-ghost btn-sm" onClick={() => setSel(state.available_columns)}>Select all</button>
          <button className="btn-ghost btn-sm" onClick={() => setSel([])}>Clear</button>
        </div>
      </div>
      {!r && <Empty>Choose the variables and run the analysis.</Empty>}
      {r && (
        <>
          {r.continuous.length > 0 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between"><h3>Continuous variables — overview</h3>
                <button className="btn-secondary btn-sm" onClick={() => downloadText("descriptive_continuous.csv", toCsv([["Variable", "n", "Missing", "Mean", "Median", "SD", "Min", "Max", "Range"], ...r.continuous.map((c: any) => [c.column, c.n, c.missing, c.mean, c.median, c.sd, c.min, c.max, c.range])]))}>Export CSV</button></div>
              <DataTable columns={["Variable", "n", "Missing", "Mean", "Median", "SD", "Min", "Max", "Range"]} numericCols={[1, 2, 3, 4, 5, 6, 7, 8]}
                rows={r.continuous.map((c: any) => [c.column, c.n, c.missing, num(c.mean), num(c.median), num(c.sd), num(c.min), num(c.max), num(c.range)])} />
            </div>
          )}
          <div className="space-y-4">
            <h3>Per-variable detail</h3>
            {r.continuous.map((c: any) => (
              <div key={c.column} className="card grid gap-4 p-4 md:grid-cols-2">
                <div><h3 className="mb-2">{c.column} <span className="badge bg-sky-100 text-sky-800">continuous</span></h3>
                  <DataTable columns={["Statistic", "Value"]} rows={[["Count (n)", c.n], ["Missing", c.missing], ["Mean", num(c.mean)], ["Median", num(c.median)], ["Standard deviation", num(c.sd)], ["Minimum", num(c.min)], ["Maximum", num(c.max)], ["Range", num(c.range)]]} numericCols={[1]} dense pageSize={20} /></div>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`/api/projects/${project.id}/descriptive/chart?column=${encodeURIComponent(c.column)}&v=${v}`} alt={`Histogram of ${c.column}`} className="w-full rounded-lg border border-slate-100" loading="lazy" />
              </div>
            ))}
            {r.categorical.map((c: any) => (
              <div key={c.column} className="card grid gap-4 p-4 md:grid-cols-2">
                <div><h3 className="mb-1">{c.column} <span className="badge bg-violet-100 text-violet-800">categorical</span></h3>
                  <p className="mb-2 text-xs text-slate-500">n = {c.n} · missing = {c.missing}</p>
                  <DataTable columns={["Category", "Frequency", "Percent"]} rows={c.levels.map((l: any) => [l.level, l.count, `${l.pct.toFixed(1)}%`])} numericCols={[1, 2]} dense pageSize={12} />
                  <button className="btn-secondary btn-sm mt-2" onClick={() => downloadText(`${c.column}_frequencies.csv`, toCsv([["Category", "Frequency", "Percent"], ...c.levels.map((l: any) => [l.level, l.count, l.pct.toFixed(2)])]))}>Export CSV</button></div>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`/api/projects/${project.id}/descriptive/chart?column=${encodeURIComponent(c.column)}&v=${v}`} alt={`Bar chart of ${c.column}`} className="w-full rounded-lg border border-slate-100" loading="lazy" />
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
