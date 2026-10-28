#!/usr/bin/env python3
"""agent-monitor live panel (with monsters, tokens, and cost).

Run in a second terminal next to Claude Code:
    python3 panel.py              # follow every recently active session
    python3 panel.py SESSION_ID   # follow one specific session
Press Enter to clear finished subagents. Press Ctrl+C to quit.

Each subagent gets its own full-color pixel-art monster.
Token counts come from Claude Code's subagent logs in ~/.claude/projects/.
Costs are estimates at API list prices (see PRICES below).
"""
import glob
import json
import os
import re
import select
import shutil
import sys
import time

try:
    import termios
    import tty
except ImportError:  # not a POSIX terminal
    termios = None
    tty = None

STATE_DIR = os.path.expanduser("~/.claude/agent-monitor")
PROJECTS_DIR = os.path.expanduser("~/.claude/projects")
REFRESH_SECONDS = 0.5
SPRITE_WIDTH = 6
COMPACT_BELOW_WIDTH = 60

# How recently a session file must have changed to be shown (seconds).
ACTIVE_WINDOW_SECONDS = 1800
# Most sessions to show at once, newest first.
MAX_SESSIONS = 4

# USD per million tokens:
# (input, output, cache write 5-minute, cache write 1-hour, cache read)
# Longest matching model name wins. Add models here as needed.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 8.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 6.25, 10.00, 0.50),
    "claude-sonnet-5": (2.00, 10.00, 2.50, 4.00, 0.20),
}

GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[36m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"
HOME = "\033[H"            # move cursor to top-left without clearing
CLEAR_LINE_END = "\033[K"  # clear from cursor to end of line
CLEAR_BELOW = "\033[J"     # clear everything below the cursor
CLEAR_SCREEN = "\033[2J"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ANSI_CODE = re.compile(r"\033\[[0-9;?]*[A-Za-z]")

EYE_WHITE = "255;255;255"
PUPIL = "25;20;30"

# Each monster is a 6 x 4 pixel picture. Every text row shows two pixel
# rows using half-block characters, so a monster is 2 lines tall.
# "." is transparent; other letters are looked up in the palette (R;G;B).
MONSTERS = [
    {
        "name": "Grizz", "face": "(^w^)",  # orange horned fuzzball
        "pixels": ["HOOOOH",
                   "OWKWKO",
                   "OMTTMO",
                   ".O..O."],
        "palette": {"O": "214;120;50", "H": "240;225;190",
                    "M": "120;30;30", "T": "255;255;255", "W": EYE_WHITE, "K": PUPIL},
        "text": "214;120;50",
    },
    {
        "name": "Squish", "face": "(^_^)",  # blue octopus
        "pixels": [".BLBB.",
                   "BWKWKB",
                   "BBMMBB",
                   "B.BB.B"],
        "palette": {"B": "70;160;220", "L": "160;215;245", "M": "20;60;100",
                    "W": EYE_WHITE, "K": PUPIL},
        "text": "90;175;230",
    },
    {
        "name": "Peep", "face": "(ooo)",  # purple three-eyed fluff
        "pixels": ["H.PP.H",
                   "WKWKWK",
                   "PMTTMP",
                   ".P..P."],
        "palette": {"P": "140;100;220", "H": "205;185;245", "M": "70;20;60",
                    "T": "255;255;255", "W": EYE_WHITE, "K": PUPIL},
        "text": "170;135;240",
    },
    {
        "name": "Blip", "face": "(^o^)",  # green slime
        "pixels": [".GLGG.",
                   "GWKWKG",
                   "GGMMGG",
                   "G.GG.G"],
        "palette": {"G": "110;220;90", "L": "200;250;180", "M": "40;90;30",
                    "W": EYE_WHITE, "K": PUPIL},
        "text": "120;225;100",
    },
    {
        "name": "Ember", "face": "(>v<)",  # little red dragon
        "pixels": ["VHRRHV",
                   "RWKWKR",
                   "VRTTRV",
                   ".RCCR."],
        "palette": {"R": "210;80;60", "V": "240;150;90", "H": "95;55;40",
                    "C": "245;220;170", "T": "255;255;255",
                    "W": EYE_WHITE, "K": PUPIL},
        "text": "235;105;80",
    },
    {
        "name": "Bolt", "face": "[o_o]",  # little robot bug
        "pixels": ["A....A",
                   "SSSSSS",
                   "SCDDCS",
                   "S.SS.S"],
        "palette": {"S": "225;225;215", "A": "255;150;40", "D": "40;50;70",
                    "C": "60;220;255"},
        "text": "120;220;255",
    },
]


def build_sprite(monster):
    """Turn a monster's pixel grid into lines of colored half-blocks."""
    grid = monster["pixels"]
    palette = monster["palette"]
    lines = []
    for row in range(0, len(grid), 2):
        top_row, bottom_row = grid[row], grid[row + 1]
        cells = []
        for col in range(len(top_row)):
            top = palette.get(top_row[col])
            bottom = palette.get(bottom_row[col])
            if top and bottom:
                cells.append(f"\033[38;2;{top}m\033[48;2;{bottom}m▀{RESET}")
            elif top:
                cells.append(f"\033[38;2;{top}m▀{RESET}")
            elif bottom:
                cells.append(f"\033[38;2;{bottom}m▄{RESET}")
            else:
                cells.append(" ")
        lines.append("".join(cells))
    return lines


for _monster in MONSTERS:
    _monster["sprite"] = build_sprite(_monster)
    _monster["color"] = f"\033[38;2;{_monster['text']}m"

# agent id -> monster index; kept for the life of the panel so a
# subagent keeps the same monster from start to finish.
ASSIGNED = {}

# session id -> time Enter was last pressed. Finished subagents that
# ended before that time are hidden.
CLEARED = {}


# ---------------------------------------------------------------- usage ----

def price_for(model):
    """Return the price tuple for a model name, or None if unknown."""
    model = model or ""
    for name in sorted(PRICES, key=len, reverse=True):
        if model.startswith(name):
            return PRICES[name]
    return None


class AgentUsage:
    """Reads one subagent's log incrementally and totals its token usage."""

    def __init__(self):
        self.path = None
        self.offset = 0
        self.partial = b""
        self.messages = {}  # message id -> (model, usage); log repeats usage per block

    def update(self, session_id, agent_id):
        if not self.path:
            pattern = os.path.join(PROJECTS_DIR, "*", session_id, "subagents", f"agent-{agent_id}.jsonl")
            found = glob.glob(pattern)
            if not found:
                return
            self.path = found[0]
        try:
            with open(self.path, "rb") as f:
                f.seek(self.offset)
                data = f.read()
                self.offset = f.tell()
        except OSError:
            return
        chunks = (self.partial + data).split(b"\n")
        self.partial = chunks.pop()  # last piece may be an unfinished line
        for raw in chunks:
            try:
                entry = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                continue
            message = entry.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
                continue
            key = message.get("id") or entry.get("uuid") or f"line-{len(self.messages)}"
            self.messages[key] = (message.get("model", ""), message["usage"])

    def totals(self):
        """Return (total tokens, cost in USD or None if any model is unpriced)."""
        tokens = 0
        cost = 0.0
        priced = True
        for model, usage in self.messages.values():
            inp = usage.get("input_tokens", 0) or 0
            out = usage.get("output_tokens", 0) or 0
            read = usage.get("cache_read_input_tokens", 0) or 0
            write = usage.get("cache_creation_input_tokens", 0) or 0
            detail = usage.get("cache_creation") or {}
            write_1h = detail.get("ephemeral_1h_input_tokens", 0) or 0
            write_5m = detail.get("ephemeral_5m_input_tokens", write - write_1h) or 0
            tokens += inp + out + read + write
            price = price_for(model)
            if price is None:
                priced = False
                continue
            p_in, p_out, p_w5, p_w1, p_read = price
            cost += (inp * p_in + out * p_out + write_5m * p_w5 +
                     write_1h * p_w1 + read * p_read) / 1_000_000
        return tokens, (cost if priced else None)


USAGE = {}  # agent key -> AgentUsage


def usage_for(agent, session_id):
    key = agent_key(agent)
    usage = USAGE.setdefault(key, AgentUsage())
    if agent.get("id"):
        usage.update(session_id, agent["id"])
    return usage.totals()


def fmt_tokens(n):
    if n < 1000:
        return f"{n}"
    if n < 1_000_000:
        return f"{n / 1000:.1f}k"
    return f"{n / 1_000_000:.2f}M"


def fmt_cost(cost):
    if cost is None:
        return "price n/a"
    if cost < 0.01:
        return "≈ <$0.01"
    return f"≈ ${cost:.2f}"


# -------------------------------------------------------------- display ----

def short(text, limit):
    text = " ".join(str(text).split())
    if limit < 2:
        return ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def elapsed(seconds):
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m{seconds % 60:02d}s"


def agent_key(agent):
    return agent.get("id") or f"{agent.get('type', 'agent')}-{agent.get('started', 0)}"


def assign_monsters(agents):
    """Give each new agent a monster not already used by a current agent."""
    current = [agent_key(a) for a in agents]
    for agent in sorted(agents, key=lambda a: a.get("started", 0)):
        key = agent_key(agent)
        if key in ASSIGNED:
            continue
        used = {ASSIGNED[k] for k in current if k in ASSIGNED}
        free = [i for i in range(len(MONSTERS)) if i not in used]
        ASSIGNED[key] = free[0] if free else len(ASSIGNED) % len(MONSTERS)


def monster_for(agent):
    return MONSTERS[ASSIGNED.get(agent_key(agent), 0)]


def find_state_files(session_id):
    """Return the state files to show, newest first."""
    if session_id:
        path = os.path.join(STATE_DIR, f"{session_id}.json")
        return [path] if os.path.exists(path) else []
    files = glob.glob(os.path.join(STATE_DIR, "*.json"))
    if not files:
        return []
    files.sort(key=os.path.getmtime, reverse=True)
    now = time.time()
    active = [f for f in files if now - os.path.getmtime(f) <= ACTIVE_WINDOW_SECONDS]
    if not active:
        active = files[:1]  # nothing recent: still show the newest
    return active[:MAX_SESSIONS]


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def visible_agents(state):
    """Agents to show: running ones, plus finished ones since the last Enter."""
    agents = list(state.get("agents", {}).values())
    cleared_at = CLEARED.get(state.get("session_id", "?"), 0)
    if cleared_at:
        agents = [a for a in agents
                  if a.get("status") == "running" or (a.get("ended") or 0) > cleared_at]
    return agents


def render_running(agent, width, now, compact, tokens, cost):
    monster = monster_for(agent)
    color = monster["color"]
    age = elapsed(now - agent.get("started", now))
    idle = elapsed(now - agent.get("last_time", now))
    title = (f"{color}{BOLD}{monster['name']}{RESET} {DIM}the{RESET} "
             f"{CYAN}{agent.get('type', 'agent')}{RESET}  "
             f"{DIM}{agent.get('actions', 0)} actions · running {age} · "
             f"{fmt_tokens(tokens)} tokens · {fmt_cost(cost)}{RESET}")

    if compact:
        lines = [f" {color}{monster['face']}{RESET} {title}"]
        if agent.get("description"):
            lines.append(f"     Job: {short(agent['description'], width - 11)}")
        lines.append(f"     Now: {short(agent.get('last_action', ''), width - 22)} {DIM}({idle} ago){RESET}")
        return lines

    text_width = width - SPRITE_WIDTH - 4
    info = [
        title,
        f"Job:  {short(agent.get('description') or '—', text_width - 6)}",
        f"Now:  {short(agent.get('last_action', ''), text_width - 16)} {DIM}({idle} ago){RESET}",
    ]
    sprite = monster["sprite"] + [" " * SPRITE_WIDTH] * (len(info) - len(monster["sprite"]))
    return [f" {sprite[i]}   {info[i]}" for i in range(len(info))]


def visible_length(text):
    """Length of text as shown on screen, ignoring color codes."""
    return len(ANSI_CODE.sub("", text))


def add_blocks(lines, blocks, width):
    """Add agent blocks with a thin divider between them, as wide as the block above."""
    for i, block in enumerate(blocks):
        if i > 0:
            above = min(width - 1, max(visible_length(line) for line in blocks[i - 1]))
            lines.append(f" {DIM}{'─' * max(1, above - 1)}{RESET}")
        lines.extend(block)


def render(state, width):
    """Render one session's block."""
    lines = []
    now = time.time()
    compact = width < COMPACT_BELOW_WIDTH
    rule = DIM + "─" * width + RESET

    session = state.get("session_id", "?")
    cwd = state.get("cwd", "")
    lines.append(f"{BOLD}Agent Monitor{RESET}  {DIM}session {session[:8]} · {short(cwd, width - 30)}{RESET}")
    lines.append(rule)
    lines.append(f"{BOLD}Main:{RESET} {short(state.get('main_action', 'Ready'), width - 7)}")
    lines.append(rule)

    agents = visible_agents(state)
    if not agents:
        lines.append(f"{DIM}No subagents yet. Monsters appear here when Claude launches them.{RESET}")
        return lines

    assign_monsters(agents)
    usage = {agent_key(a): usage_for(a, session) for a in agents}

    total = len(agents)
    done = sum(1 for a in agents if a.get("status") == "done")
    running = [a for a in agents if a.get("status") == "running"]
    finished = [a for a in agents if a.get("status") == "done"]
    bar_width = max(10, min(40, width - 30))
    filled = round(bar_width * done / total)
    bar = f"{GREEN}{'█' * filled}{DIM}{'░' * (bar_width - filled)}{RESET}"
    lines.append(f"Progress [{bar}] {done}/{total} done · {len(running)} running")

    all_tokens = sum(t for t, _ in usage.values())
    costs = [c for _, c in usage.values()]
    all_cost = None if any(c is None for c in costs) else sum(costs)
    lines.append(f"Usage    {BOLD}{fmt_tokens(all_tokens)} tokens{RESET} · {BOLD}{fmt_cost(all_cost)}{RESET} "
                 f"{DIM}(subagents this request, at API prices){RESET}")
    lines.append("")

    if running:
        lines.append(f"{BOLD}{YELLOW}RUNNING{RESET}")
        lines.append("")
        blocks = []
        for agent in sorted(running, key=lambda a: a.get("started", 0)):
            tokens, cost = usage[agent_key(agent)]
            blocks.append(render_running(agent, width, now, compact, tokens, cost))
        add_blocks(lines, blocks, width)
        lines.append("")

    if finished:
        lines.append(f"{BOLD}{GREEN}FINISHED{RESET}")
        lines.append("")
        blocks = []
        for agent in sorted(finished, key=lambda a: a.get("ended") or 0, reverse=True):
            monster = monster_for(agent)
            tokens, cost = usage[agent_key(agent)]
            took = elapsed((agent.get("ended") or now) - agent.get("started", now))
            label = agent.get("description") or ""
            blocks.append([f" {GREEN}✓{RESET} {monster['color']}{monster['face']} {monster['name']}{RESET} "
                           f"{CYAN}{agent.get('type', 'agent')}{RESET} "
                           f"{short(label, width - 70)} {DIM}({agent.get('actions', 0)} actions, {took}, "
                           f"{fmt_tokens(tokens)} tokens, {fmt_cost(cost)}){RESET}"])
        add_blocks(lines, blocks, width)
    return lines


def render_all(states, width):
    """Stack the sessions that have something to show, newest first."""
    busy = [s for s in states if visible_agents(s)]
    states = busy if busy else states[:1]
    lines = []
    separator = DIM + "═" * width + RESET
    for index, state in enumerate(states):
        if index:
            lines.append("")
            lines.append(separator)
            lines.append("")
        lines.extend(render(state, width))
    return lines


# ------------------------------------------------------------ keyboard ----

def start_keyboard():
    """Put the terminal in character mode so Enter is seen right away."""
    if termios is None or not sys.stdin.isatty():
        return None
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    settings = termios.tcgetattr(fd)
    settings[3] &= ~termios.ECHO  # don't print keystrokes over the panel
    termios.tcsetattr(fd, termios.TCSADRAIN, settings)
    return fd, saved


def stop_keyboard(handle):
    if handle:
        fd, saved = handle
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def enter_pressed():
    """True if Enter was pressed since the last check."""
    if termios is None or not sys.stdin.isatty():
        return False
    pressed = False
    while select.select([sys.stdin], [], [], 0)[0]:
        char = sys.stdin.read(1)
        if not char:
            break
        if char in ("\r", "\n"):
            pressed = True
    return pressed


def draw(lines):
    """Overwrite the screen in place: no full clear, so no flicker."""
    out = [HOME]
    for line in lines:
        out.append(line + RESET + CLEAR_LINE_END + "\n")
    out.append(CLEAR_BELOW)
    sys.stdout.write("".join(out))
    sys.stdout.flush()


def main():
    session_id = sys.argv[1] if len(sys.argv) > 1 else None
    keyboard = start_keyboard()
    sys.stdout.write(HIDE_CURSOR + HOME + CLEAR_SCREEN)
    sys.stdout.flush()
    try:
        while True:
            width, height = shutil.get_terminal_size((80, 24))
            paths = find_state_files(session_id)
            states = [s for s in (load(p) for p in paths) if s]

            if enter_pressed():
                stamp = time.time()
                for state in states:
                    CLEARED[state.get("session_id", "?")] = stamp

            if not states:
                lines = [f"{BOLD}Agent Monitor{RESET}",
                         f"{DIM}Waiting for a Claude Code session with the agent-monitor plugin…{RESET}"]
            else:
                lines = render_all(states, width)
                lines.append("")
                lines.append(f"{DIM}Enter: clear finished · Ctrl+C: quit{RESET}")
            draw(lines[: height - 1])
            time.sleep(REFRESH_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        stop_keyboard(keyboard)
        sys.stdout.write(SHOW_CURSOR + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
