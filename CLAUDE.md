# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`agent-monitor` is a Claude Code plugin that shows what running subagents are doing: a progress bar in the status line and a live terminal panel. Pure Python 3 standard library — no dependencies, no build step, no test suite, no linter config.

## Commands

```bash
# Live panel (run in a second terminal next to Claude Code)
python3 scripts/panel.py              # follow recently active sessions
python3 scripts/panel.py SESSION_ID   # follow one session

# Exercise the tracker by hand with a fake hook event
echo '{"hook_event_name":"SubagentStart","session_id":"test","agent_id":"a1","agent_type":"Explore"}' \
  | python3 scripts/track.py
cat ~/.claude/agent-monitor/test.json

# Render the status line for that fake session
echo '{"session_id":"test"}' | python3 scripts/statusline.py
```

## Architecture

Three scripts communicate only through per-session JSON state files in `~/.claude/agent-monitor/<session_id>.json`.

- **`scripts/track.py` (writer)** — invoked by every hook in `hooks/hooks.json` (SessionStart, UserPromptSubmit, PreToolUse, SubagentStart, SubagentStop, Stop). Reads one hook event from stdin and updates the state file under an `fcntl` lock (`<file>.lock`), writing via temp file + `os.replace`. It must always exit 0 and print nothing, so it never disturbs Claude — keep that invariant.
- **`scripts/statusline.py` (reader)** — a Claude Code `statusLine` command. It is *not* registered by the plugin; the user wires it into their settings. It first runs the user's existing status line (`$AGENT_MONITOR_BASE`, else `~/.claude/statusline-command.sh`) with the same stdin, then prints the agent progress bar.
- **`scripts/panel.py` (reader)** — standalone full-screen TUI refreshing every 0.5s. Also reads subagent transcripts at `~/.claude/projects/*/<session_id>/subagents/agent-<agent_id>.jsonl` incrementally to total tokens and estimate cost from the `PRICES` table (longest model-name prefix wins; unknown model → "price n/a"). Assigns each agent a pixel-art monster for the life of the panel; Enter hides finished agents.

### State file shape and lifecycle

`{session_id, cwd, updated, main_action, agents: {agent_id: {...}}, pending: [...]}`. Each agent has `type, description, status ("running"|"done"), started, ended, last_action, last_time, actions`.

- PreToolUse events **without** `agent_id` are the main thread: they set `main_action`, and an `Agent`/`Task` call pushes `{type, description}` onto `pending`.
- `SubagentStart` doesn't carry the launch description, so it pops the first `pending` entry with a matching `subagent_type` to label the agent.
- PreToolUse events **with** `agent_id` update that subagent's `last_action` / `actions`.
- `SubagentStop` only marks agents already seen (ignores internal agents).
- `UserPromptSubmit` drops finished agents so each request's progress bar starts fresh; `SessionStart` with source `startup`/`clear` resets everything.

`short()` and `elapsed()` are intentionally duplicated in each script so every script stays a self-contained single file.

## Installing locally

`.claude-plugin/marketplace.json` defines a local marketplace (`rhett-local`) whose only plugin is this directory (`source: "./"`). Hook commands reference scripts via `${CLAUDE_PLUGIN_ROOT}`. Bump `version` in both `plugin.json` and `marketplace.json` together.
