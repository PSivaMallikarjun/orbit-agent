"""Private operator CLI. No transaction signing or automatic purchases."""
import argparse
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

import httpx
from solders.keypair import Keypair
from solders.pubkey import Pubkey

API = "https://api.proxies.sx/v1"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
POOL = API + "/x402/pool"
RPC = "https://api.mainnet-beta.solana.com"
PRIVATE = Path.home() / ".orbit-private"


def save_private(name, data):
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    if PRIVATE.is_symlink() or PRIVATE.stat().st_mode & 0o077:
        raise PermissionError("Unsafe private directory")
    with os.fdopen(os.open(PRIVATE / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f)


def create_wallet():
    key = Keypair()
    save_private("solana.json", list(bytes(key)))
    return {"address": str(key.pubkey()), "funded": False}


def address():
    if os.getenv("ORBIT_SOLANA_ADDRESS"):
        return str(Pubkey.from_string(os.environ["ORBIT_SOLANA_ADDRESS"]))
    return str(Keypair.from_bytes(bytes(json.loads((PRIVATE / "solana.json").read_text()))).pubkey())


def balances(client, wallet):
    def rpc(method, params):
        payload = dict(jsonrpc="2.0", id=1, method=method, params=params)
        return client.post(RPC, json=payload).raise_for_status().json()["result"]["value"]

    sol = rpc("getBalance", [wallet, {"commitment": "finalized"}])
    accounts = rpc("getTokenAccountsByOwner", [wallet, {"mint": USDC},
                   {"encoding": "jsonParsed", "commitment": "finalized"}])
    units = sum(int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"]) for a in accounts)
    return {"address": wallet, "lamports": sol, "usdc_micro": units, "seed_target_met": units >= 5000000}


def public(client, path, fallback):
    for base in (API + path, "https://www.proxies.sx/live/" + fallback):
        try:
            r = client.get(base)
            if r.status_code == 503:
                r = client.get(base)
            return r.raise_for_status().json()
        except httpx.HTTPError:
            continue
    raise ValueError("No live data")


def quote(client):
    pricing = public(client, "/pricing?gb=1", "pricing.json?gb=1")
    stock = public(client, "/gateway/pool/stock", "stock.json")
    count = stock["pools"]["peer"].get("us", 0)
    if count <= 0:
        raise ValueError("No inventory")
    r = client.get(POOL, params=dict(tier="peer", country="us", traffic=1))
    if r.status_code != 402:
        raise ValueError("Missing payment challenge")
    challenge = r.json()
    if challenge.get("error") != "Payment required to access this resource":
        raise ValueError("Unexpected payment response")
    offer, = [a for a in challenge["accepts"] if a["network"] == "solana"
              and a["asset"] == USDC and a["scheme"] == "exact" and a["resource"] == POOL]
    amount = Decimal(offer["maxAmountRequired"]) / 1000000
    price = pricing["gb"]["quote"]
    if pricing["currency"] != "USD" or price["gb"] != 1 or amount <= 0 or amount != Decimal(str(price["totalUsd"])):
        raise ValueError("Price disagreement")
    return dict(generatedAt=pricing["generatedAt"], us_peer_stock=count, gb=1,
                usdc=str(amount), purchased=False, checkout="https://client.proxies.sx/purchase?gb=1&checkout=1")


def register(client, wallet):
    if (PRIVATE / "peer.json").exists():
        raise FileExistsError("Device already registered")
    body = dict(name="orbit-agent", type="claude", walletAddress=wallet, apiKey=os.environ["PROXIES_API_KEY"])
    data = client.post(API + "/peer/agents/register", json=body).raise_for_status().json()
    if not data.get("jwt") or not data.get("deviceId"):
        raise ValueError("Missing registration data")
    save_private("peer.json", data)
    return {"registered": True, "relay_started": False}


def earnings(client, wallet):
    data = json.loads((PRIVATE / "peer.json").read_text())
    device = data["deviceId"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", device):
        raise ValueError("Invalid device")
    result = client.get(API + "/peer/agents/" + device + "/earnings",
                        headers={"Authorization": "Bearer " + data["jwt"]}).raise_for_status().json()
    if result["walletAddress"] != wallet:
        raise ValueError("Payout address mismatch")
    return {key: result[key] for key in ("totalEarnedCents", "pendingPayoutCents",
                                         "totalPaidOutCents", "totalTrafficGB", "ipType")}


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["new-wallet", "balance", "quote", "register", "earnings"])
    parser.add_argument("--owner-consent", action="store_true")
    args = parser.parse_args()
    if args.action == "new-wallet":
        return create_wallet()
    with httpx.Client(timeout=15, trust_env=args.action == "quote", follow_redirects=False) as client:
        if args.action == "quote":
            return quote(client)
        if args.action == "register" and not args.owner_consent:
            parser.error("Registration requires informed device-owner consent")
        return {"balance": balances, "earnings": earnings, "register": register}[args.action](client, address())


if __name__ == "__main__":
    try:
        print(json.dumps(run(), indent=2))
    except Exception as exc:
        sys.exit(type(exc).__name__ + ": operation stopped. Check credentials, live service and local state.")
