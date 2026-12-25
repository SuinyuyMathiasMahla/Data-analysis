"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { Project } from "@/lib/auth";
import { Alert, ConfirmModal, Empty, Field, Modal, PageLoader, StatusBadge } from "@/components/ui";

export default function Projects() {
  const [items, setItems] = useState<Project[] | null>(null);
  const [err, setErr] = useState("");
  const [del, setDel] = useState<Project | null>(null);
  const [ren, setRen] = useState<Project | null>(null);
  const [newName, setNewName] = useState("");
  const [q, setQ] = useState("");
  const load = () => api<Project[]>("/projects").then(setItems).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  if (!items) return err ? <Alert>{err}</Alert> : <PageLoader />;
  const shown = items.filter((p) => p.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h1>My Projects</h1><p className="text-sm text-slate-500">Each project is a fully isolated workspace with its own data, cleaning history, results and charts.</p></div>
        <Link href="/projects/new" className="btn-primary">+ New project</Link>
      </div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      {items.length > 0 && <input className="input max-w-xs" placeholder="Search projects…" value={q} onChange={(e) => setQ(e.target.value)} />}
      {items.length === 0 ? (
        <Empty>You have no projects yet. <Link className="font-medium text-brand-600 hover:underline" href="/projects/new">Create your first data analysis project</Link>.</Empty>
      ) : (
        <div className="card overflow-x-auto">
          <table className="min-w-full">
            <thead><tr><th className="th">Project</th><th className="th">Status</th><th className="th">Last completed step</th><th className="th">Created</th><th className="th">Last modified</th><th className="th" /></tr></thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className="td"><Link className="font-medium text-slate-900 hover:text-brand-600" href={`/projects/${p.id}/${p.workflow.next_step}`}>{p.name}</Link>
                    <div className="max-w-xs truncate text-xs text-slate-400">{p.research_question}</div></td>
                  <td className="td"><StatusBadge status={p.status} /></td>
                  <td className="td">{p.last_step}</td>
                  <td className="td whitespace-nowrap">{fmtDate(p.created_at)}</td>
                  <td className="td whitespace-nowrap">{fmtDate(p.updated_at)}</td>
                  <td className="td whitespace-nowrap text-right">
                    <Link className="btn-secondary btn-sm" href={`/projects/${p.id}/${p.workflow.next_step}`}>Open</Link>{" "}
                    <button className="btn-ghost btn-sm" onClick={() => { setRen(p); setNewName(p.name); }}>Rename</button>{" "}
                    <button className="btn-ghost btn-sm text-red-600" onClick={() => setDel(p)}>Delete</button>
                  </td>
                </tr>
              ))}
              {!shown.length && <tr><td className="td text-center text-slate-400" colSpan={6}>No matching projects.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
      <ConfirmModal open={!!del} danger title="Delete project" confirmLabel="Delete project"
        message={<>This permanently deletes <b>{del?.name}</b> including its dataset, cleaning history, results and charts. This cannot be undone.</>}
        onClose={() => setDel(null)}
        onConfirm={async () => { try { await api(`/projects/${del!.id}`, { method: "DELETE" }); setDel(null); load(); } catch (e: any) { setErr(e.message); setDel(null); } }} />
      <Modal open={!!ren} title="Rename project" onClose={() => setRen(null)}
        footer={<><button className="btn-secondary" onClick={() => setRen(null)}>Cancel</button>
          <button className="btn-primary" disabled={!newName.trim()} onClick={async () => { try { await api(`/projects/${ren!.id}`, { method: "PATCH", body: { name: newName } }); setRen(null); load(); } catch (e: any) { setErr(e.message); setRen(null); } }}>Save</button></>}>
        <Field label="Project name"><input className="input" value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus /></Field>
      </Modal>
    </div>
  );
}
