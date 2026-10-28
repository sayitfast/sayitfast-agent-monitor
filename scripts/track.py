#!/usr/bin/env python3
"""agent-monitor tracker.

Called by Claude Code hooks. Reads one hook event (JSON) from stdin and
updates a per-session status file that the status line and panel read.
Always exits 0 and prints nothing, so it never interferes with Claude.
"""
import fcntl
import json
import os
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/agent-monitor")
MAX_PENDING = 20


def short(text, limit=70):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def summarize(tool, inp):
    """Turn a tool call into a short human-readable action."""
    if not isinstance(inp, dict):
        inp = {}
    if tool == "Bash":
        return "$ " + short(inp.get("command", ""), 60)
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        return f"{tool} {os.path.basename(path)}"
    if tool in ("Grep", "Glob"):
        return f"{tool} {short(inp.get('pattern', ''), 50)}"
    if tool == "WebFetch":
        return "Fetch " + short(inp.get("url", ""), 55)
    if tool == "WebSearch":
        return "Search " + short(inp.get("query", ""), 55)
    if tool in ("Task", "Agent"):
        return "Launch agent: " + short(inp.get("description", ""), 45)
    if tool == "TodoWrite":
        return "Update todo list"
    return tool or "Working"


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def new_agent(aid, atype, description, now):
    return {
        "id": aid,
        "type": atype or "agent",
        "description": description or "",
        "status": "running",
        "started": now,
        "ended": None,
        "last_action": "Starting…",
        "last_time": now,
        "actions": 0,
    }


def update(state, event, data):
    now = time.time()
    agents = state.setdefault("agents", {})
    pending = state.setdefault("pending", [])

    if event == "SessionStart":
        if data.get("source") in ("startup", "clear"):
            state["agents"] = {}
            state["pending"] = []
        state["main_action"] = "Ready"

    elif event == "UserPromptSubmit":
        # New request: drop finished agents so the progress bar starts fresh.
        state["agents"] = {k: v for k, v in agents.items() if v.get("status") == "running"}
        state["main_action"] = "Thinking…"

    elif event == "PreToolUse":
        tool = data.get("tool_name", "")
        inp = data.get("tool_input") or {}
        aid = data.get("agent_id")
        action = summarize(tool, inp)
        if aid:
            agent = agents.get(aid)
            if agent is None:
                agent = new_agent(aid, data.get("agent_type", ""), "", now)
                agents[aid] = agent
            agent["last_action"] = action
            agent["last_time"] = now
            agent["actions"] = agent.get("actions", 0) + 1
        else:
            if tool in ("Task", "Agent") and isinstance(inp, dict):
                pending.append({
                    "type": inp.get("subagent_type", ""),
                    "description": short(inp.get("description") or inp.get("prompt", ""), 60),
                })
                del pending[:-MAX_PENDING]
            state["main_action"] = action

    elif event == "SubagentStart":
        aid = data.get("agent_id") or f"agent-{int(now * 1000)}"
        atype = data.get("agent_type", "")
        description = ""
        for i, item in enumerate(pending):
            if not atype or item.get("type") in ("", atype):
                description = item.get("description", "")
                pending.pop(i)
                break
        if aid in agents:
            agents[aid]["description"] = agents[aid].get("description") or description
            agents[aid]["status"] = "running"
        else:
            agents[aid] = new_agent(aid, atype, description, now)

    elif event == "SubagentStop":
        aid = data.get("agent_id")
        agent = agents.get(aid) if aid else None
        if agent is not None:  # ignore stops for internal agents we never saw start
            agent["status"] = "done"
            agent["ended"] = now
            agent["last_action"] = "Finished"

    elif event == "Stop":
        state["main_action"] = "Idle"


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    event = data.get("hook_event_name", "")
    session = data.get("session_id") or "unknown"

    os.makedirs(STATE_DIR, exist_ok=True)
    path = os.path.join(STATE_DIR, f"{session}.json")

    # Several hooks can fire at once, so lock the file while updating it.
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = load(path)
        update(state, event, data)
        state["session_id"] = session
        state["cwd"] = data.get("cwd", state.get("cwd", ""))
        state["updated"] = time.time()
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f)
        os.replace(tmp, path)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
