from collections import Counter

import pytest
from test_analysis import SIDE, hit, kill, run

from cs_analyzer import review
from cs_analyzer.analysis.mistakes import KINDS


def kinds(result, steamid=1):
    return {m["kind"]: m["detail"] for m in result["mistakes"] if m["steamid"] == steamid}


def death(tick=500, **context):
    base = {"mates_alive": 2, "enemies_alive": 3, "mate_distance": 5.0, "victim_weapon": "ak47"}
    return kill(tick, 11, 1, **(base | context))


def shot(tick, speed, weapon="ak47"):
    return {"tick": tick, "round": 1, "steamid": 1, "weapon": weapon, "scoped": False, "speed": speed}


def blind(attacker, victim, seconds, tick=480):
    return {
        "round": 1, "tick": tick, "duration": seconds, "attacker_steamid": attacker,
        "victim_steamid": victim, "attacker_side": SIDE[attacker], "victim_side": SIDE[victim],
        "attacker_name": str(attacker), "victim_name": str(victim),
    }  # fmt: skip


def test_clean_death_has_only_the_facts():
    result, _ = run(kills=[kill(100, 12, 2), death()], shots=[shot(490, 0)], damages=[hit(1, 11, 20, 80)])
    assert kinds(result) == {}


def test_isolated_and_advantage_are_forgiven_when_traded():
    context = {"mate_distance": 31.0, "mates_alive": 3, "enemies_alive": 2}
    found = kinds(run(kills=[death(**context)])[0])
    assert found["isolated"] == {"meters": 31} and found["advantage"] == {"mates": 4, "enemies": 2}
    found = kinds(run(kills=[death(**context, victim_traded=True)])[0])
    assert not {"isolated", "advantage", "first_death"} & found.keys()


def test_last_player_alive_is_not_isolated():
    assert "isolated" not in kinds(run(kills=[death(mates_alive=0, mate_distance=None)])[0])


def test_hands_explain_not_shooting():
    assert "no_reply" in kinds(run(kills=[death()])[0])
    for context, kind in (({"victim_weapon": "knife_t"}, "stowed"), ({"victim_reloading": True}, "reloading")):
        found = kinds(run(kills=[death(**context)])[0])
        assert kind in found and "no_reply" not in found


@pytest.mark.parametrize("speed,weapon,expected", [(200, "ak47", True), (20, "ak47", False), (200, "mac10", False)])
def test_moving_only_counts_rifles(speed, weapon, expected):
    assert ("moving" in kinds(run(kills=[death()], shots=[shot(490, speed, weapon)])[0])) is expected


def test_blindness_by_enemy_mate_and_already_faded():
    assert "blind" in kinds(run(kills=[death()], blinds=[blind(12, 1, 3)])[0])
    assert "blind_mate" in kinds(run(kills=[death()], blinds=[blind(2, 1, 3)])[0])
    assert "blind" not in kinds(run(kills=[death()], blinds=[blind(12, 1, 3, tick=300)])[0])


def test_team_flash_reports_who_died_blind():
    result, _ = run(kills=[death()], blinds=[blind(2, 1, 3), blind(2, 3, 2)])
    assert kinds(result, 2)["team_flash"] == {"names": ["1", "3"], "died": ["1"]}


def test_no_impact_needs_a_useless_full_buy():
    assert "no_impact" in kinds(run(kills=[death()])[0])
    assert "no_impact" not in kinds(run(kills=[death()], damages=[hit(1, 11, 20, 80)])[0])


def test_deaths_after_the_round_are_ignored():
    assert kinds(run(kills=[death(tick=1001)])[0]) == {}


def test_every_kind_has_a_text():
    details = {"mates": 4, "enemies": 3, "meters": 30, "count": 2, "weapon": "c4", "by": "x",
               "rounds": [1, 2], "names": ["a", "b"], "died": ["a"], "name": "x"}  # fmt: skip
    for kind in KINDS:
        assert review.describe({"kind": kind, "detail": details, "seconds": 1, "tick": 1})["text"]


def test_key_rounds_prefer_lost_rounds_and_skip_trivial_ones():
    def m(num, kind):
        return {"round": num, "kind": kind, "detail": {}, "seconds": 1, "tick": num}

    out = review.match(
        [m(1, "advantage"), m(2, "advantage"), m(3, "unused_util"), m(4, "reloading")],
        Counter(enemy_deaths=4, m_advantage=2), Counter(enemy_deaths=10, m_advantage=1),
        {1: True, 2: False, 3: False, 4: False},
    )  # fmt: skip
    assert out["key_rounds"] == [2, 4]
    assert out["patterns"][0]["kind"] == "advantage" and out["patterns"][0]["value"] == 50
