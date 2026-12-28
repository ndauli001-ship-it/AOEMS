"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";

type Row = Record<string, any>;
const when = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
async function call(path: string, method: string, body?: object) {
  const r = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Check the fields and try again"); }
}

export function Plan({ offering, role }: { offering: number; role: string }) {
  const [data, setData] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const load = () => api(`offerings/${offering}/plan`).then(setData).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const run = (job: Promise<unknown>) => job.then(() => { setError(""); load(); }).catch(e => setError(e.message));
  if (!data) return <p>{error || "Loading"}</p>;
  const lecturer = role === "lecturer", total = data.items.reduce((n: number, i: Row) => n + i.weight, 0);
  const open = !data.approval || ["", "returned"].includes(data.status);
  const tone: Row = { submitted: "amber", approved: "green", returned: "red" };
  const decide = (action: string) => {
    const comment = action === "return" ? prompt("What needs changing?") : "";
    if (comment !== null) run(call(`offerings/${offering}/plan/decision`, "POST", { action, comment }));
  };
  return <div>
    <div className="exam-head"><h3>CA plan</h3>{data.approval ? <span className={`chip ${tone[data.status] ?? "grey"}`}>{data.status || "draft"}</span> : <span className="chip blue">In use</span>}</div>
    <div className="meter"><i style={{ width: `${(100 * total) / (data.ca_max || 100)}%` }} /></div><p><b>{total} of {data.ca_max} CA marks planned</b></p>
    {data.comment && <p className="instructions">HOD: {data.comment}</p>}
    {error && <p role="alert">{error}</p>}
    {data.items.map((i: Row) => <div key={i.id} className="exam-card plan-row">
      <b>{i.name}</b><span className="chip blue">{i.weight} marks</span>
      {i.exam_id ? <span className="chip green">Test: {data.exams.find((e: Row) => e.id === i.exam_id)?.title} (marks enter CA on release)</span>
        : i.assessment_id ? <span className="chip green">Work: {data.work.find((a: Row) => a.id === i.assessment_id)?.title}</span>
          : lecturer ? <select aria-label={`Link ${i.name}`} value="" onChange={e => { const [k, id] = e.target.value.split(":"); run(call(`plan-items/${i.id}/link`, "PUT", { [k]: Number(id) })); }}>
            <option value="">Link to a test or work...</option>
            {data.exams.map((e: Row) => <option key={"e" + e.id} value={`exam_id:${e.id}`}>Examination: {e.title}</option>)}
            {data.work.filter((a: Row) => a.max === i.weight).map((a: Row) => <option key={"a" + a.id} value={`assessment_id:${a.id}`}>Work: {a.title}</option>)}
          </select> : <span className="chip grey">Not linked yet</span>}
      {lecturer && open && <button className="ghost" onClick={() => run(call(`plan-items/${i.id}`, "DELETE"))}>Remove</button>}
    </div>)}
    {lecturer && open && <div className="exam-card"><Form action="Add to plan" fields={[["name", "Name, e.g. Test 1"], ["weight", "CA marks", "number"]]} onSend={async d => { await api(`offerings/${offering}/plan`, d); await load(); }} /></div>}
    <p className="actions">
      {lecturer && data.approval && open && data.items.length > 0 && <button onClick={() => decide("submit")}>Send plan to HOD</button>}
      {role === "hod" && data.status === "submitted" && <button onClick={() => decide("approve")}>Approve plan</button>}
      {role === "hod" && ["submitted", "approved"].includes(data.status) && <button className="ghost" onClick={() => decide("return")}>Return for changes</button>}
    </p>
  </div>;
}

export function ChangeExam({ exam, done }: { exam: number; done: () => void }) {
  const [note, setNote] = useState("");
  return <details><summary>Postpone or cancel this examination</summary>
    <form className="work-form" onSubmit={e => {
      e.preventDefault();
      const d: Row = Object.fromEntries(new FormData(e.currentTarget)), what = d.what;
      delete d.what;
      if (!d.starts) { delete d.starts; delete d.ends; }
      if (!confirm(what === "cancel" ? "Cancel this examination? Students will be told." : "Move this examination to the new time?")) return;
      call(`exams/${exam}/${what}`, "POST", d).then(() => { setNote("Done. Students were told."); done(); }).catch(x => setNote(x.message));
    }}>
      <label>Action<select name="what"><option value="postpone">Postpone to a new time</option><option value="cancel">Cancel</option></select></label>
      <div className="facts"><label>New opening time<input name="starts" type="datetime-local" /></label><label>New closing time<input name="ends" type="datetime-local" /></label></div>
      <label>Reason shown to students<input name="reason" required minLength={5} /></label>
      {note && <p role="status">{note}</p>}
      <button>Confirm change</button>
    </form>
  </details>;
}

export function ExamAlerts() {
  const [rows, setRows] = useState<Row[]>([]);
  const [popup, setPopup] = useState<Row | null>(null);
  useEffect(() => {
    api("exam-notices").then((r: Row[]) => {
      setRows(r);
      setPopup(r.find(n => { try { return !localStorage.getItem(`notice-${n.id}`); } catch { return false; } }) ?? null);
    }).catch(() => {});
  }, []);
  const seen = () => { try { localStorage.setItem(`notice-${popup!.id}`, "1"); } catch {} setPopup(null); };
  const body = (n: Row) => <><b>{n.kind === "cancelled" ? "CANCELLED" : "POSTPONED"}: {n.course} {n.title}</b>
    <small>Was: {when(n.old_start)}{n.new_start && ` | New time: ${when(n.new_start)}`}</small><small>Reason: {n.reason}</small></>;
  return <>
    {rows.map(n => <div key={n.id} className={`exam-notice ${n.kind}`}><span className="bell">!</span><div>{body(n)}</div></div>)}
    {popup && <div className="overlay"><div className={`modal exam-pop ${popup.kind}`} role="alertdialog" aria-modal="true">
      <h2>Important examination notice</h2><p>{body(popup)}</p><button onClick={seen}>I have read this</button></div></div>}
  </>;
}
