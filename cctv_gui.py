"""Street CCTV visualizer (the screen part of the real-life half).

Run it with:  python3 cctv_gui.py

What you see
------------
Left side:  the city map. Dark '#' squares are buildings (they block the
            view). Street squares are green when a camera watches them,
            red while still blind. Blue W1 = $1 wall camera, purple P3 =
            $3 pole camera, orange F = a pillar (already installed).
            The faint dashed circle shows the range R; the green/red
            tint is the exact truth (it respects buildings).
Right side: PROTOTYPE nested recursion frames (ui-alternative branch).
            Each live call frame is an indented box nested directly under
            the parent line that called it, so it stays obvious where
            execution sits in the stack. Ancestor frames show a dimmed
            window around their paused call line with their frozen
            variables in the header (|| waiting); the active frame shows
            all of its real (algorithmic) code with the executing line
            highlighted yellow, one line at a time. When the stack
            outgrows the panel it scrolls (scrollbar / mouse wheel on
            the code panel); playback auto-follows the executing
            line, and backtracking reveals the parent in place.
            Functions absent from the call path -- including the
            helpers that run silently at Load (get_walls, sees,
            blocked, line_hits_box, covered_by, greedy, min_cams) --
            sit in wrapping chip header rows. Click a frame/chip (or
            press F / Shift+F) to front a function for inspection
            (tall cards scroll too); Esc returns to the live step.
Variables:  two live watch blocks below the panel — Globals (the
            trace-scope variables every frame shares: k/L/U, pillars/R,
            walls/streets, pillar cover, the chosen trail, best layout
            and counters) and This frame (the active frame's locals) —
            each freezing current values at the highlighted line
            (— = not assigned yet in this frame); values changed by
            the current step are highlighted.
Explanation:  shown inline beside the highlighted line itself (or just
            under it when the code line is too long), so the audience
            reads the line and its reason together. Counters live in
            the variables block (k / blind / best / branches); the race
            winner is also named in the status line on sort steps.

On the sort step (search line 28) the map ranks every camera that could watch
the first blind street with +N badges (how many NEW streets each one
would add; green ring = winner, yellow dashed ring = the blind street
being fought over). The search still tries every candidate afterwards;
the sort step just shows the ranking first.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next layout that
watches every street). Keyboard: Right = Next, Left = Undo, Space = play/pause.
F / Shift+F = front the next/previous function frame for inspection
(also click a frame or chip); Esc = back to the live step.

How the code is organised
-------------------------
cctv_scenario.py does all the searching (no screen code at all).
This file only plays back steps: trace() records the whole search
once, and the buttons move an index (self.step_i) through those steps.
That is why Undo is easy: showing an earlier step is just step_i - 1.
"""

import textwrap
import tkinter as tk
from tkinter import ttk, messagebox

from cctv_scenario import (
    MAP,
    WALL_COST,
    covered_by,
    make_covers,
    price,
    read_pillars,
    get_walls,
    get_streets,
    trace,
)


# Colours.
WALL_COL = "#3a3a3f"        # dark building squares
PLAIN_COL = "#ece8df"       # street squares when coverage tint is switched off
WATCHED_COL, WATCHED_TXT = "#cfe3d4", "#5d7d65"   # green = watched
BLIND_COL, BLIND_TXT = "#f2b8b5", "#7d2e2b"   # red = still blind
WALL_CAM_COL, POLE_CAM_COL, PILLAR_COL = "#228be6", "#7048e8", "#f76707"  # W1 / P3 / pillar
HL_COLOUR, HL_TEXT = "#ffe066", "#000000"          # yellow highlight for running line
# Outline colour per step tone: green = mounted, red = pruned/bad,
# orange = unmounted (undo), purple = finished layout.
TONE_COLOURS = {"valid": "#2f9e44", "blocked": "#e03131", "undo": "#f08c00", "solution": "#7048e8"}
# Function-panel colours. Tkinter Canvas has no blur, so "glow" is a
# thick pale outer outline plus a solid inner one (see _draw_code).
DIM_COL = "#64748b"            # slate: call-stack ancestors / secondary lines
IDLE_COL = "#ced4da"       # light grey outline for idle boxes
SETUP_FILL = "#f1f3f5"     # dim fill for Load-only setup boxes
ARROW_COL = "#adb5bd"           # faint static arrows
ACTIVE_ARROW_COL = "#228be6"    # active arrow when the step has no tone

# Variable watch panel: two labelled blocks in a 3-column grid.
# "global" rows track trace()-scope variables every search/rank frame
# shares (walls/streets/covers are precomputed once there; k/L/U,
# the chosen trail, best costs/layout and the branch counters live
# there too); "frame" rows track the active frame's own locals.
# Each row's text comes from the step's frozen "vals" (plus step
# counters) via _watch_text(); a row whose text differs from the
# previous step's is highlighted, so the audience sees exactly what
# this step changed.
WATCH_ROWS = [
    ("k_bounds", "k / L / U", "global"),
    ("pillars_range", "pillars / R", "global"),
    ("map_globals", "walls / streets", "global"),
    ("pillar_cover", "pillar cover $", "global"),
    ("chosen", "chosen", "global"),
    ("on_map", "on map", "global"),
    ("best_layout", "best layout", "global"),
    ("counters", "branches", "global"),
    ("best_costs", "best costs", "global"),
    ("blind_frame", "blind", "frame"),
    ("first_blind", "first blind", "frame"),
    ("candidate", "candidate", "frame"),
    ("slots", "slots", "frame"),
    ("cost_spent", "cost spent", "frame"),
    ("max_new", "max new", "frame"),
]
WATCH_CHANGED = "#fff3bf"   # pale yellow: value changed by this step

# Nested-panel geometry constants kept for the inspection helpers
# (_peek_list/_fit_peeks still compute chip/cycle targets).
MAX_PEEKS = 4
PEEK_H = 24
SNIPPET_LH = 15
FONT_MIN = 12
FONT_MAX = 16
ANIM_MS = 30
ANIM_STEPS = 8


# The CCTV functions shown as nested frames/chips. Every function
# that produces the playback tape in trace() is shown with ALL of
# its algorithmic lines, and the helpers trace() runs silently while
# loading/precomputing (get_walls/get_streets, the sees/blocked/
# line_hits_box geometry, covered_by, and the greedy/min_cams
# bounds) have their own boxes too -- display only: those run once
# at Load, so they are reached by clicking a chip or pressing F and
# produce no tape steps of their own.
# NOT shown: best_cover (+ its duplicate search) and draw_map,
# which this GUI never uses (demo/experiment/terminal only).
# Docstrings, comments and tape-recording plumbing (the
# add_step/emit/watch definitions, cap checks, and the recording
# sort prep in search()) are omitted; the sort is shown in its
# clean form as options.sort(key=rank), with rank() below.
# Lines are real code copied from cctv_scenario.py, long lines are
# wrapped onto a continuation row, and the indent is compressed to
# 2 spaces per level so the code fits the boxes. Lines are locally
# numbered from 1 per box. Each trace step records
# "func"/"lines"/"stack"/"arrow"/"depth" for the stepped boxes.
CODE = {
    "read_pillars": {
        "title": "read_pillars(text, grid)",
        "code_lines": [
            "text = (text or \"\").strip()",
            "if not text:",
            "  return set()",
            "walls = get_walls(grid)",
            "nrows = len(grid)",
            "ncols = len(grid[0])",
            "sites = set()",
            "for entry in text.split(\",\"):",
            "  entry = entry.strip()",
            "  if not entry:",
            "    continue",
            "  if \":\" not in entry:",
            "    raise ValueError(f\"bad pillar entry '{entry}', use row:col in 1..{nrows}\")",
            "  r_txt, c_txt = entry.split(\":\", 1)",
            "  row = int(r_txt.strip()) - 1",
            "  col = int(c_txt.strip()) - 1",
            "  if not (0 <= row < nrows and 0 <= col < ncols):",
            "    raise ValueError(f\"pillar ({row + 1}:{col + 1}) outside 1..{nrows}\")",
            "  if (row, col) in walls:",
            "    raise ValueError(f\"pillar ({row + 1}:{col + 1}) sits inside a building\")",
            "  sites.add((row, col))",
            "return sites",
        ],
    },
    "get_walls": {
        "title": "get_walls(grid)",
        "code_lines": [
            "walls = set()",
            "for row, line in enumerate(grid):",
            "  for col, map_character in enumerate(line):",
            "    if map_character == \"#\":",
            "      walls.add((row, col))",
            "return walls",
        ],
    },
    "get_streets": {
        "title": "get_streets(grid)",
        "code_lines": [
            "streets = set()",
            "for row, line in enumerate(grid):",
            "  for col, map_character in enumerate(line):",
            "    if map_character == \".\":",
            "      streets.add((row, col))",
            "return streets",
        ],
    },
    "trace": {
        "title": "trace(grid, pillars, cam_range)",
        "code_lines": [
            "pillars = set(pillars)",
            "walls = get_walls(grid)",
            "streets = get_streets(grid)",
            "covers = make_covers(streets, walls, cam_range)",
            "prices = {}",
            "for site in streets:",
            "  prices[site] = price(site, walls)",
            "pillar_cover = covered_by(pillars, covers)",
            "pillar_cost = sum(prices[site] for site in pillars)",
            "steps = []",
            "branches = 0",
            "done_count = 0",
            "best_done = None",
            "best_done_cost = math.inf",
            "most_one = max(len(watched) for watched in covers.values())",
            "blind_start = len(set(streets) - pillar_cover)",
            "L = max(len(pillars), len(pillars) + min_cams(blind_start, most_one))",
            "greedy_sites = greedy(streets, walls, covers, pillars)",
            "U = max(len(greedy_sites), L)",
            "cut = False",
            "summary = {\"k\": None, \"best_sites\": None, \"best_cost\": None, \"per_k\": [], \"tries\": 0, \"U\": U, \"L\": L, \"pillars\": sorted(pillars), \"cam_range\": cam_range}",
            "for k in range(L, U + 1):",
            "  extra = k - len(pillars)",
            "  best_k_sites = None",
            "  best_k_cost = math.inf",
            "  tries_k = 0",
            "  search([], set(pillar_cover))",
            "  summary[\"tries\"] += tries_k",
            "  found = best_k_sites is not None",
            "  summary[\"per_k\"].append((k, tries_k, found))",
            "  if found:",
            "    summary.update({\"k\": k, \"best_sites\": sorted(set(best_k_sites) | pillars), \"best_cost\": best_k_cost})",
            "    break",
            "return steps, cut, summary",
        ],
    },
    "make_covers": {
        "title": "make_covers(...)",
        "code_lines": [
            "covers = {}",
            "for site in streets:",
            "  covers[site] =",
            "    sees(site, cam_range,",
            "      walls, streets)",
            "return covers",
        ],
    },
    "price": {
        "title": "price(site, walls)",
        "code_lines": [
            "row, col = site",
            "dirs = ((1, 0), (-1, 0),",
            "  (0, 1), (0, -1))",
            "for drow, dcol in",
            "  dirs:",
            "  nb = (row + drow,",
            "    col + dcol)",
            "  if nb in walls:",
            "    return WALL_COST",
            "return POLE_COST",
        ],
    },
    "sees": {
        "title": "sees(site, cam_range, walls, streets)",
        "code_lines": [
            "if walls is None:",
            "  walls = get_walls(grid)",
            "if streets is None:",
            "  streets = get_streets(grid)",
            "watched = set()",
            "row, col = site",
            "for row2, col2 in streets:",
            "  distance = math.hypot(row - row2, col - col2)",
            "  if distance <= cam_range + 1e-9:",
            "    if not blocked(site, (row2, col2), walls):",
            "      watched.add((row2, col2))",
            "return watched",
        ],
    },
    "blocked": {
        "title": "blocked(cam_sq, target_sq, walls)",
        "code_lines": [
            "x1, y1 = cam_sq[1] + 0.5, cam_sq[0] + 0.5",
            "x2, y2 = target_sq[1] + 0.5, target_sq[0] + 0.5",
            "for brow, bcol in walls:",
            "  if line_hits_box(x1, y1, x2, y2, bcol, bcol + 1, brow, brow + 1):",
            "    return True",
            "return False",
        ],
    },
    "line_hits_box": {
        "title": "line_hits_box(x1, y1, x2, y2, xmin, xmax, ymin, ymax)",
        "code_lines": [
            "dx = x2 - x1",
            "dy = y2 - y1",
            "enter = 0.0",
            "leave = 1.0",
            "edges = ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1))",
            "for rate, dist in edges:",
            "  if abs(rate) < eps:",
            "    if dist < 0:",
            "      return False",
            "  else:",
            "    t = dist / rate",
            "    if rate < 0:",
            "      if t > leave:",
            "        return False",
            "      if t > enter:",
            "        enter = t",
            "    else:",
            "      if t < enter:",
            "        return False",
            "      if t < leave:",
            "        leave = t",
            "return enter <= leave + eps",
        ],
    },
    "covered_by": {
        "title": "covered_by(sites, covers)",
        "code_lines": [
            "covered = set()",
            "for site in sites:",
            "  covered.update(covers.get(site, set()))",
            "return covered",
        ],
    },
    "greedy": {
        "title": "greedy(streets, walls, covers, pillars)",
        "code_lines": [
            "covered = covered_by(pillars, covers)",
            "picked = list(pillars)",
            "while True:",
            "  blind = set(streets) - covered",
            "  if not blind:",
            "    break",
            "  best_site = None",
            "  best_new = -1",
            "  for site in sorted(streets):",
            "    if site in picked:",
            "      continue",
            "    new_n = len(covers[site] - covered)",
            "    beats_best = new_n > best_new",
            "    ties_cheaper = (new_n == best_new and best_site is not None and price(site, walls) < price(best_site, walls))",
            "    if beats_best or ties_cheaper:",
            "      best_site = site",
            "      best_new = new_n",
            "  if best_site is None or best_new <= 0:",
            "    break",
            "  picked.append(best_site)",
            "  covered.update(covers[best_site])",
            "return picked",
        ],
    },
    "min_cams": {
        "title": "min_cams(blind_n, most_one)",
        "code_lines": [
            "if blind_n <= 0:",
            "  return 0",
            "if most_one <= 0:",
            "  return blind_n",
            "return (blind_n + most_one - 1) // most_one",
        ],
    },
    "search": {
        "title": "search(chosen, covered)",
        "code_lines": [
            "branches += 1",
            "tries_k += 1",
            "blind = set(streets) - covered",
            "if not blind:",
            "  done_count += 1",
            "  cost = pillar_cost + sum(prices[site] for site in chosen)",
            "  full_sites = sorted(set(chosen) | pillars)",
            "  if cost < best_k_cost:",
            "    best_k_cost = cost",
            "    best_k_sites = list(chosen)",
            "    if cost < best_done_cost:",
            "      best_done_cost = cost",
            "      best_done = full_sites",
            "  return",
            "slots = extra - len(chosen)",
            "if slots <= 0: return",
            "unused = [site for site in streets if site not in chosen and site not in pillars]",
            "best_new = 0",
            "for site in unused:",
            "  new_n = len(covers[site] - covered)",
            "  if new_n > best_new:",
            "    best_new = new_n",
            "if best_new <= 0 or len(blind) > slots * best_new: return",
            "spent = pillar_cost + sum(prices[site] for site in chosen)",
            "if spent + slots * WALL_COST > best_k_cost: return",
            "first_blind = sorted(blind)[0]",
            "options = [site for site in unused if first_blind in covers[site]]",
            "options.sort(key=rank)",
            "for site in options:",
            "  chosen.append(site)",
            "  full = search(chosen, covered | covers[site])",
            "  chosen.pop()",
            "return False",
        ],
    },
    "rank": {
        "title": "rank(site)",
        "code_lines": [
            "def rank(site):",
            "  new_streets = len(",
            "    covers[site]",
            "    - covered)",
            "  return (-new_streets,",
            "    prices[site],",
            "    site[0], site[1])",
        ],
    },
}

# Short display name used in the explanation prefix, e.g. "search() > 7 - ...".
FUNC_NAMES = {
    "read_pillars": "read_pillars()",
    "get_walls": "get_walls()",
    "get_streets": "get_streets()",
    "trace": "trace()",
    "make_covers": "make_covers()",
    "sees": "sees()",
    "blocked": "blocked()",
    "line_hits_box": "line_hits_box()",
    "price": "price()",
    "covered_by": "covered_by()",
    "greedy": "greedy()",
    "min_cams": "min_cams()",
    "search": "search()",
    "rank": "rank()",
}

# Display-only boxes: these run while loading/precomputing (or, for
# the bounds helpers, once inside trace() before the first search
# step), so during playback they stay dimmed/tagged and are reached
# via chips/F inspection rather than as live frames. covered_by is
# deliberately not here: it also runs throughout playback (inside
# every recorded step and the map tint), so its chip reads "idle".
SETUP_ONLY = {"read_pillars", "get_walls", "get_streets", "make_covers",
              "sees", "blocked", "line_hits_box", "price",
              "greedy", "min_cams"}

# Stable function order for the absent-function chip rail and for
# keyboard manual-inspection cycling, in rough execution order.
FUNC_ORDER = {
    "read_pillars": (0, 0),
    "get_walls": (0, 1),
    "get_streets": (0, 2),
    "trace": (0, 3),
    "make_covers": (0, 4),
    "sees": (0, 5),
    "blocked": (0, 6),
    "line_hits_box": (0, 7),
    "price": (0, 8),
    "covered_by": (0, 9),
    "greedy": (0, 10),
    "min_cams": (0, 11),
    "search": (0, 12),
    "rank": (0, 13),
}


class CctvGUI:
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
        main_window.title("Street CCTV — Minimum-Cover Visualizer")
        main_window.geometry("1440x840")
        main_window.minsize(1180, 740)

        # Playback state: which step we are showing, and whether the
        # auto-play timer is running.
        self.is_playing = False
        self.steps = []
        self.step_i = 0
        self.cut_off = False
        self.search_summary = {}

        # The map is fixed (everyone shows the same numbers in the viva).
        self.rows = list(MAP)
        self.walls = get_walls(self.rows)
        self.streets = get_streets(self.rows)
        self.pillars = set()
        self.cam_range = 2
        self.covers = {}
        # Manual inspection fronting (does not change the current tape step).
        self.viewing = None
        self.view_ord = None
        self.view_kind = None
        self._prev_keys = None
        self._anim_id = None
        self._anim_keys = frozenset()

        # ---- Top controls, row 1: pillars + Load ----
        top_frame = ttk.Frame(main_window, padding=(8, 8, 8, 0))
        top_frame.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(top_frame, text="map: 6x6 fixed (## walls)").pack(side="left")
        ttk.Label(top_frame, text="pillars (row:col 1..6)").pack(side="left", padx=(8, 2))
        self.pillar_var = tk.StringVar(value="")
        ttk.Entry(top_frame, width=14, textvariable=self.pillar_var).pack(side="left")
        ttk.Button(top_frame, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls (same row): range, what to show, playback speed ----
        more_frame = top_frame
        ttk.Label(more_frame, text="range R").pack(side="left")
        self.cam_range_var = tk.IntVar(value=2)
        ttk.Spinbox(more_frame, from_=1, to=4, width=3,
                    textvariable=self.cam_range_var).pack(side="left", padx=4)
        self.show_prunes_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(more_frame, text="show pruned branches",
                        variable=self.show_prunes_var).pack(side="left", padx=(10, 0))
        self.show_race_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(more_frame, text="show coverage race",
                        variable=self.show_race_var).pack(side="left", padx=(6, 0))
        self.show_coverage_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(more_frame, text="show coverage", variable=self.show_coverage_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(more_frame, text="delay ms").pack(side="left", padx=(10, 2))
        self.delay_var = tk.IntVar(value=300)
        ttk.Scale(more_frame, from_=30, to=1000, variable=self.delay_var,
                  orient="horizontal", length=100).pack(side="left")

        # ---- Middle: map on the left, function panel on the right ----
        middle_area_frame = ttk.Frame(main_window, padding=8)
        middle_area_frame.pack(fill="both", expand=True)
        middle_area_frame.columnconfigure(0, weight=1)
        middle_area_frame.columnconfigure(1, weight=3)
        middle_area_frame.rowconfigure(0, weight=1)

        map_area_frame = ttk.Frame(middle_area_frame)
        map_area_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.street_map_canvas = tk.Canvas(map_area_frame, highlightthickness=0, bg=main_window.cget("bg"))
        self.street_map_canvas.pack(fill="both", expand=True)
        # Redraw whenever the window is resized.
        self.street_map_canvas.bind("<Configure>", lambda event: self._render())
        self._build_legend(map_area_frame)

        # Right column (75%): nested-recursion canvas on top, then the
        # variables block below it (code > variables > explanation,
        # with the explanation inline beside the highlighted line).
        # The canvas draws chips and the nested frame stack.
        right_frame = ttk.Frame(middle_area_frame)
        right_frame.grid(row=0, column=1, sticky="nsew")
        code_frame = ttk.Frame(right_frame, padding=0)
        code_frame.pack(fill="both", expand=True)
        self.code_canvas = tk.Canvas(code_frame, highlightthickness=0,
                                   bg=main_window.cget("bg"))
        self.code_canvas.pack(side="left", fill="both", expand=True)
        # Scrolling for tall frames / deep stacks: the nested stack is
        # drawn in virtual coordinates and this scrollbar (plus the
        # mouse wheel) moves the viewport. Playback auto-follows the
        # executing line on step changes; a manual scroll is kept
        # across redraws of the same step (resize, inspection).
        self.code_scroll_y = 0.0
        self._code_manual_scroll = False
        self._scroll_step_idx = None
        self._insp_key = None
        self._code_max_scroll = 0
        self._code_content_h = 0
        self._code_viewport_h = 0
        self._code_line_px = 20
        self.code_scrollbar = ttk.Scrollbar(
            code_frame, orient="vertical", command=self._on_code_scrollbar)
        self.code_scrollbar.pack(side="right", fill="y")
        self.code_canvas.bind(
            "<Configure>",
            lambda event: self._render(keep_view=True, animate_peeks=False))
        self.code_canvas.bind("<Button-1>", self._on_click)
        self.code_canvas.bind("<Motion>", self._on_move)
        self.code_canvas.bind("<MouseWheel>", self._on_code_wheel)
        self.code_canvas.bind("<Button-4>", self._on_code_wheel)
        self.code_canvas.bind("<Button-5>", self._on_code_wheel)

        # ---- Variable watch: Globals block + This-frame block ----
        # Three stable columns per block. Globals are the trace()-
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
                ("Globals — shared by every frame (trace scope)", "global"),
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
                      "sites shown 1-based as on the map (the code counts from 0)",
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
        """Small colour key under the map: W1=$1 wall, P3=$3 pole, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        legend.columnconfigure(0, weight=1)
        legend.columnconfigure(1, weight=1)
        items = [(WALL_CAM_COL, "W1 wall $1"), (POLE_CAM_COL, "P3 pole $3"),
                 (PILLAR_COL, "pillar"), (WALL_COL, "building"),
                 (WATCHED_COL, "watched"), (BLIND_COL, "blind")]
        for item_index, (colour, text) in enumerate(items):
            item_frame = ttk.Frame(legend)
            item_frame.grid(row=item_index // 2, column=item_index % 2, sticky="w", padx=(0, 8), pady=1)
            tk.Label(item_frame, bg=colour, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(item_frame, text=text).pack(side="left")
        ttk.Label(parent,
                  text="circle = range halo · +N = new streets added · yellow = blind target",
                  wraplength=280, foreground="#495057").pack(anchor="w")

    # ----- loading a new problem -----
    def reload(self):
        """Read pillars + range from the widgets and rebuild the step tape."""
        self.on_pause()
        try:
            self.pillars = read_pillars(self.pillar_var.get(), self.rows)
            self.cam_range = int(self.cam_range_var.get())
            if self.cam_range < 1 or self.cam_range > 4:
                raise ValueError("range R must be 1..4")
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return

        # Coverage depends only on the range, so precompute it once here.
        # The trace itself recomputes its own copy inside cctv_scenario.
        self.covers = make_covers(self.streets, self.walls, self.cam_range)
        self.steps, self.cut_off, self.search_summary = trace(
            self.rows, self.pillars, self.cam_range, self.show_prunes_var.get(),
            self.show_race_var.get())
        self.step_i = 0
        self._prev_keys = None
        self.code_scroll_y = 0.0
        self._code_manual_scroll = False
        self._scroll_step_idx = None
        self._insp_key = None
        self._render(animate_peeks=False)
        # At startup the canvas may not have its real size yet when
        # reload() first renders, which can leave step 0 scrolled
        # part-way. Once layout settles, reset the scroll to the top.
        try:
            self.main_window.after_idle(self._reset_code_scroll)
        except Exception:
            pass

    def _reset_code_scroll(self, retries=0):
        """Scroll the code panel back to the top and redraw live.

        Retries briefly until the canvas has its real (mapped) size:
        rendering before that would just re-scroll from the tiny
        initial viewport.
        """
        if (retries < 40
                and (self.code_canvas.winfo_width() < 200
                     or self.code_canvas.winfo_height() < 200)):
            self.main_window.after(
                50, lambda: self._reset_code_scroll(retries + 1))
            return
        self.code_scroll_y = 0.0
        self._code_manual_scroll = False
        self._scroll_step_idx = None
        self._insp_key = None
        if self.steps:
            self._render(animate_peeks=False)

    # ----- drawing the street map on the canvas -----
    def _draw_board(self):
        """Draw the current step's map: buildings, tint, cameras, race."""
        step = self.steps[self.step_i]
        cameras = set(step["cams"])
        covered = covered_by(cameras, self.covers)
        blind = set(self.streets) - covered

        nrows = len(self.rows)
        ncols = len(self.rows[0])
        canvas = self.street_map_canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        can_w = max(canvas.winfo_width(), 60)
        can_h = max(canvas.winfo_height(), 60)
        margin = 24
        sq_px = max(14, min((can_w - margin) // ncols,
                                (can_h - margin) // nrows))
        # Top-left corner of the map, centred inside the canvas.
        map_left_x = margin + max(0, (can_w - margin - sq_px * ncols) // 2)
        map_top_y = margin + max(0, (can_h - margin - sq_px * nrows) // 2)
        small_font_size = max(7, sq_px // 6)
        large_font_size = max(10, sq_px // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(ncols):
            canvas.create_text(map_left_x + column * sq_px + sq_px // 2,
                               map_top_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")
        for row in range(nrows):
            canvas.create_text(map_left_x - 12, map_top_y + row * sq_px + sq_px // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")

        show_coverage = self.show_coverage_var.get()
        for row in range(nrows):
            for column in range(ncols):
                left_edge = map_left_x + column * sq_px
                top_edge = map_top_y + row * sq_px
                right_edge = left_edge + sq_px
                bottom_edge = top_edge + sq_px
                cell = (row, column)

                # Buildings: dark square with a '#', nothing else drawn.
                if cell in self.walls:
                    canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=WALL_COL, outline="#868e96")
                    canvas.create_text((left_edge + right_edge) / 2, (top_edge + bottom_edge) / 2, text="#",
                                       fill="#adb5bd", font=("Helvetica", large_font_size, "bold"))
                    continue

                # Street square: green if watched, red if blind.
                if show_coverage:
                    if cell in covered:
                        fill_colour = WATCHED_COL
                    else:
                        fill_colour = BLIND_COL
                else:
                    fill_colour = PLAIN_COL
                canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=fill_colour, outline="#868e96")

                # Tiny centre mark: '·' watched, '!' blind (street squares only).
                if cell in covered:
                    cov_txt = "·"
                    cov_col = WATCHED_TXT
                else:
                    cov_txt = "!"
                    cov_col = BLIND_TXT
                if cell not in cameras and show_coverage:
                    canvas.create_text((left_edge + right_edge) / 2, (top_edge + bottom_edge) / 2 - sq_px * 0.22,
                                       text=cov_txt, fill=cov_col,
                                       font=("Helvetica", small_font_size, "bold"))

                # Camera: coloured oval with its cost digit (or F for a pillar).
                # The old $1/$3 corner tags are omitted at the narrow board
                # width; marker colour/digit and the variables convey cost.
                if cell in cameras:
                    is_fixed_pillar = cell in self.pillars
                    is_wall = price(cell, self.walls) == WALL_COST
                    if is_fixed_pillar:
                        cam_col = PILLAR_COL
                        cam_txt = "F"
                    elif is_wall:
                        cam_col = WALL_CAM_COL
                        cam_txt = "1"
                    else:
                        cam_col = POLE_CAM_COL
                        cam_txt = "3"
                    marker_centre_x = (left_edge + right_edge) / 2
                    marker_centre_y = (top_edge + bottom_edge) / 2
                    cam_r = sq_px * 0.30
                    canvas.create_oval(marker_centre_x - cam_r, marker_centre_y - cam_r,
                                       marker_centre_x + cam_r, marker_centre_y + cam_r,
                                       fill=cam_col, outline="white", width=2)
                    canvas.create_text(marker_centre_x, marker_centre_y, text=cam_txt,
                                       fill="white", font=("Helvetica", large_font_size, "bold"))

        # Faint range circles around each camera. These are only a guide:
        # the exact watched set is the green/red tint above, because
        # buildings block parts of the circle.
        for row, column in sorted(cameras):
            marker_centre_x = map_left_x + column * sq_px + sq_px / 2
            marker_centre_y = map_top_y + row * sq_px + sq_px / 2
            canvas.create_oval(marker_centre_x - self.cam_range * sq_px,
                               marker_centre_y - self.cam_range * sq_px,
                               marker_centre_x + self.cam_range * sq_px,
                               marker_centre_y + self.cam_range * sq_px,
                               outline="#adb5bd", dash=(4, 3))

        # Coverage race (only on "scan" steps): yellow dashed ring on the
        # blind street being covered, +N badges on every candidate that
        # can see it, thick green ring on the winner.
        ranked = step.get("ranked")
        blind_target = step.get("first_blind")
        if blind_target is not None:
            row2, col2 = blind_target
            canvas.create_rectangle(map_left_x + col2 * sq_px + 2,
                                    map_top_y + row2 * sq_px + 2,
                                    map_left_x + (col2 + 1) * sq_px - 2,
                                    map_top_y + (row2 + 1) * sq_px - 2,
                                    outline=HL_COLOUR, width=3, dash=(3, 2))
        if ranked:
            for rank_i, (site, adds, site_price) in enumerate(ranked):
                row, column = site
                left_edge = map_left_x + column * sq_px
                top_edge = map_top_y + row * sq_px
                right_edge = left_edge + sq_px
                bottom_edge = top_edge + sq_px
                is_winner = rank_i == 0
                if is_winner:
                    ring_col = TONE_COLOURS["valid"]
                    ring_w = 3
                    badge_col = "#2f9e44"
                else:
                    ring_col = "#adb5bd"
                    ring_w = 1
                    badge_col = "#495057"
                canvas.create_rectangle(left_edge + 2, top_edge + 2, right_edge - 2, bottom_edge - 2,
                                        outline=ring_col, width=ring_w)
                # At narrow cell sizes keep only the winner's +N badge.
                if is_winner or sq_px >= 44:
                    canvas.create_text(left_edge + 5, top_edge + 4, text=f"+{adds}", anchor="nw",
                                       font=("Helvetica", small_font_size + 1, "bold"),
                                       fill=badge_col)

        # Coloured outline around the square this step is about.
        if step["cell"] and step["tone"]:
            row, column = step["cell"]
            outline_col = TONE_COLOURS[step["tone"]]
            canvas.create_rectangle(map_left_x + column * sq_px + 2,
                                    map_top_y + row * sq_px + 2,
                                    map_left_x + (column + 1) * sq_px - 2,
                                    map_top_y + (row + 1) * sq_px - 2,
                                    outline=outline_col, width=4)

    # ----- nested-recursion panel (prototype, ui-alternative) -----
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
            if func == "search":
                if responsible == func:
                    ancestor_count = max(depth - 1, 0)
                else:
                    ancestor_count = max(depth, 1)
                frames.extend((func, ordinal) for ordinal in range(1, ancestor_count + 1))
            else:
                frames.append((func, 1))
        if frames and responsible != "search" and frames[-1][0] == responsible:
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
        # Back to the live step: drop any inspection scroll so the
        # live auto-follow re-engages on the executing line.
        self._code_manual_scroll = False
        self._insp_key = None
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
        active_ordinal = (step.get("depth") or 1) if responsible == "search" else 1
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

    def _redraw_code(self):
        """Redraw just the code panel at the current scroll offset."""
        if self.steps:
            self._draw_code(self.steps[self.step_i], _animate_peeks=False)

    def _apply_code_scroll(self, target_y):
        """Clamp + store a manual scroll offset, then redraw."""
        self._stop_anim()
        self.code_scroll_y = max(0.0, min(self._code_max_scroll, target_y))
        self._code_manual_scroll = True
        self._redraw_code()

    def _on_code_scrollbar(self, *args):
        """Scrollbar drags/arrow clicks: move the code viewport."""
        if not args:
            return
        if args[0] == "moveto":
            self._apply_code_scroll(float(args[1]) * self._code_content_h)
        elif args[0] == "scroll":
            delta = int(args[1])
            step_px = (max(20.0, self._code_viewport_h * 0.9)
                       if len(args) > 2 and args[2] == "pages"
                       else self._code_line_px)
            self._apply_code_scroll(self.code_scroll_y + delta * step_px)

    def _on_code_wheel(self, event):
        """Mouse wheel over the code panel: scroll three lines a notch."""
        if not self.steps:
            return
        num = getattr(event, "num", 0)
        if num == 4:
            units = -3
        elif num == 5:
            units = 3
        elif getattr(event, "delta", 0):
            clicks = max(1, abs(int(event.delta)) // 120)
            units = (-3 if event.delta > 0 else 3) * clicks
        else:
            return
        self._apply_code_scroll(self.code_scroll_y + units * self._code_line_px)
        return "break"

    # ----- prototype nested-recursion view (ui-alternative branch) -----

    def _frame_chain(self, step):
        """Live frames root -> leaf as (func, ordinal), active frame last."""
        responsible = step.get("func")
        chain = self._all_frames(step)
        ordinal = (step.get("depth") or 1) if responsible == "search" else 1
        if responsible and (not chain or chain[-1] != (responsible, ordinal)):
            chain.append((responsible, ordinal))
        return chain

    def _paused_line(self, func, ordinal, child_func, step):
        """Display row where this waiting frame is paused (its call line)."""
        if func == "trace":
            return 27
        if func == "search":
            if child_func == "rank":
                return 28
            return 31
        for line_func, line_number in step.get("lines") or []:
            if line_func == func:
                return line_number
        return 1

    def _frame_header(self, func, ordinal, is_active, child_func, step):
        """Frame title carrying this frame's frozen variables (1-based sites)."""
        vals = step.get("vals") or {}
        state = "▶ running" if is_active else "|| waiting"

        def site_txt(site):
            return f"({site[0] + 1},{site[1] + 1})"

        def sites_txt(sites):
            return "[" + ", ".join(site_txt(site) for site in sites) + "]"

        if func == "search":
            if is_active:
                chosen = list(vals.get("chosen") or ())
            else:
                chosen = list((vals.get("chosen") or ())[:max(0, ordinal - 1)])
            blind_n = None
            covers = getattr(self, "covers", None)
            streets = getattr(self, "streets", None)
            pillars = getattr(self, "pillars", None)
            if is_active and vals.get("blind") is not None:
                # The active frame's own blind variable (matches the watch).
                blind_n = len(vals["blind"])
            elif covers and streets is not None and pillars is not None:
                covered = set()
                for site in list(pillars) + chosen:
                    covered |= covers.get(site, set())
                blind_n = len(set(streets) - covered)
            blind_txt = f"blind={blind_n}" if blind_n is not None else "blind=—"
            return (f"search() · frame {ordinal} · chosen={sites_txt(chosen)} "
                    f"· {blind_txt} · {state}")
        if func == "trace":
            k_txt = f" · k={vals['k']}" if vals.get("k") is not None else ""
            return f"trace(){k_txt} · {state}"
        if func == "rank":
            extra = ""
            if vals.get("site") is not None:
                extra = f" · site={site_txt(vals['site'])}"
                if vals.get("adds") is not None:
                    extra += f" · +{vals['adds']} new"
            return f"rank(site){extra} · {state}"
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
        height exceeds the canvas the stack scrolls (scrollbar/wheel,
        auto-following the executing line on step changes); on
        backtrack the child simply disappears and the parent (now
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

        # --- absent-function chips (header rows above the frames) ---
        # With every helper now boxed, the absent list outgrows one
        # row, so chips wrap onto as many rows as the panel width
        # needs; chips_bottom (used by both paths below) accounts
        # for all of them. Layout is precomputed here, but drawing
        # still happens via draw_chips() at the end of each path, so
        # a scrolled deep stack cannot paint over the chips.
        _, _, represented = self._peek_list(step)
        chip_layout = []
        chip_x = left
        chip_y = pad
        for func in [name for name in sorted(CODE, key=lambda n: FUNC_ORDER[n])
                     if name not in represented]:
            if self.viewing == func:
                state = "inspecting"
            elif func in SETUP_ONLY:
                state = "setup"
            else:
                state = "idle"
            chip_text = f"{self._short_name(func)} · {state}"
            chip_width = min(right - left, text_width(chip_text, 10) + 18)
            if chip_x + chip_width > right and chip_x > left:
                chip_x = left
                chip_y += 30
            chip_layout.append((func, chip_x, chip_y, chip_width, chip_text))
            chip_x += chip_width + 6
        if chip_layout:
            chips_bottom = chip_y + 30

        def draw_chips():
            for func, chip_x, chip_y, chip_width, chip_text in chip_layout:
                is_inspected = self.viewing == func
                manual_tag = self._tag(func, 1, "absent")
                canvas.create_rectangle(
                    chip_x, chip_y, chip_x + chip_width, chip_y + 24,
                    fill="#ffe8cc" if is_inspected else (SETUP_FILL if func in SETUP_ONLY else "white"),
                    outline="#f08c00" if is_inspected else "#adb5bd", width=2 if is_inspected else 1,
                    tags=(manual_tag,))
                canvas.create_text(
                    chip_x + chip_width / 2, chip_y + 12, text=chip_text, anchor="center",
                    font=("TkFixedFont", 10, "bold" if is_inspected else "normal"),
                    fill="#212529", tags=(manual_tag,))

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
            if front_function == "search" and front_ordinal > 1:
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
            # Tall boxes (line_hits_box, greedy, the expanded trace/
            # search) may not fit the card even at the smallest fit
            # size: scroll them with the same scrollbar/wheel as the
            # live stack instead of truncating the last lines.
            insp_wrapped = wrapped_for(self._code_rows(front_function), left)
            insp_content_h = sum(len(subs) for _, subs in insp_wrapped) * fit_spacing
            insp_area_h = max(1, card_bottom - 4 - code_top)
            insp_key = (front_function, front_ordinal)
            if getattr(self, "_insp_key", None) != insp_key:
                self._insp_key = insp_key
                self.code_scroll_y = 0.0
                self._code_manual_scroll = False
            self._code_content_h = insp_content_h
            self._code_viewport_h = insp_area_h
            self._code_max_scroll = max(0, insp_content_h - insp_area_h)
            self._code_line_px = fit_spacing
            self.code_scroll_y = max(0.0, min(self._code_max_scroll,
                                              self.code_scroll_y))
            y = code_top - self.code_scroll_y
            for logical_row, subs in insp_wrapped:
                is_hl = any((front_function, number) in hl_set for number in logical_row["numbers"])
                for sub_index, sub_text in enumerate(subs):
                    if y >= code_top and y + fit_spacing <= card_bottom - 2:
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
            if hasattr(self, "code_scrollbar"):
                if insp_content_h > 0:
                    self.code_scrollbar.set(
                        self.code_scroll_y / insp_content_h,
                        min(1.0, (self.code_scroll_y + insp_area_h) / insp_content_h))
                else:
                    self.code_scrollbar.set(0.0, 1.0)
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
        # Position the stack in virtual (scrollable) coordinates:
        # frame tops start at the area top minus the scroll offset.
        # On a step change the offset auto-follows the executing line
        # (scrolling only as far as needed to reveal it); a manual
        # wheel/scrollbar scroll is preserved across same-step redraws
        # (window resize, inspection cycling). Deep stacks therefore
        # scroll instead of clipping ancestors off the top.
        viewport_h = max(1, area_bottom - area_top)
        max_scroll = max(0, total - viewport_h)
        self._code_max_scroll = max_scroll
        self._code_content_h = total
        self._code_viewport_h = viewport_h
        self._code_line_px = spacing
        active_rel = sum(frame["own_h"] + child_gap for frame in frames[:-1])
        hl_offset = header_h + 2
        for logical_row, subs in frames[-1]["wrapped"]:
            if any((frames[-1]["func"], number) in hl_set
                   for number in logical_row["numbers"]):
                break
            hl_offset += len(subs) * spacing
        hl_rel = active_rel + hl_offset
        step_idx = self.step_i if self.steps else None
        if self._scroll_step_idx != step_idx or not self._code_manual_scroll:
            scroll = self.code_scroll_y
            if hl_rel < scroll:
                scroll = max(0, hl_rel - 8)
            elif hl_rel + spacing > scroll + viewport_h:
                scroll = hl_rel + spacing - viewport_h + 8
            self.code_scroll_y = max(0, min(max_scroll, scroll))
            self._code_manual_scroll = False
        else:
            self.code_scroll_y = max(0, min(max_scroll, self.code_scroll_y))
        self._scroll_step_idx = step_idx
        y = area_top - self.code_scroll_y
        for frame in frames:
            frame["top"] = y
            y += frame["own_h"] + child_gap
        if hasattr(self, "code_scrollbar"):
            if total > 0:
                self.code_scrollbar.set(
                    self.code_scroll_y / total,
                    min(1.0, (self.code_scroll_y + viewport_h) / total))
            else:
                self.code_scrollbar.set(0.0, 1.0)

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

        Sites are shown 1-based (as on the map). A variable missing from
        vals was not assigned yet in its frame at the highlighted
        line, so it reads "—". Costs of math.inf (no layout at this k yet)
        read "∞ (none yet)".
        """
        vals = step.get("vals") or {}

        def site_text(site):
            return f"({site[0] + 1},{site[1] + 1})"

        def sites_text(sites):
            return "[" + ", ".join(site_text(site) for site in sites) + "]"

        def cost_text(cost_dollars):
            if cost_dollars is None:
                return "—"
            if cost_dollars == float("inf"):
                return "∞ (none yet)"
            return f"${int(cost_dollars)}"

        def shown(key):
            return str(vals[key]) if key in vals else "—"

        k_bounds_text = (f"k={shown('k')} "
                         f"(new {shown('extra')}) · "
                         f"L={shown('L')} · U={shown('U')}")
        pillar_txt = f"{sites_text(vals.get('pillars') or ())} · R={shown('cam_range')}"
        # Static trace()-scope globals, precomputed once (walls/streets/
        # covers/prices): tracked here so the audience sees they never
        # change while frames come and go — only `chosen` does.
        map_globals_text = (f"{len(getattr(self, 'walls', []))} walls · "
                            f"{len(getattr(self, 'streets', []))} streets")
        if getattr(self, "covers", None):
            pillar_covered = covered_by(self.pillars, self.covers)
            pillar_cost = sum(price(site, self.walls) for site in self.pillars)
            pillar_cover_text = f"{len(pillar_covered)} streets · ${pillar_cost}"
        else:
            pillar_cover_text = "—"
        best_done_sites = step.get("best_done")
        if best_done_sites:
            best_layout_text = (f"{sites_text(best_done_sites)} · "
                                f"{cost_text(step.get('best_cost'))}")
        else:
            best_layout_text = "— none yet"
        chosen_text = sites_text(vals["chosen"]) if "chosen" in vals else "—"
        on_map_text = sites_text(step.get("cams") or ())

        if "blind" not in vals:
            blind_frame_text = "—"
        else:
            blind_sites = vals["blind"]
            if len(blind_sites) == 0:
                blind_frame_text = "0 (full cover)"
            elif len(blind_sites) <= 6:
                blind_frame_text = f"{len(blind_sites)} blind: {sites_text(blind_sites)}"
            else:
                blind_frame_text = f"{len(blind_sites)} blind · first {site_text(blind_sites[0])}"

        first_blind_text = site_text(vals["first_blind"]) if "first_blind" in vals else "—"

        if "site" in vals:
            candidate_text = site_text(vals["site"])
            if "adds" in vals:
                candidate_text += f" (+{vals['adds']} new"
                if "site_price" in vals:
                    candidate_text += f", ${vals['site_price']}"
                candidate_text += ")"
        elif step.get("ranked"):
            best_site, best_new_count, best_cost = step["ranked"][0]
            candidate_text = (f"best {site_text(best_site)} (+{best_new_count} new, ${best_cost}) · "
                              f"{len(step['ranked'])} ranked")
        else:
            candidate_text = "—"

        tries_txt = shown("tries_k")
        counters_text = (f"branches {step.get('branches', '—')} (this k {tries_txt}) · "
                         f"layouts found {step.get('done', '—')}")

        return {
            "k_bounds": k_bounds_text,
            "pillars_range": pillar_txt,
            "map_globals": map_globals_text,
            "pillar_cover": pillar_cover_text,
            "best_layout": best_layout_text,
            "chosen": chosen_text,
            "on_map": on_map_text,
            "blind_frame": blind_frame_text,
            "first_blind": first_blind_text,
            "candidate": candidate_text,
            "slots": shown("slots"),
            "cost_spent": cost_text(vals.get("spent")),
            "max_new": shown("best_new"),
            "best_costs": (f"this k {cost_text(vals.get('best_k_cost'))} · "
                           f"overall {cost_text(step.get('best_cost'))}"),
            "counters": counters_text,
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
        """Redraw everything for the current step (map + panel + status)."""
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
        # line numbers, e.g. "search() > 7 - ..." (secondary highlighted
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

        race_txt = ""
        if step.get("ranked"):
            win_site, win_new, _winning_cost = step["ranked"][0]
            race_txt = (f" | race best +{win_new} at "
                                     f"({win_site[0] + 1},{win_site[1] + 1})")

        if self.cut_off:
            tail = " (truncated)"
        else:
            tail = ""
        self.status_label.config(
            text=f"step {self.step_i}/{len(self.steps) - 1} | {step['label']}{race_txt}{tail}")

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
        """Jump to the next step where a new full-coverage layout was found.

        Every step remembers how many finished layouts existed at that
        moment ("done"). So the next one is simply the next step whose
        sols value is higher than the current one. Past the last layout
        we wrap around to the first one. Pricier/tied layouts count too,
        because the trace records them with a sols increase; the final
        answer (cheapest) is unchanged.
        """
        self.on_pause()
        if not self.steps:
            return
        done_now = self.steps[self.step_i].get("done", 0)

        # Look forward for the next step with more solutions.
        next_i = None
        for i in range(self.step_i + 1, len(self.steps)):
            if self.steps[i].get("done", 0) > done_now:
                next_i = i
                break

        # None ahead: wrap around to the first solution in the tape.
        if next_i is None:
            for i, step in enumerate(self.steps):
                if step.get("done", 0) > 0:
                    next_i = i
                    break
            if next_i is None:
                messagebox.showinfo("Solutions", "No full-coverage layout in this trace.")
                return

        if next_i == self.step_i:
            messagebox.showinfo(
                "Solutions",
                "Only one full-coverage layout in this trace — already showing it.")
            return

        self.step_i = next_i
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    main_window = tk.Tk()
    CctvGUI(main_window)
    main_window.mainloop()


if __name__ == "__main__":
    main()
