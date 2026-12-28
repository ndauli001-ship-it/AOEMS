"use client";
import { useEffect, useState } from "react";
import { api, Form } from "./ui";
import { Shell } from "./shell";

type User = { id: number; name: string; email: string; role: string; must_change_password: boolean; active: boolean };
function Slides({ images }: { images: string[] }) {
  const [at, setAt] = useState(0);
  useEffect(() => { const t = setInterval(() => setAt(n => n + 1), 5000); return () => clearInterval(t); }, []);
  if (!images.length) return <img className="hero" src="/hero.svg" alt="" />;
  return <div className="slides">{images.map((src, i) => <img key={i} src={src} alt="" className={i === at % images.length ? "on" : ""} />)}
    <div>{images.map((_, i) => <button key={i} aria-label={`Slide ${i + 1}`} className={i === at % images.length ? "on" : ""} onClick={() => setAt(i)} />)}</div></div>;
}

export default function Home() {
  const [user, setUser] = useState<User | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [forgot, setForgot] = useState(false);
  const [info, setInfo] = useState<Record<string, string>>({});
  useEffect(() => { api("public/institution").then(setInfo).catch(() => {}); }, []);
  useEffect(() => { api("me").then(setUser).catch(() => {}).finally(() => setLoading(false)); }, []);
  const isAdmin = user?.role === "admin" && !user.must_change_password;
  useEffect(() => { if (isAdmin) api("users").then(setUsers); }, [isAdmin]);

  if (loading) return <main><div className="glass">Loading</div></main>;
  if (!user) return (
    <div className="login">
      <section className="brand">
        <img src={info.logo || "/logo.svg"} alt="Logo" width={90} height={90} />
        <h1>{info.name || "AOEMS"}</h1>
        <h2>Advanced Online Examination Management System</h2>
        <p className="motto">{info.motto || "Fair assessment. Trusted results."}</p>
        <Slides images={[1, 2, 3, 4, 5].map(i => info[`slide${i}`]).filter(Boolean)} />
      </section>
      <section className="side">
        <div>
          <h2>Welcome back</h2>
          <p>Sign in with your university account.</p>
          <Form action="Sign in" fields={[["email", "Username"], ["password", "Password", "password"]]} onSend={async d => setUser(await api("login", d))} />
          <p className="help"><button type="button" className="link" onClick={() => setForgot(!forgot)}>Forgot password?</button></p>
          {forgot && <p className="help">Ask your system administrator for a temporary password. You will set a new one when you sign in.</p>}
        </div>
      </section>
    </div>
  );
  if (user.must_change_password) return (
    <main style={{ maxWidth: 420 }}><div className="glass"><h1>Change your password</h1>
      <p>Use 12+ characters with upper case, lower case, a digit and a symbol.</p>
      <Form action="Change password" fields={[["current", "Temporary password", "password"], ["new", "New password", "password"], ["confirm", "Confirm new password", "password"]]} onSend={async d => setUser(await api("password", d))} />
    </div></main>
  );
  return <Shell user={user} users={users} reload={async () => setUsers(await api("users"))}
    signOut={async () => { await api("logout", {}); location.hash = ""; setUser(null); setUsers([]); }} />;
}
