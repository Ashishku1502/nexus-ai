"""LangGraph orchestrator: bounded, evidence-checked, human-gated."""
import time
from pathlib import Path
from typing import TypedDict
from langgraph.graph import END, StateGraph
from .agents.agents import (CodingAgent, InvestigatorAgent, RepositoryAgent, ReviewerAgent, SecurityAgent)
from .sandbox import parse_test_command

ORDER = ["repository", "investigator", "coding", "test", "security", "reviewer"]


class State(TypedDict, total=False):
    task: str
    enabled: list
    workspace: str
    test_command: str | None
    repo_context: dict
    outputs: dict
    iteration: int
    feedback: str | None
    error: str | None
    result: dict


def build_graph(rec, llm, sandbox, max_iterations: int):
    agents = {
        "repository": RepositoryAgent(llm), "investigator": InvestigatorAgent(llm),
        "coding": CodingAgent(llm), "security": SecurityAgent(llm), "reviewer": ReviewerAgent(llm),
    }

    def test_fn(state: State) -> dict:
        # Deterministic: never LLM-generated. A pass requires real execution evidence.
        diff = state["outputs"].get("coding", {}).get("diff")
        if not diff:
            return {"status": "not_run", "reason": "no patch to verify", "output": ""}
        if not state.get("test_command"):
            return {"status": "not_run", "reason": "project has no test_command configured", "output": ""}
        res = sandbox.run_tests(Path(state["workspace"]), diff, parse_test_command(state["test_command"]))
        return res.to_dict()

    fns = {**{n: a.run for n, a in agents.items()}, "test": test_fn}

    def make_node(name):
        def node(state: State) -> dict:
            if name not in state["enabled"]:
                rec.emit("agent.skipped", {"agent": name})
                return {}
            run_id = rec.start_agent(name)
            t0 = time.monotonic()
            try:
                out = fns[name](state)
            except Exception as e:  # controlled failure, no infinite loops
                err = {"type": type(e).__name__, "message": str(e)[:500]}
                rec.finish_agent(run_id, "failed", error=err)
                rec.emit("agent.failed", {"agent": name, **err})
                return {"error": f"{name} failed: {err['message']}"}
            rec.finish_agent(run_id, "completed", output=out)
            rec.emit("agent.completed", {"agent": name, "duration_ms": int((time.monotonic() - t0) * 1000),
                                         "status": out.get("status")})
            update: dict = {"outputs": {**state.get("outputs", {}), name: out}}
            if name == "coding":
                update["iteration"] = state.get("iteration", 0) + 1
            if name == "test" and out.get("status") in ("failed", "error", "timeout"):
                update["feedback"] = (out.get("output") or out.get("reason") or "")[-2000:]
            return update
        return node

    def route_for(name):
        idx = ORDER.index(name)

        def route(state: State) -> str:
            if state.get("error"):
                return "finalize"
            if (name == "test" and state["outputs"].get("test", {}).get("status") == "failed"
                    and "coding" in state["enabled"] and state.get("iteration", 0) < max_iterations):
                return "coding"
            return ORDER[idx + 1] if idx + 1 < len(ORDER) else "finalize"
        return route

    def finalize(state: State) -> dict:
        o = state.get("outputs", {})
        coding, test, sec, rev = o.get("coding", {}), o.get("test", {}), o.get("security", {}), o.get("reviewer", {})
        findings = sec.get("findings", [])
        blocking = [f for f in findings if f["severity"] in ("high", "critical")]
        reasons = []
        if coding.get("diff") and test.get("status") != "passed":
            reasons.append(f"tests not verified (status: {test.get('status', 'not_run')})")
        if blocking:
            reasons.append(f"{len(blocking)} high/critical security finding(s)")
        rec_val = rev.get("approval_recommendation", "request_changes")
        if reasons and rec_val == "approve":
            rec_val = "request_changes"
        result = {
            "root_cause": o.get("investigator", {}).get("root_cause"),
            "summary": coding.get("root_cause_addressed"),
            "diff": coding.get("diff"), "files_changed": coding.get("files_changed", []),
            "test": test, "security_findings": findings, "review": rev,
            "effective_recommendation": rec_val, "downgrade_reasons": reasons,
            "requires_approval": bool(coding.get("diff")), "iterations": state.get("iteration", 0),
        }
        rec.emit("task.finalized", {"recommendation": rec_val, "requires_approval": result["requires_approval"]})
        return {"result": result}

    g = StateGraph(State)
    for n in ORDER:
        g.add_node(n, make_node(n))
    g.add_node("finalize", finalize)
    g.set_entry_point(ORDER[0])
    targets = {t: t for t in ORDER + ["finalize"]}
    for n in ORDER:
        g.add_conditional_edges(n, route_for(n), targets)
    g.add_edge("finalize", END)
    return g.compile()
