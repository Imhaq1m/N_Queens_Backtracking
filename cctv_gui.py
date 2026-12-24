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
            related function (e.g. mount_cost) peeks out as a "↩ returned"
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
This file only plays back steps: trace_cover() records the whole search
once, and the buttons move an index (self.current_step_index) through those steps.
That is why Undo is easy: showing an earlier step is just current_step_index - 1.
"""

import textwrap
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


# The six CCTV functions shown as stacking cards/chips. These are the functions that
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

# Stable function order for the absent-function chip rail and for
# keyboard manual-inspection cycling (values are the old grid positions).
FUNCTION_BOX_GRID_POSITIONS = {
    "parse_pillars": (0, 0),
    "trace_cover": (0, 1),
    "coverage_from_cache": (0, 2),
    "mount_cost": (1, 0),
    "search_layouts": (1, 1),
    "viewer_sort_key": (1, 2),
}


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
        # Manual inspection fronting (does not change the current tape step).
        self.inspected_function_name = None
        self.inspected_frame_ordinal = None
        self.inspected_kind = None
        self._previous_peek_segment_keys = None
        self._peek_animation_after_id = None
        self._animating_peek_keys = frozenset()

        # ---- Top controls, row 1: pillars + Load ----
        first_controls_frame = ttk.Frame(main_window, padding=(8, 8, 8, 0))
        first_controls_frame.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(first_controls_frame, text="map: 6x6 fixed (## walls)").pack(side="left")
        ttk.Label(first_controls_frame, text="pillars (row:col 1..6)").pack(side="left", padx=(8, 2))
        self.pillars_text_var = tk.StringVar(value="")
        ttk.Entry(first_controls_frame, width=14, textvariable=self.pillars_text_var).pack(side="left")
        ttk.Button(first_controls_frame, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls (same row): range, what to show, playback speed ----
        second_controls_frame = first_controls_frame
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
                      "sites shown 1-based as on the map (the code counts from 0)",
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
        """Small colour key under the map: W1=$1 wall, P3=$3 pole, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        legend.columnconfigure(0, weight=1)
        legend.columnconfigure(1, weight=1)
        items = [(WALL_CAMERA_COLOUR, "W1 wall $1"), (POLE_CAMERA_COLOUR, "P3 pole $3"),
                 (PILLAR_CAMERA_COLOUR, "pillar"), (BUILDING_SQUARE_COLOUR, "building"),
                 (WATCHED_STREET_COLOUR, "watched"), (BLIND_STREET_COLOUR, "blind")]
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
        self._previous_peek_segment_keys = None
        self._render(animate_peeks=False)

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

                # Camera: coloured oval with its cost digit (or F for a pillar).
                # The old $1/$3 corner tags are omitted at the narrow board
                # width; marker colour/digit and the variables convey cost.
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
                # At narrow cell sizes keep only the winner's +N badge.
                if is_winner or square_size_pixels >= 44:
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
            if function_name == "search_layouts":
                if responsible == function_name:
                    ancestor_count = max(recursion_depth - 1, 0)
                else:
                    ancestor_count = max(recursion_depth, 1)
                frames.extend((function_name, ordinal) for ordinal in range(1, ancestor_count + 1))
            else:
                frames.append((function_name, 1))
        if frames and responsible != "search_layouts" and frames[-1][0] == responsible:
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
        active_ordinal = (step.get("recursion_depth") or 1) if responsible == "search_layouts" else 1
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
            front_ordinal = (step.get("recursion_depth") or 1) if responsible == "search_layouts" else 1
        is_inspecting = self.inspected_function_name is not None
        card_outline = "#f08c00" if is_inspecting else tone_colour
        if not is_inspecting:
            canvas.create_rectangle(left - 3, active_top - 3, right + 3, active_bottom + 3,
                                    outline=card_outline, width=3, fill="")
        canvas.create_rectangle(left, active_top, right, active_bottom,
                                outline=card_outline, width=3 if is_inspecting else 2, fill="white")

        title = FUNCTION_BOXES[front_function]["title"]
        if front_function == "search_layouts" and front_ordinal > 1:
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
                               font=("TkFixedFont", 10, "bold") if value_changed else ("TkFixedFont", 10))

    def _render(self, preserve_inspection=False, animate_peeks=True):
        """Redraw everything for the current step (map + panel + status)."""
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
        # line numbers, e.g. "search_layouts() > 7 - ..." (secondary highlighted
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

        coverage_race_summary = ""
        if step.get("ranked_candidate_cameras"):
            winning_candidate_site, winning_candidate_new_street_count, _winning_cost = step["ranked_candidate_cameras"][0]
            coverage_race_summary = (f" | race best +{winning_candidate_new_street_count} at "
                                     f"({winning_candidate_site[0] + 1},{winning_candidate_site[1] + 1})")

        if self.step_tape_was_truncated:
            tail = " (truncated)"
        else:
            tail = ""
        self.status_label.config(
            text=f"step {self.current_step_index}/{len(self.recorded_steps) - 1} | {step['label']}{coverage_race_summary}{tail}")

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
