"use client";
import { useCallback, useEffect, useState } from "react";
import { api, download, fmtDateTime } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, ConfirmModal, Empty, Field, Modal, PageLoader, Spinner, StatusBadge, useBusy } from "@/components/ui";
import { TestResultView } from "@/components/Results";

export default function Tests() {
  const { project, refresh } = useProject();
  const [hist, setHist] = useState<any[] | null>(null);
  const [cols, setCols] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const [dv, setDv] = useState("");
  const [iv, setIv] = useState("");
  const [opts, setOpts] = useState<any>(null);
  const [test, setTest] = useState("");
  const [alpha, setAlpha] = useState(0.05);
  const [h0, setH0] = useState("");
  const [h1, setH1] = useState("");
  const [optErr, setOptErr] = useState("");
  const { busy, slow, run } = useBusy();

  const load = useCallback(async () => {
    try {
      const [h, c] = await Promise.all([api(`/projects/${project.id}/tests`), api(`/projects/${project.id}/columns`)]);
      setHist(h); setCols(c.columns.filter((x: any) => x.type === "numeric" || x.type === "categorical"));
    } catch (e: any) { setErr(e.message); }
  }, [project.id]);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    setOpts(null); setOptErr(""); setTest("");
    if (!open || !dv || !iv) return;
    if (dv === iv) { setOptErr("Choose two different variables."); return; }
    let live = true;
    api(`/projects/${project.id}/tests/options`, { body: { dv, iv } })
      .then((o) => { if (live) { setOpts(o); setTest(o.default || ""); } })
      .catch((e) => live && setOptErr(e.message));
    return () => { live = false; };
  }, [dv, iv, open, project.id]);

  if (!hist) return err ? <Alert>{err}</Alert> : <PageLoader />;
  const enabled = opts?.options.filter((o: any) => o.enabled) || [];
  const ambiguous = enabled.length > 1;
  const defaultHyp = opts?.default_hypotheses?.[test];

  function reset() { setDv(""); setIv(""); setOpts(null); setTest(""); setAlpha(0.05); setH0(""); setH1(""); setOptErr(""); }
  async function execute(t?: string) {
    setErr("");
    await run(async () => {
      try {
        const res = await api(`/projects/${project.id}/tests`, { body: { dv, iv, test: t || test || null, alpha, h0, h1 } });
        setOpen(false); reset(); setView(res); await load(); await refresh();
      } catch (e: any) { setErr(e.message); setOpen(false); }
    });
  }
  async function rerun(id: number) {
    await run(async () => { try { setView(await api(`/projects/${project.id}/tests/${id}/rerun`, { method: "POST" })); await load(); await refresh(); } catch (e: any) { setErr(e.message); } });
  }
  async function openTest(id: number) {
    await run(async () => { try { setView(await api(`/projects/${project.id}/tests/${id}`)); } catch (e: any) { setErr(e.message); } });
  }
  async function runAlt(t: string) {
    // re-run the same pairing with Fisher's exact test, keeping the user's hypotheses and alpha
    const r = view.result;
    await run(async () => {
      try { setView(await api(`/projects/${project.id}/tests`, { body: { dv: r.dv, iv: r.iv, test: t, alpha: r.alpha, h0: r.h0_is_default ? "" : r.h0, h1: r.h1_is_default ? "" : r.h1 } })); await load(); await refresh(); }
      catch (e: any) { setErr(e.message); }
    });
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h2>Step 5 — Inferential tests</h2><p className="text-sm text-slate-500">Chi-square, t-test and ANOVA with assumption checks. Every decision is computed by code from the p-value and alpha.</p></div>
        <div className="flex items-center gap-3">{slow && <Spinner label="Running…" />}<button className="btn-primary" onClick={() => { reset(); setOpen(true); }}>+ New test</button></div>
      </div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}

      {view && (
        <div className="card p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2>Test result</h2>
            <div className="flex flex-wrap gap-2">
              <button className="btn-secondary btn-sm" onClick={() => download(`/projects/${project.id}/tests/${view.id}/export?fmt=pdf`)}>PDF</button>
              <button className="btn-secondary btn-sm" onClick={() => download(`/projects/${project.id}/tests/${view.id}/export?fmt=docx`)}>Word</button>
              <button className="btn-ghost btn-sm" onClick={() => setView(null)}>Close</button>
            </div>
          </div>
          {view.stale && <div className="mb-3"><Alert kind="warn">This result was computed on an earlier version of the data. <button className="font-semibold underline" onClick={() => rerun(view.id)}>Re-run on current data</button></Alert></div>}
          <TestResultView t={view} onRunAlt={runAlt} />
        </div>
      )}

      <div>
        <h3 className="mb-2">Test history</h3>
        {hist.length === 0 ? <Empty>No tests yet. Click “New test” to run your first one.</Empty> : (
          <div className="card overflow-x-auto">
            <table className="min-w-full">
              <thead><tr><th className="th">Date run</th><th className="th">Test</th><th className="th">Variables</th><th className="th">Hypotheses</th><th className="th">p-value</th><th className="th">Decision</th><th className="th" /></tr></thead>
              <tbody>
                {hist.map((t) => (
                  <tr key={t.id} className="align-top hover:bg-slate-50">
                    <td className="td whitespace-nowrap text-xs">{fmtDateTime(t.created_at)}{t.stale && <div><StatusBadge status="Stale" /></div>}</td>
                    <td className="td">{t.label}</td>
                    <td className="td text-xs">{t.dv} <span className="text-slate-400">×</span> {t.iv}<div className="text-slate-400">α = {t.alpha}</div></td>
                    <td className="td max-w-xs text-xs text-slate-600"><div className="line-clamp-2"><b>H0:</b> {t.h0}</div><div className="line-clamp-2"><b>H1:</b> {t.h1}</div></td>
                    <td className="td whitespace-nowrap tabular-nums">{t.p_value < 0.0001 ? "< 0.0001" : t.p_value.toFixed(4)}</td>
                    <td className="td"><span className={`badge ${t.significant ? "bg-red-600 text-white" : "bg-slate-500 text-white"}`}>{t.decision}</span></td>
                    <td className="td whitespace-nowrap text-right">
                      <button className="btn-secondary btn-sm" onClick={() => openTest(t.id)}>View</button>{" "}
                      <button className="btn-ghost btn-sm" onClick={() => rerun(t.id)}>Re-run</button>{" "}
                      <button className="btn-ghost btn-sm text-red-600" onClick={() => setDel(t)}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="border-t border-slate-100 p-2 text-right"><button className="btn-ghost btn-sm" onClick={() => download(`/projects/${project.id}/tests/export`)}>Export history (CSV)</button></div>
          </div>
        )}
      </div>

      <Modal open={open} wide title="New statistical test" onClose={() => setOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn-primary" disabled={busy || !opts || !test} onClick={() => execute()}>{busy ? <Spinner /> : "Run test"}</button></>}>
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Outcome / dependent variable"><select className="input" value={dv} onChange={(e) => setDv(e.target.value)}><option value="">Select…</option>{cols.map((c) => <option key={c.name} value={c.name}>{c.name} ({c.type})</option>)}</select></Field>
            <Field label="Predictor / independent variable"><select className="input" value={iv} onChange={(e) => setIv(e.target.value)}><option value="">Select…</option>{cols.map((c) => <option key={c.name} value={c.name}>{c.name} ({c.type})</option>)}</select></Field>
          </div>
          {optErr && <Alert>{optErr}</Alert>}
          {opts && (
            <div className="space-y-2">
              {opts.note && <Alert kind="info">{opts.note}</Alert>}
              <div className="label">{enabled.length === 0 ? "No valid test" : ambiguous ? "Valid tests — choose one" : "Test selected automatically"}</div>
              <div className="space-y-1.5">
                {opts.options.map((o: any) => (
                  <label key={o.test} title={o.reason} className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-sm ${!o.enabled ? "cursor-not-allowed border-slate-100 bg-slate-50 text-slate-400" : test === o.test ? "border-brand-500 bg-brand-50" : "cursor-pointer border-slate-200 hover:bg-slate-50"}`}>
                    <input type="radio" name="test" className="mt-1 accent-brand-600" disabled={!o.enabled} checked={test === o.test} onChange={() => setTest(o.test)} />
                    <span><b>{o.label}</b>{o.default && o.enabled && <span className="ml-2 badge bg-emerald-100 text-emerald-800">default</span>}
                      {!o.enabled && <span className="block text-xs">Disabled: {o.reason}</span>}</span>
                  </label>
                ))}
              </div>
            </div>
          )}
          {opts && enabled.length > 0 && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Null hypothesis (H0)" hint="Leave blank to use the default wording."><textarea className="input" rows={2} value={h0} onChange={(e) => setH0(e.target.value)} placeholder={defaultHyp?.h0} /></Field>
                <Field label="Alternative hypothesis (H1)"><textarea className="input" rows={2} value={h1} onChange={(e) => setH1(e.target.value)} placeholder={defaultHyp?.h1} /></Field>
              </div>
              <Field label="Significance level (alpha)"><select className="input w-40" value={alpha} onChange={(e) => setAlpha(Number(e.target.value))}>{[0.05, 0.01, 0.1].map((a) => <option key={a} value={a}>{a}{a === 0.05 ? " (default)" : ""}</option>)}</select></Field>
            </>
          )}
        </div>
      </Modal>
      <ConfirmModal open={!!del} danger title="Delete test" confirmLabel="Delete" message="Remove this test from the project's history?"
        onClose={() => setDel(null)}
        onConfirm={async () => { try { await api(`/projects/${project.id}/tests/${del.id}`, { method: "DELETE" }); if (view?.id === del.id) setView(null); setDel(null); await load(); await refresh(); } catch (e: any) { setErr(e.message); setDel(null); } }} />
    </div>
  );
}
