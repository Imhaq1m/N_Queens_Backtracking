"""Core backtracking solver for N-Queens.

Theory engine for Section 3:
  N x N board -> N queens (one per row).
  No two queens share a column or diagonal.
  `fixed` = pre-placed queens that cannot move (Completion variant).

Complexity (Section 2):
  Time  : brute force O(N^N) -> backtracking O(N!) worst-case (pruned in practice).
  Space : O(N) for col/diag sets + board list + recursion depth N.
  Problem: plain decision in P (solution exists for all N except 2,3);
           enumeration is exponential; Completion with `fixed` is NP-complete.

Algorithm (Section 3):
  Row-by-row DFS with 3-set prune (cols, diag1=r-c, diag2=r+c) + undo.
"""

import time


KNOWN_COUNTS = {1: 1, 2: 0, 3: 0, 4: 2, 5: 10, 6: 4, 7: 40, 8: 92, 9: 352, 10: 724}


class NQueensSolver:
    def __init__(self, n, fixed=None):
        if n < 1:
            raise ValueError("N must be >= 1")
        self.n = n
        # fixed: {row: col} -- pre-placed queens (Completion variant)
        self.fixed = {}
        if fixed:
            items = fixed.items() if isinstance(fixed, dict) else fixed
            for r, c in items:
                if not (0 <= r < n and 0 <= c < n):
                    raise ValueError(f"fixed queen ({r},{c}) out of board")
                if r in self.fixed and self.fixed[r] != c:
                    raise ValueError(f"two fixed queens in row {r}")
                self.fixed[r] = c
        self.nodes = 0
        self.solutions = []

    def _fixed_conflict(self):
        """Check pre-placed queens attack each other. If so: 0 solutions."""
        cols, d1, d2 = set(), set(), set()
        for r, c in self.fixed.items():
            if c in cols or (r - c) in d1 or (r + c) in d2:
                return True
            cols.add(c)
            d1.add(r - c)
            d2.add(r + c)
        return False

    def solve_all(self, limit=None):
        """Find all placements. Returns (solutions, nodes, seconds)."""
        self.nodes = 0
        self.solutions = []
        if self._fixed_conflict():
            return [], 0, 0.0
        cols, d1, d2 = set(), set(), set()
        board = [-1] * self.n
        # seed fixed queens into constraint sets
        for r, c in self.fixed.items():
            cols.add(c)
            d1.add(r - c)
            d2.add(r + c)
            board[r] = c

        t0 = time.perf_counter()

        def backtrack(row):
            self.nodes += 1
            if limit is not None and len(self.solutions) >= limit:
                return True  # stop signal
            if row == self.n:
                self.solutions.append(board.copy())
                return False
            if row in self.fixed:
                # fixed row: only one column to try, already in sets
                return backtrack(row + 1)
            for col in range(self.n):
                if col in cols or (row - col) in d1 or (row + col) in d2:
                    continue  # prune: would be attacked
                # place
                board[row] = col
                cols.add(col)
                d1.add(row - col)
                d2.add(row + col)
                stop = backtrack(row + 1)
                # undo (backtrack)
                board[row] = -1
                cols.remove(col)
                d1.remove(row - col)
                d2.remove(row + col)
                if stop:
                    return True
            return False

        backtrack(0)
        dt = time.perf_counter() - t0
        return self.solutions, self.nodes, dt

    def trace(self):
        """Yield step events for the visualizer: ('place'|'remove'|'solution', ...).

        Re-runs the same DFS but yields events so visual.py stays decoupled
        from the counting logic in solve_all().
        """
        n = self.n
        if self._fixed_conflict():
            yield ("dead", None, None)
            return
        cols, d1, d2 = set(), set(), set()
        board = [-1] * n
        for r, c in self.fixed.items():
            cols.add(c)
            d1.add(r - c)
            d2.add(r + c)
            board[r] = c

        def backtrack(row):
            if row == n:
                yield ("solution", row, board.copy())
                return
            if row in self.fixed:
                yield ("place", row, self.fixed[row])
                yield from backtrack(row + 1)
                return
            for col in range(n):
                if col in cols or (row - col) in d1 or (row + col) in d2:
                    continue
                board[row] = col
                cols.add(col)
                d1.add(row - col)
                d2.add(row + col)
                yield ("place", row, col)
                yield from backtrack(row + 1)
                board[row] = -1
                cols.remove(col)
                d1.remove(row - col)
                d2.remove(row + col)
                yield ("remove", row, col)

        yield from backtrack(0)


def format_board(board, n=None):
    """Return ASCII board string. board[row] = col or -1 for empty."""
    n = n or len(board)
    lines = []
    for r in range(n):
        row = []
        for c in range(n):
            row.append("Q" if board[r] == c else ".")
        lines.append(" ".join(row))
    return "\n".join(lines)
