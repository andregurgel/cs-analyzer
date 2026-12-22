"""Erros concretos de cada rodada: fatos sobre a situação da morte, sem estatística.

Os limites foram conferidos em 10 partidas Premier (1.349 mortes). Exemplo: com aliado a menos
de 15 m, 29% das mortes são trocadas; de 20 m em diante, 9%.
"""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .aim import ACCURATE_FRACTION, RIFLE_SPEED
from .duels import enemy_kill
from .parse import MatchData
from .positions import METERS_PER_UNIT

ISOLATED_METERS = 20
SAME_SPOT_METERS = 5
UNUSED_NADES = 2
REPLY_SECONDS = 2.0
SPRAY_SECONDS = 0.5
TEAM_FLASH_SECONDS = 1.5
BLIND_FRACTION = 0.6  # depois disso a visão já voltou quase toda
UTILITY = {"flashbang", "smokegrenade", "hegrenade", "molotov", "incgrenade", "decoy", "c4"}


@dataclass(frozen=True)
class Kind:
    label: str
    weight: int  # peso ao escolher as rodadas para rever
    tip: str
    on_death: bool = True


KINDS = {
    "advantage": Kind("Morreu em vantagem numérica", 3,
        "Com mais jogadores vivos, o tempo joga a seu favor. Segure posição e espere um aliado antes de duelar."),
    "moving": Kind("Morreu atirando em movimento", 2,
        "Pare com counter-strafe antes do primeiro tiro. Andando, o rifle espalha mesmo com a mira certa."),
    "isolated": Kind("Morreu isolado, sem troca", 2,
        "Ninguém estava perto para responder. Avance junto com um aliado ou jogue uma posição de onde dê para recuar."),
    "stowed": Kind("Morreu sem arma na mão", 2,
        "Só pegue granada, faca ou C4 atrás de cobertura e com a área já conferida."),
    "reloading": Kind("Morreu recarregando", 2,
        "Recue para trás de cobertura antes de recarregar ou troque para a pistola."),
    "same_spot": Kind("Morreu de novo no mesmo lugar", 2,
        "O adversário já esperava você ali. Mude de posição depois de morrer em um lugar."),
    "no_impact": Kind("Morreu sem impacto em compra completa", 2,
        "Morreu sem causar dano, cegar ou ajudar ninguém. Jogue uma granada ou busque informação antes do duelo."),
    "first_death": Kind("Foi o primeiro a morrer, sem troca", 1,
        "O time ficou em 4 contra 5. Peça uma flash ou deixe alguém pronto para trocar antes de abrir."),
    "no_reply": Kind("Morreu sem atirar", 1,
        "Você foi pego de surpresa. Limpe um ângulo por vez e evite ficar exposto a duas direções."),
    "unused_util": Kind(f"Morreu com {UNUSED_NADES} ou mais granadas", 1,
        "Use as granadas mais cedo na rodada, antes do primeiro contato."),
    "blind": Kind("Morreu cego por flash inimiga", 1,
        "Vire de costas para a flash ou recue até a visão voltar, em vez de manter o ângulo."),
    "blind_mate": Kind("Morreu cego por flash de aliado", 1,
        "Combine as flashes por voz antes de avançar."),
    "team_flash": Kind("Cegou aliado com flash", 2,
        "Avise antes de jogar e escolha flashes que estourem longe da linha de visão do time.", False),
    "team_kill": Kind("Matou um aliado", 3, "Confira a posição do time no radar antes de atirar por fumaça ou parede.", False),
}  # fmt: skip


def _position(kill: dict) -> tuple | None:
    p = tuple(kill[f"victim_{c}"] for c in "xyz")
    return None if None in p else p


def _death(match: MatchData, k: dict, shots: list[dict], blinds: list[dict]) -> dict[str, dict]:
    """Situações da morte `k`: tipo -> detalhe."""
    found: dict[str, dict] = {}
    rate, tick = match.tick_rate, k["tick"]
    mates, enemies = k.get("mates_alive"), k.get("enemies_alive")
    distance = k.get("mate_distance")
    traded = k["victim_traded"]
    weapon = k.get("victim_weapon") or ""

    if mates is not None and mates + 1 > enemies and not traded:
        found["advantage"] = {"mates": mates + 1, "enemies": enemies}
    if distance is not None and distance >= ISOLATED_METERS and not traded:
        found["isolated"] = {"meters": round(distance)}
    if k["opening"] and not traded:
        found["first_death"] = {}
    if k["victim_util"] >= UNUSED_NADES:
        found["unused_util"] = {"count": k["victim_util"]}

    recent = [s for s in shots if 0 <= tick - s["tick"] <= REPLY_SECONDS * rate]
    if weapon.startswith("knife") or weapon == "bayonet" or weapon in UTILITY:
        found["stowed"] = {"weapon": weapon}
    elif k.get("victim_reloading"):
        found["reloading"] = {}
    elif not recent:
        found["no_reply"] = {}
    if recent:
        s = recent[-1]
        limit = RIFLE_SPEED.get(s["weapon"], math.inf) * ACCURATE_FRACTION
        if tick - s["tick"] <= SPRAY_SECONDS * rate and (s["speed"] or 0) > limit and not s["scoped"]:
            found["moving"] = {"weapon": s["weapon"]}

    for b in blinds:
        if b["duration"] >= 1 and 0 <= tick - b["tick"] <= b["duration"] * BLIND_FRACTION * rate:
            mate = b["attacker_side"] == b["victim_side"]
            if b["attacker_steamid"] != b["victim_steamid"]:
                found["blind_mate" if mate else "blind"] = {"by": b.get("attacker_name")}
    return found


def find(match: MatchData) -> list[dict]:
    """Erros de todos os jogadores. Requer `capped_damage` e `mark_openings` já aplicados."""
    shots, blinds = defaultdict(list), defaultdict(list)
    for s in match.shots:
        shots[s["steamid"], s["round"]].append(s)
    for b in match.blinds:
        blinds[b["victim_steamid"], b["round"]].append(b)
    helped = {(d["round"], d["attacker_steamid"]) for d in match.damages if d["enemy"] and d["real"]}
    helped |= {(k["round"], k["assister_steamid"]) for k in match.kills}
    helped |= {
        (b["round"], b["attacker_steamid"])
        for b in match.blinds
        if b["attacker_side"] != b["victim_side"] and b["duration"] >= 1
    }
    rounds = {r["num"]: r for r in match.rounds}
    spots: dict[tuple, list] = defaultdict(list)  # (jogador, lado) -> [(rodada, posição)]
    out = []

    def add(event: dict, steamid: int, kind: str, detail: dict) -> None:
        num = event["round"]
        side = match.roster[num].get(steamid)
        if steamid and side:
            out.append(
                {
                    "round": num,
                    "tick": event["tick"],
                    "seconds": max(0.0, (event["tick"] - rounds[num]["freeze_end"]) / match.tick_rate),
                    "steamid": steamid,
                    "side": side,
                    "buy": match.buys.get((num, side), "unknown"),
                    "kind": kind,
                    "detail": detail,
                }
            )

    for k in match.kills:
        num, victim = k["round"], k["victim_steamid"]
        if k["tick"] > rounds[num]["end"]:
            continue  # rodada já decidida
        if not enemy_kill(k):
            if k["attacker_steamid"] and k["attacker_steamid"] != victim and k["attacker_side"]:
                add(k, k["attacker_steamid"], "team_kill", {"name": k["victim_name"]})
            continue
        if not victim:
            continue
        found = _death(match, k, shots[victim, num], blinds[victim, num])
        if (num, victim) not in helped and match.buys.get((num, k["victim_side"])) == "full":
            found["no_impact"] = {}
        if position := _position(k):
            previous = spots[victim, k["victim_side"]]
            near = [
                n for n, p in previous if math.dist(p, position) * METERS_PER_UNIT <= SAME_SPOT_METERS
            ]
            if near:
                found["same_spot"] = {"rounds": near}
            previous.append((num, position))
        for kind, detail in found.items():
            add(k, victim, kind, detail)

    deaths = {(k["round"], k["victim_steamid"]): k["tick"] for k in match.kills if enemy_kill(k)}
    flashes: dict[tuple, list] = defaultdict(list)
    for b in match.blinds:
        same_team = b["attacker_side"] and b["attacker_side"] == b["victim_side"]
        if same_team and b["attacker_steamid"] != b["victim_steamid"]:
            if b["duration"] >= TEAM_FLASH_SECONDS and b["tick"] <= rounds[b["round"]]["end"]:
                flashes[b["round"], b["tick"], b["attacker_steamid"]].append(b)
    for (num, tick, thrower), hit in flashes.items():
        died = [
            b["victim_name"]
            for b in hit
            if 0 <= deaths.get((num, b["victim_steamid"]), -1) - tick
            <= b["duration"] * BLIND_FRACTION * match.tick_rate
        ]
        detail = {"names": [b["victim_name"] for b in hit], "died": died}
        add({"round": num, "tick": tick}, thrower, "team_flash", detail)
    return sorted(out, key=lambda m: m["tick"])


def tally(found: list[dict], t: dict[tuple[int, int], Counter]) -> None:
    for m in found:
        t[m["round"], m["steamid"]][f"m_{m['kind']}"] += 1
