"""Métricas (razões entre contagens) e as regras que geram as dicas."""

import math
from collections import Counter
from dataclasses import dataclass

from .analysis.mistakes import KINDS


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    num: str
    den: str
    unit: str  # "%" para proporções; "" ou "s" para taxas
    better: int  # 1: maior é melhor, -1: menor é melhor, 0: descritiva (não gera dica)
    min_sample: int
    sample: str  # nome da amostra
    group: str
    tip: str = ""
    approximate: bool = False

    def value(self, c: Counter) -> float | None:
        if not c[self.den]:
            return None
        return c[self.num] / c[self.den] * (100 if self.unit == "%" else 1)


METRICS = [
    Metric("adr", "Dano por rodada (ADR)", "damage", "rounds", "", 1, 30, "rodadas", "Geral",
           "Busque mais participação nas trocas, mesmo sem finalizar a kill."),
    Metric("kd", "K/D", "kills", "deaths", "", 1, 25, "mortes", "Geral"),
    Metric("kast", "KAST", "kast", "rounds", "%", 1, 30, "rodadas", "Geral",
           "Em muitas rodadas você morre sem kill, assistência ou troca. Jogue mais perto de um aliado."),
    Metric("opening", "Duelos de abertura vencidos", "open_kills", "open_duels", "%", 1, 12,
           "duelos de abertura", "Duelos",
           "Evite abrir a rodada sem flash ou sem alguém pronto para trocar."),
    Metric("first_death", "Rodadas em que é o primeiro a morrer", "open_deaths", "rounds", "%", -1,
           30, "rodadas", "Duelos",
           "Segure um pouco mais o primeiro contato ou peça uma flash antes."),
    Metric("untraded", "Mortes não trocadas", "untraded_deaths", "enemy_deaths", "%", -1, 20,
           "mortes", "Duelos",
           "Posicione-se onde um aliado consiga responder à sua morte."),
    Metric("trades", "Trades por rodada", "trade_kills", "rounds", "", 1, 60, "rodadas", "Duelos",
           "Acompanhe mais de perto quem entra primeiro, para vingar a morte."),
    Metric("clutch", "Clutches vencidos", "clutches_won", "clutches", "%", 1, 15, "clutches",
           "Duelos"),
    *(
        Metric(f"m_{key}", k.label, f"m_{key}", "enemy_deaths", "%", -1, 25, "mortes", "Mortes", k.tip,
               key == "moving")
        for key, k in KINDS.items()
        if k.on_death and key != "first_death"  # já coberto em Duelos
    ),
    Metric("flash", "Inimigos cegados por flash", "enemies_flashed", "flashes", "", 1, 25, "flashes",
           "Utilitárias", "Treine duas ou três flashes por mapa que ceguem posições comuns."),
    Metric("team_flash", "Aliados cegados por flash", "mates_flashed", "flashes", "", -1, 25,
           "flashes", "Utilitárias", "Avise antes de jogar e prefira flashes que estouram atrás da parede."),
    Metric("util_damage", "Dano de HE e fogo por rodada", "util_damage", "rounds", "", 1, 60,
           "rodadas", "Utilitárias", "Use HE e molotov em posições onde o inimigo costuma ficar."),
    Metric("util_left", "Granadas na mão ao morrer", "util_left", "deaths", "", -1, 20, "mortes",
           "Utilitárias", "Use as granadas mais cedo na rodada: elas estão morrendo com você."),
    Metric("hs", "Kills com headshot", "hs_kills", "kills", "%", 0, 20, "kills", "Mira"),
    Metric("accuracy", "Tiros que acertam", "hits", "shots", "%", 1, 300, "tiros", "Mira",
           "Atire em rajadas mais curtas e só com o alvo na mira.", True),
    Metric("head_hits", "Acertos na cabeça", "head_hits", "hits", "%", 1, 80, "acertos", "Mira",
           "Mantenha a mira na altura da cabeça ao se mover.", True),
    Metric("still", "Primeiro tiro de rifle parado", "still_shots", "first_shots", "%", 1, 50,
           "sequências de tiro", "Mira", "Treine counter-strafe: pare antes do primeiro tiro.", True),
]  # fmt: skip


# Desvio padrão por unidade da amostra (rodada, morte ou flash) de cada taxa, medido em
# 10 partidas Premier com todos os jogadores. Serve para separar diferença real de ruído.
SPREAD = {
    "adr": 73.0, "kd": 1.3, "trades": 0.34, "flash": 0.81, "team_flash": 0.56,
    "util_damage": 17.0, "util_left": 1.12,
}  # fmt: skip


def complete(counts: Counter) -> Counter:
    """Acrescenta os totais derivados."""
    c = Counter(counts)
    c["open_duels"] = c["open_kills"] + c["open_deaths"]
    c["untraded_deaths"] = c["enemy_deaths"] - c["traded_deaths"]
    c["util_damage"] = c["he_damage"] + c["fire_damage"]
    return c


def table(mine: Counter, reference: Counter) -> list[dict]:
    mine, reference = complete(mine), complete(reference)
    return [
        {
            "key": m.key, "label": m.label, "unit": m.unit, "group": m.group, "better": m.better,
            "approximate": m.approximate, "value": m.value(mine), "reference": m.value(reference),
            "sample": mine[m.den], "sample_label": m.sample,
            "enough": mine[m.den] >= m.min_sample,
        }
        for m in METRICS
    ]  # fmt: skip


def _effect(m: Metric, mine: Counter, ref: Counter) -> tuple[float, float] | None:
    """(diferença relativa, com positivo = melhor; z, a diferença em desvios do acaso)."""
    if not m.better or mine[m.den] < m.min_sample or ref[m.den] < m.min_sample:
        return None
    a, b = mine[m.num] / mine[m.den], ref[m.num] / ref[m.den]
    if not b or abs(a - b) / b < 0.1:
        return None
    if m.unit == "%":
        pooled = (mine[m.num] + ref[m.num]) / (mine[m.den] + ref[m.den])
        spread = math.sqrt(pooled * (1 - pooled))
    else:
        spread = SPREAD[m.key]
    error = spread * math.sqrt(1 / mine[m.den] + 1 / ref[m.den])
    return ((a - b) / b * m.better, abs(a - b) / error) if error else None


# z mínimo para (dica firme, indício). Quanto mais recortes testados, mais fácil achar uma
# diferença por acaso: por isso recortes por mapa nunca viram indício.
FIRM_CASES, HINT_CASES = 5, 3  # com poucas ocorrências o teste estatístico não vale
OVERALL, BY_SIDE, BY_MAP = (1.64, 1.0), (2.0, 1.4), (2.33, None)


def generate(segments: list[tuple], reference: str) -> dict:
    """Escolhe, para cada métrica, o recorte mais convincente.

    `segments` traz (nome do recorte, contagens do jogador, contagens de referência, limites).
    """
    best: dict[str, dict] = {}
    for name, mine, ref, (firm_z, hint_z) in segments:
        mine, ref = complete(mine), complete(ref)
        for m in METRICS:
            found = _effect(m, mine, ref)
            if not found:
                continue
            effect, z = found
            cases = max(m.value(mine), m.value(ref)) / 100 * mine[m.den]
            if m.unit == "%" and cases < HINT_CASES:
                continue
            firm = z >= firm_z and (m.unit != "%" or cases >= FIRM_CASES)
            if not firm and (hint_z is None or z < hint_z):
                continue
            current = best.get(m.key)
            # Dica firme vence indício; entre iguais, só um recorte bem mais acentuado substitui.
            if current and (
                current["firm"] > firm
                or (current["firm"] == firm and abs(effect) < abs(current["effect"]) * 1.25)
            ):
                continue
            best[m.key] = {
                "key": m.key, "label": m.label, "unit": m.unit, "segment": name, "effect": effect,
                "firm": firm, "value": m.value(mine), "reference": m.value(ref),
                "reference_label": reference, "sample": mine[m.den], "sample_label": m.sample,
                "approximate": m.approximate, "tip": m.tip if effect < 0 else "",
            }  # fmt: skip
    ranked = sorted(best.values(), key=lambda x: (not x["firm"], -abs(x["effect"])))
    return {
        "improve": [x for x in ranked if x["effect"] < 0][:6],
        "strengths": [x for x in ranked if x["effect"] > 0][:4],
    }
