"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";
import { Avatar, PhotoUpload } from "./avatar";
import { NoticeTools } from "./social";

type Row = Record<string, any>;
const when = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", dateStyle: "medium", timeStyle: "short" });
function useList(path: string) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const load = () => api(path).then(setRows);
  useEffect(() => { load(); }, []);
  return [rows, load] as const;
}

export function Announcements({ role, courses }: { role: string; courses: Row[] }) {
  const [rows, load] = useList("announcements");
  const audience: [number, string][] = [...(role === "admin" ? [[0, "Everyone"], [-1, "All students"], [-2, "All lecturers"], [-3, "All heads of department"]] as [number, string][] : []), ...(role === "admin" ? [] : courses.map(c => [c.id, c.label] as [number, string]))];
  return <>
    {role !== "student" && audience.length > 0 && <div className="card"><h3>New announcement</h3>
      <Form action="Post announcement" fields={[["offering_id", "Audience", audience], ["title", "Title"], ["body", "Message"]]} onSend={async d => { await api("announcements", d); await load(); }} /></div>}
    {rows?.length === 0 && <div className="card">No announcements yet.</div>}
    {rows?.map(a => <div key={a.id} className="card"><span className="badge">{a.course}</span><h3>{a.title}</h3><p>{a.body}</p><small>{a.by}, {when(a.at)}</small>{a.can_edit && <NoticeTools notice={a} done={load} />}</div>)}
  </>;
}

export function Upcoming() {
  const [rows] = useList("upcoming");
  if (!rows) return <p>Loading</p>;
  return <div className="card">{rows.length === 0 && "Nothing scheduled ahead."}
    {rows.map((x, i) => <a key={i} className="line" href={`#courses-${x.offering}-${x.tab}`}>
      <b>{x.title}</b><span className="badge">{x.what}</span><span>{x.course}</span><span>{when(x.at)}</span></a>)}</div>;
}

export function Performance({ role }: { role: string }) {
  const [rows] = useList("performance");
  if (!rows) return <p>Loading</p>;
  if (!rows.length) return <div className="card">Charts appear once results are {role === "student" ? "published" : "submitted and approved"}.</div>;
  return <div className="grid two">{rows.map(r => <div key={r.course} className="card">
    <h3>{r.course}</h3>
    {[[role === "student" ? "Your total" : "Average mark", r.average, "%"], ...(role === "student" ? [] : [["Pass rate", r.passed, "%"]])].map(([label, v, unit]) =>
      <div key={label}><small>{label}: {v}{unit}</small><div className="meter"><i style={{ width: `${v}%` }} /></div></div>)}
    <p>{Object.entries(r.grades).map(([g, n]) => <span key={g} className="badge" style={{ marginRight: 6 }}>{role === "student" ? `Grade ${g}` : `${g}: ${n}`}</span>)}</p>
  </div>)}</div>;
}

export function Profile({ user, signOut }: { user: Row; signOut: () => void }) {
  return <div className="grid two">
    <div className="card"><Avatar id={user.id} name={user.name} size={110} /><PhotoUpload /><h3>{user.name}</h3><p>{user.email}</p><span className="badge">{user.role}</span>
      <p><button className="ghost" onClick={signOut}>Sign out</button></p></div>
    <div className="card"><h3>Change password</h3>
      <p>Use 12+ characters with upper case, lower case, a digit and a symbol.</p>
      <Form action="Update password" fields={[["current", "Current password", "password"], ["new", "New password", "password"], ["confirm", "Confirm new password", "password"]]} onSend={async d => { await api("password", d); alert("Password updated"); }} /></div>
  </div>;
}
