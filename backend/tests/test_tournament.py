import random

import pytest

from app.tournament import Tournament, split


@pytest.mark.parametrize("n", [3, 8, 9, 17, 23, 40, 200])
def test_tables_are_valid(n):
    sizes = [len(t) for t in split([str(i) for i in range(n)])]
    assert sum(sizes) == n and min(sizes) >= 3 and max(sizes) <= 8


def test_forty_players_produce_one_winner():
    t = Tournament(code="TOUR")
    for i in range(40):
        t.join(f"P{i}")
    t.start(0, set())
    now = 0
    while t.state != "finished":
        now += 1
        assert now < 5000
        for table in t.tables.values():
            if table.state == "question":
                for pid in table.players:
                    table.answer(pid, random.randint(0, 1), random.randint(0, 100), now - 0.5)
            table.tick(now)
        t.tick(now, set())
    assert t.stage == 3 and len(t.through) == 1 and t.champion
