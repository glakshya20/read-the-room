import logging
import os
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.game import GameError, Room, new_code

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("room")

# Same origin in production. In development the Vite proxy keeps it same origin too.
sio = socketio.AsyncServer(async_mode="asgi")
api = FastAPI(title="Read the Room")


@api.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Live rooms are held in memory for now, so a restart clears them.
rooms: dict[str, Room] = {}
seats: dict[str, str] = {}  # socket id -> room code


async def publish(room: Room) -> None:
    await sio.emit("room", room.view(), room=room.code)


def seated(sid: str) -> Room:
    room = rooms.get(seats.get(sid, ""))
    if room is None:
        raise GameError("Join a room first.")
    return room


async def enter(sid: str, room: Room, name: object) -> None:
    if sid in seats:
        raise GameError("You are already in a room.")
    room.join(sid, name)
    rooms[room.code], seats[sid] = room, room.code
    await sio.enter_room(sid, room.code)


def action(handler):
    """Register an event. The reply tells the phone whether it worked."""

    async def wrapped(sid, data=None):
        try:
            room = await handler(sid, data if isinstance(data, dict) else {})
        except GameError as err:
            return {"error": str(err)}
        await publish(room)
        return {"ok": True}

    sio.on(handler.__name__, wrapped)
    return wrapped


@action
async def create(sid, data):
    room = Room(code=new_code(rooms), host_id=sid)
    await enter(sid, room, data.get("name"))
    log.info("room created code=%s", room.code)
    return room


@action
async def join(sid, data):
    room = rooms.get(str(data.get("code", "")).strip().upper())
    if room is None:
        raise GameError("No room with that code.")
    await enter(sid, room, data.get("name"))
    return room


@action
async def start(sid, data):
    room = seated(sid)
    room.start(sid)
    return room


@action
async def answer(sid, data):
    room = seated(sid)
    room.answer(sid, data.get("choice"), data.get("guess"))
    return room


@action
async def reveal(sid, data):
    room = seated(sid)
    if sid != room.host_id or room.state != "question":
        raise GameError("Only the host can end a running round.")
    room.reveal()
    return room


@sio.event
async def disconnect(sid, *args):
    room = rooms.get(seats.pop(sid, ""))
    if room is None:
        return
    room.leave(sid)
    if room.players:
        await publish(room)
    else:
        del rooms[room.code]


static = Path(os.getenv("STATIC_DIR", "static"))
if static.is_dir():
    api.mount("/", StaticFiles(directory=static, html=True), name="web")

app = socketio.ASGIApp(sio, api)
