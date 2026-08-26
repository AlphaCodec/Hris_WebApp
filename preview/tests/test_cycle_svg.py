from django.test import SimpleTestCase

from preview.cycle_svg import CycleNode, render_cycle_svg


class RenderCycleSvgTests(SimpleTestCase):
    def test_renders_one_arrow_per_node(self):
        nodes = [CycleNode("A", "Alice"), CycleNode("B", "Bob"), CycleNode("C", "Cara")]
        svg = render_cycle_svg(nodes)
        # +1 for the arrowhead marker's own path definition in <defs>
        self.assertEqual(svg.count("<path d="), 3 + 1)  # A->B, B->C, C->A
        self.assertEqual(svg.count("<circle"), 3)

    def test_two_node_cycle_still_renders_distinct_arrows(self):
        nodes = [CycleNode("A", "Alice"), CycleNode("B", "Bob")]
        svg = render_cycle_svg(nodes)
        self.assertEqual(svg.count("<path d="), 2 + 1)  # A->B and B->A, bowed apart so they're visible

    def test_output_is_valid_looking_svg(self):
        svg = render_cycle_svg([CycleNode("A", "Alice"), CycleNode("B", "Bob")])
        self.assertTrue(svg.startswith("<svg"))
        self.assertTrue(svg.endswith("</svg>"))
