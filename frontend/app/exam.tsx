"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, Form } from "./ui";
import { Bank } from "./flow";
import { Csv } from "./bulk";
import { ExamBuilder } from "./builder";
import { CameraBox, CameraGate } from "./camera";
import { ExamBoard } from "./board";
import { ReadThenStart } from "./examrow";
import { QuestionForm } from "./question";

type Row = Record<string, any>;
const KINDS = ["Multiple choice", "True or false", "Fill in the blank", "Numerical", "Short answer", "Essay"];
const when = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam" });
const put = (id: number, answers: Row) => fetch(`/api/attempts/${id}/answers`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answers }) });

function Sitting({ paper, done }: { paper: Row; done: () => void }) {
  const [answers, setAnswers] = useState<Row>(paper.answers);
  const [i, setI] = useState(0);
  const [review, setReview] = useState<number[]>([]);
  const [end, setEnd] = useState(() => Date.now() + paper.seconds * 1000);
  const endRef = useRef(end); endRef.current = end;
  async function sync() {  // picks up extra time given while the student is sitting
    const r = await fetch(`/api/attempts/${paper.id}/time`).catch(() => null);
    if (!r?.ok) return 0;
    const { seconds, warning: fromStaff } = await r.json();
    if (fromStaff) setWarning(`Message from your lecturer: ${fromStaff}`);
    if (seconds > 0) setEnd(Date.now() + seconds * 1000);
    return seconds as number;
  }
  const [left, setLeft] = useState<number>(paper.seconds);
  const [status, setStatus] = useState("Saved");
  const [warning, setWarning] = useState("");
  const [asking, setAsking] = useState(false);
  const [half, setHalf] = useState(false);
  const told = useRef(false);
  useEffect(() => {
    const key = `half-${paper.id}`;
    if (told.current || left <= 0 || left > paper.allowed / 2) return;
    told.current = true;
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch {}
    setHalf(true);
  }, [left]);
  const latest = useRef(answers); latest.current = answers;
  const saved = useRef(JSON.stringify(paper.answers));
  const sending = useRef(false);
  async function save() {
    const now = JSON.stringify(latest.current);
    if (now === saved.current) return true;
    const r = await put(paper.id, latest.current).catch(() => null);
    if (r?.ok) saved.current = now;
    setStatus(r?.ok ? "Saved" : "Not saved yet, retrying");
    return !!r?.ok;
  }
  async function submit(forced = false) {
    if (sending.current) return;
    sending.current = true;
    setAsking(false);
    setStatus("Submitting...");
    if (forced && (await sync()) > 5) { sending.current = false; return; }
    const ok = await save();
    const r = ok || forced ? await fetch(`/api/attempts/${paper.id}/submit`, { method: "POST" }).catch(() => null) : null;
    sending.current = false;
    if (r && (r.ok || r.status === 409)) { if (document.fullscreenElement) document.exitFullscreen(); done(); }
    else setStatus("Could not submit. Check your connection");
  }
  useEffect(() => () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); }, []);
  useEffect(() => {
    const tick = setInterval(() => {
      const s = Math.max(0, Math.round((endRef.current - Date.now()) / 1000));
      setLeft(s);
      if (s === 0) submit(true);
    }, 1000);
    const auto = setInterval(save, 3000);
    const clockCheck = setInterval(sync, 15000);
    let last = 0;
    const flag = (message: string) => {
      if (sending.current) return;
      setWarning(message);
      if (Date.now() - last > 2000) { last = Date.now(); fetch(`/api/attempts/${paper.id}/incident`, { method: "POST" }); }
    };
    const away = () => { if (document.hidden) flag("You switched away from the examination."); };
    const screen = () => { if (!document.fullscreenElement) flag("You left full-screen mode."); };
    const blur = () => flag("The examination window lost focus.");
    document.addEventListener("visibilitychange", away);
    document.addEventListener("fullscreenchange", screen);
    window.addEventListener("blur", blur);
    return () => { clearInterval(tick); clearInterval(auto); clearInterval(clockCheck); document.removeEventListener("visibilitychange", away); document.removeEventListener("fullscreenchange", screen); window.removeEventListener("blur", blur); };
  }, []);
  const q = paper.questions[i];
  const set = (v: string) => { setStatus("Saving"); setAnswers({ ...answers, [q.id]: v }); };
  const clock = [left / 3600, (left / 60) % 60, left % 60].map(n => String(Math.floor(n)).padStart(2, "0")).join(":");
  return createPortal(
    <div className="sitting">
      <h2 className="bar">{paper.title}: {clock}</h2>
      <p>{paper.questions.filter((x: Row) => answers[x.id]).length} of {paper.questions.length} answered. {status}.</p>
      <CameraBox attempt={paper.id} exam={paper.exam} />
      {asking && <div className="overlay"><div className="modal" role="alertdialog" aria-modal="true">
        <h2>Submit the examination?</h2><p>You have answered {paper.questions.filter((x: Row) => answers[x.id]).length} of {paper.questions.length} questions. You cannot reopen it after submitting.</p>
        <div className="confirm-actions"><button onClick={() => submit()}>Yes, submit</button><button className="ghost" onClick={() => setAsking(false)}>Continue writing</button></div>
      </div></div>}
      {(warning || half) && <div className="overlay"><div className={warning ? "modal warn" : "modal"} role="alertdialog" aria-modal="true">
        {warning ? <><h2>Warning</h2><p>{warning} This has been recorded and your lecturer will see it.</p>
            <button onClick={() => { setWarning(""); document.documentElement.requestFullscreen?.().catch(() => {}); }}>Return to the examination</button></>
          : <><h2>Half of your time is left</h2><p>About {Math.max(1, Math.ceil(left / 60))} minutes remain. You have answered {paper.questions.filter((x: Row) => answers[x.id]).length} of {paper.questions.length} questions. Keep going and answer the rest.</p>
            <button onClick={() => setHalf(false)}>Continue</button></>}
      </div></div>}
      <div className="meter"><i style={{ width: `${100 * paper.questions.filter((x: Row) => answers[x.id]).length / paper.questions.length}%` }} /></div>
      <nav>{paper.questions.map((x: Row, n: number) => <button key={x.id} onClick={() => setI(n)} style={{ margin: 2, background: review.includes(x.id) ? "#b7791f" : answers[x.id] ? "#3730a3" : "#667", outline: n === i ? "3px solid #000" : "none" }}>{n + 1}</button>)}</nav>
      <div className="card">
      <small className="chip grey">Section {q.section} : {q.kind}</small>
      <h3>{i + 1}. {q.text} ({q.marks} marks)</h3>
      {q.options.length ? q.options.map((o: string, k: number) => <p key={o}><label className="option"><input type="radio" name={`q${q.id}`} checked={answers[q.id] === o} onChange={() => set(o)} /><b>{"ABCDEFGH"[k]}.</b>{o}</label></p>)
        : <textarea key={q.id} rows={q.kind === "Essay" ? 12 : 2} style={{ width: "100%" }} value={answers[q.id] ?? ""} onChange={e => set(e.target.value)} aria-label="Your answer" />}
      </div>
      {status.startsWith("Could not") && <p role="alert">{status}</p>}
      <p className="exam-nav">
        <button disabled={i === 0} onClick={() => setI(i - 1)}>Previous</button>{" "}
        <button disabled={i === paper.questions.length - 1} onClick={() => setI(i + 1)}>Next</button>{" "}
        <button onClick={() => setReview(review.includes(q.id) ? review.filter(x => x !== q.id) : [...review, q.id])}>Mark for review</button>{" "}
        <button className="finish" onClick={() => setAsking(true)}>Submit examination</button>
      </p>
    </div>, document.body
  );
}

export function Marked({ exam }: { exam: number }) {
  const [d, setD] = useState<Row | null>(null);
  return (
    <div>
      <button onClick={async () => setD(d ? null : await api(`reports/paper/${exam}`))}>{d ? "Hide marked exam" : "View marked exam"}</button>{" "}
      <a href={`/api/reports/paper/${exam}/pdf?view=1`} target="_blank" rel="noopener">View PDF</a><a href={`/api/reports/paper/${exam}/pdf`}>Download PDF</a>
      {d && <div className="paper">
        <h3 style={{ textAlign: "right" }}>{d.score} / {d.total}</h3>
        {d.items.map((q: Row, n: number) => <div key={q.id} className="card">
          <p><b>{n + 1}.</b> <span className={q.verdict === "Correct" ? "badge" : "badge off"}>{q.verdict}</span> {q.text} ({q.got ?? "not recorded"} of {q.max} marks)</p>
          {q.options.map((o: string, k: number) => <div key={o}><b>{"ABCDEFGH"[k]}.</b> {o}</div>)}
          <p style={{ whiteSpace: "pre-wrap" }}>Your answer: {q.options.includes(q.answer) ? `${"ABCDEFGH"[q.options.indexOf(q.answer)]}. ` : ""}{q.answer || "No answer"}</p>
          {q.correct && <p style={{ color: "#c00", fontStyle: "italic" }}>Correct answer: {q.options.includes(q.correct) ? `${"ABCDEFGH"[q.options.indexOf(q.correct)]}. ` : ""}{q.correct}</p>}
        </div>)}
      </div>}
    </div>
  );
}

export function Exams({ offering, role, only }: { offering: number; role: string; only?: "bank" }) {
  const [list, setList] = useState<Row[]>([]);
  const [bank, setBank] = useState<Row[]>([]);
  const [paper, setPaper] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState<Row | null>(null);
  const [agreed, setAgreed] = useState(false);
  const lecturer = role === "lecturer";
  const load = async () => {
    setList(await api(`offerings/${offering}/exams`));
    if (lecturer) setBank(await api(`offerings/${offering}/questions`));
  };
  useEffect(() => { load().catch(e => setError(e.message)); }, []);
  const act = (path: string, then: (d: any) => void) => { setError(""); api(path, {}).then(then).catch(e => setError(e.message)); };
  return (
    <div>
      <h4>{only ? "Question bank" : "Examinations"}</h4>
      {error && <p role="alert">{error}</p>}
      {paper && <Sitting paper={paper} done={() => { setPaper(null); load(); }} />}
      {ready && <div className="card">
        <h3>Instructions: {ready.title}</h3>
        <p>Duration: {ready.minutes} minutes. Total marks: {ready.total}. {ready.instructions}</p>
        <ul><li>You have one attempt only.</li><li>Answers save automatically and are submitted when time ends.</li><li>Leaving full screen or switching tabs is recorded.</li></ul>
        <label className="show"><input type="checkbox" checked={agreed} onChange={ev => setAgreed(ev.target.checked)} />I have read and understood these instructions</label>
        <CameraGate exam={ready.id}><p><ReadThenStart agreed={agreed} resume={ready.attempts.length > 0} onStart={() => { document.documentElement.requestFullscreen?.().catch(() => {}); api(`exams/${ready.id}/start`, {}).then(p => { setError(""); setPaper({ ...p, exam: ready.id }); setReady(null); }).catch(x => { setError(x.message); if (document.fullscreenElement) document.exitFullscreen(); }); }} /></p></CameraGate><p>
          <button className="ghost" onClick={() => setReady(null)}>Cancel</button></p>
      </div>}
      {!only && <ExamBoard list={list} role={role} reload={load} onStart={e => { setReady(e); setAgreed(false); }} />}
      {lecturer && <>
        <details><summary>Add question to bank</summary>
          <QuestionForm offering={offering} done={load} />
        </details>
        <Csv kind="questions" offering={offering} done={load} />
        <Bank bank={bank} reload={load} />
        {!only && <details><summary>Create examination</summary><ExamBuilder offering={offering} bank={bank} done={load} /></details>}
      </>}
    </div>
  );
}
