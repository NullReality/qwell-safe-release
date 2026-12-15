"""Read an unfamiliar table and propose how the Safe Release engine should treat it.

Two jobs, kept apart on purpose:
- Claude (optional) reads the column names and the group labels and proposes which columns
  name groups, which column is the count, and which groups describe a sensitive trait.
  Claude never sees a count or a value.
- Plain code finds the total rows by arithmetic, and a person confirms the proposal before
  the engine runs.

Without an API key the same proposal comes from simple rules. Python 3.9+, standard library.
"""
from __future__ import annotations

import csv
import io
import json
import re

import engine

SKIP = {"released", "reason", "status", "note", "notes", "unit", "data_status",
        "suppressed_fields", "as_of", "period_start", "period_end"}
MEASURE_NAMES = {"measure", "metric", "indicator", "metric_key"}
COUNT_NAMES = ["n", "count", "respondents", "responses", "people", "members", "total"]
VALUE_NAMES = ["value", "pct", "percent", "rate", "mean", "score"]
SENSITIVE_WORDS = ["housing", "unhoused", "insecure", "trans", "nonbinary", "hiv", "disab",
                   "immigra", "undocument", "income", "health", "race", "ethnic", "age",
                   "orientation", "gender", "zip"]
MAX_LABELS = 40


# ----------------------------------------------------------------------------- reading

def _table(text):
    reader = csv.DictReader(io.StringIO(text.strip()))
    cols = [c.strip() for c in (reader.fieldnames or []) if c]
    rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k} for r in reader]
    return cols, rows


def _num(s):
    return engine._num(s)


def _profile(cols, rows):
    out = []
    for c in cols:
        vals = [r.get(c, "") for r in rows]
        filled = [v for v in vals if v != ""]
        nums = [v for v in filled if _num(v) is not None]
        numeric = bool(filled) and len(nums) >= 0.9 * len(filled)
        labels = sorted(set(filled))
        out.append({
            "name": c,
            "kind": "number" if numeric else "text",
            "whole_numbers": numeric and all(isinstance(_num(v), int) for v in nums),
            "distinct": len(labels),
            "labels": [] if numeric else labels[:MAX_LABELS],
        })
    return out


def _one_to_one(rows, a, b):
    """True when column a adds nothing beyond column b (each b value has one a value)."""
    seen = {}
    for r in rows:
        if seen.setdefault(r.get(b, ""), r.get(a, "")) != r.get(a, ""):
            return False
    return True


# ----------------------------------------------------------------------------- rules

def _rules(cols, rows, prof):
    by = {p["name"]: p for p in prof}
    measure = next((c for c in cols if c.lower() in MEASURE_NAMES), None)
    numbers = [c for c in cols if by[c]["kind"] == "number"]
    count = next((c for name in COUNT_NAMES for c in numbers if c.lower() == name), None)
    if count is None:
        count = next((c for c in numbers if by[c]["whole_numbers"]), None)
    value = next((c for name in VALUE_NAMES for c in numbers if c.lower() == name and c != count), None)

    dims = []
    texts = [c for c in cols if by[c]["kind"] == "text" and c != measure and c.lower() not in SKIP]
    texts.sort(key=lambda c: c.lower().endswith("_id"))  # names before ids
    for c in texts:
        if not 2 <= by[c]["distinct"] <= 60:
            continue
        if any(_one_to_one(rows, c, d) for d in dims + ([measure] if measure else [])):
            continue
        dims.append(c)
    dims.sort(key=cols.index)

    sensitive = _sensitive_by_words(dims, by)
    return {"dims": dims, "count": count, "value": value, "measure": measure,
            "sensitive": sensitive, "min_cell": 10 if sensitive else 5}


def _word_hit(text):
    """The first sensitive word that starts a word in the text. "age" must be a whole word."""
    words = re.split(r"[^a-z]+", text.lower())
    for w in SENSITIVE_WORDS:
        if any(x == w if len(w) <= 4 else x.startswith(w) for x in words):
            return w
    return None


def _sensitive_by_words(dims, by):
    found = []
    for d in dims:
        hit = _word_hit(d)
        if hit:
            found.append({"column": d, "label": None,
                          "why": 'The column name contains "%s".' % hit})
            continue
        for label in by[d]["labels"]:
            hit = _word_hit(label)
            if hit:
                found.append({"column": d, "label": label,
                              "why": 'The group name contains "%s".' % hit})
    return found


# ----------------------------------------------------------------------------- totals, by arithmetic

def _cells(rows, dims, count):
    cells = {}
    for r in rows:
        k = tuple(r.get(d, "") or "all" for d in dims)
        n = _num(r.get(count, "")) if count else None
        if k not in cells or cells[k] is None:
            cells[k] = n
    return cells


def find_totals(rows, dims, count):
    """For each group column, the label whose count equals the sum of the other labels."""
    cells = _cells(rows, dims, count)
    totals, checked = {}, {}
    for i, d in enumerate(dims):
        labels = sorted({k[i] for k in cells})
        if len(labels) < 3:
            checked[d] = "No total row: fewer than three groups."
            continue
        slices = {}
        for k, n in cells.items():
            slices.setdefault(k[:i] + k[i + 1:], {})[k[i]] = n
        best = None
        for label in labels:
            ok = bad = 0
            for group in slices.values():
                if label not in group or any(v is None for v in group.values()):
                    continue
                parts = sum(v for lab, v in group.items() if lab != label)
                if group[label] == parts:
                    ok += 1
                else:
                    bad += 1
            if ok and not bad and (best is None or ok > best[1]):
                best = (label, ok)
        if best:
            totals[d] = best[0]
            checked[d] = '"%s" equals the sum of the other %d groups in all %d complete sets.' % (
                best[0], len(labels) - 1, best[1])
        else:
            checked[d] = "No total row found by adding up."
    return totals, checked


# ----------------------------------------------------------------------------- Claude

SYSTEM = (
    "You help a nonprofit decide how to publish a table of group counts safely. "
    "You are given column names and, for text columns, the group labels. You are never given "
    "counts or values. Reply with one JSON object and nothing else."
)


def _prompt(prof):
    lines = ["Columns:"]
    for p in prof:
        if p["kind"] == "number":
            lines.append("- %s: numbers (%s)" % (
                p["name"], "whole numbers" if p["whole_numbers"] else "decimals"))
        else:
            lines.append("- %s: text, %d labels: %s" % (
                p["name"], p["distinct"], json.dumps(p["labels"])))
    lines.append("")
    lines.append(
        "Return JSON with these keys:\n"
        '"dims": the columns that name the group a row counts (for example period, area, '
        "segment). Leave out columns that only repeat another column, notes, units and status flags.\n"
        '"count": the column holding how many people or responses are in the group.\n'
        '"value": the column holding the result for the group (a percent or a mean), or null.\n'
        '"measure": the column naming which question or metric the row reports, or null.\n'
        '"sensitive": a list of {"column", "label", "why"} for every group that describes a trait '
        "a person could be harmed by if a small group were exposed (housing, health, identity, "
        'income, immigration, a small place). "label" is null when the whole column is sensitive. '
        '"why" is one plain sentence.\n'
        '"min_cell": the smallest group size safe to show: 10 if anything is sensitive, else 5.'
    )
    return "\n".join(lines)


def _from_claude(reply, cols, fallback):
    m = re.search(r"\{.*\}", reply, re.S)
    data = json.loads(m.group(0))
    dims = [c for c in data.get("dims", []) if c in cols]
    count = data.get("count") if data.get("count") in cols else fallback["count"]
    if not dims or not count:
        raise ValueError("Claude's reply named no usable columns")
    sensitive = [
        {"column": s.get("column"), "label": s.get("label"), "why": str(s.get("why", ""))[:200]}
        for s in data.get("sensitive", []) if isinstance(s, dict) and s.get("column") in cols
    ]
    try:
        min_cell = max(5, min(50, int(data.get("min_cell", fallback["min_cell"]))))
    except (TypeError, ValueError):
        min_cell = fallback["min_cell"]
    return {
        "dims": dims, "count": count,
        "value": data.get("value") if data.get("value") in cols else None,
        "measure": data.get("measure") if data.get("measure") in cols else None,
        "sensitive": sensitive, "min_cell": min_cell,
    }


# ----------------------------------------------------------------------------- public API

def propose(text, ask=None):
    """A proposed mapping for a pasted table. `ask(system, user) -> reply text` calls Claude."""
    cols, rows = _table(text)
    prof = _profile(cols, rows)
    mapping = _rules(cols, rows, prof)
    source, notes, sent = "rules", [], ""
    if ask:
        sent = _prompt(prof)
        try:
            mapping = _from_claude(ask(SYSTEM, sent), cols, mapping)
            source = "claude"
        except Exception as e:  # any failure falls back to the rules
            notes.append("Claude's proposal could not be used (%s), so rules were used." % type(e).__name__)
            sent = ""
    if not mapping["count"]:
        notes.append("No count column found. Pick one before running.")
    totals, checked = find_totals(rows, mapping["dims"], mapping["count"])
    if not totals:
        notes.append("This table has no total rows, so there is nothing to subtract from.")
    mapping.update({
        "source": source, "columns": cols, "totals": totals, "totals_checked": checked,
        "sent_to_claude": sent, "notes": notes, "rows": len(rows),
    })
    return mapping


def run(text, mapping):
    """Run the engine with a mapping a person has confirmed."""
    cols, raw = _table(text)
    dims = [d for d in mapping.get("dims", []) if d in cols]
    count, value, measure = mapping.get("count"), mapping.get("value"), mapping.get("measure")
    rows = []
    for r in raw:
        row = {d: r.get(d, "") for d in dims}
        if measure in cols:
            row[measure] = r.get(measure, "")
        row["n"] = _num(r.get(count, "")) if count in cols else None
        row["value"] = _num(r.get(value, "")) if value in cols else None
        rows.append(row)
    config = {
        "dims": dims,
        "totals": {d: t for d, t in (mapping.get("totals") or {}).items() if d in dims and t},
        "count": "n", "value": "value",
        "min_cell": int(mapping.get("min_cell") or 10),
    }
    result = engine.protect(rows, config)

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    head = dims + ([measure] if measure in cols else []) + [count] + ([value] if value in cols else [])
    w.writerow(head)
    for row in result["rows"]:
        w.writerow([row.get(d, "") for d in dims]
                   + ([row.get(measure, "")] if measure in cols else [])
                   + ["" if row["n"] is None else row["n"]]
                   + (["" if row["value"] is None else row["value"]] if value in cols else []))
    result.update({"dims": dims, "count": count, "value": value if value in cols else None,
                   "measure": measure if measure in cols else None, "safe_csv": buf.getvalue()})
    return result


if __name__ == "__main__":
    import sys
    text = open(sys.argv[1], encoding="utf-8").read()
    m = propose(text)
    print(json.dumps({k: v for k, v in m.items() if k != "columns"}, indent=2))
    p = run(text, m)["proof"]
    print("before:", len(p["before"]), "routes. after:", len(p["after"]), "routes.",
          "hidden small:", p["cells_hidden_small"], "partners:", p["cells_hidden_protective"],
          "shown: %s%%" % p["pct_rows_shown"])
