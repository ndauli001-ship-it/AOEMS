"use client";
import { useEffect, useState, type ReactNode } from "react";
import { CheckCircle2, X } from "lucide-react";
import { api } from "./ui";

export const toast = (text: string) => dispatchEvent(new CustomEvent("toast", { detail: text }));

export function Toasts() {
  const [text, setText] = useState("");
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const show = (e: Event) => { setText((e as CustomEvent).detail); clearTimeout(timer); timer = setTimeout(() => setText(""), 3500); };
    addEventListener("toast", show);
    return () => removeEventListener("toast", show);
  }, []);
  return <div role="status" className={text ? "toast show" : "toast"}>{text && <><CheckCircle2 size={20} />{text}</>}</div>;
}

export function Modal({ label, title, children }: { label: ReactNode; title: string; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    addEventListener("keydown", esc);
    return () => removeEventListener("keydown", esc);
  }, []);
  return <>
    <button onClick={() => setOpen(true)}>{label}</button>
    {open && <div className="overlay"><div className="modal" role="dialog" aria-modal="true" aria-label={title}>
      <header><h3>{title}</h3><button className="ghost" aria-label="Close" onClick={() => setOpen(false)}><X size={16} /></button></header>
      {children(() => setOpen(false))}
    </div></div>}
  </>;
}

type Row = Record<string, any>;
export function Overview({ admin, users, courses, notes }: { admin: boolean; users: Row[]; courses: Row[]; notes: Row[] }) {
  const [next, setNext] = useState<Row[]>([]);
  useEffect(() => { api("upcoming").then(setNext).catch(() => {}); }, []);
  const roles = [["student", "#4f46e5"], ["lecturer", "#0ea5e9"], ["hod", "#f59e0b"], ["admin", "#10b981"]].map(([r, c]) => ({ r, c, n: users.filter(u => u.role === r).length }));
  let at = 0;
  const ring = roles.map(x => `${x.c} ${at}% ${(at += (100 * x.n) / (users.length || 1))}%`).join(",");
  const sized = courses.filter(c => c.students);
  const max = Math.max(1, ...sized.map(c => c.students.length));
  return <div className="grid two">
    {admin && <div className="card"><h3>Users by role</h3><div className="donutrow">
      <div className="donut" style={{ background: `conic-gradient(${ring})` }}><span><b>{users.length}</b>users</span></div>
      <ul className="legend">{roles.map(x => <li key={x.r}><i style={{ background: x.c }} />{x.r}<b>{x.n}</b></li>)}</ul></div></div>}
    {sized.length > 0 && <div className="card"><h3>Students per course</h3>
      {sized.slice(0, 6).map(c => <div key={c.id}><small>{c.label}: {c.students.length}</small><div className="meter"><i style={{ width: `${(100 * c.students.length) / max}%` }} /></div></div>)}</div>}
    <div className="card"><h3>Coming up</h3>{next.length === 0 && <p>Nothing scheduled.</p>}
      {next.slice(0, 5).map((x, i) => <a key={i} className="line" href={`#courses-${x.offering}-${x.tab}`}><b>{x.title}</b><span className="badge">{x.what}</span><span>{new Date(x.at + "Z").toLocaleDateString("en-GB", { timeZone: "Africa/Dar_es_Salaam" })}</span></a>)}</div>
    <div className="card"><h3>Recent activity</h3>{notes.length === 0 && <p>No recent activity.</p>}
      {notes.slice(0, 5).map(n => <a key={n.id} className="line" href={`#${n.link}`}>{n.text}</a>)}</div>
  </div>;
}
