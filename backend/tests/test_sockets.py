"""Integration test: a real server and real Socket.IO clients."""
import asyncio

import socketio
import uvicorn
from fastapi.testclient import TestClient

from app.main import api, app

URL = "http://127.0.0.1:8799"


async def scenario():
    server = uvicorn.Server(uvicorn.Config(app, port=8799, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    clients = [socketio.AsyncClient() for _ in range(3)]
    for client in clients:
        await client.connect(URL, transports=["websocket"])
    host, b, c = clients
    code = (await host.call("create", {"name": "A"}))["code"]
    assert (await b.call("join", {"name": "B", "code": code}))["ok"]
    assert "error" in await c.call("join", {"name": "b", "code": code})
    assert (await c.call("join", {"name": "C", "code": code}))["ok"]
    assert "error" in await b.call("start", {})
    assert (await host.call("start", {}))["ok"]
    for client in clients:
        assert (await client.call("answer", {"choice": 0, "guess": 50}))["ok"]
    for client in clients:
        await client.disconnect()
    server.should_exit = True
    await task


def test_full_round_over_sockets():
    asyncio.run(asyncio.wait_for(scenario(), 20))


def test_security_headers_and_no_api_docs():
    client = TestClient(api)
    assert "Content-Security-Policy" in client.get("/api/health").headers
    assert client.get("/docs").status_code == 404
