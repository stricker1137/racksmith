from time import monotonic

from starlette.responses import JSONResponse


class BodyLimit:
    def __init__(self, app, max_bytes):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        data = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            data.extend(message.get("body", b""))
            if len(data) > self.max_bytes:
                await JSONResponse({"detail": "The request exceeds the supported size."}, status_code=413)(scope, receive, send)
                return
            if not message.get("more_body"):
                break

        async def replay():
            if data is None:
                return await receive()
            return consume()

        def consume():
            nonlocal data
            event = {"type": "http.request", "body": bytes(data), "more_body": False}
            data = None
            return event

        await self.app(scope, replay, send)


class ExportRateLimit:
    """Fixed-window quotas bounded in both time and the number of client records."""

    def __init__(self, per_minute):
        self.per_minute = per_minute
        self.window = -1
        self.clients = {}
        self.total = 0

    def allow(self, address):
        window = int(monotonic() // 60)
        if window != self.window:
            self.window = window
            self.clients.clear()
            self.total = 0
        count = self.clients.get(address, 0)
        if count >= self.per_minute or self.total >= self.per_minute * 20:
            return False
        self.clients[address] = count + 1
        self.total += 1
        return True
