"""Theory N-Queens visualizer (the screen part of the theory half).

Run it with:  python3 visual_gui.py

What you see
------------
Left side:  the chessboard (canvas). Blue Q = a queen the search placed,
            orange F = a fixed queen, pink square = attacked.
Right side: the algorithm written as short pseudo-code lines. The line
            that is running right now is highlighted yellow, and a
            "Board effect" sentence explains what that line just did.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next finished
board). Keyboard: Right arrow = Next, Left arrow = Undo, Space = play/pause.

How the code is organised
-------------------------
solver.py     does the searching and counting (no screen code at all).
This file     only plays back steps. build_steps() runs the search ONCE,
              records every event as a step dict, and returns the list.
              The buttons then just move an index (self.idx) through
              that list and redraw. That is why Undo is easy: showing
              an earlier step is just drawing step idx-1.
"""

import tkinter as tk
from tkinter import ttk, messagebox

from solver import NQueensSolver


# Pseudo-code shown on the right. These lines deliberately look like the
# real solver code, but with plain words instead of technical details.
# IMPORTANT: do not reorder them. Each step stores which line numbers
# ("hl" = highlight) to light up, and the GUI highlights exactly those.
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

# Colours.
HL_BG, HL_FG = "#ffe066", "#000000"          # yellow highlight for running line
FLOOR_A, FLOOR_B = "#f1f3f5", "#dee2e6"      # the two checkerboard square colours
BEAM_A, BEAM_B = "#ffe3e3", "#ffc9c9"        # pink for attacked squares
Q_COL, F_COL = "#228be6", "#f76707"          # blue queen, orange fixed queen
# Outline colour per step tone: green = placed/kept, red = skipped/bad,
# orange = taken away (undo), purple = finished solution.
TONES = {"ok": "#2f9e44", "bad": "#e03131", "undo": "#f08c00", "sol": "#7048e8"}


def parse_fixed(text, n):
    """Parse GUI text like '1:1, 2:3' into {row: column} for the solver.

    People type 1-based numbers (row:col, starting at 1), but the solver
    uses 0-based numbers, so we subtract 1 from each number.
    Example: '1:2' -> {0: 1} (first row, second column).
    """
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
        row_text, column_text = part.split(":", 1)
        row = int(row_text.strip()) - 1
        column = int(column_text.strip()) - 1
        if not (0 <= row < n and 0 <= column < n):
            raise ValueError(f"fixed ({row + 1}:{column + 1}) out of 1..{n} for N={n}")
        if row in fixed:
            raise ValueError(f"two fixed queens in row {row + 1}; only one per row")
        fixed[row] = column
    return fixed


def find_attacker(board, r, c):
    """First queen that attacks square (r, c), or None if the square is safe.

    Returns (attacker_row, attacker_column, "column" or "diagonal").
    The queen in the same row is ignored: the search guarantees one
    queen per row, so (r, c) can never clash with its own row.
    """
    for attacker_row, attacker_column in enumerate(board):
        if attacker_row == r or attacker_column < 0:
            continue
        if attacker_column == c:
            return (attacker_row, attacker_column, "column")
        if abs(r - attacker_row) == abs(c - attacker_column):
            return (attacker_row, attacker_column, "diagonal")
    return None


def build_steps(n, fixed, show_skips=True, cap=30000):
    """Run the search once and record every event as one step.

    Returns (steps, truncated).

    Each step is a dict the GUI can draw without knowing anything about
    the search:
      label, why   short title + plain-English explanation
      hl           ALGO_LINES indexes to highlight yellow
      board        snapshot of the board at that moment (board[row]=col)
      cell         square the step is about (or None)
      tone         "ok"/"bad"/"undo"/"sol" outline colour (or None)
      link         (r, c, attacker_r, attacker_c) for the red clash line
      tried        steps_tried counter at that moment
      skipped      skipped-squares counter at that moment
      sols         solutions found so far
      solutions    same value as sols (kept for compatibility)
    steps[0] is always the starting board. `cap` stops recording after
    that many steps so huge boards cannot freeze the window.
    """
    solver = NQueensSolver(n, fixed)

    # Special case: the fixed queens attack each other. No search runs;
    # the tape is just "start" plus one red explanation step.
    if solver._fixed_conflict():
        board = [-1] * n
        for row, column in fixed.items():
            board[row] = column

        # Find one attacking pair, so the GUI can draw the red link line.
        clash_link = None
        fixed_rows = sorted(fixed)
        for first in range(len(fixed_rows)):
            for second in range(first + 1, len(fixed_rows)):
                row1, col1 = fixed_rows[first], fixed[fixed_rows[first]]
                row2, col2 = fixed_rows[second], fixed[fixed_rows[second]]
                if col1 == col2 or abs(row1 - row2) == abs(col1 - col2):
                    clash_link = (row1, col1, row2, col2)
                    break
            if clash_link:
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
            "cell": (clash_link[0], clash_link[1]) if clash_link else None,
            "tone": "bad", "link": clash_link,
            "tried": 0, "skipped": 0, "sols": 0, "solutions": 0,
        })
        return steps, False

    # Normal case: record the whole search as a tape of steps.
    board = [-1] * n
    for row, column in fixed.items():
        board[row] = column

    steps = []
    steps_tried = 0     # how many rows the search has entered
    squares_skipped = 0  # how many attacked squares it has skipped
    solutions_found = 0

    def add(label, why, hl, cell=None, tone=None, link=None, b=None):
        """Append one step, freezing current board + counters into it."""
        nonlocal steps_tried, squares_skipped, solutions_found
        if b is None:
            board_snapshot = list(board)
        else:
            board_snapshot = list(b)
        steps.append({
            "label": label,
            "why": why,
            "hl": hl,
            "board": board_snapshot,
            "cell": cell,
            "tone": tone,
            "link": link,
            "tried": steps_tried,
            "skipped": squares_skipped,
            "sols": solutions_found,
            "solutions": solutions_found,
        })

    add("start: empty board, enter row 1",
        "Nothing placed yet. solve_row(row 1) starts, steps_tried += 1. "
        "Blue Q = queen, orange F = fixed queen; pink = attacked.",
        [0, 1])

    truncated = False

    def go(row):
        """Search from `row` downwards, recording steps along the way.

        Returns True only as a "tape is full, stop recording" signal.
        """
        nonlocal steps_tried, squares_skipped, solutions_found
        steps_tried += 1
        if len(steps) >= cap:
            return True

        # Past the last row: this board is a complete solution. Save a
        # snapshot, then return so the caller tries the next column.
        if row == n:
            solutions_found += 1
            add(f"solution #{solutions_found} found",
                "'past the last row' is true: every row has one safe queen, "
                "so save this board, then unwind and keep searching.",
                [2, 3], tone="sol", b=board.copy())
            return len(steps) >= cap

        # Fixed row: the queen stays; just record it and go deeper.
        if row in fixed:
            column = fixed[row]
            add(f"fixed row {row + 1}: keep F at col {column + 1}",
                "'fixed queen' line hits: F stays, nothing new blocked, "
                f"solve row {row + 2} next.",
                [4], cell=(row, column), tone="ok")
            return go(row + 1)

        # Try every column in this row, left to right.
        for column in range(n):
            attacker = find_attacker(board, row, column)
            if attacker:
                # Attacked square: count it, optionally record a red
                # "skip" step with a link to the attacking queen.
                squares_skipped += 1
                if show_skips:
                    attacker_row, attacker_column, kind = attacker
                    if kind == "column":
                        attack_text = "same column"
                    else:
                        attack_text = "diagonal"
                    add(f"skip row {row + 1} col {column + 1}: attacked ({kind})",
                        f"A queen here would be attacked by row {attacker_row + 1}/col {attacker_column + 1} "
                        f"({attack_text}). "
                        "The red line shows the clash -> try the next column.",
                        [5, 6], cell=(row, column), tone="bad",
                        link=(row, column, attacker_row, attacker_column))
                    if len(steps) >= cap:
                        return True
                continue

            # Safe square: place the queen, search the next row, undo.
            board[row] = column
            add(f"place queen row {row + 1} col {column + 1}",
                f"Column {column + 1} is safe: 'put queen here' draws Q and its column "
                f"and diagonals turn pink; then 'solve next row' goes to row {row + 2}.",
                [5, 7, 8], cell=(row, column), tone="ok")
            if len(steps) >= cap:
                return True

            stop = go(row + 1)

            board[row] = -1
            add(f"backtrack: remove row {row + 1}",
                "Nothing below worked (or all of it was explored), so 'take queen "
                "away' erases this Q and unblocks its column; "
                "the loop tries the next column.",
                [9], cell=(row, column), tone="undo")
            if stop or len(steps) >= cap:
                return True
        return False

    go(0)
    if len(steps) >= cap:
        truncated = True
    return steps, truncated


class NQueensGUI:
    """The window. Tkinter basics used here:

    root     the main window (created in main() below)
    Frame    a plain container box used for layout
    Label    static text
    Button   a clickable button; `command=` is called when clicked
    Canvas   a drawing area; we draw squares/ovals/lines on it
    Var()    StringVar/IntVar/BooleanVar hold what the user typed/picked,
             so the code can read the current widget values with .get()
    after()  "run this function again after X milliseconds" - used to play
    bind()   "when this key is pressed, run that function"
    """

    def __init__(self, root):
        self.root = root
        root.title("N-Queens — Backtracking Visualizer")
        root.geometry("1120x720")
        root.minsize(900, 600)

        # Playback state: which step we are showing, and whether the
        # auto-play timer is running.
        self.playing = False
        self.steps = []
        self.idx = 0
        self.truncated = False
        self.n = 4
        self.fixed = {}
        self.algo_labels = []

        # ---- Top controls, row 1: board size N and fixed queens ----
        top = ttk.Frame(root, padding=(8, 8, 8, 0))
        top.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(top, text="N (rows = cols):").pack(side="left")
        self.n_var = tk.IntVar(value=4)
        ttk.Spinbox(top, from_=1, to=8, width=3,
                    textvariable=self.n_var).pack(side="left", padx=4)
        ttk.Label(top, text="fixed (row:col)").pack(side="left", padx=(8, 2))
        self.fixed_var = tk.StringVar(value="")
        ttk.Entry(top, width=12, textvariable=self.fixed_var).pack(side="left")
        ttk.Button(top, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls, row 2: what to show + playback speed ----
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

        # ---- Middle: board on the left, algorithm panel on the right ----
        mid = ttk.Frame(root, padding=8)
        mid.pack(fill="both", expand=True)
        mid.columnconfigure(0, weight=3, uniform="half")
        mid.columnconfigure(1, weight=2, uniform="half")
        mid.rowconfigure(0, weight=1)

        left = ttk.Frame(mid)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.canvas = tk.Canvas(left, highlightthickness=0, bg=root.cget("bg"))
        self.canvas.pack(fill="both", expand=True)
        # Redraw whenever the window is resized.
        self.canvas.bind("<Configure>", lambda event: self._render())
        self._build_legend(left)

        algo_box = ttk.LabelFrame(mid, text="Algorithm (live)", padding=8)
        algo_box.grid(row=0, column=1, sticky="nsew")
        # One Label per pseudo-code line, so we can highlight them later.
        for line_index, line_text in enumerate(ALGO_LINES):
            label = tk.Label(algo_box, text=f"{line_index}: {line_text}", anchor="w",
                             justify="left", font=("TkFixedFont", 10),
                             padx=6, pady=2)
            label.pack(fill="x")
            self.algo_labels.append(label)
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

        # One status line under everything: "step 3/78 | place queen ...".
        self.status = ttk.Label(root, text="", padding=4)
        self.status.pack()

        # ---- Bottom transport buttons (same in both GUIs) ----
        bar = ttk.Frame(root, padding=(8, 2, 8, 10))
        bar.pack()
        buttons = (
            ("Continue", self.on_continue),
            ("Pause", self.on_pause),
            ("Next", self.on_next),
            ("Undo", self.on_undo),
            ("Restart", self.on_restart),
            ("Skip to result", self.on_end),
            ("Another solution", self.on_solution),
        )
        for button_text, button_command in buttons:
            ttk.Button(bar, text=button_text, command=button_command).pack(side="left", padx=4)

        # Keyboard shortcuts. A lambda here just means "small anonymous
        # function that ignores the key event and calls our method".
        root.bind("<Right>", lambda event: self.on_next())
        root.bind("<Left>", lambda event: self.on_undo())
        root.bind("<space>", lambda event: self.on_pause() if self.playing else self.on_continue())

        self.reload()

    def _build_legend(self, parent):
        """Small colour key under the board: blue=queen, orange=fixed, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        items = [(Q_COL, "queen"), (F_COL, "fixed queen"),
                 (BEAM_B, "attacked"), (FLOOR_B, "free")]
        for colour, text in items:
            tk.Label(legend, bg=colour, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(legend, text=text).pack(side="left", padx=(0, 10))
        ttk.Label(parent, text="rows = one queen each, columns = positions",
                  foreground="#495057").pack(anchor="w")

    # ----- loading a new problem -----
    def reload(self):
        """Read N + fixed queens from the widgets and rebuild the step tape."""
        self.on_pause()
        try:
            n = int(self.n_var.get())
            fixed = parse_fixed(self.fixed_var.get(), n)
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return
        # The window is not meant for huge boards (see experiment.py).
        if n > 8:
            messagebox.showwarning("Big N", "GUI is capped at N<=8; use experiment.py for N=9..10.")
            return
        self.n, self.fixed = n, fixed
        self.steps, self.truncated = build_steps(n, fixed, self.skips_var.get())
        self.idx = 0
        self._render()

    # ----- drawing the chessboard on the canvas -----
    def _draw_board(self):
        """Draw the current step's board: squares, queens, clash line, outline."""
        step = self.steps[self.idx]
        board = step["board"]
        n = self.n
        canvas = self.canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        window_width = max(canvas.winfo_width(), 60)
        window_height = max(canvas.winfo_height(), 60)
        margin = 24
        cell_size = max(14, min(window_width - margin, window_height - margin) // n)
        # Top-left corner of the board, centred inside the canvas.
        origin_x = margin + max(0, (window_width - margin - cell_size * n) // 2)
        origin_y = margin + max(0, (window_height - margin - cell_size * n) // 2)
        small_font = max(7, cell_size // 6)
        big_font = max(10, cell_size // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(n):
            canvas.create_text(origin_x + column * cell_size + cell_size // 2,
                               origin_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font + 2, "bold"), fill="#495057")
        for row in range(n):
            canvas.create_text(origin_x - 12, origin_y + row * cell_size + cell_size // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font + 2, "bold"), fill="#495057")

        show_attacks = self.attacks_var.get()
        for row in range(n):
            for column in range(n):
                x1 = origin_x + column * cell_size
                y1 = origin_y + row * cell_size
                x2 = x1 + cell_size
                y2 = y1 + cell_size

                has_queen = board[row] == column
                is_even_square = (row + column) % 2 == 0
                if is_even_square:
                    fill_colour = FLOOR_A
                else:
                    fill_colour = FLOOR_B
                # Pink tint for squares a queen on the board attacks.
                if show_attacks and not has_queen and find_attacker(board, row, column):
                    if is_even_square:
                        fill_colour = BEAM_A
                    else:
                        fill_colour = BEAM_B
                canvas.create_rectangle(x1, y1, x2, y2, fill=fill_colour, outline="#868e96")

                if has_queen:
                    is_fixed = self.fixed.get(row) == column
                    centre_x = (x1 + x2) / 2
                    centre_y = (y1 + y2) / 2
                    radius = cell_size * 0.30
                    if is_fixed:
                        queen_colour = F_COL
                        queen_text = "F"
                    else:
                        queen_colour = Q_COL
                        queen_text = "Q"
                    canvas.create_oval(centre_x - radius, centre_y - radius,
                                       centre_x + radius, centre_y + radius,
                                       fill=queen_colour, outline="white", width=2)
                    canvas.create_text(centre_x, centre_y, text=queen_text,
                                       fill="white", font=("Helvetica", big_font, "bold"))

        def centre(row, column):
            """Pixel coordinates of the middle of square (row, column)."""
            return (origin_x + column * cell_size + cell_size / 2,
                    origin_y + row * cell_size + cell_size / 2)

        # Red dashed line between a skipped square and its attacker.
        if step["link"]:
            row, column, attacker_row, attacker_column = step["link"]
            start_x, start_y = centre(row, column)
            end_x, end_y = centre(attacker_row, attacker_column)
            canvas.create_line(start_x, start_y, end_x, end_y,
                               fill="#e03131", width=3, dash=(6, 4))

        # Coloured outline around the square this step is about.
        if step["cell"] and step["tone"]:
            row, column = step["cell"]
            outline_colour = TONES[step["tone"]]
            canvas.create_rectangle(origin_x + column * cell_size + 2,
                                    origin_y + row * cell_size + 2,
                                    origin_x + (column + 1) * cell_size - 2,
                                    origin_y + (row + 1) * cell_size - 2,
                                    outline=outline_colour, width=4)

    def _render(self):
        """Redraw everything for the current step (board + panel + status)."""
        if not self.steps:
            return
        step = self.steps[self.idx]
        self._draw_board()

        # Highlight the pseudo-code line(s) this step belongs to.
        for line_index, label in enumerate(self.algo_labels):
            if line_index in step["hl"]:
                label.config(bg=HL_BG, fg=HL_FG)
            else:
                label.config(bg=self.root.cget("bg"), fg="black")

        if step["hl"]:
            why_text = f"Lines {step['hl']}: {step['why']}"
        else:
            why_text = step["why"]
        self.why.config(text=why_text)

        self.stats.config(
            text=(f"steps_tried   : {step['tried']}\n"
                  f"skipped       : {step['skipped']}\n"
                  f"solutions     : {step['sols']}"))

        if self.truncated:
            tail = " (truncated: use small N)"
        else:
            tail = ""
        self.status.config(
            text=f"step {self.idx}/{len(self.steps) - 1} | {step['label']} | "
                 f"solutions so far: {step['sols']}{tail}")

    # ----- transport buttons -----
    # Every button only moves self.idx (or starts/stops the timer) and
    # calls _render(). That is the whole playback system.
    def on_continue(self):
        """Play automatically. If we are at the end, replay from the start."""
        if self.idx >= len(self.steps) - 1:
            self.idx = 0
        self.playing = True
        self._tick()

    def _tick(self):
        """One auto-play beat: advance one step, redraw, schedule the next."""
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
        """Jump to the next step where a new solution was found.

        Every step remembers how many solutions existed at that moment
        ("sols"). So the next solution is simply the next step whose
        sols value is higher than the current one. Past the last
        solution we wrap around to the first one.
        """
        self.on_pause()
        if not self.steps:
            return
        current_solutions = self.steps[self.idx].get("sols", 0)

        # Look forward for the next step with more solutions.
        next_step_index = None
        for step_index in range(self.idx + 1, len(self.steps)):
            if self.steps[step_index].get("sols", 0) > current_solutions:
                next_step_index = step_index
                break

        # None ahead: wrap around to the first solution in the tape.
        if next_step_index is None:
            for step_index, step in enumerate(self.steps):
                if step.get("sols", 0) > 0:
                    next_step_index = step_index
                    break
            if next_step_index is None:
                messagebox.showinfo("Solutions", "No solutions in this trace.")
                return

        if next_step_index == self.idx:
            messagebox.showinfo("Solutions", "Only one solution in this trace — already showing it.")
            return

        self.idx = next_step_index
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    root = tk.Tk()
    NQueensGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
