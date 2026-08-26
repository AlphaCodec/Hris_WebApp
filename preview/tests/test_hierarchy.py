from django.test import SimpleTestCase

from preview.hierarchy import build_hierarchy
from preview.parsing import RawRow


def row(employee_id, name="", email="", manager_id="", manager_email="", department="", row_number=2):
    email = email or f"{employee_id.lower()}@x.com"
    return RawRow(
        row_number=row_number,
        employee_id=employee_id,
        employee_name=name or employee_id,
        email=email,
        manager_id=manager_id,
        manager_email=manager_email,
        department=department,
    )


class ManagerResolutionTests(SimpleTestCase):
    def test_both_blank_is_root(self):
        rows = [row("A")]
        result = build_hierarchy(rows)
        self.assertEqual(result.roots, ["A"])
        self.assertEqual(result.manager_errors, [])

    def test_resolve_by_manager_id_only(self):
        rows = [row("A"), row("B", manager_id="A")]
        result = build_hierarchy(rows)
        self.assertEqual(result.edges["B"], "A")
        self.assertEqual(result.manager_counts["A"], 1)

    def test_resolve_by_manager_email_only(self):
        # manager_email arrives already lowercased by parsing.py, so
        # this test supplies it pre-normalized rather than re-testing
        # lowercasing (that's covered in test_parsing.py).
        rows = [row("A", email="a@x.com"), row("B", manager_email="a@x.com")]
        result = build_hierarchy(rows)
        self.assertEqual(result.edges["B"], "A")

    def test_both_manager_fields_agreeing_resolves(self):
        rows = [row("A", email="a@x.com"), row("B", manager_id="A", manager_email="a@x.com")]
        result = build_hierarchy(rows)
        self.assertEqual(result.edges["B"], "A")

    def test_conflicting_manager_references_is_an_error(self):
        rows = [
            row("A", email="a@x.com"),
            row("C", email="c@x.com"),
            row("B", manager_id="A", manager_email="c@x.com"),
        ]
        result = build_hierarchy(rows)
        self.assertNotIn("B", result.edges)
        self.assertEqual(len(result.manager_errors), 1)
        self.assertIn("different employees", result.manager_errors[0].message)

    def test_unresolvable_manager_id_is_an_error(self):
        rows = [row("B", manager_id="GHOST")]
        result = build_hierarchy(rows)
        self.assertNotIn("B", result.edges)
        self.assertEqual(len(result.manager_errors), 1)

    def test_self_management_is_an_error(self):
        rows = [row("A", manager_id="A")]
        result = build_hierarchy(rows)
        self.assertNotIn("A", result.edges)
        self.assertIn("own manager", result.manager_errors[0].message)

    def test_employee_with_manager_error_is_not_a_root(self):
        rows = [row("B", manager_id="GHOST")]
        result = build_hierarchy(rows)
        self.assertNotIn("B", result.roots)

    def test_manager_direct_report_counts(self):
        rows = [row("A"), row("B", manager_id="A"), row("C", manager_id="A"), row("D", manager_id="B")]
        result = build_hierarchy(rows)
        self.assertEqual(result.manager_counts["A"], 2)
        self.assertEqual(result.manager_counts["B"], 1)


class CycleDetectionTests(SimpleTestCase):
    def test_no_cycle_in_a_simple_chain(self):
        rows = [row("A"), row("B", manager_id="A"), row("C", manager_id="B")]
        result = build_hierarchy(rows)
        self.assertEqual(result.cyclic_employee_ids, set())

    def test_three_node_cycle_is_detected(self):
        rows = [
            row("A", manager_id="B"),
            row("B", manager_id="C"),
            row("C", manager_id="A"),
        ]
        result = build_hierarchy(rows)
        self.assertEqual(result.cyclic_employee_ids, {"A", "B", "C"})

    def test_two_node_cycle_is_detected(self):
        rows = [row("A", manager_id="B"), row("B", manager_id="A")]
        result = build_hierarchy(rows)
        self.assertEqual(result.cyclic_employee_ids, {"A", "B"})

    def test_employee_reporting_into_a_cycle_is_not_marked_cyclic(self):
        # D -> A -> B -> A (A/B cycle; D merely reports into it)
        rows = [
            row("A", manager_id="B"),
            row("B", manager_id="A"),
            row("D", manager_id="A"),
        ]
        result = build_hierarchy(rows)
        self.assertEqual(result.cyclic_employee_ids, {"A", "B"})
        self.assertNotIn("D", result.cyclic_employee_ids)

    def test_disjoint_cycle_and_chain_both_handled(self):
        rows = [
            row("A", manager_id="B"),
            row("B", manager_id="A"),
            row("X"),  # root
            row("Y", manager_id="X"),
        ]
        result = build_hierarchy(rows)
        self.assertEqual(result.cyclic_employee_ids, {"A", "B"})
        self.assertEqual(result.roots, ["X"])
