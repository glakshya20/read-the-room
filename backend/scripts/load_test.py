"""Usage: python scripts/load_test.py [url] [players]. Prints answer latency."""
import asyncio
import statistics
import sys
import time

import socketio

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
PLAYERS = int(sys.argv[2]) if len(sys.argv) > 2 else 96


async def connect():
    client = socketio.AsyncClient()
    await client.connect(URL, transports=["websocket"])
    return client


async def table(size: int) -> list[float]:
    clients = [await connect() for _ in range(size)]
    code = (await clients[0].call("create", {"name": "p0"}, timeout=30))["code"]
    for i, client in enumerate(clients[1:], 1):
        await client.call("join", {"name": f"p{i}", "code": code}, timeout=30)
    await clients[0].call("start", {}, timeout=30)

    async def answer(client):
        began = time.perf_counter()
        reply = await client.call("answer", {"choice": 0, "guess": 50}, timeout=30)
        assert reply.get("ok"), reply
        return (time.perf_counter() - began) * 1000

    times = await asyncio.gather(*(answer(c) for c in clients))
    for client in clients:
        await client.disconnect()
    return times


async def main():
    results = await asyncio.gather(*(table(8) for _ in range(PLAYERS // 8)))
    times = [t for result in results for t in result]
    p95 = statistics.quantiles(times, n=20)[-1]
    print(f"players={len(times)} median={statistics.median(times):.1f}ms p95={p95:.1f}ms")


asyncio.run(main())
