"""Theory N-Queens visualizer (tkinter, stdlib only).

Canvas board + legend, algorithm panel with counters,
same transport buttons + keyboard shortcuts.

Split from solver.py on purpose:
  solver.py     = algorithm + counting (report explains this).
  visual_gui.py = presentation aid (what the audience clicks).

Controls: Continue, Pause, Next, Undo, Restart, Skip to result,
Another solution (jump to the next solution layout).
Board (left) + live algorithm panel (right): the running line is
highlighted and its board effect is explained underneath.

Run:  python3 visual_gui.py
"""

import tkinter as tk
from tkinter import ttk, messagebox

from solver import NQueensSolver


# Code-shaped but layman: keeps def/if/for structure from solver.py so the
# highlight matches the real program, but words stay plain.
# Index matters: steps store which lines to highlight in "hl".
ALGO_LINES = [
    "def solve_row(row):",
    "    steps_tried += 1",
    "    if row == N:  # past the last row",
    "        save this board as one answer; go back",
    "    if this row has a fixed queen: keep it, solve next row",
    "    for each column in this row:",
    "        if attacked here (same column or diagonal): skip",
    "        put queen here; block its column + diagonals",
    "        solve next row (one step deeper)",
    "        take queen away; unblock (try next column)",
]

HL_BG, HL_FG = "#ffe066", "#000000"

# colours — light floor, pink attacked squares, blue queen / orange fixed
FLOOR_A, FLOOR_B = "#f1f3f5", "#dee2e6"
BEAM_A, BEAM_B = "#ffe3e3", "#ffc9c9"
Q_COL, F_COL = "#228be6", "#f76707"
TONES = {"ok": "#2f9e44", "bad": "#e03131", "undo": "#f08c00", "sol": "#7048e8"}


def parse_fixed(text, n):
    """Parse GUI '1:1, 2:3' (1..N) -> {0: 0, 1: 2} (0-indexed for solver)."""
    text = (text or "").strip()
    if not text:
        return {}
    fixed = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"bad fixed entry '{part}', use row:col in 1..{n}")
        r, c = part.split(":", 1)
        r, c = int(r.strip()) - 1, int(c.strip()) - 1
        if not (0 <= r < n and 0 <= c < n):
            raise ValueError(f"fixed ({r + 1}:{c + 1}) out of 1..{n} for N={n}")
        if r in fixed:
            raise ValueError(f"two fixed queens in row {r + 1}; only one per row")
        fixed[r] = c
    return fixed


def find_attacker(board, r, c):
    """First queen that attacks square (r, c), or None.

    Returns (row2, col2, 'column' | 'diagonal'). Same-row is ignored
    (one queen per row is guaranteed by the search itself).
    """
    for r2, c2 in enumerate(board):
        if r2 == r or c2 < 0:
            continue
        if c2 == c:
            return (r2, c2, "column")
        if abs(r - r2) == abs(c - c2):
            return (r2, c2, "diagonal")
    return None


def build_steps(n, fixed, show_skips=True, cap=30000):
    """Run the DFS once, return (steps, truncated).

    Each step:
      {label, why, hl, board, cell, tone, link,
       tried, skipped, sols, solutions}
    hl = ALGO_LINES indices to highlight; why = board effect in words.
    steps[0] = initial board. Truncated at `cap` for big N.
    """
    solver = NQueensSolver(n, fixed)
    if solver._fixed_conflict():
        board = [-1] * n
        for r, c in fixed.items():
            board[r] = c
        # locate one conflicting pair for the red link line
        link = None
        rows = sorted(fixed)
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                r1, c1, r2, c2 = rows[i], fixed[rows[i]], rows[j], fixed[rows[j]]
                if c1 == c2 or abs(r1 - r2) == abs(c1 - c2):
                    link = (r1, c1, r2, c2)
                    break
            if link:
                break
        steps = [{
            "label": "start: empty board, enter row 1",
            "why": "Nothing placed yet. solve_row(row 1) starts, steps_tried += 1. "
                   "Blue Q = queen, orange F = fixed queen.",
            "hl": [0, 1], "board": board,
            "cell": None, "tone": None, "link": None,
            "tried": 0, "skipped": 0, "sols": 0, "solutions": 0,
        }]
        steps.append({
            "label": "fixed queens attack each other -> 0 solutions",
            "why": "Pre-check fails: two F share a column/diagonal "
                   "(the 'if attacked: skip' idea). Board frozen, search never starts.",
            "hl": [6], "board": board,
            "cell": (link[0], link[1]) if link else None,
            "tone": "bad", "link": link,
            "tried": 0, "skipped": 0, "sols": 0, "solutions": 0,
        })
        return steps, False

    board = [-1] * n
    for r, c in fixed.items():
        board[r] = c
    st = {"tried": 0, "skipped": 0, "sols": 0}
    steps = []

    def add(label, why, hl, cell=None, tone=None, link=None, b=None):
        bb = list(board if b is None else b)
        steps.append({"label": label, "why": why, "hl": hl, "board": bb,
                      "cell": cell, "tone": tone, "link": link,
                      "tried": st["tried"], "skipped": st["skipped"],
                      "sols": st["sols"], "solutions": st["sols"]})

    add("start: empty board, enter row 1",
        "Nothing placed yet. solve_row(row 1) starts, steps_tried += 1. "
        "Blue Q = queen, orange F = fixed queen; pink = attacked.",
        [0, 1])

    truncated = False

    def go(r):
        st["tried"] += 1
        if len(steps) >= cap:
            return True  # truncated signal
        if r == n:
            st["sols"] += 1
            add(f"solution #{st['sols']} found",
                "'past the last row' is true: every row has one safe queen, "
                "so save this board, then unwind and keep searching.",
                [2, 3], tone="sol", b=board.copy())
            return len(steps) >= cap
        if r in fixed:
            c = fixed[r]
            add(f"fixed row {r + 1}: keep F at col {c + 1}",
                "'fixed queen' line hits: F stays, nothing new blocked, "
                f"solve row {r + 2} next.",
                [4], cell=(r, c), tone="ok")
            return go(r + 1)
        for c in range(n):
            hit = find_attacker(board, r, c)
            if hit:
                st["skipped"] += 1
                if show_skips:
                    r2, c2, kind = hit
                    add(f"skip row {r + 1} col {c + 1}: attacked ({kind})",
                        f"A queen here would be attacked by row {r2 + 1}/col {c2 + 1} "
                        f"({'same column' if kind == 'column' else 'diagonal'}). "
                        "The red line shows the clash -> try the next column.",
                        [5, 6], cell=(r, c), tone="bad",
                        link=(r, c, r2, c2))
                    if len(steps) >= cap:
                        return True
                continue
            board[r] = c
            add(f"place queen row {r + 1} col {c + 1}",
                f"Column {c + 1} is safe: 'put queen here' draws Q and its column "
                f"and diagonals turn pink; then 'solve next row' goes to row {r + 2}.",
                [5, 7, 8], cell=(r, c), tone="ok")
            if len(steps) >= cap:
                return True
            stop = go(r + 1)
            board[r] = -1
            add(f"backtrack: remove row {r + 1}",
                "Nothing below worked (or all of it was explored), so 'take queen "
                "away' erases this Q and unblocks its column; "
                "the loop tries the next column.",
                [9], cell=(r, c), tone="undo")
            if stop or len(steps) >= cap:
                return True
        return False

    go(0)
    if len(steps) >= cap:
        truncated = True
    return steps, truncated


class NQueensGUI:
    def __init__(self, root):
        self.root = root
        root.title("N-Queens — Backtracking Visualizer")
        root.geometry("1120x720")
        root.minsize(900, 600)
        self.playing = False
        self.steps = []
        self.idx = 0
        self.truncated = False
        self.n = 4
        self.fixed = {}
        self.algo_labels = []

        # ---- controls (2 rows)
        top = ttk.Frame(root, padding=(8, 8, 8, 0))
        top.pack(fill="x")
        ttk.Label(top, text="N (rows = cols):").pack(side="left")
        self.n_var = tk.IntVar(value=4)
        ttk.Spinbox(top, from_=1, to=8, width=3,
                    textvariable=self.n_var).pack(side="left", padx=4)
        ttk.Label(top, text="fixed (row:col)").pack(side="left", padx=(8, 2))
        self.fixed_var = tk.StringVar(value="")
        ttk.Entry(top, width=12, textvariable=self.fixed_var).pack(side="left")
        ttk.Button(top, text="Load", command=self.reload).pack(side="left", padx=10)

        top2 = ttk.Frame(root, padding=(8, 4, 8, 0))
        top2.pack(fill="x")
        self.skips_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="show skipped squares",
                        variable=self.skips_var).pack(side="left", padx=(0, 6))
        self.attacks_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="show attacks", variable=self.attacks_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(top2, text="delay ms").pack(side="left", padx=(10, 2))
        self.delay_var = tk.IntVar(value=300)
        ttk.Scale(top2, from_=30, to=1000, variable=self.delay_var,
                  orient="horizontal", length=100).pack(side="left")

        # ---- middle: board left, algorithm right
        mid = ttk.Frame(root, padding=8)
        mid.pack(fill="both", expand=True)
        mid.columnconfigure(0, weight=3, uniform="half")
        mid.columnconfigure(1, weight=2, uniform="half")
        mid.rowconfigure(0, weight=1)

        left = ttk.Frame(mid)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.canvas = tk.Canvas(left, highlightthickness=0, bg=root.cget("bg"))
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._render())
        self._build_legend(left)

        algo_box = ttk.LabelFrame(mid, text="Algorithm (live)", padding=8)
        algo_box.grid(row=0, column=1, sticky="nsew")
        for i, line in enumerate(ALGO_LINES):
            lab = tk.Label(algo_box, text=f"{i}: {line}", anchor="w",
                           justify="left", font=("TkFixedFont", 10),
                           padx=6, pady=2)
            lab.pack(fill="x")
            self.algo_labels.append(lab)
        ttk.Label(algo_box, text="Board effect:",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(10, 0))
        self.why = tk.Label(algo_box, text="", anchor="nw", justify="left",
                            wraplength=400, font=("TkDefaultFont", 10), height=7)
        self.why.pack(fill="x")
        ttk.Label(algo_box, text="Counters:",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(6, 0))
        self.stats = tk.Label(algo_box, text="", anchor="w", justify="left",
                              font=("TkFixedFont", 10))
        self.stats.pack(fill="x")

        self.status = ttk.Label(root, text="", padding=4)
        self.status.pack()

        bar = ttk.Frame(root, padding=(8, 2, 8, 10))
        bar.pack()
        for text, cmd in (("Continue", self.on_continue), ("Pause", self.on_pause),
                          ("Next", self.on_next), ("Undo", self.on_undo),
                          ("Restart", self.on_restart), ("Skip to result", self.on_end),
                          ("Another solution", self.on_solution)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=4)

        root.bind("<Right>", lambda e: self.on_next())
        root.bind("<Left>", lambda e: self.on_undo())
        root.bind("<space>", lambda e: self.on_pause() if self.playing else self.on_continue())

        self.reload()

    def _build_legend(self, parent):
        leg = ttk.Frame(parent, padding=(0, 6, 0, 0))
        leg.pack(fill="x")
        items = [(Q_COL, "queen"), (F_COL, "fixed queen"),
                 (BEAM_B, "attacked"), (FLOOR_B, "free")]
        for col, text in items:
            tk.Label(leg, bg=col, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(leg, text=text).pack(side="left", padx=(0, 10))
        ttk.Label(parent, text="rows = one queen each, columns = positions",
                  foreground="#495057").pack(anchor="w")

    # ----- state -----
    def reload(self):
        self.on_pause()
        try:
            n = int(self.n_var.get())
            fixed = parse_fixed(self.fixed_var.get(), n)
        except Exception as e:
            messagebox.showerror("Bad input", str(e))
            return
        if n > 8:
            messagebox.showwarning("Big N", "GUI is capped at N<=8; use experiment.py for N=9..10.")
            return
        self.n, self.fixed = n, fixed
        self.steps, self.truncated = build_steps(n, fixed, self.skips_var.get())
        self.idx = 0
        self._render()

    # ----- drawing (canvas board) -----
    def _draw_board(self):
        step = self.steps[self.idx]
        board, n = step["board"], self.n
        cv = self.canvas
        cv.delete("all")
        W, H = max(cv.winfo_width(), 60), max(cv.winfo_height(), 60)
        m = 24
        cs = max(14, min(W - m, H - m) // n)
        x0 = m + max(0, (W - m - cs * n) // 2)
        y0 = m + max(0, (H - m - cs * n) // 2)
        small, big = max(7, cs // 6), max(10, cs // 3)

        for i in range(n):
            cv.create_text(x0 + i * cs + cs // 2, y0 - 12, text=str(i + 1),
                           font=("Helvetica", small + 2, "bold"), fill="#495057")
            cv.create_text(x0 - 12, y0 + i * cs + cs // 2, text=str(i + 1),
                           font=("Helvetica", small + 2, "bold"), fill="#495057")

        show_attacks = self.attacks_var.get()
        for r in range(n):
            for c in range(n):
                x1, y1 = x0 + c * cs, y0 + r * cs
                x2, y2 = x1 + cs, y1 + cs
                occupied = board[r] == c
                even = (r + c) % 2 == 0
                fill = FLOOR_A if even else FLOOR_B
                if show_attacks and not occupied and find_attacker(board, r, c):
                    fill = BEAM_A if even else BEAM_B
                cv.create_rectangle(x1, y1, x2, y2, fill=fill, outline="#868e96")
                if occupied:
                    is_fixed = self.fixed.get(r) == c
                    cx, cy, rad = (x1 + x2) / 2, (y1 + y2) / 2, cs * 0.30
                    cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad,
                                   fill=F_COL if is_fixed else Q_COL,
                                   outline="white", width=2)
                    cv.create_text(cx, cy, text="F" if is_fixed else "Q",
                                   fill="white", font=("Helvetica", big, "bold"))

        def center(r, c):
            return x0 + c * cs + cs / 2, y0 + r * cs + cs / 2

        if step["link"]:
            r, c, r2, c2 = step["link"]
            ax, ay = center(r, c)
            bx, by = center(r2, c2)
            cv.create_line(ax, ay, bx, by, fill="#e03131", width=3, dash=(6, 4))
        if step["cell"] and step["tone"]:
            r, c = step["cell"]
            col = TONES[step["tone"]]
            cv.create_rectangle(x0 + c * cs + 2, y0 + r * cs + 2,
                                x0 + (c + 1) * cs - 2, y0 + (r + 1) * cs - 2,
                                outline=col, width=4)

    def _render(self):
        if not self.steps:
            return
        step = self.steps[self.idx]
        self._draw_board()
        for i, lab in enumerate(self.algo_labels):
            if i in step["hl"]:
                lab.config(bg=HL_BG, fg=HL_FG)
            else:
                lab.config(bg=self.root.cget("bg"), fg="black")
        self.why.config(text=f"Lines {step['hl']}: {step['why']}" if step["hl"] else step["why"])
        self.stats.config(
            text=(f"steps_tried   : {step['tried']}\n"
                  f"skipped       : {step['skipped']}\n"
                  f"solutions     : {step['sols']}"))
        tail = " (truncated: use small N)" if self.truncated else ""
        self.status.config(
            text=f"step {self.idx}/{len(self.steps) - 1} | {step['label']} | "
                 f"solutions so far: {step['sols']}{tail}")

    # ----- controls -----
    def on_continue(self):
        if self.idx >= len(self.steps) - 1:
            self.idx = 0  # replay from start
        self.playing = True
        self._tick()

    def _tick(self):
        if not self.playing:
            return
        if self.idx >= len(self.steps) - 1:
            self.playing = False
            return
        self.idx += 1
        self._render()
        self.root.after(int(self.delay_var.get()), self._tick)

    def on_pause(self):
        self.playing = False

    def on_next(self):
        self.on_pause()
        if self.idx < len(self.steps) - 1:
            self.idx += 1
            self._render()

    def on_undo(self):
        self.on_pause()
        if self.idx > 0:
            self.idx -= 1
            self._render()

    def on_restart(self):
        self.on_pause()
        self.idx = 0
        self._render()

    def on_end(self):
        self.on_pause()
        self.idx = len(self.steps) - 1
        self._render()

    def on_solution(self):
        """Jump forward to the next solution layout; wraps to the first."""
        self.on_pause()
        if not self.steps:
            return
        cur = self.steps[self.idx].get("sols", 0)
        nxt = None
        for j in range(self.idx + 1, len(self.steps)):
            if self.steps[j].get("sols", 0) > cur:
                nxt = j
                break
        if nxt is None:
            for j, s in enumerate(self.steps):
                if s.get("sols", 0) > 0:
                    nxt = j
                    break
            if nxt is None:
                messagebox.showinfo("Solutions", "No solutions in this trace.")
                return
        if nxt == self.idx:
            messagebox.showinfo("Solutions", "Only one solution in this trace — already showing it.")
            return
        self.idx = nxt
        self._render()


def main():
    root = tk.Tk()
    NQueensGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
