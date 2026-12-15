# Safe Release

One set of numbers, several audiences, and a check that runs before any number leaves QWELL. All data is fictional.

1. Terminal 1, from the repo root: `python3 mock-api/server.py` (mock API on port 8787).
2. Terminal 2: `python3 app/server.py`, then open http://127.0.0.1:8000. Python 3.9+, standard library only.
3. Pick a view and an audience in the top bar. Press "New week" to load the week of 2026-11-30, and the Reset button for a clean start.
4. Check the public view: `curl -s "http://127.0.0.1:8000/api/scorer-csv?audience=public" -o view.csv && python3 tools/score_disclosure.py view.csv`
5. Optional: `pip install anthropic` and set `ANTHROPIC_API_KEY` for a Claude-written draft. Without it the draft is a labelled template.

Approve records the draft in the mock API outbox. Nothing is sent to a real person.
