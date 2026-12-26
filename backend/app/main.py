import logging
import os
import time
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
seats: dict[str, tuple[str, str]] = {}  # socket id -> (room code, player id)
empty_since: dict[str, float] = {}
EMPTY_ROOM_SECONDS = 300


async def publish(room: Room) -> None:
    await sio.emit("room", room.view(), room=room.code)


def seated(sid: str) -> tuple[Room, str]:
    code, pid = seats.get(sid, ("", ""))
    room = rooms.get(code)
    if room is None or pid not in room.players:
        raise GameError("Join a room first.")
    return room, pid


def find(code: object) -> Room:
    room = rooms.get(str(code).strip().upper())
    if room is None:
        raise GameError("No room with that code.")
    return room


async def sit(sid: str, room: Room, pid: str) -> dict:
    # One live socket per seat: forget any older one left over from a refresh.
    for old, seat in list(seats.items()):
        if seat == (room.code, pid):
            del seats[old]
            await sio.leave_room(old, room.code)
    seats[sid] = (room.code, pid)
    await sio.enter_room(sid, room.code)
    return {"playerId": pid, "token": room.players[pid].token}


def action(handler):
    """Register an event. The reply tells the phone whether it worked."""

    async def wrapped(sid, data=None):
        try:
            room, extra = await handler(sid, data if isinstance(data, dict) else {})
        except GameError as err:
            return {"error": str(err)}
        room.tick(time.monotonic())
        await publish(room)
        return {"ok": True, **extra}

    sio.on(handler.__name__, wrapped)
    return wrapped


@action
async def create(sid, data):
    if sid in seats:
        raise GameError("You are already in a room.")
    room = Room(code=new_code(rooms))
    pid = room.join(data.get("name"))
    rooms[room.code] = room
    log.info("room created code=%s", room.code)
    return room, await sit(sid, room, pid)


@action
async def join(sid, data):
    if sid in seats:
        raise GameError("You are already in a room.")
    room = find(data.get("code", ""))
    return room, await sit(sid, room, room.join(data.get("name")))


@action
async def resume(sid, data):
    room = find(data.get("code", ""))
    return room, await sit(sid, room, room.resume(data.get("token")))


@action
async def start(sid, data):
    room, pid = seated(sid)
    room.start(pid, time.monotonic())
    return room, {}


@action
async def answer(sid, data):
    room, pid = seated(sid)
    room.answer(pid, data.get("choice"), data.get("guess"), time.monotonic())
    return room, {}


@action
async def leave(sid, data):
    room, pid = seated(sid)
    room.leave(pid)
    del seats[sid]
    await sio.leave_room(sid, room.code)
    return room, {}


@sio.event
async def disconnect(sid, *args):
    code, pid = seats.pop(sid, ("", ""))
    room = rooms.get(code)
    if room and pid in room.players:
        room.players[pid].left_at = time.monotonic()
        await publish(room)


async def clock() -> None:
    while True:
        await sio.sleep(0.5)
        now = time.monotonic()
        for code, room in list(rooms.items()):
            try:
                if room.tick(now):
                    await publish(room)
                if any(p.left_at is None for p in room.players.values()):
                    empty_since.pop(code, None)
                elif now - empty_since.setdefault(code, now) >= EMPTY_ROOM_SECONDS:
                    del rooms[code], empty_since[code]
            except Exception:
                log.exception("tick failed code=%s", code)


async def startup() -> None:
    sio.start_background_task(clock)


static = Path(os.getenv("STATIC_DIR", "static"))
if static.is_dir():
    api.mount("/", StaticFiles(directory=static, html=True), name="web")

app = socketio.ASGIApp(sio, api, on_startup=startup)
