"""
Manager resolution and reporting-hierarchy analysis.

Takes the *identity-valid* rows from parsing.py and figures out who
reports to whom, who's a root, how many direct reports each manager
has, and which employees sit inside a reporting cycle.

Every employee has AT MOST one outgoing "reports to" edge (their
manager). That makes the whole reporting structure a "functional
graph" (in-degree unbounded, out-degree <= 1), which is what makes
O(n) cycle detection possible below.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .parsing import RawRow


@dataclass
class ManagerError:
    row_number: int
    employee_id: str
    message: str


@dataclass
class HierarchyResult:
    # employee_id -> manager_id, only for employees with a resolved, valid manager
    edges: dict[str, str] = field(default_factory=dict)
    roots: list[str] = field(default_factory=list)  # employee_ids with no manager
    manager_counts: Counter = field(default_factory=Counter)  # manager_id -> direct report count
    manager_errors: list[ManagerError] = field(default_factory=list)
    cyclic_employee_ids: set[str] = field(default_factory=set)
    cycles: list[list[str]] = field(default_factory=list)  # each cycle, members in loop order


def _resolve_manager(
    row: RawRow, by_id: dict[str, RawRow], by_email: dict[str, RawRow]
) -> tuple[str | None, str | None]:
    """Resolve a row's manager reference.

    Returns (manager_employee_id, error_message). Exactly one of the two
    is set on error paths; both are None when the employee is a root
    (no manager fields supplied at all) and there's no error either.
    """
    has_id = bool(row.manager_id)
    has_email = bool(row.manager_email)

    if not has_id and not has_email:
        return None, None  # root

    manager_by_id = by_id.get(row.manager_id) if has_id else None
    manager_by_email = by_email.get(row.manager_email) if has_email else None

    if has_id and not manager_by_id:
        return None, f"manager_id '{row.manager_id}' does not match any employee"
    if has_email and not manager_by_email:
        return None, f"manager_email '{row.manager_email}' does not match any employee"

    if has_id and has_email:
        if manager_by_id.employee_id != manager_by_email.employee_id:
            return None, (
                f"manager_id '{row.manager_id}' and manager_email '{row.manager_email}' "
                "identify different employees"
            )
        manager = manager_by_id
    else:
        manager = manager_by_id or manager_by_email

    if manager.employee_id == row.employee_id:
        return None, "employee cannot be their own manager"

    return manager.employee_id, None


def build_hierarchy(accepted_rows: list[RawRow]) -> HierarchyResult:
    by_id = {r.employee_id: r for r in accepted_rows}
    by_email = {r.email: r for r in accepted_rows}

    result = HierarchyResult()

    for row in accepted_rows:
        manager_id, error = _resolve_manager(row, by_id, by_email)

        if error:
            result.manager_errors.append(
                ManagerError(row_number=row.row_number, employee_id=row.employee_id, message=error)
            )
            continue

        if manager_id is None:
            result.roots.append(row.employee_id)
        else:
            result.edges[row.employee_id] = manager_id
            result.manager_counts[manager_id] += 1

    result.cyclic_employee_ids, result.cycles = _find_cycles(result.edges)
    return result


def _find_cycles(edges: dict[str, str]) -> tuple[set[str], list[list[str]]]:
    """Return employee_ids that are members of a reporting cycle.

    `edges` maps employee_id -> manager_id, with out-degree at most 1
    per node, so this is cycle detection in a functional graph.

    Algorithm: iterative-deepening walk with 3-colour marking
    (unvisited / in-progress / done), same idea as cycle detection in a
    linked-list-of-pointers. For each unvisited node we walk the chain
    of managers, recording the path. If we reach a node that is
    "in-progress" *in the current walk*, everything from that node
    onward in the current path is a cycle. If we reach a node that is
    already "done" (settled by an earlier walk) or fall off the edge of
    the graph (a root, or someone whose manager errored out), the whole
    path is acyclic and gets marked "done".

    This intentionally marks ONLY the cycle's own members as cyclic —
    someone who reports *into* a cycle without being part of the loop
    is downstream of it, not a member of it, per the spec.

    Returns (all cyclic employee_ids as a flat set, list of cycles —
    each cycle given as its members in loop order, e.g. [A, B, C] means
    A reports to B, B reports to C, C reports to A). The ordered form
    is what lets the UI actually draw the loop instead of just listing
    names.

    Complexity: each node is pushed onto a walk path and settled to
    "done" exactly once across the whole function, so this is O(n) time
    and O(n) space, where n = number of employees with a resolved
    manager edge.
    """
    UNVISITED, IN_PROGRESS, DONE = 0, 1, 2
    state: dict[str, int] = {}
    cyclic: set[str] = set()
    cycles: list[list[str]] = []

    for start in edges:
        if state.get(start, UNVISITED) != UNVISITED:
            continue

        path: list[str] = []
        position: dict[str, int] = {}
        node = start

        while node in edges and state.get(node, UNVISITED) == UNVISITED:
            state[node] = IN_PROGRESS
            position[node] = len(path)
            path.append(node)
            node = edges[node]

        if node in position and state.get(node) == IN_PROGRESS:
            # `node` closes a loop back to an earlier point in *this* walk.
            loop = path[position[node]:]
            cyclic.update(loop)
            cycles.append(loop)

        for n in path:
            state[n] = DONE

    return cyclic, cycles
