"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { Avatar } from "./avatar";

type Row = Record<string, any>;
async function call(path: string, method: string, body?: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "That did not work"); }
}

export function NoticeTools({ notice, done }: { notice: Row; done: () => void }) {
  const [open, setOpen] = useState(false);
  return <>
    <p className="actions"><button className="ghost" onClick={() => setOpen(!open)}>Edit</button>
      <button className="ghost" onClick={() => confirm("Delete this announcement?") && call(`announcements/${notice.id}`, "DELETE").then(done)}>Delete</button></p>
    {open && <form onSubmit={e => { e.preventDefault(); call(`announcements/${notice.id}`, "PUT", Object.fromEntries(new FormData(e.currentTarget))).then(() => { setOpen(false); done(); }); }}>
      <input name="title" aria-label="Title" defaultValue={notice.title} required minLength={3} /><textarea name="body" aria-label="Message text" defaultValue={notice.body} required minLength={3} /><button>Save changes</button></form>}
  </>;
}

export function Chat() {
  const [people, setPeople] = useState<Row[]>([]);
  const [who, setWho] = useState<Row | null>(null);
  const [messages, setMessages] = useState<Row[]>([]);
  const [text, setText] = useState("");
  const [find, setFind] = useState("");
  const [error, setError] = useState("");
  const load = async () => {
    try { setPeople(await api("chat")); if (who) setMessages(await api(`chat/${who.id}`)); setError(""); }
    catch (e) { setError((e as Error).message); setMessages([]); }
  };
  useEffect(() => { setMessages([]); load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, [who?.id]);
  return <div className="chat">
    <div className="card"><input className="search" placeholder="Search people" aria-label="Search people" value={find} onChange={e => setFind(e.target.value)} />
      {people.filter(p => p.name.toLowerCase().includes(find.toLowerCase())).map(p => <button key={p.id} className={who?.id === p.id ? "contact on" : "contact"} onClick={() => setWho(p)}>
        <Avatar id={p.id} name={p.name} size={36} /><span>{p.name}<small>{p.role}</small></span>{p.unread > 0 && <b className="badge">{p.unread}</b>}</button>)}
      {people.length === 0 && <p>No contacts yet.</p>}</div>
    <div className="card">{error && <p role="alert">{error}</p>}
      {!who ? <p>Choose a person to start chatting.</p> : <>
        <h3 className="who"><Avatar key={who.id} id={who.id} name={who.name} />{who.name}</h3>
        <div className="thread">{messages.map(m => <div key={m.id} className={m.mine ? "bubble mine" : "bubble"}>{m.body}<small>{new Date(m.at + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", dateStyle: "short", timeStyle: "short" })}</small></div>)}</div>
        <form onSubmit={e => { e.preventDefault(); if (!text.trim()) return; call(`chat/${who.id}`, "POST", { body: text }).then(() => { setText(""); load(); }).catch(x => setError(x.message)); }}>
          <input aria-label="Message" placeholder="Write a message" maxLength={2000} value={text} onChange={e => setText(e.target.value)} /><button>Send</button></form>
      </>}</div>
  </div>;
}

export function ClassReport({ exam, lecturer, inPlan }: { exam: number; lecturer: boolean; inPlan?: boolean }) {
  const [note, setNote] = useState("");
  return <p className="actions">Class results: <a href={`/api/reports/class/${exam}?view=1`} target="_blank" rel="noopener">View PDF</a><a href={`/api/reports/class/${exam}`}>PDF</a><a href={`/api/reports/class/${exam}?format=xlsx`}>Excel</a>
    {inPlan && <span className="badge">In CA plan</span>}
    {lecturer && !inPlan && <button className="ghost" onClick={() => {
      const max = Number(prompt("Add to CA out of how many marks?"));
      if (max > 0) call(`reports/class/${exam}/to-ca`, "POST", { max_marks: max }).then(() => setNote("Added to CA marks")).catch(e => setNote(e.message));
    }}>Add to CA</button>}{note && <span role="status">{note}</span>}</p>;
}

export function Sheet({ offering }: { offering: number }) {
  const [data, setData] = useState<Row | null>(null);
  useEffect(() => { const load = () => api(`reports/ca-sheet/${offering}`).then(setData); load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, []);
  if (!data) return <p>Loading</p>;
  return <>
    <h3>CA marks sheet</h3>
    <p className="actions"><a href={`/api/reports/ca-sheet/${offering}?format=pdf&view=1`} target="_blank" rel="noopener">View PDF</a><a href={`/api/reports/ca-sheet/${offering}?format=pdf`}>Download PDF</a><a href={`/api/reports/ca-sheet/${offering}?format=xlsx`}>Download Excel</a></p>
    <div style={{ overflowX: "auto" }}><table><thead><tr>{data.header.map((h: string, i: number) => <th key={i}>{h}</th>)}</tr></thead>
      <tbody>{data.rows.map((r: any[], i: number) => <tr key={i}>{r.map((v, n) => <td key={n}>{v}</td>)}</tr>)}</tbody></table></div>
  </>;
}
