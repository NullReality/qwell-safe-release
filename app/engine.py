"""Safe Release engine: decide which group counts are safe to publish, and prove it.

Plain code, no AI. The same input always gives the same output.

Three steps:
1. Hide small groups. A group with fewer than `min_cell` people is hidden.
2. Hide partners. A hidden group can often be worked out by subtracting the visible
   groups from a published total. So we hide a few more groups until no total gives
   a hidden one away.
3. Prove it. An independent check replays the subtraction attack on the result.

Works on any table of counts by group that has total rows (for example "All areas"
or a full-year row). Python 3.9+, standard library only.
"""
from __future__ import annotations

import csv
import io
import itertools
import re

DEFAULT_CONFIG = {
    # Columns that name the group.
    "dims": ["period", "area", "segment"],
    # For each column, the label whose count is the sum of the other labels.
    "totals": {"period": "FY2026", "area": "All areas", "segment": "all_respondents"},
    "count": "n",
    "value": "value",
    # Smallest group that may be shown.
    "min_cell": 10,
}

SMALL = "hidden_small"
PROTECTIVE = "hidden_protective"
SHOWN = "shown"


# ----------------------------------------------------------------------------- reading

def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip().replace(",", "").rstrip("%")
    if not re.match(r"^-?\d+(\.\d+)?$", s):
        return None
    return float(s) if "." in s else int(s)


def parse_csv(text):
    """Rows from pasted CSV text. Counts and values become numbers, blanks become None."""
    rows = []
    for raw in csv.DictReader(io.StringIO(text.strip())):
        row = {(k or "").strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
        row["n"] = _num(row.get("n"))
        row["value"] = _num(row.get("value"))
        rows.append(row)
    return rows


def _cfg(config):
    c = dict(DEFAULT_CONFIG)
    c.update(config or {})
    return c


def _key(row, dims):
    return tuple(str(row.get(d) or "all") for d in dims)


# ----------------------------------------------------------------------------- the model

def _lines(cells, cfg):
    """Every total-and-parts group: (total_cell, [part_cells], description)."""
    dims, totals = cfg["dims"], cfg["totals"]
    out = []
    for i, d in enumerate(dims):
        total_label = totals.get(d)
        if not total_label:
            continue
        groups = {}
        for key in cells:
            rest = key[:i] + key[i + 1:]
            groups.setdefault(rest, []).append(key)
        for rest, keys in groups.items():
            total = [k for k in keys if k[i] == total_label]
            parts = sorted(k for k in keys if k[i] != total_label)
            # A total only sums its parts when at least two parts are published.
            if len(total) == 1 and len(parts) >= 2:
                out.append((total[0], parts, i))
    return out


def _attack(cells, hidden, cfg):
    """Replay subtraction. Returns every hidden cell a reader could work out, with the sum.

    Uses only numbers a reader can see, plus numbers already worked out on the way.
    """
    dims = cfg["dims"]
    known = {k: n for k, n in cells.items() if k not in hidden and n is not None}
    found = []
    lines = _lines(cells, cfg)
    changed = True
    while changed:
        changed = False
        # Every route that works from what is known at the start of this pass.
        learned = {}
        for total, parts, i in lines:
            unknown = [k for k in [total] + parts if k not in known]
            if len(unknown) != 1:
                continue
            target = unknown[0]
            if target == total:
                n = sum(known[p] for p in parts)
                sums = " + ".join(str(known[p]) for p in parts) + " = " + str(n)
                method = "adding up the parts of " + dims[i]
            else:
                others = [p for p in parts if p != target]
                n = known[total] - sum(known[p] for p in others)
                sums = " - ".join([str(known[total])] + [str(known[p]) for p in others]) + " = " + str(n)
                method = '"%s" minus the other %d %s groups' % (total[i], len(others), dims[i])
            learned[target] = n
            found.append({
                "target": dict(zip(dims, target)),
                "method": method,
                "arithmetic": sums,
                "recovered_n": n,
            })
        if learned:
            known.update(learned)
            changed = True
    return found


def _choose_partners(cells, hidden, cfg, max_extra=4, max_candidates=30):
    """Smallest set of extra cells to hide so that no hidden cell can be worked out."""
    if not _attack(cells, hidden, cfg):
        return set()
    dims, totals = cfg["dims"], cfg["totals"]
    total_labels = {i: totals.get(d) for i, d in enumerate(dims)}
    # Only cells in the same slices as a hidden cell can help, and never a total row.
    free = [i for i, d in enumerate(dims) if not _has_line(cells, cfg, i)]
    slices = {tuple(h[i] for i in free) for h in hidden}
    cand = [
        k for k, n in cells.items()
        if k not in hidden and n is not None
        and tuple(k[i] for i in free) in slices
        and not any(k[i] == total_labels[i] for i in range(len(dims)) if i not in free)
    ]
    cand.sort(key=lambda k: (cells[k], k))
    cand = cand[:max_candidates]
    for size in range(1, max_extra + 1):
        best = None
        for combo in itertools.combinations(cand, size):
            if _attack(cells, hidden | set(combo), cfg):
                continue
            cost = sum(cells[k] for k in combo)
            if best is None or cost < best[0]:
                best = (cost, combo)
        if best:
            return set(best[1])
    # Fallback: keep hiding the smallest visible part of any exposed line.
    extra = set()
    for _ in range(len(cells)):
        if not _attack(cells, hidden | extra, cfg):
            break
        for total, parts, _i in _lines(cells, cfg):
            members = [total] + parts
            unknown = [k for k in members if k in hidden or k in extra]
            if len(unknown) == 1:
                visible = [p for p in parts if p not in hidden and p not in extra]
                if visible:
                    extra.add(min(visible, key=lambda k: (cells[k], k)))
                    break
    return extra


def _has_line(cells, cfg, i):
    return any(line[2] == i for line in _lines(cells, cfg))


# ----------------------------------------------------------------------------- public API

def protect(rows, config=None, external=True):
    """Mark every row shown or hidden, and return proof that hidden counts stay hidden.

    rows: dicts with the group columns, a count (`n`) and a `value`. A count of None means
    the source already withheld it. external=False (leadership) only hides small groups.
    """
    cfg = _cfg(config)
    dims, cnt, val, min_cell = cfg["dims"], cfg["count"], cfg["value"], cfg["min_cell"]

    cells = {}
    for r in rows:
        k = _key(r, dims)
        n = _num(r.get(cnt))
        if k not in cells or cells[k] is None:
            cells[k] = n
    # Zero is shown, as in the pack's own reports: it describes nobody.
    small = {k for k, n in cells.items() if n is None or 0 < n < min_cell}
    # A reader never sees a small count, so the checks must not use it either.
    seen = {k: (None if k in small else n) for k, n in cells.items()}

    before = _attack(seen, small, cfg)
    partners = _choose_partners(seen, small, cfg) if external else set()
    hidden = small | partners
    after = _attack(seen, hidden, cfg) if external else []

    out = []
    for r in rows:
        k = _key(r, dims)
        row = dict(r)
        if k in small:
            row["status"] = SMALL
            row["status_reason"] = "Hidden: fewer than %d people in this group." % min_cell
        elif k in partners:
            row["status"] = PROTECTIVE
            row["status_reason"] = "Hidden to protect a nearby small group from being worked out."
        else:
            row["status"] = SHOWN
            row["status_reason"] = ""
        if row["status"] != SHOWN:
            row[cnt] = None
            row[val] = None
        out.append(row)

    shown = sum(1 for r in out if r["status"] == SHOWN)
    return {
        "rows": out,
        "proof": {
            "before": before,
            "after": after,
            "passes": not after,
            "cells_total": len(cells),
            "cells_hidden_small": len(small),
            "cells_hidden_protective": len(partners),
            "rows_total": len(out),
            "rows_shown": shown,
            "pct_rows_shown": round(100.0 * shown / len(out), 1) if out else 0.0,
        },
    }


def scorer_csv(rows):
    """The view as CSV for tools/score_disclosure.py. Hidden numbers are blank."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["period", "area", "segment", "measure", "n", "value"])
    for r in rows:
        hidden = r.get("status", SHOWN) != SHOWN
        n, v = r.get("n"), r.get("value")
        w.writerow([
            r.get("period", ""), r.get("area", ""), r.get("segment", ""), r.get("measure", ""),
            "" if hidden or n is None else n,
            "" if hidden or v is None else v,
        ])
    return buf.getvalue()


_DATE_PATTERNS = [
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:\s*(?:to|-)\s*\d{1,2})?(?:,?\s+\d{4})?",
    r"\bFY\s?\d{4}(?:-Q\d)?\b",
    r"\bQ[1-4]\b",
    r"\b20\d{2}\b",
]


def verify_numbers(text, allowed):
    """Check that every number in a written update is one the reader is allowed to see.

    Dates and period names are ignored. Returns {"ok": bool, "unknown": [numbers as text]}.
    """
    allowed_nums = [float(a) for a in (_num(x) for x in allowed) if a is not None]
    clean = text
    for p in _DATE_PATTERNS:
        clean = re.sub(p, " ", clean, flags=re.IGNORECASE)
    unknown = []
    for m in re.finditer(r"(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?)", clean):
        raw = m.group(1).rstrip(",")
        x = float(raw.replace(",", ""))
        if not any(abs(x - a) < 0.051 for a in allowed_nums):
            unknown.append(raw)
    return {"ok": not unknown, "unknown": unknown}


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "data/impact/dashboard/survey_aggregates.csv"
    result = protect(parse_csv(open(path, encoding="utf-8").read()))
    p = result["proof"]
    print("Before the check, a reader could work out:")
    for a in p["before"]:
        print("  %s  ->  %s  (%s)" % (a["target"], a["arithmetic"], a["method"]))
    print("Hidden as small: %d groups. Hidden as partners: %d groups." % (
        p["cells_hidden_small"], p["cells_hidden_protective"]))
    print("After the check, a reader could work out: %s" % (p["after"] or "nothing"))
    print("Rows still shown: %d of %d (%.1f%%)" % (p["rows_shown"], p["rows_total"], p["pct_rows_shown"]))
    if len(sys.argv) > 2:
        open(sys.argv[2], "w", encoding="utf-8").write(scorer_csv(result["rows"]))
        print("Wrote", sys.argv[2])
