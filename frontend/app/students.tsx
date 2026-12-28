"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";
import { Csv } from "./bulk";

type Row = Record<string, any>;
export function AddStudents({ done }: { done: () => Promise<void> }) {
  const [data, setData] = useState<Row[][] | null>(null);
  const [faculty, setFaculty] = useState(0);
  const [programme, setProgramme] = useState(0);
  const [year, setYear] = useState(1);
  const [note, setNote] = useState("");
  useEffect(() => { Promise.all(["faculties", "departments", "programmes"].map(p => api(p))).then(setData); }, []);
  if (!data) return <p>Loading</p>;
  const [faculties, departments, programmes] = data;
  const list = programmes.filter(p => departments.some(d => d.id === p.department_id && d.faculty_id === faculty));
  return <div className="card">
    <h3>Add students to a programme</h3>
    <div className="actions">
      <label>Faculty<select value={faculty} onChange={e => { setFaculty(Number(e.target.value)); setProgramme(0); }}><option value={0}>Choose</option>{faculties.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
      <label>Programme<select value={programme} disabled={!faculty} onChange={e => setProgramme(Number(e.target.value))}><option value={0}>Choose</option>{list.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
      <label>Year of study<select value={year} onChange={e => setYear(Number(e.target.value))}>{[1, 2, 3, 4, 5, 6, 7].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
    </div>
    {!faculties.length && <p>Add faculties, departments and programmes in <a href="#setup">University Setup</a> first.</p>}
    {note && <p role="status" className="badge">{note}</p>}
    {programme > 0 && <>
      <Form action="Add student" fields={[["name", "Full name"], ["email", "Email", "email"], ["reg_no", "Registration number"]]} onSend={async d => {
        const made = await api("users", { ...d, role: "student", programme_id: programme, year_of_study: year });
        setNote(`Temporary password for ${made.name}: ${made.temporary_password}`); await done(); }} />
      <p>Or add many students to this programme and year at once:</p>
      <Csv key={`${programme}-${year}`} kind="students" query={`&programme_id=${programme}&year_of_study=${year}`} done={done} />
    </>}
  </div>;
}
