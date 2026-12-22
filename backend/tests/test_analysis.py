from collections import Counter

import pytest

from cs_analyzer.analysis.parse import MatchData, _rows
from cs_analyzer.analysis.run import analyze

CT, T = [1, 2, 3], [11, 12, 13]
SIDE = {**dict.fromkeys(CT, "CT"), **dict.fromkeys(T, "T")}


def kill(tick, attacker, victim, **extra):
    k = {
        "tick": tick, "round": 1, "attacker_steamid": attacker, "victim_steamid": victim,
        "attacker_side": SIDE.get(attacker), "victim_side": SIDE.get(victim),
        "attacker_name": str(attacker), "victim_name": str(victim),
        "assister_steamid": None, "assister_side": None, "assist_flash": False,
        "weapon": "ak47", "headshot": False, "is_trade": False, "victim_traded": False,
        "victim_util": 0,
    }  # fmt: skip
    k |= {f"{w}_{c}": 0.0 for w in ("attacker", "victim") for c in "xyz"}
    return k | extra


def hit(attacker, victim, damage, left, weapon="ak47", hitgroup="chest"):
    return {
        "tick": 5, "round": 1, "attacker_steamid": attacker, "victim_steamid": victim,
        "attacker_side": SIDE.get(attacker), "victim_side": SIDE.get(victim),
        "weapon": weapon, "dmg_health": damage, "health_post": left, "hitgroup_name": hitgroup,
    }  # fmt: skip


def shot(tick, speed, weapon="ak47", scoped=False):
    return {"tick": tick, "round": 1, "steamid": 1, "weapon": weapon, "scoped": scoped, "speed": speed}


def run(**events):
    match = MatchData(
        map_name="de_mirage", duration=100, mode="premier", tick_rate=64,
        rounds=[{"num": 1, "start": 0, "freeze_end": 1, "end": 1000, "winner": "CT", "reason": "x"}],
        roster={1: dict(SIDE)}, buys={(1, "CT"): "full", (1, "T"): "full"},
        ratings={1: {"now": 15000, "win": 15300, "loss": 14800, "tie": 15000}}, **events,
    )  # fmt: skip
    result = analyze(match)
    return result, {t["steamid"]: Counter(t["counts"]) for t in result["tallies"]}


def test_opening_trade_and_kast():
    _, c = run(kills=[
        kill(10, 11, 1, victim_traded=True, victim_util=2),
        kill(50, 2, 11, is_trade=True, assister_steamid=3, assister_side="CT", assist_flash=True),
    ])  # fmt: skip
    assert c[11]["open_kills"] == 1 and c[1]["open_deaths"] == 1
    assert c[2]["open_kills"] == 0 and c[2]["trade_kills"] == 1
    assert c[1]["traded_deaths"] == 1 and c[1]["util_left"] == 2
    assert c[1]["kast"] == 1  # morto, porém trocado
    assert c[3]["flash_assists"] == 1


def test_suicide_and_teamkill_are_not_duels():
    _, c = run(kills=[kill(10, None, 1), kill(20, 2, 3), kill(30, 11, 2)])
    assert c[2]["kills"] == 0 and c[1]["deaths"] == 1 and c[1]["enemy_deaths"] == 0
    assert c[11]["open_kills"] == 1


def test_clutch_counts_enemies_when_it_starts():
    _, c = run(kills=[kill(10, 11, 1), kill(20, 11, 2), kill(30, 3, 11), kill(40, 3, 12), kill(50, 3, 13)])
    assert c[3]["clutches"] == 1 and c[3]["clutches_won"] == 1
    assert c[13]["clutches"] == 1 and c[13]["clutches_won"] == 0


def test_damage_is_capped_and_ignores_team():
    _, c = run(damages=[hit(1, 11, 80, 20), hit(1, 11, 110, 0), hit(1, 2, 50, 50),
                        hit(1, 12, 30, 70, "hegrenade")])  # fmt: skip
    assert c[1]["damage"] == 130 and c[1]["he_damage"] == 30
    assert c[1]["hits"] == 2


def test_flashes_split_enemies_mates_and_self():
    def blind(victim, seconds):
        return {"round": 1, "tick": 5, "attacker_steamid": 1, "victim_steamid": victim,
                "attacker_side": "CT", "victim_side": SIDE[victim], "duration": seconds,
                "attacker_name": "1", "victim_name": str(victim)}  # fmt: skip

    _, c = run(blinds=[blind(11, 3), blind(12, 0.5), blind(2, 2), blind(1, 4)])
    assert c[1]["enemies_flashed"] == 1 and c[1]["mates_flashed"] == 1


def test_only_first_rifle_shot_measures_movement():
    _, c = run(shots=[shot(100, 10), shot(106, 200), shot(200, 200), shot(300, 0, "awp"), shot(400, 0, "knife")])
    assert c[1]["shots"] == 4
    assert c[1]["first_shots"] == 2 and c[1]["still_shots"] == 1


def test_result_and_rating_change():
    result, _ = run()
    me = next(p for p in result["players"] if p["steamid"] == 1)
    assert (me["rounds_won"], me["rounds_lost"]) == (1, 0)
    assert (me["rating"], me["rating_after"]) == (15000, 15300)


def test_team_keeps_identity_after_side_switch():
    swapped = {p: "T" if s == "CT" else "CT" for p, s in SIDE.items()}
    rounds = [
        {"num": n, "start": n * 100, "freeze_end": n * 100, "end": n * 100 + 50, "winner": w, "reason": "x"}
        for n, w in ((1, "CT"), (2, "T"), (3, "CT"))
    ]
    match = MatchData("de_nuke", 1, "premier", 64, rounds, {1: SIDE, 2: swapped, 3: swapped}, {})
    me = next(p for p in analyze(match)["players"] if p["steamid"] == 1)
    assert (me["rounds_won"], me["rounds_lost"]) == (2, 1)


@pytest.mark.parametrize("side", ["CT", "T"])
def test_tallies_keep_side_and_buy(side):
    result, _ = run()
    assert {t["buy"] for t in result["tallies"] if t["side"] == side} == {"full"}


def test_events_outside_the_match_are_dropped():
    import polars as pl

    rounds = [{"num": 1, "start": 10, "end": 50}, {"num": 2, "start": 60, "end": 90}]
    df = pl.DataFrame({"tick": [5, 20, 55, 90, 91], "weapon": ["weapon_ak47"] * 5})
    rows = _rows(df, rounds)
    assert [(r["tick"], r["round"]) for r in rows] == [(20, 1), (55, 1), (90, 2)]
    assert rows[0]["weapon"] == "ak47"
