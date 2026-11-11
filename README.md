# Agent Monitor v2

A Claude Code plugin that shows what your running subagents are doing.

- **Status line:** a progress bar of subagents, plus one line per running subagent showing its current action.
- **Live panel:** a full-screen view for a second terminal. Each subagent gets a pixel-art monster and shows its job, current action, token count and estimated cost.

Python 3 standard library only. No dependencies.

<img width="1018" height="805" alt="Screenshot 2026-11-10 at 12 03 37 PM" src="https://github.com/user-attachments/assets/9657ab27-6528-4a21-8e3d-2158668d651a" />

## Install

In Claude Code, add this folder as a local marketplace, then install the plugin:

```
/plugin marketplace add /path/to/agent-monitor
/plugin install agent-monitor@rhett-local
```

Restart Claude Code. The plugin's hooks start recording subagent activity to `~/.claude/agent-monitor/<session_id>.json`.

## Status line (optional)

The plugin does not set the status line for you. To turn it on, add this to `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 /path/to/agent-monitor/scripts/statusline.py"
  }
}
```

If you already have a status line, it is kept and printed first:

- Set `AGENT_MONITOR_BASE` to the command that prints your existing status line, or
- Put it in `~/.claude/statusline-command.sh` (used automatically if it exists).

## Live panel

Run this in a second terminal next to Claude Code:

```bash
python3 scripts/panel.py              # follow recently active sessions
python3 scripts/panel.py SESSION_ID   # follow one session
```

- **Enter** clears finished subagents.
- **Ctrl+C** quits.

The panel shows up to 4 sessions that were active in the last 30 minutes. Monsters use 24-bit color, so use a terminal that supports truecolor.

- Each subagent gets its own pixel-art monster (Grizz, Squish, Peep, Blip, Ember, Bolt).
- In Tabby, monsters are detailed 24x24 images drawn with Sixel graphics.
- In other terminals (Mac Terminal, VS Code), monsters fall back to small text-block monsters.

### Image monsters

- The panel turns images on automatically when `TERM_PROGRAM` is `Tabby`.
- Force images on: `AGENT_MONITOR_IMAGES=1 python3 scripts/panel.py`
- Force images off: `AGENT_MONITOR_IMAGES=0 python3 scripts/panel.py`
- Image size and spacing are set by `IMAGE_SCALE`, `IMAGE_COLS` and `IMAGE_ROWS` near the top of `panel.py`.

## Token counts and cost

Token counts come from Claude Code's subagent logs in `~/.claude/projects/`. Costs are estimates at API list prices, set in the `PRICES` table at the top of `scripts/panel.py`. A model that isn't in the table shows `price n/a`; add it to the table to fix that.

## How it works

| Script | Role |
|---|---|
| `scripts/track.py` | Runs on every hook event and updates the per-session state file. Always silent and always exits 0. |
| `scripts/statusline.py` | Reads the state file and prints the status line. |
| `scripts/panel.py` | Reads the state file and subagent logs and draws the live panel. |

## Testing by hand

Send a fake hook event, then check the result:

```bash
echo '{"hook_event_name":"SubagentStart","session_id":"test","agent_id":"a1","agent_type":"Explore"}' \
  | python3 scripts/track.py
echo '{"session_id":"test"}' | python3 scripts/statusline.py
```

`scripts/TestPrompt.txt` is a prompt that launches four parallel subagents. Use it to see the monitor in action.

## Known Limits

- Images only show in terminals that support Sixel. Mac Terminal does not.
- If a monster would sit too close to the bottom of the window, its image is skipped so the screen does not scroll. Make the window taller to see it.
- Long lines are cut to fit the window width, so they never wrap.
