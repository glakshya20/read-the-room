"""Pure game rules: no sockets, no I/O, so they are easy to test."""
import random
import secrets
from dataclasses import dataclass, field

MIN_PLAYERS, MAX_PLAYERS = 2, 8  # 2 for testing; the final rules use 3
QUESTIONS = [
    ("Meetings", "Morning", "Afternoon"),
    ("Work fuel", "Chai", "Coffee"),
    ("Best Friday", "Work from home", "Team lunch in office"),
    ("A tricky question", "Message me", "Call me"),
    ("Desk style", "Spotless", "Organised chaos"),
    ("Team outing", "Indoor games", "Outdoor trip"),
]


class GameError(Exception):
    pass


@dataclass
class Player:
    name: str
    score: int = 0


@dataclass
class Room:
    code: str
    host_id: str
    players: dict[str, Player] = field(default_factory=dict)
    state: str = "lobby"  # lobby -> question -> reveal
    round: int = 0
    answers: dict[str, tuple[int, int]] = field(default_factory=dict)  # id -> (choice, guess)
    result: dict | None = None
    deck: list = field(default_factory=lambda: random.sample(QUESTIONS, len(QUESTIONS)))

    def join(self, pid: str, name: object) -> None:
        name = name.strip() if isinstance(name, str) else ""
        if not 1 <= len(name) <= 16:
            raise GameError("Enter a name of 1 to 16 characters.")
        if self.state == "question":
            raise GameError("A round is in progress. Try again after the reveal.")
        if len(self.players) >= MAX_PLAYERS:
            raise GameError("This room is full.")
        if any(p.name.lower() == name.lower() for p in self.players.values()):
            raise GameError("That name is taken in this room.")
        self.players[pid] = Player(name)

    def start(self, pid: str) -> None:
        if pid != self.host_id:
            raise GameError("Only the host can start a round.")
        if self.state == "question":
            raise GameError("A round is already running.")
        if len(self.players) < MIN_PLAYERS:
            raise GameError(f"You need at least {MIN_PLAYERS} players.")
        self.state, self.answers, self.result = "question", {}, None
        self.round += 1

    def answer(self, pid: str, choice: object, guess: object) -> None:
        if self.state != "question" or pid not in self.players:
            raise GameError("You can't answer right now.")
        if type(choice) is not int or choice not in (0, 1):
            raise GameError("Pick one of the two options.")
        if type(guess) is not int or not 0 <= guess <= 100:
            raise GameError("Guess a number from 0 to 100.")
        self.answers.setdefault(pid, (choice, guess))  # repeat taps change nothing
        self.reveal_if_complete()

    def reveal_if_complete(self) -> None:
        if self.state == "question" and self.players.keys() <= self.answers.keys():
            self.reveal()

    def reveal(self) -> None:
        if not self.answers:
            self.state = "lobby"
            return
        picked_a = sum(choice == 0 for choice, _ in self.answers.values())
        percent = round(100 * picked_a / len(self.answers))
        rows = []
        for pid, (_, guess) in self.answers.items():
            points = 100 - abs(guess - percent)
            self.players[pid].score += points
            rows.append({"id": pid, "guess": guess, "points": points})
        self.state, self.result = "reveal", {"percentA": percent, "rows": rows}

    def leave(self, pid: str) -> None:
        self.players.pop(pid, None)
        self.answers.pop(pid, None)  # keeps the percentage about people still here
        if pid == self.host_id and self.players:
            self.host_id = next(iter(self.players))
        self.reveal_if_complete()

    def view(self) -> dict:
        """What phones may see. Choices are never included."""
        question = None
        if self.round:
            title, a, b = self.deck[(self.round - 1) % len(self.deck)]
            question = {"title": title, "a": a, "b": b}
        return {
            "code": self.code,
            "hostId": self.host_id,
            "state": self.state,
            "question": question,
            "result": self.result,
            "players": [
                {"id": i, "name": p.name, "score": p.score, "answered": i in self.answers}
                for i, p in self.players.items()
            ],
        }


def new_code(taken: object) -> str:
    while True:
        code = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(4))
        if code not in taken:
            return code
