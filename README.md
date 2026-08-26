# HRIS Import Preview

A small Django app that lets Client Success upload an HRIS CSV export and see
a preview — row counts, validation errors, root employees, managers with
direct-report counts, and reporting-cycle members — **before** anything is
written to a database. No persistence layer is included, per the brief.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`, upload `sample_hris.csv` (included in this
repo), and it will show the parsed preview.

## Tests

```bash
python manage.py test preview -v 2
```

23 tests, split into:

- `preview/tests/test_parsing.py` — CSV decoding (BOM, whitespace,
  quoted fields), header validation, and the identity/duplicate rules.
- `preview/tests/test_hierarchy.py` — manager resolution (all five cases
  from the brief) and cycle detection (2-node, 3-node, a node that
  merely reports *into* a cycle, and a cycle coexisting with an
  unrelated chain).

`parsing.py` and `hierarchy.py` have zero Django imports, so these tests
run in milliseconds without a test client or database — they call the
functions directly with plain Python objects.

## How it's structured

```
config/            Django project (settings, urls)
preview/
 - parsing.py        CSV decoding + row normalization + identity validation
 - hierarchy.py       manager resolution, roots, manager counts, cycle detection
 - forms.py            upload form (file-type/size checks)
 - views.py             one view: orchestrates parsing -> hierarchy -> template context
 - templates/preview/  upload.html, result.html
 - tests/
```

`views.py` is intentionally thin — it wires the two pure modules
together and shapes their output for the template. All the actual
logic (and all the interesting edge cases) live in `parsing.py` and
`hierarchy.py`, which is what's under test.

## Assumptions

- **"Both supplied: both must identify the same employee"** — read
  literally: if `manager_id` and `manager_email` resolve to two
  different existing employees, that's an error, even though each one
  individually is valid. If either one *doesn't* resolve to any
  employee, that's also an error (missing manager), reported before the
  conflict check.
- **Row numbers** shown to the user are 1-based including the header
  row (row 1 = header, row 2 = first data row), matching what someone
  sees if they open the CSV in a spreadsheet.
- **Duplicate identity rows are entirely excluded** from hierarchy
  analysis, per the brief — including as a *manager* target. If row 5
  duplicates row 9's employee_id, and some other row lists row 5's
  `employee_id` as its manager, that manager reference is treated as
  unresolvable ("not found"), not resolved to a random duplicate row.
- **"Employees that participate in a reporting cycle"** is read as
  strict cycle *membership*: only employees whose manager chain loops
  back to themselves. Someone who reports into a cycle without being
  part of the loop is not flagged — see the cycle detection note below.
- File uploads are capped at 25 MB as a sanity check (an accidental
  wrong-file upload), not a real production limit.
- No authentication, storage, or JS framework, per "do not spend time
  on" in the brief.

## Known limitations / what I'd do next with more time

- The whole file is read into memory. Fine at the stated 100k-employee
  scale (a few MB of CSV), but a true streaming parser would be needed
  well beyond that — and would need a different approach to duplicate
  detection, which currently requires seeing every row first.
- Error messages are plain strings, not structured/localizable.
- No pagination on the results tables — a 100k-row *file* would produce
  a 100k-row *error/manager table* if e.g. every row had a duplicate
  email; the summary counts stay cheap, but the detail tables would
  need pagination or a "show first N, download the rest as CSV" pattern
  before this could actually be used against a 100k-row file with lots
  of numbers.
- No CSV export of the preview — Client Success can't currently forward
  a list of just the broken rows to the client's HR admin without
  screenshotting the table.

## Complexity (target: ~100,000 employees)

Let *n* = number of rows/employees.

- **Parsing** (`parse_csv`): a single pass over the file with Python's
  `csv` module. **O(n) time, O(n) space** (the whole parsed file is
  held as a list of small dataclasses; roughly comparable to the raw
  file size in memory).
- **Identity validation** (`validate_identities`): two dict-based
  counting passes (employee_id counts, email counts) plus one pass to
  classify each row. **O(n) time, O(n) space.**
- **Manager resolution** (`build_hierarchy`): builds two O(n) lookup
  dicts (`by_id`, `by_email`), then resolves each row's manager with
  O(1) dict lookups. **O(n) time, O(n) space.**
- **Cycle detection** (`_find_cycle_members`): every employee has *at
  most one* outgoing edge (their manager), so the reporting structure
  is a "functional graph," not a general graph. The algorithm walks
  each unvisited node's manager-chain once, marking nodes
  `in-progress` → `done`; a node is only ever pushed onto a walk path
  once across the *whole* function (once `done`, later walks stop as
  soon as they hit it). That gives **O(n) time, O(n) space** — no
  repeated re-walking of shared suffixes, and no O(n²) behavior even
  when many employees share the same long chain up to the root.

Overall the app is **O(n) time and O(n) space** end-to-end, which comfortably
handles 100k rows in memory in a single request/response cycle. The main
production concern at that scale isn't the algorithms — it's holding a
100k-row upload entirely in one Django worker's memory and doing all the work
synchronously in one request; a background job (e.g. Celery) with progress
polling would be the next step for very large files or slow connections.

## Time spent

Approximately 30 minutes on the implementation (parsing, hierarchy logic,
views/templates, and the test suite), separate from  the
recorded walkthrough.

## AI tools used

Built with Claude (Anthropic) as a coding assistant — used for scaffolding
the Django project structure and iterating on the CSV/hierarchy logic. All
code was reviewed, tested against the supplied `sample_hris.csv` (hand-traced
independently to confirm the expected roots/managers/cycle before trusting
the code's output).