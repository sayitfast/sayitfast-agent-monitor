#!/usr/bin/env python3
"""agent-monitor status line.

Claude Code pipes session info (JSON) to this script and shows whatever it
prints next to the prompt. Prints your existing status line first (if any),
then a progress bar of subagents plus one line per running subagent.

Existing status line: set AGENT_MONITOR_BASE to a command to run first.
If unset, ~/.claude/statusline-command.sh is used when it exists.
"""
import json
import os
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/agent-monitor")
DEFAULT_BASE_SCRIPT = os.path.expanduser("~/.claude/statusline-command.sh")
BASE_TIMEOUT_SECONDS = 2
BAR_WIDTH = 20
MAX_LINES = 4

GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


def short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def elapsed(seconds):
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m{seconds % 60:02d}s"


def base_command():
    command = os.environ.get("AGENT_MONITOR_BASE", "").strip()
    if command:
        return command
    if os.path.isfile(DEFAULT_BASE_SCRIPT):
        return f'bash "{DEFAULT_BASE_SCRIPT}"'
    return None


def print_base_statusline(raw_input):
    """Run the user's existing status line with the same input and print its output."""
    command = base_command()
    if not command:
        return
    try:
        result = subprocess.run(
            command,
            shell=True,
            input=raw_input,
            capture_output=True,
            text=True,
            timeout=BASE_TIMEOUT_SECONDS,
        )
        output = result.stdout.rstrip("\n")
        if output:
            print(output)
    except Exception:
        pass


def load_state(session_id):
    try:
        with open(os.path.join(STATE_DIR, f"{session_id}.json")) as f:
            return json.load(f)
    except Exception:
        return {}


def print_agents(info):
    session_id = info.get("session_id", "unknown")
    state = load_state(session_id)
    agents = list(state.get("agents", {}).values())
    now = time.time()

    if not agents:
        main_action = state.get("main_action", "Ready")
        print(f"{DIM}Agents: none running · {short(main_action, 60)}{RESET}")
        return

    total = len(agents)
    done = sum(1 for a in agents if a.get("status") == "done")
    running = [a for a in agents if a.get("status") == "running"]
    filled = round(BAR_WIDTH * done / total) if total else 0
    bar = f"{GREEN}{'█' * filled}{DIM}{'░' * (BAR_WIDTH - filled)}{RESET}"
    color = GREEN if not running else YELLOW
    print(f"{BOLD}Agents{RESET} [{bar}] {color}{done}/{total} done{RESET}"
          f"{DIM} · {len(running)} running{RESET}")

    running.sort(key=lambda a: a.get("started", 0))
    for agent in running[:MAX_LINES]:
        agent_type = short(agent.get("type", "agent"), 16)
        description = agent.get("description", "")
        job = f" {short(description, 32)}" if description else ""
        age = elapsed(now - agent.get("started", now))
        print(f"  {YELLOW}●{RESET} {CYAN}{agent_type}{RESET}{job} {DIM}→{RESET} "
              f"{short(agent.get('last_action', ''), 40)} {DIM}({age}){RESET}")
    if len(running) > MAX_LINES:
        print(f"  {DIM}+{len(running) - MAX_LINES} more{RESET}")


def main():
    raw_input = sys.stdin.read()
    try:
        info = json.loads(raw_input) if raw_input.strip() else {}
    except Exception:
        info = {}
    print_base_statusline(raw_input)
    print_agents(info)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("Agents: monitor error")
