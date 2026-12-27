"""Tournament rules: split into tables, take the top two, repeat until a final."""
import math
import random
import secrets
import time
from dataclasses import dataclass, field

from app.game import MAX_PLAYERS, MIN_PLAYERS, GameError, Player, Room, new_code

MAX_ENTRANTS, ADVANCE, BREAK_SECONDS = 200, 2, 10


def split(ids: list[str]) -> list[list[str]]:
    """As few tables as possible, with sizes differing by at most one."""
    count = math.ceil(len(ids) / MAX_PLAYERS)
    return [ids[i::count] for i in range(count)]


def ranking(table: Room) -> list[str]:
    """Highest score first. Ties go to the faster total answer time, then chance."""
    p = table.players
    return sorted(p, key=lambda i: (-p[i].score, p[i].think, random.random()))


@dataclass
class Tournament:
    code: str
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))  # organiser
    entrants: dict[str, Player] = field(default_factory=dict)
    tables: dict[str, Room] = field(default_factory=dict)
    through: set = field(default_factory=set)
    state: str = "lobby"  # lobby -> playing -> finished
    stage: int = 0
    champion: str = ""
    break_until: float | None = None

    def join(self, name: object) -> str:
        name = name.strip() if isinstance(name, str) else ""
        if self.state != "lobby":
            raise GameError("This tournament has already started.")
        if not 1 <= len(name) <= 16:
            raise GameError("Enter a name of 1 to 16 characters.")
        if len(self.entrants) >= MAX_ENTRANTS:
            raise GameError("This tournament is full.")
        if any(p.name.lower() == name.lower() for p in self.entrants.values()):
            raise GameError("That name is taken.")
        pid = secrets.token_hex(4)
        self.entrants[pid] = Player(name)
        return pid

    def add_bot(self) -> None:
        number = 1
        while any(p.name == f"Bot {number}" for p in self.entrants.values()):
            number += 1
        pid = self.join(f"Bot {number}")
        self.entrants[pid].bot = True

    def resume(self, token: object) -> str:
        if token == self.token:
            return ""
        for pid, player in self.entrants.items():
            if player.token == token:
                self.set_online(pid, None)
                return pid
        raise GameError("Your seat has expired. Join again.")

    def table_of(self, pid: str) -> Room | None:
        return next((t for t in self.tables.values() if pid in t.players), None)

    def set_online(self, pid: str, left_at: float | None) -> None:
        for player in (self.entrants.get(pid), getattr(self.table_of(pid), "players", {}).get(pid)):
            if player:
                player.left_at = left_at

    def leave(self, pid: str) -> None:
        if table := self.table_of(pid):
            table.leave(pid)
        self.entrants.pop(pid, None)

    def start(self, now: float, taken: set) -> None:
        if self.state != "lobby":
            raise GameError("The tournament has already started.")
        if len(self.entrants) < MIN_PLAYERS:
            raise GameError(f"You need at least {MIN_PLAYERS} players.")
        self.state = "playing"
        ids = list(self.entrants)
        random.shuffle(ids)
        self._deal(ids, now, taken)

    def _deal(self, ids: list[str], now: float, taken: set) -> None:
        self.stage, self.tables, self.through, self.break_until = self.stage + 1, {}, set(), None
        for members in split(ids):
            code = new_code(taken | self.tables.keys() | {self.code})
            players = {
                i: Player(self.entrants[i].name, self.entrants[i].token,
                          left_at=self.entrants[i].left_at, bot=self.entrants[i].bot)
                for i in members
            }
            table = Room(code=code, players=players, managed=True)
            table.begin(now)
            self.tables[code] = table

    def tick(self, now: float, taken: set) -> bool:
        """Call after the tables have ticked. True if the tournament moved on."""
        if self.state != "playing":
            return False
        if any(t.state != "finished" and t.players for t in self.tables.values()):
            return False
        final = len(self.tables) == 1
        if self.break_until is None:
            self.break_until = now + BREAK_SECONDS
            keep = 1 if final else ADVANCE
            self.through = {i for t in self.tables.values() for i in ranking(t)[:keep]}
            if final:
                self.state = "finished"
                self.champion = next((self.entrants[i].name for i in self.through), "")
            return True
        if now < self.break_until:
            return False
        self._deal([i for i in self.through if i in self.entrants], now, taken)
        if not self.tables:
            self.state = "finished"
        return True

    def restart(self) -> None:
        """Same code and same people, ready for another tournament."""
        if self.state != "finished":
            raise GameError("The tournament is still running.")
        self.state, self.stage, self.champion = "lobby", 0, ""
        self.tables, self.through, self.break_until = {}, set(), None

    def view(self) -> dict:
        now = time.monotonic()
        return {
            "code": self.code,
            "state": self.state,
            "stage": self.stage,
            "champion": self.champion,
            "names": [p.name for p in self.entrants.values()],
            "tables": [
                {
                    "code": t.code,
                    "done": t.state == "finished",
                    "round": t.round,
                    "secondsLeft": max(0, round(t.deadline - now)),
                    "players": [
                        {"id": i, "name": p.name, "score": p.score, "through": i in self.through}
                        for i, p in sorted(t.players.items(), key=lambda kv: -kv[1].score)
                    ],
                }
                for t in self.tables.values()
            ],
        }
