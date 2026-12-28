"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { TypeAnswer } from "./typed";
import { ConfirmUpload } from "./tasks";

type Row = Record<string, any>;
const TYPES = ["Assignment", "Quiz", "Test", "Practical", "Individual Project", "Group Project", "Presentation", "Class Exercise", "Take-home Test", "Other"];
const when = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", dateStyle: "medium", timeStyle: "short" });

async function send(path: string, method: string, body?: object | FormData) {
  const form = body instanceof FormData;
  const r = await fetch("/api/" + path, { method, headers: body && !form ? { "Content-Type": "application/json" } : undefined, body: form ? body : body && JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again");
  return d;
}
const Files = ({ path }: { path: string }) => <><a href={`/api/${path}?view=1`} target="_blank" rel="noopener">View PDF</a><a href={`/api/${path}`}>Download</a></>;

function NewWork({ offering, done, fail }: { offering: number; done: () => void; fail: (m: string) => void }) {
  const [open, setOpen] = useState(false);
  if (!open) return <p><button onClick={() => setOpen(true)}>New quiz or assignment</button></p>;
  return <form className="exam-card work-form" onSubmit={async e => {
    e.preventDefault();
    const data = new FormData(e.currentTarget), file = data.get("file") as File;
    data.delete("file");
    try {
      const made = await send(`offerings/${offering}/assessments`, "POST", Object.fromEntries(data));
      if (file?.size) { const body = new FormData(); body.append("file", file); await send(`assessments/${made.id}/question-file`, "POST", body); }
      setOpen(false); fail(""); done();
    } catch (x) { fail((x as Error).message); done(); }
  }}>
    <h3>New quiz or assignment</h3>
    <div className="facts">
      <label>Type<select name="kind">{TYPES.map(t => <option key={t}>{t}</option>)}</select></label>
      <label>Title<input name="title" required minLength={2} /></label>
      <label>Total marks<input name="max_marks" type="number" step="0.5" min="0.5" required /></label>
      <label>Deadline<input name="deadline" type="datetime-local" required /></label>
      <label>How students answer<select name="mode"><option value="Type">Type in the system (no pasting)</option><option value="Upload">Upload a PDF</option></select></label>
    </div>
    <label>Question<textarea name="instructions" rows={6} maxLength={4000} placeholder="Write the question or instructions here" /></label>
    <label>Attach question paper (PDF, optional)<input name="file" type="file" accept="application/pdf" /></label>
    <p className="actions"><button>Give to students</button><button type="button" className="ghost" onClick={() => setOpen(false)}>Cancel</button></p>
  </form>;
}

function Marking({ a, students, locked, done }: { a: Row; students: Row[]; locked: boolean; done: () => void }) {
  const [open, setOpen] = useState(false);
  const [who, setWho] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const work = (id: number) => ({ typed: a.typed.find((x: Row) => x.student_id === id), files: a.submissions.filter((x: Row) => x.student_id === id), mark: a.marks.find((x: Row) => x.student_id === id) });
  const count = students.filter(x => work(x.id).typed || work(x.id).files.length).length;
  const current = who && work(who.id);
  return <>
    <button className="ghost" onClick={() => setOpen(!open)}>Submissions ({count} of {students.length})</button>
    {open && <table><thead><tr><th>Student</th><th>Status</th><th>Mark</th><th></th></tr></thead><tbody>{students.map(x => {
      const w = work(x.id), sent = w.typed || w.files.length;
      return <tr key={x.id}><td>{x.name}</td><td><span className={sent ? "chip green" : "chip grey"}>{sent ? "Submitted" : "Not submitted"}</span></td><td>{w.mark ? `${w.mark.score} / ${a.max_marks}` : "-"}</td>
        <td><button onClick={() => { setWho(x); setError(""); }}>Mark</button></td></tr>;
    })}</tbody></table>}
    {who && current && <div className="overlay"><div className="modal wide" role="dialog" aria-modal="true">
      <header><h3>{who.name}: {a.title}</h3><button className="ghost" onClick={() => setWho(null)}>Close</button></header>
      {current.typed && <><small>Typed answer, submitted {when(current.typed.at)}</small><div className="paper-sheet">{current.typed.text}</div></>}
      {current.files.map((f: Row) => <p key={f.id}>{f.filename}, {when(f.at)}<br /><Files path={`submissions/${f.id}/file`} /></p>)}
      {!current.typed && !current.files.length && <p>Nothing was submitted.</p>}
      <form key={who.id} onSubmit={e => {
        e.preventDefault();
        const d = Object.fromEntries(new FormData(e.currentTarget));
        send(`assessments/${a.id}/marks/${who.id}`, "PUT", { score: Number(d.score), feedback: d.feedback }).then(() => { setWho(null); done(); }).catch(x => setError(x.message));
      }}>
        <label>Mark out of {a.max_marks}<input name="score" type="number" step="0.5" min="0" max={a.max_marks} defaultValue={current.mark?.score} disabled={locked} required /></label>
        <label>Feedback to student<textarea name="feedback" rows={3} defaultValue={current.mark?.feedback} disabled={locked} maxLength={2000} /></label>
        {error && <p role="alert">{error}</p>}
        <button disabled={locked}>Save mark</button>
      </form>
    </div></div>}
  </>;
}

export function CA({ offering, role }: { offering: number; role: string }) {
  const [data, setData] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<{ id: number; file: File } | null>(null);
  const load = () => api(`offerings/${offering}/assessments`).then(setData).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const run = (job: Promise<unknown>) => job.then(() => { setError(""); load(); }).catch(e => setError(e.message));
  if (!data) return <p>{error || "Loading"}</p>;
  const lecturer = role === "lecturer", student = role === "student";
  const total = data.items.reduce((n: number, a: Row) => n + a.max_marks, 0);
  return <div>
    <h4 className="group">Quizzes, assignments and other work <span className="badge">CA {total} of {data.ca_max ?? "?"}</span></h4>
    <p><small>CA adds up the work listed here. An online examination counts only after the lecturer presses Add to CA.</small></p>
    {error && <p role="alert">{error}</p>}
    {lecturer && <NewWork offering={offering} done={load} fail={setError} />}
    {data.items.length === 0 && <div className="exam-card">Nothing has been given yet.</div>}
    {data.items.map((a: Row) => {
      const closed = new Date(a.deadline + "Z") <= new Date(), locked = !lecturer || (a.released && !data.correcting);
      const sent = a.typed[0] || a.submissions[0];
      const reason = () => prompt("Why are you unreleasing these marks?");
      return <article key={a.id} className="exam-card">
        <div className="exam-head"><div><h3>{a.title}</h3><small>{a.kind}</small></div>
          <span className={a.released ? "chip blue" : closed ? "chip grey" : "chip green"}>{a.released ? "Marks released" : closed ? "Closed" : "Open"}</span></div>
        <div className="facts"><div><small>Deadline</small><b>{when(a.deadline)}</b></div><div><small>Total marks</small><b>{a.max_marks}</b></div>
          <div><small>Answer by</small><b>{a.mode === "Type" ? "Typing" : "Uploading a file"}</b></div></div>
        {(a.instructions || a.question_file) && <div className="question-box"><small>Question</small>{a.instructions && <p>{a.instructions}</p>}{a.question_file && <p><Files path={`assessments/${a.id}/question-file`} /></p>}</div>}
        {student && <>
          {sent && <p><span className="chip green">Submitted {when(sent.at)}</span></p>}
          {a.mode === "Type" ? <TypeAnswer assessment={a} done={load} />
            : <>{a.submissions.map((f: Row) => <p key={f.id}>{f.filename}<br /><Files path={`submissions/${f.id}/file`} /></p>)}
              {!closed && !a.released ? <label className="drop">{sent ? "Replace your work" : "Upload your work"} {a.mode ? "(PDF only)" : ""}<input type="file" accept={a.mode ? "application/pdf" : undefined} onChange={e => {
                const f = e.target.files?.[0];
                if (!f) return;
                setPending({ id: a.id, file: f }); e.target.value = "";
              }} /></label> : <p>Submissions are closed.</p>}</>}
          {pending?.id === a.id && <ConfirmUpload key={pending!.file.name + pending!.file.size} file={pending!.file} onCancel={() => setPending(null)} onConfirm={() => {
            const body = new FormData(); body.append("file", pending!.file);
            run(send(`assessments/${a.id}/submission`, "POST", body).then(() => setPending(null)));
          }} />}
          {a.marks[0] ? <div className="score">{a.marks[0].score} <span>/ {a.max_marks}</span>{a.marks[0].feedback && <p>{a.marks[0].feedback}</p>}</div> : sent && <div className="waiting">Waiting for marks.</div>}
        </>}
        {!student && <div className="exam-actions">
          <Marking a={a} students={data.students} locked={locked} done={load} />
          {lecturer && a.released && <button className="ghost" onClick={() => { const r = reason(); if (r) run(send(`assessments/${a.id}/unrelease`, "POST", { reason: r })); }}>Unrelease marks</button>}
          {lecturer && !a.released && <><button onClick={() => confirm("Release marks to students?") && run(send(`assessments/${a.id}/release`, "POST"))}>Release marks</button>
            <button className="ghost" onClick={() => confirm("Delete this work?") && run(send(`assessments/${a.id}`, "DELETE"))}>Delete</button>
            <label>Import marks from Excel (email, score)<input type="file" accept=".xlsx" onChange={e => {
              const f = e.target.files?.[0];
              if (!f) return;
              const body = new FormData(); body.append("file", f);
              run(send(`assessments/${a.id}/import`, "POST", body)); e.target.value = "";
            }} /></label></>}
        </div>}
      </article>;
    })}
  </div>;
}
