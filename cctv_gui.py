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
Right side: the cover_streets(k) pseudo-code, highlighted live, plus
            counters (trying k / blind now / best / cost on board).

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
once, and the buttons move an index (self.idx) through those steps.
That is why Undo is easy: showing an earlier step is just idx - 1.
"""

import tkinter as tk
from tkinter import ttk, messagebox

from cctv_scenario import (
    COVER_LINES,
    DEMO_MAP,
    WALL_COST,
    cover_of,
    coverage_from_cache,
    mount_cost,
    parse_pillars,
    street_buildings,
    street_cells,
    trace_cover,
)


# Colours.
BUILD_BG = "#3a3a3f"        # dark building squares
STREET_BG = "#ece8df"       # street squares when coverage tint is switched off
COVER_BG, COVER_FG = "#cfe3d4", "#5d7d65"   # green = watched
BLIND_BG, BLIND_FG = "#f2b8b5", "#7d2e2b"   # red = still blind
WALL_COL, POLE_COL, FIX_COL = "#228be6", "#7048e8", "#f76707"  # W1 / P3 / pillar
HL_BG, HL_FG = "#ffe066", "#000000"          # yellow highlight for running line
# Outline colour per step tone: green = mounted, red = pruned/bad,
# orange = unmounted (undo), purple = finished layout.
TONES = {"ok": "#2f9e44", "bad": "#e03131", "undo": "#f08c00", "sol": "#7048e8"}


class CCTVStreetGUI:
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
        root.title("Street CCTV — Minimum-Cover Visualizer")
        root.geometry("1120x720")
        root.minsize(900, 600)

        # Playback state: which step we are showing, and whether the
        # auto-play timer is running.
        self.playing = False
        self.steps = []
        self.idx = 0
        self.truncated = False
        self.info = {}
        self.algo_labels = []

        # The map is fixed (everyone shows the same numbers in the viva).
        self.grid = list(DEMO_MAP)
        self.buildings = street_buildings(self.grid)
        self.streets = street_cells(self.grid)
        self.pillars = set()
        self.range_r = 2
        self.cover_cache = {}

        # ---- Top controls, row 1: pillars + Load ----
        top = ttk.Frame(root, padding=(8, 8, 8, 0))
        top.pack(fill="x")  # pack() places the frame in the window
        ttk.Label(top, text="map: 6x6 fixed (## walls)").pack(side="left")
        ttk.Label(top, text="pillars (row:col 1..6)").pack(side="left", padx=(8, 2))
        self.fixed_var = tk.StringVar(value="")
        ttk.Entry(top, width=14, textvariable=self.fixed_var).pack(side="left")
        ttk.Button(top, text="Load", command=self.reload).pack(side="left", padx=10)

        # ---- Top controls, row 2: range, what to show, playback speed ----
        top2 = ttk.Frame(root, padding=(8, 4, 8, 0))
        top2.pack(fill="x")
        ttk.Label(top2, text="range R").pack(side="left")
        self.range_var = tk.IntVar(value=2)
        ttk.Spinbox(top2, from_=1, to=4, width=3,
                    textvariable=self.range_var).pack(side="left", padx=4)
        self.skips_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="show pruned branches",
                        variable=self.skips_var).pack(side="left", padx=(10, 0))
        self.rank_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="show coverage race",
                        variable=self.rank_var).pack(side="left", padx=(6, 0))
        self.cover_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="show coverage", variable=self.cover_var,
                        command=self._render).pack(side="left", padx=(6, 0))
        ttk.Label(top2, text="delay ms").pack(side="left", padx=(10, 2))
        self.delay_var = tk.IntVar(value=300)
        ttk.Scale(top2, from_=30, to=1000, variable=self.delay_var,
                  orient="horizontal", length=100).pack(side="left")

        # ---- Middle: map on the left, algorithm panel on the right ----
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

        algo_box = ttk.LabelFrame(mid, text="cover_streets(k) logic (live)", padding=8)
        algo_box.grid(row=0, column=1, sticky="nsew")
        # One Label per pseudo-code line, so we can highlight them later.
        for line_index, line_text in enumerate(COVER_LINES):
            label = tk.Label(algo_box, text=f"{line_index}: {line_text}", anchor="w",
                             justify="left", font=("TkFixedFont", 10),
                             padx=6, pady=2)
            label.pack(fill="x")
            self.algo_labels.append(label)
        ttk.Label(algo_box, text="Street effect:",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(10, 0))
        self.why = tk.Label(algo_box, text="", anchor="nw", justify="left",
                            wraplength=400, font=("TkDefaultFont", 10), height=7)
        self.why.pack(fill="x")
        ttk.Label(algo_box, text="Counters:",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(6, 0))
        self.stats = tk.Label(algo_box, text="", anchor="w", justify="left",
                              font=("TkFixedFont", 10))
        self.stats.pack(fill="x")

        # One status line under everything: "step 3/616 | mount wall $1 ...".
        self.status = ttk.Label(root, text="", padding=4)
        self.status.pack()

        # ---- Bottom transport buttons (same as the theory GUI) ----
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
        """Small colour key under the map: W1=$1 wall, P3=$3 pole, etc."""
        legend = ttk.Frame(parent, padding=(0, 6, 0, 0))
        legend.pack(fill="x")
        items = [(WALL_COL, "W1 wall $1"), (POLE_COL, "P3 pole $3"),
                 (FIX_COL, "pillar"), (BUILD_BG, "building"),
                 (COVER_BG, "watched"), (BLIND_BG, "blind")]
        for colour, text in items:
            tk.Label(legend, bg=colour, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(legend, text=text).pack(side="left", padx=(0, 8))
        ttk.Label(parent,
                  text="circle = range R halo (cell tint is exact) · +N = new streets a viewer adds (green = winner) · yellow = blind target",
                  foreground="#495057").pack(anchor="w")

    # ----- loading a new problem -----
    def reload(self):
        """Read pillars + range from the widgets and rebuild the step tape."""
        self.on_pause()
        try:
            self.pillars = parse_pillars(self.fixed_var.get(), self.grid)
            self.range_r = int(self.range_var.get())
            if self.range_r < 1 or self.range_r > 4:
                raise ValueError("range R must be 1..4")
        except Exception as error:
            messagebox.showerror("Bad input", str(error))
            return

        # Coverage depends only on the range, so precompute it once here.
        # The trace itself recomputes its own copy inside cctv_scenario.
        self.cover_cache = coverage_from_cache(self.streets, self.buildings, self.range_r)
        self.steps, self.truncated, self.info = trace_cover(
            self.grid, self.pillars, self.range_r, self.skips_var.get(),
            self.rank_var.get())
        self.idx = 0
        self._render()

    # ----- drawing the street map on the canvas -----
    def _draw_board(self):
        """Draw the current step's map: buildings, tint, cameras, race."""
        step = self.steps[self.idx]
        cameras = set(step["cameras"])
        covered = cover_of(cameras, self.cover_cache)
        blind = set(self.streets) - covered

        row_count = len(self.grid)
        column_count = len(self.grid[0])
        canvas = self.canvas
        canvas.delete("all")  # clear last frame; we redraw everything each time

        window_width = max(canvas.winfo_width(), 60)
        window_height = max(canvas.winfo_height(), 60)
        margin = 24
        cell_size = max(14, min((window_width - margin) // column_count,
                                (window_height - margin) // row_count))
        # Top-left corner of the map, centred inside the canvas.
        origin_x = margin + max(0, (window_width - margin - cell_size * column_count) // 2)
        origin_y = margin + max(0, (window_height - margin - cell_size * row_count) // 2)
        small_font = max(7, cell_size // 6)
        big_font = max(10, cell_size // 3)

        # Column numbers on top, row numbers on the left (1-based for people).
        for column in range(column_count):
            canvas.create_text(origin_x + column * cell_size + cell_size // 2,
                               origin_y - 12, text=str(column + 1),
                               font=("Helvetica", small_font + 2, "bold"), fill="#495057")
        for row in range(row_count):
            canvas.create_text(origin_x - 12, origin_y + row * cell_size + cell_size // 2,
                               text=str(row + 1),
                               font=("Helvetica", small_font + 2, "bold"), fill="#495057")

        show_coverage = self.cover_var.get()
        for row in range(row_count):
            for column in range(column_count):
                x1 = origin_x + column * cell_size
                y1 = origin_y + row * cell_size
                x2 = x1 + cell_size
                y2 = y1 + cell_size
                cell = (row, column)

                # Buildings: dark square with a '#', nothing else drawn.
                if cell in self.buildings:
                    canvas.create_rectangle(x1, y1, x2, y2, fill=BUILD_BG, outline="#868e96")
                    canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="#",
                                       fill="#adb5bd", font=("Helvetica", big_font, "bold"))
                    continue

                # Street square: green if watched, red if blind.
                if show_coverage:
                    if cell in covered:
                        fill_colour = COVER_BG
                    else:
                        fill_colour = BLIND_BG
                else:
                    fill_colour = STREET_BG
                canvas.create_rectangle(x1, y1, x2, y2, fill=fill_colour, outline="#868e96")

                # Tiny centre mark: '·' watched, '!' blind (street squares only).
                if cell in covered:
                    mark_text = "·"
                    mark_colour = COVER_FG
                else:
                    mark_text = "!"
                    mark_colour = BLIND_FG
                if cell not in cameras and show_coverage:
                    canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2 - cell_size * 0.22,
                                       text=mark_text, fill=mark_colour,
                                       font=("Helvetica", small_font, "bold"))

                # Small price tag in the corner of empty street squares,
                # so the audience can see $1 spots vs $3 spots.
                if cell not in cameras:
                    price = mount_cost(cell, self.buildings)
                    canvas.create_text(x2 - 3, y2 - 2, text=f"${price}", anchor="se",
                                       font=("Helvetica", small_font), fill="#495057")

                # Camera: coloured oval with its price (or F for a pillar).
                if cell in cameras:
                    is_pillar = cell in self.pillars
                    is_wall = mount_cost(cell, self.buildings) == WALL_COST
                    if is_pillar:
                        camera_colour = FIX_COL
                        camera_text = "F"
                    elif is_wall:
                        camera_colour = WALL_COL
                        camera_text = "1"
                    else:
                        camera_colour = POLE_COL
                        camera_text = "3"
                    centre_x = (x1 + x2) / 2
                    centre_y = (y1 + y2) / 2
                    radius = cell_size * 0.30
                    canvas.create_oval(centre_x - radius, centre_y - radius,
                                       centre_x + radius, centre_y + radius,
                                       fill=camera_colour, outline="white", width=2)
                    canvas.create_text(centre_x, centre_y, text=camera_text,
                                       fill="white", font=("Helvetica", big_font, "bold"))

        # Faint range circles around each camera. These are only a guide:
        # the exact watched set is the green/red tint above, because
        # buildings block parts of the circle.
        for row, column in sorted(cameras):
            centre_x = origin_x + column * cell_size + cell_size / 2
            centre_y = origin_y + row * cell_size + cell_size / 2
            canvas.create_oval(centre_x - self.range_r * cell_size,
                               centre_y - self.range_r * cell_size,
                               centre_x + self.range_r * cell_size,
                               centre_y + self.range_r * cell_size,
                               outline="#adb5bd", dash=(4, 3))

        # Coverage race (only on "scan" steps): yellow dashed ring on the
        # blind street being covered, +N badges on every candidate that
        # can see it, thick green ring on the winner.
        ranked = step.get("ranked")
        target = step.get("target")
        if target is not None:
            target_row, target_column = target
            canvas.create_rectangle(origin_x + target_column * cell_size + 2,
                                    origin_y + target_row * cell_size + 2,
                                    origin_x + (target_column + 1) * cell_size - 2,
                                    origin_y + (target_row + 1) * cell_size - 2,
                                    outline=HL_BG, width=3, dash=(3, 2))
        if ranked:
            for rank_index, (site, new_count, _price) in enumerate(ranked):
                row, column = site
                x1 = origin_x + column * cell_size
                y1 = origin_y + row * cell_size
                x2 = x1 + cell_size
                y2 = y1 + cell_size
                is_winner = rank_index == 0
                if is_winner:
                    ring_colour = TONES["ok"]
                    ring_width = 3
                    badge_colour = "#2f9e44"
                else:
                    ring_colour = "#adb5bd"
                    ring_width = 1
                    badge_colour = "#495057"
                canvas.create_rectangle(x1 + 2, y1 + 2, x2 - 2, y2 - 2,
                                        outline=ring_colour, width=ring_width)
                canvas.create_text(x1 + 5, y1 + 4, text=f"+{new_count}", anchor="nw",
                                   font=("Helvetica", small_font + 1, "bold"),
                                   fill=badge_colour)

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

        best_text = f"{self.info.get('optimal_k', '?')} cams / ${self.info.get('cost', '?')}"
        race_text = ""
        if step.get("ranked"):
            winner_site, winner_new, _winner_price = step["ranked"][0]
            race_text = (f"\nrace best   : +{winner_new} at "
                         f"row {winner_site[0] + 1} col {winner_site[1] + 1}")
        self.stats.config(
            text=(f"steps_tried   : {step['tried']}\n"
                  f"trying k      : {step['k']}\n"
                  f"blind now     : {step['blind']}\n"
                  f"best (k/cost) : {best_text}\n"
                  f"cost on board : ${step['cost']}{race_text}"))

        if self.truncated:
            tail = " (truncated)"
        else:
            tail = ""
        self.status.config(
            text=f"step {self.idx}/{len(self.steps) - 1} | {step['label']}{tail}")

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
        """Jump to the next step where a new full-coverage layout was found.

        Every step remembers how many finished layouts existed at that
        moment ("sols"). So the next one is simply the next step whose
        sols value is higher than the current one. Past the last layout
        we wrap around to the first one. Pricier/tied layouts count too,
        because the trace records them with a sols increase; the final
        answer (cheapest) is unchanged.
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
                messagebox.showinfo("Solutions", "No full-coverage layout in this trace.")
                return

        if next_step_index == self.idx:
            messagebox.showinfo(
                "Solutions",
                "Only one full-coverage layout in this trace — already showing it.")
            return

        self.idx = next_step_index
        self._render()


def main():
    """Create the window and start Tkinter's event loop (buttons, keys)."""
    root = tk.Tk()
    CCTVStreetGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
