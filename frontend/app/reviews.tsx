"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";

type Row = Record<string, any>;
async function call(path: string, method: string, body: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again"); }
}

export function Reviews({ role, courses }: { role: string; courses: Row[] }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState("");
  const load = () => api("reviews").then(setRows).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const act = (id: number, action: string) => {
    const response = action === "reopen" ? (confirm("Reopen these results for correction?") ? "" : null) : prompt("Explain your decision");
    if (response === null) return;
    call(`reviews/${id}/decision`, "POST", { action, response }).then(() => { setError(""); load(); }).catch(e => setError(e.message));
  };
  return <>
    {(role === "student" || role === "lecturer") && courses.length > 0 && <div className="card"><h3>{role === "student" ? "Request a review of a published result" : "Ask the administrator to reopen results"}</h3>
      <Form action="Send request" fields={[["course", "Course", courses.map(c => [c.id, c.label])], ["reason", "Reason (at least 10 characters)"]]}
        onSend={async d => { await call(`offerings/${d.course}/reviews`, "POST", { reason: d.reason }); await load(); }} /></div>}
    <div className="card"><h3>Review requests</h3>
      {error && <p role="alert">{error}</p>}
      {rows.length === 0 && <p>No requests.</p>}
      {rows.map(r => <div key={r.id} className="line">
        <span className="badge">{r.status}</span><b>{r.course}</b><span>{r.student}</span><span>{r.reason}</span>{r.response && <span>Reply: {r.response}</span>}
        {role === "lecturer" && r.status === "open" && <><button onClick={() => act(r.id, "escalate")}>Send to admin</button><button className="ghost" onClick={() => act(r.id, "reject")}>Reject</button></>}
        {role === "admin" && r.status === "escalated" && <button onClick={() => act(r.id, "reopen")}>Reopen results</button>}
      </div>)}</div>
  </>;
}

export function Correction({ offering, exams }: { offering: number; exams: Row[] }) {
  const [students, setStudents] = useState<Row[]>([]);
  useEffect(() => { api(`offerings/${offering}/assessments`).then(d => setStudents(d.students)); }, []);
  if (!exams.length) return null;
  return <div className="card"><h3>Correct an examination mark</h3>
    <p>CA marks are corrected in the Assessment tab. When done, submit the results to the HOD again.</p>
    <Form action="Save correction" fields={[["exam_id", "Examination", exams.map(e => [e.id, `${e.title} (out of ${e.total})`])], ["student_id", "Student", students.map(x => [x.id, x.name])], ["score", "Correct score", "number"], ["reason", "Reason"]]}
      onSend={async d => { await call(`offerings/${offering}/corrections/exam`, "PUT", d); }} />
  </div>;
}
