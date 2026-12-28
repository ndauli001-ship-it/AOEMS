"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { toast } from "./kit";

type Row = Record<string, any>;
async function post(path: string, init: RequestInit) {
  const r = await fetch("/api/bulk/" + path, { method: "POST", ...init });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Import failed");
  toast(`${d.imported} records added`);
}

export function Upload({ path, columns, password, done }: { path: string; columns: string; password?: boolean; done: () => void }) {
  const [pw, setPw] = useState("");
  const [error, setError] = useState("");
  return <div>
    <p>Excel file (.xlsx). Row 1 is the heading. Columns: <b>{columns}</b></p>
    {password && <label>Temporary password for all imported accounts<input type="password" value={pw} onChange={e => setPw(e.target.value)} /></label>}
    {error && <p role="alert">{error}</p>}
    <label>Choose file<input type="file" accept=".xlsx" disabled={password && !pw} onChange={e => {
      const f = e.target.files?.[0];
      if (!f) return;
      const body = new FormData(); body.append("file", f);
      if (password) body.append("password", pw);
      post(path, { body }).then(() => { setError(""); done(); }).catch(x => setError(x.message));
      e.target.value = "";
    }} /></label>
  </div>;
}

export function Register({ offering, users, done }: { offering: number; users: Row[]; done: () => void }) {
  const [enrolled, setEnrolled] = useState<number[]>([]);
  const [picked, setPicked] = useState<number[]>([]);
  const [find, setFind] = useState("");
  const [error, setError] = useState("");
  const load = () => api("enrolments").then((r: Row[]) => setEnrolled(r.filter(x => x.offering_id === offering).map(x => x.student_id)));
  useEffect(() => { load(); }, []);
  const free = users.filter(u => u.role === "student" && !enrolled.includes(u.id) && `${u.name} ${u.email}`.toLowerCase().includes(find.toLowerCase()));
  const finish = () => { setPicked([]); setError(""); load(); done(); };
  return <>
    <h3>Register students</h3>
    <p><button onClick={() => fetch(`/api/offerings/${offering}/register-class`, { method: "POST" }).then(async r => { const d = await r.json(); if (!r.ok) throw new Error(d.detail); toast(`${d.imported} students registered`); finish(); }).catch(e => setError(e.message))}>Register the whole class (same programme and year)</button></p>
    <input className="search" placeholder="Search students" aria-label="Search students" value={find} onChange={e => setFind(e.target.value)} />
    <label className="show"><input type="checkbox" checked={free.length > 0 && free.every(u => picked.includes(u.id))} onChange={e => setPicked(e.target.checked ? free.map(u => u.id) : [])} />Select all ({free.length})</label>
    <div style={{ maxHeight: 260, overflow: "auto" }}>{free.map(u => <label key={u.id} className="show"><input type="checkbox" checked={picked.includes(u.id)} onChange={() => setPicked(picked.includes(u.id) ? picked.filter(i => i !== u.id) : [...picked, u.id])} />{u.name} ({u.email})</label>)}</div>
    {error && <p role="alert">{error}</p>}
    <p><button disabled={!picked.length} onClick={() => post(`offerings/${offering}/students`, { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ student_ids: picked }) }).then(finish).catch(e => setError(e.message))}>Register selected ({picked.length})</button></p>
    <h3>Or import from Excel</h3>
    <Upload path={`offerings/${offering}/file`} columns="A: student email or registration number" done={finish} />
  </>;
}

export function Csv({ kind, offering, query, done }: { kind: string; offering?: number; query?: string; done: () => void }) {
  const [error, setError] = useState("");
  const [made, setMade] = useState<Row[]>([]);
  const sheet = () => "data:text/csv;charset=utf-8," + encodeURIComponent(["name,login,temporary_password", ...made.map(m => [m.name, m.login, m.temporary_password].map(v => `"${String(v).replace(/"/g, '""').replace(/^[=+@-]/, "'$&")}"`).join(","))].join("\r\n"));
  return <div className="csv">
    {kind === "questions" && <div style={{ width: "100%" }}><p>Fill one question per row. Only <b>question</b> is compulsory.</p>
      <table><thead><tr><th>For</th><th>Fill</th></tr></thead><tbody>
        <tr><td>Multiple choice</td><td>option_a, option_b (c, d), answer = A, B, C or D</td></tr>
        <tr><td>True or false</td><td>answer = True or False</td></tr>
        <tr><td>Fill in the blank</td><td>answer = the word</td></tr>
        <tr><td>Essay</td><td>leave answer empty</td></tr></tbody></table></div>}
    <a href={`/api/csv/${kind}/template`}>Download CSV template</a>
    <label>Upload filled CSV<input type="file" accept=".csv" onChange={async e => {
      const f = e.target.files?.[0];
      if (!f) return;
      e.target.value = "";
      const body = new FormData(); body.append("file", f);
      const r = await fetch(`/api/csv/${kind}?offering_id=${offering ?? 0}${query ?? ""}`, { method: "POST", body });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { setError(typeof d.detail === "string" ? d.detail : "Import failed"); return; }
      setError(""); setMade(d.credentials ?? []); toast(`${d.imported} records added`); done();
    }} /></label>
    {error && <p role="alert">{error}</p>}
    {made.length > 0 && <a download="logins.csv" href={sheet()}>Download the new login details</a>}
  </div>;
}
