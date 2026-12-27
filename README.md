# N-Queens Backtracking — Group Project

**Topic:** Backtracking – N-Queen Problem (Category A.1)
**Repo:** https://github.com/Imhaq1m/N_Queens_Backtracking

> **Read this first, team.** Imran wrote all the code. Your job is to be able to
> **run it, understand it, and demo it solo** — the viva requires every member to
> present the whole project alone. This file tells you exactly how.

---

## 1. What this project is (60 seconds)

Two halves, one idea (backtracking):

| Half | Question it answers | Rule |
|------|--------------------|------|
| **Theory** (`solver.py` + `visual_gui.py`) | N queens on N×N, none attacking each other | Zero overlap — classic N-Queens |
| **Real life** (`cctv_scenario.py` + `cctv_gui.py`) | Fewest CCTV cameras to watch every street on a city map | Overlap wanted — every street watched ≥ 1 |

The real-life story: a 6×6 city map with **buildings that block sight**. Cameras are
360° domes with limited range R. A camera bolted to a wall is cheap (**$1**, no pole
needed) but its own building blinds half its view; a standalone pole sees all around
but costs **$3**. The program finds the **fewest cameras first, cheapest mix second**.

---

## 2. What's in this repo

| File | What it is | You need to… |
|------|-----------|--------------|
| `solver.py` | Plain N-Queens engine (no printing, no CCTV words) | Know it does row-by-row DFS + undo |
| `visual_gui.py` | Theory visualizer (chessboard + live code panel) | Run it, click through it |
| `cctv_scenario.py` | Street engine (map, circular coverage, optimal search) | Know the 5 key functions (Sec. 6) |
| `cctv_gui.py` | Street visualizer (city map + coverage race) | Run it, click through it |
| `demo_cctv.py` | Terminal demo: optimal cover, queens-vs-streets, pillar case | Run it once, quote it in viva |
| `experiment.py` | Prints the numbers for the report (queens table + street tables) | Run it once, paste tables into report |

Rules we kept on purpose: theory files never mention CCTV, street files never import
`solver`. If anyone asks "where's the seam?", that's the answer.

---

## 3. Setup (5 minutes, nothing to install except Python)

You need **Python 3 (3.10+ fine, we use 3.12)** with **tkinter** (ships with normal
Python on Windows/Mac; on some Linux install `python3-tk`). No pip packages. Zero.

```bash
git clone https://github.com/Imhaq1m/N_Queens_Backtracking
cd N_Queens_Backtracking
```

Check your machine:

```bash
python3 --version            # expect 3.x
python3 -c "import tkinter; print('tkinter OK')"
python3 -m py_compile solver.py visual_gui.py cctv_scenario.py cctv_gui.py demo_cctv.py experiment.py && echo COMPILE-OK
```

If `import tkinter` fails, that machine can't run the GUIs — use another laptop for the
demo (the terminal scripts `demo_cctv.py` / `experiment.py` still work without a screen).

---

## 4. Run commands (copy-paste)

```bash
python3 visual_gui.py     # theory board. Needs a screen.
python3 cctv_gui.py       # street map. Needs a screen.
python3 demo_cctv.py      # terminal, works anywhere. ~2 seconds.
python3 experiment.py     # terminal, works anywhere. ~1 minute (N=9,10 are slow).
```

Expected terminal output (counts must match on every machine; **times will differ**):

```
N= 4  solutions=   2  nodes=      17  ...
...
N=10  solutions= 724  nodes=   35539  ...
```

```
map=6x6 fixed  streets=29 walls=7  R=2
greedy U=5  lower L=3  optimal k=4 cost=$10  total branches=221
k=3  branches=      7  covered=False
k=4  branches=    214  covered=True
```

```
R=1  optimal k=8  cost=$16 ...
R=2  optimal k=4  cost=$10 ...
R=3  optimal k=3  cost=$5  ...
R=4  optimal k=2  cost=$6  ...
```

If counts differ, stop and tell Imran — it means the code changed.

---

## 5. Theory GUI walkthrough (`visual_gui.py`)

Defaults: N=4, no fixed queens. Left = board, right = live code as nested recursion frames.

**Board:** blue `Q` = queen, orange `F` = fixed queen, pink = attacked square.
**Panel:** each live call frame is an indented box nested directly under
the parent line that called it (connector arrow + `|| paused ↓ …` marker),
so where execution sits in the stack is always visible, including on
backtrack (the child vanishes and the parent expands in place). The
active frame shows its whole curated real code with exactly one line
highlighted yellow at a time — the tape steps line by line through
`search_row` and `who_attacks`, not event by event. Ancestor frames are
dimmed windows around their paused call line with their frozen variables
in the header; functions outside the call path are chips in the header
row. Click a frame/chip (or press `F`/`Shift+F`) to front a function for
inspection; `Esc` returns to the live step. The explanation sits inline
beside the highlighted line itself.
**Variables (live watch):** directly below the nested panel, two blocks —
**Globals** (make_steps-scope variables shared by every frame: `n/fixed`,
the `board` list, `rows entered / skipped / solutions`) above **This
frame** (the active frame's `row`, `column`, `attacker`) — every tracked
variable's current value frozen at the highlighted line. Highlighted = changed by this step; `—` = not assigned
yet in this frame (e.g. `column` on a solution step). Row/col shown 1-based
as on the board; the code counts from 0.

**Buttons (left → right):**

| Button | Does |
|--------|------|
| Continue | Auto-play (replays from start if at end) |
| Pause | Freeze |
| Next / Undo | Step one executed line forward / back (`→` / `←` keys also work) |
| Restart | Back to step 0 |
| Skip to result | Jump to the final step |
| **Another solution** | Jump to the **next solution board** (wraps to #1; tells you if 0 or 1 exist) |
| `F` / `Shift+F`, `Esc` | Front next/previous function frame for inspection / return to live step (clicking a frame/chip also works) |

**Inputs (top):** `N` (1–8; GUI cap — use `experiment.py` for 9–10), `fixed`
e.g. `1:2, 3:4` meaning row 1 col 2 (1-indexed), `show skipped squares`,
`show attacks`, `delay ms`. Press **Load** after changing anything.

**30-second viva script:** Load N=4 → step/Continue through the first lines
(checks, `who_attacks`, place, recurse) → Another solution ("here's layout 1…
and layout 2") → point at the yellow line ("the highlight is the actual line
running, one line at a time").

---

## 6. Street GUI walkthrough (`cctv_gui.py`)

Map is **locked 6×6** (everyone shows identical numbers):

```
##....   (# = building, dark — blocks sight, never needs watching)
##....   (. = street — must be watched ≥ 1, may host a camera)
......
......
..###.
......
```

**Board:** dark `#` = building, green = watched, red = still blind. Blue `W1` =
$1 wall unit, purple `P3` = $3 pole, orange `F` = pillar (pre-existing camera).
Dashed circle = range halo (approximate — the green/red tint is the exact,
wall-aware truth). `+N` badge = new streets that viewer would add;
**green ring = winner**, grey = the rest; **yellow dashed = the blind cell** they fight over.
**Panel:** nested recursion frames, as in the theory GUI — each live
frame is an indented box under the parent line that called it (paused
at the sort line 28 or the recurse line 31), with its frozen `chosen` /
blind count in the header; the active frame shows all of its real
algorithmic code with exactly one line highlighted, stepping line by
line through `trace` / `search` / `rank`. Functions outside the call
path are wrapping header chips — including the helpers that run
silently at Load (`get_walls`/`get_streets`, `sees`/`blocked`/
`line_hits_box`, `covered_by`, `greedy`/`min_cams`), whose full bodies
are display-only boxes (no tape steps of their own). Click a
frame/chip or press `F`/`Shift+F` to front a function; `Esc` returns to
the live step. Tall stacks and tall inspection cards scroll (panel
scrollbar / mouse wheel); playback auto-follows the executing line.
The explanation sits inline beside the highlighted line.
**Variables (live watch):** directly below the nested panel, two blocks —
**Globals** (trace-scope variables shared by every frame: `k / L / U`,
pillars/R, walls/streets, pillar cover $, the `chosen` trail + `on map`,
best layout so far, branches, best costs) above **This frame** (the active
frame's `blind`, `first blind`, `candidate`, `slots`, `cost spent`,
`max new`) — every tracked variable's current value frozen at the
highlighted line.
Highlighted = changed by this step; `—` = not assigned yet in this frame
(e.g. `cost spent` on a prune step, `candidate` on a sort step where
the ranked best is shown instead). Sites shown 1-based as on the map.

**Inputs (top):** `pillars` e.g. `3:3` (must be a street — buildings rejected),
`range R` 1–4 (default 2), `show pruned branches`, **`show coverage race`**
(the +N showdown — leave ON for the viva), `show coverage`, `delay ms`.
Press **Load** after changes (trace rebuilds; coverage toggle repaints live).

**Counters** live in the variables block (`k / L / U`, blind count,
best costs, branches/layouts); sort steps also name the race winner
in the status line.

**Buttons:** same 7 as theory. **Another solution** hops between full covers:
at R=2 there are 3 (`$10 new best` → `$12 pricier` → `$10 tied` → wraps) while the
final answer stays $10 — say that sentence in the viva.

**30-second viva script:** Load defaults → step to the first sort (`ranked 6 viewers: best row 2 col 4 (+11)`)
("it measures every viewer first — row 1 col 3 loses to row 2 col 4") →
Continue to the `k=3 impossible` step ("7 branches prove 3 can never cover") →
Skip to result ("k=4, $10 optimal"). Bonus: set R=1, Load ("8 cameras — range is the cost driver").

---

## 7. How the queens code works (`solver.py` + `visual_gui.py`)

Read this top to bottom — it follows the code's actual execution order.

**Data.** `board[row] = column` (or `-1` = empty), plus three sets: occupied columns,
occupied `row−column` diagonals, occupied `row+column` diagonals. `fixed = {row: column}` holds
pre-placed queens. Three sets make the attack test one lookup:
`column in cols or (row−column) in diag_down or (row+column) in diag_up`.

**`solve()` — the counting engine.**
1. Pre-check: if two fixed queens share a column/diagonal → return 0 solutions
   immediately (search never starts).
2. Seed the three sets + board with the fixed queens.
3. `backtrack(row)`:
   - `nodes += 1` (this counter becomes the report's "Nodes visited").
   - Base case `row == n` → `solutions.append(board.copy())`, return.
   - Fixed row → only one legal column, recurse to `row + 1`.
   - Else loop every column: attacked → skip (prune); else **place**
     (write board, add to 3 sets) → recurse `row + 1` → **undo**
     (erase board, remove from 3 sets) so the next column starts clean.

**`trace()` — the same DFS, but narrated.** Re-runs the identical search while
`yield`-ing events instead of counting: `place(row, col)`, `remove(row, col)`,
`solution(board)`, `dead` (fixed conflict). The GUI never touches the solver's
internals — it only listens to this event stream.

**`make_steps()` — executed lines become a rewindable tape.** It re-runs
the same search but records **one step per executed displayed line** (in
`search_row` and a recording twin of `who_attacks`), exactly one line
highlighted per step, in true execution order — loop headers, checks whose
body is skipped, call and return lines included. Each step dict freezes
`{label, why, func, lines, stack, arrow, depth, snap, cell, tone, link,
rows_in, skipped, solutions, vals}` at that moment. Result: Next/Undo is
just `index ± 1` (N=4 → 844 line steps).

**`QueensGUI` — the replay.** `reload()` parses `N` + `fixed`, builds the tape
once, renders step 0. `_draw_board()` paints Q/F ovals and pink attacked squares
(recomputed from the board via `who_attacks`); `_render()` paints the board,
the yellow lines, the "Board effect" sentence, and the counters. Transport:
Continue (auto-step with `after()`), Pause, Next/Undo, Restart, Skip to result,
and **Another solution** (scan forward for the next step whose `sols` grew;
wraps to solution #1).

---

## 8. How the street CCTV code works (`cctv_scenario.py` + `cctv_gui.py`)

Same pattern as theory — engine, event tape, replay — but the branching rule
changes from "next row" to "first blind street".

**Map → sets.** `get_walls()` collects the 7 `#` cells, `get_streets()`
the 29 `.` cells. `price(site)`: $1 if any 4-orthogonal neighbour is a
building, else $3. `read_pillars("3:3")` → `{(2,2)}`, rejected inside a `#`.

**Geometry — one disc per site, computed once.** `sees(site, R)`:
a street `t` is watched iff `hypot ≤ R` **and** the center-to-center segment
`site→t` crosses no building square (Liang–Barsky segment-vs-rectangle clip in
`line_hits_box()`; touching counts as blocked). `make_covers()` runs
this for all 29 sites once per R — after that, covering is just set unions via
`covered_by()`. The wall-mount blind side needs no special case: the building a
$1 unit bolts to automatically blocks everything behind it.

**Bounds — where k starts and ends.** `greedy()`: starting from pillar
coverage, repeatedly take the site adding the most new streets ($1 first on
ties) → feasible upper bound U (= 5 at R=2). `min_cams()`:
`ceil(blind / largest single-camera coverage)` → lower bound L (= 3). The optimum is
bracketed: it can only be L..U.

**`best_cover()` — iterative deepening, count first, cost second.**
For `k` in L..U (`need = k − pillars`):
1. `search(chosen, covered)`: count the branch; if nothing blind → total the $
   and keep it only if strictly cheaper than `best` (this is the
   "compare with the best layout at the time" rule).
2. Prune 1 (coverage): `blind > slots × max-new-per-camera` → even perfect cameras can't
   finish. Prune 2 (cost): `cost-so-far + slots × $1 > best` → even the
   cheapest finish can't beat the best *at this k*. (Strict `>`: ties and
   pricier finishes still get explored and recorded — that's why R=2 shows
   three layouts instead of one.)
3. Take the first blind square, `sorted(blind)[0]` (uncover-first: shrink 29 candidates to the
   viewers of one cell). Candidate viewers sorted by most-new-coverage, then cheapest,
   then position. Mount each → recurse → unmount (same place/recurse/undo
   rhythm as queens).
4. First feasible k returns immediately with its cheapest mix (k=4, $10);
   smaller k's all failed, so the count is proven optimal.

**`trace()` — the same search, narrated line by line.** Identical DFS, but
it records **one step per executed displayed line** in `trace` / `search` /
`rank` (bound prep — `most_one`/`blind_start`/`L`/`greedy_sites`/`U` —
is shown in the `trace` box at lines 15–19 but still runs silently
between steps; per-frame prep — `blind`, `slots`, `unused`, the
`best_new` scan updates and `spent` — is displayed and stepped). The
sort step (search line 28) carries
`ranked = [(site, +new, $cost), …]` best-first plus the blind `first_blind` —
the GUI draws this as `+N` badges (green ring = winner, grey = rest, yellow
dashed = the blind cell). Per branch: first-blind check, coverage/cost
prune checks, mount, recurse, unmount, finished layouts compared to the
best at that moment (`$10 new best` / `$12 pricier` / `$10 tied`), failed-k
summaries (`k=3 impossible (7 branches)`), and a final optimal step.
R=2 defaults → 3537 steps.

**`CctvGUI` — the replay.** `reload()` parses pillars + R, rebuilds the
coverage cache, builds the trace once. `_draw_board()` tints green/red from
`covered_by()`, stamps W1/P3/FIX ovals, halos the R-disc, and rings the race.
`_render()` = board + nested-frame panel (active frame with one yellow
line and its explanation beside it, ancestor frames paused at their call
lines above/around it, absent-function chips in wrapping header rows) + variables block below the
panel + status. Same 7 buttons plus `F`/`Shift+F`/`Esc` manual inspection;
**Another solution** hops `sols` 1 → 2 → 3 → wraps.

---

## 9. Numbers for the report (paste-ready)

**Queens N=4→10** (from `experiment.py`; times vary, counts don't):

| N | Solutions | Nodes visited |
|---|-----------|---------------|
| 4 | 2 | 17 |
| 5 | 10 | 54 |
| 6 | 4 | 153 |
| 7 | 40 | 552 |
| 8 | 92 | 2057 |
| 9 | 352 | 8394 |
| 10 | 724 | 35539 |

**Streets, fixed map, R=2:**

| k tried | Branches | Fully covers? |
|---------|----------|----------------|
| 3 | 7 | no |
| 4 | 214 | yes (OPTIMAL k=4, $10) |

**Range sweep:**

| R | Optimal k | Cheapest cost | Branches |
|---|-----------|---------------|----------|
| 1 | 8 | $16 | 1269 |
| 2 | 4 | $10 | 221 |
| 3 | 3 | $5 | 302 |
| 4 | 2 | $6 | 91 |

One-line takeaways: queens nodes/time explode ~4× per N (enumeration wall);
streets need 4 cameras vs queens' 6 on the same 6×6 (saves 2, overlap wanted);
R=4 uses fewer cameras than R=3 but costs more ($6 both-poles vs $5) — count ≠ cost.

**Complexity + class (say exactly this):** backtracking O(N!) time worst-case,
O(N) space (sets + board + depth N); streets O(C(29,k)) time, O(S) space.
Plain N-Queens decision is in P; **Completion** (pre-fixed) is NP-complete and
#P-complete (Gent–Jefferson–Nightingale 2017); min-cover is Set-Cover NP-hard.

**Future work (4d-iii):** bitmask ints, symmetry ÷8, forward-checking, M×N maps,
per-site weights, parallel k-split.

---

## 10. Viva dry-run checklist (each member, alone, 5 min)

- [ ] `visual_gui.py`: place → skip (red link) → solution → Another solution → wrap.
- [ ] Say what the yellow line is and what `rows entered / skipped squares` mean;
      point at the Variables watch (highlighted = changed this step, `—` = not yet assigned).
- [ ] `cctv_gui.py`: sort step (+11 winner) → `k=3 impossible` → final $10 layout;
      name the current `site` / `first_blind` from the Variables watch.
- [ ] Explain wall $1 vs pole $3 + blind side ("the wall it bolts to blinds it").
- [ ] Quote: k=4, $10, R sweep 8→2 cameras, queens-6 vs streets-4.
- [ ] Answer: "why sort best-first?" (finds cheap cover early → bound bites; order
      never changes correctness) and "why DFS goes deep first?" (recurse inside the
      loop; k=3 looks flat only because every branch prunes instantly).

## 11. Troubleshooting

| Symptom | Fix |
|---------|-----|
| `No module named 'tkinter'` / blank window | Python lacks tk (`apt install python3-tk`), or no screen — use another laptop; `demo_cctv.py`/`experiment.py` still run headless |
| `GUI is capped at N<=8` | Expected — run `experiment.py` for N=9,10 |
| `pillar sits inside a building` | Pillars must be `.` cells, format `row:col` 1-indexed |
| `(truncated: use small N)` | Step cap hit — smaller N or uncheck `show skipped squares` |
| Counts differ from Sec. 8 | Tell Imran before touching anything |
| `TclError: no display` | No screen (SSH/server) — GUIs need a desktop; terminal scripts are fine |

## References

1. Gent, Jefferson & Nightingale (2017). Complexity of N-Queens Completion. JAIR.
2. Russell & Norvig — backtracking CSP chapter (baseline pseudocode).
3. Queen domination / Set-Cover NP-hardness (street min-cover justification).
4. Course slides 02–13 — format reference (definition → example → analysis).
