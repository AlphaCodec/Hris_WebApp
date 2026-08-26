"""
CSV parsing and identity validation for HRIS imports.

This module has no Django dependency on purpose: it takes a file-like
object (bytes) and returns plain dataclasses. That keeps it fast to unit
test and reusable outside a request/response cycle (e.g. a management
command or a background job) later on.

Design notes
------------
- We read the whole file into memory. For an HRIS export "approaching
  100,000 employees" (per the brief) that's a few MB of CSV, which is
  fine to hold in memory; the alternative (streaming row-by-row) would
  only pay off well past that scale, and it would complicate duplicate
  detection because "is this email a duplicate?" is fundamentally not
  knowable at row N without having seen the other rows.
- Parsing (structural) and identity validation (semantic) are kept as
  two separate passes/functions. Parsing failures (bad encoding, missing
  headers) are distinct from validation failures (duplicate id/email),
  and the caller may want to react to them differently.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

REQUIRED_HEADERS = {
    "employee_id",
    "employee_name",
    "email",
    "manager_id",
    "manager_email",
    "department",
}


class CSVFormatError(Exception):
    """Raised when the upload is not usable as an HRIS export at all.

    This is reserved for structural problems that mean we cannot even
    start row-by-row validation: wrong/missing headers, an encoding we
    can't decode, or a completely empty file. It is caught by the view
    and turned into a user-facing error message instead of a 500.
    """


@dataclass
class RawRow:
    """A single CSV row after normalization, before identity validation."""

    row_number: int  # 1-based, counting the header as row 1 (matches what a user sees in a spreadsheet)
    employee_id: str
    employee_name: str
    email: str
    manager_id: str
    manager_email: str
    department: str


@dataclass
class RowError:
    row_number: int
    employee_id: str
    message: str


@dataclass
class ParseResult:
    total_rows: int
    valid_rows: list[RawRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


def _decode(raw_bytes: bytes) -> str:
    """Decode an upload as UTF-8, tolerating a byte-order mark."""
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVFormatError(
            "The file is not valid UTF-8 text. Please export/save the CSV as UTF-8."
        ) from exc


def _norm(value: str | None) -> str:
    return (value or "").strip()


def parse_csv(raw_bytes: bytes) -> ParseResult:
    """Parse raw upload bytes into normalized rows.

    Raises CSVFormatError for problems that make the file unusable as a
    whole (bad encoding, missing required headers). Per-row problems
    (missing employee_id, duplicate email, ...) are NOT raised here —
    see `validate_identities`; a single bad row should not sink the
    whole import.
    """
    if not raw_bytes:
        raise CSVFormatError("The uploaded file is empty.")

    text = _decode(raw_bytes)

    try:
        reader = csv.DictReader(io.StringIO(text))
    except csv.Error as exc:
        raise CSVFormatError(f"Could not parse the file as CSV: {exc}") from exc

    fieldnames = reader.fieldnames
    if not fieldnames:
        raise CSVFormatError("The file has no header row.")

    header_set = {h.strip() for h in fieldnames if h is not None}
    missing = REQUIRED_HEADERS - header_set
    if missing:
        raise CSVFormatError(
            "The file is missing required column(s): " + ", ".join(sorted(missing))
        )

    valid_rows: list[RawRow] = []
    total = 0
    try:
        for i, raw in enumerate(reader, start=2):  # row 1 is the header
            total += 1
            valid_rows.append(
                RawRow(
                    row_number=i,
                    employee_id=_norm(raw.get("employee_id")),
                    employee_name=_norm(raw.get("employee_name")),
                    email=_norm(raw.get("email")).lower(),
                    manager_id=_norm(raw.get("manager_id")),
                    manager_email=_norm(raw.get("manager_email")).lower(),
                    department=_norm(raw.get("department")),
                )
            )
    except csv.Error as exc:
        # A malformed row (e.g. an unterminated quote) surfaces here.
        raise CSVFormatError(f"Could not parse the file as CSV: {exc}") from exc

    return ParseResult(total_rows=total, valid_rows=valid_rows, errors=[])


def validate_identities(rows: list[RawRow]) -> tuple[list[RawRow], list[RowError]]:
    """Split rows into (accepted, rejected) based on identity rules.

    Rules (from the brief):
      - employee_id and email are both required.
      - each must be unique after normalization.
      - a row sharing a duplicated id OR a duplicated email is invalid,
        for *every* row that shares it (not just the 2nd, 3rd, ... one).
    """
    id_counts: dict[str, int] = {}
    email_counts: dict[str, int] = {}

    for r in rows:
        if r.employee_id:
            id_counts[r.employee_id] = id_counts.get(r.employee_id, 0) + 1
        if r.email:
            email_counts[r.email] = email_counts.get(r.email, 0) + 1

    accepted: list[RawRow] = []
    errors: list[RowError] = []

    for r in rows:
        problems: list[str] = []
        if not r.employee_id:
            problems.append("employee_id is required")
        if not r.email:
            problems.append("email is required")
        if r.employee_id and id_counts[r.employee_id] > 1:
            problems.append(f"employee_id '{r.employee_id}' is used by more than one row")
        if r.email and email_counts[r.email] > 1:
            problems.append(f"email '{r.email}' is used by more than one row")

        if problems:
            errors.append(
                RowError(
                    row_number=r.row_number,
                    employee_id=r.employee_id,
                    message="; ".join(problems),
                )
            )
        else:
            accepted.append(r)

    return accepted, errors
