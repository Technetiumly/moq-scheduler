import csv
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "testbed" / "results"


def read_csv(name):
    with (RESULTS / name).open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    return reader.fieldnames or [], rows


def metric_values(rows, profile, mode, field):
    return [
        float(r[field])
        for r in rows
        if r.get("profile") == profile
        and r.get("mode") == mode
        and r.get(field) not in ("", None)
    ]


def metric_mean(rows, profile, mode, field):
    values = metric_values(rows, profile, mode, field)
    if not values:
        raise AssertionError(f"no values for profile={profile!r} mode={mode!r} field={field!r}")
    return mean(values)


def reduction(fifo_value, keyframe_value):
    return 1.0 - keyframe_value / fifo_value


def mode_mean(rows, mode, field):
    values = [
        float(r[field])
        for r in rows
        if r.get("mode") == mode and r.get(field) not in ("", None)
    ]
    if not values:
        raise AssertionError(f"no values for mode={mode!r} field={field!r}")
    return mean(values)


def psnr_row(rows, tag, group):
    for row in rows:
        if row.get("tag") == tag and row.get("group") == group:
            return row
    raise AssertionError(f"missing PSNR row tag={tag!r} group={group!r}")
