"use client";
import { useState } from "react";
import { api } from "./ui";

const TYPES = ["Multiple choice", "True or false", "Fill in the blank", "Numerical", "Short answer", "Essay"];

export function QuestionForm({ offering, done }: { offering: number; done: () => Promise<void> }) {
  const [kind, setKind] = useState(TYPES[0]);
  const [text, setText] = useState("");
  const [options, setOptions] = useState(["", "", "", ""]);
  const [answer, setAnswer] = useState("");
  const [marks, setMarks] = useState("1");
  const [note, setNote] = useState("");
  const mcq = kind === "Multiple choice", written = kind === "Essay" || kind === "Short answer";
  const choices = kind === "True or false" ? ["True", "False"] : options.filter(o => o.trim());
  async function save() {
    try {
      await api(`offerings/${offering}/questions`, { kind, text, marks, options: mcq ? choices.join(";") : "", answer: written ? "" : answer });
      setText(""); setOptions(["", "", "", ""]); setAnswer(""); setNote("Question added"); await done();
    } catch (e) { setNote((e as Error).message); }
  }
  return <form onSubmit={e => { e.preventDefault(); save(); }}>
    <label>Question type<select value={kind} onChange={e => { setKind(e.target.value); setAnswer(""); }}>{TYPES.map(t => <option key={t}>{t}</option>)}</select></label>
    <label>Question<textarea value={text} onChange={e => setText(e.target.value)} required minLength={3} /></label>
    {mcq && options.map((o, i) => <label key={i}>Option {"ABCD"[i]}<input value={o} required={i < 2} onChange={e => setOptions(options.map((x, n) => n === i ? e.target.value.replace(/;/g, ",") : x))} /></label>)}
    {(mcq || kind === "True or false") && <label>Correct answer<select value={answer} onChange={e => setAnswer(e.target.value)} required><option value="">Choose</option>{choices.map((c, i) => <option key={c} value={c}>{mcq ? `${"ABCD"[i]}. ` : ""}{c}</option>)}</select></label>}
    {(kind === "Fill in the blank" || kind === "Numerical") && <label>Correct answer<input value={answer} onChange={e => setAnswer(e.target.value)} required /></label>}
    {written && <p>The lecturer marks this question after the examination.</p>}
    <label>Marks<input type="number" min="0.5" step="0.5" value={marks} onChange={e => setMarks(e.target.value)} required /></label>
    {note && <p role="status">{note}</p>}
    <button>Add question</button>
  </form>;
}
