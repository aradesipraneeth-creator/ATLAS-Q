import asyncio
import aiohttp
from aiohttp import web

BACKEND_HTTP = "http://127.0.0.1:8502"
BACKEND_WS = "ws://127.0.0.1:8502"

async def handle_robots(request):
    return web.Response(
        text="User-agent: *\nAllow: /\n",
        content_type="text/plain",
        charset="utf-8",
    )

async def handle_proxy(request):
    # WebSocket proxy for Streamlit live updates
    if request.headers.get("Upgrade", "").lower() == "websocket":
        ws_server = web.WebSocketResponse()
        await ws_server.prepare(request)
        target_url = BACKEND_WS + request.rel_url.raw_path_qs
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(target_url) as ws_client:
                async def forward(src, dst):
                    async for msg in src:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            await dst.send_str(msg.data)
                        elif msg.type == aiohttp.WSMsgType.BINARY:
                            await dst.send_bytes(msg.data)
                        elif msg.type == aiohttp.WSMsgType.CLOSE:
                            await dst.close()
                await asyncio.gather(
                    forward(ws_server, ws_client),
                    forward(ws_client, ws_server),
                    return_exceptions=True,
                )
        return ws_server

    # Standard HTTP proxy
    target_url = BACKEND_HTTP + request.rel_url.raw_path_qs
    headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
    body = await request.read()
    async with aiohttp.ClientSession() as session:
        async with session.request(request.method, target_url, headers=headers, data=body, allow_redirects=False) as resp:
            resp_body = await resp.read()
            resp_headers = {k: v for k, v in resp.headers.items() if k.lower() not in ("transfer-encoding", "content-encoding", "content-length")}
            return web.Response(status=resp.status, headers=resp_headers, body=resp_body)

app = web.Application()
app.router.add_get("/robots.txt", handle_robots)
app.router.add_route("*", "/{tail:.*}", handle_proxy)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=8500)
