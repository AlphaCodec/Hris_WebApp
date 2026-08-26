from django.shortcuts import render

from .forms import UploadForm
from .hierarchy import build_hierarchy
from .parsing import CSVFormatError, parse_csv, validate_identities


def upload(request):
    """GET: show the upload form. POST: parse + analyze, render the preview.

    Deliberately does not write anything to a database. Everything here
    lives only for the duration of this one request/response.
    """
    if request.method != "POST":
        return render(request, "preview/upload.html", {"form": UploadForm()})

    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, "preview/upload.html", {"form": form})

    raw_bytes = form.cleaned_data["csv_file"].read()

    try:
        parsed = parse_csv(raw_bytes)
    except CSVFormatError as exc:
        # Malformed upload -> a clear message, not a stack trace.
        form.add_error("csv_file", str(exc))
        return render(request, "preview/upload.html", {"form": form})

    accepted_rows, identity_errors = validate_identities(parsed.valid_rows)
    hierarchy = build_hierarchy(accepted_rows)

    accepted_by_id = {r.employee_id: r for r in accepted_rows}

    all_errors = sorted(
        [
            {"row_number": e.row_number, "employee_id": e.employee_id, "message": e.message}
            for e in identity_errors
        ]
        + [
            {"row_number": e.row_number, "employee_id": e.employee_id, "message": e.message}
            for e in hierarchy.manager_errors
        ],
        key=lambda e: e["row_number"],
    )

    managers = [
        {
            "employee_id": manager_id,
            "name": accepted_by_id[manager_id].employee_name if manager_id in accepted_by_id else manager_id,
            "direct_reports": count,
        }
        for manager_id, count in hierarchy.manager_counts.most_common()
    ]

    roots = [
        {"employee_id": eid, "name": accepted_by_id[eid].employee_name}
        for eid in sorted(hierarchy.roots)
    ]

    cyclic_employees = [
        {"employee_id": eid, "name": accepted_by_id[eid].employee_name}
        for eid in sorted(hierarchy.cyclic_employee_ids)
    ]

    context = {
        "form": UploadForm(),
        "result": {
            "total_rows": parsed.total_rows,
            "accepted_count": len(accepted_rows),
            "errors": all_errors,
            "roots": roots,
            "managers": managers,
            "cyclic_employees": cyclic_employees,
        },
        "filename": form.cleaned_data["csv_file"].name,
    }
    return render(request, "preview/result.html", context)
