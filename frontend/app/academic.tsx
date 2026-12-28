"use client";
import { useEffect, useState } from "react";
import { api, Field, Form } from "./ui";
import { CA } from "./ca";
import { Sheet } from "./social";
import { Plan } from "./plan";
import { Csv, Register } from "./bulk";
import { Exams } from "./exam";
import { Results } from "./results";

type Row = Record<string, any>;
const KINDS = ["faculties", "departments", "programmes", "courses", "offerings", "enrolments"];
const options = (rows: Row[] = [], key = "name") => rows.map(r => [r.id, r[key]] as [number, string]);

async function call(path: string, method: string, body?: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again"); }
}

export function Setup({ users }: { users: Row[] }) {
  const [data, setData] = useState<Record<string, Row[]>>({});
  const [kind, setKind] = useState("faculties");
  const [edit, setEdit] = useState<Row | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { setEdit(null); setError(""); }, [kind]);
  const [years, setYears] = useState<string[]>([]);
  useEffect(() => { api("public/institution").then(i => setYears((i.academic_years ?? "").split(",").map((y: string) => y.trim()).filter(Boolean))); }, []);
  const load = () => Promise.all(KINDS.map(k => api(k))).then(all => setData(Object.fromEntries(KINDS.map((k, i) => [k, all[i]]))));
  useEffect(() => { load(); }, []);
  const role = (r: string) => options(users.filter(u => u.role === r));
  const course = (id: number) => data.courses?.find(c => c.id === id)?.code ?? "";
  const offers = (data.offerings ?? []).map(o => [o.id, `${course(o.course_id)} ${o.academic_year} S${o.semester}`] as [number, string]);
  const name: Field = ["name", "Name"];
  const dept: Field = ["department_id", "Department", options(data.departments)];
  const fields: Record<string, Field[]> = {
    faculties: [name],
    departments: [name, ["faculty_id", "Faculty", options(data.faculties)], ["hod_id", "Head of department", role("hod")]],
    programmes: [name, ["level", "Level", ["Certificate", "Diploma", "Bachelor", "Masters", "PhD"].map(x => [x, x])], dept],
    courses: [["code", "Course code"], name, ["credits", "Credit hours", "number"], dept],
    offerings: [["course_id", "Course", options(data.courses, "code")], ["programme_id", "Programme", options(data.programmes)],
      ["academic_year", "Academic year (2026/2027)", years.length ? years.map(y => [y, y] as [string, string]) : undefined], ["semester", "Semester", "number"], ["year_of_study", "Year of study", "number"]],
    enrolments: [["offering_id", "Course offering", offers], ["student_id", "Student", role("student")]],
  };
  return (
    <div className="card">
      <p className="tabs">{KINDS.map(k => <button key={k} aria-pressed={k === kind} onClick={() => setKind(k)}>{k} ({data[k]?.length ?? 0})</button>)}</p>
      <Form key={kind} action="Save" fields={fields[kind]} onSend={async d => { await api(kind, d); await load(); }} />
      {fields[kind].some(f => Array.isArray(f[2]) && f[2].length === 0) && <p role="alert">Nothing to choose yet in: {fields[kind].filter(f => Array.isArray(f[2]) && f[2].length === 0).map(f => f[1]).join(", ")}. Add it first.</p>}
      <Csv key={"csv" + kind} kind={kind} done={load} />
      {error && <p role="alert">{error}</p>}
      {edit && <div className="card"><h3>Edit record</h3><Form key={kind + edit.id} values={edit} action="Save changes" fields={fields[kind]} onSend={async d => { await call(`${kind}/${edit.id}`, "PUT", d); setEdit(null); await load(); }} /></div>}
      <table><tbody>{data[kind]?.map((r, i) => <tr key={i}>
        <td>{kind === "enrolments" ? `${users.find(u => u.id === r.student_id)?.name}: ${offers.find(x => x[0] === r.offering_id)?.[1]}` : kind === "offerings" ? <a href={`#courses-${r.id}`}>{offers.find(x => x[0] === r.id)?.[1]}</a> : `${r.code ?? ""} ${r.name}`}</td>
        <td>{kind !== "enrolments" && <button className="ghost" onClick={() => setEdit(r)}>Edit</button>}{" "}
          <button className="ghost" onClick={() => confirm("Delete this record?") && call(kind === "enrolments" ? `enrolments/${r.offering_id}/${r.student_id}` : `${kind}/${r.id}`, "DELETE").then(() => { setError(""); load(); }).catch(e => setError(e.message))}>Delete</button></td></tr>)}</tbody></table>
    </div>
  );
}

export function Course({ o, role, tab, staff, users, reload }: { o: Row; role: string; tab: string; staff: Row[]; users: Row[]; reload: () => void }) {
  const manage = role === "admin" || role === "hod";
  if (tab === "plan") return <Plan offering={o.id} role={role} />;
  if (tab === "sheet") return <Sheet offering={o.id} />;
  if (tab === "ca") return <CA offering={o.id} role={role} />;
  if (tab === "exams") return <Exams offering={o.id} role={role} />;
  if (tab === "bank") return <Exams offering={o.id} role={role} only="bank" />;
  if (tab === "marking") return <Results offering={o.id} role={role} only="marking" />;
  if (tab === "results") return <Results offering={o.id} role={role} />;
  return <>
    <h3>Lecturers</h3>{o.staff.length === 0 && <p>Not allocated yet</p>}
    {o.staff.map((x: Row) => <p key={x.id} className="actions"><span>{x.name}</span>{manage && <button className="ghost" onClick={async () => {
      if (!confirm(`Unassign ${x.name} from this course? Marks, work and examinations stay for the next lecturer.`)) return;
      await fetch(`/api/allocations/${o.id}/${x.id}`, { method: "DELETE" }); reload();
    }}>Unassign</button>}</p>)}
    {o.students && <><h3>Registered students ({o.roll.length})</h3><table><thead><tr><th>#</th><th>Name</th><th>Registration number</th></tr></thead>
      <tbody>{o.roll.map((x: Row, i: number) => <tr key={i}><td>{i + 1}</td><td>{x.name}</td><td>{x.reg_no || "Not set"}</td></tr>)}</tbody></table></>}
    {manage && staff.length > 0 && <Form action="Allocate lecturer" fields={[["lecturer_id", "Lecturer", options(staff)]]}
      onSend={async d => { await api("allocations", { ...d, offering_id: o.id }); reload(); }} />}
    {manage && staff.length === 0 && <p role="alert">Create a lecturer account first, then allocate the lecturer here.</p>}
    {role === "admin" && <Register offering={o.id} users={users} done={reload} />}
  </>;
}
