"use client";
import { useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
const AGENTS = ["repository", "investigator", "coding", "test", "security", "reviewer"] as const;

type Ev = { event: string; data: Record<string, any> };
type AgentState = { status: string; durationMs?: number };

function DiffViewer({ diff }: { diff: string }) {
  const lines = diff.replace(/\r\n/g, "\n").split("\n");
  if (lines[lines.length - 1] === "") lines.pop();
  return (
    <div className="diff" role="region" aria-label="Unified diff">
      {lines.map((line, idx) => {
        let cls = "diff-ctx";
        if (line.startsWith("diff --git") || line.startsWith("--- ") || line.startsWith("+++ ")) cls = "diff-file";
        else if (line.startsWith("@@")) cls = "diff-hunk";
        else if (line.startsWith("+")) cls = "diff-add";
        else if (line.startsWith("-")) cls = "diff-del";
        return (
          <div className={`diff-line ${cls}`} key={idx}>
            <span className="diff-num">{idx + 1}</span>
            <span>{line || " "}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [projectId, setProjectId] = useState<string | null>(null);
  const [desc, setDesc] = useState("Investigate the login bug in auth, fix it and run tests");
  const [events, setEvents] = useState<Ev[]>([]);
  const [agentStates, setAgentStates] = useState<Record<string, AgentState>>({});
  const [task, setTask] = useState<any>(null);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [deciding, setDeciding] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const es = useRef<EventSource | null>(null);

  const call = async (path: string, init: RequestInit = {}, tk = token) => {
    const r = await fetch(API + path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(tk ? { Authorization: `Bearer ${tk}` } : {}),
      },
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
    return r.json();
  };

  const auth = async (mode: "login" | "register") => {
    try {
      setMsg("");
      const t = await call(`/auth/${mode}`, { method: "POST", body: JSON.stringify({ email, password }) }, null);
      setToken(t.access_token);
      const p = await call(
        "/projects",
        { method: "POST", body: JSON.stringify({ name: "Demo", workspace_name: "demo-app", test_command: "pytest -q" }) },
        t.access_token
      );
      setProjectId(p.id);
    } catch (e: any) {
      setMsg(String(e.message));
    }
  };

  const refresh = async (id: string) => {
    const d = await call(`/tasks/${id}`);
    setTask(d.task);
    setApprovals(d.approvals);
  };

  const start = async () => {
    try {
      setMsg("");
      setBusy(true);
      setEvents([]);
      setAgentStates({});
      setTask(null);
      setApprovals([]);
      const r = await call(`/projects/${projectId}/tasks`, { method: "POST", body: JSON.stringify({ description: desc }) });
      const st = await call(`/tasks/${r.task_id}/stream-token`, { method: "POST" });
      es.current?.close();
      const src = new EventSource(`${API}/tasks/${r.task_id}/events?token=${encodeURIComponent(st.stream_token)}`);
      es.current = src;
      ["task.plan", "agent.started", "agent.completed", "agent.failed", "agent.skipped", "task.finalized", "task.status"].forEach((n) =>
        src.addEventListener(n, (e) => {
          const data = JSON.parse((e as MessageEvent).data);
          setEvents((v) => [...v, { event: n, data }]);
          if (data.agent && n.startsWith("agent.")) {
            const status = n.replace("agent.", "");
            setAgentStates((prev) => ({
              ...prev,
              [data.agent]: { status, durationMs: data.duration_ms },
            }));
          }
        })
      );
      src.addEventListener("end", () => {
        src.close();
        setBusy(false);
        refresh(r.task_id).catch((e) => setMsg(String(e.message)));
      });
      src.onerror = () => {
        src.close();
        setBusy(false);
        refresh(r.task_id).catch(() => {});
      };
    } catch (e: any) {
      setBusy(false);
      setMsg(String(e.message));
    }
  };

  const decide = async (id: string, decision: "approve" | "reject") => {
    try {
      setMsg("");
      setDeciding(id);
      await call(`/approvals/${id}/decision`, { method: "POST", body: JSON.stringify({ decision }) });
      if (task) await refresh(task.id);
    } catch (e: any) {
      setMsg(String(e.message));
    } finally {
      setDeciding(null);
    }
  };

  if (!token) {
    return (
      <main>
        <h1>NEXUS AI</h1>
        <p className="subtitle">Autonomous multi-agent software engineering with human-in-the-loop approval.</p>
        <div className="card">
          <div className="row">
            <input placeholder="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input placeholder="password (8+ chars)" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
            <button onClick={() => auth("login")}>Log in</button>
            <button onClick={() => auth("register")}>Register</button>
          </div>
          {msg && <div className="error-box">{msg}</div>}
        </div>
      </main>
    );
  }

  return (
    <main>
      <h1>NEXUS AI</h1>
      <p className="subtitle">Propose-only pipeline: Repository → Investigator → Coding → Test → Security → Reviewer</p>

      <div className="card">
        <textarea rows={3} style={{ width: "100%" }} value={desc} onChange={(e) => setDesc(e.target.value)} />
        <div className="row" style={{ marginTop: 10 }}>
          <button onClick={start} disabled={busy}>
            {busy ? "Running agents..." : "Run agents (propose only)"}
          </button>
        </div>
        {msg && <div className="error-box">{msg}</div>}
      </div>

      <div className="card">
        <h3>Live agent pipeline</h3>
        <div className="pipeline">
          {AGENTS.map((name) => {
            const st = agentStates[name]?.status ?? "pending";
            const ms = agentStates[name]?.durationMs;
            return (
              <span key={name} className={`badge badge-${st}`}>
                {name}
                {typeof ms === "number" && <span className="badge-ms">{ms}ms</span>}
              </span>
            );
          })}
        </div>
        {events.length > 0 && (
          <div>
            {events.map((e, i) => (
              <div className="ev" key={i}>
                <b className="ev-name">{e.event}</b>
                {JSON.stringify(e.data)}
              </div>
            ))}
          </div>
        )}
      </div>

      {task?.result && (
        <div className="card">
          <div className="row between" style={{ marginBottom: 8 }}>
            <h3 style={{ margin: 0 }}>Result</h3>
            <span className={`badge badge-${task.status}`}>{String(task.status).replace(/_/g, " ")}</span>
          </div>

          <div className="meta-grid">
            <div className="meta-box">
              <div className="meta-label">Recommendation</div>
              <span className={`badge badge-${task.result.effective_recommendation}`}>
                {String(task.result.effective_recommendation).replace(/_/g, " ")}
              </span>
              {task.result.downgrade_reasons?.length > 0 && (
                <div style={{ marginTop: 6, color: "#cbd5e1" }}>{task.result.downgrade_reasons.join("; ")}</div>
              )}
            </div>
            <div className="meta-box">
              <div className="meta-label">Tests</div>
              <span className={`badge badge-${task.result.test?.status ?? "not_run"}`}>
                {String(task.result.test?.status ?? "not_run").replace(/_/g, " ")}
              </span>
              {task.result.test?.reason && (
                <div style={{ marginTop: 6, color: "#cbd5e1" }}>{task.result.test.reason}</div>
              )}
            </div>
          </div>

          {task.result.root_cause && (
            <p style={{ margin: "10px 0", fontSize: 14 }}>
              <b>Root cause:</b> {task.result.root_cause}
            </p>
          )}

          {task.result.diff && <DiffViewer diff={task.result.diff} />}

          {approvals.map((a) => (
            <div className="row between" key={a.id} style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid #232f4f" }}>
              <div className="row">
                <span className={`badge badge-${a.status}`}>Approval: {a.status}</span>
                {a.payload?.pr_url && (
                  <a className="pr-link" href={a.payload.pr_url} target="_blank" rel="noopener noreferrer">
                    View Pull Request →
                  </a>
                )}
              </div>
              {a.status === "pending" && (
                <div className="row">
                  <button className="approve" disabled={deciding === a.id} onClick={() => decide(a.id, "approve")}>
                    {deciding === a.id ? "Applying..." : "Approve & Patch"}
                  </button>
                  <button className="alt" disabled={deciding === a.id} onClick={() => decide(a.id, "reject")}>
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {task?.error && (
        <div className="card">
          <div className="error-box" style={{ marginTop: 0 }}>
            <b>Task error:</b> {task.error}
          </div>
        </div>
      )}
    </main>
  );
}
