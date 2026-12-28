"use client";
import { useState } from "react";
import { api } from "./ui";

type Row = Record<string, any>;
const KINDS = ["Test", "Midterm", "End Semester", "Supplementary", "Special", "Mock", "Practice"];

export function ExamBuilder({ offering, bank, done }: { offering: number; bank: Row[]; done: () => Promise<void> }) {
  const [total, setTotal] = useState("");
  const [picked, setPicked] = useState<Record<number, { section: string; marks: number }>>({});
  const [find, setFind] = useState("");
  const [note, setNote] = useState("");
  const ids = Object.keys(picked).map(Number);
  const sum = ids.reduce((n, i) => n + picked[i].marks, 0), over = Number(total) > 0 && sum > Number(total);
  const change = (id: number, part: object) => setPicked({ ...picked, [id]: { ...picked[id], ...part } });
  const toggle = (q: Row) => { const next = { ...picked }; if (next[q.id]) delete next[q.id]; else next[q.id] = { section: "A", marks: q.marks }; setPicked(next); };
  return <form className="work-form" onSubmit={async e => {
    e.preventDefault();
    const form = e.currentTarget, d = Object.fromEntries(new FormData(form));
    try {
      await api(`offerings/${offering}/exams`, { ...d, total_marks: Number(total), question_ids: ids,
        sections: Object.fromEntries(ids.map(i => [i, picked[i].section])), marks: Object.fromEntries(ids.map(i => [i, picked[i].marks])) });
      form.reset(); setPicked({}); setTotal(""); setNote("Examination created as a draft"); await done();
    } catch (x) { setNote((x as Error).message); }
  }}>
    <div className="facts">
      <label>Title<input name="title" required minLength={2} placeholder="Programming Test 1" /></label>
      <label>Examination type<select name="kind">{KINDS.map(k => <option key={k}>{k}</option>)}</select></label>
      <label>Total marks of the examination<input type="number" min="1" step="0.5" value={total} onChange={e => setTotal(e.target.value)} required /></label>
      <label>Duration in minutes<input name="minutes" type="number" min="1" required /></label>
      <label>Opens<input name="starts" type="datetime-local" required /></label>
      <label>Closes<input name="ends" type="datetime-local" required /></label>
    </div>
    <label>Instructions<textarea name="instructions" rows={3} /></label>
    {!total ? <p className="instructions">Set the total marks first, then choose the questions.</p> : <>
      <div className={over ? "waiting" : "question-box"}><b>Chosen: {sum} of {total} marks ({ids.length} questions)</b>{over && " : too many marks. Remove a question or reduce its marks."}</div>
      <input className="search" placeholder="Search questions or type" aria-label="Search questions to add" value={find} onChange={e => setFind(e.target.value)} />
      <table><thead><tr><th>Use</th><th>Question</th><th>Type</th><th>Section</th><th>Marks</th></tr></thead><tbody>
        {bank.filter(q => `${q.text} ${q.kind}`.toLowerCase().includes(find.toLowerCase())).map(q => <tr key={q.id}>
          <td><input type="checkbox" aria-label={`Use ${q.text}`} checked={!!picked[q.id]} onChange={() => toggle(q)} /></td><td>{q.text}</td><td><span className="chip blue">{q.kind}</span></td>
          <td>{picked[q.id] && <select aria-label="Section" value={picked[q.id].section} onChange={e => change(q.id, { section: e.target.value })}>{["A", "B", "C", "D", "E"].map(x => <option key={x}>{x}</option>)}</select>}</td>
          <td>{picked[q.id] ? <input className="small" type="number" min="0.5" step="0.5" aria-label="Question marks" value={picked[q.id].marks} onChange={e => change(q.id, { marks: Number(e.target.value) })} /> : q.marks}</td>
        </tr>)}</tbody></table>
    </>}
    {note && <p role="status">{note}</p>}
    <p><button disabled={!ids.length || over}>Create examination</button></p>
  </form>;
}

export function AnswerKey({ exam, done }: { exam: number; done: () => void }) {
  const [questions, setQuestions] = useState<Row[]>([]);
  const [chosen, setChosen] = useState<Row | null>(null);
  const [note, setNote] = useState("");
  return <details onToggle={e => { if ((e.target as HTMLDetailsElement).open) api(`exams/${exam}/key`).then(setQuestions).catch(x => setNote(x.message)); }}>
    <summary>Correct an answer key and re-mark all papers</summary>
    <label>Question<select value={chosen?.id ?? ""} onChange={e => setChosen(questions.find(q => q.id === Number(e.target.value)) ?? null)}><option value="">Choose</option>{questions.map(q => <option key={q.id} value={q.id}>{q.text.slice(0, 80)}</option>)}</select></label>
    {chosen && <form key={chosen.id} className="work-form" onSubmit={e => {
      e.preventDefault();
      api(`exams/${exam}/rekey`, { ...Object.fromEntries(new FormData(e.currentTarget)), question_id: chosen.id }).then(r => { setNote(`Re-marked. ${r.changed} paper(s) changed. Send the marks to the HOD again.`); done(); }).catch(x => setNote(x.message));
    }}>
      <label>Correct answer{chosen.options.length ? <select name="answer" defaultValue={chosen.answer}>{chosen.options.map((o: string, i: number) => <option key={o} value={o}>{"ABCD"[i]}. {o}</option>)}</select> : <input name="answer" defaultValue={chosen.answer} />}</label>
      <label>Marks<input name="marks" type="number" min="0.5" step="0.5" defaultValue={chosen.marks} required /></label>
      <label className="show"><input type="checkbox" name="everyone" value="yes" />The question was faulty: give everyone full marks</label>
      <label>Reason<input name="reason" required minLength={5} /></label>
      <button>Apply and re-mark</button>
    </form>}
    {note && <p role="status">{note}</p>}
  </details>;
}
