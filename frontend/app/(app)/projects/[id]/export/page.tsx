"use client";
import { useCallback, useEffect, useState } from "react";
import { api, download } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, ConfirmModal, PageLoader, Spinner, StatusBadge, useBusy } from "@/components/ui";

export default function Export() {
  const { project, refresh } = useProject();
  const [pv, setPv] = useState<any>(null);
  const [sec, setSec] = useState<Record<string, boolean>>({ demographic: true, descriptive: true, tests: true, charts: true });
  const [testIds, setTestIds] = useState<number[] | null>(null);
  const [err, setErr] = useState("");
  const [staleAsk, setStaleAsk] = useState<{ fmt: string; stale: string[] } | null>(null);
  const [done, setDone] = useState("");
  const { busy, slow, run } = useBusy();
  const load = useCallback(async () => {
    try { const p = await api(`/projects/${project.id}/export/preview`); setPv(p); setTestIds(p.tests.items.map((t: any) => t.id)); } catch (e: any) { setErr(e.message); }
  }, [project.id]);
  useEffect(() => { load(); }, [load]);
  if (!pv) return err ? <Alert>{err}</Alert> : <PageLoader />;
  async function generate(fmt: "pdf" | "docx", allow = false) {
    setErr(""); setDone("");
    await run(async () => {
      try {
        await download(`/projects/${project.id}/export/report`, { body: { format: fmt, sections: sec, test_ids: sec.tests ? testIds : null, allow_stale: allow } });
        setDone(`Report downloaded (${fmt.toUpperCase()}).`); setStaleAsk(null); await refresh(); await load();
      } catch (e: any) {
        if (e.status === 409 && e.detail?.stale) setStaleAsk({ fmt, stale: e.detail.stale }); else setErr(e.message);
      }
    });
  }
  const rows = [
    ["demographic", "Demographic characteristics table", pv.demographic.available, pv.demographic.stale, ""],
    ["descriptive", "Descriptive analysis (tables and charts)", pv.descriptive.available, pv.descriptive.stale, ""],
    ["tests", "Inferential test results", pv.tests.available, pv.tests.stale, `${pv.tests.count} test(s)`],
    ["charts", "Visualization charts", pv.charts.available, pv.charts.stale, `${pv.charts.count} chart(s)`],
  ] as const;
  return (
    <div className="space-y-5">
      <div><h2>Step 7 — Export report</h2><p className="text-sm text-slate-500">One document with the project title, research question, hypothesis and the sections you choose, in a fixed order.</p></div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      {done && <Alert kind="success" onClose={() => setDone("")}>{done}</Alert>}
      <div className="card divide-y divide-slate-100">
        {rows.map(([k, label, avail, stale, extra]) => (
          <label key={k} className={`flex items-center gap-3 px-4 py-3 ${avail ? "cursor-pointer" : "opacity-50"}`}>
            <input type="checkbox" className="accent-brand-600" disabled={!avail} checked={avail && sec[k]} onChange={(e) => setSec({ ...sec, [k]: e.target.checked })} />
            <span className="flex-1 text-sm font-medium text-slate-800">{label} {extra && <span className="text-xs font-normal text-slate-400">· {extra}</span>}</span>
            {!avail ? <span className="text-xs text-slate-400">not created yet</span> : stale ? <StatusBadge status="Stale" /> : <span className="badge bg-emerald-100 text-emerald-800">up to date</span>}
          </label>
        ))}
        {sec.tests && pv.tests.items.length > 1 && (
          <div className="bg-slate-50 px-4 py-3">
            <div className="label">Tests to include</div>
            <div className="space-y-1">
              {pv.tests.items.map((t: any) => (
                <label key={t.id} className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-600" checked={testIds?.includes(t.id)} onChange={(e) => setTestIds(e.target.checked ? [...(testIds || []), t.id] : (testIds || []).filter((i) => i !== t.id))} />{t.label}: {t.dv} × {t.iv}{t.stale && <StatusBadge status="Stale" />}</label>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn-primary" disabled={busy} onClick={() => generate("pdf")}>Download PDF report</button>
        <button className="btn-primary" disabled={busy} onClick={() => generate("docx")}>Download Word report</button>
        {slow && <Spinner label="Building report…" />}
      </div>
      <div className="card p-4">
        <h3 className="mb-2">Dataset downloads</h3>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => download(`/projects/${project.id}/export/dataset.csv?source=cleaned`)}>Cleaned dataset (CSV)</button>
          <button className="btn-secondary" onClick={() => download(`/projects/${project.id}/export/dataset.csv?source=raw`)}>Original upload (CSV)</button>
        </div>
      </div>
      <FinalizeCard />
      <ConfirmModal open={!!staleAsk} title="Some results are out of date" confirmLabel="Export anyway"
        message={<>These sections were computed on an earlier version of the data: <b>{staleAsk?.stale.join(", ")}</b>. Re-run them first, or export anyway.</>}
        onClose={() => setStaleAsk(null)} onConfirm={() => generate(staleAsk!.fmt as any, true)} />
    </div>
  );
}

function FinalizeCard() {
  const { project, refresh } = useProject();
  const [ask, setAsk] = useState(false);
  const [err, setErr] = useState("");
  const done = project.finalized;
  return (
    <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
      <div><h3>Mark project as finalized</h3><p className="text-xs text-slate-500">Flags the analysis as complete (status badge: Finalized). Editing the data afterwards resets this flag.</p>{err && <p className="text-xs text-red-600">{err}</p>}</div>
      {done ? <button className="btn-secondary" onClick={async () => { await api(`/projects/${project.id}/finalize`, { body: { finalized: false } }); refresh(); }}>Reopen project</button>
        : <button className="btn-primary" onClick={() => setAsk(true)}>Mark as finalized</button>}
      <ConfirmModal open={ask} title="Finalize project?" confirmLabel="Finalize" message="The project will be marked as Finalized. You can reopen it at any time."
        onClose={() => setAsk(false)} onConfirm={async () => { try { await api(`/projects/${project.id}/finalize`, { body: { finalized: true } }); setAsk(false); refresh(); } catch (e: any) { setErr(e.message); setAsk(false); } }} />
    </div>
  );
}
