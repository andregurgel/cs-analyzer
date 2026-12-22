from collections import Counter

from cs_analyzer import insights


def deaths(total, traded):
    return Counter(enemy_deaths=total, traded_deaths=traded)


def improve(mine, lobby):
    return insights.generate([("no geral", mine, lobby, insights.OVERALL)], "média do lobby")["improve"]


def test_reports_clear_difference_with_sample():
    [tip] = improve(deaths(100, 20), deaths(900, 400))
    assert tip["key"] == "untraded" and tip["value"] == 80 and tip["sample"] == 100


def test_small_sample_is_silent():
    assert improve(deaths(10, 0), deaths(900, 400)) == []


def test_difference_within_noise_is_silent():
    assert improve(deaths(25, 10), deaths(900, 450)) == []


def test_lower_is_better_becomes_strength():
    out = insights.generate([("no geral", deaths(200, 140), deaths(900, 300), insights.OVERALL)], "x")
    assert out["improve"] == [] and out["strengths"][0]["key"] == "untraded"


def test_segment_replaces_overall_only_when_stronger():
    lobby = deaths(900, 500)
    out = insights.generate(
        [("no geral", deaths(200, 80), lobby, insights.OVERALL),
         ("de T", deaths(100, 38), lobby, insights.BY_SIDE),
         ("de CT", deaths(100, 5), lobby, insights.BY_SIDE)], "x")  # fmt: skip
    assert out["improve"][0]["segment"] == "de CT"


def test_rates_are_also_checked_against_noise():
    lobby = Counter(flashes=270, mates_flashed=51)
    out = insights.generate([("na Anubis", Counter(flashes=30, mates_flashed=3), lobby, insights.BY_MAP)], "x")
    assert out == {"improve": [], "strengths": []}
    lobby = Counter(rounds=1700, damage=1700 * 78)
    [tip] = improve(Counter(rounds=190, damage=190 * 60), lobby)
    assert tip["key"] == "adr"


def test_every_rate_has_a_spread():
    assert {m.key for m in insights.METRICS if m.unit != "%"} == set(insights.SPREAD)


def test_weak_evidence_is_a_hint_only_outside_maps():
    mine, lobby = deaths(60, 20), deaths(900, 370)
    [tip] = improve(mine, lobby)
    assert not tip["firm"]
    out = insights.generate([("na Mirage", mine, lobby, insights.BY_MAP)], "x")
    assert out["improve"] == []


def test_firm_tip_beats_stronger_hint():
    lobby = deaths(900, 500)
    out = insights.generate(
        [("no geral", deaths(400, 180), lobby, insights.OVERALL),
         ("de CT", deaths(20, 7), lobby, insights.BY_SIDE)], "x")  # fmt: skip
    assert out["improve"][0]["segment"] == "no geral" and out["improve"][0]["firm"]


def test_few_cases_are_never_firm():
    mine = Counter(enemy_deaths=70, m_reloading=4, traded_deaths=14)
    [tip] = improve(mine, Counter(enemy_deaths=1000, m_reloading=15, traded_deaths=200))
    assert tip["key"] == "m_reloading" and not tip["firm"]


def test_two_cases_are_not_even_a_hint():
    mine = Counter(enemy_deaths=130, m_blind_mate=2, traded_deaths=26)
    assert improve(mine, Counter(enemy_deaths=1200, m_blind_mate=6, traded_deaths=240)) == []
