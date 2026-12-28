"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";
import { Csv } from "./bulk";
import { toast } from "./kit";

type Row = Record<string, any>;
const LEVELS = [["Certificate", "Certificate"], ["Diploma", "Diploma"], ["Bachelor", "Bachelor's Degree"], ["Masters", "Master's"], ["PhD", "PhD"]];

export function Programmes() {
  const [data, setData] = useState<Row | null>(null);
  const [level, setLevel] = useState("Bachelor");
  const [pid, setPid] = useState(0);
  const [year, setYear] = useState("");
  const [error, setError] = useState("");
  const load = () => Promise.all(["programmes", "departments", "courses", "curriculum", "public/institution"].map(p => api(p)))
    .then(([programmes, departments, courses, curriculum, info]) => { setData({ programmes, departments, courses, curriculum }); setYear(y => y || info.current_year || ""); });
  useEffect(() => { load(); }, []);
  if (!data) return <p>Loading</p>;
  const programme = data.programmes.find((p: Row) => p.id === pid);
  const mine = data.curriculum.filter((x: Row) => x.programme_id === pid);
  const terms = Array.from(new Set<string>(mine.map((x: Row) => `${x.year_of_study}-${x.semester}`))).sort();
  const course = (id: number) => data.courses.find((c: Row) => c.id === id) ?? {};
  async function open(y: number, semester: number) {
    try { const r = await api(`programmes/${pid}/open`, { academic_year: year, year_of_study: y, semester }); setError(""); toast(`${r.opened} courses opened for students`); }
    catch (e) { setError((e as Error).message); }
  }
  if (!programme) return <>
    <p className="tabs">{LEVELS.map(([k, label]) => <button key={k} aria-pressed={level === k} onClick={() => setLevel(k)}>{label} ({data.programmes.filter((p: Row) => p.level === k).length})</button>)}</p>
    <div className="grid">{data.programmes.filter((p: Row) => p.level === level).map((p: Row) => <button key={p.id} className="card course" onClick={() => setPid(p.id)}>
      <b>{p.name}</b><span>{data.curriculum.filter((x: Row) => x.programme_id === p.id).length} courses</span></button>)}</div>
    <div className="card"><h3>New {LEVELS.find(l => l[0] === level)![1]} programme</h3>
      {data.departments.length === 0 ? <p>Add a faculty and a department in <a href="#setup">University Setup</a> first.</p>
        : <Form key={level} action="Create programme" fields={[["name", "Programme name"], ["department_id", "Department", data.departments.map((d: Row) => [d.id, d.name])]]}
          onSend={async d => { await api("programmes", { ...d, level }); await load(); }} />}</div>
  </>;
  return <>
    <p className="actions"><button className="ghost" onClick={() => { setPid(0); setError(""); }}>Back to programmes</button><h3>{programme.name}</h3></p>
    <div className="card"><h3>Step 1: add the courses of this programme</h3>
      <Form action="Add course" fields={[["code", "Course code"], ["name", "Course name"], ["credits", "Credits", "number"], ["year_of_study", "Year of study", "number"], ["semester", "Semester", "number"]]}
        onSend={async d => { await api(`programmes/${pid}/courses`, d); await load(); }} />
      <p>Or upload all courses of this programme at once:</p>
      <Csv kind="programme_courses" query={`&programme_id=${pid}`} done={load} /></div>
    <div className="card"><h3>Promote a whole class to the next year</h3>
      <div className="actions">{[1, 2, 3, 4, 5].map(y => <button key={y} className="ghost" onClick={async () => {
        if (!confirm(`Move ALL Year ${y} students of ${programme.name} to Year ${y + 1}? Promote the highest year first.`)) return;
        try { const r = await api(`programmes/${pid}/promote/${y}`, {}); toast(`${r.promoted} students promoted`); } catch (e) { setError((e as Error).message); }
      }}>Year {y} → {y + 1}</button>)}</div></div>
    <div className="card"><h3>Step 2: open a semester for students</h3>
      <label>Academic year<input value={year} placeholder="2026/2027" onChange={e => setYear(e.target.value)} /></label>
      {error && <p role="alert">{error}</p>}</div>
    {terms.length === 0 && <div className="card">No courses yet.</div>}
    {terms.map(t => { const [y, sem] = t.split("-").map(Number); return <div key={t} className="card">
      <h3>Year {y}, Semester {sem}</h3>
      <table><tbody>{mine.filter((x: Row) => x.year_of_study === y && x.semester === sem).map((x: Row) => <tr key={x.course_id}><td>{course(x.course_id).code}</td><td>{course(x.course_id).name}</td><td>{course(x.course_id).credits} credits</td>
        <td><button className="ghost" onClick={async () => { if (!confirm("Remove this course from the programme?")) return; await fetch(`/api/curriculum/${pid}/${x.course_id}`, { method: "DELETE" }); load(); }}>Remove</button></td></tr>)}</tbody></table>
      <button onClick={() => open(y, sem)}>Open these courses for {year || "the academic year"}</button>
    </div>; })}
  </>;
}
