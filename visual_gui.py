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
This file     only plays back steps. build_steps() runs the search ONCE,
              records every event as a step dict, and returns the list.
              The buttons then just move an index (self.current_step_index) through
              that list and redraw. That is why Undo is easy: showing
              an earlier step is just drawing step current_step_index - 1.
"""

import textwrap
import tkinter as tk
from tkinter import ttk, messagebox

from solver import NQueensSolver


# The six functions that actually produce the steps, shown as stacking
# cards/chips on the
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

# Stable function order for the absent-function chip rail and for
# keyboard manual-inspection cycling (values are the old grid positions).
FUNCTION_BOX_GRID_POSITIONS = {
    "parse_fixed": (0, 0),
    "build_steps": (0, 1),
    "_fixed_conflict": (0, 2),
    "__init__": (1, 0),
    "search_from_row": (1, 1),
    "find_attacker": (1, 2),
}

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
    ("board_size_fixed", "N / fixed"),
    ("board", "board[row]"),
    ("row", "row"),
    ("column", "column"),
    ("attacker", "attacker"),
    ("attacking_pair", "attacking_pair"),
    ("row_searches_entered", "rows entered"),
    ("skipped_squares_count", "skipped"),
    ("solutions_found_so_far", "solutions"),
]
VARIABLE_WATCH_CHANGED_COLOUR = "#fff3bf"   # pale yellow: value changed by this step

# Sticky stacking-card panel geometry. The active card rectangle is fixed;
# at most four peek strips (including a returned-related strip) fit above it.
STACK_PEEK_MAX_STRIPS = 4
STACK_PEEK_STRIP_HEIGHT = 24
STACK_SNIPPET_LINE_HEIGHT = 15
ACTIVE_CODE_FONT_MIN = 12
ACTIVE_CODE_FONT_MAX = 16
PEEK_ANIMATION_FRAME_MS = 30
PEEK_ANIMATION_STEPS = 8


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
        # Manual inspection fronting (does not change the current tape step).
        self.inspected_function_name = None
        self.inspected_frame_ordinal = None
        self.inspected_kind = None
        self._previous_peek_segment_keys = None
        self._peek_animation_after_id = None
        self._animating_peek_keys = frozenset()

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

        # ---- Top controls (same row): what to show + playback speed ----
        second_controls_frame = first_controls_frame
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
        right_column_frame = ttk.Frame(middle_area_frame)
        right_column_frame.grid(row=0, column=1, sticky="nsew")
        function_panel_frame = ttk.Frame(right_column_frame, padding=0)
        function_panel_frame.pack(fill="both", expand=True)
        self.function_panel_canvas = tk.Canvas(function_panel_frame, highlightthickness=0,
                                   bg=main_window.cget("bg"))
        self.function_panel_canvas.pack(fill="both", expand=True)
        self.function_panel_canvas.bind(
            "<Configure>",
            lambda event: self._render(preserve_inspection=True, animate_peeks=False))
        self.function_panel_canvas.bind("<Button-1>", self._on_function_panel_click)
        self.function_panel_canvas.bind("<Motion>", self._on_function_panel_motion)

        # ---- Variable watch: below the active card, in the right column ----
        # Three stable columns of tracked variables. _update_variable_watch()
        # fills values from the current step's frozen variable_values and
        # highlights what this step changed.
        self.variable_watch_default_bg = main_window.cget("bg")
        variables_frame = ttk.Frame(right_column_frame, padding=(8, 4, 8, 2))
        variables_frame.pack(fill="x", pady=(4, 0))
        for column_index in range(3):
            variables_frame.columnconfigure(column_index, weight=1)
        self.variable_value_labels = {}
        for row_index, (row_id, row_label) in enumerate(VARIABLE_WATCH_ROWS):
            grid_row = row_index // 3
            grid_column = row_index % 3
            cell_frame = ttk.Frame(variables_frame)
            cell_frame.grid(row=grid_row, column=grid_column, sticky="ew", padx=(0, 6), pady=1)
            cell_frame.columnconfigure(1, weight=1)
            tk.Label(cell_frame, text=row_label + " =", anchor="e",
                     font=("TkFixedFont", 10, "bold"), bg=self.variable_watch_default_bg).grid(
                         row=0, column=0, sticky="e", padx=(0, 2))
            value_label = tk.Label(cell_frame, text="—", anchor="w", justify="left",
                                   font=("TkFixedFont", 10), bg=self.variable_watch_default_bg,
                                   relief="sunken", borderwidth=1, padx=4, wraplength=210)
            value_label.grid(row=0, column=1, sticky="ew")
            self.variable_value_labels[row_id] = value_label
        tk.Label(variables_frame,
                 text="highlighted = changed by this step · — = not assigned yet in this frame · "
                      "row/col shown 1-based as on the board (the code counts from 0)",
                 anchor="w", font=("TkFixedFont", 8), fg="#868e96",
                 bg=self.variable_watch_default_bg).grid(
                     row=(len(VARIABLE_WATCH_ROWS) + 2) // 3, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # ---- Explanation: below variables in the right column ----
        explanation_strip_frame = ttk.Frame(right_column_frame, padding=(8, 2, 8, 4))
        explanation_strip_frame.pack(fill="x")
        explanation_strip_frame.columnconfigure(0, weight=1)
        explanation_strip_frame.rowconfigure(0, weight=1)
        self.explanation_label = tk.Label(explanation_strip_frame, text="", anchor="nw", justify="left",
                            font=("TkDefaultFont", 11), height=2)
        self.explanation_label.grid(row=0, column=0, sticky="nsew")
        # Counters are already in the variables block; keeping the full
        # width for the explanation lets its text fit in two lines.
        explanation_strip_frame.bind("<Configure>",
                   lambda event: self.explanation_label.config(
                       wraplength=max(200, event.width - 16)))

        # One bottom row: status text left, transport buttons right.
        bottom_frame = ttk.Frame(main_window, padding=(8, 2, 8, 10))
        bottom_frame.pack(fill="x")
        self.status_label = ttk.Label(bottom_frame, text="", padding=4)
        self.status_label.pack(side="left", padx=(0, 12))

        transport_buttons_frame = ttk.Frame(bottom_frame)
        transport_buttons_frame.pack(side="right")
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
        # Manual inspection: F cycles functions, Shift+F cycles back, Esc
        # returns to the live step. Ignored while typing in an entry.
        main_window.bind("<Key-f>", lambda event: self._cycle_inspection())
        main_window.bind("<Key-F>", lambda event: self._cycle_inspection(reverse=True))
        main_window.bind("<Escape>", lambda event: self._clear_inspection())

        self.reload()

    def _build_legend(self, parent):
        """Small colour key under the board: blue=queen, orange=fixed, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        legend.columnconfigure(0, weight=1)
        legend.columnconfigure(1, weight=1)
        items = [(QUEEN_MARKER_COLOUR, "queen"), (FIXED_QUEEN_MARKER_COLOUR, "fixed queen"),
                 (ATTACKED_DARK_SQUARE_COLOUR, "attacked"), (DARK_CHECKERBOARD_SQUARE_COLOUR, "free")]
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
        self._previous_peek_segment_keys = None
        self._render(animate_peeks=False)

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

    # ----- sticky stacking-card panel -----
    @staticmethod
    def _short_function_name(function_name):
        return FUNCTION_DISPLAY_NAMES.get(function_name, function_name).removesuffix("()")

    @staticmethod
    def _manual_tag(function_name, ordinal, kind):
        function_index = list(FUNCTION_BOXES).index(function_name)
        return f"insp{function_index}_{ordinal}_{kind}"

    def _expanded_ancestor_frames(self, step):
        """Live ancestor frames, expanding the recursive search function."""
        responsible = step.get("responsible_function_name")
        recursion_depth = step.get("recursion_depth") or 0
        frames = []
        for function_name in step.get("call_stack") or []:
            if function_name == "search_from_row":
                if responsible == function_name:
                    ancestor_count = max(recursion_depth - 1, 0)
                else:
                    ancestor_count = max(recursion_depth, 1)
                frames.extend((function_name, ordinal) for ordinal in range(1, ancestor_count + 1))
            else:
                frames.append((function_name, 1))
        if frames and responsible != "search_from_row" and frames[-1][0] == responsible:
            frames = frames[:-1]
        return frames

    @staticmethod
    def _logical_code_rows(function_name):
        """Join pre-wrapped display rows back into logical code lines.

        FUNCTION_BOXES rows were wrapped for the old narrow boxes. The wide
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

        rows = FUNCTION_BOXES[function_name]["code_lines"]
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

    def _build_peek_segments(self, step):
        """Return (ancestor segments, returned segments, represented functions)."""
        responsible = step.get("responsible_function_name")
        highlighted_by_function = {}
        for function_name, line_number in step.get("highlighted_code_lines") or []:
            highlighted_by_function.setdefault(function_name, []).append(line_number)

        ancestor_segments = []
        for function_name, ordinal in self._expanded_ancestor_frames(step):
            highlighted_lines = set(highlighted_by_function.get(function_name, []))
            highlighted_groups = [row for row in self._logical_code_rows(function_name)
                                  if highlighted_lines.intersection(row["numbers"])]
            snippet_starts = tuple(row["start"] for row in highlighted_groups[:2])
            title = f"{self._short_function_name(function_name)}() · frame {ordinal}"
            ancestor_segments.append({
                "kind": "ancestor", "function": function_name, "ordinal": ordinal,
                "title": title, "snippet_lines": list(snippet_starts),
                "highlighted_count": len(highlighted_groups),
                "key": ("ancestor", function_name, ordinal, snippet_starts),
            })

        returned_segments = []
        call_stack = step.get("call_stack") or []
        for function_name, highlighted_lines in highlighted_by_function.items():
            if function_name == responsible or function_name in call_stack:
                continue
            highlighted_set = set(highlighted_lines)
            highlighted_groups = [row for row in self._logical_code_rows(function_name)
                                  if highlighted_set.intersection(row["numbers"])]
            snippet_starts = tuple(row["start"] for row in highlighted_groups[:2])
            returned_segments.append({
                "kind": "returned", "function": function_name, "ordinal": 1,
                "title": f"↩ returned · {self._short_function_name(function_name)}() · frame 1",
                "snippet_lines": list(snippet_starts),
                "highlighted_count": len(highlighted_groups),
                "key": ("returned", function_name, 1, snippet_starts),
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
    def _peek_segment_height(segment):
        if segment.get("snippet_lines"):
            return 22 + STACK_SNIPPET_LINE_HEIGHT * len(segment["snippet_lines"])
        return STACK_PEEK_STRIP_HEIGHT

    def _fit_peek_segments(self, ancestor_segments, returned_segments, zone_height):
        """Fit segments into the fixed peek zone, compressing middle frames."""
        segments = [dict(segment) for segment in ancestor_segments + returned_segments]
        ancestor_count = len(ancestor_segments)

        def total_height():
            return sum(self._peek_segment_height(segment) for segment in segments)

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

    def _manual_targets(self, step):
        ancestor_segments, returned_segments, represented = self._build_peek_segments(step)
        targets = [(segment["function"], segment["ordinal"], "frame") for segment in ancestor_segments]
        targets.extend((segment["function"], segment["ordinal"], "returned") for segment in returned_segments)
        absent = [name for name in sorted(FUNCTION_BOXES, key=lambda n: FUNCTION_BOX_GRID_POSITIONS[n])
                  if name not in represented]
        targets.extend((function_name, 1, "absent") for function_name in absent)
        return targets

    def _cancel_peek_animation(self):
        if self._peek_animation_after_id is not None:
            try:
                self.function_panel_canvas.after_cancel(self._peek_animation_after_id)
            except Exception:
                pass
            self._peek_animation_after_id = None
        self._animating_peek_keys = frozenset()

    def _advance_peek_animation(self, frame_index):
        self._peek_animation_after_id = None
        if not self.recorded_steps:
            return
        step = self.recorded_steps[self.current_step_index]
        if frame_index < PEEK_ANIMATION_STEPS:
            self._draw_functions(step, _peek_progress=frame_index / PEEK_ANIMATION_STEPS,
                                 _entering_keys=self._animating_peek_keys, _animate_peeks=False)
            self._peek_animation_after_id = self.function_panel_canvas.after(
                PEEK_ANIMATION_FRAME_MS, lambda: self._advance_peek_animation(frame_index + 1))
        else:
            entering_keys = self._animating_peek_keys
            self._animating_peek_keys = frozenset()
            self._draw_functions(step, _peek_progress=1.0,
                                 _entering_keys=entering_keys, _animate_peeks=False)

    def _clear_inspection(self):
        if not self.recorded_steps:
            return
        self.inspected_function_name = None
        self.inspected_frame_ordinal = None
        self.inspected_kind = None
        self._cancel_peek_animation()
        self._draw_functions(self.recorded_steps[self.current_step_index], _animate_peeks=False)

    def _cycle_inspection(self, reverse=False):
        focus_widget = self.main_window.focus_get()
        try:
            focus_class = focus_widget.winfo_class() if focus_widget is not None else ""
        except Exception:
            focus_class = ""
        if focus_class in {"Entry", "TEntry", "Spinbox", "TSpinbox", "Text"}:
            return
        if not self.recorded_steps:
            return
        step = self.recorded_steps[self.current_step_index]
        targets = self._manual_targets(step)
        if not targets:
            return
        current = (self.inspected_function_name, self.inspected_frame_ordinal, self.inspected_kind)
        if current in targets:
            current_index = targets.index(current)
            next_index = (current_index - 1) % len(targets) if reverse else (current_index + 1) % len(targets)
        else:
            next_index = len(targets) - 1 if reverse else 0
        self.inspected_function_name, self.inspected_frame_ordinal, self.inspected_kind = targets[next_index]
        self._cancel_peek_animation()
        self._draw_functions(step, _animate_peeks=False)

    def _manual_tag_target(self, item_id):
        for tag in self.function_panel_canvas.gettags(item_id):
            if not tag.startswith("insp"):
                continue
            try:
                index_part, ordinal_part, kind = tag[4:].split("_", 2)
                function_name = list(FUNCTION_BOXES)[int(index_part)]
                return function_name, int(ordinal_part), kind
            except Exception:
                continue
        return None

    def _on_function_panel_click(self, event):
        if not self.recorded_steps:
            return
        clicked_items = self.function_panel_canvas.find_closest(event.x, event.y)
        target = None
        for item_id in clicked_items:
            target = self._manual_tag_target(item_id)
            if target is not None:
                break
        if target is None:
            return
        current = (self.inspected_function_name, self.inspected_frame_ordinal, self.inspected_kind)
        step = self.recorded_steps[self.current_step_index]
        responsible = step.get("responsible_function_name")
        active_ordinal = (step.get("recursion_depth") or 1) if responsible == "search_from_row" else 1
        if target == current or (target[0] == responsible and target[1] == active_ordinal and target[2] == "frame"):
            self._clear_inspection()
            return
        self.inspected_function_name, self.inspected_frame_ordinal, self.inspected_kind = target
        self._cancel_peek_animation()
        self._draw_functions(step, _animate_peeks=False)

    def _on_function_panel_motion(self, event):
        cursor = ""
        for item_id in self.function_panel_canvas.find_closest(event.x, event.y):
            if self._manual_tag_target(item_id) is not None:
                cursor = "hand2"
                break
        self.function_panel_canvas.config(cursor=cursor)

    def _draw_functions(self, step, _peek_progress=1.0, _entering_keys=None, _animate_peeks=True):
        """Draw absent chips, the fixed peek zone, and the large active card."""
        canvas = self.function_panel_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 60)
        height = max(canvas.winfo_height(), 60)
        pad = 8
        chip_height = 30
        peek_zone_height = STACK_PEEK_STRIP_HEIGHT * STACK_PEEK_MAX_STRIPS
        gap = 6
        left = pad
        right = width - pad
        peek_top = pad + chip_height + 4
        peek_bottom = peek_top + peek_zone_height
        active_top = peek_bottom + gap
        active_bottom = height - pad
        active_height = max(80, active_bottom - active_top)

        ancestor_segments, returned_segments, represented = self._build_peek_segments(step)
        segments = self._fit_peek_segments(ancestor_segments, returned_segments, peek_zone_height)
        current_keys = tuple(segment["key"] for segment in segments)

        if _peek_progress == 1.0 and _entering_keys is None:
            previous_keys = self._previous_peek_segment_keys or ()
            entering_keys = frozenset(current_keys) - frozenset(previous_keys)
            if _animate_peeks and entering_keys and self._previous_peek_segment_keys is not None:
                self._animating_peek_keys = entering_keys
                self._draw_functions(step, _peek_progress=0.0,
                                     _entering_keys=entering_keys, _animate_peeks=False)
                self._peek_animation_after_id = canvas.after(
                    PEEK_ANIMATION_FRAME_MS, lambda: self._advance_peek_animation(1))
                return
            entering_keys = frozenset()
        else:
            entering_keys = _entering_keys or frozenset()

        tone_colour = (STEP_TONE_COLOURS[step["step_tone"]] if step.get("step_tone")
                       else ACTIVE_CALL_ARROW_DEFAULT_COLOUR)
        highlighted_lines_set = set(step.get("highlighted_code_lines") or [])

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

        def wrapped_row_count(function_name, font_size):
            available_chars = max(12, int((right - left - 70) / char_width(font_size)))
            total = 0
            for logical_row in self._logical_code_rows(function_name):
                width = max(10, available_chars - logical_row["indent"])
                total += max(1, len(textwrap.wrap(logical_row["text"], width=width,
                                                   break_long_words=False, break_on_hyphens=False)))
            return total

        code_font_size = ACTIVE_CODE_FONT_MIN
        code_line_spacing = line_spacing_for(code_font_size)
        chosen_size = None
        for size in range(ACTIVE_CODE_FONT_MAX, ACTIVE_CODE_FONT_MIN - 1, -1):
            spacing = line_spacing_for(size)
            header_reserve = spacing + 38
            max_wrapped_rows = max(wrapped_row_count(name, size) for name in FUNCTION_BOXES)
            if header_reserve + max_wrapped_rows * spacing + 6 <= active_height:
                chosen_size = size
                code_line_spacing = spacing
                break
        if chosen_size is None and self.main_window.winfo_height() < 830:
            # Below the target window, degrade font size (with correct line
            # spacing) rather than overlapping glyphs.
            for size in range(ACTIVE_CODE_FONT_MIN - 1, 7, -1):
                spacing = line_spacing_for(size)
                header_reserve = spacing + 38
                max_wrapped_rows = max(wrapped_row_count(name, size) for name in FUNCTION_BOXES)
                if header_reserve + max_wrapped_rows * spacing + 6 <= active_height:
                    chosen_size = size
                    code_font_size = size
                    code_line_spacing = spacing
                    break
        if chosen_size is None:
            header_reserve = line_spacing_for(code_font_size) + 38
            max_wrapped_rows = max(wrapped_row_count(name, code_font_size) for name in FUNCTION_BOXES)
            code_line_spacing = max(10, (active_height - header_reserve - 6) // max_wrapped_rows)
        else:
            code_font_size = chosen_size
        char_width_pixels = char_width(code_font_size)

        # --- absent-function chips (fixed header row) ---
        absent_functions = [name for name in sorted(FUNCTION_BOXES, key=lambda n: FUNCTION_BOX_GRID_POSITIONS[n])
                            if name not in represented]
        chip_x = left
        for function_name in absent_functions:
            if self.inspected_function_name == function_name:
                state = "inspecting"
            elif function_name in SETUP_ONLY_FUNCTIONS:
                state = "setup"
            else:
                state = "idle"
            chip_text = f"{self._short_function_name(function_name)} · {state}"
            chip_width = min(right - chip_x, text_width(chip_text, 10) + 18)
            if chip_width < 70:
                break
            is_inspected = self.inspected_function_name == function_name
            manual_tag = self._manual_tag(function_name, 1, "absent")
            canvas.create_rectangle(
                chip_x, pad, chip_x + chip_width, pad + 24,
                fill="#ffe8cc" if is_inspected else (SETUP_FUNCTION_FILL_COLOUR if function_name in SETUP_ONLY_FUNCTIONS else "white"),
                outline="#f08c00" if is_inspected else "#adb5bd", width=2 if is_inspected else 1,
                tags=(manual_tag,))
            canvas.create_text(
                chip_x + chip_width / 2, pad + 12, text=chip_text, anchor="center",
                font=("TkFixedFont", 10, "bold" if is_inspected else "normal"),
                fill="#212529", tags=(manual_tag,))
            chip_x += chip_width + 6

        # --- peek strips, bottom-up so entering strips emerge from behind ---
        highlighted_by_function = {}
        for function_name, line_number in highlighted_lines_set:
            highlighted_by_function.setdefault(function_name, []).append(line_number)
        y_cursor = peek_bottom
        for segment in reversed(segments):
            segment_height = self._peek_segment_height(segment)
            segment_top = y_cursor - segment_height
            offset = (1.0 - _peek_progress) * segment_height if segment["key"] in entering_keys else 0
            draw_top = segment_top + offset
            manual_tag = self._manual_tag(segment["function"], segment["ordinal"], segment["kind"])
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
            logical_by_start = {row["start"]: row for row in self._logical_code_rows(segment["function"])}
            for snippet_index, line_number in enumerate(segment.get("snippet_lines") or []):
                logical_row = logical_by_start.get(line_number)
                if logical_row is None:
                    continue
                line_top = draw_top + 20 + snippet_index * STACK_SNIPPET_LINE_HEIGHT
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
        responsible = step.get("responsible_function_name")
        if self.inspected_function_name is not None:
            front_function = self.inspected_function_name
            front_ordinal = self.inspected_frame_ordinal or 1
        else:
            front_function = responsible
            front_ordinal = (step.get("recursion_depth") or 1) if responsible == "search_from_row" else 1
        is_inspecting = self.inspected_function_name is not None
        card_outline = "#f08c00" if is_inspecting else tone_colour
        if not is_inspecting:
            canvas.create_rectangle(left - 3, active_top - 3, right + 3, active_bottom + 3,
                                    outline=card_outline, width=3, fill="")
        canvas.create_rectangle(left, active_top, right, active_bottom,
                                outline=card_outline, width=3 if is_inspecting else 2, fill="white")

        title = FUNCTION_BOXES[front_function]["title"]
        if front_function == "search_from_row" and front_ordinal > 1:
            title += f" · frame {front_ordinal}"
        title_id = canvas.create_text(
            left + 10, active_top + 6, text=title, anchor="nw",
            font=("TkFixedFont", code_font_size, "bold"), fill="#212529")
        if front_function in SETUP_ONLY_FUNCTIONS and is_inspecting:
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
                text=(f"Inspecting {self._short_function_name(front_function)}() · frame {front_ordinal} "
                      f"· not executing — Esc returns to live step"),
                anchor="nw", font=("TkFixedFont", 10, "bold"), fill="#7a3b00")
            code_top = banner_top + 24

        active_call_arrow = tuple(step["active_call_arrow"]) if step.get("active_call_arrow") else None
        if active_call_arrow and not is_inspecting:
            arrow_text = (f"{self._short_function_name(active_call_arrow[0])} → "
                          f"{self._short_function_name(active_call_arrow[1])} · {active_call_arrow[2]}")
            arrow_width = text_width(arrow_text, 10, True) + 36
            title_bounds = canvas.bbox(title_id) or (left, active_top, left + 10, active_top)
            arrow_left = max(title_bounds[2] + 12, right - 10 - arrow_width)
            canvas.create_rectangle(arrow_left, active_top + 5, arrow_left + arrow_width, active_top + 27,
                                    fill=tone_colour, outline="")
            canvas.create_text(arrow_left + arrow_width / 2, active_top + 16, text=arrow_text,
                               anchor="center", font=("TkFixedFont", 10, "bold"), fill="white")

        canvas.create_line(left + 6, code_top - 3, right - 6, code_top - 3, fill="#dee2e6", width=1)
        rendered_row_index = 0
        available_chars = max(12, int((right - left - 70) / char_width_pixels))
        rows_overflowed = False
        for logical_row in self._logical_code_rows(front_function):
            if rows_overflowed:
                break
            wrap_width = max(10, available_chars - logical_row["indent"])
            sub_texts = textwrap.wrap(logical_row["text"], width=wrap_width,
                                      break_long_words=False, break_on_hyphens=False) or [""]
            is_highlighted = any((front_function, number) in highlighted_lines_set
                                 for number in logical_row["numbers"])
            for sub_index, sub_text in enumerate(sub_texts):
                current_line_top = code_top + rendered_row_index * code_line_spacing
                rendered_row_index += 1
                if current_line_top + code_line_spacing > active_bottom - 2:
                    rows_overflowed = True
                    break
                if is_highlighted:
                    canvas.create_rectangle(left + 4, current_line_top - 2, right - 4,
                                            current_line_top + code_line_spacing - 2,
                                            fill=HIGHLIGHTED_LINE_COLOUR, outline="")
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
            self._previous_peek_segment_keys = current_keys
            self._peek_animation_after_id = None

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
                               font=("TkFixedFont", 10, "bold") if value_changed else ("TkFixedFont", 10))

    def _render(self, preserve_inspection=False, animate_peeks=True):
        """Redraw everything for the current step (board + panel + status)."""
        if not self.recorded_steps:
            return
        if not preserve_inspection:
            self.inspected_function_name = None
            self.inspected_frame_ordinal = None
            self.inspected_kind = None
        self._cancel_peek_animation()
        step = self.recorded_steps[self.current_step_index]
        self._draw_board()
        self._draw_functions(step, _animate_peeks=animate_peeks)
        self._update_variable_watch(step)

        # Explanation prefix from the responsible function + its local
        # line numbers, e.g. "search_from_row() > 6 - ..." (secondary highlighted
        # lines in other functions are shown in their boxes, not here).
        function_name = step.get("responsible_function_name")
        line_numbers_for_active_function = [str(line_number) for line_function_name, line_number in step.get("highlighted_code_lines", []) if line_function_name == function_name]
        if function_name and line_numbers_for_active_function:
            primary_line_number = int(line_numbers_for_active_function[0])
            primary_code_text = ""
            if function_name in FUNCTION_BOXES:
                for logical_row in self._logical_code_rows(function_name):
                    if primary_line_number in logical_row["numbers"]:
                        primary_code_text = logical_row["text"]
                        break
            explanation_text_to_show = (
                f"{FUNCTION_DISPLAY_NAMES.get(function_name, function_name)} › "
                f"{', '.join(line_numbers_for_active_function)}: {primary_code_text} — {step['why']}")
        else:
            explanation_text_to_show = step["why"]
        self.explanation_label.config(text=explanation_text_to_show)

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
        delay_ms = int(self.playback_delay_milliseconds_var.get())
        self._render(animate_peeks=delay_ms >= PEEK_ANIMATION_STEPS * PEEK_ANIMATION_FRAME_MS)
        self.main_window.after(delay_ms, self._tick)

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
