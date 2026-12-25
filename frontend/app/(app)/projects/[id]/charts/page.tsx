"use client";
import { useCallback, useEffect, useState } from "react";
import { api, download } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, ConfirmModal, Empty, Field, PageLoader, Spinner, StatusBadge, useBusy } from "@/components/ui";

const LABEL: Record<string, string> = { bar: "Bar", pie: "Pie", histogram: "Histogram", box: "Box plot", scatter: "Scatter", line: "Line" };
const NEEDS_Y: Record<string, boolean> = { box: true, scatter: true, line: true };
const SINGLE: Record<string, boolean> = { pie: true, histogram: true };

export default function Charts() {
  const { project, refresh } = useProject();
  const [meta, setMeta] = useState<any>(null);
  const [list, setList] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const [x, setX] = useState("");
  const [y, setY] = useState("");
  const [type, setType] = useState("");
  const [sug, setSug] = useState<string[]>([]);
  const [opt, setOpt] = useState<any>({});
  const [del, setDel] = useState<any>(null);
  const { busy, slow, run } = useBusy();
  const load = useCallback(async () => {
    try { const [m, l] = await Promise.all([api(`/projects/${project.id}/charts/meta`), api(`/projects/${project.id}/charts`)]); setMeta(m); setList(l); }
    catch (e: any) { setErr(e.message); }
  }, [project.id]);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    setSug([]);
    if (!x) return;
    let live = true;
    api(`/projects/${project.id}/charts/suggest`, { body: { x, y: y || null } })
      .then((s) => { if (!live) return; setSug(s.suggested); if (s.suggested.length && !s.suggested.includes(type)) setType(s.suggested[0]); })
      .catch(() => {});
    return () => { live = false; };
  }, [x, y]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!meta) return err ? <Alert>{err}</Alert> : <PageLoader />;
  const usable = meta.columns.filter((c: any) => c.type !== "identifier");
  const ready = x && type && (!NEEDS_Y[type] || y) && (SINGLE[type] || type === "bar" ? true : true);
  async function generate() {
    setErr("");
    await run(async () => {
      try {
        const useY = SINGLE[type] ? null : (y || null);
        await api(`/projects/${project.id}/charts`, { body: { chart_type: type, x, y: useY, options: opt } });
        await load(); await refresh();
      } catch (e: any) { setErr(e.message); }
    });
  }
  const v = project.workflow.data_version;
  return (
    <div className="space-y-5">
      <div><h2>Step 6 — Visualizations</h2><p className="text-sm text-slate-500">Pick variables; the best chart type is suggested. Each category keeps one colour across every chart in this project.</p></div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      <div className="card space-y-4 p-4">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Variable 1 (x)"><select className="input" value={x} onChange={(e) => setX(e.target.value)}><option value="">Select…</option>{usable.map((c: any) => <option key={c.name} value={c.name}>{c.name} ({c.type})</option>)}</select></Field>
          <Field label="Variable 2 (optional / y)"><select className="input" value={y} onChange={(e) => setY(e.target.value)}><option value="">None</option>{usable.map((c: any) => <option key={c.name} value={c.name}>{c.name} ({c.type})</option>)}</select></Field>
          <div><span className="label">Chart type</span>
            <div className="flex flex-wrap gap-1.5">
              {Object.keys(LABEL).map((t) => {
                const avail = meta.available_types.includes(t);
                return <button key={t} disabled={!avail} title={avail ? "" : "Needs a date/time column"} onClick={() => setType(t)}
                  className={`btn-sm rounded-lg border px-2.5 py-1.5 text-xs font-medium ${type === t ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"} disabled:opacity-40`}>
                  {LABEL[t]}{sug.includes(t) && <span className="ml-1">★</span>}</button>;
              })}
            </div>
            {sug.length > 0 && <p className="mt-1 text-xs text-slate-500">★ suggested for the selected variable types</p>}
            {!meta.available_types.includes("line") && <p className="mt-1 text-xs text-slate-400">Line charts need a date/time column.</p>}
          </div>
        </div>
        {type === "bar" && (
          <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" className="accent-brand-600" checked={!!opt.percent} onChange={(e) => setOpt({ ...opt, percent: e.target.checked })} />Show percentages</label>
            {y && <label className="flex items-center gap-2"><input type="checkbox" className="accent-brand-600" checked={!!opt.stacked} onChange={(e) => setOpt({ ...opt, stacked: e.target.checked })} />Stacked</label>}
          </div>
        )}
        {type === "histogram" && <Field label="Bins (optional)"><input className="input w-28" type="number" min={2} max={100} value={opt.bins || ""} onChange={(e) => setOpt({ ...opt, bins: e.target.value ? Number(e.target.value) : undefined })} /></Field>}
        {type === "line" && <Field label="Aggregate"><select className="input w-40" value={opt.agg || "mean"} onChange={(e) => setOpt({ ...opt, agg: e.target.value })}><option value="mean">Mean</option><option value="sum">Sum</option><option value="count">Count</option></select></Field>}
        <div className="flex items-center gap-3"><button className="btn-primary" disabled={!ready || busy} onClick={generate}>Generate chart</button>{slow && <Spinner label="Drawing…" />}</div>
      </div>
      {list.length === 0 ? <Empty>No charts yet.</Empty> : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.map((c) => (
            <div key={c.id} className="card overflow-hidden">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/api/projects/${project.id}/charts/${c.id}/image?v=${v}-${c.created_at}`} alt={c.title} className="w-full bg-white" loading="lazy" />
              <div className="space-y-2 border-t border-slate-100 p-3">
                <div className="flex items-center justify-between gap-2"><span className="truncate text-sm font-medium">{c.title}</span>{c.stale && <StatusBadge status="Stale" />}</div>
                <div className="flex flex-wrap items-center gap-2">
                  <button className="btn-secondary btn-sm" onClick={() => download(`/projects/${project.id}/charts/${c.id}/image?download=true`)}>Download PNG</button>
                  {c.stale && <button className="btn-secondary btn-sm" onClick={async () => { await api(`/projects/${project.id}/charts/${c.id}/rerun`, { method: "POST" }); await load(); await refresh(); }}>Regenerate</button>}
                  <label className="ml-auto flex items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" className="accent-brand-600" checked={c.include_in_report} onChange={async (e) => { await api(`/projects/${project.id}/charts/${c.id}`, { method: "PATCH", body: { include_in_report: e.target.checked } }); load(); }} />In report</label>
                  <button className="btn-ghost btn-sm text-red-600" onClick={() => setDel(c)}>Delete</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
      <ConfirmModal open={!!del} danger title="Delete chart" confirmLabel="Delete" message="Delete this chart?" onClose={() => setDel(null)}
        onConfirm={async () => { try { await api(`/projects/${project.id}/charts/${del.id}`, { method: "DELETE" }); setDel(null); await load(); await refresh(); } catch (e: any) { setErr(e.message); setDel(null); } }} />
    </div>
  );
}
