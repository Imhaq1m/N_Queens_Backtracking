"""Theory N-Queens visualizer (the screen part of the theory half).

Run it with:  python3 visual_gui.py

What you see
------------
Left side:  the chessboard (canvas). Blue Q = a queen the search placed,
            orange F = a fixed queen, pink square = attacked.
Right side: PROTOTYPE nested recursion frames (ui-alternative branch).
            Each live call frame is an indented box nested directly under
            the parent line that called it, so it stays obvious where
            execution sits in the stack. Ancestor frames show a dimmed
            window around their paused call line with their frozen
            variables in the header (|| waiting); the active frame shows
            its whole (curated) real code with the executing line
            highlighted yellow. When the stack outgrows the panel it
            bottom-anchors on the active frame, and backtracking simply
            reveals the parent in place. Functions absent from the call
            path sit in a chip header row. Click a frame/chip (or press
            F / Shift+F) to front a function for inspection; Esc returns
            to the live step.
Variables:  two live watch blocks below the panel — Globals (the
            make_steps-scope variables every frame shares: n/fixed, the
            board list, counters) and This frame (the active frame's
            locals) — each freezing current values at the highlighted
            line (— = not assigned yet in this frame); values changed
            by the current step are highlighted.
Explanation:  shown inline beside the highlighted line itself (or just
            under it when the code line is too long), so the audience
            reads the line and its reason together.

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

# Variable watch panel: two labelled blocks in a 3-column grid.
# "global" rows track variables in make_steps() scope that every
# search_row/who_attacks frame shares (n, fixed, the board list and
# the counters); "frame" rows track the active frame's own locals.
# Each row's text comes from the step's frozen "vals" (plus the
# step's board/counters) via _watch_text(); a row whose text differs
# from the previous step's is highlighted, so the audience sees
# exactly what this step changed.
WATCH_ROWS = [
    ("n_fixed", "N / fixed", "global"),
    ("board", "board[row]", "global"),
    ("rows_in", "rows entered", "global"),
    ("skipped", "skipped", "global"),
    ("solutions", "solutions", "global"),
    ("row", "row", "frame"),
    ("column", "column", "frame"),
    ("attacker", "attacker", "frame"),
    ("pair", "pair", "frame"),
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
    """Run the search once and record every executed line as one step.

    Recording is line-by-line (the normal tape): each step highlights
    exactly one displayed line, in true execution order, including
    loop headers, checks whose body is skipped, and call lines. The
    fixed-clash exception tape below is the only multi-line tape.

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
        code line, light the active arrow, and show depth -
        all recorded now, so Undo just redraws an earlier step.
        Invariant: stack[-1] == func, and "lines" holds exactly one
        (func, line) — the single line executing at this step. (The
        fixed-clash exception tape above is the only multi-line tape.)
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
        "Nothing placed yet. Next line is `search_row(0)`: search_row starts "
        "by counting this row in rows_in. Blue Q = queen, orange F = fixed "
        "queen; pink = attacked.",
        "make_steps", [("make_steps", 7)],
        ["make_steps"], arrow=("make_steps", "search_row", "row=0"),
        vals={"row": 0})

    cut = False

    def emit(label, why, func, lines, stack, **kwargs):
        """Record one single-line step; return True when the tape cap is hit."""
        add_step(label, why, func, lines, stack, **kwargs)
        return len(steps) >= max_steps

    def who_recorded(row, column):
        """who_attacks() twin that records one step per line it executes.

        Returns (attacker, full): attacker is who_attacks' result and
        full says the tape cap was hit, so the caller stops recording.
        The silent who_attacks() above stays for show_skips=False.
        """
        who_stack = ["make_steps", "search_row", "who_attacks"]
        who_depth = row + 1
        for a_row, a_col in enumerate(board):
            a_vals = {"row": row, "column": column, "a_row": a_row, "a_col": a_col}
            queen_txt = f"col {a_col + 1}" if a_col >= 0 else "no queen"
            if emit(f"who_attacks: board row {a_row + 1} ({queen_txt})",
                    f"`for a_row, a_col in enumerate(board):` — next board row "
                    f"{a_row + 1} (screen), a_col={a_col} ({queen_txt}).",
                    "who_attacks", [("who_attacks", 1)], who_stack,
                    arrow=("search_row", "who_attacks", "board, row, column"),
                    depth=who_depth, cell=(row, column), vals=a_vals):
                return None, True
            own_or_empty = a_row == row or a_col < 0
            if a_row == row:
                reason = (f"a_row == row ({a_row}) — this is the target's own "
                          f"row, so its queen is ignored.")
            elif a_col < 0:
                reason = f"a_col < 0 ({a_col}) — this row is empty, nothing attacks."
            else:
                reason = (f"a_row={a_row}, a_col={a_col} — a queen in another "
                          f"row, so keep checking it.")
            if emit(f"who_attacks: row {a_row + 1} own row or empty? {own_or_empty}",
                    f"`if a_row == row or a_col < 0:` — {reason}",
                    "who_attacks", [("who_attacks", 3)], who_stack,
                    depth=who_depth, cell=(row, column), vals=a_vals):
                return None, True
            if own_or_empty:
                if emit(f"who_attacks: continue past board row {a_row + 1}",
                        "`continue` — skip this board row and take the next one.",
                        "who_attacks", [("who_attacks", 5)], who_stack,
                        depth=who_depth, cell=(row, column), vals=a_vals):
                    return None, True
                continue
            if emit(f"who_attacks: queen col {a_col + 1} == target col {column + 1}?",
                    f"`if a_col == column:` — queen column={a_col} vs "
                    f"target column={column}.",
                    "who_attacks", [("who_attacks", 6)], who_stack,
                    depth=who_depth, cell=(row, column), vals=a_vals):
                return None, True
            if a_col == column:
                attacker = (a_row, a_col, "column")
                if emit(f"who_attacks: attacked from row {a_row + 1} col {a_col + 1} (column)",
                        f"`return (a_row, a_col, \"column\")` — same column as the "
                        f"target, so row {row + 1} col {column + 1} is attacked.",
                        "who_attacks", [("who_attacks", 7)], who_stack,
                        depth=who_depth, cell=(row, column), tone="blocked",
                        link=(row, column, a_row, a_col),
                        vals={**a_vals, "attacker": attacker}):
                    return attacker, True
                return attacker, False
            vert = abs(row - a_row)
            horiz = abs(column - a_col)
            if emit(f"who_attacks: diagonal? |{vert}| == |{horiz}|?",
                    f"`if abs(row - a_row) == abs(column - a_col):` — "
                    f"|{row}-{a_row}|={vert} vs |{column}-{a_col}|={horiz} → "
                    f"{'equal, so diagonal!' if vert == horiz else 'not equal.'}",
                    "who_attacks", [("who_attacks", 9)], who_stack,
                    depth=who_depth, cell=(row, column), vals=a_vals):
                return None, True
            if vert == horiz:
                attacker = (a_row, a_col, "diagonal")
                if emit(f"who_attacks: attacked from row {a_row + 1} col {a_col + 1} (diagonal)",
                        f"`return (a_row, a_col, \"diagonal\")` — diagonal to the "
                        f"target, so row {row + 1} col {column + 1} is attacked.",
                        "who_attacks", [("who_attacks", 11)], who_stack,
                        depth=who_depth, cell=(row, column), tone="blocked",
                        link=(row, column, a_row, a_col),
                        vals={**a_vals, "attacker": attacker}):
                    return attacker, True
                return attacker, False
        if emit("who_attacks: every board row checked",
                "`for a_row, a_col in enumerate(board):` — no more board "
                "rows, so the loop ends.",
                "who_attacks", [("who_attacks", 1)], who_stack,
                depth=who_depth, cell=(row, column),
                vals={"row": row, "column": column}):
            return None, True
        if emit("who_attacks: return None (safe)",
                "`return None` — no queen attacks this square, so it is safe.",
                "who_attacks", [("who_attacks", 13)], who_stack,
                depth=who_depth, cell=(row, column),
                vals={"row": row, "column": column, "attacker": None}):
            return None, True
        return None, False

    def search_row(row):
        """Search from `row` downwards, one recorded step per executed line.

        The steps follow the displayed search_row/who_attacks code line
        by line (exactly one highlighted line each), including loop
        headers, checks whose body is skipped, and call/return lines.
        Returns True only as a "tape is full, stop recording" signal.
        """
        nonlocal rows_in, skipped, sol_count
        rows_in += 1
        if len(steps) >= max_steps:
            return True
        frame_depth = row + 1
        frame_stack = ["make_steps", "search_row"]

        # Line 1: past the last row?
        if row == n:
            sol_count += 1
            emit(f"solution #{sol_count} found",
                "'past the last row' is true: every row has one safe queen, "
                "so save this board, then unwind and keep searching.",
                "search_row", [("search_row", 1)], frame_stack,
                arrow=("search_row", "search_row", "row+1"),
                depth=frame_depth, tone="solution", board_snap=board.copy(),
                vals={"row": row})
            return len(steps) >= max_steps
        if emit(f"row {row + 1}: not past the last row",
                f"`if row == n:` — row={row}, n={n} → false, keep filling rows.",
                "search_row", [("search_row", 1)], frame_stack,
                arrow=("search_row", "search_row", "row+1"),
                depth=frame_depth, vals={"row": row}):
            return True

        # Line 2: fixed queen in this row?
        is_fixed = row in fixed
        if emit(f"row {row + 1}: fixed queen here? {is_fixed}",
                f"`if row in fixed:` — row={row} "
                f"{'is' if is_fixed else 'is not'} in fixed {fixed} "
                f"→ {'take the fixed branch.' if is_fixed else 'use the loop below.'}",
                "search_row", [("search_row", 2)], frame_stack,
                depth=frame_depth, vals={"row": row}):
            return True

        if is_fixed:
            column = fixed[row]
            if emit(f"row {row + 1}: column = fixed col {column + 1}",
                    f"`column = fixed[row]` — this row's queen is fixed at "
                    f"screen col {column + 1}.",
                    "search_row", [("search_row", 3)], frame_stack,
                    depth=frame_depth, cell=(row, column), tone="valid",
                    vals={"row": row, "column": column}):
                return True
            if emit(f"row {row + 1}: return search_row(row + 1)",
                    "`return search_row(row + 1)` — keep the fixed queen, "
                    "search the next row, and return whatever it returns.",
                    "search_row", [("search_row", 4)], frame_stack,
                    depth=frame_depth, cell=(row, column), tone="valid",
                    vals={"row": row, "column": column}):
                return True
            return search_row(row + 1)

        # Lines 5-11: try every column in this row, left to right.
        for column in range(n):
            if emit(f"row {row + 1}: try col {column + 1}",
                    f"`for column in range(n):` — column={column} "
                    f"(screen col {column + 1}).",
                    "search_row", [("search_row", 5)], frame_stack,
                    depth=frame_depth, cell=(row, column),
                    vals={"row": row, "column": column}):
                return True
            if emit(f"row {row + 1} col {column + 1}: attacker = who_attacks(...)",
                    "`attacker = who_attacks(board, row, column)` — call "
                    "who_attacks: it checks every queen already placed.",
                    "search_row", [("search_row", 6)], frame_stack,
                    arrow=("search_row", "who_attacks", "board, row, column"),
                    depth=frame_depth, cell=(row, column),
                    vals={"row": row, "column": column}):
                return True
            if show_skips:
                attacker, full = who_recorded(row, column)
            else:
                attacker, full = who_attacks(board, row, column), False
            if full:
                return True
            if attacker:
                atk_txt = f"{attacker} (row {attacker[0] + 1}/col {attacker[1] + 1}, {attacker[2]})"
            else:
                atk_txt = "None (safe)"
            if emit(f"row {row + 1} col {column + 1}: if attacker: {attacker is not None}",
                    f"`if attacker:` — attacker is {atk_txt} → "
                    f"{'true, so the body runs.' if attacker else 'false, so the body is skipped.'}",
                    "search_row", [("search_row", 7)], frame_stack,
                    depth=frame_depth, cell=(row, column),
                    tone="blocked" if attacker else None,
                    link=(row, column, attacker[0], attacker[1]) if attacker else None,
                    vals={"row": row, "column": column, "attacker": attacker}):
                return True
            if attacker:
                skipped += 1
                if show_skips:
                    if emit(f"skip row {row + 1} col {column + 1}: attacked ({attacker[2]})",
                            f"`continue` — attacked by row {attacker[0] + 1}/col "
                            f"{attacker[1] + 1} ({attacker[2]}); skip this square "
                            f"and try the next column.",
                            "search_row", [("search_row", 8)], frame_stack,
                            depth=frame_depth, cell=(row, column), tone="blocked",
                            link=(row, column, attacker[0], attacker[1]),
                            vals={"row": row, "column": column, "attacker": attacker}):
                        return True
                continue

            board[row] = column
            if emit(f"place queen row {row + 1} col {column + 1}",
                    "`board[row] = column` — attacker is None (safe), so "
                    "place the queen here.",
                    "search_row", [("search_row", 9)], frame_stack,
                    depth=frame_depth, cell=(row, column), tone="valid",
                    vals={"row": row, "column": column, "attacker": None}):
                return True
            if emit(f"row {row + 1}: search deeper from col {column + 1}",
                    "`full = search_row(row + 1)` — call the next row, and "
                    "remember this frame so we can undo afterwards.",
                    "search_row", [("search_row", 10)], frame_stack,
                    arrow=("search_row", "search_row", "row+1"),
                    depth=frame_depth, cell=(row, column), tone="valid",
                    vals={"row": row, "column": column, "attacker": None}):
                return True

            full = search_row(row + 1)
            if full:
                return True

            board[row] = -1
            if emit(f"backtrack: remove row {row + 1} queen (col {column + 1})",
                    "`board[row] = -1` — the deeper search has finished (or "
                    "failed), so take this queen away and try the next column.",
                    "search_row", [("search_row", 11)], frame_stack,
                    depth=frame_depth, cell=(row, column), tone="undo",
                    vals={"row": row, "column": column, "attacker": None}):
                return True

        if emit(f"row {row + 1}: every column tried",
                "`for column in range(n):` — no columns left, so the loop "
                "ends and this frame returns False.",
                "search_row", [("search_row", 5)], frame_stack,
                depth=frame_depth, cell=(row, column),
                vals={"row": row, "column": column}):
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

        # Right column (75%): nested-recursion canvas on top, then the
        # variables block and explanation below it (code > variables >
        # explanation). The canvas draws chips and the nested frame stack.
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

        # ---- Variable watch: Globals block + This-frame block ----
        # Three stable columns per block. Globals are the make_steps()-
        # scope variables every frame shares (they keep changing while
        # frames come and go); frame rows are the active frame's locals.
        # _show_watch() fills values from the current step and
        # highlights what this step changed.
        self.watch_bg = main_window.cget("bg")
        variables_frame = ttk.Frame(right_frame, padding=(8, 4, 8, 2))
        variables_frame.pack(fill="x", pady=(4, 0))
        for col in range(3):
            variables_frame.columnconfigure(col, weight=1)
        self.var_labels = {}
        grid_row = 0
        for group_title, group_id in (
                ("Globals — shared by every frame (make_steps scope)", "global"),
                ("This frame", "frame")):
            tk.Label(variables_frame, text=group_title, anchor="w",
                     font=("TkFixedFont", 10, "bold"), fg="#212529",
                     bg=self.watch_bg).grid(
                         row=grid_row, column=0, columnspan=3, sticky="w", pady=(2, 1))
            grid_row += 1
            group_rows = [(row_id, row_label)
                          for row_id, row_label, grp in WATCH_ROWS if grp == group_id]
            for offset, (row_id, row_label) in enumerate(group_rows):
                cell_frame = ttk.Frame(variables_frame)
                cell_frame.grid(row=grid_row + offset // 3, column=offset % 3,
                                sticky="ew", padx=(0, 6), pady=1)
                cell_frame.columnconfigure(1, weight=1)
                tk.Label(cell_frame, text=row_label + " =", anchor="e",
                         font=("TkFixedFont", 10, "bold"), bg=self.watch_bg).grid(
                             row=0, column=0, sticky="e", padx=(0, 2))
                value_label = tk.Label(cell_frame, text="—", anchor="w", justify="left",
                                       font=("TkFixedFont", 10), bg=self.watch_bg,
                                       relief="sunken", borderwidth=1, padx=4, wraplength=210)
                value_label.grid(row=0, column=1, sticky="ew")
                self.var_labels[row_id] = value_label
            grid_row += (len(group_rows) + 2) // 3
        tk.Label(variables_frame,
                 text="highlighted = changed by this step · — = not assigned yet in this frame · "
                      "row/col shown 1-based as on the board (the code counts from 0)",
                 anchor="w", font=("TkFixedFont", 8), fg="#868e96",
                 bg=self.watch_bg).grid(
                     row=grid_row, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # ---- Explanation: now inline beside the highlighted line ----
        # The why text lives in the code canvas next to the line it
        # explains (see _draw_code); this bottom label is kept only as a
        # hidden holder so _render's text update has somewhere to write,
        # and unpacking it gives the nested stack the extra height.
        why_frame = ttk.Frame(right_frame, padding=(8, 2, 8, 4))
        why_frame.pack(fill="x")
        why_frame.columnconfigure(0, weight=1)
        why_frame.rowconfigure(0, weight=1)
        self.why_label = tk.Label(why_frame, text="", anchor="nw", justify="left",
                            font=("TkDefaultFont", 11), height=2)
        self.why_label.grid(row=0, column=0, sticky="nsew")
        why_frame.bind("<Configure>",
                   lambda event: self.why_label.config(
                       wraplength=max(200, event.width - 16)))
        why_frame.pack_forget()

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

    # ----- prototype nested-recursion view (ui-alternative branch) -----

    def _frame_chain(self, step):
        """Live frames root -> leaf as (func, ordinal), active frame last."""
        responsible = step.get("func")
        chain = self._all_frames(step)
        ordinal = (step.get("depth") or 1) if responsible == "search_row" else 1
        if responsible and (not chain or chain[-1] != (responsible, ordinal)):
            chain.append((responsible, ordinal))
        return chain

    def _paused_line(self, func, ordinal, child_func, step):
        """Display row where this waiting frame is paused (its call line)."""
        if func == "make_steps":
            return 3 if child_func == "fixed_clash" else 7
        if func == "search_row":
            if child_func == "who_attacks":
                return 6
            row = ordinal - 1
            fixed = (step.get("vals") or {}).get("fixed") or getattr(self, "fixed", {}) or {}
            return 4 if row in fixed else 10
        for line_func, line_number in step.get("lines") or []:
            if line_func == func:
                return line_number
        return 1

    def _frame_header(self, func, ordinal, is_active, child_func, step):
        """Frame title carrying this frame's frozen variables (raw code values)."""
        vals = step.get("vals") or {}
        snap = step.get("snap") or []
        state = "▶ running" if is_active else "|| waiting"
        if func == "search_row":
            row = ordinal - 1
            if vals.get("column") is not None and (is_active or child_func == "who_attacks"):
                col = vals["column"]
            elif 0 <= row < len(snap):
                col = snap[row]
            else:
                col = None
            col_txt = f"column={col}" if col is not None and col >= 0 else "column=—"
            return f"search_row(row={row}) · frame {ordinal} · {col_txt} · {state}"
        if func == "make_steps":
            return f"make_steps(n={vals.get('n', getattr(self, 'n', None))}) · {state}"
        if func == "who_attacks":
            extra = ""
            if vals.get("a_row") is not None:
                extra = f" · a_row={vals['a_row']}, a_col={vals.get('a_col')}"
            return (f"who_attacks(board, row={vals.get('row')}, "
                    f"column={vals.get('column')}{extra}) · {state}")
        if func == "fixed_clash" and vals.get("pair"):
            pair = vals["pair"]
            return (f"fixed_clash() · pair=({pair[0] + 1},{pair[1] + 1}) vs "
                    f"({pair[2] + 1},{pair[3] + 1}) · {state}")
        title = CODE[func]["title"]
        if ordinal > 1:
            title += f" · frame {ordinal}"
        return f"{title} · {state}"

    def _draw_code(self, step, _peek_progress=1.0, _entering_keys=None, _animate_peeks=True):
        """PROTOTYPE (ui-alternative): nested recursion frames.

        The root frame sits at the top; each recursive child frame is
        indented and nested directly under the parent line that called
        it (with a connector arrow), so the audience always sees where
        execution currently sits in the stack. Ancestor frames are
        dimmed windows around their paused call line, with their frozen
        variables in the header. The deepest (active) frame shows its
        full code with the executing line highlighted. When the total
        height exceeds the canvas, the stack is bottom-anchored so the
        active frame stays visible and ancestors scroll off the top;
        on backtrack the child simply disappears and the parent (now
        active, full code) is revealed in place.
        The animation arguments are kept for caller compatibility and
        ignored: frames swap instantly, like the old active card.
        """
        canvas = self.code_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 60)
        height = max(canvas.winfo_height(), 60)
        pad = 8
        left = pad
        right = width - pad
        chips_bottom = pad + 30

        def char_width(font_size):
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

        # Fixed code size for this window size (nested view scrolls
        # instead of shrinking below the readable minimum).
        win_h = self.main_window.winfo_height()
        if win_h >= 1150:
            code_font_size = 16
        elif win_h >= 1000:
            code_font_size = 14
        elif win_h >= 760:
            code_font_size = FONT_MIN
        elif win_h >= 650:
            code_font_size = 10
        else:
            code_font_size = 9
        spacing = line_spacing_for(code_font_size)
        char_w = char_width(code_font_size)
        header_h = spacing + 10
        tone_colour = (TONE_COLOURS[step["tone"]] if step.get("tone")
                       else ACTIVE_ARROW_COL)
        hl_set = set(step.get("lines") or [])

        def wrapped_for(logical_rows, frame_left):
            available = max(12, int((right - frame_left - 64) / char_w))
            out = []
            for logical_row in logical_rows:
                wrap_width = max(10, available - logical_row["indent"])
                subs = textwrap.wrap(logical_row["text"], width=wrap_width,
                                     break_long_words=False, break_on_hyphens=False) or [""]
                out.append((logical_row, subs))
            return out

        # --- absent-function chips (same header row behaviour as before) ---
        # Drawn via draw_chips() at the end of each path, so a
        # bottom-anchored deep stack cannot paint over the chips.
        def draw_chips():
            _, _, represented = self._peek_list(step)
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

        # --- manual inspection: one full function card, as before ---
        if self.viewing is not None:
            front_function = self.viewing
            front_ordinal = self.view_ord or 1
            card_top = chips_bottom + 2
            card_bottom = height - pad
            card_height = max(80, card_bottom - card_top)
            fit_size, fit_spacing = FONT_MIN, line_spacing_for(FONT_MIN)
            for size in range(FONT_MAX, 7, -1):
                sp = line_spacing_for(size)
                cw = char_width(size)
                avail = max(12, int((right - left - 64) / cw))
                rows = 0
                for logical_row in self._code_rows(front_function):
                    wrap_width = max(10, avail - logical_row["indent"])
                    rows += max(1, len(textwrap.wrap(logical_row["text"], width=wrap_width,
                                                     break_long_words=False, break_on_hyphens=False)))
                if sp + 62 + rows * sp + 6 <= card_height:
                    fit_size, fit_spacing = size, sp
                    break
            fit_w = char_width(fit_size)
            canvas.create_rectangle(left, card_top, right, card_bottom,
                                    outline="#f08c00", width=3, fill="white")
            title = CODE[front_function]["title"]
            if front_function == "search_row" and front_ordinal > 1:
                title += f" · frame {front_ordinal}"
            canvas.create_text(left + 10, card_top + 6, text=title, anchor="nw",
                               font=("TkFixedFont", fit_size, "bold"), fill="#212529")
            banner_top = card_top + 6 + fit_spacing + 2
            canvas.create_rectangle(left + 6, banner_top, right - 6, banner_top + 20,
                                    fill="#ffe8cc", outline="#f08c00", width=1)
            canvas.create_text(
                left + 12, banner_top + 3,
                text=(f"Inspecting {self._short_name(front_function)}() · frame {front_ordinal} "
                      f"· not executing — Esc returns to live step"),
                anchor="nw", font=("TkFixedFont", 10, "bold"), fill="#7a3b00")
            code_top = banner_top + 24
            y = code_top
            for logical_row, subs in wrapped_for(self._code_rows(front_function), left):
                is_hl = any((front_function, number) in hl_set for number in logical_row["numbers"])
                for sub_index, sub_text in enumerate(subs):
                    if y + fit_spacing > card_bottom - 2:
                        break
                    if is_hl:
                        canvas.create_rectangle(left + 4, y - 2, right - 4, y + fit_spacing - 2,
                                                fill=HL_COLOUR, outline="")
                    if sub_index == 0:
                        canvas.create_text(left + 10, y, text=str(logical_row["start"]), anchor="nw",
                                           font=("TkFixedFont", max(9, fit_size - 2)), fill="#868e96")
                    canvas.create_text(left + 36 + logical_row["indent"] * fit_w, y, text=sub_text,
                                       anchor="nw", font=("TkFixedFont", fit_size), fill="#212529")
                    y += fit_spacing
            draw_chips()
            self._anim_id = None
            return

        # --- live nested frames ---
        chain = self._frame_chain(step)
        if not chain:
            return
        indent_step = 26
        child_gap = 10
        # Inline explanation for the active frame's highlighted line(s):
        # shown beside the line itself (or just under it when the code
        # leaves no room), so the audience never looks away from the code.
        ann_text = (step.get("why") or "").strip()
        ann_font_size = 11 if code_font_size >= 12 else max(9, code_font_size - 1)
        ann_spacing = line_spacing_for(ann_font_size)
        ann_char_w = char_width(ann_font_size)
        frames = []
        for index, (func, ordinal) in enumerate(chain):
            is_active = index == len(chain) - 1
            child_func = chain[index + 1][0] if not is_active else None
            logical = self._code_rows(func)
            paused_row = None
            if is_active:
                shown = logical
            else:
                paused = self._paused_line(func, ordinal, child_func, step)
                paused_idx = 0
                for j, logical_row in enumerate(logical):
                    if paused in logical_row["numbers"]:
                        paused_idx = j
                        break
                start_idx = max(0, paused_idx - 1)
                shown = logical[start_idx:paused_idx + 1]
                paused_row = shown[-1]
            frame_left = left + index * indent_step
            wrapped = wrapped_for(shown, frame_left)
            row_count = sum(len(subs) for _, subs in wrapped)
            ann = None
            if is_active and ann_text:
                hl_idx = [j for j, (lr, _subs) in enumerate(wrapped)
                          if any((func, number) in hl_set for number in lr["numbers"])]
                wrap_kw = dict(initial_indent="↳ ", subsequent_indent="  ",
                               break_long_words=False, break_on_hyphens=False)
                if hl_idx:
                    first_hl, last_hl = hl_idx[0], hl_idx[-1]
                    hl_subrows = sum(len(wrapped[j][1]) for j in hl_idx)
                    code_end_rel = 0
                    for j in hl_idx:
                        lr, subs = wrapped[j]
                        for sub_text in subs:
                            code_end_rel = max(code_end_rel, 36 + lr["indent"] * char_w
                                               + text_width(sub_text, code_font_size))
                    ann_x_rel = code_end_rel + 28
                    avail_w = (right - frame_left) - ann_x_rel - 14
                    if avail_w >= 300:
                        ann_lines = textwrap.wrap(
                            ann_text, width=max(20, int(avail_w / ann_char_w)), **wrap_kw) or [ann_text]
                        ann = {"mode": "beside", "lines": ann_lines, "x_rel": ann_x_rel,
                               "extra_h": max(0, len(ann_lines) * ann_spacing - hl_subrows * spacing),
                               "insert_after": last_hl}
                    else:
                        ann_x_rel = 36 + wrapped[first_hl][0]["indent"] * char_w
                        below_w = (right - frame_left) - ann_x_rel - 14
                        ann_lines = textwrap.wrap(
                            ann_text, width=max(20, int(below_w / ann_char_w)), **wrap_kw) or [ann_text]
                        ann = {"mode": "below", "lines": ann_lines, "x_rel": ann_x_rel,
                               "extra_h": len(ann_lines) * ann_spacing, "insert_after": last_hl}
                else:
                    below_w = (right - frame_left) - 36 - 14
                    ann_lines = textwrap.wrap(
                        ann_text, width=max(20, int(below_w / ann_char_w)), **wrap_kw) or [ann_text]
                    ann = {"mode": "below", "lines": ann_lines, "x_rel": 36,
                           "extra_h": len(ann_lines) * ann_spacing,
                           "insert_after": len(wrapped) - 1}
            own_h = header_h + row_count * spacing + (ann["extra_h"] if ann else 0) + 10
            frames.append({
                "func": func, "ordinal": ordinal, "is_active": is_active,
                "child_func": child_func, "left": frame_left, "wrapped": wrapped,
                "paused_row": paused_row, "own_h": own_h, "ann": ann,
                "header": self._frame_header(func, ordinal, is_active, child_func, step),
                "paused_y": None,
            })
        # Total height per frame includes everything nested inside it.
        total = 0
        for frame in reversed(frames):
            frame["total_h"] = frame["own_h"] + (total + child_gap if total else 0)
            total = frame["total_h"]
        area_top = chips_bottom + 2
        area_bottom = height - pad
        # Bottom-anchor when the stack overflows, so the active frame
        # (deepest, at the bottom) always stays in view.
        y = area_bottom - total if total > area_bottom - area_top else area_top
        for frame in frames:
            frame["top"] = y
            y += frame["own_h"] + child_gap

        # Frame boxes first, outermost -> innermost (containment nesting).
        for frame in frames:
            tag = self._tag(frame["func"], frame["ordinal"], "frame")
            frame["tag"] = tag
            if frame["is_active"]:
                fill, outline, width = "white", tone_colour, 3
            else:
                fill, outline, width = "#f8f9fa", "#adb5bd", 1
            # Clip scrolled-off tops at the stack area (below the chips).
            draw_top = max(frame["top"], area_top)
            canvas.create_rectangle(frame["left"], draw_top, right,
                                    frame["top"] + frame["total_h"],
                                    fill=fill, outline=outline, width=width, tags=(tag,))

        # Headers, code lines, paused-line markers.
        for frame in frames:
            func = frame["func"]
            tag = frame["tag"]
            header_size = code_font_size if frame["is_active"] else max(10, code_font_size - 1)
            if frame["top"] + 5 >= area_top:
                canvas.create_text(
                    frame["left"] + 10, frame["top"] + 5, text=frame["header"], anchor="nw",
                    font=("TkFixedFont", header_size, "bold"),
                    fill="#212529" if frame["is_active"] else "#495057", tags=(tag,))
            line_y = frame["top"] + header_h + 2
            ann_first_hl_y = None
            ann_insert_y = None
            for logical_index, (logical_row, subs) in enumerate(frame["wrapped"]):
                is_paused = frame["paused_row"] is logical_row
                is_hl = frame["is_active"] and any(
                    (func, number) in hl_set for number in logical_row["numbers"])
                if is_hl and ann_first_hl_y is None:
                    ann_first_hl_y = line_y
                for sub_index, sub_text in enumerate(subs):
                    if sub_index == 0 and is_paused:
                        frame["paused_y"] = line_y
                    if line_y >= area_top:
                        if is_hl:
                            canvas.create_rectangle(frame["left"] + 4, line_y - 2, right - 4,
                                                    line_y + spacing - 2, fill=HL_COLOUR, outline="",
                                                    tags=(tag,))
                        elif is_paused:
                            canvas.create_rectangle(frame["left"] + 4, line_y - 2, right - 4,
                                                    line_y + spacing - 2, fill=WATCH_CHANGED, outline="",
                                                    tags=(tag,))
                        for indent_level in range(1, logical_row["indent"] // 2 + 1):
                            guide_x = frame["left"] + 36 + indent_level * 2 * char_w - 3
                            canvas.create_line(guide_x, line_y - 2, guide_x, line_y + spacing - 2,
                                               fill="#ced4da", width=1)
                        if sub_index == 0:
                            canvas.create_text(frame["left"] + 10, line_y, text=str(logical_row["start"]),
                                               anchor="nw", font=("TkFixedFont", max(9, code_font_size - 2)),
                                               fill="#868e96", tags=(tag,))
                        canvas.create_text(
                            frame["left"] + 36 + logical_row["indent"] * char_w, line_y,
                            text=sub_text, anchor="nw",
                            font=("TkFixedFont", code_font_size, "bold" if is_paused else "normal"),
                            fill="#212529" if (frame["is_active"] or is_paused) else "#495057",
                            tags=(tag,))
                    line_y += spacing
                if frame["ann"] and logical_index == frame["ann"]["insert_after"]:
                    ann_insert_y = line_y
                    line_y += frame["ann"]["extra_h"]
            if (frame["paused_row"] is not None and frame["child_func"]
                    and frame["paused_y"] is not None and frame["paused_y"] >= area_top):
                canvas.create_text(
                    right - 10, frame["paused_y"], anchor="ne",
                    text=f"|| paused ↓ {self._short_name(frame['child_func'])}()",
                    font=("TkFixedFont", 9, "bold"), fill="#868e96", tags=(tag,))
            # Inline explanation beside (or under) the highlighted line(s).
            ann = frame["ann"]
            if ann:
                if ann["mode"] == "beside":
                    ay = ann_first_hl_y
                    if ay is not None and ay >= area_top:
                        ax = frame["left"] + ann["x_rel"]
                        canvas.create_rectangle(
                            ax - 8, ay - 3, right - 6,
                            ay + len(ann["lines"]) * ann_spacing + 2,
                            fill="#e7f5ff", outline=tone_colour, width=1, tags=(tag,))
                        for ann_index, ann_line in enumerate(ann["lines"]):
                            canvas.create_text(
                                ax, ay + ann_index * ann_spacing, anchor="nw", text=ann_line,
                                font=("TkFixedFont", ann_font_size), fill="#212529", tags=(tag,))
                else:
                    ay = ann_insert_y
                    if ay is not None and ay >= area_top:
                        ax = frame["left"] + ann["x_rel"]
                        canvas.create_rectangle(
                            ax - 10, ay - 2, ax - 6, ay + len(ann["lines"]) * ann_spacing - 2,
                            fill=tone_colour, outline="", tags=(tag,))
                        for ann_index, ann_line in enumerate(ann["lines"]):
                            canvas.create_text(
                                ax, ay + ann_index * ann_spacing, anchor="nw", text=ann_line,
                                font=("TkFixedFont", ann_font_size), fill="#343a40", tags=(tag,))

        # Connector arrows from each paused call line down to its child.
        for index in range(1, len(frames)):
            parent = frames[index - 1]
            child = frames[index]
            if parent["paused_y"] is None:
                continue
            arrow_x = child["left"] - indent_step // 2
            start_y = parent["paused_y"] + spacing // 2
            end_y = child["top"] - 1
            if start_y < area_top:
                continue
            canvas.create_line(arrow_x, start_y, arrow_x, end_y, fill="#868e96", width=2)
            canvas.create_polygon(arrow_x - 4, end_y - 6, arrow_x + 4, end_y - 6, arrow_x, end_y,
                                  fill="#868e96", outline="")
        draw_chips()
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
