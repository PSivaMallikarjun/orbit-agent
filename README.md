# Orbit

Run `python3 server.py` with Python 3.10+ and open http://127.0.0.1:8765/ in a browser. No packages or keys are needed. Run `python3 -m unittest` for the tests.

The dashboard submits documents to a Python HTTP API. A background worker ranks sentences by word frequency and returns up to two. Keep the server running. Closing the dashboard is safe. A restart recovers the queue from SQLite.

## Operating budget

Start with 20 simulated cents. Jobs pay 50 cents on completion and cost 10 cents per started 1,000 characters. The worker skips unaffordable jobs, prioritizes lower costs and rejects zero or negative margins. Try a 3,000-character document followed by a short one. The second job funds the first. The final balance is 80 cents.

GET /api returns the budget and recent results. POST /api accepts JSON such as `{"action":"queue","text":"Your document."}`. Other actions are pause, resume, fund (adds 100 demo cents) and reset (erases jobs and resets the ledger).

## Limits and privacy

This single-user local simulation has no authentication. Keep it on loopback. Queued documents and results reside in orbit.sqlite3. Completion clears the input field in the database. Previously stored browser-only data is separate. Reset is not secure erasure.

There is no customer acquisition, payment settlement or actual infrastructure billing. Live operation requires authenticated clients, independently verified payments and metered expenses including idle costs. Keep runtime keys in a server-side secret manager and CI credentials in GitHub Actions secrets. Never put credentials in agent.html.
