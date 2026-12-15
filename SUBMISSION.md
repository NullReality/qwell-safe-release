# Submission: Safe Release

## 1. Team and track

- Team name: Null Reality
- Team members: Rameen (@NullReality)
- Track: Impact Dashboards
- How far you got: the minimum demo, plus these parts of the full brief: one ingest that refreshes a leadership view and outside views, a flagged exception with a decision and owner, period and definition and denominator on each number, and a withheld survey cell that outside viewers cannot recover (the scorer passes).
- The QWELL user named in the brief: the App Partnerships Lead, with the Executive Director as the reader of the private view.

**Summary.** Safe Release is a check that runs before any number leaves QWELL. It takes a table of counts by group, hides any group under 10 people, then hides a few neighbouring groups so nobody can get the small group back by subtracting from a published total. It then replays that subtraction attack and shows the result as proof. On top of the check sit two views of the same numbers: a private one for the Executive Director with the goal that slipped and the decision it needs, and an outside one for the public that shows only what the release labels allow. The page offers those two; the engine and the server read all five audiences in the release labels, so a sponsor, donor or civic partner view is a setting, not new work. The App Partnerships Lead stops checking labels and small counts by hand, and gets a draft update whose every number has been checked against the data.

## 2. The demo judges see by 8:00

- Starting point: the mock API freshly started (latest source date 2026-11-29), `data/impact/dashboard/`, and the `/dashboard/...` endpoints.
- Steps in the demo:
  1. Warm-up sponsor card: Dec 7 and Dec 8 show 15 of 20 requests fulfilled (75%). Add Dec 9 and it shows 18 of 25 (72%) with the latest date and one sentence.
  2. Leadership view: ten goals, worst first. G04 is off track and G05 is at risk on a deadline.
  3. Press "New week arrives". The week of 2026-11-30 is ingested once. G07 moves from on track (81.1%) to at risk (68.6%) and the view names the decision and its owner. Press it again: the app reports the week is already loaded and counts nothing twice.
  4. Switch the audience to Public. The same change shows there, with only the cleared numbers. Under the goals, "What changed for partners this week" lists each number before and now.
  5. "Safe to share": the survey grid for housing insecure respondents. Before the check, the hidden Southeast group can be worked out two ways (157 minus the other five areas, and 52 minus the other three quarters). After the check, four groups are hidden and nothing can be worked out.
  6. "How it works": the seven steps a table takes before the public sees a number, drawn from the live data.
  7. "Check a table": paste any table of group counts. Claude proposes the group columns and the sensitive groups from the column names and labels only, a person confirms, and code does the hiding.
  8. Draft update: written from the shown numbers only, checked number by number, approved by a person, and posted to the mock outbox.
- Planted cases handled: the withheld survey cell and both subtraction routes, the G07 flip on the live drop, the repeated ingest (409), G04 and G05, the zero-request week ("No requests"), the multi-week rate as total fulfilled over total received, and release labels that are pending or internal only.
- Scorer output: `python3 tools/score_disclosure.py view.csv` on our public view prints "PASS: no withheld cell can be read or worked out from this view." The raw survey file fails the same scorer.
- What is simulated: all data, the live drop, and sending. Approved drafts go to the mock outbox and reach nobody.

## 3. How another volunteer runs it

- What they need: Python 3.9 or newer. No packages. An Anthropic API key is optional.
- Setup from a fresh clone:
  ```
  python3 tools/check_data.py
  python3 mock-api/server.py      # leave running, port 8787
  python3 app/server.py           # second terminal, then open http://127.0.0.1:8000
  ```
- Where settings live: the smallest group size and the total rows are in `DEFAULT_CONFIG` at the top of `app/engine.py`. Who may see each metric is in `data/impact/dashboard/release_labels.csv`. The model name is in `app/server.py`.
- How long setup takes: about 5 minutes.
- How to run the fictional test cases:
  ```
  python3 app/engine.py data/impact/dashboard/survey_aggregates.csv view.csv
  python3 tools/score_disclosure.py view.csv
  ```
  A passing run ends with "PASS" and exit code 0.
- **How to pause it:** stop `app/server.py` (Ctrl+C). Nothing runs on a schedule and nothing is sent without a person pressing Approve, so there is no queue. To pause only the AI, unset `ANTHROPIC_API_KEY`; the app then writes updates from a fixed template. Restarting sends nothing twice, because approved drafts are recorded in the outbox and the ingest refuses a repeated week.

## 4. What it costs after the free credits

- Example monthly volume: 4 weekly refreshes and 20 partner or sponsor updates.
- Model: Claude Haiku 5.5. The task is two sentences from a short list of numbers, and code checks the result.
- Tokens per run, measured in our demo: 265 input and 355 output for one draft update (the output count includes Claude's thinking). Reading the columns of a pasted table is a call of similar size.
- AI cost per month: about $0.004 at 20 runs ($0.0002 per run at list price).
- Hosting and software per month: $0. It runs on a laptop with the Python standard library.
- Volunteer minutes per month: about 2 minutes per update to read and approve, so about 40 minutes for 20 updates, against the planning estimate of 30 to 45 minutes each by hand.
- What still works if the AI budget is zero: everything except the wording. The hiding, the proof, both views and a template update all run without AI.

## 5. Decisions that stay with a person

- Releasing any research number / Executive Director or the research lead / the app prepares the safe view, the list of what it hid and why, and the proof that nothing can be worked out.
- Changing who may see a metric (a release label) / the role named in `approved_by_role` / the app only reads labels and never changes them. Pending and internal metrics stay out of outside views.
- Sending an update to a sponsor, donor or partner / App Partnerships Lead / the app prepares a draft with every number checked, and a person presses Approve.
- Acting on a slipped goal (G07) / the goal's owner role, with the Executive Director / the app shows the goal, the change and the decision to make.
- The app decides one thing alone: to hide more. It can never show more than the labels and the threshold allow.

## 6. Owner and backup

- Proposed owner at QWELL: App Partnerships Lead.
- Backup: General Operations Lead.
- Who can answer questions in January: @NullReality on GitHub
- What the owner does each week: load the new week, read the leadership view, and approve or edit the drafts.

## 7. Portable export

- Format: CSV and JSON.
- What it contains: each survey row with its period, area, group, measure, count and value, with hidden numbers blank.
- The command or button: `GET /api/scorer-csv?audience=public` on the app, or `python3 app/engine.py <table.csv> <out.csv>`.
- How to load it elsewhere: open the CSV in any spreadsheet.
- Anything that lives only in a paid service: nothing.

## 8. The January measure

- Measure: the lag from a source update to an approved, safe outside view, and the count of releases where the proof step found a recoverable group.
- How it is collected: the app knows the source date and the time of approval.
- Baseline: 30 to 45 minutes per update by hand (a planning estimate from the brief).
- Success after four weeks: an approved outside update within 10 minutes of new data, and zero released tables that fail the disclosure scorer.

## 9. Data and privacy

- Pack files and endpoints: `data/impact/dashboard/` and `/dashboard/goals`, `/dashboard/service-requests`, `/dashboard/metrics`, `/dashboard/survey-aggregates`, `/dashboard/live-drop`, `/dashboard/reset`, `/outbox`.
- Fields sent to Claude: only numbers the chosen audience is already cleared to see (service totals and shown survey cells), with their period and definition. Hidden counts, internal metrics and anything person-level never leave the machine.
- Contact preferences: the app sends nothing. Drafts go to the mock outbox, which refuses anyone who paused or opted out.
- Research kept apart: the app works only from group summaries. It never reads row-level survey answers or relationship records.
- No answer-key file went into a prompt or was read by us. We used `tools/score_disclosure.py`.
- Before real data: QWELL's research review of the threshold and of the partner-hiding method, a check on tables with more than two total rows, and a privacy review of sending any number to an outside AI service.

## 10. Repo

- Repo URL: https://github.com/NullReality/qwell-safe-release
- MIT License in the repo's root: yes
- Commit or tag to judge: the latest commit on `main`
- Screenshots or a short video: none yet
