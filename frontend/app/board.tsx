"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";
import { Marked } from "./exam";
import { Opening, SignOff, visible } from "./examrow";
import { Steps } from "./flow";
import { ClassReport } from "./social";
import { AnswerKey } from "./builder";
import { Monitor } from "./monitor";
import { ChangeExam } from "./plan";

type Row = Record<string, any>;
const at = (t: string) => new Date(t + "Z").getTime();
const day = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const phase = (e: Row) => Date.now() < at(e.starts) ? "Upcoming" : Date.now() < at(e.ends) || e.attempts.some((a: Row) => a.open) ? "Ongoing" : "Completed";
const tone: Row = { Ongoing: "chip green", Upcoming: "chip blue", Completed: "chip grey" };

function Head({ e }: { e: Row }) {
  return <>
    <div className="exam-head"><div><h3>{e.title}</h3>{e.kind && <small>{e.kind}</small>}</div><span className={tone[phase(e)]}>{phase(e)}</span></div>
    <div className="facts">{[["Opens", day(e.starts)], ["Closes", day(e.ends)], ["Duration", `${e.minutes} minutes`], ["Total marks", e.total]].map(([k, v]) => <div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
    {e.instructions && <p className="instructions">{e.instructions}</p>}
  </>;
}

export function ExamBoard({ list, role, reload, onStart }: { list: Row[]; role: string; reload: () => void; onStart: (e: Row) => void }) {
  const student = role === "student";
  const hidden = useHidden();
  const tucked = (e: Row) => e.released && hidden.ids.includes(e.id) && !hidden.all;
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick(n => n + 1), 5000); return () => clearInterval(t); }, []);
  // students see only what is coming or running; a submitted paper leaves after 3 minutes
  const shown = student ? visible(list, role).filter(e => !e.released && (phase(e) !== "Completed" || e.attempts[0]?.submitted)) : list;
  const groups = student ? [["", shown]] as [string, Row[]][] : ["Ongoing", "Upcoming", "Completed"].map(p => [p, shown.filter(e => phase(e) === p && !tucked(e))] as [string, Row[]]);
  if (!shown.length) return <div className="exam-card">{student ? "No upcoming or ongoing examinations. Finished ones are in the Results tab." : "No examinations yet."}</div>;
  return <>{!student && <HiddenSwitch list={shown} hidden={hidden} />}{groups.filter(([, rows]) => rows.length).map(([title, rows]) => <section key={title}>
    {title && <h4 className="group">{title} <span className="badge">{rows.length}</span></h4>}
    {rows.map(e => {
      const sat = e.attempts.filter((a: Row) => a.submitted), marked = sat.filter((a: Row) => a.score !== null);
      return <article key={e.id} className="exam-card"><Head e={e} />
        {!student && <HideButton e={e} hidden={hidden} />}
        {student ? (e.attempts[0]?.submitted
          ? <div className="waiting">Your examination has been submitted. Waiting for results.</div>
          : e.attempts[0]?.open ? <p><button onClick={() => onStart(e)}>Resume examination</button></p> : <Opening exam={e} onStart={() => onStart(e)} />) : <>
          <p><span className="chip blue">{e.status}</span></p>
          <Steps exam={e} role={role} reload={reload} />
          {e.status === "published" && phase(e) !== "Upcoming" && <Monitor exam={e.id} live={phase(e) === "Ongoing"} />}
          {e.attempts.length > 0 && <>
            <div className="facts stats">{[["Sat", e.attempts.length], ["Submitted", sat.length], ["Average", marked.length ? (marked.reduce((n: number, a: Row) => n + a.score, 0) / marked.length).toFixed(1) : "-"], ["Left the window", e.attempts.filter((a: Row) => a.incidents).length]].map(([k, v]) => <div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
            <table><thead><tr><th>Student</th><th>Number</th><th>Paper</th><th>Marks</th><th>Left window</th></tr></thead>
              <tbody>{e.attempts.map((a: Row, n: number) => <tr key={n}><td>{a.name}</td><td>{a.reg_no}</td><td>{a.submitted ? "Submitted" : "In progress"}</td>
                <td><b>{a.score ?? (a.submitted ? "To mark" : "-")}</b></td><td><span className={a.incidents ? "chip red" : "chip green"}>{a.incidents}</span></td></tr>)}</tbody></table>
          </>}
          {["lecturer", "admin"].includes(role) && e.status === "published" && !e.released && !["submitted", "approved"].includes(e.signoff) && phase(e) !== "Upcoming" && <ExtraTime exam={e} done={reload} />}
          {role === "lecturer" && phase(e) === "Completed" && !e.released && <AnswerKey exam={e.id} done={reload} />}
          {["lecturer", "admin"].includes(role) && !e.released && e.status !== "cancelled" && e.attempts.length === 0 && <ChangeExam exam={e.id} done={reload} />}
          {phase(e) === "Completed" && <div className="exam-actions"><ClassReport exam={e.id} inPlan={e.in_plan} lecturer={role === "lecturer"} /><SignOff exam={e} role={role} reload={reload} />
            {role === "lecturer" && !e.released && e.signoff === "approved" && <button onClick={() => api(`exams/${e.id}/release`, {}).then(reload).catch(x => alert(x.message))}>Release results</button>}</div>}
        </>}
      </article>;
    })}
  </section>)}</>;
}

export function MyExams({ offering }: { offering: number }) {
  const [list, setList] = useState<Row[]>([]);
  const hidden = useHidden();
  useEffect(() => { const load = () => api(`offerings/${offering}/exams`).then(setList); load(); const t = setInterval(load, 20000); return () => clearInterval(t); }, []);
  const done = list.filter(e => e.attempts[0]?.submitted || phase(e) === "Completed");
  return <>
    <h4 className="group">My examinations <span className="badge">{done.length}</span></h4>
    {done.length === 0 && <p>No finished examinations yet.</p>}
    <HiddenSwitch list={done} hidden={hidden} />
    {done.filter(e => !e.released || hidden.all || !hidden.ids.includes(e.id)).map(e => <article key={e.id} className="exam-card"><Head e={e} />
      <HideButton e={e} hidden={hidden} />
      {e.released && e.attempts[0] ? <><div className="score">{e.attempts[0].score} <span>/ {e.total}</span></div><Marked exam={e.id} /></>
        : <div className="waiting">{e.attempts[0] ? "Submitted. Waiting for results." : "You did not sit this examination."}</div>}
    </article>)}
  </>;
}

function ExtraTime({ exam, done }: { exam: Row; done: () => void }) {
  const [students, setStudents] = useState<Row[] | null>(null);
  return <details onToggle={e => { if ((e.target as HTMLDetailsElement).open && !students) api(`offerings/${exam.offering_id}/assessments`).then(d => setStudents(d.students)); }}>
    <summary>Extra time or reopen for a student</summary>
    <p>Use this after a power or network failure. Saved answers are kept.</p>
    {students && <Form action="Give extra time" fields={[["student_id", "Student", students.map(x => [x.id, x.name])], ["minutes", "Extra minutes", "number"], ["reason", "Reason"]]}
      onSend={async d => { await api(`exams/${exam.id}/extra`, d); done(); }} />}
  </details>;
}

// Finished papers can be tucked away. The choice is remembered in this browser only.
function useHidden() {
  const [ids, setIds] = useState<number[]>([]);
  const [all, setAll] = useState(false);
  useEffect(() => { try { setIds(JSON.parse(localStorage.getItem("hidden-exams") ?? "[]")); } catch {} }, []);
  const toggle = (id: number) => {
    const next = ids.includes(id) ? ids.filter(x => x !== id) : [...ids, id];
    setIds(next); try { localStorage.setItem("hidden-exams", JSON.stringify(next)); } catch {}
  };
  return { ids, all, setAll, toggle };
}

function HiddenSwitch({ list, hidden }: { list: Row[]; hidden: ReturnType<typeof useHidden> }) {
  const count = list.filter(e => e.released && hidden.ids.includes(e.id)).length;
  return count ? <p><button type="button" className="ghost" onClick={() => hidden.setAll(!hidden.all)}>{hidden.all ? "Hide them again" : `Show hidden papers (${count})`}</button></p> : null;
}

function HideButton({ e, hidden }: { e: Row; hidden: ReturnType<typeof useHidden> }) {
  return e.released ? <p><button type="button" className="ghost" onClick={() => hidden.toggle(e.id)}>{hidden.ids.includes(e.id) ? "Unhide this paper" : "Hide this paper"}</button></p> : null;
}
