from app.game import Room


def test_one_person_and_two_bots_finish_a_match():
    room = Room(code="ABCD")
    me = room.join("Solo")
    room.add_bot()
    room.add_bot()
    room.start(me, now=0)
    now = 0
    while room.state != "finished":
        now += 1
        room.tick(now)
        assert now < 500
    assert room.host_id == me
    assert any(p.score > 0 for p in room.players.values())
