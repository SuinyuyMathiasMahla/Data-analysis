"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { Alert, Field, Spinner } from "./ui";

export default function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      await api(signup ? "/auth/signup" : "/auth/login", { body: signup ? { email, password, name } : { email, password } });
      router.replace("/projects");
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-600 text-xl font-bold text-white">S</div>
          <h1>{signup ? "Create your account" : "Welcome back"}</h1>
          <p className="mt-1 text-sm text-slate-500">StatLab — clean, analyse and report your research data.</p>
        </div>
        <form onSubmit={submit} className="card space-y-4 p-6">
          {err && <Alert>{err}</Alert>}
          {signup && <Field label="Full name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></Field>}
          <Field label="Email"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></Field>
          <Field label="Password" hint={signup ? "At least 8 characters." : undefined}>
            <input className="input" type="password" required minLength={signup ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={signup ? "new-password" : "current-password"} />
          </Field>
          <button className="btn-primary w-full" disabled={busy}>{busy ? <Spinner /> : signup ? "Sign up" : "Log in"}</button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-500">
          {signup ? "Already have an account? " : "New here? "}
          <Link className="font-medium text-brand-600 hover:underline" href={signup ? "/login" : "/signup"}>{signup ? "Log in" : "Create an account"}</Link>
        </p>
      </div>
    </div>
  );
}
