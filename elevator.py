#!/usr/bin/env python3
"""
ELEVATOR PANIC - you run the only elevator in a building full of impatient people.

People appear on floors and want to go somewhere else. You decide where the
elevator goes next. Pick them up, drop them off, and keep everyone calm
before they take the stairs (and complain about you).

Run:      python3 elevator.py
Windows:  pip install windows-curses   (then run the same command)
"""
import curses
import json
import math
import os
import random
import time

SAVE = os.path.join(os.path.expanduser("~"), ".elevator_panic.json")

# colour ids (curses colour pairs, also used by the SVG screenshot exporter)
GREEN, YELLOW, RED, CYAN, BLUE, WHITE, MAGENTA = 1, 2, 3, 4, 5, 6, 7

# ------------------------------------------------------------------ data
KINDS = {
    "N": {"label": "Commuter", "patience": 30, "mult": 1.0, "size": 1},
    "G": {"label": "Grump",    "patience": 18, "mult": 1.5, "size": 1},
    "V": {"label": "VIP",      "patience": 22, "mult": 3.0, "size": 1},
    "H": {"label": "Gurney",   "patience": 36, "mult": 2.0, "size": 2},
}
NAMES = ["Ann", "Raj", "Meera", "Bob", "Chen", "Lola", "Omar", "Priya", "Sam", "Ines",
         "Kofi", "Zoe", "Arjun", "Mia", "Tariq", "Nora", "Dev", "Yuki", "Leo", "Sana"]

# name, patience multiplier, spawn multiplier, complaints allowed, hints per shift
DIFFS = [("CHILL", 1.5, 1.3, 8, 5), ("NORMAL", 1.0, 1.0, 5, 3), ("PANIC", 0.75, 0.8, 3, 1)]
SPEEDS = [("SLOW", 1.2), ("NORMAL", 0.9), ("TURBO", 0.6)]
CAP = 4
DEFAULTS = {"difficulty": 1, "speed": 1, "smart": True, "hints": True, "sound": True}

# name, floors, quota, spawn_secs, max_waiting, kinds, events, blurb
LEVELS = [
    ("LOBBY SHIFT",   4,  6, 5.5, 3, "N",    [],                                    "Warm up. Four floors, friendly faces."),
    ("OFFICE PARK",   5,  8, 4.6, 4, "NG",   [],                                    "Grumps appear. Their patience is short."),
    ("GRAND HOTEL",   6, 10, 4.0, 5, "NGV",  ["vip"],                               "VIPs tip big and wait for nobody."),
    ("HOSPITAL",      7, 12, 3.6, 5, "NGVH", ["vip", "flicker"],                    "Gurneys take two spots. Power flickers."),
    ("SHOPPING MALL", 8, 14, 3.2, 6, "NGVH", ["vip", "flicker", "rush"],            "Rush hour hits without warning."),
    ("OFFICE TOWER",  9, 16, 2.9, 7, "NGVH", ["vip", "flicker", "rush", "closed"],  "Floors close for maintenance."),
    ("SKYSCRAPER",   10, 18, 2.6, 8, "NGVH", ["vip", "flicker", "rush", "closed"],  "Ten floors. Good luck."),
]


def level_cfg(i):
    if i < len(LEVELS):
        return LEVELS[i]
    n = i - len(LEVELS) + 1
    return (f"ENDLESS {n}", 10, 18 + 2 * n, max(1.6, 2.6 - 0.1 * n), 8, "NGVH",
            ["vip", "flicker", "rush", "closed"], "There is no last shift.")


def default_data():
    return {"settings": dict(DEFAULTS), "unlocked": 1, "scores": []}


def load_data():
    d = default_data()
    try:
        with open(SAVE) as f:
            raw = json.load(f)
        d["settings"].update(raw.get("settings", {}))
        d["unlocked"] = max(1, int(raw.get("unlocked", 1)))
        d["scores"] = list(raw.get("scores", []))[:50]
    except Exception:
        pass
    return d


def save_data(d):
    try:
        with open(SAVE, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


# ------------------------------------------------------------------ passengers
class Pax:
    def __init__(self, kind, name, origin, dest, patience):
        self.kind, self.name = kind, name
        self.origin, self.dest = origin, dest
        self.max = self.patience = patience
        self.size = KINDS[kind]["size"]

    @property
    def frac(self):
        return max(0.0, self.patience / self.max)


# ------------------------------------------------------------------ game logic (no curses in here)
class Shift:
    def __init__(self, idx, settings, seed=None):
        self.idx = idx
        (self.name, self.floors, self.quota, self.spawn_every, self.max_wait,
         self.kinds, self.events, self.blurb) = level_cfg(idx)
        self.rng = random.Random(seed)
        d = DIFFS[settings["difficulty"]]
        self.diff_name, self.pat_mult, self.spawn_mult, self.limit, hints = d
        self.hints_on = settings["hints"]
        self.hints_left = hints
        self.smart = settings["smart"]
        self.speed = SPEEDS[settings["speed"]][1]
        self.t = 0.0
        self.floor, self.state = 1, "idle"      # idle | moving | doors | stalled
        self.dir = self.last_dir = 0
        self.move_left = self.door_left = self.stall_left = 0.0
        self.queue, self.riders = [], []
        self.waiting = {f: [] for f in range(1, self.floors + 1)}
        self.closed = {}
        self.rush_until = self.freeze_left = 0.0
        self.spawned = self.delivered = self.lost = 0
        self.score = self.combo = self.complaints = 0
        self.freezes = 0
        self.next_spawn = 1.0
        self.next_event = 16.0 + self.rng.uniform(0, 6)
        self.msg, self.msg_col, self.msg_t = "", WHITE, -99.0
        self.hint_floor, self.hint_text, self.hint_until = None, "", -99.0
        self.beep = False

    # ---- helpers
    def say(self, text, col=WHITE):
        self.msg, self.msg_col, self.msg_t = text, col, self.t

    def used(self):
        return sum(r.size for r in self.riders)

    def total_waiting(self):
        return sum(len(v) for v in self.waiting.values())

    def display_floor(self):
        if self.state == "moving" and self.move_left < self.speed * 0.5:
            return self.floor + self.dir
        return self.floor

    def _complain(self, text):
        self.complaints += 1
        self.lost += 1
        self.combo = 0
        self.beep = True
        self.say(text, RED)

    # ---- player actions
    def press(self, f):
        if not 1 <= f <= self.floors:
            return
        if f in self.closed:
            self.say(f"Floor {f} is closed for maintenance!", YELLOW)
            return
        if f == self.floor and self.state == "idle":
            self._stop()
            return
        if f == self.floor and self.state == "doors":
            return
        if f in self.queue:                      # pressing again = jump the queue
            self.queue.remove(f)
            self.queue.insert(0, f)
        else:
            self.queue.append(f)

    def clear(self):
        keep = {r.dest for r in self.riders}
        self.queue = [f for f in self.queue if f in keep]
        self.say("Queue cleared (riders' buttons stay lit)", CYAN)

    def freeze(self):
        if self.freezes <= 0:
            self.say("No FREEZE charges. Earn one every 5 combo.", YELLOW)
            return
        self.freezes -= 1
        self.freeze_left = 6.0
        self.say("TIME FREEZE! Patience stops for 6 seconds", CYAN)

    def hint(self):
        if not self.hints_on:
            self.say("Hints are turned off (see OPTIONS)", YELLOW)
            return
        if self.hints_left <= 0:
            self.say("No hints left this shift", YELLOW)
            return
        floor, text = self.best_floor()
        if floor is None:
            self.say("Nothing urgent right now. Enjoy it.", GREEN)
            return
        self.hints_left -= 1
        self.hint_floor, self.hint_text, self.hint_until = floor, text, self.t + 7

    def best_floor(self):
        cands = {r.dest for r in self.riders}
        cands |= {f for f, lst in self.waiting.items() if lst}
        best, best_v, best_text = None, 0.0, ""
        for f in cands:
            if f in self.closed:
                continue
            travel = abs(f - self.floor) * self.speed
            v, text = 0.0, ""
            for r in self.riders:
                if r.dest == f:
                    v += 1 + 6 / max(0.5, r.patience * 2 - travel)
                    text = text or f"drop {r.name} on floor {f}"
            space = CAP - self.used()
            for p in self.waiting[f]:
                if p.size <= space:
                    space -= p.size
                    v += 1 + 6 / max(0.5, p.patience - travel)
                    text = text or f"{p.name} on floor {f} has {int(p.patience)}s left"
            if v <= 0:
                continue
            v /= 1 + travel / (3 * self.speed)
            if v > best_v:
                best, best_v, best_text = f, v, text
        return best, best_text

    # ---- simulation
    def update(self, dt):
        self.t += dt
        drain = 0.0 if self.freeze_left > 0 else dt
        self.freeze_left = max(0.0, self.freeze_left - dt)
        for f in [f for f, until in self.closed.items() if self.t >= until]:
            del self.closed[f]
            self.say(f"Floor {f} has reopened", GREEN)
        for f, lst in self.waiting.items():
            for p in lst[:]:
                p.patience -= drain
                if p.patience <= 0:
                    lst.remove(p)
                    self._complain(f"{p.name} gave up on floor {f} and took the stairs! Complaint filed.")
        for r in self.riders[:]:
            r.patience -= drain * 0.5
            if r.patience <= 0:
                self.riders.remove(r)
                self._complain(f"{r.name} escaped through the emergency hatch! Complaint filed.")
        self._events()
        self._spawn()
        self._elevator(dt)

    def _kind(self):
        if len(self.kinds) == 1 or self.rng.random() < 0.55:
            return "N"
        return self.rng.choice(self.kinds[1:])

    def _make(self, kind=None):
        kind = kind or self._kind()
        r = self.rng.random()
        F = self.floors
        if r < 0.45:
            origin, dest = 1, self.rng.randint(2, F)
        elif r < 0.8:
            origin, dest = self.rng.randint(2, F), 1
        else:
            origin, dest = self.rng.sample(range(1, F + 1), 2)
        pat = KINDS[kind]["patience"] * self.pat_mult * max(0.6, 1 - 0.04 * self.idx)
        p = Pax(kind, self.rng.choice(NAMES), origin, dest, pat)
        self.waiting[origin].append(p)
        self.spawned += 1
        return p

    def _spawn(self):
        if self.spawned >= self.quota or self.t < self.next_spawn:
            return
        every = self.spawn_every * self.spawn_mult * (0.5 if self.t < self.rush_until else 1.0)
        self.next_spawn = self.t + every * self.rng.uniform(0.7, 1.3)
        if self.total_waiting() < self.max_wait:
            self._make()

    def _events(self):
        if not self.events or self.t < self.next_event:
            return
        self.next_event = self.t + self.rng.uniform(14, 24)
        ev = self.rng.choice(self.events)
        if ev == "rush":
            self.rush_until = self.t + 12
            self.say("RUSH HOUR! People are pouring in!", RED)
            self.beep = True
        elif ev == "flicker":
            self.state, self.stall_left = "stalled", 3.0
            self.say("POWER FLICKER! Elevator stalled for 3 seconds", RED)
            self.beep = True
        elif ev == "closed":
            options = [f for f in range(2, self.floors + 1) if f != self.floor and f not in self.closed]
            if options:
                f = self.rng.choice(options)
                self.closed[f] = self.t + 12
                self.say(f"Floor {f} CLOSED for maintenance (12s)", YELLOW)
        elif ev == "vip" and self.spawned < self.quota:
            p = self._make("V")
            self.say(f"VIP {p.name} just arrived on floor {p.origin}!", YELLOW)

    def _target(self):
        for f in self.queue:
            if f not in self.closed:
                return f
        return None

    def _fits_any(self):
        return any(self.used() + p.size <= CAP for p in self.waiting[self.floor])

    def _elevator(self, dt):
        if self.state == "stalled":
            self.stall_left -= dt
            if self.stall_left <= 0:
                self.state = "idle"
        elif self.state == "doors":
            self.door_left -= dt
            if self.door_left <= 0:
                self.state = "idle"
        elif self.state == "moving":
            self.move_left -= dt
            if self.move_left <= 0:
                self.floor += self.dir
                self.dir = 0
                stop = self.floor not in self.closed and (
                    self.floor == self._target() or (self.smart and self.floor in self.queue))
                if stop:
                    self._stop()
                else:
                    self.state = "idle"
        if self.state == "idle":
            tgt = self._target()
            if tgt is None:
                if (self.smart and self.waiting[self.floor] and self.floor not in self.closed
                        and self._fits_any()):
                    self._stop()
            elif tgt == self.floor:
                self._stop()
            else:
                self.dir = self.last_dir = 1 if tgt > self.floor else -1
                self.move_left = self.speed
                self.state = "moving"

    def _stop(self):
        f = self.floor
        while f in self.queue:
            self.queue.remove(f)
        moved = 0
        for r in [r for r in self.riders if r.dest == f]:
            self.riders.remove(r)
            self._deliver(r)
            moved += 1
        full = False
        for p in self.waiting[f][:]:
            if self.used() + p.size <= CAP:
                self.waiting[f].remove(p)
                self.riders.append(p)
                if p.dest not in self.queue:
                    self.queue.append(p.dest)
                moved += 1
            else:
                full = True
        if full:
            self.say("Elevator full! Some people have to wait.", YELLOW)
        self.state = "doors"
        self.door_left = 0.7 + 0.25 * moved
        self.dir = 0

    def _deliver(self, r):
        pts = int(100 * KINDS[r.kind]["mult"] * (0.5 + r.frac) * (1 + min(self.combo, 10) * 0.1))
        self.score += pts
        self.delivered += 1
        self.combo += 1
        text = f"+{pts}  {r.name} delivered"
        if self.combo % 5 == 0 and self.freezes < 3:
            self.freezes += 1
            text += "   COMBO! +1 FREEZE"
        self.say(text, GREEN)

    def status(self):
        if self.complaints >= self.limit:
            return "fired"
        if self.spawned >= self.quota and not self.riders and not any(self.waiting.values()):
            return "done"
        return None


# ------------------------------------------------------------------ canvases
class CursesCanvas:
    def __init__(self, s):
        self.s = s

    def size(self):
        return self.s.getmaxyx()

    def put(self, y, x, text, col=0, bold=False, rev=False, dim=False):
        h, w = self.size()
        if not (0 <= y < h) or x >= w or not text:
            return
        attr = curses.color_pair(col) if col else 0
        if bold:
            attr |= curses.A_BOLD
        if rev:
            attr |= curses.A_REVERSE
        if dim:
            attr |= curses.A_DIM
        try:
            self.s.addstr(y, max(0, x), text[: max(0, w - x - 1)], attr)
        except curses.error:
            pass


class SvgCanvas:
    COLORS = {0: "#c9d1d9", 1: "#3fb950", 2: "#d29922", 3: "#f85149", 4: "#39c5cf",
              5: "#58a6ff", 6: "#e6edf3", 7: "#bc8cff"}

    def __init__(self, rows=24, cols=80):
        self.rows, self.cols, self.ops = rows, cols, []

    def size(self):
        return self.rows, self.cols

    def put(self, y, x, text, col=0, bold=False, rev=False, dim=False):
        if 0 <= y < self.rows and text:
            self.ops.append((y, x, text[: max(0, self.cols - x - 1)], col, bold, rev, dim))

    def save(self, path, title):
        cw, lh, px, py = 9.0, 21, 20, 50
        width, height = int(self.cols * cw + px * 2), py + self.rows * lh + 18
        esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="Consolas, Menlo, \'DejaVu Sans Mono\', monospace" font-size="15">',
             f'<rect width="{width}" height="{height}" rx="12" fill="#0d1117" stroke="#30363d"/>',
             f'<rect width="{width}" height="34" rx="12" fill="#161b22"/><rect y="22" width="{width}" height="12" fill="#161b22"/>',
             '<circle cx="22" cy="17" r="6" fill="#f85149"/><circle cx="42" cy="17" r="6" fill="#d29922"/>'
             '<circle cx="62" cy="17" r="6" fill="#3fb950"/>',
             f'<text x="{width // 2}" y="22" text-anchor="middle" fill="#8b949e" font-size="13">{esc(title)}</text>']
        for y, x, text, col, bold, rev, dim in self.ops:
            tx, ty, tw = px + x * cw, py + y * lh + 15, len(text) * cw
            fill = self.COLORS.get(col, self.COLORS[0])
            if rev:
                o.append(f'<rect x="{tx}" y="{ty - 15}" width="{tw}" height="{lh}" fill="{fill}"/>')
                fill = "#0d1117"
            extra = (' font-weight="bold"' if bold else "") + (' opacity="0.6"' if dim else "")
            o.append(f'<text x="{tx}" y="{ty}" fill="{fill}" textLength="{tw}" lengthAdjust="spacing" '
                     f'xml:space="preserve"{extra}>{esc(text)}</text>')
        o.append("</svg>")
        with open(path, "w") as f:
            f.write("\n".join(o))


# ------------------------------------------------------------------ drawing
def center(cv, y, text, col=0, bold=False, rev=False, dim=False):
    h, w = cv.size()
    cv.put(y, max(0, (w - len(text)) // 2), text, col, bold, rev, dim)


def draw_lines(cv, lines):
    h, w = cv.size()
    top = max(1, (h - len(lines)) // 2)
    for i, ln in enumerate(lines):
        text, col, bold = (ln + (0, False))[:3] if isinstance(ln, tuple) else (ln, 0, False)
        center(cv, top + i, text, col, bold)


def banner(cv, y):
    center(cv, y,     "+---------------------------------------+", CYAN)
    center(cv, y + 1, "|   E L E V A T O R     P A N I C   [^v] |", CYAN, bold=True)
    center(cv, y + 2, "+---------------------------------------+", CYAN)


def draw_menu(cv, items, sel, footer="UP/DOWN move    ENTER select    Q quit", sub=None):
    h, w = cv.size()
    banner(cv, 1)
    center(cv, 5, sub or "Run the lift. Keep everyone happy. Try not to scream.", dim=True)
    top = 8
    for i, text in enumerate(items):
        label = f"  {text}  "
        if i == sel:
            center(cv, top + i * 2, "> " + text + " <", YELLOW, bold=True, rev=True)
        else:
            center(cv, top + i * 2, label)
    center(cv, h - 2, footer, dim=True)


def draw_options(cv, rows, sel, desc):
    h, w = cv.size()
    center(cv, 1, "O P T I O N S", CYAN, bold=True)
    top = 4
    for i, (name, value) in enumerate(rows):
        line = f"{name:<18}< {value:^9} >"
        if i == sel:
            center(cv, top + i * 2, line, YELLOW, bold=True, rev=True)
        else:
            center(cv, top + i * 2, line)
    center(cv, top + len(rows) * 2 + 1, desc, dim=True)
    center(cv, h - 2, "UP/DOWN pick    LEFT/RIGHT change    Q back", dim=True)


def draw_token(cv, y, x, p, frozen=False):
    n = max(0, min(3, math.ceil(p.frac * 3)))
    bar = "#" * n + "-" * (3 - n)
    col = CYAN if frozen else (GREEN if p.frac > 0.5 else YELLOW if p.frac > 0.25 else RED)
    cv.put(y, x, f"{p.kind}>{p.dest:<2}[{bar}]", col, bold=(p.kind == "V"))


def car_label(sh):
    n = f"{sh.used()}/{CAP}"
    if sh.state == "moving":
        a = "^" if sh.last_dir > 0 else "v"
        return f"[{a}{n}{a}]", CYAN
    if sh.state == "doors":
        return f"[<{n}>]", YELLOW
    if sh.state == "stalled":
        return f"[x{n}x]", RED
    return f"[ {n} ]", (RED if sh.used() >= CAP else GREEN)


def draw_shift(cv, sh, paused=False):
    h, w = cv.size()
    F = sh.floors
    if h < F + 10 or w < 72:
        cv.put(0, 0, f"Terminal too small. Need at least 72 x {F + 10}.", RED, bold=True)
        return
    frozen = sh.freeze_left > 0
    cv.put(0, 0, f" ELEVATOR PANIC :: SHIFT {sh.idx + 1} {sh.name} ".ljust(w - 1), CYAN, rev=True)
    cv.put(1, 0, f"SCORE {sh.score:<6} DELIVERED {sh.delivered}/{sh.quota}   COMBO x{sh.combo}   "
                 f"MODE {sh.diff_name}", WHITE)
    boxes = "".join("[X]" if i < sh.complaints else "[ ]" for i in range(sh.limit))
    cv.put(2, 0, "COMPLAINTS ", WHITE)
    cv.put(2, 11, boxes, RED if sh.complaints else GREEN, bold=True)
    x = 11 + len(boxes) + 3
    cv.put(2, x, f"FREEZE x{sh.freezes} [F]", CYAN, bold=sh.freezes > 0)
    cv.put(2, x + 16, f"HINTS {sh.hints_left} [H]", YELLOW if sh.hints_on else WHITE, dim=not sh.hints_on)
    cv.put(3, 0, "FL  SHAFT   Q   WAITING (type > floor wanted [patience])", dim=True)

    df = sh.display_floor()
    for f in range(F, 0, -1):
        y = 4 + (F - f)
        cv.put(y, 0, f"{f:>2}", WHITE, bold=True)
        cv.put(y, 3, "|")
        if f == df:
            label, col = car_label(sh)
            cv.put(y, 4, label, col, bold=True)
        else:
            cv.put(y, 4, "   :   ", dim=True)
        cv.put(y, 11, "|")
        if f in sh.queue:
            cv.put(y, 13, f"q{sh.queue.index(f) + 1}", CYAN, bold=True)
        tx = 17
        if f in sh.closed:
            cv.put(y, tx, f"[CLOSED {int(sh.closed[f] - sh.t) + 1}s]", RED, bold=True)
            tx += 14
        lst = sh.waiting[f]
        for p in lst[:5]:
            draw_token(cv, y, tx, p, frozen)
            tx += 10
        if len(lst) > 5:
            cv.put(y, tx, f"+{len(lst) - 5}", WHITE)
        if sh.hint_floor == f and sh.t < sh.hint_until:
            cv.put(y, w - 10, "<< HINT", YELLOW, bold=True)

    y = 4 + F + 1
    cv.put(y, 0, "INSIDE ", WHITE, bold=True)
    tx = 8
    for r in sh.riders:
        draw_token(cv, y, tx, r, frozen)
        tx += 10
    if not sh.riders:
        cv.put(y, 8, "(empty)", dim=True)
    cv.put(y, w - 14, f"LOAD {sh.used()}/{CAP}", RED if sh.used() >= CAP else WHITE)
    cv.put(y + 1, 0, "QUEUE  ", WHITE, bold=True)
    cv.put(y + 1, 8, "  >  ".join(str(f) for f in sh.queue) if sh.queue else "(empty)", CYAN, dim=not sh.queue)
    status = []
    if frozen:
        status.append(f"FREEZE {sh.freeze_left:0.0f}s")
    if sh.t < sh.rush_until:
        status.append(f"RUSH HOUR {sh.rush_until - sh.t:0.0f}s")
    if sh.state == "stalled":
        status.append("POWER OUT")
    if status:
        cv.put(y + 2, 0, "STATUS ", WHITE, bold=True)
        cv.put(y + 2, 8, "   ".join(status), RED, bold=True)
    if sh.t - sh.msg_t < 4:
        cv.put(y + 3, 0, sh.msg, sh.msg_col, bold=True)
    if sh.t < sh.hint_until:
        cv.put(y + 4, 0, "HINT: " + sh.hint_text, YELLOW, bold=True)
    cv.put(h - 1, 0, "[1-9,0] floor (again=priority)  [X] clear  [F] freeze  [H] hint  [P] pause", dim=True)
    if paused:
        box = ["                              ",
               "           PAUSED             ",
               "                              ",
               "     P resume    Q quit       ",
               "                              "]
        for i, line in enumerate(box):
            center(cv, h // 2 - 2 + i, line, YELLOW, bold=True, rev=True)


HOW_TO = [
    [("HOW TO PLAY  (1/3)", CYAN, True), "",
     "You are the dispatcher of the only elevator in the building.",
     "People appear on floors. The letter shows who they are, the number",
     "is the floor they want, and the bar is how patient they still are.", "",
     "   N>4 [###]   a Commuter who wants floor 4, very patient", "",
     "Press a floor number to send the elevator there.",
     "Pressing a floor you already queued jumps it to the FRONT.",
     "When the doors open, people get out and the waiting ones get in.",
     "Their destination buttons are pressed for you.", "",
     ("Press any key for the next page", YELLOW, False)],
    [("PEOPLE  (2/3)", CYAN, True), "",
     "N  Commuter   normal patience, normal points",
     "G  Grump      loses patience fast, 1.5x points",
     "V  VIP        3x points, but does not wait long",
     "H  Gurney     takes TWO spots in the elevator, 2x points", "",
     "Patience runs out = they leave and you get a COMPLAINT.",
     "Too many complaints and you are FIRED.", "",
     "Riders are more patient than waiters, but not forever.",
     "Fast delivery gives more points. Combos give a score multiplier.", "",
     ("Press any key for the next page", YELLOW, False)],
    [("KEYS AND TOOLS  (3/3)", CYAN, True), "",
     "1-9, 0    send the elevator to that floor (0 = floor 10)",
     "UP/DOWN   queue the next floor above or below",
     "X         clear your queue (riders' buttons stay)",
     "F         FREEZE: patience stops for 6 seconds",
     "          (earn one for every 5 deliveries in a row)",
     "H         HINT: highlights the best next move (limited per shift)",
     "P         pause", "",
     "EVENTS: rush hours, power flickers, closed floors, VIP arrivals.",
     "In OPTIONS you can change difficulty, speed, smart stops and more.", "",
     ("Press any key to go back", YELLOW, False)],
]

OPTION_INFO = {
    "difficulty": "CHILL: patient riders, 8 complaints.  PANIC: edgy riders, 3 complaints.",
    "speed": "How fast the elevator travels between floors.",
    "smart": "ON: stops at queued floors it passes, and opens doors for people already there.",
    "hints": "ON: press H for a limited number of hints per shift.",
    "sound": "ON: terminal beep on complaints and events.",
}


# ------------------------------------------------------------------ app
class App:
    def __init__(self, stdscr):
        self.s = stdscr
        self.cv = CursesCanvas(stdscr)
        self.data = load_data()

    # ---- small ui helpers
    def key(self):
        self.s.nodelay(False)
        ch = self.s.getch()
        return ch

    def show(self, lines):
        self.s.erase()
        draw_lines(self.cv, lines)
        self.s.refresh()
        self.key()
        curses.flushinp()

    def menu(self, items, sel=0, **kw):
        while True:
            self.s.erase()
            draw_menu(self.cv, items, sel, **kw)
            self.s.refresh()
            ch = self.key()
            if ch in (curses.KEY_UP, ord("w"), ord("k")):
                sel = (sel - 1) % len(items)
            elif ch in (curses.KEY_DOWN, ord("s"), ord("j")):
                sel = (sel + 1) % len(items)
            elif ch in (10, 13, curses.KEY_ENTER, ord(" ")):
                return sel
            elif ch in (27, ord("q")):
                return -1

    def options(self):
        st = self.data["settings"]
        keys = ["difficulty", "speed", "smart", "hints", "sound"]
        sel = 0
        while True:
            rows = [("DIFFICULTY", DIFFS[st["difficulty"]][0]), ("ELEVATOR SPEED", SPEEDS[st["speed"]][0]),
                    ("SMART STOPS", "ON" if st["smart"] else "OFF"), ("HINTS", "ON" if st["hints"] else "OFF"),
                    ("SOUND", "ON" if st["sound"] else "OFF")]
            self.s.erase()
            draw_options(self.cv, rows, sel, OPTION_INFO[keys[sel]])
            self.s.refresh()
            ch = self.key()
            k = keys[sel]
            if ch in (curses.KEY_UP, ord("w"), ord("k")):
                sel = (sel - 1) % len(keys)
            elif ch in (curses.KEY_DOWN, ord("s"), ord("j")):
                sel = (sel + 1) % len(keys)
            elif ch in (curses.KEY_RIGHT, curses.KEY_LEFT, 10, 13, ord(" "), ord("d"), ord("a")):
                step = -1 if ch in (curses.KEY_LEFT, ord("a")) else 1
                if k == "difficulty":
                    st[k] = (st[k] + step) % len(DIFFS)
                elif k == "speed":
                    st[k] = (st[k] + step) % len(SPEEDS)
                else:
                    st[k] = not st[k]
            elif ch in (27, ord("q")):
                save_data(self.data)
                return

    def howto(self):
        for page in HOW_TO:
            self.show(page)

    def scores(self):
        rows = sorted(self.data["scores"], key=lambda e: -e["score"])[:8]
        lines = [("H I G H   S C O R E S", CYAN, True), ""]
        if not rows:
            lines.append("No scores yet. Go get fired.")
        for i, e in enumerate(rows, 1):
            lines.append(f"{i}.  {e['score']:>7}   shift {e['level']}   {e['mode']}")
        lines += ["", ("Press any key to go back", YELLOW, False)]
        self.show(lines)

    def level_select(self):
        n = self.data["unlocked"]
        names = [f"{i + 1}  {level_cfg(i)[0]}" for i in range(min(n, len(LEVELS)))]
        if n > len(LEVELS):
            names.append("ENDLESS MODE")
        pick = self.menu(names, footer="Pick where to start    Q back", sub="Unlocked shifts")
        if pick >= 0:
            self.play(pick)

    # ---- one shift
    def run_shift(self, sh):
        st = self.data["settings"]
        self.s.nodelay(True)
        paused = False
        last = time.time()
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            while True:
                ch = self.s.getch()
                if ch == -1:
                    break
                if paused:
                    if ch in (ord("p"), ord("P"), 27, 10, 13):
                        paused = False
                    elif ch in (ord("q"), ord("Q")):
                        return "quit"
                    continue
                if ord("1") <= ch <= ord("9"):
                    sh.press(ch - ord("0"))
                elif ch == ord("0"):
                    sh.press(10)
                elif ch == curses.KEY_UP:
                    sh.press(min(sh.floors, (sh.queue[-1] if sh.queue else sh.floor) + 1))
                elif ch == curses.KEY_DOWN:
                    sh.press(max(1, (sh.queue[-1] if sh.queue else sh.floor) - 1))
                elif ch in (ord("x"), ord("X")):
                    sh.clear()
                elif ch in (ord("f"), ord("F")):
                    sh.freeze()
                elif ch in (ord("h"), ord("H")):
                    sh.hint()
                elif ch in (ord("p"), ord("P"), 27):
                    paused = True
            if not paused:
                sh.update(dt)
                if sh.beep:
                    sh.beep = False
                    if st["sound"]:
                        curses.beep()
            result = sh.status()
            if result:
                return result
            self.s.erase()
            draw_shift(self.cv, sh, paused)
            self.s.refresh()
            time.sleep(0.03)

    # ---- a whole run
    def play(self, start=0):
        st = self.data["settings"]
        total, idx = 0, start
        while True:
            cfg = level_cfg(idx)
            name, floors, quota, _, _, kinds, events, blurb = cfg
            people = "  ".join(f"{k}={KINDS[k]['label']}" for k in kinds)
            self.show([(f"SHIFT {idx + 1}", CYAN, True), (name, RED, True), "",
                       blurb, "",
                       (f"{floors} floors    {quota} people    mode {DIFFS[st['difficulty']][0]}", YELLOW, False), "",
                       people, "", ("Press any key to start the shift", WHITE, True)])
            sh = Shift(idx, st)
            result = self.run_shift(sh)
            if result == "quit":
                total += sh.score
                self.finish(total, idx, quit_early=True)
                return
            if result == "fired":
                total += sh.score
                self.show([("YOU'RE FIRED!", RED, True), "",
                           f"{sh.complaints} complaints were too many.",
                           f"You delivered {sh.delivered} of {quota} people on shift {idx + 1}.", "",
                           (f"Run score: {total}", YELLOW, True), "", ("Press any key...", WHITE, False)])
                self.finish(total, idx)
                return
            bonus = 300 * (idx + 1) if sh.complaints == 0 else 0
            total += sh.score + bonus
            self.data["unlocked"] = max(self.data["unlocked"], idx + 2)
            save_data(self.data)
            self.show([("SHIFT COMPLETE", GREEN, True), "",
                       f"Delivered {sh.delivered}   Lost {sh.lost}   Complaints {sh.complaints}",
                       f"Shift score {sh.score}" + (f"   +{bonus} NO-COMPLAINTS BONUS" if bonus else ""), "",
                       (f"Run score: {total}", YELLOW, True), "", ("Press any key for the next shift...", WHITE, True)])
            idx += 1

    def finish(self, total, idx, quit_early=False):
        if total > 0:
            self.data["scores"].append({"score": total, "level": idx + 1,
                                        "mode": DIFFS[self.data["settings"]["difficulty"]][0]})
            self.data["scores"] = sorted(self.data["scores"], key=lambda e: -e["score"])[:50]
            save_data(self.data)

    def main(self):
        curses.curs_set(0)
        self.s.keypad(True)
        curses.start_color()
        for i, c in enumerate((curses.COLOR_GREEN, curses.COLOR_YELLOW, curses.COLOR_RED, curses.COLOR_CYAN,
                               curses.COLOR_BLUE, curses.COLOR_WHITE, curses.COLOR_MAGENTA), 1):
            curses.init_pair(i, c, curses.COLOR_BLACK)
        sel = 0
        while True:
            items = ["PLAY", "LEVEL SELECT", "HOW TO PLAY", "OPTIONS", "HIGH SCORES", "QUIT"]
            sel = self.menu(items, sel)
            if sel in (-1, 5):
                return
            if sel == 0:
                self.play(0)
            elif sel == 1:
                self.level_select()
            elif sel == 2:
                self.howto()
            elif sel == 3:
                self.options()
            elif sel == 4:
                self.scores()


def main():
    os.environ.setdefault("ESCDELAY", "25")
    try:
        curses.wrapper(lambda s: App(s).main())
    except KeyboardInterrupt:
        pass
    print("Shift over. The building thanks you (barely).")


if __name__ == "__main__":
    main()
