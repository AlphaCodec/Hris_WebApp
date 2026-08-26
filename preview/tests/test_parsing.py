from django.test import SimpleTestCase

from preview.parsing import CSVFormatError, parse_csv, validate_identities

HEADER = "employee_id,employee_name,email,manager_id,manager_email,department\n"


class ParseCsvTests(SimpleTestCase):
    def test_bom_and_whitespace_are_handled(self):
        # A BOM at the start (as some Excel exports add) plus stray
        # whitespace around values should not affect parsing.
        csv_bytes = (
            "\ufeff" + HEADER +
            " DIV-1, Jane Doe , JANE@Example.com , , ,Eng \n"
        ).encode("utf-8")
        result = parse_csv(csv_bytes)
        self.assertEqual(result.total_rows, 1)
        row = result.valid_rows[0]
        self.assertEqual(row.employee_id, "DIV-1")  # id is trimmed but case preserved
        self.assertEqual(row.email, "jane@example.com")  # email lowercased + trimmed
        self.assertEqual(row.department, "Eng")

    def test_quoted_commas_in_name_are_respected(self):
        csv_bytes = (
            HEADER + 'DIV-2,"Doe, Jane",jane@example.com,,,Eng\n'
        ).encode("utf-8")
        result = parse_csv(csv_bytes)
        self.assertEqual(result.valid_rows[0].employee_name, "Doe, Jane")

    def test_missing_required_header_raises(self):
        csv_bytes = "employee_id,email\nDIV-1,jane@example.com\n".encode("utf-8")
        with self.assertRaises(CSVFormatError):
            parse_csv(csv_bytes)

    def test_empty_file_raises(self):
        with self.assertRaises(CSVFormatError):
            parse_csv(b"")

    def test_row_numbers_start_after_header(self):
        csv_bytes = (HEADER + "DIV-1,A,a@x.com,,,Eng\nDIV-2,B,b@x.com,,,Eng\n").encode()
        result = parse_csv(csv_bytes)
        self.assertEqual([r.row_number for r in result.valid_rows], [2, 3])


class ValidateIdentitiesTests(SimpleTestCase):
    def test_duplicate_employee_id_invalidates_both_rows(self):
        csv_bytes = (
            HEADER +
            "DIV-1,A,a@x.com,,,Eng\n"
            "DIV-1,B,b@x.com,,,Eng\n"
        ).encode()
        parsed = parse_csv(csv_bytes)
        accepted, errors = validate_identities(parsed.valid_rows)
        self.assertEqual(len(accepted), 0)
        self.assertEqual(len(errors), 2)
        self.assertIn("DIV-1", errors[0].message)

    def test_duplicate_email_invalidates_both_rows(self):
        csv_bytes = (
            HEADER +
            "DIV-1,A,same@x.com,,,Eng\n"
            "DIV-2,B,SAME@x.com,,,Eng\n"  # duplicate after lowercasing
        ).encode()
        parsed = parse_csv(csv_bytes)
        accepted, errors = validate_identities(parsed.valid_rows)
        self.assertEqual(len(accepted), 0)
        self.assertEqual(len(errors), 2)

    def test_missing_required_field_is_invalid(self):
        csv_bytes = (HEADER + ",A,a@x.com,,,Eng\n").encode()  # no employee_id
        parsed = parse_csv(csv_bytes)
        accepted, errors = validate_identities(parsed.valid_rows)
        self.assertEqual(len(accepted), 0)
        self.assertIn("employee_id is required", errors[0].message)

    def test_unique_rows_are_accepted(self):
        csv_bytes = (
            HEADER + "DIV-1,A,a@x.com,,,Eng\nDIV-2,B,b@x.com,,,Eng\n"
        ).encode()
        parsed = parse_csv(csv_bytes)
        accepted, errors = validate_identities(parsed.valid_rows)
        self.assertEqual(len(accepted), 2)
        self.assertEqual(errors, [])
