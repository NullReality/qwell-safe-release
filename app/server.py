#!/usr/bin/env python3
"""Safe Release: one set of numbers, several audiences, and a check before any number leaves QWELL.

    python3 mock-api/server.py     # terminal 1, the mock API on 8787
    python3 app/server.py          # terminal 2, this page on http://127.0.0.1:8000

Standard library only. Every figure is fictional. Nothing here talks to a live QWELL system.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MOCK_API = os.environ.get("MOCK_API", "http://127.0.0.1:8787")
PORT = int(os.environ.get("PORT", "8000"))
AUDIENCES = ("leadership", "civic_partner", "business_partner", "donor", "public")
MODEL = "claude-haiku-5-5"
# USD per million tokens for claude-haiku-5-5, from starter/README.md.
PRICE_PER_MILLION = {"input": 0.10, "output": 0.50}
SIMULATED_AFTER = "2026-11-30"

SYSTEM = (
    "You write for QWELL, an LGBTQIA+ community nonprofit in Austin. Your tone is warm, plain and direct. "
    "Use only numbers that appear in the data you're given. Say 'requests', never 'people'. "
    "A fulfilled request is a service delivered; never claim anyone's wellbeing changed. "
    "Don't mention individual people. Don't use dashes as punctuation."
)


def engine():
    import engine as e  # written by the team's other half; imported late so the page still loads without it
    return e


def api(path, method="GET", body=None):
    """Call the mock API. Returns (status, json)."""
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(MOCK_API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except Exception:
            return e.code, {"error": str(e)}


def aud_q(audience, first=True):
    if audience == "leadership":
        return ""
    return ("?" if first else "&") + "audience=" + audience


def nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return "%s %d, %d" % (d.strftime("%b"), d.day, d.year)


def service_view(audience):
    status, d = api("/dashboard/service-requests" + aud_q(audience))
    if status != 200:
        return {"blocked": d.get("message") or d.get("error") or "Not approved for this audience."}
    rows = d.get("rows", [])
    received = sum(r.get("requests_received") or 0 for r in rows)
    fulfilled = sum(r.get("requests_fulfilled") or 0 for r in rows)
    weeks = []
    for r in rows:
        rec, ful = r.get("requests_received"), r.get("requests_fulfilled")
        weeks.append({
            "week_start": r.get("week_start"), "week_end": r.get("week_end"),
            "received": rec, "fulfilled": ful,
            "rate_display": "No requests" if not rec else "%.1f%%" % (100.0 * (ful or 0) / rec),
            "simulated": (r.get("week_start") or "") >= SIMULATED_AFTER,
        })
    out = {
        "program": "Resource navigation (P5)",
        "period_start": rows[0]["week_start"] if rows else None,
        "period_end": rows[-1]["week_end"] if rows else None,
        "weeks_counted": len(rows),
        "zero_request_weeks": [r["week_start"] for r in rows if not r.get("requests_received")],
        "total_received": received,
        "total_fulfilled": fulfilled,
        # Total fulfilled divided by total received. Never an average of weekly rates.
        "rate": round(100.0 * fulfilled / received, 1) if received else None,
        "rate_display": ("%.1f%%" % (100.0 * fulfilled / received)) if received else "No requests",
        "weeks": weeks,
        "recent_weeks": weeks[-6:],
        "last_source_update": d.get("latest_source_date"),
        "columns_not_approved": d.get("columns_not_approved_for_audience", []),
    }
    s2, m = api("/dashboard/metrics/requests_fulfilled")
    metric = m.get("metric", {}) if s2 == 200 else {}
    out["definition"] = metric.get("definition")
    out["denominator"] = "Requests received in the same period (one person can make several requests)"
    out["refresh"] = metric.get("refresh")
    out["caveat"] = metric.get("caveats")
    return out


def survey_rows(audience):
    """Returns (rows, None, meta) or (None, blocked_reason, None)."""
    status, d = api("/dashboard/survey-aggregates?audience=" + audience)
    if status == 403:
        return None, ("No survey measure is approved for this audience yet, so no survey numbers are shown. "
                      "(API answer: %s)" % (d.get("error") or "403")), None
    if status != 200:
        return None, "The survey table could not be read (%s)." % status, None
    return d.get("rows", []), None, d


def survey_view(audience):
    rows, blocked, meta = survey_rows(audience)
    if blocked:
        return {"blocked": blocked}
    try:
        res = engine().protect(rows, external=(audience != "leadership"))
    except Exception as e:  # engine missing or failing: show nothing rather than unchecked numbers
        return {"blocked": "The safety check did not run (%s), so no survey numbers are shown." % e}
    res["excluded_measures"] = meta.get("excluded_measures", [])
    res["min_cell"] = meta.get("research_min_cell", 10)
    return res


def view(audience):
    _, root = api("/dashboard")
    _, g = api("/dashboard/goals" + aud_q(audience))
    order = {"off_track": 0, "at_risk": 1, "on_track": 2}
    goals = sorted(g.get("rows", []), key=lambda r: (order.get(r.get("status"), 3), r.get("goal_id", "")))
    return {
        "audience": audience,
        "fictional": True,
        "note": "Every figure is fictional. Data after 2026-11-30 is simulated.",
        "latest_source_date": g.get("latest_source_date") or root.get("latest_source_date"),
        "live_drop_loaded": bool(root.get("live_drop_applied")),
        "goals": goals,
        "service": service_view(audience),
        "survey": survey_view(audience),
    }


def numbers(text):
    return [n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]


def template_summary(s):
    return ("From %s to %s, QWELL's resource navigation program received %d requests and fulfilled %d, "
            "which is %s%% of the requests received. A fulfilled request is a service delivered, and it "
            "does not show that anyone's wellbeing changed."
            % (nice_date(s["period_start"]), nice_date(s["period_end"]), s["total_received"],
               s["total_fulfilled"], ("%.1f" % s["rate"])))


def summary(audience):
    s = service_view(audience)
    if s.get("blocked") or not s.get("total_received"):
        return {"text": "No request numbers are approved for this audience, so there is no update to draft.",
                "source": "template", "verified": True, "label": "template, nothing to report"}
    facts = {
        "audience": audience, "program": s["program"],
        "period": "%s to %s" % (nice_date(s["period_start"]), nice_date(s["period_end"])),
        "requests_received": s["total_received"], "requests_fulfilled": s["total_fulfilled"],
        "percent_of_requests_fulfilled": s["rate"],
    }
    allowed = set()
    for v in (s["total_received"], s["total_fulfilled"], s["rate"], s["weeks_counted"]):
        allowed.add(v)
    for iso in (s["period_start"], s["period_end"]):
        d = datetime.date.fromisoformat(iso)
        allowed.update([d.year, d.day, d.month])
    # Shown survey cells may be quoted too.
    sv = survey_view(audience)
    for r in sv.get("rows", []) if isinstance(sv, dict) else []:
        if r.get("status") == "shown":
            for k in ("n", "value"):
                if r.get(k) is not None:
                    allowed.add(r[k])

    def check(text):
        try:
            return engine().verify_numbers(text, allowed)
        except Exception:
            ok_set = set()
            for a in allowed:
                ok_set.add(str(a))
                try:
                    ok_set.add("%g" % float(a))
                    ok_set.add("%.1f" % float(a))
                except Exception:
                    pass
            unknown = [n for n in numbers(text) if n not in ok_set and n.lstrip("0") not in ok_set]
            return {"ok": not unknown, "unknown": unknown}

    tmpl = template_summary(s)
    out = {"text": tmpl, "source": "template", "label": "template, no AI key set", "facts": facts}
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            resp = client.messages.create(
                model=MODEL, max_tokens=2000, system=SYSTEM,
                messages=[{"role": "user", "content":
                           "Write a two-sentence update for this audience (%s) from these fictional totals. "
                           "Keep the period and say the percent is out of requests received.\n\n%s"
                           % (audience.replace("_", " "), json.dumps(facts))}])
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            text = text.replace(" " + chr(0x2014) + " ", ", ").replace(chr(0x2014), ", ")
            u = resp.usage
            cost = (u.input_tokens * PRICE_PER_MILLION["input"]
                    + u.output_tokens * PRICE_PER_MILLION["output"]) / 1_000_000
            usage = {"model": MODEL, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                     "cost_usd": round(cost, 5), "price_note": "at list price"}
            c = check(text)
            if text and c.get("ok") and chr(0x2014) not in text:
                out = {"text": text, "source": "claude", "label": "written by Claude, numbers checked",
                       "facts": facts, "usage": usage}
            else:
                out["label"] = ("template, Claude returned no text" if not text else
                                "template, Claude's draft failed the number check and was discarded")
                out["usage"] = usage
                out["discarded_unknown"] = c.get("unknown", [])
        except Exception as e:
            out["label"] = "template, Claude could not be reached (%s)" % type(e).__name__
    c = check(out["text"])
    out["verified"] = bool(c.get("ok"))
    out["unknown"] = c.get("unknown", [])
    return out


def claude_ask(system, user):
    """One plain Claude call. Returns the reply text."""
    import anthropic
    resp = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=1500, system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def ask_or_none():
    """The Claude helper when a key and the SDK are both present, otherwise None."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return None
    return claude_ask


SAMPLES = {
    "survey": os.path.join(HERE, "..", "data", "impact", "dashboard", "survey_aggregates.csv"),
    "partners": os.path.join(HERE, "..", "data", "impact", "partner_monthly.csv"),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, status=200):
        b = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def send_text(self, text, ctype, status=200):
        b = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def audience(self, q):
        a = (q.get("audience") or ["leadership"])[0]
        return a if a in AUDIENCES else None

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode("utf-8", "replace") if n else ""

    def handle_any(self, method):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path
        try:
            if method == "GET" and p in ("/", "/index.html"):
                with open(os.path.join(HERE, "static", "index.html"), encoding="utf-8") as f:
                    return self.send_text(f.read(), "text/html; charset=utf-8")
            a = self.audience(q)
            if a is None:
                return self.send_json({"error": "Unknown audience.", "allowed": AUDIENCES}, 400)
            if method == "GET" and p == "/api/view":
                return self.send_json(view(a))
            if method == "GET" and p == "/api/scorer-csv":
                rows, blocked, _ = survey_rows(a)
                if blocked:
                    return self.send_text(blocked + "\n", "text/plain; charset=utf-8", 403)
                e = engine()
                res = e.protect(rows, external=(a != "leadership"))
                return self.send_text(e.scorer_csv(res["rows"]), "text/csv; charset=utf-8")
            if method == "POST" and p == "/api/live-drop":
                status, d = api("/dashboard/live-drop", "POST")
                if status == 409:
                    return self.send_json({"ok": True, "already_loaded": True,
                                           "message": "Already loaded, not counted twice."})
                if status >= 400:
                    return self.send_json({"ok": False, "message": d.get("message") or d.get("error")}, 502)
                return self.send_json({"ok": True, "already_loaded": False,
                                       "message": "The week of 2026-11-30 is in. Counted once.",
                                       "latest_source_date": d.get("latest_source_date")})
            if method == "POST" and p == "/api/reset":
                status, d = api("/dashboard/reset", "POST")
                return self.send_json({"ok": status < 400, "message": "Back to the clean start."})
            if method == "POST" and p == "/api/summary":
                return self.send_json(summary(a))
            if method == "POST" and p == "/api/approve":
                try:
                    text = (json.loads(self.body() or "{}").get("text") or "").strip()
                except ValueError:
                    text = ""
                if not text:
                    return self.send_json({"ok": False, "message": "There is no draft to approve."}, 400)
                status, d = api("/outbox", "POST", {
                    "to": "partner-updates@example.org", "channel": "email", "purpose": "program_updates",
                    "subject": "QWELL update (fictional figures)", "body": text})
                return self.send_json({"ok": status < 400, "outbox_status": status, "outbox": d,
                                       "message": "Recorded in the mock outbox. Nothing was sent to a real person."
                                       if status < 400 else "The mock outbox refused the message."})
            if method == "GET" and p == "/api/sample":
                name = (q.get("name") or [""])[0]
                if name not in SAMPLES:
                    return self.send_json({"error": "Unknown sample."}, 400)
                with open(SAMPLES[name], encoding="utf-8") as f:
                    return self.send_json({"name": name, "text": f.read()})
            if method == "POST" and p == "/api/propose":
                import mapping
                return self.send_json(mapping.propose(self.body(), ask=ask_or_none()))
            if method == "POST" and p == "/api/run-table":
                import mapping
                req = json.loads(self.body() or "{}")
                return self.send_json(mapping.run(req.get("text") or "", req.get("mapping") or {}))
            if method == "POST" and p == "/api/check-table":
                e = engine()
                return self.send_json(e.protect(e.parse_csv(self.body())))
            return self.send_json({"error": "Not found."}, 404)
        except urllib.error.URLError:
            return self.send_json({"error": "The mock API is not running. Start it with: python3 mock-api/server.py"}, 502)
        except Exception as e:
            return self.send_json({"error": "%s: %s" % (type(e).__name__, e)}, 500)

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")


if __name__ == "__main__":
    print("Safe Release on http://127.0.0.1:%d (mock API at %s)" % (PORT, MOCK_API))
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
