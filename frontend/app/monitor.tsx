"use client";
import { useEffect, useState } from "react";
import { api } from "./ui";
import { CameraWall } from "./camera";

type Row = Record<string, any>;
const tone: Row = { Writing: "chip blue", Submitted: "chip green", "Not started": "chip grey" };
const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export function Monitor({ exam, live }: { exam: number; live: boolean }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<Row | null>(null);
  useEffect(() => {
    if (!open) return;
    const load = () => api(`exams/${exam}/monitor`).then(setData).catch(() => {});
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [open]);
  const count = (state: string) => data?.rows.filter((r: Row) => r.state === state).length ?? 0;
  return <>
    <p><button className={live ? "" : "ghost"} onClick={() => setOpen(!open)}>{open ? "Hide monitor" : live ? "Live monitor" : "Attendance"}</button></p>
    {open && data && <>
      <div className="facts stats">{["Writing", "Submitted", "Not started"].map(k => <div key={k}><small>{k}</small><b>{count(k)}</b></div>)}</div>
      <table><thead><tr><th>Student</th><th>Number</th><th>Status</th><th>Answered</th><th>Time left</th><th>Left window</th></tr></thead>
        <tbody>{data.rows.map((r: Row, i: number) => <tr key={i}><td>{r.name}</td><td>{r.reg_no}</td><td><span className={tone[r.state]}>{r.state}</span></td>
          <td>{r.answered} of {data.questions}<div className="meter"><i style={{ width: `${(100 * r.answered) / data.questions}%` }} /></div></td>
          <td>{r.state === "Writing" ? clock(r.seconds) : "-"}</td><td><span className={r.incidents ? "chip red" : "chip green"}>{r.incidents}</span></td></tr>)}</tbody></table>
      <small>Updates every 5 seconds.</small>
      <CameraWall exam={exam} />
    </>}
  </>;
}
