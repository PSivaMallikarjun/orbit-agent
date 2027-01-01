import os
import unittest
from unittest.mock import patch

from eth_account import Account
from fastapi.testclient import TestClient
from x402.http import HTTPFacilitatorClient
from x402.http.utils import decode_payment_required_header, encode_payment_required_header
from x402.schemas.responses import SupportedResponse

from compute import authorize
from paid import create_app, NETWORK


class Payments(unittest.TestCase):
    def test_challenge(self):
        wallet = Account.create()
        facilitator = HTTPFacilitatorClient({'url':'https://example.invalid'})
        supported = SupportedResponse(kinds=[dict(x402_version=2, scheme='exact', network=NETWORK)])
        with patch.dict(os.environ, ORBIT_ADDRESS=wallet.address), patch.object(
                facilitator, 'get_supported', return_value=supported):
            app = create_app(facilitator)
            with TestClient(app) as client:
                response = client.post('/summary', json={'text':'Hello world.'})
        self.assertEqual(response.status_code, 402)
        offer = decode_payment_required_header(response.headers['payment-required'])
        item = offer.accepts[0]
        self.assertEqual(item.amount, '500000')
        self.assertEqual(item.pay_to.lower(), wallet.address.lower())
        payer = Account.create()
        def sign(balance=600000):
            return authorize(encode_payment_required_header(offer), payer, wallet.address, balance)
        with self.assertRaises(ValueError):
            sign()
        item.amount = '100000'
        with self.assertRaises(ValueError):
            sign(599999)
        self.assertTrue(sign()[1])
        item.network = 'eip155:8453'
        with self.assertRaises(ValueError):
            sign()

    def test_monitor_restart(self):
        import tempfile
        import httpx
        from compute import monitor, TOKEN
        from x402.schemas.payments import PaymentRequired
        from x402.schemas.responses import SettleResponse
        from x402.http.utils import encode_payment_response_header

        payer = Account.create()
        recipient = Account.create().address
        offer = PaymentRequired(x402_version=2, accepts=[dict(
            scheme='exact', network=NETWORK, asset=TOKEN, amount='100000',
            pay_to=recipient, max_timeout_seconds=60, extra={'name':'USDC','version':'2'})])
        payments = []

        def handle(request):
            if request.url.path == '/credits':
                return httpx.Response(200, json={'remaining_micro_usdc':0})
            if request.url.host == 'sepolia.base.org':
                value = 84532 if b'eth_chainId' in request.content else 600000
                return httpx.Response(200, json={'result':hex(value)})
            if 'payment-signature' not in request.headers:
                return httpx.Response(402, headers={'payment-required':encode_payment_required_header(offer)})
            payments.append(True)
            receipt = SettleResponse(success=True, network=NETWORK, payer=payer.address, transaction='test')
            return httpx.Response(200, headers={'payment-response':encode_payment_response_header(receipt)})

        with tempfile.TemporaryDirectory() as folder, patch('compute.DB', folder+'/db'):
            for _ in range(2):
                with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                    monitor(client, 'https://example.invalid', payer, recipient)
        self.assertEqual(len(payments), 1)

    def test_revenue_funded_inference(self):
        import tempfile
        import httpx
        from compute import TOKEN
        from inference import enhance, TRANSFER
        from x402.schemas.payments import PaymentRequired
        from x402.schemas.responses import SettleResponse
        from x402.http.utils import encode_payment_response_header

        account = Account.create()
        payee = Account.create().address
        tx = '0x'+'a'*64
        settings = dict(ORBIT_INFERENCE_KEY=account.key.hex(), ORBIT_ADDRESS=account.address,
                        ORBIT_MODEL='test', ORBIT_INFERENCE_URL='https://example.invalid/chat',
                        ORBIT_INFERENCE_PAYEE=payee)
        transfer = dict(address=TOKEN, topics=[TRANSFER, '0x0', '0x'+account.address[2:].zfill(64)],
                        data=hex(500000))
        offer = PaymentRequired(x402_version=2, accepts=[dict(
            scheme='exact', network=NETWORK, asset=TOKEN, amount='50000',
            pay_to=payee, max_timeout_seconds=60, extra={'name':'USDC','version':'2'})])
        payments = []

        def handle(request):
            if request.url.host == 'sepolia.base.org':
                result = hex(600000)
                if b'eth_chainId' in request.content:
                    result = hex(84532)
                if b'eth_getTransactionReceipt' in request.content:
                    result = dict(status='0x1', logs=[transfer])
                return httpx.Response(200, json={'result':result})
            if 'payment-signature' not in request.headers:
                return httpx.Response(402, headers={'payment-required':encode_payment_required_header(offer)})
            payments.append(True)
            receipt = SettleResponse(success=True, network=NETWORK, payer=account.address, transaction='test')
            return httpx.Response(200, headers={'payment-response':encode_payment_response_header(receipt)},
                                  json={'choices':[{'message':{'content':'AI output'}}]})

        with tempfile.TemporaryDirectory() as folder, patch('inference.DB', folder+'/db'), patch.dict(os.environ, settings):
            with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                self.assertEqual(enhance(client, NETWORK, tx, 'Document'), 'AI output')
                with self.assertRaisesRegex(ValueError, 'duplicate'):
                    enhance(client, NETWORK, tx, 'Replay')
                transfer['data'] = '0x1'
                with self.assertRaisesRegex(ValueError, 'No matching'):
                    enhance(client, NETWORK, '0x'+'b'*64, 'Underpaid')
        self.assertEqual(len(payments), 1)
