"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";

type Row = Record<string, any>;
const at = (t: string) => new Date(t + "Z").getTime();
const clock = (s: number) => `${s >= 86400 ? `${Math.floor(s / 86400)} days ` : ""}${[(s % 86400) / 3600, (s % 3600) / 60, s % 60].map(n => String(Math.floor(n)).padStart(2, "0")).join(":")}`;

function useNow() {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  return now;
}

// A submitted paper stays on the student's list for 3 minutes, then returns when its results are released.
export function visible(list: Row[], role: string) {
  return role !== "student" ? list : list.filter(e => !e.attempts[0]?.submitted || e.released || !e.submitted_at || Date.now() - at(e.submitted_at) < 180000);
}

export function Opening({ exam, onStart }: { exam: Row; onStart: () => void }) {
  const now = useNow();
  const wait = Math.ceil((at(exam.starts) - now) / 1000), over = now >= at(exam.ends);
  return <p className="actions">
    {wait > 0 && <span className="badge">Opens in {clock(wait)}</span>}
    <button disabled={wait > 0 || over} onClick={onStart}>{over ? "Examination closed" : "Open examination"}</button>
  </p>;
}

export function ReadThenStart({ agreed, resume, onStart }: { agreed: boolean; resume: boolean; onStart: () => void }) {
  const [end, setEnd] = useState<number | null>(null);
  const now = useNow();
  useEffect(() => { api("public/institution").then(i => setEnd(Date.now() + Math.min(30, Math.max(0, Number(i.reading_minutes) || 0)) * 60000)); }, []);
  if (end === null) return null;
  const left = resume ? 0 : Math.ceil((end - now) / 1000);
  return left > 0 ? <span className="badge">Reading time: {clock(left)}</span> : <button disabled={!agreed} onClick={onStart}>Start examination</button>;
}

export function SignOff({ exam, role, reload }: { exam: Row; role: string; reload: () => void }) {
  const [error, setError] = useState("");
  if (exam.released) return <p className="actions"><span className="badge">Results released</span>{role === "lecturer" && <button className="ghost" onClick={() => {
    const reason = prompt("Why are you unreleasing these results?");
    if (reason) api(`exams/${exam.id}/unrelease`, { reason }).then(reload).catch(e => setError(e.message));
  }}>Unrelease</button>}{error && <span role="alert">{error}</span>}</p>;
  const act = (action: string) => {
    const comment = action === "return" ? prompt("What needs correcting?") : "";
    if (comment === null) return;
    api(`exams/${exam.id}/signoff`, { action, comment }).then(() => { setError(""); reload(); }).catch(e => setError(e.message));
  };
  return <p className="actions">
    {error && <span role="alert">{error}</span>}
    {exam.signoff_comment && <span>HOD comment: {exam.signoff_comment}</span>}
    {role === "lecturer" && ["", "returned"].includes(exam.signoff) && <button onClick={() => act("send")}>Send marks to HOD</button>}
    {exam.signoff === "submitted" && role !== "hod" && <span className="badge">Waiting for HOD approval</span>}
    {exam.signoff === "approved" && <span className="badge">Marks approved</span>}
    {role === "hod" && exam.signoff === "submitted" && <><button onClick={() => act("approve")}>Approve marks</button><button className="ghost" onClick={() => act("return")}>Return marks</button></>}
  </p>;
}

export function AiMark({ attempt }: { attempt: number }) {
  const [note, setNote] = useState("");
  return <p className="actions"><button type="button" className="ghost" onClick={async e => {
    const form = e.currentTarget.closest("form")!;
    setNote("AI is marking...");
    try {
      const marks: Row = await api(`attempts/${attempt}/ai-marks`, {});
      for (const [id, v] of Object.entries(marks) as [string, Row][]) {
        const input = form.elements.namedItem(id) as HTMLInputElement | null;
        if (input) input.value = String(Math.round(v.mark * 2) / 2);
        const reason = form.querySelector(`[data-reason="${id}"]`);
        if (reason) reason.textContent = `AI suggestion: ${v.reason}`;
      }
      setNote("Check each suggested mark, change what is wrong, then press Save marks.");
    } catch (x) { setNote((x as Error).message); }
  }}>Marks with AI</button>{note && <span role="status">{note}</span>}</p>;
}
