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
Right side: sticky stacking cards. The responsible function fills one
            large card showing its whole (curated) real code, with the exact
            executing line highlighted yellow and a pill naming the active
            call. Ancestor call frames peek out above the card as strips
            (deep recursion compresses into a counted strip), a just-returned
            related function (e.g. price) peeks out as a "↩ returned"
            snippet strip, and functions absent from the call path sit in a
            chip header row. Click a strip/chip (or press F / Shift+F) to
            front a function for inspection; Esc returns to the live step.
Variables:  a live watch block directly below the active card freezes each
            variable's current value at the highlighted line (— = not
            assigned yet in this frame); values changed by the current
            step are highlighted.
Below it:   a "function > line: code — why" sentence explains what that
            line just did to the map. Counters live in the variables
            block (k / blind / best / branches); the race winner is also
            named in the status line on scan steps.

Before each mount, a "scan" step ranks every camera that could watch
the first blind street with +N badges (how many NEW streets each one
would add; green ring = winner, yellow dashed ring = the blind street
being fought over). The search still tries every candidate afterwards;
the scan just shows the ranking first.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next layout that
watches every street). Keyboard: Right = Next, Left = Undo, Space = play/pause.
F / Shift+F = front the next/previous function card for inspection
(also click a peek strip or chip); Esc = back to the live step.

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

# Variable watch panel: one row per tracked value, laid out in two blocks
# (even rows left, odd rows right). Each row's text comes from the step's
# frozen "vals" (plus step counters) via _watch_text();
# a row whose text differs from the previous step's is highlighted, so the
# audience sees exactly what this step changed.
WATCH_ROWS = [
    ("k_bounds", "k / L / U"),
    ("pillars_range", "pillars / R"),
    ("chosen", "chosen"),
    ("on_map", "on map"),
    ("blind_frame", "blind"),
    ("first_blind", "first blind"),
    ("candidate", "candidate"),
    ("slots", "slots"),
    ("cost_spent", "cost spent"),
    ("max_new", "max new"),
    ("best_costs", "best costs"),
    ("counters", "branches"),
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


# The six CCTV functions shown as stacking cards/chips. These are the functions that
# actually produce the playback tape in trace(); NOT every
# function in cctv_scenario.py: best_cover (+ its duplicate search) is
# used by demo/experiment but never by this GUI, draw_map is
# terminal-only, and trivial/plumbing helpers (get_walls,
# get_streets, covered_by, the bounds calls, the geometry internals
# sees/blocked/line_hits_box) appear as named lines
# inside the box of the function that calls them. Lines are real code
# copied from cctv_scenario.py: only the lines that matter for the search
# are shown, long lines are wrapped onto a continuation row, and the
# indent is compressed to 2 spaces per level so the code fits the boxes.
# Lines are locally numbered from 1 per box. Each
# trace step records "func"/"lines"/"stack"/"arrow"/"depth" for these.
CODE = {
    "read_pillars": {
        "title": "read_pillars(text, grid)",
        "code_lines": [
            "text = (text or \"\").strip()",
            "if not text:",
            "  return set()",
            "walls = get_walls(grid)",
            "for entry in text.split(\",\"):",
            "  r_txt, c_txt =",
            "    entry.split(\":\", 1)",
            "  row = int(r_txt.strip()) - 1",
            "  col = int(c_txt.strip())",
            "    - 1",
            "  if (row, col) in",
            "    walls:",
            "  sites.add((row, col))",
            "return sites",
        ],
    },
    "trace": {
        "title": "trace(grid, pillars, cam_range)",
        "code_lines": [
            "walls = get_walls(grid)",
            "streets = get_streets(grid)",
            "covers = make_covers(",
            "  streets, walls, cam_range)",
            "for site in streets:",
            "  prices[site] = price(",
            "    site, walls)",
            "pillar_cover = covered_by(pillars,",
            "  covers)",
            "for k in range(",
            "  L,",
            "  U + 1):",
            "search([], set(",
            "  pillar_cover))",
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
    "search": {
        "title": "search(chosen, covered)",
        "code_lines": [
            "if not blind:",
            "if best_new <= 0 or",
            "  len(blind) > slots",
            "    * best_new:",
            "if spent +",
            "  slots * WALL_COST >",
            "    best_k_cost:",
            "first_blind = sorted(blind)[0]",
            "options = [site",
            "  for site in unused",
            "  if first_blind in covers[",
            "    site]]",
            "options.sort(key=rank)",
            "for site in options:",
            "  chosen.append(site)",
            "  full = search(",
            "    chosen, covered",
            "    | covers[site])",
            "  chosen.pop()",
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
    "trace": "trace()",
    "make_covers": "make_covers()",
    "price": "price()",
    "search": "search()",
    "rank": "rank()",
}

# These run only while loading/precomputing (before the tape plays), so
# during playback they stay dimmed/tagged. price also gets a
# secondary highlight on mount steps ($1/$3 verdict line).
SETUP_ONLY = {"read_pillars", "make_covers", "price"}

# Stable function order for the absent-function chip rail and for
# keyboard manual-inspection cycling (values are the old grid positions).
FUNC_ORDER = {
    "read_pillars": (0, 0),
    "trace": (0, 1),
    "make_covers": (0, 2),
    "price": (1, 0),
    "search": (1, 1),
    "rank": (1, 2),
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
                      "sites shown 1-based as on the map (the code counts from 0)",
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
            front_ordinal = (step.get("depth") or 1) if responsible == "search" else 1
        is_inspecting = self.viewing is not None
        card_outline = "#f08c00" if is_inspecting else tone_colour
        if not is_inspecting:
            canvas.create_rectangle(left - 3, active_top - 3, right + 3, active_bottom + 3,
                                    outline=card_outline, width=3, fill="")
        canvas.create_rectangle(left, active_top, right, active_bottom,
                                outline=card_outline, width=3 if is_inspecting else 2, fill="white")

        title = CODE[front_function]["title"]
        if front_function == "search" and front_ordinal > 1:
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
