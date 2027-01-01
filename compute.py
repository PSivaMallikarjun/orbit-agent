"""Separate, opt-in Base Sepolia compute credit monitor. All amounts in micro-USDC."""
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import httpx
from eth_account import Account
from eth_utils import to_checksum_address
from x402 import x402ClientSync
from x402.http.utils import (decode_payment_required_header, decode_payment_response_header,
                             encode_payment_signature_header)
from x402.mechanisms.evm.exact import ExactEvmScheme
from x402.mechanisms.evm.signers import EthAccountSigner

NETWORK = 'eip155:84532'
TOKEN = '0x036CbD53842c5426634e7929541eC2318f3dCF7e'
LIMIT = 100_000
RESERVE = 500_000
DB = Path(__file__).with_name('purchases.sqlite3')


def authorize(header, account, recipient, available, network=NETWORK, token=TOKEN):
    offer = decode_payment_required_header(header)
    if offer.x402_version != 2 or len(offer.accepts) != 1 or offer.extensions:
        raise ValueError('Expected a single v2 offer')
    item = offer.accepts[0]
    amount = int(item.amount)
    if not (item.network == network and item.scheme == 'exact'
            and item.asset.lower() == token.lower()
            and to_checksum_address(item.pay_to) == recipient
            and item.extra == {'name': 'USDC' if network == NETWORK else 'USD Coin', 'version': '2'}
            and 0 < item.max_timeout_seconds <= 300
            and 0 < amount <= LIMIT and available - amount >= RESERVE):
        raise ValueError('Quote outside policy')
    client = x402ClientSync()
    client.register(network, ExactEvmScheme(EthAccountSigner(account)))
    return amount, encode_payment_signature_header(client.create_payment_payload(offer))


def monitor(http, base, account, recipient):
    wallet = account.address
    status = http.get(base + '/credits', params={'wallet': wallet}).raise_for_status().json()
    credits = status['remaining_micro_usdc']
    if type(credits) is not int or credits < 0:
        raise ValueError('Invalid credits')
    if credits >= LIMIT:
        return
    with closing(sqlite3.connect(DB)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS purchases (created INTEGER, amount INTEGER, receipt TEXT)')
        # A pending entry blocks further payments until manually reconciled.
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM purchases WHERE receipt IS NULL OR created > unixepoch()-86400").fetchone():
            return
        rpc = 'https://sepolia.base.org'
        def call(method, params):
            return http.post(rpc, json={'jsonrpc':'2.0', 'id':1, 'method':method,
                                       'params':params}).raise_for_status().json()['result']
        if int(call('eth_chainId', []), 16) != 84532:
            raise ValueError('Wrong network')
        data = '0x70a08231' + wallet[2:].zfill(64)
        balance = int(call('eth_call', [{'to': TOKEN, 'data': data}, 'latest']), 16)
        url = base + '/topup'
        body = {'wallet': wallet}
        quote = http.post(url, json=body)
        if quote.status_code != 402:
            raise ValueError('Expected x402 challenge')
        amount, signature = authorize(quote.headers['payment-required'], account, recipient, balance)
        row = db.execute('INSERT INTO purchases VALUES(unixepoch(),?,NULL)', (amount,)).lastrowid
        db.commit()
        result = http.post(url, json=body, headers={'PAYMENT-SIGNATURE':signature})
        receipt = decode_payment_response_header(result.raise_for_status().headers['payment-response'])
        if not (receipt.success and receipt.network == NETWORK and receipt.transaction
                and receipt.payer and receipt.payer.lower() == wallet.lower()):
            raise ValueError('Check settlement manually')
        db.execute('UPDATE purchases SET receipt=? WHERE rowid=?', (receipt.transaction, row))
        db.commit()


if __name__ == '__main__':
    if os.getenv('ORBIT_TESTNET_SPEND') != 'yes':
        raise SystemExit('Testnet spending disabled')
    account = Account.from_key(os.environ['ORBIT_TESTNET_KEY'])
    if account.address != to_checksum_address(os.environ['ORBIT_ADDRESS']):
        raise SystemExit('Wallet mismatch')
    base = os.environ['ORBIT_PROVIDER'].rstrip('/')
    recipient = to_checksum_address(os.environ['ORBIT_PAYEE'])
    if not base.startswith('https://') or not int(recipient, 16):
        raise SystemExit('Invalid provider')
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as http:
        while True:
            monitor(http, base, account, recipient)
            time.sleep(300)
