"use client";
import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Project, ProjectContext } from "@/lib/auth";
import { Alert, Field, Modal, PageLoader, StatusBadge } from "@/components/ui";

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const path = usePathname();
  const router = useRouter();
  const [project, setProject] = useState<Project | null>(null);
  const [err, setErr] = useState("");
  const [edit, setEdit] = useState(false);
  const [f, setF] = useState({ name: "", research_question: "", hypothesis: "" });
  const refresh = useCallback(async () => {
    try { setProject(await api<Project>(`/projects/${id}`)); } catch (e: any) { setErr(e.message); }
  }, [id]);
  useEffect(() => { refresh(); }, [refresh]);
  if (err) return <div className="space-y-3"><Alert>{err}</Alert><Link className="btn-secondary" href="/projects">← Back to projects</Link></div>;
  if (!project) return <PageLoader />;
  const current = path.split("/")[3];
  const step = project.workflow.steps.find((s) => s.key === current);
  return (
    <ProjectContext.Provider value={{ project, refresh }}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <Link href="/projects" className="text-xs text-slate-500 hover:text-brand-600">← All projects</Link>
            <div className="mt-1 flex flex-wrap items-center gap-2"><h1 className="truncate">{project.name}</h1><StatusBadge status={project.status} /></div>
          </div>
          <button className="btn-secondary btn-sm" onClick={() => { setF({ name: project.name, research_question: project.research_question, hypothesis: project.hypothesis }); setEdit(true); }}>Edit question & hypothesis</button>
        </div>
        <div className="grid gap-3 rounded-xl border border-brand-100 bg-brand-50 p-4 text-sm md:grid-cols-2">
          <div><div className="label text-brand-700">Research question</div><p className="text-slate-800">{project.research_question}</p></div>
          <div><div className="label text-brand-700">Hypothesis</div><p className="text-slate-800">{project.hypothesis}</p></div>
        </div>
        <nav aria-label="Workflow steps" className="card p-2">
          <ol className="flex flex-wrap gap-1">
            {project.workflow.steps.map((s) => {
              const active = s.key === current;
              const cls = `flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${active ? "bg-brand-600 text-white" : s.locked ? "cursor-not-allowed text-slate-300" : "text-slate-700 hover:bg-slate-100"}`;
              const bubble = s.locked ? "border-slate-200" : s.stale ? "border-amber-400 bg-amber-100 text-amber-800" : s.complete ? "border-emerald-500 bg-emerald-500 text-white" : active ? "border-white" : "border-slate-300";
              const inner = (
                <>
                  <span className={`flex h-5 w-5 items-center justify-center rounded-full border text-[11px] font-semibold ${active && !s.complete ? "border-white" : bubble}`}>{s.stale ? "!" : s.complete ? "✓" : s.number}</span>
                  <span className="whitespace-nowrap">{s.label}</span>
                  {s.stale && <span className="badge bg-amber-100 text-amber-800">needs re-run</span>}
                </>
              );
              return <li key={s.key}>{s.locked ? <span className={cls} aria-disabled title="Complete the earlier steps first">{inner}</span> : <Link href={`/projects/${project.id}/${s.key}`} className={cls} aria-current={active ? "step" : undefined}>{inner}</Link>}</li>;
            })}
          </ol>
        </nav>
        {step?.stale && current !== "cleaning" && current !== "upload" && (
          <Alert kind="warn">The cleaned dataset changed after this step was last run. Re-run it to update the results — nothing has been recalculated automatically.</Alert>
        )}
        {children}
      </div>
      <Modal open={edit} title="Edit research question & hypothesis" onClose={() => setEdit(false)} wide
        footer={<><button className="btn-secondary" onClick={() => setEdit(false)}>Cancel</button>
          <button className="btn-primary" onClick={async () => { try { await api(`/projects/${id}`, { method: "PATCH", body: f }); setEdit(false); refresh(); } catch (e: any) { setErr(e.message); } }}>Save</button></>}>
        <div className="space-y-4">
          <Field label="Project name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Research question"><textarea className="input" rows={3} value={f.research_question} onChange={(e) => setF({ ...f, research_question: e.target.value })} /></Field>
          <Field label="Hypothesis"><textarea className="input" rows={3} value={f.hypothesis} onChange={(e) => setF({ ...f, hypothesis: e.target.value })} /></Field>
        </div>
      </Modal>
    </ProjectContext.Provider>
  );
}
