"""
Renders a detected reporting cycle as a small loop diagram: nodes on a
circle, connected by arrows in the order the manager chain actually
loops. Given the assignment's core novelty is cycle detection, a
picture of the loop communicates the finding far better than a bare
list of names ever could.

Pure Python/string-building, no template engine involved, so it's
trivial to unit test independently of Django's rendering pipeline.
Colors reference CSS custom properties (`var(--brick)` etc.) rather
than hard-coded hex values, since this SVG is always inlined directly
into the page — never served as a standalone .svg file — and inherits
the page's design tokens that way.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class CycleNode:
    employee_id: str
    name: str


def render_cycle_svg(members: list[CycleNode]) -> str:
    n = len(members)
    size = 240
    cx = cy = size / 2
    radius = 78 if n > 2 else 62
    node_r = 15

    positions = []
    for i in range(n):
        angle = -math.pi / 2 + (2 * math.pi * i / n)  # first node at 12 o'clock, clockwise
        positions.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))

    parts = [
        f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
        'class="cycle-svg" role="img" aria-label="Reporting cycle diagram">',
        '<defs><marker id="cycle-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="var(--brick)" /></marker></defs>',
    ]

    # Arrows: one from each node to the next, wrapping back to the first —
    # this is literally the manager chain that loops on itself.
    for i in range(n):
        x1, y1 = positions[i]
        x2, y2 = positions[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1
        ux, uy = dx / dist, dy / dist
        start_x, start_y = x1 + ux * (node_r + 3), y1 + uy * (node_r + 3)
        end_x, end_y = x2 - ux * (node_r + 9), y2 - uy * (node_r + 9)
        mx, my = (start_x + end_x) / 2, (start_y + end_y) / 2
        perp_x, perp_y = -uy, ux
        bend = 16 if n > 2 else 26  # a 2-node loop needs a visible bow, else it's just a line back and forth
        ctrl_x, ctrl_y = mx + perp_x * bend, my + perp_y * bend
        parts.append(
            f'<path d="M{start_x:.1f},{start_y:.1f} Q{ctrl_x:.1f},{ctrl_y:.1f} '
            f'{end_x:.1f},{end_y:.1f}" fill="none" stroke="var(--brick)" '
            f'stroke-width="1.5" marker-end="url(#cycle-arrow)" />'
        )

    for i, (x, y) in enumerate(positions):
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{node_r}" fill="var(--paper-raised)" '
            f'stroke="var(--brick)" stroke-width="2" />'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'class="cycle-node-label">{i + 1}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)
