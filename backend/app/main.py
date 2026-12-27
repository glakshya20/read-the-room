import logging
import os
import time
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.game import GameError, Room, new_code
from app.limits import Bucket
from app.tournament import Tournament

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("room")

# Same origin in production. In development the Vite proxy keeps it same origin too.
# Messages here are tiny, so refuse anything large.
sio = socketio.AsyncServer(async_mode="asgi", max_http_buffer_size=4096)
api = FastAPI(title="Read the Room", docs_url=None, redoc_url=None, openapi_url=None)

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@api.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


@api.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Live rooms are held in memory for now, so a restart clears them.
rooms: dict[str, Room] = {}
seats: dict[str, tuple[str, str]] = {}  # socket id -> (room code, player id)
empty_since: dict[str, float] = {}
EMPTY_ROOM_SECONDS = 300
MAX_GAMES = 500
buckets: dict[str, Bucket] = {}
tournaments: dict[str, Tournament] = {}
watchers: dict[str, tuple[str, str]] = {}  # socket id -> (tournament code, id or "" for host)


async def publish(room: Room | Tournament) -> None:
    if isinstance(room, Tournament):
        await sio.emit("tournament", room.view(), room=f"t:{room.code}")
    else:
        await sio.emit("room", room.view(), room=room.code)


def taken() -> set:
    return rooms.keys() | tournaments.keys()


def check_capacity() -> None:
    if len(taken()) >= MAX_GAMES:
        raise GameError("The server is full. Try again later.")


async def watch(sid: str, t: Tournament, pid: str) -> dict:
    for old, seat in list(watchers.items()):
        if seat == (t.code, pid):
            del watchers[old]
            await sio.leave_room(old, f"t:{t.code}")
    watchers[sid] = (t.code, pid)
    await sio.enter_room(sid, f"t:{t.code}")
    token = t.entrants[pid].token if pid else t.token
    return {"code": t.code, "playerId": pid, "token": token}


async def seat_tables(t: Tournament) -> None:
    """Move every connected entrant to their current table."""
    rooms.update(t.tables)
    for sid, (code, pid) in list(watchers.items()):
        if code == t.code and (table := t.table_of(pid)):
            if sid in seats:
                await sio.leave_room(sid, seats[sid][0])
            await sit(sid, table, pid)
    for table in t.tables.values():
        await publish(table)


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
    return {"code": room.code, "playerId": pid, "token": room.players[pid].token}


def action(handler):
    """Register an event. The reply tells the phone whether it worked."""

    async def wrapped(sid, data=None):
        name, began = handler.__name__, time.monotonic()
        if not buckets.setdefault(sid, Bucket(updated=began)).allow(began):
            log.warning("event=%s sid=%s result=rate_limited", name, sid)
            return {"error": "Too many taps. Wait a moment."}
        try:
            room, extra = await handler(sid, data if isinstance(data, dict) else {})
            if isinstance(room, Room):
                room.tick(time.monotonic())
            await publish(room)
        except GameError as err:
            log.info("event=%s sid=%s result=rejected reason=%r", name, sid, str(err))
            return {"error": str(err)}
        except Exception:
            log.exception("event=%s sid=%s result=failed", name, sid)
            return {"error": "Something went wrong. Try again."}
        ms = (time.monotonic() - began) * 1000
        log.info("event=%s sid=%s result=ok ms=%.1f", name, sid, ms)
        return {"ok": True, **extra}

    sio.on(handler.__name__, wrapped)
    return wrapped


@action
async def create(sid, data):
    if sid in seats:
        raise GameError("You are already in a room.")
    check_capacity()
    room = Room(code=new_code(taken()))
    pid = room.join(data.get("name"))
    rooms[room.code] = room
    log.info("room created code=%s", room.code)
    return room, await sit(sid, room, pid)


@action
async def host(sid, data):
    if sid in seats or sid in watchers:
        raise GameError("You are already in a room.")
    check_capacity()
    t = Tournament(code=new_code(taken()))
    tournaments[t.code] = t
    return t, await watch(sid, t, "")


@action
async def join(sid, data):
    if sid in seats or sid in watchers:
        raise GameError("You are already in a room.")
    if t := tournaments.get(str(data.get("code", "")).strip().upper()):
        return t, await watch(sid, t, t.join(data.get("name")))
    room = find(data.get("code", ""))
    if room.managed:
        raise GameError("Join with the tournament code.")
    return room, await sit(sid, room, room.join(data.get("name")))


@action
async def resume(sid, data):
    if t := tournaments.get(str(data.get("code", "")).upper()):
        reply = await watch(sid, t, t.resume(data.get("token")))
        await seat_tables(t)
        return t, reply
    room = find(data.get("code", ""))
    return room, await sit(sid, room, room.resume(data.get("token")))


@action
async def start(sid, data):
    if sid in watchers:
        code, pid = watchers[sid]
        if pid:
            raise GameError("Only the host can start the tournament.")
        t = tournaments[code]
        t.start(time.monotonic(), taken())
        await seat_tables(t)
        return t, {}
    room, pid = seated(sid)
    if room.managed:
        raise GameError("The tournament runs this table.")
    room.start(pid, time.monotonic())
    return room, {}


@action
async def bots(sid, data):
    """Fill a lobby with demo players, so one person can try the whole game."""
    if sid in watchers:
        code, pid = watchers[sid]
        t = tournaments[code]
        if pid or t.state != "lobby":
            raise GameError("Only the host can add bots before the start.")
        for _ in range(max(0, 9 - len(t.entrants))):
            t.add_bot()
        return t, {}
    room, pid = seated(sid)
    if pid != room.host_id or room.state != "lobby" or room.managed:
        raise GameError("Only the host can add bots in the lobby.")
    for _ in range(max(0, 3 - len(room.players))):
        room.add_bot()
    return room, {}


@action
async def again(sid, data):
    code, pid = watchers.get(sid, ("", ""))
    t = tournaments.get(code)
    if t is None or pid:
        raise GameError("Only the host can restart the tournament.")
    old = set(t.tables)
    t.restart()
    for player_sid, (room_code, _) in list(seats.items()):
        if room_code in old:
            del seats[player_sid]
            await sio.leave_room(player_sid, room_code)
    for room_code in old:
        rooms.pop(room_code, None)
    return t, {}


@action
async def answer(sid, data):
    room, pid = seated(sid)
    room.answer(pid, data.get("choice"), data.get("guess"), time.monotonic())
    return room, {}


@action
async def leave(sid, data):
    if sid in watchers:
        code, pid = watchers.pop(sid)
        t = tournaments[code]
        t.leave(pid)
        if sid in seats:
            await sio.leave_room(sid, seats.pop(sid)[0])
        await sio.leave_room(sid, f"t:{code}")
        return t, {}
    room, pid = seated(sid)
    room.leave(pid)
    del seats[sid]
    await sio.leave_room(sid, room.code)
    return room, {}


@sio.event
async def disconnect(sid, *args):
    buckets.pop(sid, None)
    tcode, tpid = watchers.pop(sid, ("", ""))
    if tcode in tournaments:
        tournaments[tcode].set_online(tpid, time.monotonic())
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
                    if room.managed:
                        for t in tournaments.values():
                            if code in t.tables:
                                await publish(t)
                if room.managed:
                    continue  # removed with its tournament
                if any(p.left_at is None and not p.bot for p in room.players.values()):
                    empty_since.pop(code, None)
                elif now - empty_since.setdefault(code, now) >= EMPTY_ROOM_SECONDS:
                    del rooms[code], empty_since[code]
            except Exception:
                log.exception("tick failed code=%s", code)
        for code, t in list(tournaments.items()):
            try:
                old = set(t.tables)
                if t.tick(now, taken()):
                    if set(t.tables) != old:
                        for table in old:
                            rooms.pop(table, None)
                        await seat_tables(t)
                    await publish(t)
                if any(c == code for c, _ in watchers.values()):
                    empty_since.pop(code, None)
                elif now - empty_since.setdefault(code, now) >= EMPTY_ROOM_SECONDS:
                    for table in t.tables:
                        rooms.pop(table, None)
                    del tournaments[code], empty_since[code]
            except Exception:
                log.exception("tournament tick failed code=%s", code)


async def startup() -> None:
    sio.start_background_task(clock)


static = Path(os.getenv("STATIC_DIR", "static"))
if static.is_dir():
    api.mount("/", StaticFiles(directory=static, html=True), name="web")

app = socketio.ASGIApp(sio, api, on_startup=startup)
