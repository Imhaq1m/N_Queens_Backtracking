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
Right side: one box per CCTV function that produced the steps, each
            showing real code from that function. Lines inside a for/if block are indented
            (2 spaces per level; else/return dedents), so block scope is visible.
            The box responsible for the current
            step glows (same colour as the map cell outline), the exact
            code line is highlighted yellow, and arrows show
            which function called which, with argument labels.
Variables:  a live watch panel freezes each variable's current value at
            the highlighted line (— = not assigned yet in this frame);
            values changed by the current step are highlighted.
Below:      a "function > line - why" sentence explains what that line
            just did to the map, plus counters (trying k / blind now /
            best / cost on board).

Before each mount, a "scan" step ranks every camera that could watch
the first blind street with +N badges (how many NEW streets each one
would add; green ring = winner, yellow dashed ring = the blind street
being fought over). The search still tries every candidate afterwards;
the scan just shows the ranking first.

Buttons: Continue (play), Pause, Next (one step), Undo (one step back),
Restart, Skip to result, Another solution (jump to the next layout that
watches every street). Keyboard: Right = Next, Left = Undo, Space = play/pause.

How the code is organised
-------------------------
cctv_scenario.py does all the searching (no screen code at all).
This file only plays back steps: trace_cover() records the whole search
once, and the buttons move an index (self.current_step_index) through those steps.
That is why Undo is easy: showing an earlier step is just current_step_index - 1.
"""

import tkinter as tk
from tkinter import ttk, messagebox

from cctv_scenario import (
    DEMO_MAP,
    WALL_CAMERA_COST,
    cover_of,
    coverage_from_cache,
    mount_cost,
    parse_pillars,
    street_buildings,
    street_cells,
    trace_cover,
)


# Colours.
BUILDING_SQUARE_COLOUR = "#3a3a3f"        # dark building squares
STREET_SQUARE_COLOUR_WHEN_COVERAGE_HIDDEN = "#ece8df"       # street squares when coverage tint is switched off
WATCHED_STREET_COLOUR, WATCHED_STREET_TEXT_COLOUR = "#cfe3d4", "#5d7d65"   # green = watched
BLIND_STREET_COLOUR, BLIND_STREET_TEXT_COLOUR = "#f2b8b5", "#7d2e2b"   # red = still blind
WALL_CAMERA_COLOUR, POLE_CAMERA_COLOUR, PILLAR_CAMERA_COLOUR = "#228be6", "#7048e8", "#f76707"  # W1 / P3 / pillar
HIGHLIGHTED_LINE_COLOUR, HIGHLIGHTED_LINE_TEXT_COLOUR = "#ffe066", "#000000"          # yellow highlight for running line
# Outline colour per step tone: green = mounted, red = pruned/bad,
# orange = unmounted (undo), purple = finished layout.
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
# frozen "variable_values" (plus step counters) via _format_variable_watch();
# a row whose text differs from the previous step's is highlighted, so the
# audience sees exactly what this step changed.
VARIABLE_WATCH_ROWS = [
    ("k_bounds", "total_camera_count_limit (k) / L / U"),
    ("pillars_range", "pillar_camera_sites / camera_range"),
    ("chosen", "chosen_camera_sites"),
    ("on_map", "camera_sites_on_map"),
    ("blind_frame", "blind_streets_on_this_branch"),
    ("first_blind", "first_blind_street"),
    ("candidate", "candidate_site"),
    ("slots", "camera_slots_left"),
    ("cost_spent", "cost_spent_so_far_on_this_branch"),
    ("max_new", "max_new_streets_one_camera_could_add"),
    ("best_costs", "cheapest_cost_for_this_count / best overall"),
    ("counters", "search_branches_entered / layouts found"),
]
VARIABLE_WATCH_CHANGED_COLOUR = "#fff3bf"   # pale yellow: value changed by this step


# The six CCTV functions shown as boxes. These are the functions that
# actually produce the playback tape in trace_cover(); NOT every
# function in cctv_scenario.py: find_min_cover (+ its duplicate search_layouts) is
# used by demo/experiment but never by this GUI, render_street_map is
# terminal-only, and trivial/plumbing helpers (street_buildings,
# street_cells, cover_of, the bounds calls, the geometry internals
# coverage_from/segment_blocked/segment_touches_rectangle) appear as named lines
# inside the box of the function that calls them. Lines are real code
# copied from cctv_scenario.py: only the lines that matter for the search
# are shown, long lines are wrapped onto a continuation row, and the
# indent is compressed to 2 spaces per level so the code fits the boxes.
# Lines are locally numbered from 1 per box. Each
# trace step records "responsible_function_name"/"highlighted_code_lines"/"call_stack"/"active_call_arrow"/"recursion_depth" for these.
FUNCTION_BOXES = {
    "parse_pillars": {
        "title": "parse_pillars(text, grid)",
        "code_lines": [
            "text = (text or \"\").strip()",
            "if not text:",
            "  return set()",
            "building_squares = street_buildings(grid)",
            "for entry_text in text.split(\",\"):",
            "  typed_row_number_text, typed_column_number_text =",
            "    entry_text.split(\":\", 1)",
            "  row_index = int(typed_row_number_text.strip()) - 1",
            "  column_index = int(typed_column_number_text.strip())",
            "    - 1",
            "  if (row_index, column_index) in",
            "    building_squares:",
            "  pillar_sites.add((row_index, column_index))",
            "return pillar_sites",
        ],
    },
    "trace_cover": {
        "title": "trace_cover(grid, pillars, camera_range)",
        "code_lines": [
            "building_squares = street_buildings(grid)",
            "street_squares = street_cells(grid)",
            "coverage_by_camera_site = coverage_from_cache(",
            "  street_squares, building_squares, camera_range)",
            "for candidate_site in street_squares:",
            "  cost_by_camera_site[candidate_site] = mount_cost(",
            "    candidate_site, building_squares)",
            "streets_already_covered_by_pillars = cover_of(pillars,",
            "  coverage_by_camera_site)",
            "for total_camera_count_limit in range(",
            "  lower_camera_count_bound,",
            "  greedy_camera_count_upper_bound + 1):",
            "search_layouts([], set(",
            "  streets_already_covered_by_pillars))",
        ],
    },
    "coverage_from_cache": {
        "title": "coverage_from_cache(...)",
        "code_lines": [
            "coverage_by_camera_site = {}",
            "for camera_site in street_squares:",
            "  coverage_by_camera_site[camera_site] =",
            "    coverage_from(camera_site, camera_range,",
            "      building_squares, street_squares)",
            "return coverage_by_camera_site",
        ],
    },
    "mount_cost": {
        "title": "mount_cost(camera_site, buildings)",
        "code_lines": [
            "camera_row, camera_column = camera_site",
            "four_edge_neighbour_offsets = ((1, 0), (-1, 0),",
            "  (0, 1), (0, -1))",
            "for row_offset, column_offset in",
            "  four_edge_neighbour_offsets:",
            "  neighbour_square = (camera_row + row_offset,",
            "    camera_column + column_offset)",
            "  if neighbour_square in building_squares:",
            "    return WALL_CAMERA_COST",
            "return POLE_CAMERA_COST",
        ],
    },
    "search_layouts": {
        "title": "search_layouts(chosen, covered)",
        "code_lines": [
            "if not blind_streets_on_this_branch:",
            "if max_new_streets_one_camera_could_add <= 0 or",
            "  len(blind_streets_on_this_branch) > camera_slots_left",
            "    * max_new_streets_one_camera_could_add:",
            "if cost_spent_so_far_on_this_branch +",
            "  camera_slots_left * WALL_CAMERA_COST >",
            "    cheapest_cost_for_this_count:",
            "first_blind_street = sorted(blind_streets_on_this_branch)[0]",
            "candidate_cameras_that_can_watch_it = [candidate_site",
            "  for candidate_site in sites_not_used_on_this_branch",
            "  if first_blind_street in coverage_by_camera_site[",
            "    candidate_site]]",
            "candidate_cameras_that_can_watch_it.sort(key=viewer_sort_key)",
            "for candidate_site in candidate_cameras_that_can_watch_it:",
            "  chosen_camera_sites.append(candidate_site)",
            "  tape_limit_reached = search_layouts(",
            "    chosen_camera_sites, covered_streets_on_this_branch",
            "    | coverage_by_camera_site[candidate_site])",
            "  chosen_camera_sites.pop()",
        ],
    },
    "viewer_sort_key": {
        "title": "viewer_sort_key(site)",
        "code_lines": [
            "def viewer_sort_key(candidate_site):",
            "  new_streets = len(",
            "    coverage_by_camera_site[candidate_site]",
            "    - covered_streets_on_this_branch)",
            "  return (-new_streets,",
            "    cost_by_camera_site[candidate_site],",
            "    candidate_site[0], candidate_site[1])",
        ],
    },
}

# Short display name used in the explanation prefix, e.g. "search_layouts() > 7 - ...".
FUNCTION_DISPLAY_NAMES = {
    "parse_pillars": "parse_pillars()",
    "trace_cover": "trace_cover()",
    "coverage_from_cache": "coverage_from_cache()",
    "mount_cost": "mount_cost()",
    "search_layouts": "search_layouts()",
    "viewer_sort_key": "viewer_sort_key()",
}

# These run only while loading/precomputing (before the tape plays), so
# during playback they stay dimmed/tagged. mount_cost also gets a
# secondary highlight on mount steps ($1/$3 verdict line).
SETUP_ONLY_FUNCTIONS = {"parse_pillars", "coverage_from_cache", "mount_cost"}

# Where each box sits in the 3-col x 2-row grid (row, col). "search_layouts" is the
# hub (centre-bottom), so every arrow travels a short corridor.
FUNCTION_BOX_GRID_POSITIONS = {
    "parse_pillars": (0, 0),
    "trace_cover": (0, 1),
    "coverage_from_cache": (0, 2),
    "mount_cost": (1, 0),
    "search_layouts": (1, 1),
    "viewer_sort_key": (1, 2),
}

# Static call/data edges between boxes: (sender, receiver, arg label,
# dashed?). Dashed = Load-only handoff, never active during playback.
# No return arrows: the glow receding to the caller shows the return.
FUNCTION_CALL_ARROWS = [
    ("parse_pillars", "trace_cover", "pillars", True),
    ("trace_cover", "coverage_from_cache", "streets, camera_range", True),
    ("trace_cover", "mount_cost", "site, buildings", True),
    ("trace_cover", "search_layouts", "[], base", False),
    ("search_layouts", "search_layouts", "chosen+site", False),
    ("search_layouts", "viewer_sort_key", "site", False),
]


class CCTVStreetGUI:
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
        self.recorded_steps = []
        self.current_step_index = 0
        self.step_tape_was_truncated = False
        self.search_summary = {}

        # The map is fixed (everyone shows the same numbers in the viva).
        self.street_map_rows = list(DEMO_MAP)
        self.building_squares = street_buildings(self.street_map_rows)
        self.street_squares = street_cells(self.street_map_rows)
        self.fixed_pillar_sites = set()
        self.camera_range = 2
        self.coverage_by_camera_site = {}

        # ---- Top controls, row 1: pillars + Load ----
        first_controls_frame = ttk.Frame(main_window, padding=(8, 8, 8, 0))
        first_controls_frame.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(first_controls_frame, text="map: 6x6 fixed (## walls)").pack(side="left")
        ttk.Label(first_controls_frame, text="pillars (row:col 1..6)").pack(side="left", padx=(8, 2))
        self.pillars_text_var = tk.StringVar(value="")
        ttk.Entry(first_controls_frame, width=14, textvariable=self.pillars_text_var).pack(side="left")
        ttk.Button(first_controls_frame, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls, row 2: range, what to show, playback speed ----
        second_controls_frame = ttk.Frame(main_window, padding=(8, 4, 8, 0))
        second_controls_frame.pack(fill="x")
        ttk.Label(second_controls_frame, text="range R").pack(side="left")
        self.camera_range_var = tk.IntVar(value=2)
        ttk.Spinbox(second_controls_frame, from_=1, to=4, width=3,
                    textvariable=self.camera_range_var).pack(side="left", padx=4)
        self.show_pruned_branches_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(second_controls_frame, text="show pruned branches",
                        variable=self.show_pruned_branches_var).pack(side="left", padx=(10, 0))
        self.show_coverage_race_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(second_controls_frame, text="show coverage race",
                        variable=self.show_coverage_race_var).pack(side="left", padx=(6, 0))
        self.show_coverage_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(second_controls_frame, text="show coverage", variable=self.show_coverage_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(second_controls_frame, text="delay ms").pack(side="left", padx=(10, 2))
        self.playback_delay_milliseconds_var = tk.IntVar(value=300)
        ttk.Scale(second_controls_frame, from_=30, to=1000, variable=self.playback_delay_milliseconds_var,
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

        # The function panel is ONE canvas: boxes, code, highlight
        # bands and arrows between boxes cannot be drawn with Labels.
        function_panel_frame = ttk.LabelFrame(middle_area_frame, text="Functions (live)", padding=8)
        function_panel_frame.grid(row=0, column=1, sticky="nsew")
        self.function_panel_canvas = tk.Canvas(function_panel_frame, highlightthickness=0,
                                   bg=main_window.cget("bg"))
        self.function_panel_canvas.pack(fill="both", expand=True)
        self.function_panel_canvas.bind("<Configure>", lambda event: self._render())

        # ---- Variable watch: full width, below map + functions ----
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
                      "sites shown 1-based as on the map (the code counts from 0)",
                 anchor="w", font=("TkFixedFont", 8), fg="#868e96",
                 bg=self.variable_watch_default_bg).grid(
                     row=(len(VARIABLE_WATCH_ROWS) + 1) // 2, column=0, columnspan=4, sticky="w", padx=8)

        # ---- Explanation strip: full width, below map + functions + variables ----
        # Fixed 3-line height: why (left) + compact counters (right,
        # third line is the coverage-race winner, scan steps only).
        explanation_strip_frame = ttk.Frame(main_window, padding=(8, 2, 8, 0))
        explanation_strip_frame.pack(fill="x")
        explanation_strip_frame.columnconfigure(0, weight=1)
        explanation_strip_frame.rowconfigure(0, weight=1)
        self.explanation_label = tk.Label(explanation_strip_frame, text="", anchor="nw", justify="left",
                            font=("TkDefaultFont", 10), height=3)
        self.explanation_label.grid(row=0, column=0, sticky="nsew")
        self.counters_label = tk.Label(explanation_strip_frame, text="", anchor="ne", justify="right",
                              font=("TkFixedFont", 9))
        self.counters_label.grid(row=0, column=1, sticky="ne", padx=(12, 0))
        # Keep the explanation wrapped to the space left beside counters.
        explanation_strip_frame.bind("<Configure>",
                   lambda event: self.explanation_label.config(
                       wraplength=max(200, event.width
                                      - self.counters_label.winfo_width() - 24)))

        # One status line under everything: "step 3/616 | mount wall $1 ...".
        self.status_label = ttk.Label(main_window, text="", padding=4)
        self.status_label.pack()

        # ---- Bottom transport buttons (same as the theory GUI) ----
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
        """Small colour key under the map: W1=$1 wall, P3=$3 pole, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        items = [(WALL_CAMERA_COLOUR, "W1 wall $1"), (POLE_CAMERA_COLOUR, "P3 pole $3"),
                 (PILLAR_CAMERA_COLOUR, "pillar"), (BUILDING_SQUARE_COLOUR, "building"),
                 (WATCHED_STREET_COLOUR, "watched"), (BLIND_STREET_COLOUR, "blind")]
        for colour, text in items:
            tk.Label(legend, bg=colour, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(legend, text=text).pack(side="left", padx=(0, 8))
        ttk.Label(parent,
                  text="circle = range halo · +N = new streets added · yellow = blind target",
                  wraplength=380, foreground="#495057").pack(anchor="w")

    # ----- loading a new problem -----
    def reload(self):
        """Read pillars + range from the widgets and rebuild the step tape."""
        self.on_pause()
        try:
            self.fixed_pillar_sites = parse_pillars(self.pillars_text_var.get(), self.street_map_rows)
            self.camera_range = int(self.camera_range_var.get())
            if self.camera_range < 1 or self.camera_range > 4:
                raise ValueError("range R must be 1..4")
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return

        # Coverage depends only on the range, so precompute it once here.
        # The trace itself recomputes its own copy inside cctv_scenario.
        self.coverage_by_camera_site = coverage_from_cache(self.street_squares, self.building_squares, self.camera_range)
        self.recorded_steps, self.step_tape_was_truncated, self.search_summary = trace_cover(
            self.street_map_rows, self.fixed_pillar_sites, self.camera_range, self.show_pruned_branches_var.get(),
            self.show_coverage_race_var.get())
        self.current_step_index = 0
        self._render()

    # ----- drawing the street map on the canvas -----
    def _draw_board(self):
        """Draw the current step's map: buildings, tint, cameras, race."""
        step = self.recorded_steps[self.current_step_index]
        cameras = set(step["camera_sites_on_map"])
        covered_street_squares = cover_of(cameras, self.coverage_by_camera_site)
        blind = set(self.street_squares) - covered_street_squares

        map_row_count = len(self.street_map_rows)
        map_column_count = len(self.street_map_rows[0])
        canvas = self.street_map_canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        canvas_width_pixels = max(canvas.winfo_width(), 60)
        canvas_height_pixels = max(canvas.winfo_height(), 60)
        canvas_margin_pixels = 24
        square_size_pixels = max(14, min((canvas_width_pixels - canvas_margin_pixels) // map_column_count,
                                (canvas_height_pixels - canvas_margin_pixels) // map_row_count))
        # Top-left corner of the map, centred inside the canvas.
        map_left_x = canvas_margin_pixels + max(0, (canvas_width_pixels - canvas_margin_pixels - square_size_pixels * map_column_count) // 2)
        map_top_y = canvas_margin_pixels + max(0, (canvas_height_pixels - canvas_margin_pixels - square_size_pixels * map_row_count) // 2)
        small_font_size = max(7, square_size_pixels // 6)
        large_font_size = max(10, square_size_pixels // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(map_column_count):
            canvas.create_text(map_left_x + column * square_size_pixels + square_size_pixels // 2,
                               map_top_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")
        for row in range(map_row_count):
            canvas.create_text(map_left_x - 12, map_top_y + row * square_size_pixels + square_size_pixels // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font_size + 2, "bold"), fill="#495057")

        show_coverage = self.show_coverage_var.get()
        for row in range(map_row_count):
            for column in range(map_column_count):
                left_edge = map_left_x + column * square_size_pixels
                top_edge = map_top_y + row * square_size_pixels
                right_edge = left_edge + square_size_pixels
                bottom_edge = top_edge + square_size_pixels
                current_square = (row, column)

                # Buildings: dark square with a '#', nothing else drawn.
                if current_square in self.building_squares:
                    canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=BUILDING_SQUARE_COLOUR, outline="#868e96")
                    canvas.create_text((left_edge + right_edge) / 2, (top_edge + bottom_edge) / 2, text="#",
                                       fill="#adb5bd", font=("Helvetica", large_font_size, "bold"))
                    continue

                # Street square: green if watched, red if blind.
                if show_coverage:
                    if current_square in covered_street_squares:
                        fill_colour = WATCHED_STREET_COLOUR
                    else:
                        fill_colour = BLIND_STREET_COLOUR
                else:
                    fill_colour = STREET_SQUARE_COLOUR_WHEN_COVERAGE_HIDDEN
                canvas.create_rectangle(left_edge, top_edge, right_edge, bottom_edge, fill=fill_colour, outline="#868e96")

                # Tiny centre mark: '·' watched, '!' blind (street squares only).
                if current_square in covered_street_squares:
                    coverage_symbol_text = "·"
                    coverage_symbol_colour = WATCHED_STREET_TEXT_COLOUR
                else:
                    coverage_symbol_text = "!"
                    coverage_symbol_colour = BLIND_STREET_TEXT_COLOUR
                if current_square not in cameras and show_coverage:
                    canvas.create_text((left_edge + right_edge) / 2, (top_edge + bottom_edge) / 2 - square_size_pixels * 0.22,
                                       text=coverage_symbol_text, fill=coverage_symbol_colour,
                                       font=("Helvetica", small_font_size, "bold"))

                # Small camera_cost_dollars tag in the corner of empty street squares,
                # so the audience can see $1 spots vs $3 spots.
                if current_square not in cameras:
                    camera_cost_dollars = mount_cost(current_square, self.building_squares)
                    canvas.create_text(right_edge - 3, bottom_edge - 2, text=f"${camera_cost_dollars}", anchor="se",
                                       font=("Helvetica", small_font_size), fill="#495057")

                # Camera: coloured oval with its camera_cost_dollars (or F for a pillar).
                if current_square in cameras:
                    is_fixed_pillar = current_square in self.fixed_pillar_sites
                    is_wall_mounted_camera = mount_cost(current_square, self.building_squares) == WALL_CAMERA_COST
                    if is_fixed_pillar:
                        camera_marker_colour = PILLAR_CAMERA_COLOUR
                        camera_marker_text = "F"
                    elif is_wall_mounted_camera:
                        camera_marker_colour = WALL_CAMERA_COLOUR
                        camera_marker_text = "1"
                    else:
                        camera_marker_colour = POLE_CAMERA_COLOUR
                        camera_marker_text = "3"
                    marker_centre_x = (left_edge + right_edge) / 2
                    marker_centre_y = (top_edge + bottom_edge) / 2
                    camera_marker_radius_pixels = square_size_pixels * 0.30
                    canvas.create_oval(marker_centre_x - camera_marker_radius_pixels, marker_centre_y - camera_marker_radius_pixels,
                                       marker_centre_x + camera_marker_radius_pixels, marker_centre_y + camera_marker_radius_pixels,
                                       fill=camera_marker_colour, outline="white", width=2)
                    canvas.create_text(marker_centre_x, marker_centre_y, text=camera_marker_text,
                                       fill="white", font=("Helvetica", large_font_size, "bold"))

        # Faint range circles around each camera. These are only a guide:
        # the exact watched set is the green/red tint above, because
        # buildings block parts of the circle.
        for row, column in sorted(cameras):
            marker_centre_x = map_left_x + column * square_size_pixels + square_size_pixels / 2
            marker_centre_y = map_top_y + row * square_size_pixels + square_size_pixels / 2
            canvas.create_oval(marker_centre_x - self.camera_range * square_size_pixels,
                               marker_centre_y - self.camera_range * square_size_pixels,
                               marker_centre_x + self.camera_range * square_size_pixels,
                               marker_centre_y + self.camera_range * square_size_pixels,
                               outline="#adb5bd", dash=(4, 3))

        # Coverage race (only on "scan" steps): yellow dashed ring on the
        # blind street being covered_street_squares, +N badges on every candidate that
        # can see it, thick green ring on the winner.
        ranked_candidate_cameras = step.get("ranked_candidate_cameras")
        blind_street_target = step.get("blind_street_being_covered")
        if blind_street_target is not None:
            target_row, target_column = blind_street_target
            canvas.create_rectangle(map_left_x + target_column * square_size_pixels + 2,
                                    map_top_y + target_row * square_size_pixels + 2,
                                    map_left_x + (target_column + 1) * square_size_pixels - 2,
                                    map_top_y + (target_row + 1) * square_size_pixels - 2,
                                    outline=HIGHLIGHTED_LINE_COLOUR, width=3, dash=(3, 2))
        if ranked_candidate_cameras:
            for candidate_rank_position, (site, new_streets_candidate_adds, candidate_cost_dollars) in enumerate(ranked_candidate_cameras):
                row, column = site
                left_edge = map_left_x + column * square_size_pixels
                top_edge = map_top_y + row * square_size_pixels
                right_edge = left_edge + square_size_pixels
                bottom_edge = top_edge + square_size_pixels
                is_winner = candidate_rank_position == 0
                if is_winner:
                    candidate_ring_colour = STEP_TONE_COLOURS["valid"]
                    candidate_ring_width = 3
                    candidate_badge_colour = "#2f9e44"
                else:
                    candidate_ring_colour = "#adb5bd"
                    candidate_ring_width = 1
                    candidate_badge_colour = "#495057"
                canvas.create_rectangle(left_edge + 2, top_edge + 2, right_edge - 2, bottom_edge - 2,
                                        outline=candidate_ring_colour, width=candidate_ring_width)
                canvas.create_text(left_edge + 5, top_edge + 4, text=f"+{new_streets_candidate_adds}", anchor="nw",
                                   font=("Helvetica", small_font_size + 1, "bold"),
                                   fill=candidate_badge_colour)

        # Coloured outline around the square this step is about.
        if step["highlighted_cell"] and step["step_tone"]:
            row, column = step["highlighted_cell"]
            highlighted_square_outline_colour = STEP_TONE_COLOURS[step["step_tone"]]
            canvas.create_rectangle(map_left_x + column * square_size_pixels + 2,
                                    map_top_y + row * square_size_pixels + 2,
                                    map_left_x + (column + 1) * square_size_pixels - 2,
                                    map_top_y + (row + 1) * square_size_pixels - 2,
                                    outline=highlighted_square_outline_colour, width=4)

    def _draw_functions(self, step):
        """Draw the six function boxes, glow, line highlights and arrows.

        Everything comes from the current step dict, recorded by
        trace_cover() when the tape was built: "responsible_function_name" glows strongest
        (tone-coloured double outline - Canvas has no blur), "call_stack"
        ancestors glow dim slate, "highlighted_code_lines" get a yellow band, "active_call_arrow" is
        the one active arrow (with its argument label), and "recursion_depth"
        badges the recursive go box. Static arrows are always faintly
        visible as the call map; Load-only edges are arrow_is_dashed. Arrows
        route through the corridors between boxes so they never cross
        a box.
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
            # A setup box with a highlighted_lines_set line (mount_cost on mount
            # steps) keeps readable text; otherwise setup text is dim.
            text_should_be_dimmed = is_setup_only_function and not is_currently_active and function_name not in highlighted_function_names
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
                         "#212529" if (is_currently_active or is_on_the_call_stack or has_a_secondary_highlighted_line)
                         else "#495057")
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
            if function_name == "search_layouts" and step.get("recursion_depth") is not None and "search_layouts" in call_stack:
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

        Sites are shown 1-based (as on the map). A variable missing from
        variable_values was not assigned yet in its frame at the highlighted
        line, so it reads "—". Costs of math.inf (no layout at this k yet)
        read "∞ (none yet)".
        """
        variable_values = step.get("variable_values") or {}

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
            return str(variable_values[key]) if key in variable_values else "—"

        k_bounds_text = (f"k={shown('total_camera_count_limit')} "
                         f"(new {shown('new_cameras_allowed_beyond_pillars')}) · "
                         f"L={shown('lower_camera_count_bound')} · U={shown('greedy_camera_count_upper_bound')}")
        pillars_range_text = f"{sites_text(variable_values.get('pillar_camera_sites') or ())} · R={shown('camera_range')}"
        chosen_text = sites_text(variable_values["chosen_camera_sites"]) if "chosen_camera_sites" in variable_values else "—"
        on_map_text = sites_text(step.get("camera_sites_on_map") or ())

        if "blind_streets_on_this_branch" not in variable_values:
            blind_frame_text = "—"
        else:
            blind_sites = variable_values["blind_streets_on_this_branch"]
            if len(blind_sites) == 0:
                blind_frame_text = "0 (full cover)"
            elif len(blind_sites) <= 6:
                blind_frame_text = f"{len(blind_sites)} blind: {sites_text(blind_sites)}"
            else:
                blind_frame_text = f"{len(blind_sites)} blind · first {site_text(blind_sites[0])}"

        first_blind_text = site_text(variable_values["first_blind_street"]) if "first_blind_street" in variable_values else "—"

        if "candidate_site" in variable_values:
            candidate_text = site_text(variable_values["candidate_site"])
            if "candidate_new_streets_added" in variable_values:
                candidate_text += f" (+{variable_values['candidate_new_streets_added']} new"
                if "candidate_cost_dollars" in variable_values:
                    candidate_text += f", ${variable_values['candidate_cost_dollars']}"
                candidate_text += ")"
        elif step.get("ranked_candidate_cameras"):
            best_site, best_new_count, best_cost = step["ranked_candidate_cameras"][0]
            candidate_text = (f"best {site_text(best_site)} (+{best_new_count} new, ${best_cost}) · "
                              f"{len(step['ranked_candidate_cameras'])} ranked")
        else:
            candidate_text = "—"

        branches_this_k_text = shown("branches_for_this_count")
        counters_text = (f"branches {step.get('search_branches_entered', '—')} (this k {branches_this_k_text}) · "
                         f"layouts found {step.get('complete_layouts_found_so_far', '—')}")

        return {
            "k_bounds": k_bounds_text,
            "pillars_range": pillars_range_text,
            "chosen": chosen_text,
            "on_map": on_map_text,
            "blind_frame": blind_frame_text,
            "first_blind": first_blind_text,
            "candidate": candidate_text,
            "slots": shown("camera_slots_left"),
            "cost_spent": cost_text(variable_values.get("cost_spent_so_far_on_this_branch")),
            "max_new": shown("max_new_streets_one_camera_could_add"),
            "best_costs": (f"this k {cost_text(variable_values.get('cheapest_cost_for_this_count'))} · "
                           f"overall {cost_text(step.get('best_complete_layout_cost_so_far'))}"),
            "counters": counters_text,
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
        """Redraw everything for the current step (map + panel + status)."""
        if not self.recorded_steps:
            return
        step = self.recorded_steps[self.current_step_index]
        self._draw_board()
        self._draw_functions(step)
        self._update_variable_watch(step)

        # Explanation prefix from the responsible function + its local
        # line numbers, e.g. "search_layouts() > 7 - ..." (secondary highlighted
        # lines in other functions are shown in their boxes, not here).
        function_name = step.get("responsible_function_name")
        line_numbers_for_active_function = [str(line_number) for line_function_name, line_number in step.get("highlighted_code_lines", []) if line_function_name == function_name]
        if function_name and line_numbers_for_active_function:
            explanation_text_to_show = f"{FUNCTION_DISPLAY_NAMES.get(function_name, function_name)} › {', '.join(line_numbers_for_active_function)} — {step['why']}"
        else:
            explanation_text_to_show = step["why"]
        self.explanation_label.config(text=explanation_text_to_show)

        best_layout_summary = f"{self.search_summary.get('minimum_camera_count', '?')} cams / ${self.search_summary.get('cheapest_layout_cost_dollars', '?')}"
        coverage_race_summary = ""
        if step.get("ranked_candidate_cameras"):
            winning_candidate_site, winning_candidate_new_street_count, winning_candidate_cost_dollars = step["ranked_candidate_cameras"][0]
            coverage_race_summary = (f"\nrace best: +{winning_candidate_new_street_count} at "
                         f"row {winning_candidate_site[0] + 1} col {winning_candidate_site[1] + 1}")
        camera_limit_text = step["camera_count_limit_being_tried"] if step.get("camera_count_limit_being_tried") is not None else "-"
        self.counters_label.config(
            text=(f"k: {camera_limit_text} · blind: {step['blind_street_count']} · cost ${step['cost_of_cameras_on_map']}\n"
                  f"tried: {step['search_branches_entered']} · best: {best_layout_summary}{coverage_race_summary}"))

        if self.step_tape_was_truncated:
            tail = " (truncated)"
        else:
            tail = ""
        self.status_label.config(
            text=f"step {self.current_step_index}/{len(self.recorded_steps) - 1} | {step['label']}{tail}")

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
        """Jump to the next step where a new full-coverage layout was found.

        Every step remembers how many finished layouts existed at that
        moment ("complete_layouts_found_so_far"). So the next one is simply the next step whose
        sols value is higher than the current one. Past the last layout
        we wrap around to the first one. Pricier/tied layouts count too,
        because the trace records them with a sols increase; the final
        answer (cheapest) is unchanged.
        """
        self.on_pause()
        if not self.recorded_steps:
            return
        complete_layouts_found_at_current_step = self.recorded_steps[self.current_step_index].get("complete_layouts_found_so_far", 0)

        # Look forward for the next step with more solutions.
        next_step_index = None
        for candidate_step_index in range(self.current_step_index + 1, len(self.recorded_steps)):
            if self.recorded_steps[candidate_step_index].get("complete_layouts_found_so_far", 0) > complete_layouts_found_at_current_step:
                next_step_index = candidate_step_index
                break

        # None ahead: wrap around to the first solution in the tape.
        if next_step_index is None:
            for candidate_step_index, step in enumerate(self.recorded_steps):
                if step.get("complete_layouts_found_so_far", 0) > 0:
                    next_step_index = candidate_step_index
                    break
            if next_step_index is None:
                messagebox.showinfo("Solutions", "No full-coverage layout in this trace.")
                return

        if next_step_index == self.current_step_index:
            messagebox.showinfo(
                "Solutions",
                "Only one full-coverage layout in this trace — already showing it.")
            return

        self.current_step_index = next_step_index
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    main_window = tk.Tk()
    CCTVStreetGUI(main_window)
    main_window.mainloop()


if __name__ == "__main__":
    main()
