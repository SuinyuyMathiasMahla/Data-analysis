"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { Project, useAuth } from "@/lib/auth";
import { PageLoader, StatusBadge } from "@/components/ui";

export default function Dashboard() {
  const { user } = useAuth();
  const [items, setItems] = useState<Project[] | null>(null);
  useEffect(() => { api<Project[]>("/projects").then(setItems); }, []);
  if (!items) return <PageLoader />;
  const by = (s: string) => items.filter((p) => p.status === s).length;
  const stats = [["Projects", items.length], ["Draft", by("Draft")], ["Cleaned", by("Cleaned")], ["Analyzed", by("Analyzed")], ["Finalized", by("Finalized")]];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h1>Hello{user.name ? `, ${user.name.split(" ")[0]}` : ""}</h1><p className="text-sm text-slate-500">Pick up where you left off or start a new analysis.</p></div>
        <Link href="/projects/new" className="btn-primary">+ New project</Link>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {stats.map(([l, v]) => <div key={l as string} className="card p-4"><div className="text-xs uppercase tracking-wide text-slate-500">{l}</div><div className="mt-1 text-2xl font-semibold text-slate-900">{v}</div></div>)}
      </div>
      <div>
        <h2 className="mb-2">Recent projects</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {items.slice(0, 6).map((p) => (
            <Link key={p.id} href={`/projects/${p.id}/${p.workflow.next_step}`} className="card block p-4 transition hover:border-brand-500">
              <div className="flex items-start justify-between gap-2"><span className="font-medium text-slate-900">{p.name}</span><StatusBadge status={p.status} /></div>
              <p className="mt-1 line-clamp-2 text-sm text-slate-500">{p.research_question}</p>
              <p className="mt-2 text-xs text-slate-400">{p.last_step} · modified {fmtDate(p.updated_at)}</p>
            </Link>
          ))}
          {!items.length && <p className="text-sm text-slate-500">No projects yet.</p>}
        </div>
      </div>
    </div>
  );
}
