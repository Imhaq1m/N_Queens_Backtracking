"""Theory N-Queens visualizer (the screen part of the theory half).

Run it with:  python3 visual_gui.py

What you see
------------
Left side:  the chessboard (canvas). Blue Q = a queen the search placed,
            orange F = a fixed queen, pink square = attacked.
Right side: one box per function that produced the steps, each showing
            real code from that function. Lines inside a for/if block are indented
            (2 spaces per level; else/return dedents), so block scope is visible.
            The box responsible for the current step
            glows (same colour as the board square outline), the exact
            code line is highlighted yellow, and arrows show
            which function called which, with argument labels.
Variables:  a live watch panel freezes each variable's current value at
            the highlighted line (— = not assigned yet in this frame);
            values changed by the current step are highlighted.
Below:      a "function > line - why" sentence explains what that line
            just did to the board.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next finished
board). Keyboard: Right arrow = Next, Left arrow = Undo, Space = play/pause.

How the code is organised
-------------------------
solver.py     does the searching and counting (no screen code at all).
This file     only plays back steps. build_steps() runs the search ONCE,
              records every event as a step dict, and returns the list.
              The buttons then just move an index (self.current_step_index) through
              that list and redraw. That is why Undo is easy: showing
              an earlier step is just drawing step current_step_index - 1.
"""

import tkinter as tk
from tkinter import ttk, messagebox

from solver import NQueensSolver


# The six functions that actually produce the steps, as boxes on the
# right. These are NOT all of solver.py: solve_all/trace/format_board
# never run in this GUI (build_steps/search_from_row below do the searching here).
# Lines are real code copied from the functions named in each title
# (parse_fixed and find_attacker from this file, __init__ and
# _fixed_conflict from solver.py, build_steps and search_from_row from
# this file). Only the lines that matter for the search are shown, long
# lines are wrapped onto a continuation row, and the indent is compressed
# to 2 spaces per level so the code fits the boxes. Lines are locally
# numbered from 1 inside each box. Each step records which
# function was responsible ("responsible_function_name"), which lines to highlight ("highlighted_code_lines",
# as (function_name, local_number) pairs), the call stack ("call_stack"), the active
# call arrow ("active_call_arrow") and the recursion depth ("recursion_depth").
# Each step also freezes the variables in scope at that line into
# "variable_values" (board_size / fixed_queens_by_row always; row / column /
# attacker only inside a search frame), so the GUI can watch live values.
FUNCTION_BOXES = {
    "parse_fixed": {
        "title": "parse_fixed(text, board_size)",
        "code_lines": [
            "text = (text or \"\").strip()",
            "if not text:",
            "  return {}",
            "fixed_queens_by_row = {}",
            "for entry_text in text.split(\",\"):",
            "  entry_text = entry_text.strip()",
            "  typed_row_number_text,",
            "  typed_column_number_text =",
            "    entry_text.split(\":\", 1)",
            "  row_index = int(typed_row_number_text.strip())",
            "    - 1",
            "  column_index = int(typed_column_number_text.strip())",
            "    - 1",
            "  fixed_queens_by_row[row_index] = column_index",
            "return fixed_queens_by_row",
        ],
    },
    "__init__": {
        "title": "NQueensSolver(board_size, fixed)",
        "code_lines": [
            "if board_size < 1:",
            "  raise ValueError(\"N must be >= 1\")",
            "self.board_size = board_size",
            "self.fixed_queens_by_row = {}",
            "for row_index, column_index in",
            "  fixed_queen_pairs:",
            "  if not (0 <= row_index < board_size",
            "    and 0 <= column_index < board_size):",
            "  self.fixed_queens_by_row[row_index] =",
            "    column_index",
            "self.search_node_count = 0",
            "self.solutions = []",
        ],
    },
    "_fixed_conflict": {
        "title": "_fixed_conflict()",
        "code_lines": [
            "for row, column in",
            "  self.fixed_queens_by_row.items():",
            "  if (column in used_columns",
            "    or (row - column) in used_down_diagonals",
            "    or (row + column) in used_up_diagonals):",
            "    return True",
            "  used_columns.add(column)",
            "  used_down_diagonals.add(row - column)",
            "  used_up_diagonals.add(row + column)",
            "return False",
        ],
    },
    "build_steps": {
        "title": "build_steps(board_size, fixed)",
        "code_lines": [
            "solver = NQueensSolver(board_size,",
            "  fixed)",
            "if solver._fixed_conflict():",
            "board = [-1] * board_size",
            "for row, column in fixed.items():",
            "  board[row] = column",
            "search_from_row(0)",
        ],
    },
    "search_from_row": {
        "title": "search_from_row(row)",
        "code_lines": [
            "if row == board_size:",
            "if row in fixed:",
            "  column = fixed[row]",
            "  return search_from_row(row + 1)",
            "for column in range(board_size):",
            "  attacker = find_attacker(board, row, column)",
            "  if attacker:",
            "    continue",
            "  board[row] = column",
            "  tape_limit_reached = search_from_row(row + 1)",
            "  board[row] = -1",
        ],
    },
    "find_attacker": {
        "title": "find_attacker(board, row, column)",
        "code_lines": [
            "for attacker_row, attacker_column in",
            "  enumerate(board):",
            "  if attacker_row == row or",
            "    attacker_column < 0:",
            "    continue",
            "  if attacker_column == column:",
            "    return (attacker_row, attacker_column,",
            "      \"column\")",
            "  if abs(row - attacker_row) ==",
            "      abs(column - attacker_column):",
            "    return (attacker_row, attacker_column,",
            "      \"diagonal\")",
            "return None",
        ],
    },
}

# Short display name used in the explanation prefix, e.g. "search_from_row() > 6 - ...".
FUNCTION_DISPLAY_NAMES = {
    "parse_fixed": "parse_fixed()",
    "__init__": "NQueensSolver.__init__()",
    "_fixed_conflict": "_fixed_conflict()",
    "build_steps": "build_steps()",
    "search_from_row": "search_from_row()",
    "find_attacker": "find_attacker()",
}

# These run only while loading a problem (before the tape exists), so
# during playback they stay dimmed/tagged instead of pretending to run.
# Exception: _fixed_conflict owns the "fixed queens clash" step.
SETUP_ONLY_FUNCTIONS = {"parse_fixed", "__init__", "_fixed_conflict"}

# Where each box sits in the 3-col x 2-row grid (row, col). "search_from_row" is the
# hub (centre-bottom), so every arrow travels a short corridor.
FUNCTION_BOX_GRID_POSITIONS = {
    "parse_fixed": (0, 0),
    "build_steps": (0, 1),
    "_fixed_conflict": (0, 2),
    "__init__": (1, 0),
    "search_from_row": (1, 1),
    "find_attacker": (1, 2),
}

# Static call/data edges between boxes: (sender, receiver, arg label,
# dashed?). Dashed = Load-only handoff, never active during playback.
# No return arrows: the glow receding to the caller shows the return.
FUNCTION_CALL_ARROWS = [
    ("parse_fixed", "build_steps", "fixed", True),
    ("build_steps", "__init__", "board_size, fixed", True),
    ("build_steps", "_fixed_conflict", "()", False),
    ("build_steps", "search_from_row", "row=0", False),
    ("search_from_row", "search_from_row", "row+1", False),
    ("search_from_row", "find_attacker", "board, row, col", False),
]

# Colours.
HIGHLIGHTED_LINE_COLOUR, HIGHLIGHTED_LINE_TEXT_COLOUR = "#ffe066", "#000000"          # yellow highlight for running line
LIGHT_CHECKERBOARD_SQUARE_COLOUR, DARK_CHECKERBOARD_SQUARE_COLOUR = "#f1f3f5", "#dee2e6"      # the two checkerboard square colours
ATTACKED_LIGHT_SQUARE_COLOUR, ATTACKED_DARK_SQUARE_COLOUR = "#ffe3e3", "#ffc9c9"        # pink for attacked squares
QUEEN_MARKER_COLOUR, FIXED_QUEEN_MARKER_COLOUR = "#228be6", "#f76707"          # blue queen, orange fixed queen
# Outline colour per step tone: green = placed/kept, red = skipped/bad,
# orange = taken away (undo), purple = finished solution.
STEP_TONE_COLOURS = {"valid": "#2f9e44", "blocked": "#e03131", "undo": "#f08c00", "solution": "#7048e8"}
# Function-panel colours. Tkinter Canvas has no blur, so "glow" is a
# thick pale outer outline plus a solid inner one (see _draw_functions).
DIMMED_FUNCTION_OUTLINE_COLOUR = "#64748b"            # slate: call-stack ancestors / secondary lines
INACTIVE_FUNCTION_OUTLINE_COLOUR = "#ced4da"       # light grey outline for idle boxes
SETUP_FUNCTION_FILL_COLOUR = "#f1f3f5"     # dim fill for Load-only setup boxes
STATIC_CALL_ARROW_COLOUR = "#adb5bd"           # faint static arrows
ACTIVE_CALL_ARROW_DEFAULT_COLOUR = "#228be6"    # active arrow when the step has no tone

# Variable watch panel: one row per tracked value, laid out in two blocks
# (even rows left, odd rows right). Each row's text comes from the step's
# frozen "variable_values" (plus the step's board/counters) via
# _format_variable_watch(); a row whose text differs from the previous
# step's is highlighted, so the audience sees exactly what this step changed.
VARIABLE_WATCH_ROWS = [
    ("board_size_fixed", "board_size / fixed_queens_by_row"),
    ("board", "board[row] = column"),
    ("row", "row"),
    ("column", "column"),
    ("attacker", "attacker"),
    ("attacking_pair", "attacking_pair"),
    ("row_searches_entered", "row_searches_entered"),
    ("skipped_squares_count", "skipped_squares_count"),
    ("solutions_found_so_far", "solutions_found_so_far"),
]
VARIABLE_WATCH_CHANGED_COLOUR = "#fff3bf"   # pale yellow: value changed by this step


def parse_fixed(text, board_size):
    """Parse GUI text like '1:1, 2:3' into {row: column} for the solver.

    People type 1-based numbers (row:col, starting at 1), but the solver
    uses 0-based numbers, so we subtract 1 from each number.
    Example: '1:2' -> {0: 1} (first row, second column).
    """
    text = (text or "").strip()
    if not text:
        return {}

    fixed_queens_by_row = {}
    for entry_text in text.split(","):
        entry_text = entry_text.strip()
        if not entry_text:
            continue
        if ":" not in entry_text:
            raise ValueError(f"bad fixed entry '{entry_text}', use row:col in 1..{board_size}")
        typed_row_number_text, typed_column_number_text = entry_text.split(":", 1)
        row_index = int(typed_row_number_text.strip()) - 1
        column_index = int(typed_column_number_text.strip()) - 1
        if not (0 <= row_index < board_size and 0 <= column_index < board_size):
            raise ValueError(f"fixed ({row_index + 1}:{column_index + 1}) out of 1..{board_size} for N={board_size}")
        if row_index in fixed_queens_by_row:
            raise ValueError(f"two fixed queens in row {row_index + 1}; only one per row")
        fixed_queens_by_row[row_index] = column_index
    return fixed_queens_by_row


def find_attacker(board, row, column):
    """First queen that attacks square (row, column), or None if it is safe.

    Returns (attacker_row, attacker_column, "column" or "diagonal").
    The queen in the same row is ignored: the search guarantees one
    queen per row, so (row, column) can never clash with its own row.
    """
    for attacker_row, attacker_column in enumerate(board):
        if attacker_row == row or attacker_column < 0:
            continue
        if attacker_column == column:
            return (attacker_row, attacker_column, "column")
        if abs(row - attacker_row) == abs(column - attacker_column):
            return (attacker_row, attacker_column, "diagonal")
    return None


def build_steps(board_size, fixed, show_skipped_squares=True, maximum_steps_to_record=30000):
    """Run the search once and record every event as one step.

    Returns (recorded_steps, tape_was_truncated).

    Each step is a dict the GUI can draw without knowing anything about
    the search:
      label, why   short title + plain-English explanation
      responsible_function_name           function responsible for this step (box that glows)
      highlighted_code_lines        [(responsible_function_name, local_line), ...] code highlighted_code_lines to highlight
      call_stack        call call_stack main_window->active; call_stack[-1] == responsible_function_name (dim glow)
      active_call_arrow         (sender, receiver, arg_label) active arrow, or None
      recursion_depth        live search_from_row() frames incl. current, or None when search_from_row not active
      board        snapshot of the board at that moment (board[row]=col)
      highlighted_cell         square the step is about (or None)
      step_tone         "valid"/"blocked"/"undo"/"solution" outline colour (or None)
      attack_link         (r, c, attacker_r, attacker_c) for the red clash line
      row_searches_entered / skipped_squares_count / solutions_found_so_far
                          counters at that moment
      variable_values     variables in scope at the highlighted line (a copy):
                          board_size + fixed_queens_by_row always, plus row /
                          column / attacker inside a search frame, and
                          attacking_pair on the fixed-clash step
    recorded_steps[0] is always the starting board. `maximum_steps_to_record` stops recording after
    that many recorded_steps so huge boards cannot freeze the window.
    """
    solver = NQueensSolver(board_size, fixed)

    # Special case: the fixed queens attack each other. No search runs;
    # the tape is just "start" plus one red explanation step.
    if solver._fixed_conflict():
        board = [-1] * board_size
        for row, column in fixed.items():
            board[row] = column

        # Find one attacking pair, so the GUI can draw the red attack_link line.
        attacking_pair = None
        rows_with_fixed_queens = sorted(fixed)
        for first_fixed_index in range(len(rows_with_fixed_queens)):
            for second_fixed_index in range(first_fixed_index + 1, len(rows_with_fixed_queens)):
                first_fixed_row, first_fixed_column = rows_with_fixed_queens[first_fixed_index], fixed[rows_with_fixed_queens[first_fixed_index]]
                second_fixed_row, second_fixed_column = rows_with_fixed_queens[second_fixed_index], fixed[rows_with_fixed_queens[second_fixed_index]]
                if first_fixed_column == second_fixed_column or abs(first_fixed_row - second_fixed_row) == abs(first_fixed_column - second_fixed_column):
                    attacking_pair = (first_fixed_row, first_fixed_column, second_fixed_row, second_fixed_column)
                    break
            if attacking_pair:
                break

        recorded_steps = [{
            "label": "start: empty board, enter row 1",
            "why": "Nothing placed yet. search_from_row(row 1) starts, row_searches_entered += 1. "
                   "Blue Q = queen, orange F = fixed queen.",
            "responsible_function_name": "build_steps",
            "highlighted_code_lines": [("build_steps", 1), ("build_steps", 2), ("build_steps", 3)],
            "call_stack": ["build_steps"], "active_call_arrow": None, "recursion_depth": None,
            "board_snapshot": board,
            "highlighted_cell": None, "step_tone": None, "attack_link": None,
            "row_searches_entered": 0, "skipped_squares_count": 0, "solutions_found_so_far": 0,
            "variable_values": {"board_size": board_size, "fixed_queens_by_row": dict(fixed)},
        }]
        recorded_steps.append({
            "label": "fixed queens attack each other -> 0 solutions",
            "why": "Pre-check fails: two F share a column/diagonal "
                   "(the same attack idea search_from_row() checks). Board frozen, search never starts.",
            "responsible_function_name": "_fixed_conflict",
            "highlighted_code_lines": [("_fixed_conflict", 3), ("_fixed_conflict", 4), ("_fixed_conflict", 5), ("_fixed_conflict", 6)],
            "call_stack": ["build_steps", "_fixed_conflict"],
            "active_call_arrow": ("build_steps", "_fixed_conflict", "()"), "recursion_depth": None,
            "board_snapshot": board,
            "highlighted_cell": (attacking_pair[0], attacking_pair[1]) if attacking_pair else None,
            "step_tone": "blocked", "attack_link": attacking_pair,
            "row_searches_entered": 0, "skipped_squares_count": 0, "solutions_found_so_far": 0,
            "variable_values": {"board_size": board_size, "fixed_queens_by_row": dict(fixed),
                                "attacking_pair": attacking_pair},
        })
        return recorded_steps, False

    # Normal case: record the whole search as a tape of steps.
    board = [-1] * board_size
    for row, column in fixed.items():
        board[row] = column

    recorded_steps = []
    row_searches_entered = 0     # how many rows the search has entered
    skipped_squares_count = 0  # how many attacked squares it has skipped
    solutions_found = 0

    def record_step(label, why, responsible_function_name, highlighted_code_lines, call_stack, active_call_arrow=None, recursion_depth=None,
            highlighted_cell=None, step_tone=None, attack_link=None, board_to_snapshot=None, variable_values=None):
        """Append one step, freezing board + counters + call state into it.

        responsible_function_name/highlighted_code_lines/call_stack/active_call_arrow/recursion_depth describe the call situation at this
        event, so the GUI can glow the right box, highlight the right
        code line(s), light the active arrow, and show recursion_depth -
        all recorded now, so Undo just redraws an earlier step.
        Invariant: call_stack[-1] == responsible_function_name ("highlighted_code_lines" may also name a secondary
        function whose line is highlighted, e.g. find_attacker just
        returned None on a "place" step).
        """
        nonlocal row_searches_entered, skipped_squares_count, solutions_found
        if board_to_snapshot is None:
            board_snapshot = list(board)
        else:
            board_snapshot = list(board_to_snapshot)
        # Freeze the variables in scope at this line for the watch panel.
        # board_size / fixed_queens_by_row always exist in build_steps();
        # row / column / attacker are added by the caller only when the
        # search frame actually holds them (missing key = "not assigned").
        watch_values = {"board_size": board_size, "fixed_queens_by_row": dict(fixed)}
        if variable_values:
            watch_values.update(variable_values)
        recorded_steps.append({
            "label": label,
            "why": why,
            "responsible_function_name": responsible_function_name,
            "highlighted_code_lines": highlighted_code_lines,
            "call_stack": call_stack,
            "active_call_arrow": active_call_arrow,
            "recursion_depth": recursion_depth,
            "board_snapshot": board_snapshot,
            "highlighted_cell": highlighted_cell,
            "step_tone": step_tone,
            "attack_link": attack_link,
            "row_searches_entered": row_searches_entered,
            "skipped_squares_count": skipped_squares_count,
            "solutions_found_so_far": solutions_found,
            "variable_values": watch_values,
        })

    record_step("start: empty board, enter row 1",
        "Nothing placed yet. search_from_row(row 1) starts, row_searches_entered += 1. "
        "Blue Q = queen, orange F = fixed queen; pink = attacked.",
        "build_steps", [("build_steps", 1), ("build_steps", 2), ("build_steps", 7)],
        ["build_steps"], active_call_arrow=("build_steps", "search_from_row", "row=0"),
        variable_values={"row": 0})

    tape_was_truncated = False

    def search_from_row(row):
        """Search from `row` downwards, recording steps along the way.

        Returns True only as a "tape is full, stop recording" signal.
        """
        nonlocal row_searches_entered, skipped_squares_count, solutions_found
        row_searches_entered += 1
        if len(recorded_steps) >= maximum_steps_to_record:
            return True

        # Past the last row: this board is a complete solution. Save a
        # snapshot, then return so the caller tries the next column.
        if row == board_size:
            solutions_found += 1
            record_step(f"solution #{solutions_found} found",
                "'past the last row' is true: every row has one safe queen, "
                "so save this board, then unwind and keep searching.",
                "search_from_row", [("search_from_row", 1)], ["build_steps", "search_from_row"],
                recursion_depth=row + 1, step_tone="solution", board_to_snapshot=board.copy(),
                variable_values={"row": row})
            return len(recorded_steps) >= maximum_steps_to_record

        # Fixed row: the queen stays; just record it and go deeper.
        if row in fixed:
            column = fixed[row]
            record_step(f"fixed row {row + 1}: keep F at col {column + 1}",
                "'fixed queen' line hits: F stays, nothing new blocked, "
                f"search_from_row(row {row + 2}) next.",
                "search_from_row", [("search_from_row", 2), ("search_from_row", 3), ("search_from_row", 4)], ["build_steps", "search_from_row"],
                active_call_arrow=("search_from_row", "search_from_row", "row+1"), recursion_depth=row + 1,
                highlighted_cell=(row, column), step_tone="valid",
                variable_values={"row": row, "column": column})
            return search_from_row(row + 1)

        # Try every column in this row, left to right.
        for column in range(board_size):
            attacker = find_attacker(board, row, column)
            if attacker:
                # Attacked square: count it, optionally record a red
                # "skip" step with a attack_link to the attacking queen.
                skipped_squares_count += 1
                if show_skipped_squares:
                    attacker_row, attacker_column, kind = attacker
                    if kind == "column":
                        attack_text = "same column"
                        find_attacker_lines = [("find_attacker", 6), ("find_attacker", 7), ("find_attacker", 8)]
                    else:
                        attack_text = "diagonal"
                        find_attacker_lines = [("find_attacker", 9), ("find_attacker", 10), ("find_attacker", 11), ("find_attacker", 12)]
                    record_step(f"skip row {row + 1} col {column + 1}: attacked ({kind})",
                        f"A queen here would be attacked by row {attacker_row + 1}/col {attacker_column + 1} "
                        f"({attack_text}). "
                        "The red line shows the clash -> try the next column.",
                        "find_attacker",
                        [("search_from_row", 6), *find_attacker_lines,
                         ("search_from_row", 7), ("search_from_row", 8)],
                        ["build_steps", "search_from_row", "find_attacker"],
                        active_call_arrow=("search_from_row", "find_attacker", "board, row, col"),
                        recursion_depth=row + 1, highlighted_cell=(row, column), step_tone="blocked",
                        attack_link=(row, column, attacker_row, attacker_column),
                        variable_values={"row": row, "column": column, "attacker": attacker})
                    if len(recorded_steps) >= maximum_steps_to_record:
                        return True
                continue

            # Safe square: place the queen, search the next row, undo.
            board[row] = column
            record_step(f"place queen row {row + 1} col {column + 1}",
                f"Column {column + 1} is safe: 'put queen here' draws Q and its column "
                f"and diagonals turn pink; then search_from_row(row {row + 2}) goes one step deeper.",
                "search_from_row",
                [("search_from_row", 9), ("search_from_row", 10), ("find_attacker", 13)],
                ["build_steps", "search_from_row"],
                active_call_arrow=("search_from_row", "search_from_row", "row+1"), recursion_depth=row + 1,
                highlighted_cell=(row, column), step_tone="valid",
                variable_values={"row": row, "column": column, "attacker": None})
            if len(recorded_steps) >= maximum_steps_to_record:
                return True

            tape_limit_reached = search_from_row(row + 1)

            board[row] = -1
            record_step(f"backtrack: remove row {row + 1}",
                "Nothing below worked (or all of it was explored), so 'take queen "
                "away' erases this Q and unblocks its column; "
                "the loop tries the next column.",
                "search_from_row", [("search_from_row", 11)], ["build_steps", "search_from_row"],
                recursion_depth=row + 1, highlighted_cell=(row, column), step_tone="undo",
                variable_values={"row": row, "column": column, "attacker": None})
            if tape_limit_reached or len(recorded_steps) >= maximum_steps_to_record:
                return True
        return False

    search_from_row(0)
    if len(recorded_steps) >= maximum_steps_to_record:
        tape_was_truncated = True
    return recorded_steps, tape_was_truncated


class NQueensGUI:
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
        self.recorded_steps = []
        self.current_step_index = 0
        self.step_tape_was_truncated = False
        self.board_size = 4
        self.fixed_queens_by_row = {}

        # ---- Top controls, row 1: board size N and fixed queens ----
        first_controls_frame = ttk.Frame(main_window, padding=(8, 8, 8, 0))
        first_controls_frame.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(first_controls_frame, text="N (rows = cols):").pack(side="left")
        self.board_size_var = tk.IntVar(value=4)
        ttk.Spinbox(first_controls_frame, from_=1, to=8, width=3,
                    textvariable=self.board_size_var).pack(side="left", padx=4)
        ttk.Label(first_controls_frame, text="fixed (row:col)").pack(side="left", padx=(8, 2))
        self.fixed_queens_text_var = tk.StringVar(value="")
        ttk.Entry(first_controls_frame, width=12, textvariable=self.fixed_queens_text_var).pack(side="left")
        ttk.Button(first_controls_frame, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls, row 2: what to show + playback speed ----
        second_controls_frame = ttk.Frame(main_window, padding=(8, 4, 8, 0))
        second_controls_frame.pack(fill="x")
        self.show_skipped_squares_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(second_controls_frame, text="show skipped squares",
                        variable=self.show_skipped_squares_var).pack(side="left", padx=(0, 6))
        self.show_attacks_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(second_controls_frame, text="show attacks", variable=self.show_attacks_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(second_controls_frame, text="delay ms").pack(side="left", padx=(10, 2))
        self.playback_delay_milliseconds_var = tk.IntVar(value=300)
        ttk.Scale(second_controls_frame, from_=30, to=1000, variable=self.playback_delay_milliseconds_var,
                  orient="horizontal", length=100).pack(side="left")

        # ---- Middle: board on the left, function panel on the right ----
        middle_area_frame = ttk.Frame(main_window, padding=8)
        middle_area_frame.pack(fill="both", expand=True)
        middle_area_frame.columnconfigure(0, weight=2)
        middle_area_frame.columnconfigure(1, weight=3)
        middle_area_frame.rowconfigure(0, weight=1)

        board_area_frame = ttk.Frame(middle_area_frame)
        board_area_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.board_canvas = tk.Canvas(board_area_frame, highlightthickness=0, bg=main_window.cget("bg"))
        self.board_canvas.pack(fill="both", expand=True)
        # Redraw whenever the window is resized.
        self.board_canvas.bind("<Configure>", lambda event: self._render())
        self._build_legend(board_area_frame)

        # The function panel is ONE canvas: boxes, code, highlight
        # bands and arrows between boxes cannot be drawn with Labels.
        function_panel_frame = ttk.LabelFrame(middle_area_frame, text="Functions (live)", padding=8)
        function_panel_frame.grid(row=0, column=1, sticky="nsew")
        self.function_panel_canvas = tk.Canvas(function_panel_frame, highlightthickness=0,
                                   bg=main_window.cget("bg"))
        self.function_panel_canvas.pack(fill="both", expand=True)
        self.function_panel_canvas.bind("<Configure>", lambda event: self._render())

        # ---- Variable watch: full width, below board + functions ----
        # One cell per VARIABLE_WATCH_ROWS entry (name left, value right of
        # it). _update_variable_watch() fills the values from the current
        # step's frozen variable_values and highlights what this step changed.
        self.variable_watch_default_bg = main_window.cget("bg")
        variables_frame = ttk.LabelFrame(main_window, text="Variables (live watch)", padding=(8, 4, 8, 4))
        variables_frame.pack(fill="x", padx=8, pady=(0, 2))
        variables_frame.columnconfigure(1, weight=1)
        variables_frame.columnconfigure(3, weight=1)
        self.variable_value_labels = {}
        for row_index, (row_id, row_label) in enumerate(VARIABLE_WATCH_ROWS):
            grid_row = row_index // 2
            label_column = 0 if row_index % 2 == 0 else 2
            tk.Label(variables_frame, text=row_label + " =", anchor="e",
                     font=("TkFixedFont", 9, "bold"), bg=self.variable_watch_default_bg).grid(
                         row=grid_row, column=label_column, sticky="e", padx=(8, 2))
            value_label = tk.Label(variables_frame, text="—", anchor="w", justify="left",
                                   font=("TkFixedFont", 9), bg=self.variable_watch_default_bg,
                                   relief="sunken", borderwidth=1, padx=4, wraplength=560)
            value_label.grid(row=grid_row, column=label_column + 1, sticky="ew", padx=(0, 8), pady=1)
            self.variable_value_labels[row_id] = value_label
        tk.Label(variables_frame,
                 text="highlighted = changed by this step · — = not assigned yet in this frame · "
                      "row/col shown 1-based as on the board (the code counts from 0)",
                 anchor="w", font=("TkFixedFont", 8), fg="#868e96",
                 bg=self.variable_watch_default_bg).grid(
                     row=(len(VARIABLE_WATCH_ROWS) + 1) // 2, column=0, columnspan=4, sticky="w", padx=8)

        # ---- Explanation strip: full width, below board + functions + variables ----
        explanation_strip_frame = ttk.Frame(main_window, padding=(8, 2, 8, 0))
        explanation_strip_frame.pack(fill="x")
        explanation_strip_frame.columnconfigure(0, weight=1)
        explanation_strip_frame.rowconfigure(0, weight=1)
        self.explanation_label = tk.Label(explanation_strip_frame, text="", anchor="nw", justify="left",
                            font=("TkDefaultFont", 10), height=2)
        self.explanation_label.grid(row=0, column=0, sticky="nsew")
        self.counters_label = tk.Label(explanation_strip_frame, text="", anchor="ne", justify="right",
                              font=("TkFixedFont", 9))
        self.counters_label.grid(row=0, column=1, sticky="ne", padx=(12, 0))
        # Keep the explanation wrapped to the space left beside counters.
        explanation_strip_frame.bind("<Configure>",
                   lambda event: self.explanation_label.config(
                       wraplength=max(200, event.width
                                      - self.counters_label.winfo_width() - 24)))

        # One status line under everything: "step 3/78 | place queen ...".
        self.status_label = ttk.Label(main_window, text="", padding=4)
        self.status_label.pack()

        # ---- Bottom transport buttons (same in both GUIs) ----
        transport_buttons_frame = ttk.Frame(main_window, padding=(8, 2, 8, 10))
        transport_buttons_frame.pack()
        transport_button_definitions = (
            ("Continue", self.on_continue),
            ("Pause", self.on_pause),
            ("Next", self.on_next),
            ("Undo", self.on_undo),
            ("Restart", self.on_restart),
            ("Skip to result", self.on_end),
            ("Another solution", self.on_solution),
        )
        for button_label, button_command_function in transport_button_definitions:
            ttk.Button(transport_buttons_frame, text=button_label, command=button_command_function).pack(side="left", padx=4)

        # Keyboard shortcuts. A lambda here just means "small anonymous
        # function that ignores the key event and calls our method".
        main_window.bind("<Right>", lambda event: self.on_next())
        main_window.bind("<Left>", lambda event: self.on_undo())
        main_window.bind("<space>", lambda event: self.on_pause() if self.is_playing else self.on_continue())

        self.reload()

    def _build_legend(self, parent):
        """Small colour key under the board: blue=queen, orange=fixed, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        items = [(QUEEN_MARKER_COLOUR, "queen"), (FIXED_QUEEN_MARKER_COLOUR, "fixed queen"),
                 (ATTACKED_DARK_SQUARE_COLOUR, "attacked"), (DARK_CHECKERBOARD_SQUARE_COLOUR, "free")]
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
            board_size = int(self.board_size_var.get())
            fixed_queens_by_row = parse_fixed(self.fixed_queens_text_var.get(), board_size)
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return
        # The window is not meant for huge boards (see experiment.py).
        if board_size > 8:
            messagebox.showwarning("Big N", "GUI is capped at N<=8; use experiment.py for N=9..10.")
            return
        self.board_size, self.fixed_queens_by_row = board_size, fixed_queens_by_row
        self.recorded_steps, self.step_tape_was_truncated = build_steps(board_size, fixed_queens_by_row, self.show_skipped_squares_var.get())
        self.current_step_index = 0
        self._render()

    # ----- drawing the chessboard on the canvas -----
    def _draw_board(self):
        """Draw the current step's board: squares, queens, clash line, outline."""
        step = self.recorded_steps[self.current_step_index]
        board_snapshot = step["board_snapshot"]
        board_size = self.board_size
        canvas = self.board_canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        canvas_width_pixels = max(canvas.winfo_width(), 60)
        canvas_height_pixels = max(canvas.winfo_height(), 60)
        canvas_margin_pixels = 24
        square_size_pixels = max(14, min(canvas_width_pixels - canvas_margin_pixels, canvas_height_pixels - canvas_margin_pixels) // board_size)
        # Top-left corner of the board_snapshot, centred inside the canvas.
        board_left_x = canvas_margin_pixels + max(0, (canvas_width_pixels - canvas_margin_pixels - square_size_pixels * board_size) // 2)
        board_top_y = canvas_margin_pixels + max(0, (canvas_height_pixels - canvas_margin_pixels - square_size_pixels * board_size) // 2)
        small_font_size = max(7, square_size_pixels // 6)
        large_font_size = max(10, square_size_pixels // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(board_size):
            canvas.create_text(board_left_x + column * square_size_pixels + square_size_pixels // 2,
                               board_top_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")
        for row in range(board_size):
            canvas.create_text(board_left_x - 12, board_top_y + row * square_size_pixels + square_size_pixels // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")

        show_attacks = self.show_attacks_var.get()
        for row in range(board_size):
            for column in range(board_size):
                left_edge = board_left_x + column * square_size_pixels
                top_edge = board_top_y + row * square_size_pixels
                right_edge = left_edge + square_size_pixels
                bottom_edge = top_edge + square_size_pixels

                square_has_a_queen = board_snapshot[row] == column
                is_light_checkered_square = (row + column) % 2 == 0
                if is_light_checkered_square:
                    square_fill_colour = LIGHT_CHECKERBOARD_SQUARE_COLOUR
                else:
                    square_fill_colour = DARK_CHECKERBOARD_SQUARE_COLOUR
                # Pink tint for squares a queen on the board_snapshot attacks.
                if show_attacks and not square_has_a_queen and find_attacker(board_snapshot, row, column):
                    if is_light_checkered_square:
                        square_fill_colour = ATTACKED_LIGHT_SQUARE_COLOUR
                    else:
                        square_fill_colour = ATTACKED_DARK_SQUARE_COLOUR
                canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=square_fill_colour, outline="#868e96")

                if square_has_a_queen:
                    queen_on_this_square_is_fixed = self.fixed_queens_by_row.get(row) == column
                    marker_centre_x = (left_edge + right_edge) / 2
                    marker_centre_y = (top_edge + bottom_edge) / 2
                    queen_marker_radius_pixels = square_size_pixels * 0.30
                    if queen_on_this_square_is_fixed:
                        queen_marker_colour = FIXED_QUEEN_MARKER_COLOUR
                        queen_marker_text = "F"
                    else:
                        queen_marker_colour = QUEEN_MARKER_COLOUR
                        queen_marker_text = "Q"
                    canvas.create_oval(marker_centre_x - queen_marker_radius_pixels, marker_centre_y - queen_marker_radius_pixels,
                                       marker_centre_x + queen_marker_radius_pixels, marker_centre_y + queen_marker_radius_pixels,
                                       fill=queen_marker_colour, outline="white", width=2)
                    canvas.create_text(marker_centre_x, marker_centre_y, text=queen_marker_text,
                                       fill="white", font=("Helvetica", large_font_size, "bold"))

        def square_centre(row_index, column_index):
            """Pixel coordinates of the middle of square (row, column)."""
            return (board_left_x + column * square_size_pixels + square_size_pixels / 2,
                    board_top_y + row * square_size_pixels + square_size_pixels / 2)

        # Red dashed line between a skipped square and its attacker.
        if step["attack_link"]:
            row, column, attacker_row, attacker_column = step["attack_link"]
            clash_line_start_x, clash_line_start_y = square_centre(row, column)
            clash_line_end_x, clash_line_end_y = square_centre(attacker_row, attacker_column)
            canvas.create_line(clash_line_start_x, clash_line_start_y, clash_line_end_x, clash_line_end_y,
                               fill="#e03131", width=3, dash=(6, 4))

        # Coloured outline around the square this step is about.
        if step["highlighted_cell"] and step["step_tone"]:
            row, column = step["highlighted_cell"]
            highlighted_square_outline_colour = STEP_TONE_COLOURS[step["step_tone"]]
            canvas.create_rectangle(board_left_x + column * square_size_pixels + 2,
                                    board_top_y + row * square_size_pixels + 2,
                                    board_left_x + (column + 1) * square_size_pixels - 2,
                                    board_top_y + (row + 1) * square_size_pixels - 2,
                                    outline=highlighted_square_outline_colour, width=4)

    def _draw_functions(self, step):
        """Draw the six function boxes, glow, line highlights and arrows.

        Everything comes from the current step dict, recorded when the
        tape was built: "responsible_function_name" glows strongest (tone-coloured double
        outline - Canvas has no blur), "call_stack" ancestors glow dim slate,
        "highlighted_code_lines" get a yellow band, "active_call_arrow" is the one active arrow (with
        its argument label), and "recursion_depth" badges the recursive go box.
        Static arrows are always faintly visible as the call map;
        Load-only edges are arrow_is_dashed. Arrows route through the corridors
        between boxes so they never cross a box.
        """
        canvas = self.function_panel_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 60)
        height = max(canvas.winfo_height(), 60)
        gap_between_boxes_pixels, outer_padding_pixels = 18, 6
        grid_column_count, grid_row_count = 3, 2
        box_width_pixels = (width - 2 * outer_padding_pixels - gap_between_boxes_pixels * (grid_column_count - 1)) / grid_column_count
        box_height_pixels = (height - 2 * outer_padding_pixels - gap_between_boxes_pixels * (grid_row_count - 1)) / grid_row_count
        function_panel_font_size = max(8, min(10, int(box_width_pixels / 27)))
        canvas_background_colour = canvas.cget("bg")

        function_box_positions = {}
        for function_name, (grid_row, grid_column) in FUNCTION_BOX_GRID_POSITIONS.items():
            box_left_edge = outer_padding_pixels + grid_column * (box_width_pixels + gap_between_boxes_pixels)
            box_top_edge = outer_padding_pixels + grid_row * (box_height_pixels + gap_between_boxes_pixels)
            function_box_positions[function_name] = (box_left_edge, box_top_edge, box_left_edge + box_width_pixels, box_top_edge + box_height_pixels)

        def box_centre(function_name):
            box_left_edge, box_top_edge, box_right_edge, box_bottom_edge = function_box_positions[function_name]
            return ((box_left_edge + box_right_edge) / 2, (box_top_edge + box_bottom_edge) / 2)

        active_call_arrow = tuple(step["active_call_arrow"]) if step.get("active_call_arrow") else None
        active_arrow_colour = (STEP_TONE_COLOURS[step["step_tone"]] if step.get("step_tone")
                         else ACTIVE_CALL_ARROW_DEFAULT_COLOUR)

        # --- arrows first (under the boxes), active label saved for last
        pending_active_arrow_labels = []
        for source_function_name, destination_function_name, static_call_arrow_label, arrow_is_dashed in FUNCTION_CALL_ARROWS:
            is_currently_active = active_call_arrow is not None and active_call_arrow[:2] == (source_function_name, destination_function_name)
            arrow_colour = active_arrow_colour if is_currently_active else STATIC_CALL_ARROW_COLOUR
            arrow_style_options = {"fill": arrow_colour, "width": 4 if is_currently_active else 2,
                      "arrow": "last",
                      "arrowshape": (10, 12, 5) if is_currently_active else (8, 10, 4)}
            if arrow_is_dashed:
                arrow_style_options["dash"] = (4, 3)
            if source_function_name == destination_function_name:  # self-loop of go, in the corridor above its box
                box_left_edge, box_top_edge, box_right_edge, box_bottom_edge = function_box_positions[source_function_name]
                arrow_route_points = [box_right_edge - 26, box_top_edge, box_right_edge - 26, box_top_edge - 9, box_right_edge - 6, box_top_edge - 9, box_right_edge - 6, box_top_edge + 4]
                active_label_centre_position = (box_right_edge - 16, box_top_edge - 9)
            else:
                source_box_left_edge, source_box_top_edge, source_box_right_edge, source_box_bottom_edge = function_box_positions[source_function_name]
                destination_box_left_edge, destination_box_top_edge, destination_box_right_edge, destination_box_bottom_edge = function_box_positions[destination_function_name]
                source_box_centre_x, source_box_centre_y = box_centre(source_function_name)
                destination_box_centre_x, destination_box_centre_y = box_centre(destination_function_name)
                source_grid_row, source_grid_column = FUNCTION_BOX_GRID_POSITIONS[source_function_name]
                destination_grid_row, destination_grid_column = FUNCTION_BOX_GRID_POSITIONS[destination_function_name]
                if source_grid_row == destination_grid_row:  # same grid_row: straight through the side corridor
                    if destination_box_centre_x > source_box_centre_x:
                        arrow_route_points = [source_box_right_edge + 2, source_box_centre_y, destination_box_left_edge - 3, destination_box_centre_y]
                    else:
                        arrow_route_points = [source_box_left_edge - 2, source_box_centre_y, destination_box_right_edge + 3, destination_box_centre_y]
                    active_label_centre_position = ((source_box_left_edge + source_box_right_edge + destination_box_left_edge + destination_box_right_edge) / 4, source_box_centre_y)
                elif source_grid_column == destination_grid_column:  # same column: straight through horizontal corridor
                    if destination_box_centre_y > source_box_centre_y:
                        arrow_route_points = [source_box_centre_x, source_box_bottom_edge + 2, destination_box_centre_x, destination_box_top_edge - 3]
                    else:
                        arrow_route_points = [source_box_centre_x, source_box_top_edge - 2, destination_box_centre_x, destination_box_bottom_edge + 3]
                    active_label_centre_position = (source_box_centre_x, (source_box_bottom_edge + destination_box_top_edge) / 2)
                else:  # elbow: down into the corridor, across, then into destination_function_name
                    horizontal_corridor_centre_y = (source_box_bottom_edge + destination_box_top_edge) / 2 if destination_box_centre_y > source_box_centre_y else (destination_box_bottom_edge + source_box_top_edge) / 2
                    if destination_box_centre_y > source_box_centre_y:
                        arrow_route_points = [source_box_centre_x, source_box_bottom_edge + 2, source_box_centre_x, horizontal_corridor_centre_y, destination_box_centre_x, horizontal_corridor_centre_y, destination_box_centre_x, destination_box_top_edge - 3]
                    else:
                        arrow_route_points = [source_box_centre_x, source_box_top_edge - 2, source_box_centre_x, horizontal_corridor_centre_y, destination_box_centre_x, horizontal_corridor_centre_y, destination_box_centre_x, destination_box_bottom_edge + 3]
                    active_label_centre_position = ((source_box_centre_x + destination_box_centre_x) / 2, horizontal_corridor_centre_y)
            canvas.create_line(arrow_route_points, **arrow_style_options)
            if is_currently_active:
                pending_active_arrow_labels.append((active_label_centre_position[0], active_label_centre_position[1], active_call_arrow[2]))

        # --- boxes, glow, titles, highlighted_lines_set lines
        highlighted_lines_set = set(step.get("highlighted_code_lines") or [])
        highlighted_function_names = {function_name for function_name, _line in highlighted_lines_set}
        call_stack = step.get("call_stack") or []
        for function_name, (grid_row, grid_column) in sorted(FUNCTION_BOX_GRID_POSITIONS.items(), key=lambda position_item: position_item[1]):
            box_left_edge, box_top_edge, box_right_edge, box_bottom_edge = function_box_positions[function_name]
            is_currently_active = function_name == step.get("responsible_function_name")
            is_on_the_call_stack = function_name in call_stack
            has_a_secondary_highlighted_line = function_name in highlighted_function_names and not is_currently_active and not is_on_the_call_stack
            is_setup_only_function = function_name in SETUP_ONLY_FUNCTIONS
            text_should_be_dimmed = is_setup_only_function and not is_currently_active
            if is_currently_active:
                canvas.create_rectangle(box_left_edge - 4, box_top_edge - 4, box_right_edge + 4, box_bottom_edge + 4,
                                        outline=active_arrow_colour, width=3, fill="")
                canvas.create_rectangle(box_left_edge, box_top_edge, box_right_edge, box_bottom_edge,
                                        outline=active_arrow_colour, width=2, fill="white")
            elif is_on_the_call_stack or has_a_secondary_highlighted_line:
                canvas.create_rectangle(box_left_edge, box_top_edge, box_right_edge, box_bottom_edge,
                                        outline=DIMMED_FUNCTION_OUTLINE_COLOUR, width=2, fill="white")
            else:
                canvas.create_rectangle(box_left_edge, box_top_edge, box_right_edge, box_bottom_edge, outline=INACTIVE_FUNCTION_OUTLINE_COLOUR,
                                        width=1,
                                        fill=SETUP_FUNCTION_FILL_COLOUR if is_setup_only_function else "white")
            box_text_colour = ("#868e96" if text_should_be_dimmed else
                         "#212529" if (is_currently_active or is_on_the_call_stack) else "#495057")
            title_text_id = canvas.create_text(
                box_left_edge + 8, box_top_edge + 6, text=FUNCTION_BOXES[function_name]["title"], anchor="nw",
                font=("TkFixedFont", function_panel_font_size, "bold"),
                fill="#868e96" if text_should_be_dimmed else "#212529")
            first_code_line_top = box_top_edge + 6 + int(function_panel_font_size * 1.5) + 4
            if is_setup_only_function:
                canvas.create_text(
                    box_left_edge + 8, first_code_line_top, text="setup · Load only", anchor="nw",
                    font=("TkFixedFont", max(7, function_panel_font_size - 2)), fill="#868e96")
                first_code_line_top += int(function_panel_font_size * 1.3) + 2
            if function_name == "search_from_row" and step.get("recursion_depth") is not None and "search_from_row" in call_stack:
                title_text_bounds = canvas.bbox(title_text_id)
                if title_text_bounds:
                    canvas.create_text(
                        title_text_bounds[2] + 6, box_top_edge + 6, text=f"×{step['recursion_depth']}",
                        anchor="nw", font=("TkFixedFont", function_panel_font_size, "bold"),
                        fill=active_arrow_colour)
            canvas.create_line(box_left_edge + 6, first_code_line_top - 3, box_right_edge - 6, first_code_line_top - 3,
                               fill="#dee2e6", width=1)
            # Real code lines can be long and a box can hold many of them,
            # so shrink this box's font and line spacing just enough to fit.
            box_code_lines = FUNCTION_BOXES[function_name]["code_lines"]
            longest_line_length = max((len(line_text) for line_text in box_code_lines), default=1)
            box_code_font_size = max(6, min(function_panel_font_size, int((box_width_pixels - 30) / (longest_line_length * 0.62))))
            box_code_line_spacing = max(9, int(box_code_font_size * 1.55))
            available_code_height = int(box_bottom_edge - first_code_line_top - 4)
            if box_code_lines and len(box_code_lines) * box_code_line_spacing > available_code_height:
                box_code_line_spacing = max(6, available_code_height // len(box_code_lines))
                if box_code_line_spacing < box_code_font_size + 2:
                    box_code_font_size = max(6, box_code_line_spacing - 2)
            # Leading spaces are the block indent (2 spaces per level: under
            # a for/if header, dedented at else/return). Shift the text right
            # by that indent and draw a faint vertical guide per level, so
            # the scope of each block (incl. doubly-nested lines) is visible.
            indent_pixels_per_space = box_code_font_size * 0.62
            for code_line_number, code_line_text in enumerate(box_code_lines, start=1):
                current_code_line_top = first_code_line_top + (code_line_number - 1) * box_code_line_spacing
                if (function_name, code_line_number) in highlighted_lines_set:
                    canvas.create_rectangle(box_left_edge + 4, current_code_line_top - 2, box_right_edge - 4,
                                            current_code_line_top + box_code_line_spacing - 2,
                                            fill=HIGHLIGHTED_LINE_COLOUR, outline="")
                leading_space_count = len(code_line_text) - len(code_line_text.lstrip(" "))
                indent_level_count = leading_space_count // 2
                for indent_level in range(1, indent_level_count + 1):
                    indent_guide_x = box_left_edge + 22 + indent_level * 2 * indent_pixels_per_space - 3
                    canvas.create_line(indent_guide_x, current_code_line_top - 2,
                                       indent_guide_x, current_code_line_top + box_code_line_spacing - 2,
                                       fill="#ced4da", width=1)
                canvas.create_text(box_left_edge + 8, current_code_line_top, text=str(code_line_number), anchor="nw",
                                   font=("TkFixedFont", max(6, box_code_font_size - 1)),
                                   fill="#868e96")
                canvas.create_text(box_left_edge + 22 + leading_space_count * indent_pixels_per_space, current_code_line_top, text=code_line_text.lstrip(" "), anchor="nw",
                                   font=("TkFixedFont", box_code_font_size),
                                   fill=box_text_colour)

        # --- active arrow label last, so it stays readable on top
        for active_label_centre_x, current_code_line_top, active_label_text in pending_active_arrow_labels:
            active_label_background_width = len(active_label_text) * function_panel_font_size * 0.62 + 10
            active_label_background_height = function_panel_font_size + 9
            canvas.create_rectangle(active_label_centre_x - active_label_background_width / 2, current_code_line_top - active_label_background_height / 2,
                                    active_label_centre_x + active_label_background_width / 2, current_code_line_top + active_label_background_height / 2,
                                    fill=canvas_background_colour, outline="")
            canvas.create_text(active_label_centre_x, current_code_line_top, text=active_label_text, anchor="center",
                               font=("TkFixedFont", max(8, function_panel_font_size - 1), "bold"),
                               fill=active_arrow_colour)

    def _format_variable_watch(self, step):
        """Turn one step's frozen variable_values into watch-panel text.

        Row/col numbers are shown 1-based (as on the board) with the raw
        0-based code value first, e.g. row "1 (screen row 2)". A variable
        missing from variable_values was not assigned yet in its frame at
        the highlighted line, so it reads "—".
        """
        variable_values = step.get("variable_values") or {}

        def site_text(site):
            return f"({site[0] + 1},{site[1] + 1})"

        board_size_value = variable_values.get("board_size")
        fixed_queens_by_row = variable_values.get("fixed_queens_by_row") or {}
        if fixed_queens_by_row:
            fixed_text = "{" + ", ".join(f"{fixed_row + 1}:{fixed_column + 1}"
                                          for fixed_row, fixed_column in sorted(fixed_queens_by_row.items())) + "}"
        else:
            fixed_text = "{}"
        board_size_text = str(board_size_value) if board_size_value is not None else "—"
        board_text = "[" + ", ".join(str(column + 1) if column >= 0 else "·"
                                     for column in (step.get("board_snapshot") or [])) + "]"

        if "row" not in variable_values:
            row_text = "— (not entered)"
        else:
            row_value = variable_values["row"]
            if board_size_value is not None and row_value >= board_size_value:
                row_text = f"{row_value} (= board_size, past last row)"
            else:
                row_text = f"{row_value} (screen row {row_value + 1})"
            if step.get("recursion_depth") is not None:
                row_text += f" · depth ×{step['recursion_depth']}"

        if "column" not in variable_values:
            column_text = "—"
        else:
            column_value = variable_values["column"]
            column_text = f"{column_value} (screen col {column_value + 1})"

        if "attacker" not in variable_values:
            attacker_text = "—"
        elif variable_values["attacker"] is None:
            attacker_text = "None (safe)"
        else:
            attacker_row, attacker_column, attack_kind = variable_values["attacker"]
            attacker_text = f"{site_text((attacker_row, attacker_column))} · {attack_kind}"

        attacking_pair = variable_values.get("attacking_pair")
        if attacking_pair:
            attacking_pair_text = (f"{site_text((attacking_pair[0], attacking_pair[1]))} vs "
                                   f"{site_text((attacking_pair[2], attacking_pair[3]))}")
        else:
            attacking_pair_text = "—"

        return {
            "board_size_fixed": f"N={board_size_text} · fixed {fixed_text}",
            "board": board_text,
            "row": row_text,
            "column": column_text,
            "attacker": attacker_text,
            "attacking_pair": attacking_pair_text,
            "row_searches_entered": str(step.get("row_searches_entered", "—")),
            "skipped_squares_count": str(step.get("skipped_squares_count", "—")),
            "solutions_found_so_far": str(step.get("solutions_found_so_far", "—")),
        }

    def _update_variable_watch(self, step):
        """Fill the watch cells from this step; highlight what it changed.

        "Changed" means different from the previous step on the tape, so
        Next/Undo/Continue all highlight the step's own effect.
        """
        current_texts = self._format_variable_watch(step)
        previous_texts = {}
        if self.current_step_index > 0:
            previous_texts = self._format_variable_watch(self.recorded_steps[self.current_step_index - 1])
        for row_id, value_label in self.variable_value_labels.items():
            current_text = current_texts.get(row_id, "—")
            value_changed = bool(previous_texts) and previous_texts.get(row_id) != current_text
            value_label.config(text=current_text,
                               bg=VARIABLE_WATCH_CHANGED_COLOUR if value_changed else self.variable_watch_default_bg,
                               font=("TkFixedFont", 9, "bold") if value_changed else ("TkFixedFont", 9))

    def _render(self):
        """Redraw everything for the current step (board + panel + status)."""
        if not self.recorded_steps:
            return
        step = self.recorded_steps[self.current_step_index]
        self._draw_board()
        self._draw_functions(step)
        self._update_variable_watch(step)

        # Explanation prefix from the responsible function + its local
        # line numbers, e.g. "search_from_row() > 6 - ..." (secondary highlighted
        # lines in other functions are shown in their boxes, not here).
        function_name = step.get("responsible_function_name")
        line_numbers_for_active_function = [str(line_number) for line_function_name, line_number in step.get("highlighted_code_lines", []) if line_function_name == function_name]
        if function_name and line_numbers_for_active_function:
            explanation_text_to_show = f"{FUNCTION_DISPLAY_NAMES.get(function_name, function_name)} › {', '.join(line_numbers_for_active_function)} — {step['why']}"
        else:
            explanation_text_to_show = step["why"]
        self.explanation_label.config(text=explanation_text_to_show)

        self.counters_label.config(
            text=(f"rows entered {step['row_searches_entered']} · skipped squares {step['skipped_squares_count']}"
                  f" · solutions {step['solutions_found_so_far']}"))

        if self.step_tape_was_truncated:
            tail = " (truncated: use small N)"
        else:
            tail = ""
        self.status_label.config(
            text=f"step {self.current_step_index}/{len(self.recorded_steps) - 1} | {step['label']} | "
                 f"solutions so far: {step['solutions_found_so_far']}{tail}")

    # ----- transport buttons -----
    # Every button only moves self.current_step_index (or starts/stops the timer) and
    # calls _render(). That is the whole playback system.
    def on_continue(self):
        """Play automatically. If we are at the end, replay from the start."""
        if self.current_step_index >= len(self.recorded_steps) - 1:
            self.current_step_index = 0
        self.is_playing = True
        self._tick()

    def _tick(self):
        """One auto-play beat: advance one step, redraw, schedule the next."""
        if not self.is_playing:
            return
        if self.current_step_index >= len(self.recorded_steps) - 1:
            self.is_playing = False
            return
        self.current_step_index += 1
        self._render()
        self.main_window.after(int(self.playback_delay_milliseconds_var.get()), self._tick)

    def on_pause(self):
        self.is_playing = False

    def on_next(self):
        self.on_pause()
        if self.current_step_index < len(self.recorded_steps) - 1:
            self.current_step_index += 1
            self._render()

    def on_undo(self):
        self.on_pause()
        if self.current_step_index > 0:
            self.current_step_index -= 1
            self._render()

    def on_restart(self):
        self.on_pause()
        self.current_step_index = 0
        self._render()

    def on_end(self):
        self.on_pause()
        self.current_step_index = len(self.recorded_steps) - 1
        self._render()

    def on_solution(self):
        """Jump to the next step where a new solution was found.

        Every step remembers how many solutions existed at that moment
        ("solutions_found_so_far"). So the next solution is simply the next step whose
        sols value is higher than the current one. Past the last
        solution we wrap around to the first one.
        """
        self.on_pause()
        if not self.recorded_steps:
            return
        solutions_found_at_current_step = self.recorded_steps[self.current_step_index].get("solutions_found_so_far", 0)

        # Look forward for the next step with more solutions.
        next_step_index = None
        for candidate_step_index in range(self.current_step_index + 1, len(self.recorded_steps)):
            if self.recorded_steps[candidate_step_index].get("solutions_found_so_far", 0) > solutions_found_at_current_step:
                next_step_index = candidate_step_index
                break

        # None ahead: wrap around to the first solution in the tape.
        if next_step_index is None:
            for candidate_step_index, step in enumerate(self.recorded_steps):
                if step.get("solutions_found_so_far", 0) > 0:
                    next_step_index = candidate_step_index
                    break
            if next_step_index is None:
                messagebox.showinfo("Solutions", "No solutions in this trace.")
                return

        if next_step_index == self.current_step_index:
            messagebox.showinfo("Solutions", "Only one solution in this trace — already showing it.")
            return

        self.current_step_index = next_step_index
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    main_window = tk.Tk()
    NQueensGUI(main_window)
    main_window.mainloop()


if __name__ == "__main__":
    main()
