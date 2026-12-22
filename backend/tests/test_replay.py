from test_analysis import SIDE, kill, run

from cs_analyzer.analysis.parse import _windows


def frame(x, hp=100, bomb=False):
    return {"x": x, "y": 5.4, "z": None, "yaw": 90.0, "health": hp, "active_weapon": "ak47", "has_bomb": bomb}


def replay(**extra):
    frames = {t: {1: frame(t), 11: frame(-t, bomb=t < 16)} for t in (0, 8, 16)}
    return run(windows={1: (0, 400)}, frames=frames, **extra)[0]["replays"][1]


def test_tracks_stop_with_the_data_and_fill_missing_players():
    r = replay()
    assert r["stop"] == 16 and len(r["players"]) == len(SIDE)
    one, two = r["players"][0], r["players"][1]
    assert one["x"] == [0, 8, 16] and one["z"] == [None] * 3 and one["hp"] == [100] * 3
    assert two["x"] == [None] * 3 and two["hp"] == [0] * 3
    assert r["carrier"] == [3, 3, None] and r["players"][3]["id"] == "11"


def test_events_use_player_indexes_and_stay_in_the_window():
    r = replay(kills=[kill(10, 11, 1), kill(500, 12, 2)])
    assert [(k["attacker"], k["victim"]) for k in r["kills"]] == [(3, 0)]


def test_windows_do_not_overlap_the_next_round():
    rounds = [
        {"num": 1, "start": 0, "freeze_end": 640, "end": 2000},
        {"num": 2, "start": 2100, "freeze_end": 2150, "end": 4000},
    ]
    assert _windows(rounds, 64) == {1: (448, 2099), 2: (2100, 4320)}


def test_without_frames_there_is_no_replay():
    assert run()[0]["replays"] == {}
