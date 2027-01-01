"""py-cheema-api 1.5.0: a stream stops when its client leaves (stop_streams_on_disconnect in main.py)."""

import asyncio

from cheema_api_sample.core.events import broadcast
from cheema_api_sample.main import app


def test_the_order_event_stream_ends_when_its_client_leaves():
    sent = []

    async def main():
        left = asyncio.Event()
        request = [{"type": "http.request", "body": b"", "more_body": False}]

        async def receive():
            if request:
                return request.pop()
            await left.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/v2/orders/events",
            "query_string": b"",
            "headers": [(b"host", b"localhost")],
        }
        asyncio.get_running_loop().call_later(0.2, left.set)
        # Without the setting this waits for the next order, long after the client has gone.
        await asyncio.wait_for(app(scope, receive, send), 5)

    asyncio.run(main())
    assert sent[0]["status"] == 200
    assert broadcast.info()["subscribers"] == 0
