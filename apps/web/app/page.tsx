"use client";
import { useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
type Ev = { event: string; data: any };

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [projectId, setProjectId] = useState<string | null>(null);
  const [desc, setDesc] = useState("Investigate the login bug in auth, fix it and run tests");
  const [events, setEvents] = useState<Ev[]>([]);
  const [task, setTask] = useState<any>(null); const [approvals, setApprovals] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const es = useRef<EventSource | null>(null);

  const call = async (path: string, init: RequestInit = {}, tk = token) => {
    const r = await fetch(API + path, { ...init, headers: { "Content-Type": "application/json",
      ...(tk ? { Authorization: `Bearer ${tk}` } : {}) } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
    return r.json();
  };

  const auth = async (mode: "login" | "register") => {
    try {
      const t = await call(`/auth/${mode}`, { method: "POST", body: JSON.stringify({ email, password }) }, null);
      setToken(t.access_token);
      const p = await call("/projects", { method: "POST", body: JSON.stringify(
        { name: "Demo", workspace_name: "demo-app", test_command: "pytest -q" }) }, t.access_token);
      setProjectId(p.id); setMsg("");
    } catch (e: any) { setMsg(String(e.message)); }
  };

  const refresh = async (id: string) => {
    const d = await call(`/tasks/${id}`); setTask(d.task); setApprovals(d.approvals);
  };

  const start = async () => {
    setEvents([]); setTask(null); setApprovals([]);
    const r = await call(`/projects/${projectId}/tasks`, { method: "POST", body: JSON.stringify({ description: desc }) });
    es.current?.close();
    const src = new EventSource(`${API}/tasks/${r.task_id}/events?token=${token}`);
    es.current = src;
    ["task.plan", "agent.started", "agent.completed", "agent.failed", "agent.skipped", "task.finalized", "task.status"]
      .forEach(n => src.addEventListener(n, (e) => setEvents(v => [...v, { event: n, data: JSON.parse((e as MessageEvent).data) }])));
    src.addEventListener("end", () => { src.close(); refresh(r.task_id); });
  };

  const decide = async (id: string, decision: "approve" | "reject") => {
    await call(`/approvals/${id}/decision`, { method: "POST", body: JSON.stringify({ decision }) });
    if (task) refresh(task.id);
  };

  if (!token) return (
    <main><h1>NEXUS AI</h1><div className="card"><div className="row">
      <input placeholder="email" value={email} onChange={e => setEmail(e.target.value)} />
      <input placeholder="password (8+ chars)" type="password" value={password} onChange={e => setPassword(e.target.value)} />
      <button onClick={() => auth("login")}>Log in</button><button onClick={() => auth("register")}>Register</button>
    </div>{msg && <p>{msg}</p>}</div></main>);

  return (
    <main><h1>NEXUS AI</h1>
      <div className="card"><textarea rows={3} style={{ width: "100%" }} value={desc} onChange={e => setDesc(e.target.value)} />
        <p><button onClick={start}>Run agents (propose only)</button></p></div>
      <div className="card"><h3>Live agent activity</h3>
        {events.map((e, i) => <div className="ev" key={i}><b>{e.event}</b> {JSON.stringify(e.data)}</div>)}</div>
      {task?.result && <div className="card"><h3>Result — {task.status}</h3>
        <p><b>Root cause:</b> {task.result.root_cause}</p>
        <p><b>Recommendation:</b> {task.result.effective_recommendation} {task.result.downgrade_reasons?.join("; ")}</p>
        <p><b>Tests:</b> {task.result.test?.status} {task.result.test?.reason ?? ""}</p>
        <pre>{task.result.diff}</pre>
        {approvals.filter(a => a.status === "pending").map(a => (
          <div className="row" key={a.id}><button onClick={() => decide(a.id, "approve")}>Approve</button>
            <button className="alt" onClick={() => decide(a.id, "reject")}>Reject</button></div>))}
      </div>}
      {task?.error && <div className="card">Error: {task.error}</div>}
    </main>);
}
