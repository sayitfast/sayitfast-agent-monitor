# Agent Monitor

A Claude Code plugin that shows you what your subagents are doing while they run.

- **Status line:** a progress bar under your prompt, plus one line for each running subagent.
- **Live panel:** a full-screen view in a second terminal. Each subagent gets a pixel-art monster and shows its job, current action, token count, and estimated cost.

<img width="1018" height="805" alt="Agent Monitor live panel" src="https://github.com/user-attachments/assets/9657ab27-6528-4a21-8e3d-2158668d651a" />


vscode terminal window expample:

<img width="2158" height="1032" alt="Screenshot 2026-11-01 at 11 23 28 PM" src="https://github.com/user-attachments/assets/a523c493-9103-43e3-9e6a-6d7201eb9ebb" />

---

## Supported Systems

| System | Status |
|---|---|
| macOS | ✅ Supported |
| Linux | ✅ Supported |
| Windows | ⏳ Planned for a future release |

## Requirements

- Claude Code 2.1 or newer
- Python 3 (standard library only, nothing extra to install)
- A terminal that supports 24-bit color (for the monsters)

---

## Install

### Step 1. Download the plugin

Open a terminal and run:

```bash
git clone https://github.com/sayitfast/sayitfast-agent-monitor.git ~/sayitfast-agent-monitor
```

This puts the plugin in a folder named `sayitfast-agent-monitor` in your home folder.

### Step 2. Add it to Claude Code

Start Claude Code:

```bash
claude
```

Then type these two commands inside Claude Code, one at a time:

```
/plugin marketplace add ~/sayitfast-agent-monitor
```

```
/plugin install agent-monitor@sayitfast
```

### Step 3. Restart Claude Code

Quit Claude Code, then start it again. The plugin is now recording subagent activity.

---

## Turn On the Status Line (optional)

Claude Code does not let plugins turn on a status line, so you add it yourself.

1. Open `~/.claude/settings.json` in a text editor.
2. Add this inside the outer `{ }`:

   ```json
   "statusLine": {
     "type": "command",
     "command": "python3 ~/sayitfast-agent-monitor/scripts/statusline.py"
   }
   ```

3. Save the file and restart Claude Code.

You will see a line like this under your prompt:

```
Agents [██████████░░░░░░░░░░] 1/2 done · 1 running
  ● Explore Find package manifests → Grep TODO (13s)
```

**Already have a status line?** It is kept and shown first. Agent Monitor finds it in one of two ways:

- If `~/.claude/statusline-command.sh` exists, it is used automatically.
- Or set the environment variable `AGENT_MONITOR_BASE` to the command that prints your status line.

---

## Open the Live Panel

1. Open a **second** terminal window next to Claude Code.
2. Run:

   ```bash
   python3 ~/sayitfast-agent-monitor/scripts/panel.py
   ```

3. Leave it open. It updates by itself while Claude works.

| Key | What it does |
|---|---|
| **Enter** | Clears finished subagents |
| **Ctrl+C** | Closes the panel |

The panel shows up to 4 sessions that were active in the last 30 minutes. To watch only one session, add its ID:

```bash
python3 ~/sayitfast-agent-monitor/scripts/panel.py SESSION_ID
```

Session IDs are the file names in `~/.claude/agent-monitor/`.

---

## See It in Action

Not every request uses subagents. Claude decides on its own.

To watch the monitor work, paste the prompt from `scripts/TestPrompt.txt` into Claude Code. It starts four subagents at once.

---

## Monsters

Each subagent gets its own monster: Grizz, Squish, Peep, Blip, Ember, or Bolt.

- **In Tabby:** monsters are detailed 24×24 images (Sixel graphics).
- **In other terminals** (Mac Terminal, VS Code): monsters are small text-block pictures.

To change this:

- Force images on: `AGENT_MONITOR_IMAGES=1 python3 ~/sayitfast-agent-monitor/scripts/panel.py`
- Force images off: `AGENT_MONITOR_IMAGES=0 python3 ~/sayitfast-agent-monitor/scripts/panel.py`

Image size and spacing are set by `IMAGE_SCALE`, `IMAGE_COLS`, and `IMAGE_ROWS` near the top of `scripts/panel.py`.

---

## Token Counts and Cost

- Token counts come from Claude Code's subagent logs in `~/.claude/projects/`.
- Costs are **estimates** at API list prices.
- Prices are set in the `PRICES` table at the top of `scripts/panel.py`.
- A model not in the table shows `price n/a`. Add it to the table to fix that.

---

## Update

```bash
cd ~/sayitfast-agent-monitor
git pull
```

Then, inside Claude Code:

```
/plugin marketplace update sayitfast
```

```
/reload-plugins
```

---

## Uninstall

1. Inside Claude Code, run:

   ```
   /plugin uninstall agent-monitor@sayitfast
   ```

2. If you turned on the status line, remove the `statusLine` entry from `~/.claude/settings.json`.
3. Optional: delete the saved session files:

   ```bash
   rm -rf ~/.claude/agent-monitor
   ```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Panel says "Waiting for a Claude Code session…" | Start Claude Code, or send it a message. |
| Panel shows the wrong session | Start the panel with a session ID (see above). |
| Status line shows `Agents: monitor error` | Run `echo '{"session_id":"test"}' \| python3 ~/sayitfast-agent-monitor/scripts/statusline.py` to see the error. |
| A subagent stays "running" forever | It clears on your next message. |
| Can't type in the panel terminal | The panel is running. Press **Ctrl+C** first. |
| No images, only text monsters | Your terminal may not support Sixel. Mac Terminal does not. |
| A monster image is missing near the bottom | Make the window taller. Images are skipped when they would scroll the screen. |

---

## How It Works

| File | What it does |
|---|---|
| `hooks/hooks.json` | Tells Claude Code to run the tracker on each event. |
| `scripts/track.py` | Records subagent activity to `~/.claude/agent-monitor/<session_id>.json`. It is silent and never blocks Claude. |
| `scripts/statusline.py` | Reads that file and prints the status line. |
| `scripts/panel.py` | Reads that file and the subagent logs, and draws the live panel. |

### Test by hand

Send a fake event, then show the status line:

```bash
cd ~/sayitfast-agent-monitor
echo '{"hook_event_name":"SubagentStart","session_id":"test","agent_id":"a1","agent_type":"Explore"}' | python3 scripts/track.py
echo '{"session_id":"test"}' | python3 scripts/statusline.py
```

Delete the test file afterward:

```bash
rm -f ~/.claude/agent-monitor/test.json ~/.claude/agent-monitor/test.json.lock
```

---

## Known Limits

- The status line sits **below** the prompt. Claude Code does not let plugins draw above it.
- The panel does not open on its own. Start it in a second terminal.
- "Now" shows the latest tool call, not what the subagent is thinking.
- Long lines are cut to fit the window, so they never wrap.

---

## License

MIT. See [LICENSE](LICENSE).
