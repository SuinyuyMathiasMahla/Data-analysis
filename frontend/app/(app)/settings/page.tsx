"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Alert, Field } from "@/components/ui";

export default function Settings() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user.name);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState<{ k: "success" | "error"; t: string } | null>(null);
  return (
    <div className="mx-auto max-w-xl space-y-6">
      <h1>Account settings</h1>
      {msg && <Alert kind={msg.k} onClose={() => setMsg(null)}>{msg.t}</Alert>}
      <form className="card space-y-4 p-5" onSubmit={async (e) => { e.preventDefault(); try { setUser(await api("/auth/me", { method: "PATCH", body: { name } })); setMsg({ k: "success", t: "Profile updated." }); } catch (x: any) { setMsg({ k: "error", t: x.message }); } }}>
        <h2>Profile</h2>
        <Field label="Email"><input className="input" value={user.email} disabled /></Field>
        <Field label="Name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <button className="btn-primary">Save profile</button>
      </form>
      <form className="card space-y-4 p-5" onSubmit={async (e) => { e.preventDefault(); try { await api("/auth/change-password", { body: pw }); setPw({ current_password: "", new_password: "" }); setMsg({ k: "success", t: "Password changed." }); } catch (x: any) { setMsg({ k: "error", t: x.message }); } }}>
        <h2>Change password</h2>
        <Field label="Current password"><input className="input" type="password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} autoComplete="current-password" /></Field>
        <Field label="New password" hint="At least 8 characters."><input className="input" type="password" required minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} autoComplete="new-password" /></Field>
        <button className="btn-primary">Change password</button>
      </form>
    </div>
  );
}
