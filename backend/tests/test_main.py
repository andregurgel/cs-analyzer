from cs_analyzer.__main__ import IDLE_MINUTES, IdleTimer


def test_stops_only_after_the_limit_without_work():
    timer = IdleTimer(None)
    assert not timer.tick(IDLE_MINUTES * 60 - 1, busy=False)
    assert not timer.tick(10, busy=True)  # analisando: recomeça a contagem
    assert not timer.tick(IDLE_MINUTES * 60 - 1, busy=False)
    assert timer.tick(1, busy=False)
