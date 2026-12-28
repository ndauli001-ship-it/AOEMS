"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";

type Row = Record<string, any>;
const LABEL: Row = { hod: ["amber", "With HOD"], admin: ["amber", "With Admin"], open: ["blue", "Window open"], entered: ["amber", "HOD to confirm"], done: ["green", "✔ Done"], rejected: ["red", "Rejected"], closed: ["grey", "Window closed"] };

export function LateMarks({ role, courses }: { role: string; courses: Row[] }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [course, setCourse] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const load = () => api("late-marks").then(setRows).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const run = (job: Promise<unknown>) => job.then(() => { setError(""); load(); }).catch(e => setError(e.message));
  const decide = (r: Row, action: string) => {
    const days = action === "open" ? prompt("Keep the window open for how many days?", "7") : "7";
    const note = action === "reject" ? prompt("Why is it rejected?") : "";
    if (days === null || note === null) return;
    run(api(`late-marks/${r.id}/decision`, { action, days: Number(days), note }));
  };
  const enter = async (id: number, d: Row) => {
    const res = await fetch(`/api/late-marks/${id}/marks`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) });
    if (!res.ok) throw new Error((await res.json()).detail);
    await load();
  };
  return <>
    <div className="exam-card"><b>Missing marks from a published result</b><p>Lecturer asks → HOD forwards → Admin opens a window → Lecturer enters the marks → HOD confirms.</p></div>
    {role === "lecturer" && <div className="card"><h3>New request</h3>
      <label>Course<select value={course?.id ?? ""} onChange={e => setCourse(courses.find(c => c.id === Number(e.target.value)) ?? null)}><option value="">Choose</option>{courses.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}</select></label>
      {course && <Form key={course.id} action="Send to HOD" fields={[["student_id", "Student", course.roll.map((x: Row) => [x.id, `${x.name} ${x.reg_no}`])], ["reason", "Reason (at least 10 characters)"]]}
        onSend={async d => { await api("late-marks", { ...d, offering_id: course.id }); await load(); }} />}</div>}
    {error && <p role="alert">{error}</p>}
    {rows.length === 0 && <div className="exam-card">No requests.</div>}
    {rows.map(r => <div key={r.id} className="exam-card">
      <div className="exam-head"><h3>{r.student}</h3><span className={`chip ${LABEL[r.status][0]}`}>{LABEL[r.status][1]}</span></div>
      <p>{r.course}. {r.reason}{r.note && ` Reply: ${r.note}`}{r.ca !== null && ` Marks: CA ${r.ca}, UE ${r.ue}.`}{r.status === "open" && ` Open until ${new Date(r.until + "Z").toLocaleDateString("en-GB")}.`}</p>
      {role === "lecturer" && r.status === "open" && <Form action="Send marks to HOD" fields={[["ca", `CA out of ${r.ca_max}`, "number"], ["ue", `UE out of ${100 - r.ca_max}`, "number"]]} onSend={d => enter(r.id, d)} />}
      <p className="actions">
        {role === "hod" && r.status === "hod" && <button onClick={() => decide(r, "forward")}>Forward to Admin</button>}
        {role === "admin" && r.status === "admin" && <button onClick={() => decide(r, "open")}>Open window</button>}
        {role === "hod" && r.status === "entered" && <button onClick={() => decide(r, "confirm")}>Confirm marks</button>}
        {((role === "hod" && ["hod", "entered"].includes(r.status)) || (role === "admin" && r.status === "admin")) && <button className="ghost" onClick={() => decide(r, "reject")}>Reject</button>}
      </p>
    </div>)}
  </>;
}

// Previous semesters, grouped by academic year and then semester.
export function Semesters({ courses, card }: { courses: Row[]; card: (c: Row) => React.ReactNode }) {
  const [pick, setPick] = useState("");
  const past = courses.filter(c => !c.current);
  const years = Array.from(new Set<string>(past.map(c => c.year))).sort().reverse();
  if (!past.length) return null;
  return <>
    <h3>Previous semesters</h3>
    {years.map(y => <div key={y} className="year-row"><b>{y}</b>
      {Array.from(new Set<number>(past.filter(c => c.year === y).map(c => c.semester))).sort().map(n =>
        <button key={n} className={pick === `${y}|${n}` ? "" : "ghost"} onClick={() => setPick(pick === `${y}|${n}` ? "" : `${y}|${n}`)}>Semester {n}</button>)}</div>)}
    <div className="grid">{past.filter(c => `${c.year}|${c.semester}` === pick).map(card)}</div>
  </>;
}
