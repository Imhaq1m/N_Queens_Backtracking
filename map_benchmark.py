"""Larger-map CCTV benchmark used for the slides (map-growth table).

Run it with:  python3 map_benchmark.py

What it does
------------
Starts from the fixed 6x6 DEMO_MAP, keeps the same 7 buildings in the
same positions, and pads the map with extra street squares on the
right and at the bottom to make 7x7, 8x8 and 9x9 maps. Camera range
stays at R=2 and there are no pillars. For each size it runs
find_min_cover() several times and reports the minimum camera count,
the cheapest cost at that count, the search-call (branch) count, and
the median runtime.

The 9x9 map is attempted once with a timeout (35 seconds by default):
every completed size is a median of --repeats runs (5 by default),
while a timed-out size is reported with dashes, exactly as on the
slide. Runtimes depend on the machine; the counts and costs do not.

Options: --sizes 6 7 8 9 | --repeats 5 | --timeout 35
"""

import argparse
import signal
import statistics
import time

from cctv_scenario import DEMO_MAP, find_min_cover


class _SearchTimeout(Exception):
    """Raised when one benchmark run exceeds its time limit."""


def _alarm_handler(signum, frame):
    raise _SearchTimeout


def padded_map(size):
    """DEMO_MAP padded with '.' streets on the right and bottom to size x size."""
    rows = [row + "." * (size - len(row)) for row in DEMO_MAP]
    while len(rows) < size:
        rows.append("." * size)
    return tuple(rows)


def run_once(grid, timeout_seconds):
    """Run find_min_cover once at R=2. Returns (result, seconds) or (None, seconds) on timeout."""
    signal.signal(signal.SIGALRM, _alarm_handler)
    signal.setitimer(signal.ITIMER_REAL, timeout_seconds)
    start = time.perf_counter()
    try:
        result = find_min_cover(grid=grid, camera_range=2)
        return result, time.perf_counter() - start
    except _SearchTimeout:
        return None, time.perf_counter() - start
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def benchmark(sizes=(6, 7, 8, 9), repeats=5, timeout_seconds=35):
    """Benchmark each padded size; returns a list of row dicts for the table."""
    rows = []
    for size in sizes:
        grid = padded_map(size)
        streets = sum(row.count(".") for row in grid)
        times = []
        result = None
        for _attempt in range(repeats):
            attempt_result, seconds = run_once(grid, timeout_seconds)
            if attempt_result is None:  # timed out: no measured optimum for this size
                result = None
                times = []
                break
            result = attempt_result
            times.append(seconds)
        if result is None:
            rows.append({"size": size, "streets": streets, "k": None, "cost": None,
                         "branches": None, "median_seconds": None})
            print(f"{size}x{size}  streets={streets}  no result within {timeout_seconds}s")
        else:
            median_seconds = statistics.median(times)
            rows.append({"size": size, "streets": streets,
                         "k": result["minimum_camera_count"],
                         "cost": result["cheapest_layout_cost_dollars"],
                         "branches": result["total_search_branches"],
                         "median_seconds": median_seconds})
            print(f"{size}x{size}  streets={streets}  k={rows[-1]['k']}  "
                  f"cost=${rows[-1]['cost']}  branches={rows[-1]['branches']}  "
                  f"median={median_seconds:.4f}s over {len(times)} run(s)")
    return rows


def markdown(rows, repeats=5, timeout_seconds=35):
    """Turn benchmark rows into the markdown table used on the slide."""
    lines = ["| Map | Streets | Min. cameras | Min. cost | Search calls | Runtime |",
             "|-----|---------|--------------|-----------|--------------|---------|"]
    for row in rows:
        if row["k"] is None:
            lines.append(f"| {row['size']} x {row['size']} | {row['streets']} | — | — | — | {timeout_seconds} s limit |")
        else:
            seconds = row["median_seconds"]
            runtime = f"{seconds * 1000:.1f} ms" if seconds < 1 else f"{seconds:.2f} s"
            lines.append(f"| {row['size']} x {row['size']} | {row['streets']} | {row['k']} | "
                         f"${row['cost']} | {row['branches']:,} | {runtime} |")
    lines.append(f"Median of {repeats} completed runs per size; a size that times out is reported once.")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Padded-map CCTV benchmark (slide map-growth table).")
    parser.add_argument("--sizes", type=int, nargs="+", default=[6, 7, 8, 9])
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=35)
    args = parser.parse_args()
    print(markdown(benchmark(args.sizes, args.repeats, args.timeout), args.repeats, args.timeout))
