"""Public summary API. This process only needs a receiving address."""
import os

from eth_utils import to_checksum_address
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from x402 import x402ResourceServer
from x402.http import HTTPFacilitatorClient
from x402.http.middleware.fastapi import payment_middleware
from x402.mechanisms.evm.exact import ExactEvmServerScheme

from agent import summarize

NETWORK = 'eip155:84532'


class Document(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def create_app(facilitator=None):
    wallet = to_checksum_address(os.environ['ORBIT_ADDRESS'])
    if not int(wallet, 16):
        raise ValueError('Invalid wallet')
    facilitator = facilitator or HTTPFacilitatorClient({'url': 'https://x402.org/facilitator'})
    server = x402ResourceServer(facilitator)
    server.register(NETWORK, ExactEvmServerScheme())
    routes = {'POST /summary': {'accepts': {
        'scheme': 'exact', 'network': NETWORK, 'price': '$0.50', 'payTo': wallet,
    }}}
    app = FastAPI()
    app.middleware('http')(payment_middleware(routes, server))

    @app.post('/summary')
    def summary(doc: Document):
        output = summarize(doc.text)
        if not output:
            raise HTTPException(422, 'No sentences')
        return {'summary': output}

    return app
