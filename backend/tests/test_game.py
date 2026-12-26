import pytest

from app.game import GameError, Room


def make_room(n: int = 3) -> Room:
    room = Room(code="ABCD", host_id="p0")
    for i in range(n):
        room.join(f"p{i}", f"Player {i}")
    room.start("p0")
    return room


def test_scores_by_closeness_and_reveals_when_all_answer():
    room = make_room()
    room.answer("p0", 0, 67)
    room.answer("p1", 0, 50)
    assert room.state == "question"
    room.answer("p2", 1, 0)
    assert room.result["percentA"] == 67
    assert [p.score for p in room.players.values()] == [100, 83, 33]


def test_second_answer_is_ignored_and_choices_stay_hidden():
    room = make_room()
    room.answer("p0", 0, 10)
    room.answer("p0", 1, 90)
    assert room.answers["p0"] == (0, 10)
    assert room.view()["result"] is None
    assert "choice" not in str(room.view())


@pytest.mark.parametrize("choice,guess", [(2, 50), (0, 101), (0, "50"), (True, 50)])
def test_rejects_bad_input(choice, guess):
    with pytest.raises(GameError):
        make_room().answer("p0", choice, guess)


def test_leaver_does_not_block_round_and_host_passes_on():
    room = make_room()
    room.answer("p1", 0, 100)
    room.answer("p2", 0, 100)
    room.leave("p0")
    assert room.state == "reveal"
    assert room.host_id == "p1"


def test_only_host_starts_and_names_are_unique():
    room = Room(code="ABCD", host_id="p0")
    room.join("p0", "Asha")
    with pytest.raises(GameError):
        room.join("p1", "asha")
    room.join("p1", "Ravi")
    with pytest.raises(GameError):
        room.start("p1")
