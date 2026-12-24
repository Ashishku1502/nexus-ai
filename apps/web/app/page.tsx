"use client";
import { useEffect, useRef, useState } from "react";

const DEFAULT_API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
const AGENTS = ["repository", "investigator", "coding", "test", "security", "reviewer"] as const;
const WORKSPACES = [
  { id: "demo-app", label: "demo-app (auth prefix bug)", prompt: "Investigate the login bug in auth, fix it and run tests" },
  { id: "eval-off-by-one", label: "eval-off-by-one (pagination)", prompt: "Fix the off-by-one bug in paginate() so page 1 returns the first page" },
  { id: "eval-zero-div", label: "eval-zero-div (average)", prompt: "Fix average() in stats.py so passing an empty list returns 0.0" },
  { id: "eval-mutable-default", label: "eval-mutable-default (mutable default)", prompt: "Fix add_tag() in tags.py so separate calls without an explicit tags list do not share state" },
  { id: "eval-case-email", label: "eval-case-email (email normalization)", prompt: "Fix find_user() in users.py so email lookups are case-insensitive and ignore leading/trailing whitespace" },
  { id: "eval-discount-clamp", label: "eval-discount-clamp (discount clamp)", prompt: "Fix apply_discount() in pricing.py so a discount larger than the subtotal clamps the total at 0.0 instead of going negative" },
  { id: "eval-leap-year", label: "eval-leap-year (leap year)", prompt: "Fix is_leap_year() in calendar_utils.py to follow the Gregorian rule including century years divisible by 100 and 400" },
  { id: "eval-rate-limit", label: "eval-rate-limit (rate limit)", prompt: "Fix is_allowed() in limiter.py so requests are rejected once current_count reaches max_requests" },
];

type Ev = { event: string; data: Record<string, any> };
type AgentState = { status: string; durationMs?: number };

function DiffViewer({ diff, files }: { diff: string; files?: string[] }) {
  const [copied, setCopied] = useState(false);
  const lines = diff.replace(/\r\n/g, "\n").split("\n");
  if (lines[lines.length - 1] === "") lines.pop();

  const adds = lines.filter((l) => l.startsWith("+") && !l.startsWith("+++ ")).length;
  const dels = lines.filter((l) => l.startsWith("-") && !l.startsWith("--- ")).length;

  const copyDiff = async () => {
    await navigator.clipboard.writeText(diff);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const downloadDiff = () => {
    const blob = new Blob([diff], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nexus-patch.diff";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="diff-wrap" role="region" aria-label="Unified diff">
      <div className="diff-toolbar">
        <div className="row">
          <span className="mono" style={{ color: "#e2e8f0" }}>
            {files?.length ? files.join(", ") : "Proposed Patch"}
          </span>
          <div className="diff-stats">
            <span className="stat-add">+{adds}</span>
            <span className="stat-del">-{dels}</span>
          </div>
        </div>
        <div className="row">
          <button className="chip" type="button" onClick={downloadDiff}>
            Download .diff
          </button>
          <button className="chip" type="button" onClick={copyDiff}>
            {copied ? "Copied" : "Copy diff"}
          </button>
        </div>
      </div>
      <div className="diff-scroll">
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
    </div>
  );
}

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [me, setMe] = useState<any>(null);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authModeBusy, setAuthModeBusy] = useState<"login" | "register" | null>(null);
  const [workspaceName, setWorkspaceName] = useState("demo-app");
  const [projectId, setProjectId] = useState<string | null>(null);
  const [githubRepo, setGithubRepo] = useState("");
  const [defaultBranch, setDefaultBranch] = useState("main");
  const [testCommand, setTestCommand] = useState("pytest -q");
  const [showRepoConfig, setShowRepoConfig] = useState(false);
  const [savingProject, setSavingProject] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [apiBase, setApiBase] = useState(DEFAULT_API);
  const [apiBaseInput, setApiBaseInput] = useState(DEFAULT_API);
  const [showSettings, setShowSettings] = useState(false);
  const [showAbout, setShowAbout] = useState(false);
  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);
  const [desc, setDesc] = useState(WORKSPACES[0].prompt);
  const [events, setEvents] = useState<Ev[]>([]);
  const [agentStates, setAgentStates] = useState<Record<string, AgentState>>({});
  const [agentRuns, setAgentRuns] = useState<Record<string, any>>({});
  const [expandedAgent, setExpandedAgent] = useState<string | null>(null);
  const [task, setTask] = useState<any>(null);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [historyFilter, setHistoryFilter] = useState("all");
  const [historyQuery, setHistoryQuery] = useState("");
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [auditFilter, setAuditFilter] = useState("all");
  const [sidebarTab, setSidebarTab] = useState<"all" | "pipeline" | "events" | "tasks" | "audit">("all");
  const [enabledAgents, setEnabledAgents] = useState<string[]>([...AGENTS]);
  const [busy, setBusy] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [deciding, setDeciding] = useState<string | null>(null);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const es = useRef<EventSource | null>(null);

  const formatDetail = (detail: unknown, fallback: string) => {
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d: any) => {
          const loc = Array.isArray(d?.loc) ? d.loc.filter((x: unknown) => x !== "body").join(".") : "";
          const rawMsg = d?.msg ? String(d.msg) : "";
          if (loc === "email" && rawMsg.includes("match pattern")) {
            return "Please enter a valid email address (e.g. dev@example.com)";
          }
          return rawMsg ? (loc ? `${loc}: ${rawMsg}` : rawMsg) : JSON.stringify(d);
        })
        .join("; ");
    }
    return detail ? JSON.stringify(detail) : fallback;
  };

  const call = async (path: string, init: RequestInit = {}, tk = token, base = apiBase) => {
    let r: Response;
    try {
      r = await fetch(base + path, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(tk ? { Authorization: `Bearer ${tk}` } : {}),
          ...(init.headers as Record<string, string> | undefined),
        },
      });
    } catch {
      throw new Error(`Cannot reach API (${base}). Make sure the backend server is running.`);
    }
    if (!r.ok) {
      if (r.status === 401 && tk) {
        es.current?.close();
        window.sessionStorage.removeItem("nexus_token");
        window.sessionStorage.removeItem("nexus_email");
        setToken(null);
        setProjectId(null);
      }
      const body = await r.json().catch(() => ({}));
      throw new Error(formatDetail(body?.detail, r.statusText));
    }
    return r.json();
  };

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("nexus_theme") === "light" ? "light" : "dark";
    setTheme(savedTheme);
    document.documentElement.dataset.theme = savedTheme;
    const savedApi = (window.localStorage.getItem("nexus_api_url") || "").trim().replace(/\/+$/, "");
    const activeApi = savedApi || DEFAULT_API;
    setApiBase(activeApi);
    setApiBaseInput(activeApi);
    const savedToken = window.sessionStorage.getItem("nexus_token");
    const savedEmail = window.sessionStorage.getItem("nexus_email") ?? "";
    if (savedToken) {
      setToken(savedToken);
      setEmail(savedEmail);
      ensureProject(workspaceName, savedToken, activeApi)
        .then(() => Promise.all([loadHistory(savedToken, activeApi), loadAuditLogs(savedToken, activeApi), loadMe(savedToken, activeApi)]))
        .catch(() => {});
    }
    return () => es.current?.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setShowAbout(false);
        setShowSettings(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const healthUrl = `${apiBase.replace(/\/api\/v1$/, "")}/health`;
    const checkHealth = () => {
      fetch(healthUrl)
        .then((r) => setApiHealthy(r.ok))
        .catch(() => setApiHealthy(false));
    };
    checkHealth();
    const timer = window.setInterval(checkHealth, 5000);
    return () => window.clearInterval(timer);
  }, [apiBase]);

  const ensureProject = async (ws: string, tk = token, base = apiBase) => {
    const existing = await call("/projects", {}, tk, base);
    const match = Array.isArray(existing) ? existing.find((p: any) => p.workspace_name === ws) : null;
    if (match) {
      setProjectId(match.id);
      setGithubRepo(match.github_repository ?? "");
      setDefaultBranch(match.default_branch ?? "main");
      setTestCommand(match.test_command ?? "pytest -q");
      return match.id as string;
    }
    const p = await call(
      "/projects",
      {
        method: "POST",
        body: JSON.stringify({
          name: ws,
          workspace_name: ws,
          github_repository: null,
          default_branch: "main",
          test_command: "pytest -q",
        }),
      },
      tk,
      base
    );
    setProjectId(p.id);
    setGithubRepo(p.github_repository ?? "");
    setDefaultBranch(p.default_branch ?? "main");
    setTestCommand(p.test_command ?? "pytest -q");
    return p.id as string;
  };

  const saveProjectConfig = async () => {
    try {
      setMsg("");
      setSavingProject(true);
      const pid = projectId ?? (await ensureProject(workspaceName));
      const updated = await call(`/projects/${pid}`, {
        method: "PATCH",
        body: JSON.stringify({
          github_repository: githubRepo.trim() || null,
          default_branch: defaultBranch.trim() || "main",
          test_command: testCommand.trim() || null,
        }),
      });
      setGithubRepo(updated.github_repository ?? "");
      setDefaultBranch(updated.default_branch ?? "main");
      setTestCommand(updated.test_command ?? "");
    } catch (e: any) {
      setMsg(String(e.message));
    } finally {
      setSavingProject(false);
    }
  };

  const auth = async (mode: "login" | "register") => {
    const cleanEmail = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setMsg("Please enter a valid email address (e.g. dev@example.com).");
      return;
    }
    if (!password) {
      setMsg("Please enter your password.");
      return;
    }
    if (mode === "register" && password.length < 8) {
      setMsg("Password must be at least 8 characters.");
      return;
    }
    try {
      setMsg("");
      setAuthBusy(true);
      setAuthModeBusy(mode);
      const payload =
        mode === "register" && fullName.trim()
          ? { email: cleanEmail, password, full_name: fullName.trim() }
          : { email: cleanEmail, password };
      const t = await call(`/auth/${mode}`, { method: "POST", body: JSON.stringify(payload) }, null);
      await ensureProject(workspaceName, t.access_token);
      window.sessionStorage.setItem("nexus_token", t.access_token);
      window.sessionStorage.setItem("nexus_email", cleanEmail);
      setToken(t.access_token);
      setEmail(cleanEmail);
      setPassword("");
      await Promise.allSettled([loadHistory(t.access_token), loadAuditLogs(t.access_token), loadMe(t.access_token)]);
    } catch (e: any) {
      setMsg(String(e.message));
    } finally {
      setAuthBusy(false);
      setAuthModeBusy(null);
    }
  };

  const switchWorkspace = async (ws: string) => {
    setWorkspaceName(ws);
    const preset = WORKSPACES.find((w) => w.id === ws);
    if (preset) setDesc(preset.prompt);
    if (token) {
      try {
        await ensureProject(ws, token);
      } catch (e: any) {
        setMsg(String(e.message));
      }
    }
  };

  const loadHistory = async (tk = token, base = apiBase) => {
    const items = await call("/tasks", {}, tk, base);
    setHistory(Array.isArray(items) ? items : []);
  };

  const loadAuditLogs = async (tk = token, base = apiBase) => {
    const items = await call("/audit-logs", {}, tk, base);
    setAuditLogs(Array.isArray(items) ? items : []);
  };

  const loadMe = async (tk = token, base = apiBase) => {
    const profile = await call("/auth/me", {}, tk, base);
    setMe(profile);
  };

  const applyAgentRuns = (runs: any[]) => {
    const nextStates: Record<string, AgentState> = {};
    const nextRuns: Record<string, any> = {};
    for (const r of runs) {
      const durationMs =
        r.started_at && r.finished_at
          ? Math.max(0, new Date(r.finished_at).getTime() - new Date(r.started_at).getTime())
          : undefined;
      nextStates[r.agent_name] = { status: r.status, durationMs };
      nextRuns[r.agent_name] = r;
    }
    setAgentStates(nextStates);
    setAgentRuns(nextRuns);
  };

  const refresh = async (id: string) => {
    const [d, runs] = await Promise.all([call(`/tasks/${id}`), call(`/tasks/${id}/agents`).catch(() => [])]);
    setTask(d.task);
    setApprovals(d.approvals);
    if (Array.isArray(runs) && runs.length > 0) applyAgentRuns(runs);
    loadHistory().catch(() => {});
    loadAuditLogs().catch(() => {});
  };

  const openTask = async (id: string) => {
    try {
      setMsg("");
      es.current?.close();
      setBusy(false);
      setEvents([]);
      setExpandedAgent(null);
      const [d, runs] = await Promise.all([call(`/tasks/${id}`), call(`/tasks/${id}/agents`)]);
      setTask(d.task);
      setApprovals(d.approvals);
      if (Array.isArray(runs)) applyAgentRuns(runs);
    } catch (e: any) {
      setMsg(String(e.message));
    }
  };

  const toggleAgent = (name: string) => {
    setEnabledAgents((prev) =>
      prev.includes(name) ? (prev.length > 1 ? prev.filter((a) => a !== name) : prev) : AGENTS.filter((a) => a === name || prev.includes(a))
    );
  };

  const reuseTask = (t: any) => {
    if (!t) return;
    if (typeof t.description === "string") setDesc(t.description);
    if (Array.isArray(t.execution_plan) && t.execution_plan.length > 0) {
      const valid = AGENTS.filter((a) => t.execution_plan.includes(a));
      if (valid.length > 0) setEnabledAgents(valid);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const start = async () => {
    if (desc.trim().length < 10) {
      setMsg("Task description must be at least 10 characters.");
      return;
    }
    if (enabledAgents.length === 0) {
      setMsg("Select at least one agent.");
      return;
    }
    try {
      setMsg("");
      setBusy(true);
      setEvents([]);
      setAgentStates({});
      setAgentRuns({});
      setExpandedAgent(null);
      setTask(null);
      setApprovals([]);
      const pid = projectId ?? (await ensureProject(workspaceName));
      const r = await call(`/projects/${pid}/tasks`, {
        method: "POST",
        body: JSON.stringify({ description: desc, enabled_agents: enabledAgents }),
      });
      const st = await call(`/tasks/${r.task_id}/stream-token`, { method: "POST" });
      es.current?.close();
      const src = new EventSource(`${apiBase}/tasks/${r.task_id}/events?token=${encodeURIComponent(st.stream_token)}`);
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
        refresh(r.task_id).catch((e) => setMsg(`Stream disconnected: ${String(e.message)}`));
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
      const comment = comments[id]?.trim() || undefined;
      await call(`/approvals/${id}/decision`, { method: "POST", body: JSON.stringify({ decision, comment }) });
      if (task) await refresh(task.id);
    } catch (e: any) {
      setMsg(String(e.message));
    } finally {
      setDeciding(null);
    }
  };

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    window.localStorage.setItem("nexus_theme", next);
  };

  const saveApiUrl = () => {
    let cleaned = apiBaseInput.trim().replace(/\/+$/, "") || DEFAULT_API;
    if (cleaned !== DEFAULT_API && !cleaned.endsWith("/api/v1")) {
      cleaned = `${cleaned}/api/v1`;
    }
    setApiBase(cleaned);
    setApiBaseInput(cleaned);
    if (cleaned === DEFAULT_API) window.localStorage.removeItem("nexus_api_url");
    else window.localStorage.setItem("nexus_api_url", cleaned);
    setMsg("");
  };

  const resetApiUrl = () => {
    window.localStorage.removeItem("nexus_api_url");
    setApiBase(DEFAULT_API);
    setApiBaseInput(DEFAULT_API);
    setMsg("");
  };

  const renderAboutModal = () =>
    showAbout ? (
      <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="About NEXUS AI" onClick={() => setShowAbout(false)}>
        <div className="modal-card" onClick={(e) => e.stopPropagation()}>
          <div className="card-header">
            <h2 className="card-title">About NEXUS AI</h2>
            <button className="chip" type="button" onClick={() => setShowAbout(false)}>
              Close
            </button>
          </div>
          <p style={{ marginTop: 0, fontSize: 13.5, lineHeight: 1.55 }}>
            Describe a bug in plain English. <b>NEXUS AI</b> assigns a team of AI helpers to find the cause, write a small fix, check it for safety, and wait for <b>your approval</b> before any code is changed.
          </p>
          <div className="summary-box">
            <div className="meta-label">How It Works (Step by Step)</div>
            <ol style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 13, lineHeight: 1.65 }}>
              <li><b>Repository</b> — Finds the files related to your bug.</li>
              <li><b>Investigator</b> — Explains the root cause with proof from the code.</li>
              <li><b>Coding</b> — Writes a small, focused code change (a diff).</li>
              <li><b>Test Runner</b> — Runs automated tests if the sandbox is enabled.</li>
              <li><b>Security</b> — Checks the fix for common security risks.</li>
              <li><b>Reviewer</b> — Gives a final review before you decide.</li>
              <li><b>You Approve or Reject</b> — Nothing changes until you click <b>Approve &amp; Patch</b>.</li>
            </ol>
          </div>
          <div className="summary-box">
            <div className="meta-label">Why It Is Safe</div>
            <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 13, lineHeight: 1.65 }}>
              <li>Never merges or pushes code automatically.</li>
              <li>Every organization only sees its own projects, tasks, and logs.</li>
              <li>Works offline in demo mode — no AI key needed to try it.</li>
            </ul>
          </div>
          <div className="row" style={{ marginTop: 14 }}>
            <a className="pr-link" href="https://github.com/Ashishku1502/nexus-ai" target="_blank" rel="noopener noreferrer">
              GitHub Repository →
            </a>
            <a className="pr-link" href={`${apiBase.replace(/\/api\/v1$/, "")}/docs`} target="_blank" rel="noopener noreferrer">
              API Docs (Swagger) →
            </a>
          </div>
        </div>
      </div>
    ) : null;

  const renderSettingsModal = () =>
    showSettings ? (
      <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Settings" onClick={() => setShowSettings(false)}>
        <div className="modal-card" onClick={(e) => e.stopPropagation()}>
          <div className="card-header">
            <h2 className="card-title">Settings</h2>
            <button className="chip" type="button" onClick={() => setShowSettings(false)}>
              Close
            </button>
          </div>

          <div className="summary-box" style={{ marginTop: 0 }}>
            <div className="meta-label">Appearance</div>
            <div className="row between">
              <span className="muted" style={{ fontSize: 12.5 }}>
                Current theme: <b>{theme === "dark" ? "Dark" : "Light"}</b>
              </span>
              <button className="chip" type="button" onClick={toggleTheme}>
                Switch to {theme === "dark" ? "Light" : "Dark"} mode
              </button>
            </div>
          </div>

          <div className="summary-box">
            <div className="row between" style={{ marginBottom: 6 }}>
              <div className="meta-label" style={{ marginBottom: 0 }}>API Connection</div>
              {apiHealthy !== null && (
                <span className={`badge ${apiHealthy ? "badge-completed" : "badge-failed"}`}>
                  <span className="dot" />
                  {apiHealthy ? "API online" : "API offline"}
                </span>
              )}
            </div>
            <div className="field" style={{ marginBottom: 8 }}>
              <label className="label">Backend API Base URL</label>
              <input
                value={apiBaseInput}
                placeholder="http://localhost:8000/api/v1"
                onChange={(e) => setApiBaseInput(e.target.value)}
              />
            </div>
            <div className="row">
              <button type="button" className="secondary" onClick={saveApiUrl}>
                Save API URL
              </button>
              <button type="button" className="chip" onClick={resetApiUrl}>
                Reset default
              </button>
            </div>
          </div>

          {token && (
            <>
              <div className="summary-box">
                <div className="meta-label">Account &amp; Organization</div>
                <div style={{ fontSize: 13 }}>
                  <div><b>Email:</b> {me?.email ?? email}</div>
                  {me?.full_name && <div><b>Name:</b> {me.full_name}</div>}
                  {me?.organizations?.[0] && (
                    <div>
                      <b>Organization:</b> {me.organizations[0].name} ({me.organizations[0].role})
                    </div>
                  )}
                </div>
              </div>

              <div className="summary-box">
                <div className="meta-label">Repository &amp; Test Defaults ({workspaceName})</div>
                <div className="field">
                  <label className="label">GitHub Repo (owner/repo)</label>
                  <input value={githubRepo} placeholder="owner/repo (optional)" onChange={(e) => setGithubRepo(e.target.value)} />
                </div>
                <div className="field">
                  <label className="label">Base Branch</label>
                  <input value={defaultBranch} placeholder="main" onChange={(e) => setDefaultBranch(e.target.value)} />
                </div>
                <div className="field">
                  <label className="label">Test Command</label>
                  <input value={testCommand} placeholder="pytest -q" onChange={(e) => setTestCommand(e.target.value)} />
                </div>
                <div className="row between">
                  <button type="button" className="secondary" disabled={savingProject} onClick={saveProjectConfig}>
                    {savingProject ? "Saving..." : "Save Repo Settings"}
                  </button>
                  <button type="button" className="danger" onClick={() => { setShowSettings(false); signOut(); }}>
                    Sign out
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    ) : null;

  const signOut = () => {
    es.current?.close();
    window.sessionStorage.removeItem("nexus_token");
    window.sessionStorage.removeItem("nexus_email");
    setToken(null);
    setMe(null);
    setProjectId(null);
    setEvents([]);
    setAgentStates({});
    setAgentRuns({});
    setExpandedAgent(null);
    setTask(null);
    setApprovals([]);
    setComments({});
    setHistory([]);
    setHistoryFilter("all");
    setHistoryQuery("");
    setAuditLogs([]);
    setAuditFilter("all");
    setSidebarTab("all");
    setShowSettings(false);
    setShowAbout(false);
    setShowRepoConfig(false);
    setMsg("");
  };

  const exportEvents = () => {
    const blob = new Blob([JSON.stringify(events, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexus-events-${task?.id ?? "stream"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!token) {
    return (
      <div className="auth-wrap">
        <header className="landing-nav">
          <div className="brand">
            <div className="brand-mark">N</div>
            <div>
              <div className="brand-title">NEXUS AI</div>
              <div className="brand-sub">Autonomous Developer Workforce</div>
            </div>
          </div>
          <div className="row">
            <button className="chip" type="button" onClick={() => setShowAbout(true)}>
              About
            </button>
            <button className="chip" type="button" onClick={toggleTheme}>
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>
        </header>

        <main className="landing">
          <div className="landing-hero">
            <h1 className="hero-title">
              Fix software bugs with <span className="hero-accent">AI agents</span> — you stay in control.
            </h1>
            <p className="hero-sub">
              Describe a bug in plain English. Six specialized agents locate the files, find the root cause, write a minimal diff, run safety checks, and wait for your approval before anything changes.
            </p>

            <div className="steps-strip" aria-label="How it works">
              <span className="step-pill"><b>1</b> Describe bug</span>
              <span className="step-pill"><b>2</b> Agents investigate</span>
              <span className="step-pill"><b>3</b> Checks run</span>
              <span className="step-pill"><b>4</b> You approve</span>
            </div>

            <div className="feature-grid">
              <div className="feature-card">
                <div className="feature-title">6-Agent Pipeline</div>
                <div className="feature-desc">Repository, Investigator, Coding, Test Runner, Security, and Reviewer working step by step.</div>
              </div>
              <div className="feature-card">
                <div className="feature-title">Live Streaming &amp; Diffs</div>
                <div className="feature-desc">Watch real-time events, inspect colored unified diffs, and download patches anytime.</div>
              </div>
              <div className="feature-card">
                <div className="feature-title">Human Approval Gate</div>
                <div className="feature-desc">Nothing is ever merged automatically. Approve with a note or reject in one click.</div>
              </div>
            </div>

            <div className="auth-pills" style={{ margin: 0 }}>
              <span className="pill">8 Ready Demo Workspaces</span>
              <span className="pill">Offline Mock Mode (No API Key)</span>
              <span className="pill">GitHub PR Ready</span>
            </div>
          </div>

          <div className="auth-card">
            <div className="card-header" style={{ marginBottom: 14 }}>
              <h2 className="card-title">{authMode === "login" ? "Welcome back" : "Create your account"}</h2>
              <span className="muted" style={{ fontSize: 12 }}>
                {authMode === "login" ? "Sign in to continue" : "Free workspace"}
              </span>
            </div>

            <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "login"}
                className={`auth-tab${authMode === "login" ? " active" : ""}`}
                disabled={authBusy}
                onClick={() => {
                  setAuthMode("login");
                  setMsg("");
                }}
              >
                Log in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={authMode === "register"}
                className={`auth-tab${authMode === "register" ? " active" : ""}`}
                disabled={authBusy}
                onClick={() => {
                  setAuthMode("register");
                  setMsg("");
                }}
              >
                Register
              </button>
            </div>

            {authMode === "register" && (
              <div className="field">
                <label className="label">Full Name (optional)</label>
                <input
                  placeholder="Ada Lovelace"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            )}

            <div className="field">
              <label className="label">Email</label>
              <input
                type="email"
                autoComplete="email"
                placeholder="dev@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && auth(authMode)}
              />
            </div>
            <div className="field">
              <div className="row between">
                <label className="label">
                  {authMode === "register" ? "Password (8+ characters)" : "Password"}
                </label>
                <button
                  type="button"
                  className="chip"
                  style={{ padding: "2px 8px", fontSize: 11 }}
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              <input
                placeholder="••••••••"
                type={showPassword ? "text" : "password"}
                autoComplete={authMode === "register" ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && auth(authMode)}
              />
            </div>

            <button
              style={{ width: "100%", marginTop: 8 }}
              disabled={authBusy}
              onClick={() => auth(authMode)}
            >
              {authMode === "login"
                ? authModeBusy === "login"
                  ? "Signing in..."
                  : "Log in"
                : authModeBusy === "register"
                  ? "Creating account..."
                  : "Create account"}
            </button>

            {apiHealthy === false && (
              <div className="error-box">
                Backend API is unreachable at <span className="mono">{apiBase}</span>. From the project folder run{" "}
                <span className="mono">python start.py</span>, or set{" "}
                <span className="mono">NEXT_PUBLIC_API_URL</span>.
              </div>
            )}
            {msg && <div className="error-box">{msg}</div>}
          </div>
        </main>

        <footer className="landing-footer">
          <span>NEXUS AI — Propose-only multi-agent developer workforce</span>
        </footer>
        {renderAboutModal()}
      </div>
    );
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">N</div>
          <div>
            <div className="brand-title">NEXUS AI</div>
            <div className="brand-sub">Propose-only multi-agent engineering console</div>
          </div>
        </div>
        <div className="row">
          {apiHealthy !== null && (
            <span className={`badge ${apiHealthy ? "badge-completed" : "badge-failed"}`}>
              <span className="dot" />
              {apiHealthy ? "API online" : "API offline"}
            </span>
          )}
          <span className="badge badge-awaiting_approval mono">{workspaceName}</span>
          {me?.organizations?.[0] && (
            <span className="badge badge-pending" title={me.organizations[0].name}>
              {me.organizations[0].role}
            </span>
          )}
          <span className="muted">{me?.email ?? email}</span>
          <button className="chip" type="button" onClick={() => setShowAbout(true)}>
            About
          </button>
          <button className="chip" type="button" onClick={() => setShowSettings(true)}>
            Settings
          </button>
          <button className="chip" type="button" onClick={toggleTheme}>
            {theme === "dark" ? "Light mode" : "Dark mode"}
          </button>
          <button className="secondary" onClick={signOut}>
            Sign out
          </button>
        </div>
      </header>

      <section className="stats-strip" aria-label="Workspace overview">
        <div className="stat-card">
          <div className="stat-label">Total Tasks</div>
          <div className="stat-value">{history.length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Awaiting Approval</div>
          <div className="stat-value amber">
            {history.filter((t) => t.status === "awaiting_approval").length}
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Approved</div>
          <div className="stat-value accent">
            {history.filter((t) => t.status === "approved").length}
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Pipeline Agents</div>
          <div className="stat-value sky">
            {enabledAgents.length}/{AGENTS.length}
          </div>
        </div>
      </section>

      <div className="grid">
        <div>
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Task Prompt</h2>
              <div className="row">
                <button
                  type="button"
                  className="chip"
                  disabled={busy}
                  onClick={() => setShowRepoConfig((v) => !v)}
                >
                  {showRepoConfig ? "Hide Repo Settings" : "Repo / PR Settings"}
                </button>
                <select
                  aria-label="Workspace"
                  style={{ width: "auto", padding: "6px 10px", fontSize: 12.5 }}
                  value={workspaceName}
                  disabled={busy}
                  onChange={(e) => switchWorkspace(e.target.value)}
                >
                  {WORKSPACES.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <p className="card-sub">
              Choose a workspace, describe the bug (10+ characters), and select which AI agents to run. Press <span className="mono">Ctrl+Enter</span> to start.
            </p>

            {showRepoConfig && (
              <div className="summary-box" style={{ marginTop: 0, marginBottom: 14 }}>
                <div className="meta-label">GitHub PR &amp; Test Settings</div>
                <div className="meta-grid" style={{ marginBottom: 10 }}>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label className="label">GitHub Repo (owner/repo)</label>
                    <input
                      placeholder="owner/repo (optional)"
                      value={githubRepo}
                      disabled={busy || savingProject}
                      onChange={(e) => setGithubRepo(e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label className="label">Base Branch</label>
                    <input
                      placeholder="main"
                      value={defaultBranch}
                      disabled={busy || savingProject}
                      onChange={(e) => setDefaultBranch(e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label className="label">Test Command</label>
                    <input
                      placeholder="pytest -q"
                      value={testCommand}
                      disabled={busy || savingProject}
                      onChange={(e) => setTestCommand(e.target.value)}
                    />
                  </div>
                </div>
                <div className="row between">
                  <span className="muted" style={{ fontSize: 12 }}>
                    Optional: set GitHub repo to open a PR when approving a patch.
                  </span>
                  <button type="button" className="secondary" disabled={busy || savingProject} onClick={saveProjectConfig}>
                    {savingProject ? "Saving..." : "Save Settings"}
                  </button>
                </div>
              </div>
            )}

            <textarea
              rows={3}
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !busy && desc.trim()) {
                  e.preventDefault();
                  start();
                }
              }}
            />

            <div className="agent-toggles" aria-label="Enabled agents">
              {AGENTS.map((name) => {
                const active = enabledAgents.includes(name);
                return (
                  <button
                    key={name}
                    type="button"
                    disabled={busy}
                    aria-pressed={active}
                    className={`chip${active ? " active" : ""}`}
                    onClick={() => toggleAgent(name)}
                  >
                    {active ? "✓ " : ""}{name}
                  </button>
                );
              })}
            </div>

            <div className="row between" style={{ marginTop: 12 }}>
              <span className="muted" style={{ fontSize: 12 }}>
                Changes are never auto-merged — every patch waits for your approval.
              </span>
              <button onClick={start} disabled={busy || !desc.trim()}>
                {busy ? "Running pipeline..." : "Run agents (propose only)"}
              </button>
            </div>
            {apiHealthy === false && (
            <div className="error-box">
              Backend API is unreachable at <span className="mono">{apiBase}</span>. From the project folder run{" "}
              <span className="mono">python start.py</span>, or set{" "}
              <span className="mono">NEXT_PUBLIC_API_URL</span>.
            </div>
          )}
          {msg && <div className="error-box">{msg}</div>}
          </section>

          {!task?.result && !task?.error && (
            <section className="card">
              <div className="card-header">
                <h2 className="card-title">Patch Proposal &amp; Verification</h2>
              </div>
              <p className="card-sub" style={{ marginBottom: 0 }}>
                After the agents finish (or when you select a task from <b>Recent Tasks</b>), the root cause, code diff, sandbox test status, security findings, and Approve/Reject controls appear here.
              </p>
            </section>
          )}

          {task?.result && (
            <section className="card">
              <div className="card-header">
                <h2 className="card-title">Patch Proposal & Verification</h2>
                <div className="row">
                  <button type="button" className="chip" disabled={busy} onClick={() => reuseTask(task)}>
                    Load in Prompt
                  </button>
                  <span className={`badge badge-${task.status}`}>
                    <span className="dot" />
                    {String(task.status).replace(/_/g, " ")}
                  </span>
                </div>
              </div>
              <p className="card-sub">
                Review the root cause, unified diff, and checks below. Nothing is committed or pushed until you click <b>Approve &amp; Patch</b>.
              </p>

              <div className="meta-grid">
                <div className="meta-box">
                  <div className="meta-label">Recommendation</div>
                  <span className={`badge badge-${task.result.effective_recommendation}`}>
                    {String(task.result.effective_recommendation).replace(/_/g, " ")}
                  </span>
                  {task.result.downgrade_reasons?.length > 0 && (
                    <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
                      {task.result.downgrade_reasons.join("; ")}
                    </div>
                  )}
                </div>

                <div className="meta-box">
                  <div className="meta-label">Sandbox Tests</div>
                  <span className={`badge badge-${task.result.test?.status ?? "not_run"}`}>
                    {String(task.result.test?.status ?? "not_run").replace(/_/g, " ")}
                  </span>
                  {task.result.test?.reason && (
                    <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
                      {task.result.test.reason}
                    </div>
                  )}
                </div>
              </div>

              {task.result.root_cause && (
                <div className="summary-box">
                  <div className="meta-label">Root Cause</div>
                  {task.result.root_cause}
                </div>
              )}

              {task.result.diff && <DiffViewer diff={task.result.diff} files={task.result.files_changed} />}

              {task.result.security_findings?.length > 0 && (
                <div className="summary-box">
                  <div className="meta-label">Security Findings ({task.result.security_findings.length})</div>
                  {task.result.security_findings.map((f: any, idx: number) => (
                    <div key={idx} style={{ fontSize: 12.5, marginTop: 6 }}>
                      <span className="badge badge-skipped" style={{ marginRight: 6 }}>
                        {f.severity}
                      </span>
                      <span className="mono">{f.file}</span> — {f.evidence}
                    </div>
                  ))}
                </div>
              )}

              {approvals.map((a) => (
                <div className="approval-bar" key={a.id}>
                  <div className="row" style={{ flex: 1, minWidth: 220 }}>
                    <span className={`badge badge-${a.status}`}>Approval: {a.status}</span>
                    {a.comment && (
                      <span className="muted" style={{ fontSize: 12.5 }}>
                        “{a.comment}”
                      </span>
                    )}
                    {a.payload?.pr_url && (
                      <a className="pr-link" href={a.payload.pr_url} target="_blank" rel="noopener noreferrer">
                        View Pull Request →
                      </a>
                    )}
                  </div>
                  {a.status === "pending" && (
                    <div className="row" style={{ flex: 2, justifyContent: "flex-end" }}>
                      <input
                        aria-label="Reviewer comment"
                        placeholder="Optional reviewer note..."
                        style={{ maxWidth: 240, padding: "7px 10px", fontSize: 12.5 }}
                        disabled={deciding === a.id}
                        value={comments[a.id] ?? ""}
                        onChange={(e) => setComments((prev) => ({ ...prev, [a.id]: e.target.value }))}
                      />
                      <button className="approve" disabled={deciding === a.id} onClick={() => decide(a.id, "approve")}>
                        {deciding === a.id ? "Applying..." : "Approve & Patch"}
                      </button>
                      <button className="danger" disabled={deciding === a.id} onClick={() => decide(a.id, "reject")}>
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </section>
          )}

          {task?.error && (
            <section className="card">
              <div className="card-header">
                <h2 className="card-title">Task Error</h2>
                <button type="button" className="chip" disabled={busy} onClick={() => reuseTask(task)}>
                  Load in Prompt
                </button>
              </div>
              <div className="error-box" style={{ marginTop: 0 }}>
                <b>Task error:</b> {task.error}
              </div>
            </section>
          )}
        </div>

        <aside className="dashboard-sidebar">
          <div className="sidebar-tabs" role="tablist" aria-label="Sidebar panels">
            {(
              [
                ["all", "All", null],
                ["pipeline", "Pipeline", null],
                ["events", "Events", events.length],
                ["tasks", "Tasks", history.length],
                ["audit", "Audit", auditLogs.length],
              ] as const
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={sidebarTab === key}
                className={`sidebar-tab${sidebarTab === key ? " active" : ""}`}
                onClick={() => setSidebarTab(key)}
              >
                {label}
                {typeof count === "number" && <span className="sidebar-count">{count}</span>}
              </button>
            ))}
            <button
              type="button"
              className="sidebar-refresh"
              disabled={busy}
              title="Refresh tasks, audit logs, and profile"
              onClick={() =>
                Promise.allSettled([loadHistory(), loadAuditLogs(), loadMe()]).catch(() => {})
              }
            >
              ↻ Refresh
            </button>
          </div>

          {(sidebarTab === "all" || sidebarTab === "pipeline") && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Agent Pipeline</h2>
              <span className="muted" style={{ fontSize: 12 }}>
                {Object.values(agentStates).filter((a) => a.status === "completed").length}/{AGENTS.length} done
              </span>
            </div>
            <p className="card-sub">
              Six-step workflow from file discovery to code review. Click any completed step to inspect its output.
            </p>
            <div className="pipeline-list">
              {AGENTS.map((name, idx) => {
                const st = agentStates[name]?.status ?? "pending";
                const ms = agentStates[name]?.durationMs;
                const run = agentRuns[name];
                const isOpen = expandedAgent === name;
                const detail = run?.error ?? run?.output;
                return (
                  <div key={name}>
                    <div
                      className={`step-row${detail ? " clickable" : ""}`}
                      onClick={() => detail && setExpandedAgent(isOpen ? null : name)}
                      title={detail ? "Click to inspect agent output" : undefined}
                    >
                      <div className="step-left">
                        <span className="step-num">{idx + 1}</span>
                        <span className="step-name">{name}</span>
                      </div>
                      <div className="row">
                        {typeof ms === "number" && <span className="step-ms">{ms}ms</span>}
                        <span className={`badge badge-${st}`}>
                          <span className="dot" />
                          {st}
                        </span>
                      </div>
                    </div>
                    {isOpen && detail && (
                      <pre className="agent-detail">{JSON.stringify(detail, null, 2)}</pre>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
          )}

          {(sidebarTab === "all" || sidebarTab === "events") && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Live Event Stream</h2>
              <div className="row">
                <span className="muted mono" style={{ fontSize: 11.5 }}>
                  {events.length} events
                </span>
                {events.length > 0 && (
                  <>
                    <button className="chip" type="button" onClick={exportEvents}>
                      Export JSON
                    </button>
                    <button className="chip" type="button" disabled={busy} onClick={() => setEvents([])}>
                      Clear
                    </button>
                  </>
                )}
              </div>
            </div>
            <p className="card-sub">
              Real-time updates streamed from the backend while agents run. Export as JSON or clear anytime.
            </p>
            {events.length === 0 ? (
              <div className="muted">Run a task to watch real-time SSE agent events.</div>
            ) : (
              <div className="event-log">
                {events.map((e, i) => (
                  <div className="ev" key={i}>
                    <span className="ev-name">{e.event}</span>
                    {JSON.stringify(e.data)}
                  </div>
                ))}
              </div>
            )}
          </section>
          )}

          {(sidebarTab === "all" || sidebarTab === "tasks") && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Recent Tasks</h2>
              <div className="row">
                <select
                  aria-label="Filter tasks by status"
                  style={{ width: "auto", padding: "4px 8px", fontSize: 12 }}
                  value={historyFilter}
                  disabled={busy}
                  onChange={(e) => setHistoryFilter(e.target.value)}
                >
                  <option value="all">All</option>
                  <option value="awaiting_approval">Awaiting approval</option>
                  <option value="approved">Approved</option>
                  <option value="rejected">Rejected</option>
                  <option value="failed">Failed</option>
                </select>
                <button className="chip" type="button" disabled={busy} onClick={() => loadHistory().catch((e) => setMsg(String(e.message)))}>
                  Refresh
                </button>
              </div>
            </div>
            <p className="card-sub">
              Past tasks saved for your organization. Search, filter by status, or click any task to reopen it.
            </p>
            {history.length > 0 && (
              <div className="row" style={{ marginBottom: 10 }}>
                <input
                  aria-label="Search recent tasks"
                  placeholder="Search tasks..."
                  style={{ flex: 1, padding: "6px 10px", fontSize: 12.5 }}
                  value={historyQuery}
                  disabled={busy}
                  onChange={(e) => setHistoryQuery(e.target.value)}
                />
                {(historyFilter !== "all" || historyQuery.trim()) && (
                  <button
                    className="chip"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setHistoryFilter("all");
                      setHistoryQuery("");
                    }}
                  >
                    Clear
                  </button>
                )}
              </div>
            )}
            {(() => {
              const q = historyQuery.trim().toLowerCase();
              const filtered = history.filter(
                (item) =>
                  (historyFilter === "all" || item.status === historyFilter) &&
                  (!q || String(item.description ?? "").toLowerCase().includes(q))
              );
              if (filtered.length === 0) {
                return <div className="muted">{history.length === 0 ? "No past tasks yet." : "No matching tasks."}</div>;
              }
              return (
                <div className="history-list">
                  {filtered.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      disabled={busy}
                      className={`history-item${task?.id === item.id ? " active" : ""}`}
                      onClick={() => openTask(item.id)}
                    >
                      <div className="row between" style={{ width: "100%" }}>
                        <span className={`badge badge-${item.status}`}>
                          <span className="dot" />
                          {String(item.status).replace(/_/g, " ")}
                        </span>
                        <span className="muted mono" style={{ fontSize: 11 }}>
                          {new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </span>
                      </div>
                      <span className="history-desc">{item.description}</span>
                    </button>
                  ))}
                </div>
              );
            })()}
          </section>
          )}

          {(sidebarTab === "all" || sidebarTab === "audit") && (
          <section className="card">
            <div className="card-header">
              <h2 className="card-title">Audit Log</h2>
              <div className="row">
                <select
                  aria-label="Filter audit logs"
                  style={{ width: "auto", padding: "4px 8px", fontSize: 12 }}
                  value={auditFilter}
                  disabled={busy}
                  onChange={(e) => setAuditFilter(e.target.value)}
                >
                  <option value="all">All</option>
                  <option value="user">Auth</option>
                  <option value="project">Projects</option>
                  <option value="task">Tasks</option>
                  <option value="approval">Approvals</option>
                </select>
                <button className="chip" type="button" disabled={busy} onClick={() => loadAuditLogs().catch((e) => setMsg(String(e.message)))}>
                  Refresh
                </button>
              </div>
            </div>
            <p className="card-sub">
              Recorded history of account, project, task, and approval actions in your organization.
            </p>
            {(() => {
              const filteredLogs =
                auditFilter === "all"
                  ? auditLogs
                  : auditLogs.filter((a) => String(a.action ?? "").startsWith(`${auditFilter}.`));
              if (filteredLogs.length === 0) {
                return (
                  <div className="muted">
                    {auditLogs.length === 0 ? "No audit events recorded yet." : "No matching audit events."}
                  </div>
                );
              }
              return (
                <div className="event-log">
                  {filteredLogs.map((a) => (
                    <div className="ev" key={a.id}>
                      <span className="ev-name">{a.action}</span>
                      <span className="muted" style={{ fontSize: 11, marginRight: 6 }}>
                        {new Date(a.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </span>
                      {a.meta ? JSON.stringify(a.meta) : ""}
                    </div>
                  ))}
                </div>
              );
            })()}
          </section>
          )}
        </aside>
      </div>
      {renderAboutModal()}
      {renderSettingsModal()}
    </div>
  );
}
