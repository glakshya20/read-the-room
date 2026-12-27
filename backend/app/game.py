"""Pure game rules: no sockets, no I/O, so they are easy to test."""
import random
import secrets
import time
from dataclasses import dataclass, field

MIN_PLAYERS, MAX_PLAYERS = 3, 8
ROUNDS, QUESTION_SECONDS, REVEAL_SECONDS = 5, 30, 8
GRACE_SECONDS, LOBBY_DROP_SECONDS = 10, 60
QUESTIONS = [
    ("Meetings", "Morning", "Afternoon"),
    ("Work fuel", "Chai", "Coffee"),
    ("Best Friday", "Work from home", "Team lunch in office"),
    ("A tricky question", "Message me", "Call me"),
    ("Desk style", "Spotless", "Organised chaos"),
    ("Team outing", "Indoor games", "Outdoor trip"),
    ("Lunch", "Bring from home", "Order in"),
    ("Updates", "Stand-up call", "Written note"),
    ("Commute music", "Songs", "Podcasts"),
    ("Deadlines", "Finish early", "Last-minute sprint"),
]


class GameError(Exception):
    pass


@dataclass
class Player:
    name: str
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))  # private
    score: int = 0
    left_at: float | None = None  # None while connected
    think: float = 0  # total answer time, used to break ties
    bot: bool = False  # demo player that answers by itself


@dataclass
class Room:
    code: str
    host_id: str = ""
    players: dict[str, Player] = field(default_factory=dict)
    state: str = "lobby"  # lobby -> (question -> reveal) x ROUNDS -> finished
    round: int = 0
    deadline: float = 0
    managed: bool = False  # True for tournament tables, which the server starts
    answers: dict[str, tuple[int, int]] = field(default_factory=dict)  # id -> (choice, guess)
    result: dict | None = None
    deck: list = field(default_factory=lambda: random.sample(QUESTIONS, len(QUESTIONS)))

    def join(self, name: object) -> str:
        name = name.strip() if isinstance(name, str) else ""
        if not 1 <= len(name) <= 16:
            raise GameError("Enter a name of 1 to 16 characters.")
        if len(self.players) >= MAX_PLAYERS:
            raise GameError("This room is full.")
        if any(p.name.lower() == name.lower() for p in self.players.values()):
            raise GameError("That name is taken in this room.")
        pid = secrets.token_hex(4)
        self.players[pid] = Player(name)
        self.host_id = self.host_id or pid
        return pid

    def add_bot(self) -> None:
        number = 1
        while any(p.name == f"Bot {number}" for p in self.players.values()):
            number += 1
        pid = self.join(f"Bot {number}")
        self.players[pid].bot = True

    def resume(self, token: object) -> str:
        for pid, player in self.players.items():
            if player.token == token:
                player.left_at = None
                return pid
        raise GameError("Your seat has expired. Join again.")

    def start(self, pid: str, now: float) -> None:
        if pid != self.host_id:
            raise GameError("Only the host can start the match.")
        if self.state not in ("lobby", "finished"):
            raise GameError("A match is already running.")
        if sum(p.left_at is None for p in self.players.values()) < MIN_PLAYERS:
            raise GameError(f"You need at least {MIN_PLAYERS} players.")
        self.begin(now)

    def begin(self, now: float) -> None:
        for player in self.players.values():
            player.score, player.think = 0, 0
        self.deck = random.sample(QUESTIONS, len(QUESTIONS))
        self.round = 0
        self._ask(now)

    def _ask(self, now: float) -> None:
        self.round += 1
        self.state, self.answers, self.result = "question", {}, None
        self.deadline = now + QUESTION_SECONDS

    def answer(self, pid: str, choice: object, guess: object, now: float) -> None:
        if self.state != "question" or pid not in self.players or now >= self.deadline:
            raise GameError("You can't answer right now.")
        if type(choice) is not int or choice not in (0, 1):
            raise GameError("Pick one of the two options.")
        if type(guess) is not int or not 0 <= guess <= 100:
            raise GameError("Guess a number from 0 to 100.")
        if pid not in self.answers:  # repeat taps change nothing
            self.answers[pid] = (choice, guess)
            self.players[pid].think += now - (self.deadline - QUESTION_SECONDS)

    def _reveal(self, now: float) -> None:
        picked_a = sum(choice == 0 for choice, _ in self.answers.values())
        percent = round(100 * picked_a / len(self.answers)) if self.answers else None
        rows = []
        for pid, player in self.players.items():
            if pid not in self.answers:
                player.think += QUESTION_SECONDS
        for pid, (_, guess) in self.answers.items():
            points = 100 - abs(guess - percent)
            self.players[pid].score += points
            rows.append({"id": pid, "guess": guess, "points": points})
        self.state, self.result = "reveal", {"percentA": percent, "rows": rows}
        self.deadline = now + REVEAL_SECONDS

    def _everyone_answered(self, now: float) -> bool:
        # A player who just dropped is still waited for, so a refresh costs nothing.
        expected = [
            pid
            for pid, p in self.players.items()
            if p.left_at is None or now - p.left_at < GRACE_SECONDS
        ]
        return bool(expected) and all(pid in self.answers for pid in expected)

    def tick(self, now: float) -> bool:
        """Advance anything that depends on time. True if the room changed."""
        before = (self.state, self.round, self.host_id, len(self.players))
        answered = len(self.answers)
        if self.state == "question" and self.deadline - now <= QUESTION_SECONDS - 3:
            for pid, p in self.players.items():
                if p.bot and pid not in self.answers:
                    self.answer(pid, random.randint(0, 1), random.randint(20, 80), now)
        if self.state == "lobby":
            for pid, p in list(self.players.items()):
                if p.left_at is not None and now - p.left_at >= LOBBY_DROP_SECONDS:
                    self.leave(pid)
        host = self.players.get(self.host_id)
        if host is None or (host.left_at is not None and now - host.left_at >= GRACE_SECONDS):
            online = [i for i, p in self.players.items() if p.left_at is None and not p.bot]
            self.host_id = online[0] if online else self.host_id
        if self.state == "question" and (now >= self.deadline or self._everyone_answered(now)):
            self._reveal(now)
        elif self.state == "reveal" and now >= self.deadline:
            if self.round >= ROUNDS:
                self.state = "finished"
            else:
                self._ask(now)
        after = (self.state, self.round, self.host_id, len(self.players))
        return before != after or answered != len(self.answers)

    def leave(self, pid: str) -> None:
        self.players.pop(pid, None)
        self.answers.pop(pid, None)
        if pid == self.host_id:
            self.host_id = next((i for i, p in self.players.items() if not p.bot), "")

    def view(self, now: float | None = None) -> dict:
        """What phones may see. Choices and tokens are never included."""
        now = time.monotonic() if now is None else now
        question = None
        if self.round:
            title, a, b = self.deck[self.round - 1]
            question = {"title": title, "a": a, "b": b}
        return {
            "code": self.code,
            "hostId": self.host_id,
            "state": self.state,
            "round": self.round,
            "rounds": ROUNDS,
            "secondsLeft": max(0, round(self.deadline - now)),
            "question": question,
            "result": self.result,
            "players": [
                {
                    "id": i,
                    "name": p.name,
                    "score": p.score,
                    "answered": i in self.answers,
                    "online": p.left_at is None,
                }
                for i, p in self.players.items()
            ],
        }


def new_code(taken: object) -> str:
    while True:
        code = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(4))
        if code not in taken:
            return code
