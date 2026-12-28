"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";

type Row = Record<string, any>;
async function send(path: string, method: string, body?: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again"); }
}

export function useNotifications(key: string) {
  const [rows, setRows] = useState<Row[]>([]);
  const load = () => api("notifications").then(setRows).catch(() => {});
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [key]);
  return [rows, load] as const;
}

export function Notifications({ rows, reload }: { rows: Row[]; reload: () => void }) {
  return <div className="card">
    <button className="ghost" onClick={async () => { await api("notifications/read", {}); reload(); }}>Mark all as read</button>
    {rows.length === 0 && <p>No notifications yet.</p>}
    {rows.map(n => <a key={n.id} className="line" href={`#${n.link}`}>{!n.read && <span className="badge">New</span>}<span>{n.text}</span></a>)}
  </div>;
}

export function Steps({ exam, role, reload }: { exam: Row; role: string; reload: () => void }) {
  const [error, setError] = useState("");
  const run = (action: string) => {
    const comment = action === "return" ? prompt("What needs correcting?") : "";
    if (comment === null) return;
    send(`exams/${exam.id}/workflow`, "POST", { action, comment }).then(() => { setError(""); reload(); }).catch(e => setError(e.message));
  };
  return <p>
    {error && <span role="alert">{error}</span>}
    {exam.comment && <span>Reviewer comment: {exam.comment} </span>}
    {role === "lecturer" && ["draft", "returned"].includes(exam.status) && <button onClick={() => run("submit")}>Submit for approval</button>}
    {role === "lecturer" && exam.status === "approved" && <button onClick={() => run("publish")}>Publish examination</button>}
    {role === "hod" && exam.status === "submitted" && <><button onClick={() => run("approve")}>Approve examination</button> <button className="ghost" onClick={() => run("return")}>Return</button></>}
  </p>;
}

export function Bank({ bank, reload }: { bank: Row[]; reload: () => void }) {
  const [find, setFind] = useState("");
  const [edit, setEdit] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const run = (job: Promise<void>) => job.then(() => { setEdit(null); setError(""); reload(); }).catch(e => setError(e.message));
  return <details><summary>Question bank ({bank.length})</summary>
    <input className="search" placeholder="Search questions or type" aria-label="Search questions" value={find} onChange={e => setFind(e.target.value)} />
    {error && <p role="alert">{error}</p>}
    {edit && <form key={edit.id} className="card" onSubmit={e => { e.preventDefault(); run(send(`questions/${edit.id}`, "PUT", { kind: edit.kind, ...Object.fromEntries(new FormData(e.currentTarget)) })); }}>
      <label>Question<textarea name="text" defaultValue={edit.text} required /></label>
      <label>Options separated by ;<input name="options" defaultValue={edit.options} /></label>
      <label>Correct answer<input name="answer" defaultValue={edit.answer} /></label>
      <label>Marks<input name="marks" type="number" step="0.5" defaultValue={edit.marks} required /></label>
      <button>Save question</button><button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button>
    </form>}
    {bank.filter(q => `${q.text} ${q.kind}`.toLowerCase().includes(find.toLowerCase())).map(q => <details key={q.id}>
      <summary>{q.text} ({q.kind}, {q.marks})</summary>
      {q.options && <div>{q.options.split(";").map((o: string, k: number) => <div key={k}><b>{"ABCDEFGH"[k]}.</b> {o}</div>)}</div>}<p>Answer: {q.answer || "Marked by lecturer"}</p>
      <button className="ghost" onClick={() => setEdit(q)}>Edit</button>{" "}
      <button className="ghost" onClick={() => confirm("Delete this question?") && run(send(`questions/${q.id}`, "DELETE"))}>Delete</button>
    </details>)}
  </details>;
}
