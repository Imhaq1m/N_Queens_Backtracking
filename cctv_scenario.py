"""Street CCTV camera placement (the real-life part of the project).

This file is the "engine". It does all the maths and searching, but it
draws nothing and needs no screen. The screen part is cctv_gui.py.

Map legend
----------
The city is a small grid of squares (the DEMO_MAP below):

    '#'  building   - blocks the view of cameras, never needs watching,
                      and can never hold a camera.
    '.'  street     - must be watched by at least one camera.
                      A camera may also be mounted on a street square.

Camera cost
-----------
$1  wall-mounted camera - cheap, but only allowed on a street square
    that touches a building (up, down, left or right).
$3  pole camera         - expensive, can go on any street square.
    (The building the $1 camera bolts to blocks everything behind it,
    so cheap has a price: less coverage. That trade-off is the point.)

How a camera "sees"
-------------------
Each camera looks in all directions (360 degrees) up to range R.
A street square counts as watched when BOTH are true:
  1. it is close enough (straight-line distance <= R), and
  2. the straight line from the camera to that square does not cross
     any building square. Even touching a building corner blocks it.

How the best layout is found
----------------------------
Goal, in order:  (1) watch every street, (2) use as few cameras as
possible, (3) within that fewest number, pay as little as possible.

To prove "fewest", the program tries k = (lower bound), then k+1, ...
until a layout works. The first k that works is the minimum count,
and every smaller k has been tried and failed, so the proof is honest.
Inside one k it keeps the cheapest layout seen so far and compares
every finished layout against it ("the best layout at the time").

Trees are kept small by two shortcuts (pruning):
  * If the blind streets are more than (slots left x best single
    camera), this branch can never finish - give up early.
  * If the money spent already plus the cheapest possible finish
    ($1 per remaining camera) is strictly worse than the best layout,
    give up early. A finish that would only tie the best is NOT cut,
    so tied (and some pricier) finished layouts are still recorded,
    while the cheapest stays the final answer.

Pillars
-------
A pillar is a camera that is already installed. Pillars choose only
WHERE; the program works out their cost automatically, they must stay,
they count towards k, and they may not sit inside a building.

Why this file is separate from solver.py
----------------------------------------
solver.py is only about chess queens. This file is only about streets.
Neither imports the other. They share the same idea (backtracking:
try, recurse, undo) but not the same code.
"""

import math
import time


# Prices, used everywhere (keep the names: other files import them).
WALL_CAMERA_COST = 1
POLE_CAMERA_COST = 3

# The one fixed city map used by the demo, the GUI and the experiments.
# 6 rows x 6 columns. '#' = building, '.' = street.
# There are 7 buildings and 29 streets on this map.
DEMO_MAP = (
    "##....",
    "##....",
    "......",
    "......",
    "..###.",
    "......",
)


# NOTE: the real code lines shown in the GUI live with the GUI, in
# cctv_gui.py (FUNCTION_BOXES: one box per function, copied lines numbered
# locally per box, long lines wrapped). Trace steps record which box/line
# is responsible as ("responsible_function_name", "highlighted_code_lines")
# pairs: see trace_cover() below. If the search code here changes, copy
# the changed lines into cctv_gui.py as well.


# ----------------------------------------------------------------------------
# Reading the map: which squares are buildings, which are streets?
# A "site" / "highlighted_cell" below is always a (row, column) pair, numbered from 0.
# ----------------------------------------------------------------------------
def street_buildings(grid=DEMO_MAP):
    """Return the set of (row, column) pairs where the map shows '#'."""
    building_squares = set()
    for row_index, row_text in enumerate(grid):
        for column_index, map_character in enumerate(row_text):
            if map_character == "#":
                building_squares.add((row_index, column_index))
    return building_squares


def street_cells(grid=DEMO_MAP):
    """Return the set of (row, column) pairs where the map shows '.'."""
    street_squares = set()
    for row_index, row_text in enumerate(grid):
        for column_index, map_character in enumerate(row_text):
            if map_character == ".":
                street_squares.add((row_index, column_index))
    return street_squares


def mount_cost(camera_site, building_squares):
    """Price of a camera at `camera_site`: $1 next to a building, otherwise $3.

    "Next to" means the four squares sharing an edge (up/down/left/right).
    Diagonal neighbours do not count.
    """
    camera_row, camera_column = camera_site
    four_edge_neighbour_offsets = ((1, 0), (-1, 0), (0, 1), (0, -1))  # down, up, right, left
    for row_offset, column_offset in four_edge_neighbour_offsets:
        neighbour_square = (camera_row + row_offset, camera_column + column_offset)
        if neighbour_square in building_squares:
            return WALL_CAMERA_COST
    return POLE_CAMERA_COST


# ----------------------------------------------------------------------------
# Geometry: does a building block the view between two squares?
#
# We draw the straight line from the centre of the camera square to the
# centre of the target square. Squares are treated as boxes of size 1x1,
# so a square at (row, column) covers x in [column, column+1] and
# y in [row, row+1] on a normal graph (x = column, y = row).
#
# segment_touches_rectangle() asks: does the line touch this box?
# It uses the classic Liang-Barsky clipping idea:
#   * Walk along the line with a parameter t that goes 0 -> 1
#     (0 = start point, 1 = end point).
#   * The box limits which part of the line can possibly be inside it:
#     keep the latest "enter" time and the earliest "exit" time.
#   * If enter is still <= exit at the end, the line does touch the box.
# Touching counts as blocked, so we err on the "blocked" side.
# ----------------------------------------------------------------------------
def segment_touches_rectangle(segment_start_x, segment_start_y, segment_end_x, segment_end_y, rectangle_min_x, rectangle_max_x, rectangle_min_y, rectangle_max_y, floating_point_tolerance=1e-9):
    """True if the segment (segment_start_x,segment_start_y)->(segment_end_x,segment_end_y) touches the rectangle.

    The rectangle spans x in [rectangle_min_x, rectangle_max_x] and y in [rectangle_min_y, rectangle_max_y].
    `floating_point_tolerance` is a tiny tolerance so floating-point dust does not flip answers.
    """
    segment_delta_x = segment_end_x - segment_start_x
    segment_delta_y = segment_end_y - segment_start_y

    # t must stay between latest_enter_fraction and earliest_exit_fraction to be inside the box.
    latest_enter_fraction = 0.0   # we enter the box no earlier than the start point
    earliest_exit_fraction = 1.0    # we leave the box no later than the end point

    # Each box edge gives one test. edge_rate is the line's speed
    # towards that edge; distance_to_edge is how far the start is from it.
    rectangle_edge_tests = (
        (-segment_delta_x, segment_start_x - rectangle_min_x),   # left edge
        (segment_delta_x, rectangle_max_x - segment_start_x),    # right edge
        (-segment_delta_y, segment_start_y - rectangle_min_y),   # bottom edge
        (segment_delta_y, rectangle_max_y - segment_start_y),    # top edge
    )
    for edge_rate, distance_to_edge in rectangle_edge_tests:
        if abs(edge_rate) < floating_point_tolerance:
            # Line runs parallel to this edge: it can only be inside
            # if the start point is already on the correct side.
            if distance_to_edge < 0:
                return False
        else:
            # Fraction t where the line crosses this edge.
            edge_crossing_fraction = distance_to_edge / edge_rate
            if edge_rate < 0:
                # Entering the box through this edge.
                if edge_crossing_fraction > earliest_exit_fraction:
                    return False
                if edge_crossing_fraction > latest_enter_fraction:
                    latest_enter_fraction = edge_crossing_fraction
            else:
                # Leaving the box through this edge.
                if edge_crossing_fraction < latest_enter_fraction:
                    return False
                if edge_crossing_fraction < earliest_exit_fraction:
                    earliest_exit_fraction = edge_crossing_fraction
    return latest_enter_fraction <= earliest_exit_fraction + floating_point_tolerance


def segment_blocked(camera_square, target_square, building_squares):
    """True if a building blocks the view from `camera_square` square to `target_square` square.

    `camera_square` and `target_square` are (row, column) pairs. We test centre to centre,
    so we add 0.5 to each coordinate to land in the middle of a square.
    """
    view_line_start_x, view_line_start_y = camera_square[1] + 0.5, camera_square[0] + 0.5
    view_line_end_x, view_line_end_y = target_square[1] + 0.5, target_square[0] + 0.5

    for building_row_index, building_column_index in building_squares:
        # This building is a box: x in [col, col+1], y in [row, row+1].
        if segment_touches_rectangle(view_line_start_x, view_line_start_y, view_line_end_x, view_line_end_y,
                          building_column_index, building_column_index + 1,
                          building_row_index, building_row_index + 1):
            return True
    return False


def coverage_from(camera_site, camera_range=2, building_squares=None, street_squares=None, grid=DEMO_MAP):
    """All street squares watched by one camera at `camera_site` with range camera_range.

    A street square is watched when it is within distance camera_range AND no
    building blocks the straight line to it. The camera's own square
    always counts (distance 0, and a line of length 0 crosses nothing).
    """
    if building_squares is None:
        building_squares = street_buildings(grid)
    if street_squares is None:
        street_squares = street_cells(grid)

    watched = set()
    camera_row, camera_column = camera_site
    for target_row, target_column in street_squares:
        distance = math.hypot(camera_row - target_row, camera_column - target_column)
        # +1e-9: tiny tolerance so "exactly camera_range away" is not lost to rounding.
        if distance <= camera_range + 1e-9:
            if not segment_blocked(camera_site, (target_row, target_column), building_squares):
                watched.add((target_row, target_column))
    return watched


def cover_of(camera_sites, coverage_by_camera_site, grid=DEMO_MAP):
    """Union of the watched squares of several camera_sites (what they cover together)."""
    covered_street_squares = set()
    for camera_site in camera_sites:
        covered_street_squares.update(coverage_by_camera_site.get(camera_site, set()))
    return covered_street_squares


def coverage_from_cache(street_squares, building_squares, camera_range):
    """Precompute {camera_site: watched-set} once for every street square.

    The search asks "what does this camera see?" thousands of times.
    Computing it once and storing it in a dict (the coverage_by_camera_site) is much faster
    than recomputing the geometry every time.
    """
    coverage_by_camera_site = {}
    for camera_site in street_squares:
        coverage_by_camera_site[camera_site] = coverage_from(camera_site, camera_range, building_squares, street_squares)
    return coverage_by_camera_site


# ----------------------------------------------------------------------------
# Bounds: the smallest possible k and a first possible k.
# Knowing L <= answer <= U means the search only tries k = L, L+1, ..., U.
# ----------------------------------------------------------------------------
def greedy_cover(street_squares, building_squares, coverage_by_camera_site, fixed_pillar_sites=frozenset()):
    """A quick, merely-good cover. Returns the list of sites it picked.

    Greedy idea: again and again, mount whichever camera watches the
    most still-still_blind_streets street_squares (cheapest first when two cameras tie).
    This always finishes (every candidate_site sees at least itself), and the
    number of cameras it uses is the upper bound U.
    """
    covered_street_squares = cover_of(fixed_pillar_sites, coverage_by_camera_site)
    greedy_camera_sites = list(fixed_pillar_sites)

    # Keep picking until nothing is still_blind_streets.
    while True:
        still_blind_streets = set(street_squares) - covered_street_squares
        if not still_blind_streets:
            break

        site_adding_most_new_streets = None
        largest_new_street_count_found = -1
        for candidate_site in sorted(street_squares):
            if candidate_site in greedy_camera_sites:
                continue  # already mounted; pick something new
            new_streets_candidate_would_add = len(coverage_by_camera_site[candidate_site] - covered_street_squares)
            candidate_adds_more_than_best = new_streets_candidate_would_add > largest_new_street_count_found
            candidate_ties_best_but_is_cheaper = (
                new_streets_candidate_would_add == largest_new_street_count_found
                and site_adding_most_new_streets is not None
                and mount_cost(candidate_site, building_squares) < mount_cost(site_adding_most_new_streets, building_squares)
            )
            if candidate_adds_more_than_best or candidate_ties_best_but_is_cheaper:
                site_adding_most_new_streets = candidate_site
                largest_new_street_count_found = new_streets_candidate_would_add

        # Safety net: if nothing new can be watched, stop.
        # (On our map this never happens, because a candidate_site sees itself.)
        if site_adding_most_new_streets is None or largest_new_street_count_found <= 0:
            break

        greedy_camera_sites.append(site_adding_most_new_streets)
        covered_street_squares.update(coverage_by_camera_site[site_adding_most_new_streets])

    return greedy_camera_sites


def street_lower_bound(uncovered_count, max_streets_one_camera_can_watch):
    """Smallest k that could possibly work: ceil(uncovered / max_streets_one_camera_can_watch).

    Even the best single camera watches at most `max_streets_one_camera_can_watch` new streets,
    so k cameras can cover at most k * max_streets_one_camera_can_watch. To cover everything we
    need k * max_streets_one_camera_can_watch >= uncovered_count, i.e. k >= uncovered / max_streets_one_camera_can_watch.
    The formula (a + b - 1) // b is integer "round up" division.
    """
    if uncovered_count <= 0:
        return 0
    if max_streets_one_camera_can_watch <= 0:
        # No camera watches anything new: give up and report all of them.
        return uncovered_count
    return (uncovered_count + max_streets_one_camera_can_watch - 1) // max_streets_one_camera_can_watch


# ----------------------------------------------------------------------------
# The optimal search.
#
# Plain-English version of find_min_cover():
#   for k = lower, lower+1, ..., upper:
#       run a backtracking search allowed to mount at most k cameras
#       (pillars already count towards k)
#       if any layout watches every street: that k is optimal, and the
#       cheapest layout found inside this k is the answer. Stop.
#   (If the loop ends with nothing, fall back to the greedy layout.)
#
# Inside one k, the search works like this (uncover-first branching):
#   * Find the first (topmost/leftmost) blind street square.
#   * Only cameras that can see THAT square are candidates - any working
#     layout must include at least one of them, so trying only them is safe.
#   * Try those candidates best-first: most new streets first, then
#     cheapest, then topmost/leftmost. Mount, recurse, unmount.
# ----------------------------------------------------------------------------
def find_min_cover(grid=DEMO_MAP, pillars=frozenset(), camera_range=2):
    """Find the fewest cameras that watch every street; cheapest among those.

    Returns a dict with keys:
      minimum_camera_count   minimum number of cameras (pillars included)
      cheapest_layout_camera_sites   sorted list of (row, column) sites of the best layout
      cheapest_layout_cost_dollars   total price of that layout
      results_by_camera_count_limit   [(k, branches, covered?), ...] for every k tried
      total_search_branches   total branches tried across all k
      greedy_camera_count_upper_bound   upper bound U from greedy_cover()
      lower_camera_count_bound   lower bound L
      pillar_camera_sites   the pillars that were fixed (sorted list)
      camera_range   the range that was used
      seconds_spent_searching   seconds spent searching (absent if pillars already cover all)
    """
    pillars = set(pillars)
    building_squares = street_buildings(grid)
    street_squares = street_cells(grid)

    # A pillar must sit on a street square: not inside a building,
    # and not off the map entirely.
    for pillar_row, pillar_column in pillars:
        if (pillar_row, pillar_column) in building_squares:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "sits inside a building")
        if (pillar_row, pillar_column) not in street_squares:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "is off the street map")

    # Precompute coverage and prices once; the search only looks these up.
    coverage_by_camera_site = coverage_from_cache(street_squares, building_squares, camera_range)
    cost_by_camera_site = {}
    for candidate_site in street_squares:
        cost_by_camera_site[candidate_site] = mount_cost(candidate_site, building_squares)

    # Pillars come pre-installed: their coverage and cost are the starting
    # point of every branch ("base"), and they count towards k.
    streets_already_covered_by_pillars = cover_of(pillars, coverage_by_camera_site)
    cost_of_fixed_pillars = sum(cost_by_camera_site[candidate_site] for candidate_site in pillars)

    # Special case: the pillars alone already watch every street.
    if streets_already_covered_by_pillars >= street_squares:
        return {"minimum_camera_count": len(pillars), "cheapest_layout_camera_sites": sorted(pillars),
                "cheapest_layout_cost_dollars": cost_of_fixed_pillars, "results_by_camera_count_limit": [], "total_search_branches": 0,
                "greedy_camera_count_upper_bound": len(pillars), "lower_camera_count_bound": len(pillars),
                "pillar_camera_sites": sorted(pillars), "camera_range": camera_range}

    # Bounds: the answer is somewhere between lower_camera_count_bound and greedy_camera_count_upper_bound (inclusive).
    largest_street_count_one_camera_can_watch = max(len(watched) for watched in coverage_by_camera_site.values())
    initial_blind_street_count = len(set(street_squares) - streets_already_covered_by_pillars)
    lower_camera_count_bound = len(pillars) + street_lower_bound(initial_blind_street_count, largest_street_count_one_camera_can_watch)
    greedy_camera_layout = greedy_cover(street_squares, building_squares, coverage_by_camera_site, pillars)
    greedy_camera_count_upper_bound = len(greedy_camera_layout)
    lower_camera_count_bound = max(lower_camera_count_bound, len(pillars))
    greedy_camera_count_upper_bound = max(greedy_camera_count_upper_bound, lower_camera_count_bound)

    results_by_camera_count_limit = []
    total_search_branches = 0
    search_start_time = time.perf_counter()

    # Try each k from small to large. The first k that works wins on count.
    for total_camera_count_limit in range(lower_camera_count_bound, greedy_camera_count_upper_bound + 1):
        new_cameras_allowed_beyond_pillars = total_camera_count_limit - len(pillars)

        # Best layout found for THIS k so far. `nonlocal` lets the nested
        # search_layouts() function update these variables from the enclosing loop.
        cheapest_layout_for_this_count = None
        cheapest_cost_for_this_count = math.inf
        branches_for_this_count = 0

        def search_layouts(chosen_camera_sites, covered_streets_on_this_branch):
            """Backtracking search inside one fixed k.

            chosen_camera_sites  = sites mounted on this branch (pillars not included)
            covered_streets_on_this_branch = streets already watched (pillars included)
            """
            nonlocal cheapest_layout_for_this_count, cheapest_cost_for_this_count, branches_for_this_count
            branches_for_this_count += 1

            blind_streets_on_this_branch = set(street_squares) - covered_streets_on_this_branch

            # Finished layout: every street is watched. Keep track of the
            # cheapest one seen so far ("best layout at the time").
            if not blind_streets_on_this_branch:
                total_cost_of_this_layout = cost_of_fixed_pillars + sum(cost_by_camera_site[candidate_site] for candidate_site in chosen_camera_sites)
                if total_cost_of_this_layout < cheapest_cost_for_this_count:
                    cheapest_cost_for_this_count = total_cost_of_this_layout
                    cheapest_layout_for_this_count = list(chosen_camera_sites)
                return

            camera_slots_left = new_cameras_allowed_beyond_pillars - len(chosen_camera_sites)
            if camera_slots_left <= 0:
                return  # no cameras left, but streets are still blind

            # Prune 1 (coverage): even if every remaining camera adds the
            # maximum possible new streets, can we still finish in time?
            sites_not_used_on_this_branch = [candidate_site for candidate_site in street_squares
                               if candidate_site not in chosen_camera_sites and candidate_site not in pillars]
            max_new_streets_one_camera_could_add = 0
            for candidate_site in sites_not_used_on_this_branch:
                new_streets_this_candidate_would_add = len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch)
                if new_streets_this_candidate_would_add > max_new_streets_one_camera_could_add:
                    max_new_streets_one_camera_could_add = new_streets_this_candidate_would_add
            if max_new_streets_one_camera_could_add <= 0 or len(blind_streets_on_this_branch) > camera_slots_left * max_new_streets_one_camera_could_add:
                return

            # Prune 2 (cost): assume every remaining camera is the cheapest
            # ($1). If even that cannot beat the best layout, give up.
            # The comparison is strict ('>'): a finish that would only tie
            # the best is still explored, so tied/pricier layouts can be
            # recorded by the GUI trace while the cheapest stays the answer.
            cost_spent_so_far_on_this_branch = cost_of_fixed_pillars + sum(cost_by_camera_site[candidate_site] for candidate_site in chosen_camera_sites)
            if cost_spent_so_far_on_this_branch + camera_slots_left * WALL_CAMERA_COST > cheapest_cost_for_this_count:
                return

            # Uncover-first: work on the first blind street square.
            first_blind_street = sorted(blind_streets_on_this_branch)[0]
            candidate_cameras_that_can_watch_it = [candidate_site for candidate_site in sites_not_used_on_this_branch
                       if first_blind_street in coverage_by_camera_site[candidate_site]]

            # Best-first order: most new streets, then cheapest,
            # then topmost row, then leftmost column.
            def viewer_sort_key(candidate_site):
                new_streets = len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch)
                return (-new_streets, cost_by_camera_site[candidate_site], candidate_site[0], candidate_site[1])

            candidate_cameras_that_can_watch_it.sort(key=viewer_sort_key)

            # Try each viewer: mount it, search deeper, unmount it.
            for candidate_site in candidate_cameras_that_can_watch_it:
                chosen_camera_sites.append(candidate_site)
                search_layouts(chosen_camera_sites, covered_streets_on_this_branch | coverage_by_camera_site[candidate_site])
                chosen_camera_sites.pop()

        search_layouts([], set(streets_already_covered_by_pillars))
        total_search_branches += branches_for_this_count

        found_layout_with_this_count = cheapest_layout_for_this_count is not None
        results_by_camera_count_limit.append((total_camera_count_limit, branches_for_this_count, found_layout_with_this_count))

        # First feasible k wins on count; its cheapest layout wins on cost.
        if found_layout_with_this_count:
            seconds_spent_searching = time.perf_counter() - search_start_time
            return {"minimum_camera_count": total_camera_count_limit,
                    "cheapest_layout_camera_sites": sorted(cheapest_layout_for_this_count + list(pillars)),
                    "cheapest_layout_cost_dollars": cheapest_cost_for_this_count, "results_by_camera_count_limit": results_by_camera_count_limit, "total_search_branches": total_search_branches,
                    "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound, "lower_camera_count_bound": lower_camera_count_bound,
                    "pillar_camera_sites": sorted(pillars), "camera_range": camera_range, "seconds_spent_searching": seconds_spent_searching}

    # No k worked (should not happen: greedy always finds one, and the
    # loop includes greedy's k). Fall back to the greedy layout so that
    # callers always get a usable answer.
    seconds_spent_searching = time.perf_counter() - search_start_time
    cost_of_greedy_layout = sum(cost_by_camera_site[candidate_site] for candidate_site in greedy_camera_layout)
    return {"minimum_camera_count": greedy_camera_count_upper_bound, "cheapest_layout_camera_sites": sorted(greedy_camera_layout),
            "cheapest_layout_cost_dollars": cost_of_greedy_layout, "results_by_camera_count_limit": results_by_camera_count_limit, "total_search_branches": total_search_branches,
            "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound, "lower_camera_count_bound": lower_camera_count_bound,
            "pillar_camera_sites": sorted(pillars), "camera_range": camera_range, "seconds_spent_searching": seconds_spent_searching}


# ----------------------------------------------------------------------------
# Trace for the GUI.
#
# This runs the exact same search as find_min_cover(), but instead of
# only returning the final answer it records one "step" for every event:
# trying a k, scanning candidates, mounting, unmounting, pruning, and
# each finished layout. The GUI then just plays these steps back with
# Next / Undo / Continue buttons.
#
# Step dict keys: label, why, responsible_function_name,
# highlighted_code_lines, call_stack, active_call_arrow,
# recursion_depth, camera_sites_on_map, highlighted_cell, step_tone,
# search_branches_entered, blind_street_count,
# camera_count_limit_being_tried, cost_of_cameras_on_map,
# complete_layouts_found_so_far, best_complete_layout_cost_so_far,
# ranked_candidate_cameras, blind_street_being_covered.
#   responsible_function_name  function responsible for this step (its GUI box glows)
#   highlighted_code_lines  [(function_name, local_line), ...] lines to highlight yellow
#            (may name a secondary function, e.g. mount_cost on a mount step)
#   call_stack    call stack root->active; call_stack[-1] == responsible function (dim glow in GUI)
#   active_call_arrow  (sender, receiver, arg_label) active call arrow, or None
#   recursion_depth    live search_layouts() frames at recording time, or None when search_layouts is absent
#   step_tone     "valid" = green, "blocked" = red, "undo" = orange, "solution" = purple
#   ranked_candidate_cameras   on "scan" steps: [(candidate_site, new_streets_it_adds, cost), ...] best-first,
#            so the GUI can draw the "+N" coverage race before mounting
#   blind_street_being_covered   the blind square being covered on a scan step
#   variable_values   variables in scope at the highlighted line (copies):
#            camera_range + pillar_camera_sites always; L/U/k/new-allowed once
#            the k loop starts; inside search_layouts also chosen_camera_sites,
#            blind_streets_on_this_branch, cheapest_cost_for_this_count and
#            branches_for_this_count, plus camera_slots_left /
#            max_new_streets_one_camera_could_add / cost_spent_so_far_on_this_branch /
#            first_blind_street / candidate_site only from the line that assigns them
# ----------------------------------------------------------------------------
def trace_cover(grid=DEMO_MAP, pillars=frozenset(), camera_range=2, show_pruned_branches=True,
                show_coverage_race=True, maximum_recorded_steps=30000):
    """Run the search and record every step. Returns (recorded_steps, tape_was_truncated, summary_info).

    show_pruned_branches  record prune steps and pricier/tied finished layouts
    show_coverage_race   record extra "scan" steps before each mount choice
    maximum_recorded_steps         stop recording after this many steps (safety valve)
    `tape_was_truncated` is True if the maximum_recorded_steps was hit.
    """
    pillars = set(pillars)
    building_squares = street_buildings(grid)
    street_squares = street_cells(grid)
    coverage_by_camera_site = coverage_from_cache(street_squares, building_squares, camera_range)

    cost_by_camera_site = {}
    for candidate_site in street_squares:
        cost_by_camera_site[candidate_site] = mount_cost(candidate_site, building_squares)

    streets_already_covered_by_pillars = cover_of(pillars, coverage_by_camera_site)
    cost_of_fixed_pillars = sum(cost_by_camera_site[candidate_site] for candidate_site in pillars)

    recorded_steps = []

    # Counters shared by record_step() and the nested search below.
    # `nonlocal` (inside search_layouts()) lets search_layouts() update them.
    search_branches_entered = 0
    complete_layouts_found = 0
    best_complete_layout_found_so_far = None
    best_complete_layout_cost_found_so_far = math.inf

    def record_step(label, why, responsible_function_name, highlighted_code_lines, call_stack, camera_sites_on_map, active_call_arrow=None, recursion_depth=None,
            highlighted_cell=None, step_tone=None, camera_count_limit_being_tried=None, ranked_candidate_cameras=None, first_blind_street=None, variable_values=None):
        """Append one step. Blind count and cost are computed from `camera_sites_on_map`.

        responsible_function_name/highlighted_code_lines/call_stack/active_call_arrow/recursion_depth freeze the call situation at this
        event (which function box glows, which highlighted_code_lines highlight, which
        arrow is active, recursion recursion_depth), so the GUI draws it all from
        the tape and Undo is just showing an earlier step.
        """
        snapshot_camera_sites = list(camera_sites_on_map)
        # Freeze the variables in scope at this line for the watch panel.
        # camera_range / pillar_camera_sites always exist in trace_cover();
        # the caller adds L/U/k/search locals only when already assigned.
        watch_values = {"camera_range": camera_range, "pillar_camera_sites": tuple(sorted(pillars))}
        if variable_values:
            watch_values.update(variable_values)
        streets_watched_by_snapshot = cover_of(snapshot_camera_sites, coverage_by_camera_site)
        blind_street_count = len(set(street_squares) - streets_watched_by_snapshot)
        total_snapshot_cost = sum(cost_by_camera_site[candidate_site] for candidate_site in snapshot_camera_sites)
        if best_complete_layout_cost_found_so_far == math.inf:
            best_complete_cost_to_record = None
        else:
            best_complete_cost_to_record = best_complete_layout_cost_found_so_far
        recorded_steps.append({
            "label": label,
            "why": why,
            "responsible_function_name": responsible_function_name,
            "highlighted_code_lines": highlighted_code_lines,
            "call_stack": call_stack,
            "active_call_arrow": active_call_arrow,
            "recursion_depth": recursion_depth,
            "camera_sites_on_map": snapshot_camera_sites,
            "highlighted_cell": highlighted_cell,
            "step_tone": step_tone,
            "search_branches_entered": search_branches_entered,
            "blind_street_count": blind_street_count,
            "camera_count_limit_being_tried": camera_count_limit_being_tried,
            "cost_of_cameras_on_map": total_snapshot_cost,
            "complete_layouts_found_so_far": complete_layouts_found,
            "best_complete_layout_cost_so_far": best_complete_cost_to_record,
            "ranked_candidate_cameras": ranked_candidate_cameras,
            "blind_street_being_covered": first_blind_street,
            "variable_values": watch_values,
        })

    # Step 0: the empty map (pillars, if any, are already bolted in).
    record_step(f"street map {len(grid)}x{len(grid[0])}: {len(street_squares)} streets, "
        f"{len(building_squares)} walls, range R={camera_range}",
        "Nothing mounted yet (pillars already bolted in). trace_cover starts, "
        "search_branches_entered += 1. Green = watched, red = still blind; W1 = $1 wall unit, P3 = $3 pole.",
        "trace_cover", [("trace_cover", 1), ("trace_cover", 8), ("trace_cover", 9)],
        ["trace_cover"], sorted(pillars))

    # Same bounds as find_min_cover(): the answer is between lower and upper.
    largest_street_count_one_camera_can_watch = max(len(watched) for watched in coverage_by_camera_site.values())
    initial_blind_street_count = len(set(street_squares) - streets_already_covered_by_pillars)
    lower_camera_count_bound = max(len(pillars),
                len(pillars) + street_lower_bound(initial_blind_street_count, largest_street_count_one_camera_can_watch))
    greedy_camera_layout = greedy_cover(street_squares, building_squares, coverage_by_camera_site, pillars)
    greedy_camera_count_upper_bound = max(len(greedy_camera_layout), lower_camera_count_bound)

    tape_was_truncated = False
    summary_info = {"minimum_camera_count": None, "cheapest_layout_camera_sites": None, "cheapest_layout_cost_dollars": None, "results_by_camera_count_limit": [],
            "total_search_branches": 0, "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound, "lower_camera_count_bound": lower_camera_count_bound,
            "pillar_camera_sites": sorted(pillars), "camera_range": camera_range}

    # Try k = lower, lower+1, ... exactly like find_min_cover() does.
    for total_camera_count_limit in range(lower_camera_count_bound, greedy_camera_count_upper_bound + 1):
        if len(recorded_steps) >= maximum_recorded_steps:
            tape_was_truncated = True
            break

        new_cameras_allowed_beyond_pillars = total_camera_count_limit - len(pillars)
        record_step(f"trying k={total_camera_count_limit} ({new_cameras_allowed_beyond_pillars} new + {len(pillars)} pillars)",
            f"Iterative deepening: prove k={total_camera_count_limit} impossible before trying larger. "
            f"Lower bound L={lower_camera_count_bound}, greedy upper U={greedy_camera_count_upper_bound}.",
            "trace_cover",
            [("trace_cover", 10), ("trace_cover", 11), ("trace_cover", 12)],
            ["trace_cover"], sorted(pillars),
            active_call_arrow=("trace_cover", "search_layouts", "[], base"), camera_count_limit_being_tried=total_camera_count_limit,
            variable_values={"lower_camera_count_bound": lower_camera_count_bound,
                             "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound,
                             "total_camera_count_limit": total_camera_count_limit,
                             "new_cameras_allowed_beyond_pillars": new_cameras_allowed_beyond_pillars})

        # Per-k results (reset for each k). search_layouts() updates them via nonlocal.
        cheapest_layout_for_this_count = None
        cheapest_cost_for_this_count = math.inf
        branches_for_this_count = 0

        def search_layouts(chosen_camera_sites, covered_streets_on_this_branch):
            """Same search as in find_min_cover(), but recording steps.

            Returns True only as a "stop, the step cap was hit" signal.
            """
            nonlocal search_branches_entered, complete_layouts_found
            nonlocal best_complete_layout_found_so_far, best_complete_layout_cost_found_so_far
            nonlocal cheapest_layout_for_this_count, cheapest_cost_for_this_count, branches_for_this_count

            if len(recorded_steps) >= maximum_recorded_steps:
                return True
            search_branches_entered += 1
            branches_for_this_count += 1

            blind_streets_on_this_branch = set(street_squares) - covered_streets_on_this_branch

            # Variables already assigned in this frame at this point. Each
            # record_step() below adds extras only from the line that assigns
            # them (camera_slots_left, max_new..., cost_spent..., first_blind_
            # street, candidate_site), so an unassigned variable stays absent
            # from variable_values and the GUI watch shows "—" for it.
            def frame_watch(**extra_values):
                watch_values = {
                    "lower_camera_count_bound": lower_camera_count_bound,
                    "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound,
                    "total_camera_count_limit": total_camera_count_limit,
                    "new_cameras_allowed_beyond_pillars": new_cameras_allowed_beyond_pillars,
                    "chosen_camera_sites": tuple(chosen_camera_sites),
                    "blind_streets_on_this_branch": tuple(sorted(blind_streets_on_this_branch)),
                    "cheapest_cost_for_this_count": cheapest_cost_for_this_count,
                    "branches_for_this_count": branches_for_this_count,
                }
                watch_values.update(extra_values)
                return watch_values

            # Finished layout: every street is watched.
            if not blind_streets_on_this_branch:
                complete_layouts_found += 1
                total_cost_of_this_layout = cost_of_fixed_pillars + sum(cost_by_camera_site[candidate_site] for candidate_site in chosen_camera_sites)
                complete_camera_layout = sorted(set(chosen_camera_sites) | pillars)
                if total_cost_of_this_layout < cheapest_cost_for_this_count:
                    # Cheapest finish for this k so far: compare with the
                    # best layout at the time and save it if it wins.
                    cheapest_cost_for_this_count = total_cost_of_this_layout
                    cheapest_layout_for_this_count = list(chosen_camera_sites)
                    if total_cost_of_this_layout < best_complete_layout_cost_found_so_far:
                        best_complete_layout_cost_found_so_far = total_cost_of_this_layout
                        best_complete_layout_found_so_far = complete_camera_layout
                    record_step(f"k={total_camera_count_limit}: layout covers all, cost ${total_cost_of_this_layout} (new best)",
                        "'no blind streets left' is true: every street is watched. "
                        f"Cost ${total_cost_of_this_layout} beats the previous best -- save it, go back, keep searching.",
                        "search_layouts", [("search_layouts", 1)], ["trace_cover", "search_layouts"], complete_camera_layout,
                        recursion_depth=len(chosen_camera_sites) + 1, step_tone="solution", camera_count_limit_being_tried=total_camera_count_limit,
                        variable_values=frame_watch())
                else:
                    # A valid layout, but tied or pricier than the best for
                    # this k. Record it (if wanted), but keep the best.
                    if show_pruned_branches:
                        if total_cost_of_this_layout == cheapest_cost_for_this_count:
                            verdict = "tied"
                            verdict_text = "ties the best, not cheaper"
                        else:
                            verdict = "pricier"
                            verdict_text = f"costlier than best ${cheapest_cost_for_this_count}"
                        record_step(f"k={total_camera_count_limit}: layout covers all, cost ${total_cost_of_this_layout} ({verdict})",
                            "'no blind streets left' is true: valid layout, "
                            f"cost ${total_cost_of_this_layout} — {verdict_text}. "
                            "Compared against the best layout at the time; best stays "
                            f"${cheapest_cost_for_this_count}. Not kept, unwind and keep searching.",
                            "search_layouts", [("search_layouts", 1)], ["trace_cover", "search_layouts"], complete_camera_layout,
                            recursion_depth=len(chosen_camera_sites) + 1, step_tone="valid", camera_count_limit_being_tried=total_camera_count_limit,
                            variable_values=frame_watch())
                return len(recorded_steps) >= maximum_recorded_steps

            camera_slots_left = new_cameras_allowed_beyond_pillars - len(chosen_camera_sites)
            if camera_slots_left <= 0:
                return False  # out of cameras, streets still blind

            # Prune 1 (coverage): cannot finish even with perfect cameras.
            sites_not_used_on_this_branch = [candidate_site for candidate_site in street_squares
                               if candidate_site not in chosen_camera_sites and candidate_site not in pillars]
            max_new_streets_one_camera_could_add = 0
            for candidate_site in sites_not_used_on_this_branch:
                new_streets_this_candidate_would_add = len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch)
                if new_streets_this_candidate_would_add > max_new_streets_one_camera_could_add:
                    max_new_streets_one_camera_could_add = new_streets_this_candidate_would_add
            if max_new_streets_one_camera_could_add <= 0 or len(blind_streets_on_this_branch) > camera_slots_left * max_new_streets_one_camera_could_add:
                if show_pruned_branches:
                    record_step(f"k={total_camera_count_limit}: prune -- {len(blind_streets_on_this_branch)} blind > {camera_slots_left} slots x max-new {max_new_streets_one_camera_could_add}",
                        "'cameras used == k' logic: even if every remaining camera adds "
                        "max-new streets, the blind streets cannot all be watched. Give up this branch.",
                        "search_layouts", [("search_layouts", 2), ("search_layouts", 3), ("search_layouts", 4)], ["trace_cover", "search_layouts"],
                        sorted(set(chosen_camera_sites) | pillars),
                        recursion_depth=len(chosen_camera_sites) + 1, step_tone="blocked", camera_count_limit_being_tried=total_camera_count_limit,
                        variable_values=frame_watch(camera_slots_left=camera_slots_left,
                            max_new_streets_one_camera_could_add=max_new_streets_one_camera_could_add))
                return False

            # Prune 2 (cost): cheapest possible finish cannot beat the best.
            cost_spent_so_far_on_this_branch = cost_of_fixed_pillars + sum(cost_by_camera_site[candidate_site] for candidate_site in chosen_camera_sites)
            if cost_spent_so_far_on_this_branch + camera_slots_left * WALL_CAMERA_COST > cheapest_cost_for_this_count:
                if show_pruned_branches:
                    record_step(f"k={total_camera_count_limit}: prune -- too expensive (${cost_spent_so_far_on_this_branch} + slots x $1 >= best ${cheapest_cost_for_this_count})",
                        "Cost bound: cheapest possible finish cannot beat the best layout "
                        "at this k. Skip this bay.",
                        "search_layouts", [("search_layouts", 5), ("search_layouts", 6), ("search_layouts", 7)], ["trace_cover", "search_layouts"],
                        sorted(set(chosen_camera_sites) | pillars),
                        recursion_depth=len(chosen_camera_sites) + 1, step_tone="blocked", camera_count_limit_being_tried=total_camera_count_limit,
                        variable_values=frame_watch(camera_slots_left=camera_slots_left,
                            max_new_streets_one_camera_could_add=max_new_streets_one_camera_could_add,
                            cost_spent_so_far_on_this_branch=cost_spent_so_far_on_this_branch))
                return False

            # Uncover-first: only cameras that can see the first blind
            # square are candidates, tried best-first.
            first_blind_street = sorted(blind_streets_on_this_branch)[0]
            candidate_cameras_that_can_watch_it = [candidate_site for candidate_site in sites_not_used_on_this_branch
                       if first_blind_street in coverage_by_camera_site[candidate_site]]

            def viewer_sort_key(candidate_site):
                new_streets = len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch)
                return (-new_streets, cost_by_camera_site[candidate_site], candidate_site[0], candidate_site[1])

            candidate_cameras_that_can_watch_it.sort(key=viewer_sort_key)

            # Optional "scan" step: show the coverage race (+N badges)
            # before any camera is mounted, so the audience can see the
            # candidates ranked. The loop below still tries them all.
            if show_coverage_race and candidate_cameras_that_can_watch_it:
                ranked_candidate_cameras = []
                for candidate_site in candidate_cameras_that_can_watch_it:
                    new_streets_this_candidate_would_add = len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch)
                    ranked_candidate_cameras.append((candidate_site, new_streets_this_candidate_would_add, cost_by_camera_site[candidate_site]))
                best_candidate_site, best_candidate_new_street_count, best_candidate_cost_dollars = ranked_candidate_cameras[0]
                top_four_candidates_text = ", ".join(
                    f"row {candidate_site[0] + 1} col {candidate_site[1] + 1} +{new_streets_this_candidate_would_add} (${candidate_cost_dollars})"
                    for candidate_site, new_streets_this_candidate_would_add, candidate_cost_dollars in ranked_candidate_cameras[:4])
                if len(ranked_candidate_cameras) > 4:
                    remaining_candidates_text = f" + {len(ranked_candidate_cameras) - 4} more"
                else:
                    remaining_candidates_text = ""
                record_step(f"scan {len(ranked_candidate_cameras)} viewers of blind row {first_blind_street[0] + 1} col {first_blind_street[1] + 1}: "
                    f"best row {best_candidate_site[0] + 1} col {best_candidate_site[1] + 1} (+{best_candidate_new_street_count} new, ${best_candidate_cost_dollars})",
                    f"First blind street is row {first_blind_street[0] + 1} col {first_blind_street[1] + 1}. "
                    f"Coverage race (new streets each viewer would add): {top_four_candidates_text}{remaining_candidates_text}. "
                    f"Best-first mounts row {best_candidate_site[0] + 1} col {best_candidate_site[1] + 1} first, but the loop "
                    f"still tries every viewer below.",
                    "viewer_sort_key",
                    [("search_layouts", 8), ("search_layouts", 9),
                     ("search_layouts", 13),
                     ("viewer_sort_key", 2), ("viewer_sort_key", 3),
                     ("viewer_sort_key", 4), ("viewer_sort_key", 5), ("viewer_sort_key", 6), ("viewer_sort_key", 7)],
                    ["trace_cover", "search_layouts", "viewer_sort_key"],
                    sorted(set(chosen_camera_sites) | pillars),
                    active_call_arrow=("search_layouts", "viewer_sort_key", "site"),
                    recursion_depth=len(chosen_camera_sites) + 1, highlighted_cell=None, step_tone=None,
                    camera_count_limit_being_tried=total_camera_count_limit, ranked_candidate_cameras=ranked_candidate_cameras, first_blind_street=first_blind_street,
                    variable_values=frame_watch(camera_slots_left=camera_slots_left,
                        max_new_streets_one_camera_could_add=max_new_streets_one_camera_could_add,
                        cost_spent_so_far_on_this_branch=cost_spent_so_far_on_this_branch,
                        first_blind_street=first_blind_street))
                if len(recorded_steps) >= maximum_recorded_steps:
                    return True

            # Mount each candidate in turn: mount, search deeper, unmount.
            for candidate_site in candidate_cameras_that_can_watch_it:
                chosen_camera_sites.append(candidate_site)
                complete_camera_layout = sorted(set(chosen_camera_sites) | pillars)
                if cost_by_camera_site[candidate_site] == WALL_CAMERA_COST:
                    camera_type_text = "wall $1"
                    mount_cost_lines_to_highlight = [("mount_cost", 8), ("mount_cost", 9)]
                else:
                    camera_type_text = "pole $3"
                    mount_cost_lines_to_highlight = [("mount_cost", 10)]
                record_step(f"mount {camera_type_text} at row {candidate_site[0] + 1} col {candidate_site[1] + 1}",
                    f"First blind street is row {first_blind_street[0] + 1} col {first_blind_street[1] + 1}. "
                    f"Site row {candidate_site[0] + 1} col {candidate_site[1] + 1} sees it ({camera_type_text}); mark its disc "
                    f"until walls/range, then cover with one fewer slot left.",
                    "search_layouts",
                    [("search_layouts", 14), ("search_layouts", 15), *mount_cost_lines_to_highlight],
                    ["trace_cover", "search_layouts"], complete_camera_layout,
                    active_call_arrow=("search_layouts", "search_layouts", "chosen+site"),
                    recursion_depth=len(chosen_camera_sites), highlighted_cell=candidate_site, step_tone="valid", camera_count_limit_being_tried=total_camera_count_limit,
                    variable_values=frame_watch(camera_slots_left=camera_slots_left,
                        max_new_streets_one_camera_could_add=max_new_streets_one_camera_could_add,
                        cost_spent_so_far_on_this_branch=cost_spent_so_far_on_this_branch,
                        first_blind_street=first_blind_street, candidate_site=candidate_site,
                        candidate_new_streets_added=len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch),
                        candidate_cost_dollars=cost_by_camera_site[candidate_site]))

                tape_limit_reached = search_layouts(chosen_camera_sites, covered_streets_on_this_branch | coverage_by_camera_site[candidate_site])

                chosen_camera_sites.pop()
                if len(recorded_steps) >= maximum_recorded_steps:
                    return True

                # Unmount step is always recorded, so Undo in the GUI has
                # something to show even when pruned branches are hidden.
                record_step(f"unmount row {candidate_site[0] + 1} col {candidate_site[1] + 1}; try next",
                    "Nothing below worked (or all of it explored), so unmount and "
                    "unmark the disc; the loop tries the next viewer.",
                    "search_layouts", [("search_layouts", 19)], ["trace_cover", "search_layouts"],
                    sorted(set(chosen_camera_sites) | pillars),
                    recursion_depth=len(chosen_camera_sites) + 1, highlighted_cell=candidate_site, step_tone="undo", camera_count_limit_being_tried=total_camera_count_limit,
                    variable_values=frame_watch(camera_slots_left=camera_slots_left,
                        max_new_streets_one_camera_could_add=max_new_streets_one_camera_could_add,
                        cost_spent_so_far_on_this_branch=cost_spent_so_far_on_this_branch,
                        first_blind_street=first_blind_street, candidate_site=candidate_site,
                        candidate_new_streets_added=len(coverage_by_camera_site[candidate_site] - covered_streets_on_this_branch),
                        candidate_cost_dollars=cost_by_camera_site[candidate_site]))

                if tape_limit_reached:
                    return True
            return False

        search_layouts([], set(streets_already_covered_by_pillars))
        summary_info["total_search_branches"] += branches_for_this_count
        found_layout_with_this_count = cheapest_layout_for_this_count is not None
        summary_info["results_by_camera_count_limit"].append((total_camera_count_limit, branches_for_this_count, found_layout_with_this_count))

        if found_layout_with_this_count:
            # Smallest feasible k found: its count is optimal, and
            # cheapest_cost_for_this_count is the cheapest price at that count.
            summary_info.update({"minimum_camera_count": total_camera_count_limit,
                         "cheapest_layout_camera_sites": sorted(set(cheapest_layout_for_this_count) | pillars),
                         "cheapest_layout_cost_dollars": cheapest_cost_for_this_count})
            record_step(f"k={total_camera_count_limit} feasible: cheapest within k costs ${cheapest_cost_for_this_count}",
                f"All smaller k exhausted, so k={total_camera_count_limit} is the minimum count; cheapest "
                f"mix at this k costs ${cheapest_cost_for_this_count}. Larger k cannot win on count.",
                "trace_cover", [("trace_cover", 10), ("trace_cover", 11), ("trace_cover", 12)], ["trace_cover"],
                sorted(set(cheapest_layout_for_this_count) | pillars), step_tone="solution", camera_count_limit_being_tried=total_camera_count_limit,
                variable_values={"lower_camera_count_bound": lower_camera_count_bound,
                                 "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound,
                                 "total_camera_count_limit": total_camera_count_limit,
                                 "new_cameras_allowed_beyond_pillars": new_cameras_allowed_beyond_pillars,
                                 "cheapest_cost_for_this_count": cheapest_cost_for_this_count,
                                 "branches_for_this_count": branches_for_this_count})
            break
        else:
            record_step(f"k={total_camera_count_limit} impossible ({branches_for_this_count} branches)",
                f"Every branch hit 'cameras used == k with blind left'. k={total_camera_count_limit} "
                f"proven impossible -- try k+1.",
                "trace_cover", [("trace_cover", 10), ("trace_cover", 11), ("trace_cover", 12)], ["trace_cover"],
                sorted(pillars), step_tone="blocked", camera_count_limit_being_tried=total_camera_count_limit,
                variable_values={"lower_camera_count_bound": lower_camera_count_bound,
                                 "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound,
                                 "total_camera_count_limit": total_camera_count_limit,
                                 "new_cameras_allowed_beyond_pillars": new_cameras_allowed_beyond_pillars,
                                 "cheapest_cost_for_this_count": cheapest_cost_for_this_count,
                                 "branches_for_this_count": branches_for_this_count})

    # Final step: the winning layout.
    if summary_info["minimum_camera_count"] is not None:
        record_step(f"all streets watched with {summary_info['minimum_camera_count']}: save best (cost ${summary_info['cheapest_layout_cost_dollars']})",
            "Optimal count proven (all smaller k exhausted) and cheapest mix saved. "
            "Install this layout.",
            "trace_cover", [("trace_cover", 10), ("trace_cover", 11), ("trace_cover", 12)], ["trace_cover"],
            summary_info["cheapest_layout_camera_sites"], step_tone="solution", camera_count_limit_being_tried=summary_info["minimum_camera_count"],
            variable_values={"lower_camera_count_bound": lower_camera_count_bound,
                             "greedy_camera_count_upper_bound": greedy_camera_count_upper_bound,
                             "total_camera_count_limit": summary_info["minimum_camera_count"],
                             "new_cameras_allowed_beyond_pillars": summary_info["minimum_camera_count"] - len(pillars)})

    if len(recorded_steps) >= maximum_recorded_steps:
        tape_was_truncated = True
    return recorded_steps, tape_was_truncated, summary_info


# ----------------------------------------------------------------------------
# Reading pillar input, and drawing the map as plain text for the terminal.
# ----------------------------------------------------------------------------
def parse_pillars(text, grid=DEMO_MAP):
    """Parse GUI text like '3:3, 1:2' (1-based) into {(2, 2), (0, 1)}. Rejects buildings."""
    text = (text or "").strip()
    if not text:
        return set()

    building_squares = street_buildings(grid)
    map_row_count = len(grid)
    map_column_count = len(grid[0])

    pillar_sites = set()
    for entry_text in text.split(","):
        entry_text = entry_text.strip()
        if not entry_text:
            continue
        if ":" not in entry_text:
            raise ValueError(f"bad pillar entry '{entry_text}', use row:col in 1..{map_row_count}")

        typed_row_number_text, typed_column_number_text = entry_text.split(":", 1)
        # People type 1..N; the code uses 0..N-1, so subtract 1.
        row_index = int(typed_row_number_text.strip()) - 1
        column_index = int(typed_column_number_text.strip()) - 1

        if not (0 <= row_index < map_row_count and 0 <= column_index < map_column_count):
            raise ValueError(f"pillar ({row_index + 1}:{column_index + 1}) outside 1..{map_row_count}")
        if (row_index, column_index) in building_squares:
            raise ValueError(f"pillar ({row_index + 1}:{column_index + 1}) sits inside a building")
        pillar_sites.add((row_index, column_index))
    return pillar_sites


# Old drafts used this longer name. Keep it as an alias so old imports work.
parse_street_pillars = parse_pillars


def render_street_map(street_map_rows=DEMO_MAP, camera_sites=(), fixed_pillar_sites=frozenset(), camera_range=2):
    """Terminal floor plan as text: '###' building, ' W1'/' P3'/'FIX' camera,
    ' * ' watched street, ' . ' blind street."""
    fixed_pillar_sites = set(fixed_pillar_sites)
    camera_site_list = list(camera_sites)
    camera_site_set = set(camera_site_list)
    building_squares = street_buildings(street_map_rows)
    street_squares = street_cells(street_map_rows)

    coverage_by_camera_site = coverage_from_cache(set(street_squares), building_squares, camera_range)
    streets_watched_by_cameras = cover_of(camera_site_list, coverage_by_camera_site)

    map_text_lines = []
    for row_index, row_text in enumerate(street_map_rows):
        text_for_squares_in_one_row = []
        for column_index, _character in enumerate(row_text):
            current_square = (row_index, column_index)
            if current_square in building_squares:
                text_for_squares_in_one_row.append("###")
            elif current_square in camera_site_set:
                if current_square in fixed_pillar_sites:
                    text_for_squares_in_one_row.append("FIX")
                elif mount_cost(current_square, building_squares) == WALL_CAMERA_COST:
                    text_for_squares_in_one_row.append(" W1")
                else:
                    text_for_squares_in_one_row.append(" P3")
            elif current_square in streets_watched_by_cameras:
                text_for_squares_in_one_row.append(" * ")
            else:
                text_for_squares_in_one_row.append(" . ")
        map_text_lines.append(" | ".join(text_for_squares_in_one_row))
    return "\n".join(map_text_lines)
