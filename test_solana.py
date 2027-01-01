import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
import solana_agent as agent
import research


class OperatorTests(unittest.TestCase):
    def test_wallet(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, 'PRIVATE', Path(folder)), patch.dict(
                agent.os.environ, ORBIT_SOLANA_ADDRESS=''):
            wallet = agent.create_wallet()
            self.assertEqual(agent.address(), wallet['address'])
            self.assertEqual((Path(folder)/'solana.json').stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                agent.create_wallet()

    def test_earnings_address(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, 'PRIVATE', Path(folder)):
            agent.save_private('peer.json', dict(deviceId='demo', jwt='fake'))
            with httpx.Client(transport=httpx.MockTransport(
                    lambda req: httpx.Response(200, json=dict(walletAddress='other')))) as client:
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    agent.earnings(client, 'mine')

    def test_wrong_quote(self):
        def handle(req):
            self.assertEqual(req.method, 'GET')
            if req.url.path.endswith('pricing'):
                return httpx.Response(200,json=dict(currency='USD',gb=dict(quote=dict(gb=1,totalUsd=1))))
            if req.url.path.endswith('stock'):
                return httpx.Response(200,json=dict(pools=dict(peer=dict(us=1))))
            return httpx.Response(402,json=dict(error='Payment required to access this resource',
                accepts=[dict(network='solana',asset=agent.USDC,scheme='exact',resource=agent.POOL,
                              maxAmountRequired='2000000')]))
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaisesRegex(ValueError, 'disagreement'):
                agent.quote(client)

    def test_model_cannot_choose_arbitrary_url(self):
        with patch.object(research,'ask',return_value='https://example.invalid'):
            with self.assertRaises(ValueError):
                research.research(None,None,'question')
