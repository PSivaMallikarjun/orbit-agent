# Orbit

## Local simulator

Run `python3 server.py` with Python 3.10+ and open http://127.0.0.1:8765/ in a browser. No packages or keys are needed. Run `python3 -m unittest` for the tests.

The dashboard submits documents to a Python HTTP API. A background worker ranks sentences by word frequency and returns up to two. Keep the server running. Closing the dashboard is safe. A restart recovers the queue from SQLite.

## Operating budget

Start with 20 simulated cents. Jobs pay 50 cents on completion and cost 10 cents per started 1,000 characters. The worker skips unaffordable jobs, prioritizes lower costs and rejects zero or negative margins. Try a 3,000-character document followed by a short one. The second job funds the first. The final balance is 80 cents.

GET /api returns the budget and recent results. POST /api accepts JSON such as `{"action":"queue","text":"Your document."}`. Other actions are pause, resume, fund (adds 100 demo cents) and reset (erases jobs and resets the ledger).

## Limits and privacy

This single-user local simulation has no authentication. Keep it on loopback. Queued documents and results reside in orbit.sqlite3. Completion clears the input field in the database. Previously stored browser-only data is separate. Reset is not secure erasure.

There is no customer acquisition, payment settlement or actual infrastructure billing. Live operation requires authenticated clients, independently verified payments and metered expenses including idle costs. Keep runtime keys in a server-side secret manager and CI credentials in GitHub Actions secrets. Never put credentials in agent.html.

## Base Sepolia x402 testnet pilot

Install with Python 3.11+ in an isolated environment using `pip install -r requirements.txt`. Run `python -m unittest`. The tests use temporary accounts and mocked network responses.

1. Use a dedicated, disposable Base Sepolia account. Set ORBIT_ADDRESS to its public EVM address. Start `uvicorn paid:create_app --factory --host 127.0.0.1 --port 8770`. This service needs no private key. It queries the x402.org test facilitator on startup. For external customers, put this port alone behind HTTPS with rate and body limits.
2. POST JSON such as `{"text":"One sentence. Another sentence."}` to /summary. An x402 v2 client reads PAYMENT-REQUIRED and retries with PAYMENT-SIGNATURE for 0.50 test USDC. The SDK handles verification and settlement. Summaries use local sentence ranking. The simulator dashboard and its reset button have no access to these funds.
3. For an existing compute account, configure an HTTPS adapter via ORBIT_PROVIDER. GET /credits?wallet=ADDRESS must return an integer remaining_micro_usdc field. POST /topup with JSON wallet must challenge with a single exact Base Sepolia USDC v2 offer, then apply credits to the signing wallet on paid retry and return PAYMENT-RESPONSE. Set ORBIT_PAYEE to the trusted billing address. No specific hosting vendor is integrated.
4. Only in the monitor process, inject ORBIT_TESTNET_KEY from a runtime secret manager and set ORBIT_TESTNET_SPEND=yes to opt in. Run `python compute.py`. Never reuse a funded mainnet account. Never commit keys or give the public API access to the signing environment. Use GitHub environment secrets only if deploying through a trusted workflow.

The monitor checks every five minutes. Below 0.10 USDC of provider credit it reads the on-chain wallet balance and permits one top-up of at most 0.10 test USDC per rolling 24 hours, preserving 0.50. Run one instance with persistent purchases.sqlite3. Deleting the file resets the limit. Errors stop the monitor. If settlement is uncertain, reconcile the pending row with the provider and chain before recording a verified receipt or clearing a confirmed failed attempt.

Test tokens have no monetary value. This pilot does not provision a VM, independently confirm provider receipts on-chain, guarantee uptime or earn real income. Live deployment requires a compatible billing adapter, reliable RPC, payment reconciliation, operating-cost monitoring and separate security review.
