"""Public summary API. Optional inference requires a dedicated signing account."""
import os
import logging
import httpx
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from x402.http.utils import decode_payment_response_header
from inference import enhance, MAIN

from eth_utils import to_checksum_address
from fastapi import Request, FastAPI, HTTPException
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
    network = os.getenv('ORBIT_NETWORK', NETWORK)
    if network not in (NETWORK, MAIN):
        raise ValueError('Unsupported chain')
    url = os.environ['ORBIT_FACILITATOR'] if network == MAIN else 'https://x402.org/facilitator'
    if not url.startswith('https://'):
        raise ValueError('HTTPS facilitator required')
    facilitator = facilitator or HTTPFacilitatorClient({'url': url})
    server = x402ResourceServer(facilitator)
    server.register(network, ExactEvmServerScheme())
    routes = {'POST /summary': {'accepts': {
        'scheme': 'exact', 'network': network, 'price': '$0.50', 'payTo': wallet,
    }}}
    app = FastAPI()
    app.middleware('http')(payment_middleware(routes, server))

    @app.middleware('http')
    async def after_payment(request, call_next):
        response = await call_next(request)
        header = response.headers.get('payment-response')
        if (not header or response.status_code != 200 or not hasattr(request.state, 'document')
                or os.getenv('ORBIT_INFERENCE_SPEND') != network):
            return response
        try:
            payment = decode_payment_response_header(header)
            if payment.success and payment.network == network:
                with httpx.Client(timeout=10, trust_env=False) as http:
                    output = await run_in_threadpool(enhance, http, network, payment.transaction,
                                                     request.state.document)
                headers = dict(response.headers)
                headers.pop('content-length', None)
                return JSONResponse({'summary':output, 'engine':'remote'}, headers=headers)
        except Exception as exc:
            logging.warning('Local fallback after %s', type(exc).__name__)
        return response

    @app.post('/summary')
    def summary(doc: Document, request: Request):
        request.state.document = doc.text
        output = summarize(doc.text)
        if not output:
            raise HTTPException(422, 'No sentences')
        return {'summary': output, 'engine':'local'}

    return app
