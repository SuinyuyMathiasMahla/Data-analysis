"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, ConfirmModal, PageLoader, Spinner } from "@/components/ui";
import ServerTable from "@/components/ServerTable";

const TYPES = [["numeric", "Numeric"], ["categorical", "Categorical"], ["date", "Date"], ["identifier", "Identifier"]];
const ACCEPT = ".csv,.tsv,.txt,.xlsx,.xlsm,.xls";

export default function UploadStep() {
  const { project, refresh } = useProject();
  const [info, setInfo] = useState<any>(undefined);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [pending, setPending] = useState<File | null>(null);
  const [tick, setTick] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const load = useCallback(() => api(`/projects/${project.id}/dataset`).then(setInfo).catch((e) => setErr(e.message)), [project.id]);
  useEffect(() => { load(); }, [load]);

  async function send(file: File, replace: boolean) {
    setErr(""); setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      setInfo(await api(`/projects/${project.id}/dataset?replace=${replace}`, { form: fd }));
      setTick((t) => t + 1);
      await refresh();
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); setPending(null); }
  }
  function pick(file?: File) {
    if (!file) return;
    if (info) setPending(file); else send(file, false);
  }
  async function setType(column: string, type: string) {
    try { setInfo(await api(`/projects/${project.id}/dataset/types`, { method: "PUT", body: { column, type } })); setTick((t) => t + 1); await refresh(); }
    catch (e: any) { setErr(e.message); }
  }
  if (info === undefined) return err ? <Alert>{err}</Alert> : <PageLoader />;
  return (
    <div className="space-y-5">
      <div><h2>Step 1 — Upload your dataset</h2><p className="text-sm text-slate-500">CSV, TSV or Excel (.xlsx, .xls). Column types are detected automatically — you can override them below.</p></div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition ${drag ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-white"}`}>
        {busy ? <Spinner label="Uploading and analysing the file…" /> : (
          <>
            <div className="text-3xl">⬆</div>
            <p className="mt-2 text-sm text-slate-600">{info ? "Drop a new file here to replace the current dataset" : "Drag and drop your data file here, or"}</p>
            <button className="btn-primary mt-3" onClick={() => input.current?.click()}>{info ? "Choose a different file" : "Choose file"}</button>
            <input ref={input} type="file" accept={ACCEPT} className="hidden" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
            <p className="mt-2 text-xs text-slate-400">Up to 25 MB · first row must contain column names</p>
          </>
        )}
      </div>
      {info && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[["File", info.filename], ["Rows", info.n_rows_raw.toLocaleString()], ["Columns", info.n_cols_raw], ["Uploaded as", "Raw (never overwritten)"]].map(([l, v]) => (
              <div key={l as string} className="card p-3"><div className="label mb-0">{l}</div><div className="truncate font-semibold text-slate-900">{v}</div></div>
            ))}
          </div>
          <div className="card p-4">
            <h3 className="mb-1">Column types</h3>
            <p className="mb-3 text-xs text-slate-500">Identifier columns are excluded from all analysis. Changing a type is recorded in the cleaning history.</p>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {info.columns.map((c: any) => (
                <div key={c.name} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2">
                  <div className="min-w-0"><div className="truncate text-sm font-medium" title={c.name}>{c.name}</div>{c.type !== c.detected && <div className="text-[10px] text-amber-600">detected: {c.detected}</div>}</div>
                  <select className="input w-32 py-1 text-xs" value={c.type} onChange={(e) => setType(c.name, e.target.value)} aria-label={`Type of ${c.name}`}>
                    {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </div>
              ))}
            </div>
          </div>
          <div><h3 className="mb-2">Preview (original upload)</h3><ServerTable projectId={project.id} source="raw" pageSize={20} refreshKey={tick} /></div>
          <div className="flex justify-end"><Link className="btn-primary" href={`/projects/${project.id}/cleaning`}>Continue to data cleaning →</Link></div>
        </>
      )}
      <ConfirmModal open={!!pending} danger title="Replace dataset?" confirmLabel="Replace and delete results"
        message="Replacing the dataset permanently deletes this project's cleaning history, descriptive results, demographic table, tests and charts."
        onClose={() => setPending(null)} onConfirm={() => send(pending!, true)} />
    </div>
  );
}
