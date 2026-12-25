"use client";
import { useCallback, useEffect, useState } from "react";
import { api, download } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, Empty, Field, PageLoader, Spinner, useBusy } from "@/components/ui";

export default function Demographic() {
  const { project, refresh } = useProject();
  const [state, setState] = useState<any>(null);
  const [cols, setCols] = useState<string[]>([]);
  const [split, setSplit] = useState(false);
  const [group, setGroup] = useState("");
  const [alpha, setAlpha] = useState(0.05);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState(false);
  const { busy, slow, run } = useBusy();
  const load = useCallback(async () => {
    try {
      const s = await api(`/projects/${project.id}/demographic`);
      setState(s);
      if (s.config) { setCols(s.config.columns); setSplit(s.config.split); setGroup(s.config.group_var || ""); setAlpha(s.config.alpha); }
    } catch (e: any) { setErr(e.message); }
  }, [project.id]);
  useEffect(() => { load(); }, [load]);
  if (!state) return err ? <Alert>{err}</Alert> : <PageLoader />;
  const usable = state.columns.filter((c: any) => c.type === "numeric" || c.type === "categorical");
  const categorical = state.columns.filter((c: any) => c.type === "categorical");
  const toggle = (c: string) => setCols(cols.includes(c) ? cols.filter((x) => x !== c) : [...cols, c]);
  async function generate() {
    setErr("");
    await run(async () => {
      try { setState(await api(`/projects/${project.id}/demographic`, { method: "PUT", body: { columns: cols, group_var: group || null, split, alpha } })); await refresh(); }
      catch (e: any) { setErr(e.message); }
    });
  }
  const r = state.result;
  const grpNames = r ? r.groups.map((g: any) => g.name) : [];
  async function copyText() {
    const t = await api(`/projects/${project.id}/demographic/export?fmt=text`);
    try { await navigator.clipboard.writeText(t); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { setErr("Copy is not available in this browser."); }
  }
  return (
    <div className="space-y-5">
      <div><h2>Step 4 — Demographic characteristics (Table 1)</h2><p className="text-sm text-slate-500">Tag the demographic variables. Optionally split by an outcome/grouping variable to compare groups.</p></div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      <div className="card space-y-4 p-4">
        <div><h3 className="mb-2">Demographic variables</h3>
          <div className="flex flex-wrap gap-2">
            {usable.map((c: any) => (
              <label key={c.name} className={`flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-sm ${cols.includes(c.name) ? "border-brand-500 bg-brand-50 text-brand-700" : "border-slate-300 text-slate-500"}`}>
                <input type="checkbox" className="accent-brand-600" checked={cols.includes(c.name)} onChange={() => toggle(c.name)} />{c.name}
              </label>
            ))}
          </div>
        </div>
        <div className="grid items-end gap-4 md:grid-cols-3">
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={split} onChange={(e) => setSplit(e.target.checked)} />Split by group</label>
          <Field label="Grouping / outcome variable"><select className="input" disabled={!split} value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="">Select…</option>{categorical.map((c: any) => <option key={c.name}>{c.name}</option>)}</select></Field>
          <Field label="Significance level"><select className="input" disabled={!split} value={alpha} onChange={(e) => setAlpha(Number(e.target.value))}>{[0.05, 0.01, 0.1].map((a) => <option key={a} value={a}>{a}</option>)}</select></Field>
        </div>
        <div className="flex items-center gap-3">
          <button className="btn-primary" disabled={busy || !cols.length || (split && !group)} onClick={generate}>{r ? "Regenerate table" : "Generate table"}</button>
          {slow && <Spinner label="Calculating…" />}
        </div>
      </div>
      {!r && <Empty>Select variables and generate the table.</Empty>}
      {r && (
        <div className="card p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div><h3>Table 1. Demographic characteristics</h3><p className="mt-1 text-2xl font-bold text-slate-900">N = {r.N}</p></div>
            <div className="flex flex-wrap gap-2">
              <button className="btn-secondary btn-sm" onClick={() => download(`/projects/${project.id}/demographic/export?fmt=csv`)}>Export CSV</button>
              <button className="btn-secondary btn-sm" onClick={() => download(`/projects/${project.id}/demographic/export?fmt=pdf`)}>Export PDF</button>
              <button className="btn-secondary btn-sm" onClick={copyText}>{copied ? "Copied ✓" : "Copy for Word"}</button>
            </div>
          </div>
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="min-w-full">
              <thead><tr>
                <th className="th">Variable</th><th className="th">Overall (N = {r.N})</th>
                {r.groups.map((g: any) => <th key={g.name} className="th">{g.name} (n = {g.n})</th>)}
                {r.split && <><th className="th">Test</th><th className="th">p-value</th></>}
              </tr></thead>
              <tbody>
                {r.rows.map((row: any, i: number) => (
                  <tr key={i} className={row.significant ? "bg-amber-50 font-bold" : row.level === 0 ? "bg-slate-50 font-medium" : ""}>
                    <td className={`td ${row.level === 1 ? "pl-8" : ""}`}>{row.label}</td>
                    <td className="td">{row.overall}</td>
                    {grpNames.map((g: string) => <td key={g} className="td">{row.by_group[g]}</td>)}
                    {r.split && <><td className="td text-xs text-slate-500">{row.level === 0 ? row.test : ""}</td>
                      <td className="td">{row.level === 0 ? row.p_text : ""}{row.significant && <div className="text-[10px] font-semibold text-red-700">Significant difference between groups</div>}</td></>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-slate-500">Continuous: Mean ± SD (Range: min–max). Categorical: n (%).{r.note ? ` ${r.note}` : ""}</p>
        </div>
      )}
    </div>
  );
}
