"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { AiMark } from "./examrow";
import { toast } from "./kit";

type Row = Record<string, any>;
export function MarkingPanel({ offering }: { offering: number }) {
  const [exams, setExams] = useState<Row[]>([]);
  const [exam, setExam] = useState<Row | null>(null);
  const [papers, setPapers] = useState<Row[] | null>(null);
  const [at, setAt] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => { api(`offerings/${offering}/exams`).then(setExams).catch(e => setError(e.message)); }, []);
  const load = (e: Row) => api(`exams/${e.id}/marking`).then(setPapers).catch(x => setError(x.message));
  const open = (e: Row) => { setExam(e); setPapers(null); setAt(0); setError(""); load(e); };
  const paper = papers?.[at], done = papers?.filter(p => p.score !== null).length ?? 0;
  async function save(form: HTMLFormElement, id: number) {
    const marks = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]));
    try {
      const r = await fetch(`/api/attempts/${id}/marking`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ marks }) });
      if (!r.ok) throw new Error((await r.json()).detail);
      setError(""); toast("Marks saved"); await load(exam!);
      setAt(i => Math.min(i + 1, (papers?.length ?? 1) - 1));
    } catch (x) { setError(String((x as Error).message)); }
  }
  return <div>
    <h4 className="group">Marking</h4>
    <div className="grid">{exams.map(e => <button key={e.id} className={exam?.id === e.id ? "mark-exam on" : "mark-exam"} onClick={() => open(e)}>
      <b>{e.title}</b><small>{e.attempts.filter((a: Row) => a.submitted).length} paper(s) submitted</small>
      <span className={`chip ${e.released ? "blue" : e.signoff === "approved" ? "green" : e.signoff === "returned" ? "red" : e.signoff ? "amber" : "grey"}`}>{e.released ? "Released" : e.signoff || "Open for marking"}</span></button>)}</div>
    {error && <p role="alert">{error}</p>}
    {exams.length === 0 && <div className="exam-card">No examinations to mark.</div>}
    {exam && papers?.length === 0 && <div className="exam-card">No written answers to mark. Objective questions are marked automatically.</div>}
    {paper && <div className="mark-layout">
      <div className="mark-list">
        <small>{done} of {papers!.length} marked</small><div className="meter"><i style={{ width: `${(100 * done) / papers!.length}%` }} /></div>
        {papers!.map((p, i) => <button key={p.id} className={i === at ? "on" : ""} onClick={() => setAt(i)}><span>{p.name}</span><span className={p.score === null ? "chip amber" : "chip green"}>{p.score === null ? "To mark" : p.score}</span></button>)}
      </div>
      <form key={paper.id} className="writer-free" onSubmit={e => { e.preventDefault(); save(e.currentTarget, paper.id); }}>
        <div className="exam-head"><h3>{paper.name}</h3><span className="chip grey">Paper {at + 1} of {papers!.length}</span></div>
        {!exam!.released && <AiMark attempt={paper.id} />}
        {paper.items.map((q: Row, n: number) => <div key={q.id} className="exam-card">
          <small>Question {n + 1}, out of {q.max}</small><p><b>{q.text}</b></p>
          <div className="paper-sheet">{q.answer || "No answer"}</div>
          <div className="score-row">{[0, q.max / 2, q.max].map(v => <button type="button" key={v} className="ghost" onClick={e => { (e.currentTarget.parentElement!.querySelector("input") as HTMLInputElement).value = String(v); }}>{v}</button>)}
            <label>Mark<input className="small" name={String(q.id)} type="number" step="0.5" min="0" max={q.max} required /></label></div>
          <small data-reason={q.id} />
        </div>)}
        <p className="actions"><button className="submit">{at < papers!.length - 1 ? "Save and next paper" : "Save marks"}</button>
          {at > 0 && <button type="button" className="ghost" onClick={() => setAt(at - 1)}>Previous paper</button>}</p>
      </form>
    </div>}
  </div>;
}
