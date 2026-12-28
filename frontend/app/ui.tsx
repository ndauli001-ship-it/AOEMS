"use client";
import { FormEvent, useState } from "react";

export type Field = [name: string, label: string, type?: string | [string | number, string][]];

export async function api(path: string, body?: object) {
  const r = await fetch("/api/" + path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => { throw new Error("Cannot reach the server. Check that the system is running, then refresh the page"); });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the fields and try again");
  return data;
}

export function Form({ fields, action, onSend, role, values }: { fields: Field[]; action: string; role?: boolean; values?: Record<string, any>; onSend: (d: any) => Promise<void> }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true); setError("");
    try { await onSend(Object.fromEntries(new FormData(form))); form.reset(); if (action !== "Sign in") dispatchEvent(new CustomEvent("toast", { detail: "Done successfully" })); }
    catch (x) { setError((x as Error).message); }
    setBusy(false);
  }
  return (
    <form onSubmit={submit}>
      {fields.map(([n, l, t]) => <label key={n}>{l}{Array.isArray(t)
        ? <select name={n} defaultValue={values?.[n]} required>{t.map(([v, x]) => <option key={v} value={v}>{x}</option>)}</select>
        : <input name={n} defaultValue={values?.[n]} type={t === "password" && show ? "text" : t ?? "text"} required />}</label>)}
      {role && <label>Role<select name="role">{["student", "lecturer", "hod", "admin"].map(r => <option key={r}>{r}</option>)}</select></label>}
      {fields.some(f => f[2] === "password") && <label className="show"><input type="checkbox" checked={show} onChange={e => setShow(e.target.checked)} />Show password</label>}
      {action === "Sign in" && <label className="show"><input type="checkbox" name="remember" />Remember me for 14 days</label>}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy}>{busy ? "Please wait" : action}</button>
    </form>
  );
}

