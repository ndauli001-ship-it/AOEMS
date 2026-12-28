"use client";
import { useEffect, useRef, useState } from "react";
import { api, Form } from "./ui";
import { Course, Setup } from "./academic";
import { Csv } from "./bulk";
import { Programmes } from "./programmes";
import { Chat } from "./social";
import { ExamAlerts } from "./plan";
import { LateMarks, Semesters } from "./late";
import { ClipboardList } from "lucide-react";
import { Tasks } from "./tasks";
import { Avatar } from "./avatar";
import { Reviews } from "./reviews";
import { FileWarning } from "lucide-react";
import { MessageCircle } from "lucide-react";
import { GraduationCap } from "lucide-react";
import { ClipboardCheck, FileQuestion, FileText } from "lucide-react";
import { Modal, Overview, Toasts, toast } from "./kit";
import { BarChart3, Bell, BookOpen, Building2, CalendarClock, LayoutDashboard, LogOut, Megaphone, Menu, Moon, Settings2, Sun, UserCircle, UserPlus, Users, KeyRound } from "lucide-react";
import { Notifications, useNotifications } from "./flow";
import { Accounts, InstitutionForm, StudentCard } from "./institution";
import { Announcements, Performance, Profile, Upcoming } from "./extras";

type Row = Record<string, any>;
const TABS = [["overview", "Overview"], ["ca", "Assessment"], ["exams", "Examinations"], ["results", "Results"]];

function greeting() {
  const h = Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hour12: false, timeZone: "Africa/Dar_es_Salaam" }).format(new Date()));
  return h >= 5 && h < 12 ? "Good Morning" : h >= 12 && h < 18 ? "Good Afternoon" : "Good Evening";
}

export function Shell({ user, users, reload, signOut }: { user: Row; users: any[]; reload: () => Promise<void>; signOut: () => void }) {
  const [hash, setHash] = useState("");
  const [courses, setCourses] = useState<Row[]>([]);
  const [staff, setStaff] = useState<Row[]>([]);
  const [dark, setDark] = useState(false);
  const [find, setFind] = useState("");
  const [past, setPast] = useState(false);
  const [mini, setMini] = useState(false);
  const [drawer, setDrawer] = useState(false);
  useEffect(() => setDrawer(false), [hash]);
  const [notes, reloadNotes] = useNotifications(hash);
  const [mail, setMail] = useState(0);
  const seen = useRef(0);
  useEffect(() => {
    const check = () => api("chat-unread").then(r => {
      if (r.count > seen.current) { toast(`New message from ${r.from}`); reloadNotes(); }
      seen.current = r.count; setMail(r.count);
      document.title = r.count ? `(${r.count}) AOEMS` : "AOEMS";
    }).catch(() => {});
    check();
    const t = setInterval(check, 5000);
    return () => clearInterval(t);
  }, [hash]);
  const [info, setInfo] = useState<Row>({});
  useEffect(() => { api("public/institution").then(setInfo); }, []);
  const theme = (on: boolean) => { setDark(on); document.documentElement.dataset.theme = on ? "dark" : ""; try { localStorage.setItem("theme", on ? "dark" : ""); } catch {} };
  useEffect(() => { try { theme(localStorage.getItem("theme") === "dark"); } catch {} }, []);
  const role: string = user.role, admin = role === "admin";
  const load = () => api("my/offerings").then(setCourses);
  useEffect(() => {
    const read = () => setHash(location.hash.slice(1));
    read(); addEventListener("hashchange", read);
    if (admin || role === "hod") api("lecturers").then(setStaff);
    return () => removeEventListener("hashchange", read);
  }, []);
  const [page = "", id, tab = "overview"] = hash.split("-");
  const view = page || "dashboard";
  useEffect(() => { load(); }, [view]);
  const menu = [["dashboard", <LayoutDashboard size={18} key="i" />, "Dashboard"], ["courses", <BookOpen size={18} key="i" />, role === "student" || role === "lecturer" ? "My Courses" : "Course Offerings"],
    ["notifications", <Bell size={18} key="i" />, "Notifications"], ...(role !== "student" ? [["late", <ClipboardList size={18} key="i" />, "Late Marks"]] : []), ["reviews", <FileWarning size={18} key="i" />, "Result Reviews"], ["messages", <MessageCircle size={18} key="i" />, "Messages"], ["announcements", <Megaphone size={18} key="i" />, "Announcements"], ["upcoming", <CalendarClock size={18} key="i" />, "Upcoming"], ["performance", <BarChart3 size={18} key="i" />, role === "student" ? "My Progress" : "Performance"], ["profile", <UserCircle size={18} key="i" />, "My Profile"],
    ...(role === "lecturer" ? [["bank", <FileQuestion size={18} key="i" />, "Question Bank"], ["exams", <FileText size={18} key="i" />, "Examinations"], ["marking", <ClipboardCheck size={18} key="i" />, "Marking"]] : []),
    ...(admin ? [["users", <Users size={18} key="i" />, "User Accounts"], ["programmes", <GraduationCap size={18} key="i" />, "Programmes"], ["setup", <Settings2 size={18} key="i" />, "University Setup"], ["institution", <Building2 size={18} key="i" />, "Institution Settings"]] : [])];
  const title = (menu.find(m => m[0] === view)?.[2] ?? "Dashboard") as string;
  const current = courses.find(c => String(c.id) === id);
  const count = (r: string) => users.filter(u => u.role === r).length;
  const stats: [string, number][] = admin
    ? [["Students", count("student")], ["Lecturers", count("lecturer")], ["Heads of department", count("hod")], ["Course offerings", courses.length]]
    : role === "student" ? [["Courses this semester", courses.filter(c => c.current).length]]
    : [["Courses", courses.length], ["Student registrations", courses.reduce((n, c) => n + (c.students?.length ?? 0), 0)], ["Awaiting a lecturer", courses.filter(c => !c.lecturers.length).length]];
  const cards = (
    <div className="grid">
      {courses.filter(c => c.label.toLowerCase().includes(find.toLowerCase()) && c.current).map(c => <a key={c.id} className="card course" href={`#courses-${c.id}`}>
        <b>{c.label}</b><span>{c.lecturers.join(", ") || "No lecturer yet"}</span>
        {c.students && <span>{c.students.length} students</span>}
      </a>)}
      <div style={{ gridColumn: "1 / -1" }}><Semesters courses={courses} card={c => <a key={c.id} className="card course" href={`#courses-${c.id}`}><b>{c.label}</b><span>{c.lecturers.join(", ") || "No lecturer yet"}</span></a>} /></div>
      {!past && courses.length > 0 && !courses.some(c => c.current) && <div className="card">No courses in the current semester.</div>}
      {courses.length === 0 && <div className="card">No course offerings yet.</div>}
    </div>
  );
  return (
    <div className={`app${mini ? " mini" : ""}${drawer ? " open" : ""}`}>
      <Toasts />
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
      <aside>
        <div className="logo"><img src={info.logo || "/logo.svg"} alt="" width={38} height={38} /><div><b>{info.name || "AOEMS"}</b><small>Examination System</small></div></div>
        <nav>{menu.map(([key, icon, label]) => <a key={key as string} title={label as string} href={`#${key}`} className={view === key ? "on" : ""}>{icon}<span>{label}</span>{key === "messages" && mail > 0 && <b className="count" aria-label={`${mail} unread messages`}>{mail}</b>}</a>)}</nav>
        <button className="signout" onClick={signOut}><LogOut size={18} /><span>Sign Out</span></button>
      </aside>
      <div className="content">
        <header>
          <button className="ghost burger" aria-label="Toggle menu" onClick={() => innerWidth > 800 ? setMini(!mini) : setDrawer(!drawer)}><Menu size={18} /></button>
          <div><small>Home / {title}</small><h1>{current?.label ?? title}</h1></div>
          <div className="who"><a className="badge" href="#notifications" aria-label="Notifications"><Bell size={14} /> {notes.filter(n => !n.read).length}</a><Avatar id={user.id} name={user.name} /><div><b>{user.name}</b><small>{role.toUpperCase()}</small></div>
            <button className="ghost" onClick={() => theme(!dark)}>{dark ? <Sun size={16} aria-label="Light" /> : <Moon size={16} aria-label="Dark" />}</button></div>
        </header>
        <main>
          {view === "dashboard" && <>
            <div className="hello"><h2>{greeting()}, {user.name.split(" ")[0]}</h2><p>Here is an overview of your {admin ? "institution" : "academic work"}.</p></div>
            <div className="grid">{stats.map(([label, n]) => <div key={label} className="card stat"><span>{label}</span><b>{n}</b></div>)}</div>
            {role === "student" && <StudentCard />}
            {(admin || role === "hod") && <p><a href="/api/reports/department">Download department report (Excel)</a></p>}
            {role !== "admin" && <ExamAlerts />}
            <Tasks role={role} />
            <Overview admin={admin} users={users} courses={courses.filter(c => c.current)} notes={notes.filter(n => { const m = /^courses-(\d+)/.exec(n.link); return !m || courses.some(c => c.current && c.id === Number(m[1])); })} />
            <h3>{admin ? "Course offerings" : "Your courses"}</h3>{cards}
          </>}
          {view === "courses" && (current ? <>
            <p className="tabs">{[...TABS, ...(role !== "student" ? [["plan", "CA Plan"], ["sheet", "CA Marks"]] : [["plan", "CA Plan"]]), ...(role === "lecturer" ? [["bank", "Question Bank"], ["marking", "Marking"]] : [])].map(([k, l]) => <a key={k} className={tab === k ? "on" : ""} href={`#courses-${id}-${k}`}>{l}</a>)}</p>
            <div className="card" key={`${id}${tab}`}><Course o={current} role={role} tab={tab} staff={staff} users={users} reload={load} /></div>
          </> : <><input className="search" placeholder="Search courses" aria-label="Search courses" value={find} onChange={e => setFind(e.target.value)} />{cards}</>)}
          {view === "announcements" && <Announcements role={role} courses={courses} />}
          {view === "notifications" && <Notifications rows={notes} reload={reloadNotes} />}
          {view === "late" && <LateMarks role={role} courses={courses} />}
          {view === "reviews" && <Reviews role={role} courses={courses} />}
          {view === "messages" && <Chat />}
          {view === "upcoming" && <Upcoming />}
          {view === "performance" && <Performance role={role} />}
          {view === "profile" && <Profile user={user} signOut={signOut} />}
          {["bank", "exams", "marking"].includes(view) && <>
            {courses.some(c => !c.current) && <p><button className="ghost" onClick={() => setPast(!past)}>{past ? "Show this semester" : "Show other semesters"}</button></p>}
            <p>{courses.length ? "Choose a course:" : "No course is allocated to you yet. Ask your HOD or administrator to allocate one."}</p>
            <div className="grid">{courses.filter(c => c.current !== past).map(c => <a key={c.id} className="card course" href={`#courses-${c.id}-${view}`}><b>{c.label}</b></a>)}</div>
          </>}
          {view === "programmes" && admin && <Programmes />}
          {view === "setup" && admin && <Setup users={users} />}
          {view === "institution" && admin && <InstitutionForm />}
          {view === "users" && admin && <>
            <p className="actions">
              <Modal title="Create account" label={<><UserPlus size={16} /> New account</>}>{close =>
                <Form role action="Create account" fields={[["name", "Full name"], ["email", "Email", "email"], ["reg_no", "Registration number or staff ID"]]} onSend={async d => { const made = await api("users", d); await reload(); close(); alert(`First password (last name in capitals): ${made.temporary_password}`); }} />}</Modal>
            </p>
            <Accounts users={users} me={user.id} reload={reload} />
          </>}
        </main>
      </div>
    </div>
  );
}
