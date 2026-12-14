"""Street CCTV minimum-cover visualizer (tkinter, stdlib only).

Split on purpose:
  solver.py        = abstract N-Queens engine (Section 3 theory only).
  cctv_scenario.py = street language: DEMO_MAP, circular coverage with
                     wall occlusion, greedy upper bound, iterative-deepening
                     optimal search, trace + render + pillar parsing.
  cctv_gui.py      = THIS file: street floor widgets only.

Map: '#' = building (dark, stops sight), '.' = street (must be watched).
Overlap ALLOWED. Green = watched, red = still blind. W1 = $1 wall unit
(4-neighbour of a building), P3 = $3 pole unit, FIX = pillar.
Faint circle = range R halo (exact watched set is the per-cell tint,
which respects wall occlusion). Before each mount, a scan step ranks every
viewer of the first blind cell with +N badges (green ring = winner);
the loop still tries every viewer afterwards.

Side panel shows cover_streets(k) logic + trying k / best / blind.
Controls: Continue, Pause, Next, Undo, Restart, Skip to result,
Another solution (jump to the next full-coverage layout).
Keyboard: Right = next, Left = undo, Space = continue/pause.

Run:  python3 cctv_gui.py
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


BUILD_BG = "#3a3a3f"
STREET_BG = "#ece8df"
COVER_BG, COVER_FG = "#cfe3d4", "#5d7d65"
BLIND_BG, BLIND_FG = "#f2b8b5", "#7d2e2b"
WALL_COL, POLE_COL, FIX_COL = "#228be6", "#7048e8", "#f76707"
HL_BG, HL_FG = "#ffe066", "#000000"
TONES = {"ok": "#2f9e44", "bad": "#e03131", "undo": "#f08c00", "sol": "#7048e8"}


class CCTVStreetGUI:
    def __init__(self, root):
        self.root = root
        root.title("Street CCTV — Minimum-Cover Visualizer")
        root.geometry("1120x720")
        root.minsize(900, 600)
        self.playing = False
        self.steps = []
        self.idx = 0
        self.truncated = False
        self.info = {}
        self.algo_labels = []
        self.grid = list(DEMO_MAP)
        self.buildings = street_buildings(self.grid)
        self.streets = street_cells(self.grid)
        self.pillars = set()
        self.range_r = 2
        self.cover_cache = {}

        top = ttk.Frame(root, padding=(8, 8, 8, 0))
        top.pack(fill="x")
        ttk.Label(top, text="map: 6x6 fixed (## walls)").pack(side="left")
        ttk.Label(top, text="pillars (row:col 1..6)").pack(side="left", padx=(8, 2))
        self.fixed_var = tk.StringVar(value="")
        ttk.Entry(top, width=14, textvariable=self.fixed_var).pack(side="left")
        ttk.Button(top, text="Load", command=self.reload).pack(side="left", padx=10)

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

        mid = ttk.Frame(root, padding=8)
        mid.pack(fill="both", expand=True)
        mid.columnconfigure(0, weight=3, uniform="half")
        mid.columnconfigure(1, weight=2, uniform="half")
        mid.rowconfigure(0, weight=1)

        left = ttk.Frame(mid)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.canvas = tk.Canvas(left, highlightthickness=0, bg=root.cget("bg"))
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._render())
        self._build_legend(left)

        algo_box = ttk.LabelFrame(mid, text="cover_streets(k) logic (live)", padding=8)
        algo_box.grid(row=0, column=1, sticky="nsew")
        for i, line in enumerate(COVER_LINES):
            lab = tk.Label(algo_box, text=f"{i}: {line}", anchor="w",
                           justify="left", font=("TkFixedFont", 10),
                           padx=6, pady=2)
            lab.pack(fill="x")
            self.algo_labels.append(lab)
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

        self.status = ttk.Label(root, text="", padding=4)
        self.status.pack()

        bar = ttk.Frame(root, padding=(8, 2, 8, 10))
        bar.pack()
        for text, cmd in (("Continue", self.on_continue), ("Pause", self.on_pause),
                          ("Next", self.on_next), ("Undo", self.on_undo),
                          ("Restart", self.on_restart), ("Skip to result", self.on_end),
                          ("Another solution", self.on_solution)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=4)

        root.bind("<Right>", lambda e: self.on_next())
        root.bind("<Left>", lambda e: self.on_undo())
        root.bind("<space>", lambda e: self.on_pause() if self.playing else self.on_continue())

        self.reload()

    def _build_legend(self, parent):
        leg = ttk.Frame(parent, padding=(0, 6, 0, 0))
        leg.pack(fill="x")
        items = [(WALL_COL, "W1 wall $1"), (POLE_COL, "P3 pole $3"),
                 (FIX_COL, "pillar"), (BUILD_BG, "building"),
                 (COVER_BG, "watched"), (BLIND_BG, "blind")]
        for col, text in items:
            tk.Label(leg, bg=col, width=2, relief="solid", borderwidth=1).pack(side="left", padx=(0, 3))
            ttk.Label(leg, text=text).pack(side="left", padx=(0, 8))
        ttk.Label(parent, text="circle = range R halo (cell tint is exact) · +N = new streets a viewer adds (green = winner) · yellow = blind target",
                  foreground="#495057").pack(anchor="w")

    # ----- state -----
    def reload(self):
        self.on_pause()
        try:
            self.pillars = parse_pillars(self.fixed_var.get(), self.grid)
            self.range_r = int(self.range_var.get())
            if self.range_r < 1 or self.range_r > 4:
                raise ValueError("range R must be 1..4")
        except Exception as e:
            messagebox.showerror("Bad input", str(e))
            return
        self.cover_cache = coverage_from_cache(self.streets, self.buildings, self.range_r)
        self.steps, self.truncated, self.info = trace_cover(
            self.grid, self.pillars, self.range_r, self.skips_var.get(),
            self.rank_var.get())
        self.idx = 0
        self._render()

    # ----- drawing -----
    def _draw_board(self):
        step = self.steps[self.idx]
        cams = set(step["cameras"])
        covered = cover_of(cams, self.cover_cache)
        blind = set(self.streets) - covered
        nrows, ncols = len(self.grid), len(self.grid[0])
        cv = self.canvas
        cv.delete("all")
        W, H = max(cv.winfo_width(), 60), max(cv.winfo_height(), 60)
        m = 24
        cs = max(14, min((W - m) // ncols, (H - m) // nrows))
        x0 = m + max(0, (W - m - cs * ncols) // 2)
        y0 = m + max(0, (H - m - cs * nrows) // 2)
        small, big = max(7, cs // 6), max(10, cs // 3)

        for j in range(ncols):
            cv.create_text(x0 + j * cs + cs // 2, y0 - 12, text=str(j + 1),
                           font=("Helvetica", small + 2, "bold"), fill="#495057")
        for i in range(nrows):
            cv.create_text(x0 - 12, y0 + i * cs + cs // 2, text=str(i + 1),
                           font=("Helvetica", small + 2, "bold"), fill="#495057")

        show_cov = self.cover_var.get()
        for r in range(nrows):
            for c in range(ncols):
                x1, y1 = x0 + c * cs, y0 + r * cs
                x2, y2 = x1 + cs, y1 + cs
                if (r, c) in self.buildings:
                    cv.create_rectangle(x1, y1, x2, y2, fill=BUILD_BG, outline="#868e96")
                    cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="#",
                                   fill="#adb5bd", font=("Helvetica", big, "bold"))
                    continue
                if show_cov:
                    fill = COVER_BG if (r, c) in covered else BLIND_BG
                else:
                    fill = STREET_BG
                cv.create_rectangle(x1, y1, x2, y2, fill=fill, outline="#868e96")
                mark = "·" if (r, c) in covered else "!"
                fg = COVER_FG if (r, c) in covered else BLIND_FG
                if (r, c) not in cams and show_cov:
                    cv.create_text((x1 + x2) / 2, (y1 + y2) / 2 - cs * 0.22,
                                   text=mark, fill=fg, font=("Helvetica", small, "bold"))
                if (r, c) not in cams:
                    cv.create_text(x2 - 3, y2 - 2,
                                   text=f"${mount_cost((r, c), self.buildings)}",
                                   anchor="se", font=("Helvetica", small), fill="#495057")
                if (r, c) in cams:
                    is_fixed = (r, c) in self.pillars
                    wall = mount_cost((r, c), self.buildings) == WALL_COST
                    col = FIX_COL if is_fixed else (WALL_COL if wall else POLE_COL)
                    cx, cy, rad = (x1 + x2) / 2, (y1 + y2) / 2, cs * 0.30
                    cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad,
                                   fill=col, outline="white", width=2)
                    cv.create_text(cx, cy,
                                   text="F" if is_fixed else ("1" if wall else "3"),
                                   fill="white", font=("Helvetica", big, "bold"))

        # range halos (approximate circles; exact set is the cell tint)
        for (r, c) in sorted(cams):
            cx, cy = x0 + c * cs + cs / 2, y0 + r * cs + cs / 2
            cv.create_oval(cx - self.range_r * cs, cy - self.range_r * cs,
                           cx + self.range_r * cs, cy + self.range_r * cs,
                           outline="#adb5bd", dash=(4, 3))
        # coverage race: +N badges on every viewer, green ring on winner,
        # yellow dashed ring on the blind target cell
        ranked = step.get("ranked")
        tgt = step.get("target")
        if tgt is not None:
            tr, tc = tgt
            cv.create_rectangle(x0 + tc * cs + 2, y0 + tr * cs + 2,
                                x0 + (tc + 1) * cs - 2, y0 + (tr + 1) * cs - 2,
                                outline=HL_BG, width=3, dash=(3, 2))
        if ranked:
            for idx, (s, new, _cost) in enumerate(ranked):
                r, c = s
                x1, y1 = x0 + c * cs, y0 + r * cs
                x2, y2 = x1 + cs, y1 + cs
                ring = TONES["ok"] if idx == 0 else "#adb5bd"
                cv.create_rectangle(x1 + 2, y1 + 2, x2 - 2, y2 - 2,
                                    outline=ring, width=3 if idx == 0 else 1)
                cv.create_text(x1 + 5, y1 + 4, text=f"+{new}", anchor="nw",
                               font=("Helvetica", small + 1, "bold"),
                               fill="#2f9e44" if idx == 0 else "#495057")
        if step["cell"] and step["tone"]:
            r, c = step["cell"]
            cv.create_rectangle(x0 + c * cs + 2, y0 + r * cs + 2,
                                x0 + (c + 1) * cs - 2, y0 + (r + 1) * cs - 2,
                                outline=TONES[step["tone"]], width=4)

    def _render(self):
        if not self.steps:
            return
        step = self.steps[self.idx]
        self._draw_board()
        for i, lab in enumerate(self.algo_labels):
            if i in step["hl"]:
                lab.config(bg=HL_BG, fg=HL_FG)
            else:
                lab.config(bg=self.root.cget("bg"), fg="black")
        self.why.config(text=f"Lines {step['hl']}: {step['why']}" if step["hl"] else step["why"])
        best = f"{self.info.get('optimal_k', '?')} cams / ${self.info.get('cost', '?')}"
        race = ""
        if step.get("ranked"):
            bs, bn, _bc = step["ranked"][0]
            race = f"\nrace best   : +{bn} at row {bs[0] + 1} col {bs[1] + 1}"
        self.stats.config(
            text=(f"steps_tried   : {step['tried']}\n"
                  f"trying k      : {step['k']}\n"
                  f"blind now     : {step['blind']}\n"
                  f"best (k/cost) : {best}\n"
                  f"cost on board : ${step['cost']}{race}"))
        tail = " (truncated)" if self.truncated else ""
        self.status.config(
            text=f"step {self.idx}/{len(self.steps) - 1} | {step['label']}{tail}")

    # ----- controls -----
    def on_continue(self):
        if self.idx >= len(self.steps) - 1:
            self.idx = 0
        self.playing = True
        self._tick()

    def _tick(self):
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
        """Jump forward to the next full-coverage layout; wraps to the first."""
        self.on_pause()
        if not self.steps:
            return
        cur = self.steps[self.idx].get("sols", 0)
        nxt = None
        for j in range(self.idx + 1, len(self.steps)):
            if self.steps[j].get("sols", 0) > cur:
                nxt = j
                break
        if nxt is None:
            for j, s in enumerate(self.steps):
                if s.get("sols", 0) > 0:
                    nxt = j
                    break
            if nxt is None:
                messagebox.showinfo("Solutions", "No full-coverage layout in this trace.")
                return
        if nxt == self.idx:
            messagebox.showinfo("Solutions", "Only one full-coverage layout in this trace — already showing it.")
            return
        self.idx = nxt
        self._render()


def main():
    root = tk.Tk()
    CCTVStreetGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
