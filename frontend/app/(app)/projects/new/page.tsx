"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { Alert, Field, Spinner } from "@/components/ui";

export default function NewProject() {
  const router = useRouter();
  const [f, setF] = useState({ name: "", description: "", research_question: "", hypothesis: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const p = await api("/projects", { body: f });
      router.push(`/projects/${p.id}/upload`);
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div><h1>New data analysis project</h1><p className="text-sm text-slate-500">Start by stating what you want to find out. You will upload your dataset on the next screen.</p></div>
      <form onSubmit={submit} className="card space-y-5 p-6">
        {err && <Alert>{err}</Alert>}
        <Field label="Project name"><input className="input" required maxLength={200} value={f.name} onChange={set("name")} placeholder="e.g. Smoking and lung capacity study" /></Field>
        <Field label="Description (optional)"><textarea className="input" rows={2} value={f.description} onChange={set("description")} /></Field>
        <Field label="Research question" hint="What question is this analysis trying to answer?">
          <textarea className="input" rows={3} required minLength={3} value={f.research_question} onChange={set("research_question")} placeholder="e.g. Is there a difference in lung capacity between smokers and non-smokers?" />
        </Field>
        <Field label="Hypothesis" hint="State what you expect to find. You can write a precise H0 / H1 for each statistical test later.">
          <textarea className="input" rows={3} required minLength={3} value={f.hypothesis} onChange={set("hypothesis")} placeholder="e.g. Smokers have lower mean lung capacity than non-smokers." />
        </Field>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={() => router.push("/projects")}>Cancel</button>
          <button className="btn-primary" disabled={busy}>{busy ? <Spinner /> : "Create project & upload data →"}</button>
        </div>
      </form>
    </div>
  );
}
