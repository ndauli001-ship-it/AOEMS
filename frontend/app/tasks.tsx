"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";

type Row = Record<string, any>;
const when = (t: string) => new Date(t + "Z").toLocaleString("en-GB", { timeZone: "Africa/Dar_es_Salaam", dateStyle: "medium", timeStyle: "short" });
const LOOK: Row = { waiting: ["amber", "⏳ Waiting"], approved: ["green", "✔ Approved"], returned: ["red", "↩ Returned"] };

export function Tasks({ role }: { role: string }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [popup, setPopup] = useState<Row | null>(null);
  useEffect(() => {
    const load = () => api("tasks").then((r: Row[]) => {
      setRows(r);
      if (role !== "student") return;
      const fresh = r.find(x => { try { return !localStorage.getItem(`work-${x.id}`); } catch { return false; } });
      setPopup(fresh ?? null);
    }).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);
  const seen = (x: Row) => { try { localStorage.setItem(`work-${x.id}`, "1"); } catch {} setPopup(null); };
  if (role === "student") return <>
    {rows.map(x => <a key={x.id} className="alert-work" href={`#${x.link}`}><span className="bell">!</span><span><b>{x.what} to do: {x.title}</b><small>{x.course}. Submit before {when(x.deadline)}</small></span><span className="go">Open</span></a>)}
    {popup && <div className="overlay"><div className="modal new-work" role="alertdialog" aria-modal="true">
      <span className="bell">!</span><h2>New {popup.what.toLowerCase()}</h2><p><b>{popup.title}</b><br />{popup.course}. Deadline: {when(popup.deadline)}</p>
      <div className="confirm-actions"><button onClick={() => { seen(popup); location.hash = popup.link; }}>Open now</button><button className="ghost" onClick={() => seen(popup)}>Later</button></div>
    </div></div>}
  </>;
  if (!rows.length) return null;
  const todo = rows.filter(x => x.action).length;
  return <div className="card"><h3>Approvals {todo > 0 && <span className="chip red">{todo} need your action</span>}</h3>
    {rows.slice(0, 12).map((x, i) => <a key={i} className={`task ${LOOK[x.state][0]}`} href={`#${x.link}`}>
      <span className={`chip ${LOOK[x.state][0]}`}>{LOOK[x.state][1]}</span><span><b>{x.course}: {x.title}</b><small>{x.what}{x.note ? `. ${x.note}` : ""}</small></span>
      {x.action && <span className="go">{x.step}</span>}</a>)}
  </div>;
}

export function ConfirmUpload({ file, onConfirm, onCancel }: { file: File; onConfirm: () => void; onCancel: () => void }) {
  const [url] = useState(() => URL.createObjectURL(file));
  useEffect(() => () => URL.revokeObjectURL(url), []);
  return <div className="confirm-file">
    <b>Check your file before submitting</b><p>{file.name} ({(file.size / 1024).toFixed(0)} KB)</p>
    <div className="confirm-actions"><a className="preview" href={url} target="_blank" rel="noopener">Preview</a><button onClick={onConfirm}>Confirm submission</button><button className="ghost" onClick={onCancel}>Cancel</button></div>
    <small>It is not submitted until you press Confirm.</small>
  </div>;
}
