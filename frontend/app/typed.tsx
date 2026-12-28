"use client";
import { useState, type SyntheticEvent } from "react";
import { api } from "./ui";

type Row = Record<string, any>;
export function TypeAnswer({ assessment, done }: { assessment: Row; done: () => void }) {
  const saved = assessment.typed[0];
  const [text, setText] = useState<string>(saved?.text ?? "");
  const [editing, setEditing] = useState(!saved);
  const [note, setNote] = useState("");
  const closed = assessment.released || new Date(assessment.deadline + "Z") <= new Date();
  const block = (e: SyntheticEvent) => { e.preventDefault(); setNote("Pasting is not allowed. Type your own answer."); };
  if (closed || !editing) return <>
    {saved ? <><small>Your answer</small><div className="paper-sheet">{saved.text}</div></> : <p>Submissions are closed. You did not submit.</p>}
    {!closed && <p><button className="ghost" onClick={() => setEditing(true)}>Edit my answer</button></p>}
  </>;
  return <form className="writer" onSubmit={e => { e.preventDefault(); api(`assessments/${assessment.id}/typed`, { text }).then(() => { setNote(""); setEditing(false); done(); }).catch(x => setNote(x.message)); }}>
    <div className="writer-bar"><b>Write your answer</b><span>{text.trim() ? text.trim().split(/\s+/).length : 0} words</span></div>
    <textarea aria-label="Type your answer" rows={16} value={text} onChange={e => setText(e.target.value)} onPaste={block} onDrop={block} autoComplete="off" spellCheck={false} required maxLength={20000} placeholder="Start typing here..." />
    {note && <p role="alert">{note}</p>}
    <p className="actions"><button className="submit">{saved ? "Save changes and submit" : "Submit work"}</button>{saved && <button type="button" className="ghost" onClick={() => { setText(saved.text); setEditing(false); }}>Cancel</button>}<small>You can edit until the deadline.</small></p>
  </form>;
}
