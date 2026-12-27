"""Theory N-Queens visualizer (the screen part of the theory half).

Run it with:  python3 visual_gui.py

What you see
------------
Left side:  the chessboard (canvas). Blue Q = a queen the search placed,
            orange F = a fixed queen, pink square = attacked.
Right side: sticky stacking cards. The responsible function fills one
            large card showing its whole (curated) real code, with the exact
            executing line highlighted yellow and a pill naming the active
            call. Ancestor call frames peek out above the card as strips
            (deep recursion compresses into a counted strip), a just-returned
            related function peeks out as a "↩ returned" snippet strip, and
            functions absent from the call path sit in a chip header row.
            Click a strip/chip (or press F / Shift+F) to front a function
            for inspection; Esc returns to the live step.
Variables:  a live watch block directly below the active card freezes each
            variable's current value at the highlighted line (— = not
            assigned yet in this frame); values changed by the current
            step are highlighted.
Below it:   a "function > line: code — why" sentence explains what that
            line just did to the board.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next finished
board). Keyboard: Right arrow = Next, Left arrow = Undo, Space = play/pause.
F / Shift+F = front the next/previous function card for inspection
(also click a peek strip or chip); Esc = back to the live step.

How the code is organised
-------------------------
solver.py     does the searching and counting (no screen code at all).
This file     only plays back steps. make_steps() runs the search ONCE,
              records every event as a step dict, and returns the list.
              The buttons then just move an index (self.step_i) through
              that list and redraw. That is why Undo is easy: showing
              an earlier step is just drawing step step_i - 1.
"""

import textwrap
import tkinter as tk
from tkinter import ttk, messagebox

from solver import Solver


# The six functions that actually produce the steps, shown as stacking
# cards/chips on the
# right. These are NOT all of solver.py: solve/trace/board_text
# never run in this GUI (make_steps/search_row below do the searching here).
# Lines are real code copied from the functions named in each title
# (read_fixed and who_attacks from this file, __init__ and
# fixed_clash from solver.py, make_steps and search_row from
# this file). Only the lines that matter for the search are shown, long
# lines are wrapped onto a continuation row, and the indent is compressed
# to 2 spaces per level so the code fits the boxes. Lines are locally
# numbered from 1 inside each box. Each step records which
# function was responsible ("func"), which lines to highlight ("lines",
# as (func, local_number) pairs), the call stack ("stack"), the active
# call arrow ("arrow") and the recursion depth ("depth").
# Each step also freezes the variables in scope at that line into
# "vals" (n / fixed always; row / column /
# attacker only inside a search frame), so the GUI can watch live values.
CODE = {
    "read_fixed": {
        "title": "read_fixed(text, n)",
        "code_lines": [
            "text = (text or \"\").strip()",
            "if not text:",
            "  return {}",
            "fixed = {}",
            "for entry in text.split(\",\"):",
            "  entry = entry.strip()",
            "  r_txt,",
            "  c_txt =",
            "    entry.split(\":\", 1)",
            "  row = int(r_txt.strip())",
            "    - 1",
            "  col = int(c_txt.strip())",
            "    - 1",
            "  fixed[row] = col",
            "return fixed",
        ],
    },
    "__init__": {
        "title": "Solver(n, fixed)",
        "code_lines": [
            "if n < 1:",
            "  raise ValueError(\"N must be >= 1\")",
            "self.n = n",
            "self.fixed = {}",
            "for row, col in",
            "  pairs:",
            "  if not (0 <= row < n",
            "    and 0 <= col < n):",
            "  self.fixed[row] =",
            "    col",
            "self.nodes = 0",
            "self.solutions = []",
        ],
    },
    "fixed_clash": {
        "title": "fixed_clash()",
        "code_lines": [
            "for row, column in",
            "  self.fixed.items():",
            "  if (column in cols",
            "    or (row - column) in diag_down",
            "    or (row + column) in diag_up):",
            "    return True",
            "  cols.add(column)",
            "  diag_down.add(row - column)",
            "  diag_up.add(row + column)",
            "return False",
        ],
    },
    "make_steps": {
        "title": "make_steps(n, fixed)",
        "code_lines": [
            "solver = Solver(n,",
            "  fixed)",
            "if solver.fixed_clash():",
            "board = [-1] * n",
            "for row, column in fixed.items():",
            "  board[row] = column",
            "search_row(0)",
        ],
    },
    "search_row": {
        "title": "search_row(row)",
        "code_lines": [
            "if row == n:",
            "if row in fixed:",
            "  column = fixed[row]",
            "  return search_row(row + 1)",
            "for column in range(n):",
            "  attacker = who_attacks(board, row, column)",
            "  if attacker:",
            "    continue",
            "  board[row] = column",
            "  full = search_row(row + 1)",
            "  board[row] = -1",
        ],
    },
    "who_attacks": {
        "title": "who_attacks(board, row, column)",
        "code_lines": [
            "for a_row, a_col in",
            "  enumerate(board):",
            "  if a_row == row or",
            "    a_col < 0:",
            "    continue",
            "  if a_col == column:",
            "    return (a_row, a_col,",
            "      \"column\")",
            "  if abs(row - a_row) ==",
            "      abs(column - a_col):",
            "    return (a_row, a_col,",
            "      \"diagonal\")",
            "return None",
        ],
    },
}

# Short display name used in the explanation prefix, e.g. "search_row() > 6 - ...".
FUNC_NAMES = {
    "read_fixed": "read_fixed()",
    "__init__": "Solver.__init__()",
    "fixed_clash": "fixed_clash()",
    "make_steps": "make_steps()",
    "search_row": "search_row()",
    "who_attacks": "who_attacks()",
}

# These run only while loading a problem (before the tape exists), so
# during playback they stay dimmed/tagged instead of pretending to run.
# Exception: fixed_clash owns the "fixed queens clash" step.
SETUP_ONLY = {"read_fixed", "__init__", "fixed_clash"}

# Stable function order for the absent-function chip rail and for
# keyboard manual-inspection cycling (values are the old grid positions).
FUNC_ORDER = {
    "read_fixed": (0, 0),
    "make_steps": (0, 1),
    "fixed_clash": (0, 2),
    "__init__": (1, 0),
    "search_row": (1, 1),
    "who_attacks": (1, 2),
}

# Colours.
HL_COLOUR, HL_TEXT = "#ffe066", "#000000"          # yellow highlight for running line
LIGHT_SQ, DARK_SQ = "#f1f3f5", "#dee2e6"      # the two checkerboard square colours
ATK_LIGHT, ATK_DARK = "#ffe3e3", "#ffc9c9"        # pink for attacked squares
QUEEN_COL, FIXED_COL = "#228be6", "#f76707"          # blue queen, orange fixed queen
# Outline colour per step tone: green = placed/kept, red = skipped/bad,
# orange = taken away (undo), purple = finished solution.
TONE_COLOURS = {"valid": "#2f9e44", "blocked": "#e03131", "undo": "#f08c00", "solution": "#7048e8"}
# Function-panel colours. Tkinter Canvas has no blur, so "glow" is a
# thick pale outer outline plus a solid inner one (see _draw_code).
DIM_COL = "#64748b"            # slate: call-stack ancestors / secondary lines
IDLE_COL = "#ced4da"       # light grey outline for idle boxes
SETUP_FILL = "#f1f3f5"     # dim fill for Load-only setup boxes
ARROW_COL = "#adb5bd"           # faint static arrows
ACTIVE_ARROW_COL = "#228be6"    # active arrow when the step has no tone

# Variable watch panel: one row per tracked value, laid out in two blocks
# (even rows left, odd rows right). Each row's text comes from the step's
# frozen "vals" (plus the step's board/counters) via
# _watch_text(); a row whose text differs from the previous
# step's is highlighted, so the audience sees exactly what this step changed.
WATCH_ROWS = [
    ("n_fixed", "N / fixed"),
    ("board", "board[row]"),
    ("row", "row"),
    ("column", "column"),
    ("attacker", "attacker"),
    ("pair", "pair"),
    ("rows_in", "rows entered"),
    ("skipped", "skipped"),
    ("solutions", "solutions"),
]
WATCH_CHANGED = "#fff3bf"   # pale yellow: value changed by this step

# Sticky stacking-card panel geometry. The active card rectangle is fixed;
# at most four peek strips (including a returned-related strip) fit above it.
MAX_PEEKS = 4
PEEK_H = 24
SNIPPET_LH = 15
FONT_MIN = 12
FONT_MAX = 16
ANIM_MS = 30
ANIM_STEPS = 8


def read_fixed(text, n):
    """Parse GUI text like '1:1, 2:3' into {row: column} for the solver.

    People type 1-based numbers (row:col, starting at 1), but the solver
    uses 0-based numbers, so we subtract 1 from each number.
    Example: '1:2' -> {0: 1} (first row, second column).
    """
    text = (text or "").strip()
    if not text:
        return {}

    fixed = {}
    for entry in text.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if ":" not in entry:
            raise ValueError(f"bad fixed entry '{entry}', use row:col in 1..{n}")
        r_txt, c_txt = entry.split(":", 1)
        row = int(r_txt.strip()) - 1
        col = int(c_txt.strip()) - 1
        if not (0 <= row < n and 0 <= col < n):
            raise ValueError(f"fixed ({row + 1}:{col + 1}) out of 1..{n} for N={n}")
        if row in fixed:
            raise ValueError(f"two fixed queens in row {row + 1}; only one per row")
        fixed[row] = col
    return fixed


def who_attacks(board, row, column):
    """First queen that attacks square (row, column), or None if it is safe.

    Returns (a_row, a_col, "column" or "diagonal").
    The queen in the same row is ignored: the search guarantees one
    queen per row, so (row, column) can never clash with its own row.
    """
    for a_row, a_col in enumerate(board):
        if a_row == row or a_col < 0:
            continue
        if a_col == column:
            return (a_row, a_col, "column")
        if abs(row - a_row) == abs(column - a_col):
            return (a_row, a_col, "diagonal")
    return None


def make_steps(n, fixed, show_skips=True, max_steps=30000):
    """Run the search once and record every event as one step.

    Returns (steps, cut).

    Each step is a dict the GUI can draw without knowing anything about
    the search:
      label, why   short title + plain-English explanation
      func           function responsible for this step (box that glows)
      lines        [(func, local_line), ...] code lines to highlight
      stack        call stack main_window->active; stack[-1] == func (dim glow)
      arrow         (sender, receiver, arg_label) active arrow, or None
      depth        live search_row() frames incl. current, or None when search_row not active
      board        snapshot of the board at that moment (board[row]=col)
      cell         square the step is about (or None)
      tone         "valid"/"blocked"/"undo"/"solution" outline colour (or None)
      link         (r, c, attacker_r, attacker_c) for the red clash line
      rows_in / skipped / solutions
                          counters at that moment
      vals     variables in scope at the highlighted line (a copy):
                          n + fixed always, plus row /
                          column / attacker inside a search frame, and
                          pair on the fixed-clash step
    steps[0] is always the starting board. `max_steps` stops recording after
    that many steps so huge boards cannot freeze the window.
    """
    solver = Solver(n, fixed)

    # Special case: the fixed queens attack each other. No search runs;
    # the tape is just "start" plus one red explanation step.
    if solver.fixed_clash():
        board = [-1] * n
        for row, column in fixed.items():
            board[row] = column

        # Find one attacking pair, so the GUI can draw the red link line.
        pair = None
        fixed_rows = sorted(fixed)
        for i in range(len(fixed_rows)):
            for j in range(i + 1, len(fixed_rows)):
                r1, c1 = fixed_rows[i], fixed[fixed_rows[i]]
                r2, c2 = fixed_rows[j], fixed[fixed_rows[j]]
                if c1 == c2 or abs(r1 - r2) == abs(c1 - c2):
                    pair = (r1, c1, r2, c2)
                    break
            if pair:
                break

        steps = [{
            "label": "start: empty board, enter row 1",
            "why": "Nothing placed yet. search_row(row 1) starts, rows_in += 1. "
                   "Blue Q = queen, orange F = fixed queen.",
            "func": "make_steps",
            "lines": [("make_steps", 1), ("make_steps", 2), ("make_steps", 3)],
            "stack": ["make_steps"], "arrow": None, "depth": None,
            "snap": board,
            "cell": None, "tone": None, "link": None,
            "rows_in": 0, "skipped": 0, "solutions": 0,
            "vals": {"n": n, "fixed": dict(fixed)},
        }]
        steps.append({
            "label": "fixed queens attack each other -> 0 solutions",
            "why": "Pre-check fails: two F share a column/diagonal "
                   "(the same attack idea search_row() checks). Board frozen, search never starts.",
            "func": "fixed_clash",
            "lines": [("fixed_clash", 3), ("fixed_clash", 4), ("fixed_clash", 5), ("fixed_clash", 6)],
            "stack": ["make_steps", "fixed_clash"],
            "arrow": ("make_steps", "fixed_clash", "()"), "depth": None,
            "snap": board,
            "cell": (pair[0], pair[1]) if pair else None,
            "tone": "blocked", "link": pair,
            "rows_in": 0, "skipped": 0, "solutions": 0,
            "vals": {"n": n, "fixed": dict(fixed),
                                "pair": pair},
        })
        return steps, False

    # Normal case: record the whole search as a tape of steps.
    board = [-1] * n
    for row, column in fixed.items():
        board[row] = column

    steps = []
    rows_in = 0     # how many rows the search has entered
    skipped = 0  # how many attacked squares it has skipped
    sol_count = 0

    def add_step(label, why, func, lines, stack, arrow=None, depth=None,
            cell=None, tone=None, link=None, board_snap=None, vals=None):
        """Append one step, freezing board + counters + call state into it.

        func/lines/stack/arrow/depth describe the call situation at this
        event, so the GUI can glow the right box, highlight the right
        code line(s), light the active arrow, and show depth -
        all recorded now, so Undo just redraws an earlier step.
        Invariant: stack[-1] == func ("lines" may also name a secondary
        function whose line is highlighted, e.g. who_attacks just
        returned None on a "place" step).
        """
        nonlocal rows_in, skipped, sol_count
        if board_snap is None:
            snap = list(board)
        else:
            snap = list(board_snap)
        # Freeze the variables in scope at this line for the watch panel.
        # n / fixed always exist in make_steps();
        # row / column / attacker are added by the caller only when the
        # search frame actually holds them (missing key = "not assigned").
        out = {"n": n, "fixed": dict(fixed)}
        if vals:
            out.update(vals)
        steps.append({
            "label": label,
            "why": why,
            "func": func,
            "lines": lines,
            "stack": stack,
            "arrow": arrow,
            "depth": depth,
            "snap": snap,
            "cell": cell,
            "tone": tone,
            "link": link,
            "rows_in": rows_in,
            "skipped": skipped,
            "solutions": sol_count,
            "vals": out,
        })

    add_step("start: empty board, enter row 1",
        "Nothing placed yet. search_row(row 1) starts, rows_in += 1. "
        "Blue Q = queen, orange F = fixed queen; pink = attacked.",
        "make_steps", [("make_steps", 1), ("make_steps", 2), ("make_steps", 7)],
        ["make_steps"], arrow=("make_steps", "search_row", "row=0"),
        vals={"row": 0})

    cut = False

    def search_row(row):
        """Search from `row` downwards, recording steps along the way.

        Returns True only as a "tape is full, stop recording" signal.
        """
        nonlocal rows_in, skipped, sol_count
        rows_in += 1
        if len(steps) >= max_steps:
            return True

        # Past the last row: this board is a complete solution. Save a
        # snapshot, then return so the caller tries the next column.
        if row == n:
            sol_count += 1
            add_step(f"solution #{sol_count} found",
                "'past the last row' is true: every row has one safe queen, "
                "so save this board, then unwind and keep searching.",
                "search_row", [("search_row", 1)], ["make_steps", "search_row"],
                depth=row + 1, tone="solution", board_snap=board.copy(),
                vals={"row": row})
            return len(steps) >= max_steps

        # Fixed row: the queen stays; just record it and go deeper.
        if row in fixed:
            column = fixed[row]
            add_step(f"fixed row {row + 1}: keep F at col {column + 1}",
                "'fixed queen' line hits: F stays, nothing new blocked, "
                f"search_row(row {row + 2}) next.",
                "search_row", [("search_row", 2), ("search_row", 3), ("search_row", 4)], ["make_steps", "search_row"],
                arrow=("search_row", "search_row", "row+1"), depth=row + 1,
                cell=(row, column), tone="valid",
                vals={"row": row, "column": column})
            return search_row(row + 1)

        # Try every column in this row, left to right.
        for column in range(n):
            attacker = who_attacks(board, row, column)
            if attacker:
                # Attacked square: count it, optionally record a red
                # "skip" step with a link to the attacking queen.
                skipped += 1
                if show_skips:
                    a_row, a_col, kind = attacker
                    if kind == "column":
                        txt = "same column"
                        who_lines = [("who_attacks", 6), ("who_attacks", 7), ("who_attacks", 8)]
                    else:
                        txt = "diagonal"
                        who_lines = [("who_attacks", 9), ("who_attacks", 10), ("who_attacks", 11), ("who_attacks", 12)]
                    add_step(f"skip row {row + 1} col {column + 1}: attacked ({kind})",
                        f"A queen here would be attacked by row {a_row + 1}/col {a_col + 1} "
                        f"({txt}). "
                        "The red line shows the clash -> try the next column.",
                        "who_attacks",
                        [("search_row", 6), *who_lines,
                         ("search_row", 7), ("search_row", 8)],
                        ["make_steps", "search_row", "who_attacks"],
                        arrow=("search_row", "who_attacks", "board, row, col"),
                        depth=row + 1, cell=(row, column), tone="blocked",
                        link=(row, column, a_row, a_col),
                        vals={"row": row, "column": column, "attacker": attacker})
                    if len(steps) >= max_steps:
                        return True
                continue

            # Safe square: place the queen, search the next row, undo.
            board[row] = column
            add_step(f"place queen row {row + 1} col {column + 1}",
                f"Column {column + 1} is safe: 'put queen here' draws Q and its column "
                f"and diagonals turn pink; then search_row(row {row + 2}) goes one step deeper.",
                "search_row",
                [("search_row", 9), ("search_row", 10), ("who_attacks", 13)],
                ["make_steps", "search_row"],
                arrow=("search_row", "search_row", "row+1"), depth=row + 1,
                cell=(row, column), tone="valid",
                vals={"row": row, "column": column, "attacker": None})
            if len(steps) >= max_steps:
                return True

            full = search_row(row + 1)

            board[row] = -1
            add_step(f"backtrack: remove row {row + 1}",
                "Nothing below worked (or all of it was explored), so 'take queen "
                "away' erases this Q and unblocks its column; "
                "the loop tries the next column.",
                "search_row", [("search_row", 11)], ["make_steps", "search_row"],
                depth=row + 1, cell=(row, column), tone="undo",
                vals={"row": row, "column": column, "attacker": None})
            if full or len(steps) >= max_steps:
                return True
        return False

    search_row(0)
    if len(steps) >= max_steps:
        cut = True
    return steps, cut


class QueensGUI:
    """The window. Tkinter basics used here:

    main_window     the main window (created in main() below)
    Frame    a plain container box used for layout
    Label    static text
    Button   a clickable button; `command=` is called when clicked
    Canvas   a drawing area; we draw squares/ovals/lines on it
    Var()    StringVar/IntVar/BooleanVar hold what the user typed/picked,
             so the code can read the current widget values with .get()
    after()  "run this function again after X milliseconds" - used to play
    bind()   "when this key is pressed, run that function"
    """

    def __init__(self, main_window):
        self.main_window = main_window
        main_window.title("N-Queens — Backtracking Visualizer")
        main_window.geometry("1440x840")
        main_window.minsize(1180, 740)

        # Playback state: which step we are showing, and whether the
        # auto-play timer is running.
        self.is_playing = False
        self.steps = []
        self.step_i = 0
        self.cut_off = False
        self.n = 4
        self.fixed = {}
        # Manual inspection fronting (does not change the current tape step).
        self.viewing = None
        self.view_ord = None
        self.view_kind = None
        self._prev_keys = None
        self._anim_id = None
        self._anim_keys = frozenset()

        # ---- Top controls, row 1: board size N and fixed queens ----
        top_frame = ttk.Frame(main_window, padding=(8, 8, 8, 0))
        top_frame.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(top_frame, text="N (rows = cols):").pack(side="left")
        self.n_var = tk.IntVar(value=4)
        ttk.Spinbox(top_frame, from_=1, to=8, width=3,
                    textvariable=self.n_var).pack(side="left", padx=4)
        ttk.Label(top_frame, text="fixed (row:col)").pack(side="left", padx=(8, 2))
        self.fixed_var = tk.StringVar(value="")
        ttk.Entry(top_frame, width=12, textvariable=self.fixed_var).pack(side="left")
        ttk.Button(top_frame, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls (same row): what to show + playback speed ----
        more_frame = top_frame
        self.show_skips_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(more_frame, text="show skipped squares",
                        variable=self.show_skips_var).pack(side="left", padx=(0, 6))
        self.show_attacks_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(more_frame, text="show attacks", variable=self.show_attacks_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(more_frame, text="delay ms").pack(side="left", padx=(10, 2))
        self.delay_var = tk.IntVar(value=300)
        ttk.Scale(more_frame, from_=30, to=1000, variable=self.delay_var,
                  orient="horizontal", length=100).pack(side="left")

        # ---- Middle: board on the left, function panel on the right ----
        middle_area_frame = ttk.Frame(main_window, padding=8)
        middle_area_frame.pack(fill="both", expand=True)
        middle_area_frame.columnconfigure(0, weight=1)
        middle_area_frame.columnconfigure(1, weight=3)
        middle_area_frame.rowconfigure(0, weight=1)

        board_area_frame = ttk.Frame(middle_area_frame)
        board_area_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.board_canvas = tk.Canvas(board_area_frame, highlightthickness=0, bg=main_window.cget("bg"))
        self.board_canvas.pack(fill="both", expand=True)
        # Redraw whenever the window is resized.
        self.board_canvas.bind("<Configure>", lambda event: self._render())
        self._build_legend(board_area_frame)

        # Right column (75%): sticky stacking-card canvas on top, then the
        # variables block and explanation below it (code > variables >
        # explanation). The canvas draws chips, peek strips, and the one
        # large active function card.
        right_frame = ttk.Frame(middle_area_frame)
        right_frame.grid(row=0, column=1, sticky="nsew")
        code_frame = ttk.Frame(right_frame, padding=0)
        code_frame.pack(fill="both", expand=True)
        self.code_canvas = tk.Canvas(code_frame, highlightthickness=0,
                                   bg=main_window.cget("bg"))
        self.code_canvas.pack(fill="both", expand=True)
        self.code_canvas.bind(
            "<Configure>",
            lambda event: self._render(keep_view=True, animate_peeks=False))
        self.code_canvas.bind("<Button-1>", self._on_click)
        self.code_canvas.bind("<Motion>", self._on_move)

        # ---- Variable watch: below the active card, in the right column ----
        # Three stable columns of tracked variables. _show_watch()
        # fills values from the current step's frozen vals and
        # highlights what this step changed.
        self.watch_bg = main_window.cget("bg")
        variables_frame = ttk.Frame(right_frame, padding=(8, 4, 8, 2))
        variables_frame.pack(fill="x", pady=(4, 0))
        for col in range(3):
            variables_frame.columnconfigure(col, weight=1)
        self.var_labels = {}
        for row, (row_id, row_label) in enumerate(WATCH_ROWS):
            grid_row = row // 3
            grid_column = row % 3
            cell_frame = ttk.Frame(variables_frame)
            cell_frame.grid(row=grid_row, column=grid_column, sticky="ew", padx=(0, 6), pady=1)
            cell_frame.columnconfigure(1, weight=1)
            tk.Label(cell_frame, text=row_label + " =", anchor="e",
                     font=("TkFixedFont", 10, "bold"), bg=self.watch_bg).grid(
                         row=0, column=0, sticky="e", padx=(0, 2))
            value_label = tk.Label(cell_frame, text="—", anchor="w", justify="left",
                                   font=("TkFixedFont", 10), bg=self.watch_bg,
                                   relief="sunken", borderwidth=1, padx=4, wraplength=210)
            value_label.grid(row=0, column=1, sticky="ew")
            self.var_labels[row_id] = value_label
        tk.Label(variables_frame,
                 text="highlighted = changed by this step · — = not assigned yet in this frame · "
                      "row/col shown 1-based as on the board (the code counts from 0)",
                 anchor="w", font=("TkFixedFont", 8), fg="#868e96",
                 bg=self.watch_bg).grid(
                     row=(len(WATCH_ROWS) + 2) // 3, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # ---- Explanation: below variables in the right column ----
        why_frame = ttk.Frame(right_frame, padding=(8, 2, 8, 4))
        why_frame.pack(fill="x")
        why_frame.columnconfigure(0, weight=1)
        why_frame.rowconfigure(0, weight=1)
        self.why_label = tk.Label(why_frame, text="", anchor="nw", justify="left",
                            font=("TkDefaultFont", 11), height=2)
        self.why_label.grid(row=0, column=0, sticky="nsew")
        # Counters are already in the variables block; keeping the full
        # width for the explanation lets its text fit in two lines.
        why_frame.bind("<Configure>",
                   lambda event: self.why_label.config(
                       wraplength=max(200, event.width - 16)))

        # One bottom row: status text left, transport buttons right.
        bottom_frame = ttk.Frame(main_window, padding=(8, 2, 8, 10))
        bottom_frame.pack(fill="x")
        self.status_label = ttk.Label(bottom_frame, text="", padding=4)
        self.status_label.pack(side="left", padx=(0, 12))

        btn_frame = ttk.Frame(bottom_frame)
        btn_frame.pack(side="right")
        btn_defs = (
            ("Continue", self.on_play),
            ("Pause", self.on_pause),
            ("Next", self.on_next),
            ("Undo", self.on_undo),
            ("Restart", self.on_restart),
            ("Skip to result", self.on_end),
            ("Another solution", self.on_solution),
        )
        for button_label, cmd in btn_defs:
            ttk.Button(btn_frame, text=button_label, command=cmd).pack(side="left", padx=4)

        # Keyboard shortcuts. A lambda here just means "small anonymous
        # function that ignores the key event and calls our method".
        main_window.bind("<Right>", lambda event: self.on_next())
        main_window.bind("<Left>", lambda event: self.on_undo())
        main_window.bind("<space>", lambda event: self.on_pause() if self.is_playing else self.on_play())
        # Manual inspection: F cycles functions, Shift+F cycles back, Esc
        # returns to the live step. Ignored while typing in an entry.
        main_window.bind("<Key-f>", lambda event: self._cycle())
        main_window.bind("<Key-F>", lambda event: self._cycle(reverse=True))
        main_window.bind("<Escape>", lambda event: self._clear_view())

        self.reload()

    def _build_legend(self, parent):
        """Small colour key under the board: blue=queen, orange=fixed, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        legend.columnconfigure(0, weight=1)
        legend.columnconfigure(1, weight=1)
        items = [(QUEEN_COL, "queen"), (FIXED_COL, "fixed queen"),
                 (ATK_DARK, "attacked"), (DARK_SQ, "free")]
        for item_index, (colour, text) in enumerate(items):
            item_frame = ttk.Frame(legend)
            item_frame.grid(row=item_index // 2, column=item_index % 2, sticky="w", padx=(0, 8), pady=1)
            tk.Label(item_frame, bg=colour, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(item_frame, text=text).pack(side="left")
        ttk.Label(parent, text="rows = one queen each, columns = positions",
                  foreground="#495057").pack(anchor="w")

    # ----- loading a new problem -----
    def reload(self):
        """Read N + fixed queens from the widgets and rebuild the step tape."""
        self.on_pause()
        try:
            n = int(self.n_var.get())
            fixed = read_fixed(self.fixed_var.get(), n)
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return
        # The window is not meant for huge boards (see experiment.py).
        if n > 8:
            messagebox.showwarning("Big N", "GUI is capped at N<=8; use experiment.py for N=9..10.")
            return
        self.n, self.fixed = n, fixed
        self.steps, self.cut_off = make_steps(n, fixed, self.show_skips_var.get())
        self.step_i = 0
        self._prev_keys = None
        self._render(animate_peeks=False)

    # ----- drawing the chessboard on the canvas -----
    def _draw_board(self):
        """Draw the current step's board: squares, queens, clash line, outline."""
        step = self.steps[self.step_i]
        snap = step["snap"]
        n = self.n
        canvas = self.board_canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        can_w = max(canvas.winfo_width(), 60)
        can_h = max(canvas.winfo_height(), 60)
        margin = 24
        sq_px = max(14, min(can_w - margin, can_h - margin) // n)
        # Top-left corner of the snap, centred inside the canvas.
        board_left_x = margin + max(0, (can_w - margin - sq_px * n) // 2)
        board_top_y = margin + max(0, (can_h - margin - sq_px * n) // 2)
        small_font_size = max(7, sq_px // 6)
        large_font_size = max(10, sq_px // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(n):
            canvas.create_text(board_left_x + column * sq_px + sq_px // 2,
                               board_top_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")
        for row in range(n):
            canvas.create_text(board_left_x - 12, board_top_y + row * sq_px + sq_px // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")

        show_attacks = self.show_attacks_var.get()
        for row in range(n):
            for column in range(n):
                left_edge = board_left_x + column * sq_px
                top_edge = board_top_y + row * sq_px
                right_edge = left_edge + sq_px
                bottom_edge = top_edge + sq_px

                has_q = snap[row] == column
                is_light = (row + column) % 2 == 0
                if is_light:
                    fill_col = LIGHT_SQ
                else:
                    fill_col = DARK_SQ
                # Pink tint for squares a queen on the snap attacks.
                if show_attacks and not has_q and who_attacks(snap, row, column):
                    if is_light:
                        fill_col = ATK_LIGHT
                    else:
                        fill_col = ATK_DARK
                canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=fill_col, outline="#868e96")

                if has_q:
                    is_fixed = self.fixed.get(row) == column
                    marker_centre_x = (left_edge + right_edge) / 2
                    marker_centre_y = (top_edge + bottom_edge) / 2
                    queen_r = sq_px * 0.30
                    if is_fixed:
                        q_col = FIXED_COL
                        queen_marker_text = "F"
                    else:
                        q_col = QUEEN_COL
                        queen_marker_text = "Q"
                    canvas.create_oval(marker_centre_x - queen_r, marker_centre_y - queen_r,
                                       marker_centre_x + queen_r, marker_centre_y + queen_r,
                                       fill=q_col, outline="white", width=2)
                    canvas.create_text(marker_centre_x, marker_centre_y, text=queen_marker_text,
                                       fill="white", font=("Helvetica", large_font_size, "bold"))

        def square_centre(row, col):
            """Pixel coordinates of the middle of square (row, col)."""
            return (board_left_x + col * sq_px + sq_px / 2,
                    board_top_y + row * sq_px + sq_px / 2)

        # Red dashed line between a skipped square and its attacker.
        if step["link"]:
            row, column, a_row, a_col = step["link"]
            cx1, cy1 = square_centre(row, column)
            cx2, cy2 = square_centre(a_row, a_col)
            canvas.create_line(cx1, cy1, cx2, cy2,
                               fill="#e03131", width=3, dash=(6, 4))

        # Coloured outline around the square this step is about.
        if step["cell"] and step["tone"]:
            row, column = step["cell"]
            outline_col = TONE_COLOURS[step["tone"]]
            canvas.create_rectangle(board_left_x + column * sq_px + 2,
                                    board_top_y + row * sq_px + 2,
                                    board_left_x + (column + 1) * sq_px - 2,
                                    board_top_y + (row + 1) * sq_px - 2,
                                    outline=outline_col, width=4)

    # ----- sticky stacking-card panel -----
    @staticmethod
    def _short_name(func):
        return FUNC_NAMES.get(func, func).removesuffix("()")

    @staticmethod
    def _tag(func, ordinal, kind):
        function_index = list(CODE).index(func)
        return f"insp{function_index}_{ordinal}_{kind}"

    def _all_frames(self, step):
        """Live ancestor frames, expanding the recursive search function."""
        responsible = step.get("func")
        depth = step.get("depth") or 0
        frames = []
        for func in step.get("stack") or []:
            if func == "search_row":
                if responsible == func:
                    ancestor_count = max(depth - 1, 0)
                else:
                    ancestor_count = max(depth, 1)
                frames.extend((func, ordinal) for ordinal in range(1, ancestor_count + 1))
            else:
                frames.append((func, 1))
        if frames and responsible != "search_row" and frames[-1][0] == responsible:
            frames = frames[:-1]
        return frames

    @staticmethod
    def _code_rows(func):
        """Join pre-wrapped display rows back into logical code lines.

        CODE rows were wrapped for the old narrow boxes. The wide
        active card rejoins continuations (unbalanced brackets, trailing
        operators/keywords, or a following operator row), then wraps each
        logical line dynamically to the card width when drawing.
        """
        def bracket_depth(text):
            depth = 0
            quote = None
            escaped = False
            for character in text:
                if quote is not None:
                    if escaped:
                        escaped = False
                    elif character == "\\":
                        escaped = True
                    elif character == quote:
                        quote = None
                elif character in ("'", '"'):
                    quote = character
                elif character in "([{":
                    depth += 1
                elif character in ")]}":
                    depth -= 1
            return depth

        rows = CODE[func]["code_lines"]
        logical_rows = []
        current = None
        for line_number, raw_line in enumerate(rows, start=1):
            stripped = raw_line.strip()
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            if current is None:
                current = {"start": line_number, "numbers": [line_number],
                           "indent": indent, "parts": [stripped]}
            else:
                current["numbers"].append(line_number)
                current["parts"].append(stripped)
            joined = " ".join(current["parts"])
            trailing_words = joined.rstrip(",:").split()
            incomplete = (
                bracket_depth(joined) > 0
                or joined.rstrip().endswith((",", "=", "+", "-", "*", "/", "%", "(", "[", "{", ">", "<"))
                or (trailing_words and trailing_words[-1] in {"in", "or", "and"})
            )
            if not incomplete:
                continuation_next = False
                if line_number < len(rows):
                    next_stripped = rows[line_number].strip()
                    if next_stripped[:1] in ")]}+-*":
                        continuation_next = True
                if not continuation_next:
                    current["text"] = joined
                    logical_rows.append(current)
                    current = None
        if current is not None:
            current["text"] = " ".join(current["parts"])
            logical_rows.append(current)
        return logical_rows

    def _peek_list(self, step):
        """Return (ancestor segments, returned segments, represented functions)."""
        responsible = step.get("func")
        hl_by_func = {}
        for func, line_number in step.get("lines") or []:
            hl_by_func.setdefault(func, []).append(line_number)

        ancestor_segments = []
        for func, ordinal in self._all_frames(step):
            highlighted_lines = set(hl_by_func.get(func, []))
            hl_groups = [row for row in self._code_rows(func)
                                  if highlighted_lines.intersection(row["numbers"])]
            snippet_starts = tuple(row["start"] for row in hl_groups[:2])
            title = f"{self._short_name(func)}() · frame {ordinal}"
            ancestor_segments.append({
                "kind": "ancestor", "function": func, "ordinal": ordinal,
                "title": title, "snippet_lines": list(snippet_starts),
                "highlighted_count": len(hl_groups),
                "key": ("ancestor", func, ordinal, snippet_starts),
            })

        returned_segments = []
        stack = step.get("stack") or []
        for func, highlighted_lines in hl_by_func.items():
            if func == responsible or func in stack:
                continue
            highlighted_set = set(highlighted_lines)
            hl_groups = [row for row in self._code_rows(func)
                                  if highlighted_set.intersection(row["numbers"])]
            snippet_starts = tuple(row["start"] for row in hl_groups[:2])
            returned_segments.append({
                "kind": "returned", "function": func, "ordinal": 1,
                "title": f"↩ returned · {self._short_name(func)}() · frame 1",
                "snippet_lines": list(snippet_starts),
                "highlighted_count": len(hl_groups),
                "key": ("returned", func, 1, snippet_starts),
            })
        # Only the immediate caller may expand with a snippet: highlighted
        # lines for a recursive function belong to the active deepest frame
        # (or to the caller that invoked the responsible callee), not to
        # every ancestor frame of the same function.
        for segment in ancestor_segments[:-1]:
            segment["snippet_lines"] = []
            segment["highlighted_count"] = 0
            segment["key"] = segment["key"] + ("no-snippet",)
        if ancestor_segments and ancestor_segments[-1]["function"] == responsible:
            segment = ancestor_segments[-1]
            segment["snippet_lines"] = []
            segment["highlighted_count"] = 0
            segment["key"] = segment["key"] + ("no-snippet",)
        represented = {segment["function"] for segment in ancestor_segments + returned_segments}
        if responsible is not None:
            represented.add(responsible)
        return ancestor_segments, returned_segments, represented

    @staticmethod
    def _peek_h(segment):
        if segment.get("snippet_lines"):
            return 22 + SNIPPET_LH * len(segment["snippet_lines"])
        return PEEK_H

    def _fit_peeks(self, ancestor_segments, returned_segments, zone_height):
        """Fit segments into the fixed peek zone, compressing middle frames."""
        segments = [dict(segment) for segment in ancestor_segments + returned_segments]
        ancestor_count = len(ancestor_segments)

        def total_height():
            return sum(self._peek_h(segment) for segment in segments)

        if total_height() > zone_height and ancestor_count > 2:
            middle = segments[1:ancestor_count - 1]
            compressed = {
                "kind": "compressed", "function": middle[0]["function"], "ordinal": 0,
                "title": f"⋯ +{len(middle)} earlier frames", "snippet_lines": [],
                "highlighted_count": 0,
                "key": ("compressed", tuple(segment["key"] for segment in middle)),
            }
            segments = [segments[0], compressed] + segments[ancestor_count - 1:]

        if total_height() > zone_height:
            for segment in segments:
                if segment["kind"] == "ancestor":
                    segment["snippet_lines"] = []
                    segment["key"] = segment["key"] + ("title-only",)

        if total_height() > zone_height:
            for segment in segments:
                if segment["kind"] == "returned" and len(segment.get("snippet_lines") or []) > 1:
                    segment["snippet_lines"] = segment["snippet_lines"][:1]
                    segment["key"] = segment["key"] + ("one-line",)

        if total_height() > zone_height:
            segments = [segment for segment in segments if segment["kind"] != "compressed"]

        if total_height() > zone_height and len(segments) > 1:
            segments = segments[1:]

        return segments

    def _targets(self, step):
        ancestor_segments, returned_segments, represented = self._peek_list(step)
        targets = [(segment["function"], segment["ordinal"], "frame") for segment in ancestor_segments]
        targets.extend((segment["function"], segment["ordinal"], "returned") for segment in returned_segments)
        absent = [name for name in sorted(CODE, key=lambda n: FUNC_ORDER[n])
                  if name not in represented]
        targets.extend((func, 1, "absent") for func in absent)
        return targets

    def _stop_anim(self):
        if self._anim_id is not None:
            try:
                self.code_canvas.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None
        self._anim_keys = frozenset()

    def _anim_step(self, frame_index):
        self._anim_id = None
        if not self.steps:
            return
        step = self.steps[self.step_i]
        if frame_index < ANIM_STEPS:
            self._draw_code(step, _peek_progress=frame_index / ANIM_STEPS,
                                 _entering_keys=self._anim_keys, _animate_peeks=False)
            self._anim_id = self.code_canvas.after(
                ANIM_MS, lambda: self._anim_step(frame_index + 1))
        else:
            entering_keys = self._anim_keys
            self._anim_keys = frozenset()
            self._draw_code(step, _peek_progress=1.0,
                                 _entering_keys=entering_keys, _animate_peeks=False)

    def _clear_view(self):
        if not self.steps:
            return
        self.viewing = None
        self.view_ord = None
        self.view_kind = None
        self._stop_anim()
        self._draw_code(self.steps[self.step_i], _animate_peeks=False)

    def _cycle(self, reverse=False):
        focus_widget = self.main_window.focus_get()
        try:
            focus_class = focus_widget.winfo_class() if focus_widget is not None else ""
        except Exception:
            focus_class = ""
        if focus_class in {"Entry", "TEntry", "Spinbox", "TSpinbox", "Text"}:
            return
        if not self.steps:
            return
        step = self.steps[self.step_i]
        targets = self._targets(step)
        if not targets:
            return
        current = (self.viewing, self.view_ord, self.view_kind)
        if current in targets:
            current_index = targets.index(current)
            next_index = (current_index - 1) % len(targets) if reverse else (current_index + 1) % len(targets)
        else:
            next_index = len(targets) - 1 if reverse else 0
        self.viewing, self.view_ord, self.view_kind = targets[next_index]
        self._stop_anim()
        self._draw_code(step, _animate_peeks=False)

    def _tag_target(self, item_id):
        for tag in self.code_canvas.gettags(item_id):
            if not tag.startswith("insp"):
                continue
            try:
                index_part, ordinal_part, kind = tag[4:].split("_", 2)
                func = list(CODE)[int(index_part)]
                return func, int(ordinal_part), kind
            except Exception:
                continue
        return None

    def _on_click(self, event):
        if not self.steps:
            return
        clicked_items = self.code_canvas.find_closest(event.x, event.y)
        target = None
        for item_id in clicked_items:
            target = self._tag_target(item_id)
            if target is not None:
                break
        if target is None:
            return
        current = (self.viewing, self.view_ord, self.view_kind)
        step = self.steps[self.step_i]
        responsible = step.get("func")
        active_ordinal = (step.get("depth") or 1) if responsible == "search_row" else 1
        if target == current or (target[0] == responsible and target[1] == active_ordinal and target[2] == "frame"):
            self._clear_view()
            return
        self.viewing, self.view_ord, self.view_kind = target
        self._stop_anim()
        self._draw_code(step, _animate_peeks=False)

    def _on_move(self, event):
        cursor = ""
        for item_id in self.code_canvas.find_closest(event.x, event.y):
            if self._tag_target(item_id) is not None:
                cursor = "hand2"
                break
        self.code_canvas.config(cursor=cursor)

    def _draw_code(self, step, _peek_progress=1.0, _entering_keys=None, _animate_peeks=True):
        """Draw absent chips, the fixed peek zone, and the large active card."""
        canvas = self.code_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 60)
        height = max(canvas.winfo_height(), 60)
        pad = 8
        chip_height = 30
        peek_zone_height = PEEK_H * MAX_PEEKS
        gap = 6
        left = pad
        right = width - pad
        peek_top = pad + chip_height + 4
        peek_bottom = peek_top + peek_zone_height
        active_top = peek_bottom + gap
        active_bottom = height - pad
        active_height = max(80, active_bottom - active_top)

        ancestor_segments, returned_segments, represented = self._peek_list(step)
        segments = self._fit_peeks(ancestor_segments, returned_segments, peek_zone_height)
        current_keys = tuple(segment["key"] for segment in segments)

        if _peek_progress == 1.0 and _entering_keys is None:
            previous_keys = self._prev_keys or ()
            entering_keys = frozenset(current_keys) - frozenset(previous_keys)
            if _animate_peeks and entering_keys and self._prev_keys is not None:
                self._anim_keys = entering_keys
                self._draw_code(step, _peek_progress=0.0,
                                     _entering_keys=entering_keys, _animate_peeks=False)
                self._anim_id = canvas.after(
                    ANIM_MS, lambda: self._anim_step(1))
                return
            entering_keys = frozenset()
        else:
            entering_keys = _entering_keys or frozenset()

        tone_colour = (TONE_COLOURS[step["tone"]] if step.get("tone")
                       else ACTIVE_ARROW_COL)
        hl_set = set(step.get("lines") or [])

        # Fixed active-code size for every function/step at this window size.
        # Logical lines are wrapped dynamically to the card width, so the
        # fit test counts rendered sub-rows at each candidate size.
        def char_width(font_size):
            # Average lowercase advance: TkFixedFont may be substituted by a
            # proportional font, for which measuring "M" overestimates code.
            try:
                sample = "abcdefghijklmnopqrstuvwxyz"
                measured = int(canvas.tk.call("font", "measure", ("TkFixedFont", font_size), sample))
                return max(1, int(round(measured / len(sample))))
            except Exception:
                return max(1, int(font_size * 0.62))

        def text_width(text, font_size, bold=False):
            font = ("TkFixedFont", font_size, "bold") if bold else ("TkFixedFont", font_size)
            try:
                return int(canvas.tk.call("font", "measure", font, text))
            except Exception:
                return len(text) * char_width(font_size)

        def line_spacing_for(font_size):
            try:
                linespace = int(canvas.tk.call("font", "metrics", ("TkFixedFont", font_size), "-linespace"))
            except Exception:
                linespace = int(font_size * 1.55)
            return linespace + 2

        def wrapped_row_count(func, font_size):
            available_chars = max(12, int((right - left - 70) / char_width(font_size)))
            total = 0
            for logical_row in self._code_rows(func):
                width = max(10, available_chars - logical_row["indent"])
                total += max(1, len(textwrap.wrap(logical_row["text"], width=width,
                                                   break_long_words=False, break_on_hyphens=False)))
            return total

        code_font_size = FONT_MIN
        code_line_spacing = line_spacing_for(code_font_size)
        chosen_size = None
        for size in range(FONT_MAX, FONT_MIN - 1, -1):
            spacing = line_spacing_for(size)
            header_reserve = spacing + 38
            max_wrapped_rows = max(wrapped_row_count(name, size) for name in CODE)
            if header_reserve + max_wrapped_rows * spacing + 6 <= active_height:
                chosen_size = size
                code_line_spacing = spacing
                break
        if chosen_size is None and self.main_window.winfo_height() < 830:
            # Below the target window, degrade font size (with correct line
            # spacing) rather than overlapping glyphs.
            for size in range(FONT_MIN - 1, 7, -1):
                spacing = line_spacing_for(size)
                header_reserve = spacing + 38
                max_wrapped_rows = max(wrapped_row_count(name, size) for name in CODE)
                if header_reserve + max_wrapped_rows * spacing + 6 <= active_height:
                    chosen_size = size
                    code_font_size = size
                    code_line_spacing = spacing
                    break
        if chosen_size is None:
            header_reserve = line_spacing_for(code_font_size) + 38
            max_wrapped_rows = max(wrapped_row_count(name, code_font_size) for name in CODE)
            code_line_spacing = max(10, (active_height - header_reserve - 6) // max_wrapped_rows)
        else:
            code_font_size = chosen_size
        char_width_pixels = char_width(code_font_size)

        # --- absent-function chips (fixed header row) ---
        absent_functions = [name for name in sorted(CODE, key=lambda n: FUNC_ORDER[n])
                            if name not in represented]
        chip_x = left
        for func in absent_functions:
            if self.viewing == func:
                state = "inspecting"
            elif func in SETUP_ONLY:
                state = "setup"
            else:
                state = "idle"
            chip_text = f"{self._short_name(func)} · {state}"
            chip_width = min(right - chip_x, text_width(chip_text, 10) + 18)
            if chip_width < 70:
                break
            is_inspected = self.viewing == func
            manual_tag = self._tag(func, 1, "absent")
            canvas.create_rectangle(
                chip_x, pad, chip_x + chip_width, pad + 24,
                fill="#ffe8cc" if is_inspected else (SETUP_FILL if func in SETUP_ONLY else "white"),
                outline="#f08c00" if is_inspected else "#adb5bd", width=2 if is_inspected else 1,
                tags=(manual_tag,))
            canvas.create_text(
                chip_x + chip_width / 2, pad + 12, text=chip_text, anchor="center",
                font=("TkFixedFont", 10, "bold" if is_inspected else "normal"),
                fill="#212529", tags=(manual_tag,))
            chip_x += chip_width + 6

        # --- peek strips, bottom-up so entering strips emerge from behind ---
        hl_by_func = {}
        for func, line_number in hl_set:
            hl_by_func.setdefault(func, []).append(line_number)
        y_cursor = peek_bottom
        for segment in reversed(segments):
            segment_height = self._peek_h(segment)
            segment_top = y_cursor - segment_height
            offset = (1.0 - _peek_progress) * segment_height if segment["key"] in entering_keys else 0
            draw_top = segment_top + offset
            manual_tag = self._tag(segment["function"], segment["ordinal"], segment["kind"])
            is_returned = segment["kind"] == "returned"
            canvas.create_rectangle(
                left, draw_top, right, draw_top + segment_height,
                fill="#fff3bf" if is_returned else "white",
                outline=tone_colour if is_returned else "#868e96",
                width=2 if is_returned else 1, dash=(4, 2) if segment["kind"] == "compressed" else None,
                tags=(manual_tag,))
            canvas.create_text(
                left + 8, draw_top + 3, text=segment["title"], anchor="nw",
                font=("TkFixedFont", 11, "bold"), fill="#212529", tags=(manual_tag,))
            logical_by_start = {row["start"]: row for row in self._code_rows(segment["function"])}
            for snippet_index, line_number in enumerate(segment.get("snippet_lines") or []):
                logical_row = logical_by_start.get(line_number)
                if logical_row is None:
                    continue
                line_top = draw_top + 20 + snippet_index * SNIPPET_LH
                code_text = logical_row["text"]
                available_chars = max(12, int((right - left - 70) / char_width(10)))
                display_text = (code_text if len(code_text) <= available_chars
                                else code_text[:available_chars - 1].rstrip() + "…")
                canvas.create_text(
                    left + 10, line_top, text=str(line_number), anchor="nw",
                    font=("TkFixedFont", 9), fill="#868e96", tags=(manual_tag,))
                canvas.create_text(
                    left + 44 + logical_row["indent"] * char_width(10), line_top, text=display_text,
                    anchor="nw", font=("TkFixedFont", 10), fill="#212529", tags=(manual_tag,))
            remaining = segment.get("highlighted_count", 0) - len(segment.get("snippet_lines") or [])
            if remaining > 0:
                canvas.create_text(
                    right - 10, draw_top + 20, text=f"⋯ +{remaining}", anchor="ne",
                    font=("TkFixedFont", 10), fill="#868e96", tags=(manual_tag,))
            y_cursor = segment_top

        # --- one large active/inspected function card, fixed geometry ---
        responsible = step.get("func")
        if self.viewing is not None:
            front_function = self.viewing
            front_ordinal = self.view_ord or 1
        else:
            front_function = responsible
            front_ordinal = (step.get("depth") or 1) if responsible == "search_row" else 1
        is_inspecting = self.viewing is not None
        card_outline = "#f08c00" if is_inspecting else tone_colour
        if not is_inspecting:
            canvas.create_rectangle(left - 3, active_top - 3, right + 3, active_bottom + 3,
                                    outline=card_outline, width=3, fill="")
        canvas.create_rectangle(left, active_top, right, active_bottom,
                                outline=card_outline, width=3 if is_inspecting else 2, fill="white")

        title = CODE[front_function]["title"]
        if front_function == "search_row" and front_ordinal > 1:
            title += f" · frame {front_ordinal}"
        title_id = canvas.create_text(
            left + 10, active_top + 6, text=title, anchor="nw",
            font=("TkFixedFont", code_font_size, "bold"), fill="#212529")
        if front_function in SETUP_ONLY and is_inspecting:
            canvas.create_text(
                right - 10, active_top + 8, text="setup · Load only", anchor="ne",
                font=("TkFixedFont", 9), fill="#868e96")

        code_top = active_top + 6 + code_line_spacing + 2
        if is_inspecting:
            banner_top = code_top
            canvas.create_rectangle(
                left + 6, banner_top, right - 6, banner_top + 20,
                fill="#ffe8cc", outline="#f08c00", width=1)
            canvas.create_text(
                left + 12, banner_top + 3,
                text=(f"Inspecting {self._short_name(front_function)}() · frame {front_ordinal} "
                      f"· not executing — Esc returns to live step"),
                anchor="nw", font=("TkFixedFont", 10, "bold"), fill="#7a3b00")
            code_top = banner_top + 24

        arrow = tuple(step["arrow"]) if step.get("arrow") else None
        if arrow and not is_inspecting:
            arrow_text = (f"{self._short_name(arrow[0])} → "
                          f"{self._short_name(arrow[1])} · {arrow[2]}")
            arrow_width = text_width(arrow_text, 10, True) + 36
            title_bounds = canvas.bbox(title_id) or (left, active_top, left + 10, active_top)
            arrow_left = max(title_bounds[2] + 12, right - 10 - arrow_width)
            canvas.create_rectangle(arrow_left, active_top + 5, arrow_left + arrow_width, active_top + 27,
                                    fill=tone_colour, outline="")
            canvas.create_text(arrow_left + arrow_width / 2, active_top + 16, text=arrow_text,
                               anchor="center", font=("TkFixedFont", 10, "bold"), fill="white")

        canvas.create_line(left + 6, code_top - 3, right - 6, code_top - 3, fill="#dee2e6", width=1)
        draw_row_i = 0
        available_chars = max(12, int((right - left - 70) / char_width_pixels))
        rows_overflowed = False
        for logical_row in self._code_rows(front_function):
            if rows_overflowed:
                break
            wrap_width = max(10, available_chars - logical_row["indent"])
            sub_texts = textwrap.wrap(logical_row["text"], width=wrap_width,
                                      break_long_words=False, break_on_hyphens=False) or [""]
            is_highlighted = any((front_function, number) in hl_set
                                 for number in logical_row["numbers"])
            for sub_index, sub_text in enumerate(sub_texts):
                current_line_top = code_top + draw_row_i * code_line_spacing
                draw_row_i += 1
                if current_line_top + code_line_spacing > active_bottom - 2:
                    rows_overflowed = True
                    break
                if is_highlighted:
                    canvas.create_rectangle(left + 4, current_line_top - 2, right - 4,
                                            current_line_top + code_line_spacing - 2,
                                            fill=HL_COLOUR, outline="")
                for indent_level in range(1, logical_row["indent"] // 2 + 1):
                    indent_guide_x = left + 36 + indent_level * 2 * char_width_pixels - 3
                    canvas.create_line(indent_guide_x, current_line_top - 2,
                                       indent_guide_x, current_line_top + code_line_spacing - 2,
                                       fill="#ced4da", width=1)
                if sub_index == 0:
                    canvas.create_text(left + 10, current_line_top, text=str(logical_row["start"]), anchor="nw",
                                       font=("TkFixedFont", max(9, code_font_size - 2)), fill="#868e96")
                canvas.create_text(left + 36 + logical_row["indent"] * char_width_pixels, current_line_top,
                                   text=sub_text, anchor="nw",
                                   font=("TkFixedFont", code_font_size), fill="#212529")

        if _peek_progress == 1.0:
            self._prev_keys = current_keys
            self._anim_id = None

    def _watch_text(self, step):
        """Turn one step's frozen vals into watch-panel text.

        Row/col numbers are shown 1-based (as on the board) with the raw
        0-based code value first, e.g. row "1 (screen row 2)". A variable
        missing from vals was not assigned yet in its frame at
        the highlighted line, so it reads "—".
        """
        vals = step.get("vals") or {}

        def site_text(site):
            return f"({site[0] + 1},{site[1] + 1})"

        board_size_value = vals.get("n")
        fixed = vals.get("fixed") or {}
        if fixed:
            fixed_text = "{" + ", ".join(f"{fixed_row + 1}:{fixed_column + 1}"
                                          for fixed_row, fixed_column in sorted(fixed.items())) + "}"
        else:
            fixed_text = "{}"
        board_size_text = str(board_size_value) if board_size_value is not None else "—"
        board_text = "[" + ", ".join(str(column + 1) if column >= 0 else "·"
                                     for column in (step.get("snap") or [])) + "]"

        if "row" not in vals:
            line = "— (not entered)"
        else:
            row_value = vals["row"]
            if board_size_value is not None and row_value >= board_size_value:
                line = f"{row_value} (= n, past last row)"
            else:
                line = f"{row_value} (screen row {row_value + 1})"
            if step.get("depth") is not None:
                line += f" · depth ×{step['depth']}"

        if "column" not in vals:
            column_text = "—"
        else:
            column_value = vals["column"]
            column_text = f"{column_value} (screen col {column_value + 1})"

        if "attacker" not in vals:
            attacker_text = "—"
        elif vals["attacker"] is None:
            attacker_text = "None (safe)"
        else:
            a_row, a_col, attack_kind = vals["attacker"]
            attacker_text = f"{site_text((a_row, a_col))} · {attack_kind}"

        pair = vals.get("pair")
        if pair:
            pair_txt = (f"{site_text((pair[0], pair[1]))} vs "
                                   f"{site_text((pair[2], pair[3]))}")
        else:
            pair_txt = "—"

        return {
            "n_fixed": f"N={board_size_text} · fixed {fixed_text}",
            "board": board_text,
            "row": line,
            "column": column_text,
            "attacker": attacker_text,
            "pair": pair_txt,
            "rows_in": str(step.get("rows_in", "—")),
            "skipped": str(step.get("skipped", "—")),
            "solutions": str(step.get("solutions", "—")),
        }

    def _show_watch(self, step):
        """Fill the watch cells from this step; highlight what it changed.

        "Changed" means different from the previous step on the tape, so
        Next/Undo/Continue all highlight the step's own effect.
        """
        current_texts = self._watch_text(step)
        previous_texts = {}
        if self.step_i > 0:
            previous_texts = self._watch_text(self.steps[self.step_i - 1])
        for row_id, value_label in self.var_labels.items():
            current_text = current_texts.get(row_id, "—")
            value_changed = bool(previous_texts) and previous_texts.get(row_id) != current_text
            value_label.config(text=current_text,
                               bg=WATCH_CHANGED if value_changed else self.watch_bg,
                               font=("TkFixedFont", 10, "bold") if value_changed else ("TkFixedFont", 10))

    def _render(self, keep_view=False, animate_peeks=True):
        """Redraw everything for the current step (board + panel + status)."""
        if not self.steps:
            return
        if not keep_view:
            self.viewing = None
            self.view_ord = None
            self.view_kind = None
        self._stop_anim()
        step = self.steps[self.step_i]
        self._draw_board()
        self._draw_code(step, _animate_peeks=animate_peeks)
        self._show_watch(step)

        # Explanation prefix from the responsible function + its local
        # line numbers, e.g. "search_row() > 6 - ..." (secondary highlighted
        # lines in other functions are shown in their boxes, not here).
        func = step.get("func")
        nums = [str(line_number) for line_func, line_number in step.get("lines", []) if line_func == func]
        if func and nums:
            main_num = int(nums[0])
            code_txt = ""
            if func in CODE:
                for logical_row in self._code_rows(func):
                    if main_num in logical_row["numbers"]:
                        code_txt = logical_row["text"]
                        break
            txt = (
                f"{FUNC_NAMES.get(func, func)} › "
                f"{', '.join(nums)}: {code_txt} — {step['why']}")
        else:
            txt = step["why"]
        self.why_label.config(text=txt)

        if self.cut_off:
            tail = " (truncated: use small N)"
        else:
            tail = ""
        self.status_label.config(
            text=f"step {self.step_i}/{len(self.steps) - 1} | {step['label']} | "
                 f"solutions so far: {step['solutions']}{tail}")

    # ----- transport buttons -----
    # Every button only moves self.step_i (or starts/stops the timer) and
    # calls _render(). That is the whole playback system.
    def on_play(self):
        """Play automatically. If we are at the end, replay from the start."""
        if self.step_i >= len(self.steps) - 1:
            self.step_i = 0
        self.is_playing = True
        self._tick()

    def _tick(self):
        """One auto-play beat: advance one step, redraw, schedule the next."""
        if not self.is_playing:
            return
        if self.step_i >= len(self.steps) - 1:
            self.is_playing = False
            return
        self.step_i += 1
        delay_ms = int(self.delay_var.get())
        self._render(animate_peeks=delay_ms >= ANIM_STEPS * ANIM_MS)
        self.main_window.after(delay_ms, self._tick)

    def on_pause(self):
        self.is_playing = False

    def on_next(self):
        self.on_pause()
        if self.step_i < len(self.steps) - 1:
            self.step_i += 1
            self._render()

    def on_undo(self):
        self.on_pause()
        if self.step_i > 0:
            self.step_i -= 1
            self._render()

    def on_restart(self):
        self.on_pause()
        self.step_i = 0
        self._render()

    def on_end(self):
        self.on_pause()
        self.step_i = len(self.steps) - 1
        self._render()

    def on_solution(self):
        """Jump to the next step where a new solution was found.

        Every step remembers how many solutions existed at that moment
        ("solutions"). So the next solution is simply the next step whose
        sols value is higher than the current one. Past the last
        solution we wrap around to the first one.
        """
        self.on_pause()
        if not self.steps:
            return
        sols_now = self.steps[self.step_i].get("solutions", 0)

        # Look forward for the next step with more solutions.
        next_i = None
        for i in range(self.step_i + 1, len(self.steps)):
            if self.steps[i].get("solutions", 0) > sols_now:
                next_i = i
                break

        # None ahead: wrap around to the first solution in the tape.
        if next_i is None:
            for i, step in enumerate(self.steps):
                if step.get("solutions", 0) > 0:
                    next_i = i
                    break
            if next_i is None:
                messagebox.showinfo("Solutions", "No solutions in this trace.")
                return

        if next_i == self.step_i:
            messagebox.showinfo("Solutions", "Only one solution in this trace — already showing it.")
            return

        self.step_i = next_i
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    main_window = tk.Tk()
    QueensGUI(main_window)
    main_window.mainloop()


if __name__ == "__main__":
    main()
