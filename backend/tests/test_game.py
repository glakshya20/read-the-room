import pytest

from app.game import ROUNDS, GameError, Room


def make_room(n: int = 3) -> tuple[Room, list[str]]:
    room = Room(code="ABCD")
    ids = [room.join(f"Player {i}") for i in range(n)]
    room.start(ids[0], now=0)
    return room, ids


def test_scores_by_closeness():
    room, (a, b, c) = make_room()
    room.answer(a, 0, 67, now=1)
    room.answer(b, 0, 50, now=1)
    room.answer(c, 1, 0, now=1)
    room.tick(now=1)
    assert room.result["percentA"] == 67
    assert [p.score for p in room.players.values()] == [100, 83, 33]


def test_choices_and_tokens_stay_private_and_first_answer_wins():
    room, (a, *_) = make_room()
    room.answer(a, 0, 10, now=1)
    room.answer(a, 1, 90, now=2)
    view = str(room.view(now=2))
    assert room.answers[a] == (0, 10)
    assert "choice" not in view and room.players[a].token not in view


@pytest.mark.parametrize("choice,guess", [(2, 50), (0, 101), (0, "50"), (True, 50)])
def test_rejects_bad_input(choice, guess):
    room, (a, *_) = make_room()
    with pytest.raises(GameError):
        room.answer(a, choice, guess, now=1)


def test_timer_runs_a_full_match_with_no_answers():
    room, _ = make_room()
    now = 0
    while room.state != "finished":
        now += 1
        room.tick(now)
    assert room.round == ROUNDS


def test_refresh_does_not_end_round_or_lose_seat():
    room, (a, b, c) = make_room()
    room.answer(a, 0, 50, now=1)
    room.answer(b, 0, 50, now=1)
    room.players[c].left_at = 2
    room.tick(now=3)
    assert room.state == "question"
    assert room.resume(room.players[c].token) == c


def test_absent_host_is_replaced_and_not_waited_for():
    room, (a, b, c) = make_room()
    room.players[a].left_at = 0
    room.answer(b, 0, 50, now=1)
    room.answer(c, 0, 50, now=1)
    room.tick(now=11)
    assert room.state == "reveal" and room.host_id == b


def test_late_answer_and_non_host_start_are_rejected():
    room, (a, b, _) = make_room()
    with pytest.raises(GameError):
        room.answer(a, 0, 50, now=31)
    with pytest.raises(GameError):
        room.start(b, now=1)
