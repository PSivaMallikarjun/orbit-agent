# Orbit · A self-funding agent prototype

[Open the live Orbit demo](https://orbit-summary-studio-psm.wildcape16.chatgpt.site)

Can a service earn enough from one job to pay for the next? Orbit explores that question with a Python agent that summarizes documents. The default engine ranks sentences locally. The [optional inference path](#revenue-funded-inference) buys a remote AI summary after a customer pays.

**Start with the [local simulator](#local-simulator)** to see the agent make spending decisions without a wallet. The separate [payment pilot](#base-sepolia-x402-testnet-pilot) uses Base Sepolia, a blockchain for testing. Its tokens have no monetary value. No live deployment or income is claimed. Orbit can purchase inference, but does not rent its own host.

## Functional architecture

The goal is to sell a useful service, keep enough money in reserve and use the surplus to keep the service online. Here's how the simulator decides which work to do.

```mermaid
flowchart TD
    A[Submit a document] --> B{Does the fee exceed the cost?}
    B -->|No| C[Decline the job]
    B -->|Yes| D[Queue the job]
    D --> E{Can the balance cover a queued job?}
    E -->|No| F[Wait for credit or a cheaper job]
    F --> E
    E -->|Yes| G[Run the cheapest affordable job]
    G --> H[Save summary and record fee and cost together]
    H --> I[Show result and updated balance]
    I -->|More work queued| E
```

### How a small job funds a larger one

A 3,000-character document arrives first. With only 20 cents, Orbit cannot cover its 30-cent cost. A shorter job arrives and changes what Orbit can afford.

| Event | Income | Cost | Balance |
| --- | ---: | ---: | ---: |
| Start with demo credit | — | — | 20¢ |
| Queue the larger job | — | — | 20¢ |
| Complete a 500-character job | 50¢ | 10¢ | 60¢ |
| Complete the waiting job | 50¢ | 30¢ | 80¢ |

The two jobs earned 60¢ after simulated compute costs. A real service would also need to cover idle server time, payment fees and failed requests. The simulator assumes every completed job pays.

## Technical architecture

Orbit has three independently started processes. The dashboard controls only the simulator. Both summary services call the same Python function, but the paid endpoint handles requests directly and bypasses the simulated queue.

```mermaid
flowchart TB
    subgraph Local["Local simulator"]
        UI["Browser · agent.html"] <-->|"/api"| API["server.py · port 8765"]
        API --> Worker["Background worker · agent.py"]
        Worker <--> Ledger[("orbit.sqlite3")]
    end
    subgraph Pilot["Base Sepolia payment pilot"]
        Client["Customer application"] <-->|"POST /summary"| Paid["FastAPI · paid.py · port 8770"]
        Paid <-->|"Verify and settle"| Facilitator["x402 facilitator"]
        Facilitator -->|"Settle test USDC"| Wallet["Test wallet"]
        Monitor["compute.py · private signer"] -->|"Read balance via RPC"| Wallet
        Monitor <-->|"Check credits and request top-up"| Provider["External provider adapter required"]
        Monitor <--> History[("purchases.sqlite3")]
    end
    Worker --> Rank["agent.py · summarize"]
    Paid --> Rank
```

### What happens during a payment?

1. **Quote.** A customer requests a summary. The API replies with HTTP 402 (Payment Required) and a price of 0.50 test USDC. The x402 protocol lets software read this quote and retry with signed payment authorization.
2. **Delivery.** The facilitator helps verify and settle the customer's payment. The API returns the summary on success. The default local engine needs only the receiving address.
3. **Compute.** A separate monitor checks provider credits and the wallet balance. This process signs credit top-ups separately from inference. The operator must supply a compatible provider adapter. The monitor sees the wallet's total balance, so deposits and customer revenue look the same to it.

### Where to look in the code

| Question | Source |
| --- | --- |
| What does the user see? | [Dashboard](agent.html) |
| What keeps running after the tab closes? | [HTTP server and worker loop](server.py) |
| How are jobs selected and results stored? | [Agent and SQLite transactions](agent.py) |
| How does a customer pay? | [Paid summary endpoint](paid.py) |
| What prevents repeat purchases? | [Spending policy and purchase history](compute.py) |
| Which behaviors are tested? | [Job tests](test_agent.py) and [mocked payment tests](test_payments.py) |

## Local simulator

From a terminal with Git and Python 3.10 or later, run the following commands.

```sh
git clone https://github.com/PSivaMallikarjun/orbit-agent.git
cd orbit-agent
python3 server.py
```

Open [the dashboard](http://127.0.0.1:8765/), paste a document and select **Review job**, then **Queue job**. Expand the result under **Activity**. Keep the server running while the worker processes jobs. Closing the tab is safe. Restarting the server restores the queue from SQLite.

Run `python3 -m unittest test_agent` in a second terminal from the project directory. The simulator uses only the Python standard library.

### Operating budget

Start with 20 simulated cents. Jobs pay 50 cents on completion and cost 10 cents per started 1,000 characters. The worker skips unaffordable jobs, prioritizes lower costs and rejects zero or negative margins.

GET /api returns the budget and recent results. POST /api accepts JSON such as `{"action":"queue","text":"Your document."}`. Other actions are pause, resume, fund (adds 100 demo cents) and reset (erases jobs and resets the ledger).

### Limits and privacy

This single-user local simulation has no authentication. Keep it on loopback. Queued documents and results reside in orbit.sqlite3. Completion clears the input field in the database. Previously stored browser-only data is separate. Reset is not secure erasure.

There is no customer acquisition, payment settlement or actual infrastructure billing. Live operation requires authenticated clients, independently verified payments and metered expenses including idle costs. Keep runtime keys in a server-side secret manager and CI credentials in GitHub Actions secrets. Never put credentials in agent.html.

## Base Sepolia x402 testnet pilot

Install with Python 3.11+ in an isolated environment using `pip install -r requirements.txt`. Run `python -m unittest`. The tests use temporary accounts and mocked network responses.

1. Use a dedicated, disposable Base Sepolia account. Set ORBIT_ADDRESS to its public EVM address. Start `uvicorn paid:create_app --factory --host 127.0.0.1 --port 8770`. This service needs no private key. It queries the x402.org test facilitator on startup. For external customers, put this port alone behind HTTPS with rate and body limits.
2. POST JSON such as `{"text":"One sentence. Another sentence."}` to /summary. An x402 v2 client reads PAYMENT-REQUIRED and retries with PAYMENT-SIGNATURE for 0.50 test USDC. The SDK handles verification and settlement. Summaries use local sentence ranking. The simulator dashboard and its reset button have no access to these funds.
3. For an existing compute account, configure an HTTPS adapter via ORBIT_PROVIDER. GET /credits?wallet=ADDRESS must return an integer remaining_micro_usdc field. POST /topup with JSON wallet must challenge with a single exact Base Sepolia USDC v2 offer, then apply credits to the signing wallet on paid retry and return PAYMENT-RESPONSE. Set ORBIT_PAYEE to the trusted billing address. No specific hosting vendor is integrated.
4. Only in the monitor process, inject ORBIT_TESTNET_KEY from a runtime secret manager and set ORBIT_TESTNET_SPEND=yes to opt in. Run `python compute.py`. Never reuse a funded mainnet account. Never commit keys or share the monitor key with the API. Use GitHub environment secrets only if deploying through a trusted workflow.

The monitor checks every five minutes. Below 0.10 USDC of provider credit it reads the on-chain wallet balance and permits one top-up of at most 0.10 test USDC per rolling 24 hours, preserving 0.50. Run one instance with persistent purchases.sqlite3. Deleting the file resets the limit. Errors stop the monitor. If settlement is uncertain, reconcile the pending row with the provider and chain before recording a verified receipt or clearing a confirmed failed attempt.

Test tokens have no monetary value. This pilot does not provision a VM, independently confirm provider receipts on-chain, guarantee uptime or earn real income. Live deployment requires a compatible billing adapter, reliable RPC, payment reconciliation, operating-cost monitoring and separate security review.

## Revenue-funded inference

This optional path pays for AI computation per request. It does not need the credit monitor. The browser dashboard remains a local simulator. Customers use the x402 API directly.

```mermaid
sequenceDiagram
    participant C as Customer
    participant O as Orbit API
    participant B as Base
    participant P as AI provider
    C->>O: POST /summary
    O-->>C: HTTP 402 for 0.50 USDC
    C->>O: Retry with payment authorization
    O->>B: Settle via facilitator
    O->>B: Check USDC transfer and wallet balance
    O->>P: Request inference quote
    P-->>O: HTTP 402
    alt Approved quote and sufficient funds
        O->>P: Retry with signed USDC payment
        P-->>O: Completion and payment receipt
        O-->>C: Remote summary
    else Verification, budget or provider failure
        O-->>C: Local summary
    end
```

### Setup and financial limits

Use a dedicated low-balance wallet. Start with the testnet API setup above. Do not run the credit monitor against this wallet. Configure the following only in the paid service environment and restart it.

| Setting | Purpose |
| --- | --- |
| ORBIT_NETWORK | Base Sepolia by default, eip155:84532. Base mainnet is eip155:8453. |
| ORBIT_ADDRESS | Receiving address matched against the signing account |
| ORBIT_FACILITATOR | Mainnet requires a trusted HTTPS x402 facilitator compatible with the SDK without additional headers |
| ORBIT_INFERENCE_URL | Trusted HTTPS OpenAI-compatible chat completions endpoint offering exact x402 v2 USDC on the selected chain |
| ORBIT_INFERENCE_PAYEE | Expected provider payment address |
| ORBIT_MODEL | Model identifier supported by that provider |
| ORBIT_INFERENCE_KEY | Dedicated signing key supplied by a runtime secret manager. Never use a personal wallet or paste keys into the UI, chat or Git. |
| ORBIT_INFERENCE_SPEND | Leave unset to disable spending. Setting it to the exact network identifier authorizes automatic spending on that network. |

[Inference policy](inference.py) checks the customer transaction for a matching 0.50 USDC transfer and reserves 0.50 USDC in the wallet. With an empty wallet, the first sale therefore delivers a local summary. The second can fund inference. Across all sales the cap is 0.10 USDC per rolling 24 hours. A 0.05 USDC quote permits two purchases within that period. Additional requests still pay the advertised price and receive local results. Tell customers about this fallback and third-party document processing before they submit text. Even an unsigned quote request sends the document to the provider.

Run one instance with a durable inference.sqlite3 file. Each customer transaction can fund only one attempt. A pending purchase blocks further spending until reconciled. Check provider receipts and chain records before any manual correction. A failed response can still incur a charge. The API returns the engine used in the JSON response.

### Deployment boundaries

The optional signer runs inside the API process. The application cap cannot protect a stolen key. Before public mainnet use, isolate signing behind an independently enforced spending policy, protect the API with TLS, request limits and monitoring, verify the provider's payment and privacy terms, and validate buyer and seller settlement on testnet. The RPC check uses a mined receipt without waiting for finality. Provider receipts are not independently reconciled on-chain. Automated tests use mock network responses. No provider, customer acquisition, hosting subsidy or profitability is guaranteed.

## Sites viewer

The [public hosted viewer](https://orbit-summary-studio-psm.wildcape16.chatgpt.site) runs the standalone browser simulator in [viewer](viewer). It stores queued documents, the latest 100 results and simulated totals in browser storage. Use one tab at a time. Reset demo removes this browser's records. This version works without the Python service and has no access to wallet keys.

Select Lead capture or Win-back, choose an answer and select Use example to summarize the illustrated campaign. These are interactive examples with illustrative charts. They do not collect leads or send emails. The viewer automatically runs example jobs while visible. Each job spends 10 demo cents and earns 50. Reduced-motion preferences are respected.

## Solana and Proxies.sx operator tools

These optional Python commands run on your own device, separately from the public viewer and the Base payment service. Install the updated requirements first. No credentials belong in the website or repository.

| Command | Behavior |
| --- | --- |
| `python solana_agent.py quote` | Check live pricing, US peer stock and the Solana USDC challenge for 1 GB. Print the provider timestamp and checkout link. No order is placed. |
| `python solana_agent.py new-wallet` | Create a fresh, unfunded Solana keypair once and print only the public address. |
| `python solana_agent.py balance` | Read finalized SOL in lamports and USDC in millionths. Checks the 5 USDC target. Set ORBIT_SOLANA_ADDRESS for watch-only use. |
| `python solana_agent.py register --owner-consent` | Register a device with a supplier SDK key in PROXIES_API_KEY. Requires informed device and network owner consent and an eligible supplier account. |
| `python solana_agent.py earnings` | Read device earnings with the saved JWT, checking the payout wallet. An expired JWT requires renewal through the provider. |
| `python research.py "How does peer eligibility work?"` | Ask Claude to select a provider document and summarize an excerpt via existing US peer bandwidth. Requires PROXY_USERNAME, PROXY_PASSWORD, ANTHROPIC_API_KEY and ORBIT_CLAUDE_MODEL. Running it consumes provider and model credits. |

The local keypair and registration response are unencrypted files under ~/.orbit-private with owner-only permissions on Unix. Keep them on encrypted storage outside your checkout. Back up keys securely. Use a managed wallet for production. The provider's HTTP gateway uses proxy authentication over an unencrypted first hop. Use only on a trusted connection. Model requests go directly to Anthropic. The research command accepts only predefined public documentation sources.

Read the [supplier terms and device requirements](https://agents.proxies.sx/peer/skill.md) before enrolling. Registration alone earns nothing. The provider excludes cloud hosting and datacenter IPs from paid traffic. The official peer runtime is separate and is not started here. Sharing makes a device an exit for third-party traffic. Review acceptable use, consent, revocation and payout settings first.

SOL earnings, USDC balances and simulated browser dollars are separate. No automatic currency exchange, wallet funding, renewals or purchases occur. Proxies.sx uses a direct transfer receipt flow different from Orbit's Base x402 v2 middleware. Use the returned checkout only after reviewing the exact price. No live earnings or profitability have been verified.
