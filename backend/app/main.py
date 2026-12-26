import logging
import os
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("room")

# Same origin in production. In development the Vite proxy keeps it same origin too.
sio = socketio.AsyncServer(async_mode="asgi")
api = FastAPI(title="Read the Room")


@api.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@sio.event
async def connect(sid, environ, auth=None):
    log.info("connected sid=%s", sid)


@sio.event
async def disconnect(sid, *args):
    log.info("disconnected sid=%s", sid)


static = Path(os.getenv("STATIC_DIR", "static"))
if static.is_dir():
    api.mount("/", StaticFiles(directory=static, html=True), name="web")

app = socketio.ASGIApp(sio, api)
