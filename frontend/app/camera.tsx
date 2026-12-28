"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "./ui";
import { toast } from "./kit";

type Row = Record<string, any>;
const openCamera = () => navigator.mediaDevices?.getUserMedia
  ? navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240, facingMode: "user" }, audio: false })
  : Promise.reject(new Error("The camera works only on a secure (https) address. Ask your lecturer."));

// Before the examination: consent and a working camera are needed before Start appears.
export function CameraGate({ exam, children }: { exam: number; children: React.ReactNode }) {
  const [required, setRequired] = useState<boolean | null>(null);
  const [agreed, setAgreed] = useState(false);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api(`exams/${exam}/camera-need`).then(r => setRequired(r.required)); }, []);
  useEffect(() => () => stream?.getTracks().forEach(t => t.stop()), [stream]);
  if (required === null) return null;
  if (!required) return <>{children}</>;
  return <div className="camera-gate">
    <label className="show"><input type="checkbox" checked={agreed} onChange={e => setAgreed(e.target.checked)} />I agree that my camera is on and that pictures of me are saved during this examination (kept 30 days, seen by university staff only)</label>
    {!stream && <p><button type="button" disabled={!agreed} onClick={() => openCamera().then(async s => { await api(`exams/${exam}/camera-consent`, {}); setStream(s); setError(""); }).catch(e => setError(e.name === "NotAllowedError" ? "Allow the camera in your browser, then try again" : e.message))}>Turn on camera</button></p>}
    {stream && <><video autoPlay muted playsInline ref={v => { if (v) v.srcObject = stream; }} /><p>Make sure your face is clearly visible.</p></>}
    {error && <p role="alert">{error}</p>}
    {agreed && stream && children}
  </div>;
}

// During the examination: a small preview, and one picture every 15 seconds.
export function CameraBox({ attempt, exam }: { attempt: number; exam?: number }) {
  const video = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<"off" | "on" | "none">("off");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let stream: MediaStream | null = null, stopped = false;
    let timer: ReturnType<typeof setInterval>, first: ReturnType<typeof setTimeout>;
    const lost = () => { if (!stopped) { setState("off"); fetch(`/api/attempts/${attempt}/camera-off`, { method: "POST" }); } };
    const shoot = () => {
      const v = video.current;
      if (!v || !v.videoWidth) return;
      const c = document.createElement("canvas"); c.width = 320; c.height = 240;
      c.getContext("2d")!.drawImage(v, 0, 0, 320, 240);
      c.toBlob(b => { if (!b) return; const body = new FormData(); body.append("file", b, "shot.jpg"); fetch(`/api/attempts/${attempt}/snapshot`, { method: "POST", body }).catch(() => {}); }, "image/jpeg", 0.6);
    };
    (async () => {
      const need = await api(`exams/${exam}/camera-need`).catch(() => ({ required: false }));
      if (!need.required) { setState("none"); return; }
      try {
        stream = await openCamera();
        if (stopped) { stream.getTracks().forEach(t => t.stop()); return; }
        stream.getVideoTracks()[0].onended = lost;
        if (video.current) video.current.srcObject = stream;
        setState("on"); first = setTimeout(shoot, 2000); timer = setInterval(shoot, 15000);
      } catch { lost(); }
    })();
    return () => { stopped = true; clearInterval(timer); clearTimeout(first); stream?.getTracks().forEach(t => t.stop()); };
  }, [turn]);
  if (state === "none") return null;
  return <div className={`camera-box ${state}`}>
    <video ref={video} autoPlay muted playsInline />
    {state === "on" ? <small>● Camera on</small> : <button type="button" onClick={() => setTurn(turn + 1)}>Camera is off. Turn on</button>}
  </div>;
}

export function CameraWall({ exam }: { exam: number }) {
  const [data, setData] = useState<Row | null>(null);
  const [problems, setProblems] = useState(false);
  const [who, setWho] = useState<Row | null>(null);
  const [history, setHistory] = useState<Row[]>([]);
  const load = () => api(`exams/${exam}/camera`).then(setData).catch(() => {});
  useEffect(() => { load(); const t = setInterval(load, 7000); return () => clearInterval(t); }, []);
  if (!data?.required) return null;
  const level = (r: Row) => !r.writing || r.exempt ? "" : r.age === null || r.age > 45 ? "bad" : r.incidents ? "warn" : "ok";
  const act = (path: string, key: string, question: string, done: string) => {
    const value = prompt(question);
    if (value) api(`exams/${exam}/${path}`, { student_id: who!.student_id, [key]: value }).then(() => { toast(done); load(); }).catch(e => alert(e.message));
  };
  return <>
    <h4 className="group">Camera monitor</h4>
    <label className="show"><input type="checkbox" checked={problems} onChange={e => setProblems(e.target.checked)} />Show only students who need attention</label>
    <div className="wall">{data.rows.filter((r: Row) => !problems || ["bad", "warn"].includes(level(r))).map((r: Row) =>
      <button type="button" key={r.student_id} className={`cam ${level(r)}`} onClick={() => { setWho(r); setHistory([]); api(`exams/${exam}/camera/${r.student_id}`).then(setHistory); }}>
        {r.picture ? <img src={`/api/snapshots/${r.picture}`} alt={`Camera of ${r.name}`} /> : <span className="nopic">No picture</span>}
        <b>{r.name}</b><small>{r.reg_no}</small>
        <small>{r.exempt ? "Camera exempted" : r.submitted ? "Submitted" : !r.writing ? "Not started" : r.age === null ? "No picture yet" : `${r.age}s ago, left ${r.incidents}x`}</small>
      </button>)}</div>
    {who && <div className="overlay"><div className="modal wide" role="dialog" aria-modal="true">
      <header><h3>{who.name}</h3><button className="ghost" onClick={() => setWho(null)}>Close</button></header>
      <div className="confirm-actions">
        <button disabled={!who.writing} onClick={() => act("warn", "text", "Warning to show the student", "Warning sent")}>Send warning</button>
        <button className="ghost" onClick={() => act("camera-exempt", "reason", "Why may this student write without a camera?", "Student exempted")}>Allow without camera</button>
      </div>
      <div className="wall">{history.map(h => <figure key={h.id}><img src={`/api/snapshots/${h.id}`} alt="Snapshot" loading="lazy" /><figcaption>{new Date(h.at + "Z").toLocaleTimeString("en-GB", { timeZone: "Africa/Dar_es_Salaam" })}</figcaption></figure>)}</div>
      {history.length === 0 && <p>No pictures.</p>}
    </div></div>}
  </>;
}
