"""N-Queens solver (the theory part of the project).

What this file does
-------------------
Finds every way to put N queens on an N x N board so that no two queens
attack each other. Think of the board as N rows, each row gets exactly
one queen.

Rows and columns in this file are numbered from 0 (0, 1, 2, ...).
That is normal for Python code. The screens show 1, 2, 3, ... to people.

How it works (backtracking, in short)
-------------------------------------
1. Fill the board one row at a time, top to bottom.
2. In the current row, try each column from left to right.
3. Skip a column that is attacked by a queen already on the board.
4. Put a queen in a safe column, then solve the next row (recursion:
   the function calls itself).
5. When we come back from the deeper row, take the queen away again
   and try the next column. That "undo" step is backtracking.

Complexity (for the report)
---------------------------
Time: worst case O(N!). Brute force would check all N^N placements.
Space: O(N) - one board list plus three small sets, recursion depth N.
The plain question "does a solution exist?" is easy (every N except
2 and 3 has one). Counting/placing with pre-fixed queens ("Completion")
is NP-complete - that is why this project counts all solutions instead
of using a simple formula.
"""

import time


# Correct number of solutions for small boards. Used only as a safety
# check: if the solver ever disagrees with this table, something broke.
KNOWN_COUNTS = {
    1: 1, 2: 0, 3: 0, 4: 2, 5: 10,
    6: 4, 7: 40, 8: 92, 9: 352, 10: 724,
}


class NQueensSolver:
    """Solve one N-Queens problem. `fixed` = queens that must stay put."""

    def __init__(self, board_size, fixed=None):
        # Board size must make sense.
        if board_size < 1:
            raise ValueError("N must be >= 1")

        self.board_size = board_size

        # `fixed` stores pre-placed queens as {row: column}.
        # Example: fixed={0: 1} means one queen already sits at row 0, column 1.
        # The caller may pass a dict {row: column} or a list of (row, column) pairs.
        self.fixed_queens_by_row = {}
        if fixed:
            if isinstance(fixed, dict):
                fixed_queen_pairs = fixed.items()
            else:
                fixed_queen_pairs = fixed
            for row_index, column_index in fixed_queen_pairs:
                # Queen must be inside the board.
                if not (0 <= row_index < board_size and 0 <= column_index < board_size):
                    raise ValueError(f"fixed queen ({row_index},{column_index}) out of board")
                # Two fixed queens in the same row make no sense.
                if row_index in self.fixed_queens_by_row and self.fixed_queens_by_row[row_index] != column_index:
                    raise ValueError(f"two fixed queens in row {row_index}")
                self.fixed_queens_by_row[row_index] = column_index

        self.search_node_count = 0        # counts how many times backtrack() is called
        self.solutions = []   # every finished board found so far

    def _fixed_conflict(self):
        """True if two fixed queens already attack each other.

        If the fixed queens clash, there cannot be any solution,
        so the search does not even start.
        """
        used_columns = set()
        used_down_diagonals = set()   # row - column stays equal on a \ diagonal
        used_up_diagonals = set()     # row + column stays equal on a / diagonal

        for row, column in self.fixed_queens_by_row.items():
            if (column in used_columns
                    or (row - column) in used_down_diagonals
                    or (row + column) in used_up_diagonals):
                return True
            used_columns.add(column)
            used_down_diagonals.add(row - column)
            used_up_diagonals.add(row + column)
        return False

    def solve_all(self, solution_limit=None):
        """Find all placements. Returns (solutions, nodes, seconds_spent).

        `solution_limit` (optional) stops early once that many solutions are found.
        Demo code uses solution_limit=1 when it only needs one example board.
        """
        self.search_node_count = 0
        self.solutions = []

        # Fixed queens attacking each other -> zero solutions, done.
        if self._fixed_conflict():
            return [], 0, 0.0

        # The three sets always say which columns/diagonals are blocked.
        # board[row] = column of the queen in that row, or -1 if row is empty.
        occupied_columns = set()
        occupied_down_diagonal_keys = set()
        occupied_up_diagonal_keys = set()
        board = [-1] * self.board_size

        # Put the fixed queens down first, so their rows/columns/diagonals
        # are already blocked when the search starts.
        for row, column in self.fixed_queens_by_row.items():
            occupied_columns.add(column)
            occupied_down_diagonal_keys.add(row - column)
            occupied_up_diagonal_keys.add(row + column)
            board[row] = column

        start_time = time.perf_counter()

        def backtrack(row):
            """Try to fill rows from `row` downwards.

            Returns True only as a "stop now" signal (solution_limit reached).
            Returns False normally, so the caller keeps searching.
            """
            self.search_node_count += 1

            # Early stop requested by the caller (see `solution_limit` above).
            if solution_limit is not None and len(self.solutions) >= solution_limit:
                return True

            # All rows filled -> this board is one complete solution.
            if row == self.board_size:
                self.solutions.append(board.copy())
                return False

            # This row already has a fixed queen: nothing to choose,
            # just move on to the next row. (The sets already block it.)
            if row in self.fixed_queens_by_row:
                return backtrack(row + 1)

            # Try every column in this row, left to right.
            for column in range(self.board_size):
                # Skip attacked squares: same column or same diagonal.
                if (column in occupied_columns
                        or (row - column) in occupied_down_diagonal_keys
                        or (row + column) in occupied_up_diagonal_keys):
                    continue

                # 1) Place a queen here.
                board[row] = column
                occupied_columns.add(column)
                occupied_down_diagonal_keys.add(row - column)
                occupied_up_diagonal_keys.add(row + column)

                # 2) Solve the next row (the function calls itself).
                limit_reached = backtrack(row + 1)

                # 3) Undo: take the queen away, unblock its lines.
                #    Now the next column starts from a clean state.
                board[row] = -1
                occupied_columns.remove(column)
                occupied_down_diagonal_keys.remove(row - column)
                occupied_up_diagonal_keys.remove(row + column)

                # 4) Deeper search said "stop" -> pass that signal up.
                if limit_reached:
                    return True
            return False

        backtrack(0)
        seconds_spent = time.perf_counter() - start_time
        return self.solutions, self.search_node_count, seconds_spent

    def trace(self):
        """Yield step-by-step events for the visualizer (visual_gui.py).

        This runs the same search as solve_all(), but instead of only
        counting solutions it hands out events one at a time:
            ("place", row, column)    queen put down
            ("remove", row, column)   queen taken away (backtrack)
            ("solution", row, board)  a complete board was found
            ("dead", None, None)      fixed queens clash; no search at all

        `yield` pauses the function and sends one event to the caller.
        `yield from` passes through every event of a deeper call.
        """
        board_size = self.board_size

        # Fixed queens clash -> one "dead" event and nothing else.
        if self._fixed_conflict():
            yield ("dead", None, None)
            return

        occupied_columns = set()
        occupied_down_diagonal_keys = set()
        occupied_up_diagonal_keys = set()
        board = [-1] * board_size

        for row, column in self.fixed_queens_by_row.items():
            occupied_columns.add(column)
            occupied_down_diagonal_keys.add(row - column)
            occupied_up_diagonal_keys.add(row + column)
            board[row] = column

        def backtrack(row):
            # Past the last row: report the finished board.
            if row == board_size:
                yield ("solution", row, board.copy())
                return

            # Fixed row: the queen is already there. Just go deeper.
            if row in self.fixed_queens_by_row:
                yield ("place", row, self.fixed_queens_by_row[row])
                yield from backtrack(row + 1)
                return

            for column in range(board_size):
                # Attacked square: skip it without an event.
                if (column in occupied_columns
                        or (row - column) in occupied_down_diagonal_keys
                        or (row + column) in occupied_up_diagonal_keys):
                    continue

                # Place, search deeper, then undo - same rhythm as solve_all().
                board[row] = column
                occupied_columns.add(column)
                occupied_down_diagonal_keys.add(row - column)
                occupied_up_diagonal_keys.add(row + column)
                yield ("place", row, column)
                yield from backtrack(row + 1)
                board[row] = -1
                occupied_columns.remove(column)
                occupied_down_diagonal_keys.remove(row - column)
                occupied_up_diagonal_keys.remove(row + column)
                yield ("remove", row, column)

        yield from backtrack(0)


def format_board(board, board_size=None):
    """Turn a board into text, e.g. 'Q . . .' board_text_lines. board[row_index] = column_index or -1."""
    if board_size is None:
        board_size = len(board)

    board_text_lines = []
    for row_index in range(board_size):
        symbols_for_one_row = []
        for column_index in range(board_size):
            if board[row_index] == column_index:
                symbols_for_one_row.append("Q")
            else:
                symbols_for_one_row.append(".")
        board_text_lines.append(" ".join(symbols_for_one_row))
    return "\board_size".join(board_text_lines)
