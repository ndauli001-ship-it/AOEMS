"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { Csv } from "./bulk";
import { Avatar } from "./avatar";
import { AddStudents } from "./students";

type Row = Record<string, any>;
const FIELDS = [["name", "University name"], ["motto", "Motto"], ["address", "Address"], ["location", "Location"], ["phone", "Phone"], ["email", "Official email"], ["website", "Website"],
  ["student_format", "Registration number format, up to 20 characters. AAA = letters, # = digit, / separates parts. Example: AAA/AAA/####/####"], ["staff_format", "Staff ID format, default STF/####"],
  ["reading_minutes", "Minutes to read instructions before an examination (0 to 30)"],
  ["camera_monitoring", "Camera monitoring during examinations: type yes to turn it on (needs https)"],
  ["ca_plan_approval", "HOD approval of CA plans: leave empty to require it, type no to turn it off"],
  ["academic_years", "Academic years, separated by commas (2026/2027, 2027/2028)"], ["current_year", "Current academic year"], ["current_semester", "Current semester"], ["regulations", "Examination regulations"]];

async function send(path: string, init: RequestInit) {
  const r = await fetch("/api/" + path, init);
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again"); }
}
const json = (method: string, body: object) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export function InstitutionForm() {
  const [d, setD] = useState<Row | null>(null);
  const [note, setNote] = useState("");
  useEffect(() => { api("public/institution").then(setD); }, []);
  if (!d) return <p>Loading</p>;
  const run = (job: Promise<void>) => job.then(() => location.reload()).catch(e => setNote(e.message));
  return <div className="card">
    {note && <p role="alert">{note}</p>}
    {d.logo && <img src={d.logo} alt="Current logo" width={90} />}
    <label>University logo (PNG or JPG, up to 300 KB)<input type="file" accept="image/png,image/jpeg" onChange={e => {
      const f = e.target.files?.[0];
      if (!f) return;
      const body = new FormData(); body.append("file", f);
      run(send("institution/logo", { method: "POST", body }));
    }} /></label>
    <label>Add login slides: select up to 5 pictures together (PNG or JPG, each up to 700 KB)<input type="file" multiple accept="image/png,image/jpeg" onChange={e => {
      const files = Array.from(e.target.files ?? []);
      if (!files.length) return;
      run((async () => { for (const f of files) { const body = new FormData(); body.append("file", f); await send("institution/slides", { method: "POST", body }); } })());
    }} /></label>
    <p className="actions">{[1, 2, 3, 4, 5].filter(i => d[`slide${i}`]).map(i => <span key={i}><img src={d[`slide${i}`]} alt={`Slide ${i}`} width={120} /><button className="ghost" onClick={() => run(send(`institution/slides/${i}`, { method: "DELETE" }))}>Remove</button></span>)}</p>
    <form onSubmit={e => { e.preventDefault(); run(send("institution", json("PUT", Object.fromEntries(new FormData(e.currentTarget))))); }}>
      {FIELDS.map(([k, label]) => <label key={k}>{label}{k === "regulations" ? <textarea name={k} rows={5} defaultValue={d[k] ?? ""} /> : <input name={k} defaultValue={d[k] ?? ""} />}</label>)}
      <button>Save settings</button>
    </form>
  </div>;
}

export function Accounts({ users, me, reload }: { users: Row[]; me: number; reload: () => Promise<void> }) {
  const [numbers, setNumbers] = useState<Row>({});
  const [find, setFind] = useState("");
  const [edit, setEdit] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [sort, setSort] = useState<"name" | "role" | "email">("name");
  const [page, setPage] = useState(0);
  const [group, setGroup] = useState("student");
  const [temp, setTemp] = useState("");
  const load = () => api("profiles").then(setNumbers);
  useEffect(() => { load(); }, []);
  const run = (job: Promise<void>) => job.then(async () => { setEdit(null); setError(""); await reload(); await load(); }).catch(e => setError(e.message));
  const shown = users.filter(u => (group === "all" || u.role === group) && `${u.name} ${u.email} ${u.role} ${numbers[u.id] ?? ""}`.toLowerCase().includes(find.toLowerCase()));
  const pages = Math.max(1, Math.ceil(shown.length / 10)), at = Math.min(page, pages - 1);
  shown.sort((a, b) => String(a[sort]).localeCompare(String(b[sort])));
  return <div className="card">
    <h3>Accounts</h3><a href="/api/reports/audit">Download audit log (Excel)</a>
    <p><input className="search" placeholder="Search name, email, role or number" aria-label="Search accounts" value={find} onChange={e => setFind(e.target.value)} /></p>
    <p className="tabs">{[["student", "Students"], ["lecturer", "Lecturers"], ["hod", "Heads of department"], ["admin", "Administrators"], ["all", "All"]].map(([k, l]) =>
      <button key={k} aria-pressed={group === k} onClick={() => { setGroup(k); setPage(0); }}>{l} ({users.filter(u => k === "all" || u.role === k).length})</button>)}</p>
    {group === "student" && <AddStudents done={async () => { await reload(); await load(); }} />}
    {["lecturer", "hod"].includes(group) && <Csv key={group} kind={`${group}s`} done={async () => { await reload(); await load(); }} />}
    {temp && <p role="status" className="badge">{temp} <button className="ghost" onClick={() => setTemp("")}>Close</button></p>}
    {error && <p role="alert">{error}</p>}
    {edit && <form className="card" onSubmit={e => { e.preventDefault(); run(send(`users/${edit.id}`, json("PUT", Object.fromEntries(new FormData(e.currentTarget))))); }} key={edit.id}>
      <h3>Edit account</h3>
      <label>Name<input name="name" defaultValue={edit.name} required /></label>
      <label>Email<input name="email" type="email" defaultValue={edit.email} required /></label>
      <label>Role<select name="role" defaultValue={edit.role}>{["student", "lecturer", "hod", "admin"].map(r => <option key={r}>{r}</option>)}</select></label>
      <label>Registration or staff number<input name="reg_no" maxLength={20} required={edit.role !== "admin"} defaultValue={numbers[edit.id] ?? ""} /></label>
      <button>Save changes</button><button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button>
    </form>}
    <table><thead><tr><th><button className="sort" onClick={() => setSort("name")}>Name</button></th><th>Number</th><th><button className="sort" onClick={() => setSort("email")}>Email</button></th><th><button className="sort" onClick={() => setSort("role")}>Role</button></th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>{shown.slice(at * 10, at * 10 + 10).map(u => <tr key={u.id}><td><span className="who"><Avatar id={u.id} name={u.name} size={34} />{u.name}</span></td><td>{numbers[u.id] ?? ""}</td><td>{u.email}</td><td>{u.role}</td>
        <td><span className={u.active ? "badge" : "badge off"}>{u.active ? "Active" : "Inactive"}</span></td>
        <td><button className="ghost" onClick={() => setEdit(u)}>Edit</button>{" "}
          {u.id !== me && <button className="ghost" onClick={async () => {
            if (!confirm(`Reset the password of ${u.name}?`)) return;
            const r = await fetch(`/api/users/${u.id}/reset`, { method: "POST" });
            const d = await r.json().catch(() => ({}));
            if (r.ok) setTemp(`Temporary password for ${u.name}: ${d.temporary_password} (sign in with ${numbers[u.id] ?? u.email})`); else setError("Password was not reset");
          }}>Reset password</button>}{" "}
          {u.id !== me && <button className="ghost" onClick={() => confirm(`${u.active ? "Deactivate" : "Activate"} ${u.name}?`) && run(send(`users/${u.id}/active`, json("POST", { active: !u.active })))}>{u.active ? "Deactivate" : "Activate"}</button>}</td></tr>)}</tbody></table>
    <p className="actions"><button className="ghost" disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button><span>Page {at + 1} of {pages}</span><button className="ghost" disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next</button></p>
  </div>;
}

export function StudentCard() {
  const [p, setP] = useState<Row | null>(null);
  useEffect(() => { api("my/profile").then(setP); }, []);
  if (!p) return null;
  return <div className="grid">{[["Registration number", p.reg_no], ["Programme", p.programme], ["Department", p.department], ["Academic year", p.year]].map(([label, v]) =>
    <div key={label} className="card"><small>{label}</small><b>{v || "Not set"}</b></div>)}</div>;
}
