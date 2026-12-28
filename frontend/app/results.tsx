"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { MyExams } from "./board";
import { MarkingPanel } from "./marking";
import { AiMark } from "./examrow";
import { Correction } from "./reviews";

type Row = Record<string, any>;
async function send(path: string, method: string, body: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "That did not work"); }
}

export function Results({ offering, role, only }: { offering: number; role: string; only?: "marking" }) {
  const [data, setData] = useState<Row | null>(null);
  const [exams, setExams] = useState<Row[]>([]);
  const [papers, setPapers] = useState<Row[]>([]);
  const [exam, setExam] = useState("");
  const [marking, setMarking] = useState("");
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const lecturer = role === "lecturer";
  const load = async () => {
    setData(await api(`offerings/${offering}/results`));
    if (lecturer) setExams(await api(`offerings/${offering}/exams`));
  };
  const run = (job: () => Promise<any>) => { setError(""); job().then(load).catch(e => setError(e.message)); };
  useEffect(() => { run(async () => {}); }, []);
  const open = (id: string) => { setMarking(id); setPapers([]); if (id) api(`exams/${id}/marking`).then(setPapers).catch(e => setError(e.message)); };
  const decide = (action: string) => run(() => send(`offerings/${offering}/results/decision`, "POST", { action, comment }));
  if (only) return <MarkingPanel offering={offering} />;
  const waiting = (role === "hod" && data?.status === "submitted") || (role === "admin" && data?.status === "verified");
  return (
    <div>
      {role === "student" && <><MyExams offering={offering} /><h4 className="group">Course results</h4></>}
      {only ? <><h4>Marking</h4>{error && <p role="alert">{error}</p>}</> : <>
      <h4>Results{data?.status ? `: ${data.status}` : ""}</h4>
      {error && <p role="alert">{error}</p>}
      {data?.comment && <p>Comment: {data.comment}</p>}
      {data?.rows.length ? <table><thead><tr><th>Student</th><th>CA</th><th>UE</th><th>Total</th><th>Grade</th></tr></thead>
        <tbody>{data.rows.map((r: Row) => <tr key={r.student_id}><td>{r.name}</td><td>{r.ca}</td><td>{r.ue}</td><td>{r.total}</td><td>{r.grade}</td></tr>)}</tbody></table>
        : role === "student" && <p>No published results yet.</p>}
      {!!data?.rows.length && <p><a href={`/api/reports/results/${offering}?view=1`} target="_blank" rel="noopener">View PDF</a><a href={`/api/reports/results/${offering}`}>Download PDF</a> | <a href={`/api/reports/results/${offering}?format=xlsx`}>Download Excel</a></p>}
      {role !== "student" && <p><a href={`/api/reports/ca/${offering}`}>Download CA marks (Excel)</a></p>}
      {waiting && <p>
        <input placeholder="Reason, if returning" aria-label="Comment" value={comment} onChange={e => setComment(e.target.value)} />{" "}
        <button onClick={() => confirm("Approve these results?") && decide("approve")}>{role === "admin" ? "Publish results" : "Verify results"}</button>{" "}
        <button onClick={() => decide("return")}>Return for correction</button>
      </p>}
      </>}
      {lecturer && !only && data?.status === "returned" && <Correction offering={offering} exams={exams.filter(e => e.released)} />}
      {lecturer && <>
        <p><label>Mark written answers<select value={marking} onChange={e => open(e.target.value)}><option value="">Choose an examination</option>{exams.filter(e => !e.released).map(e => <option key={e.id} value={e.id}>{e.title}</option>)}</select></label></p>
        {marking && papers.length === 0 && <p>No written answers to mark.</p>}
        {papers.map(p => <form key={p.id} onSubmit={ev => {
          ev.preventDefault();
          const marks = Object.fromEntries([...new FormData(ev.currentTarget)].map(([k, v]) => [k, Number(v)]));
          run(async () => { await send(`attempts/${p.id}/marking`, "PUT", { marks }); open(marking); });
        }}>
          <b>{p.name} {p.score === null ? "(not marked)" : `(total ${p.score})`}</b>
          <AiMark attempt={p.id} />
          {p.items.map((q: Row) => <label key={q.id}>{q.text} (out of {q.max})<span style={{ whiteSpace: "pre-wrap" }}>{q.answer || "No answer"}</span><input name={String(q.id)} type="number" step="0.5" min="0" max={q.max} required /><small data-reason={q.id} /></label>)}
          <button>Save marks</button>
        </form>)}
        {!only && (!data?.status || data.status === "returned") && <p>
          <select aria-label="Final examination" value={exam} onChange={e => setExam(e.target.value)}><option value="">Choose the final examination (UE)</option>{exams.filter(e => e.released).map(e => <option key={e.id} value={e.id}>{e.title}</option>)}</select>{" "}
          <button disabled={!exam} onClick={() => run(() => send(`offerings/${offering}/results`, "POST", { exam_id: Number(exam) }))}>Submit results to HOD</button>
        </p>}
      </>}
    </div>
  );
}
