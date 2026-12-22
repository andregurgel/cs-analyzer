"""Transforma uma partida analisada em texto para a IA, com lances numerados e nomes trocados."""

import gzip
import json
import math
import re
from collections import defaultdict

from ..analysis.positions import METERS_PER_UNIT

NADES = {"flashbang": "flash", "smoke": "smoke", "he": "HE", "molotov": "molotov", "decoy": "decoy"}
REASONS = {
    "ct_win": "eliminação", "terrorists_win": "eliminação", "target_bombed": "bomba explodiu",
    "bomb_defused": "bomba desarmada", "target_saved": "tempo esgotado",
}  # fmt: skip
BUYS = {"pistol": "pistol", "eco": "eco", "force": "forçada", "full": "completa"}
MIN_STAY_SECONDS = 1.5  # passagens mais rápidas por um lugar não entram no caminho


def load_replays(con, match_id: str) -> dict[int, dict]:
    rows = con.execute(
        "SELECT round, data FROM replays WHERE match_id = ? ORDER BY round", (match_id,)
    )
    return {r["round"]: json.loads(gzip.decompress(r["data"])) for r in rows}


def aliases(scoreboard: list[dict]) -> dict[str, str]:
    """SteamID -> nome usado com a IA. Também impede que um nick vire instrução para ela."""
    out, count = {}, {True: 0, False: 0}
    for p in sorted(scoreboard, key=lambda p: p["steamid"]):
        if p["me"]:
            out[p["steamid"]] = "VOCÊ"
        else:
            count[p["mine"]] += 1
            out[p["steamid"]] = f"{'Aliado' if p['mine'] else 'Inimigo'} {count[p['mine']]}"
    return out


def restore_names(value, names: dict[str, str]):
    """Devolve os nomes reais aos textos da resposta. `names`: apelido -> nome."""
    if isinstance(value, str):
        return re.sub(
            r"\b(aliado|inimigo) (\d)\b",
            lambda m: names.get(f"{m[1].capitalize()} {m[2]}", m[0]),
            value,
            flags=re.IGNORECASE,
        )
    if isinstance(value, list):
        return [restore_names(v, names) for v in value]
    if isinstance(value, dict):
        return {k: restore_names(v, names) for k, v in value.items()}
    return value


class _Round:
    """Consultas sobre o replay de uma rodada."""

    def __init__(self, r: dict, alias: dict[str, str]):
        self.r = r
        self.names = [alias.get(p["id"], "Jogador") for p in r["players"]]
        self.me = next((i for i, n in enumerate(self.names) if n == "VOCÊ"), None)
        self.dead = {k["victim"]: k["tick"] for k in reversed(r["kills"])}

    def clock(self, tick: int) -> str:
        s = max(0, int((tick - self.r["freeze_end"]) / self.r["rate"]))
        return f"{s // 60}:{s % 60:02d}"

    def _at(self, i: int, column: str, tick: int):
        values = self.r["players"][i][column]
        k = (tick - self.r["start"]) // self.r["step"]
        return values[max(0, min(len(values) - 1, k))]

    def place(self, i: int, tick: int) -> str:
        code = self._at(i, "place", tick)
        return self.r["places"][code] if code is not None else "?"

    def alive(self, i: int, tick: int) -> bool:
        return self.dead.get(i, math.inf) > tick and self._at(i, "hp", tick) > 0

    def meters(self, a: int, b: int, tick: int) -> int | None:
        pa, pb = ([self._at(i, c, tick) for c in "xyz"] for i in (a, b))
        return None if None in pa or None in pb else round(math.dist(pa, pb) * METERS_PER_UNIT)

    def who(self, i: int | None, tick: int) -> str:
        if i is None:
            return "o ambiente"
        code = self._at(i, "weapon", tick)
        held = self.r["weapons"][code] if code is not None else "nada"
        return f"{self.names[i]} ({self.place(i, tick)}, {self._at(i, 'hp', tick)} de vida, {held} na mão)"

    def team(self, tick: int, mine: bool) -> list[int]:
        side = self.r["players"][self.me]["side"]
        return [
            i for i, p in enumerate(self.r["players"])
            if i != self.me and (p["side"] == side) == mine and self.alive(i, tick)
        ]  # fmt: skip

    def path(self) -> str:
        """Lugares por onde VOCÊ passou, com a hora de chegada."""
        r = self.r
        end = min(self.dead.get(self.me, r["end"]), r["end"])
        stops, tick = [], r["freeze_end"]
        while tick < end:
            place = self.place(self.me, tick)
            if not stops or stops[-1][0] != place:
                stops.append([place, tick, tick])
            stops[-1][2] = tick
            tick += r["step"]
        kept: list[list] = []
        for s in stops:
            long = s[2] - s[1] >= MIN_STAY_SECONDS * r["rate"] or s is stops[-1]
            if long and s[0] != "?" and (not kept or kept[-1][0] != s[0]):
                kept.append(s)
        return " > ".join(f"{p} {self.clock(t)}" for p, t, _ in kept)


def _round_events(q: _Round) -> list[tuple[int, str, str, str | None]]:
    """(tick, texto para a IA, resumo para a tela, arma)."""
    r, me, names = q.r, q.me, q.names
    out = []
    for k in r["kills"]:
        t, a, v = k["tick"] - 1, k["attacker"], k["victim"]
        if v is None:
            continue
        text = f"{q.who(a, t)} matou {q.who(v, t)} com {k['weapon']}" + (" (headshot)" if k["headshot"] else "")
        if a is not None and a != v and (d := q.meters(a, v, t)) is not None:
            text += f", a {d} m"
        if me is not None and v == me:
            mates = [f"{names[i]} em {q.place(i, t)} a {q.meters(me, i, t)} m" for i in q.team(t, True)]
            text += f". Vivos: {'; '.join(mates) or 'nenhum aliado'}; {len(q.team(t, False))} inimigo(s)"
        if v == me:
            short = f"Morreu para {names[a] if a is not None and a != v else 'o ambiente'} em {q.place(v, t)}"
        elif a == me:
            short = f"Matou {names[v]} em {q.place(v, t)}"
        else:
            short = f"{names[a] if a is not None else 'O ambiente'} matou {names[v]} em {q.place(v, t)}"
        out.append((k["tick"], text, short, k["weapon"]))
    if me is not None:
        blinded = defaultdict(list)
        for who, since, until in r["blinds"]:
            blinded[since].append((who, (until - since) / r["rate"]))
        for n in r["nades"]:
            if n.get("thrower") != me or n["type"] == "decoy":
                continue
            start, end = n["path"][0][0], n["path"][-1][0]
            text = f"VOCÊ jogou {NADES.get(n['type'], n['type'])} de {q.place(me, start)}"
            if n["type"] == "flashbang":
                hit = [h for t, hits in blinded.items() if abs(t - end) <= 4 for h in hits]
                text += ": cegou " + (", ".join(f"{names[i]} por {s:.1f} s" for i, s in hit) or "ninguém")
            out.append((start, text, text.replace("VOCÊ jogou", "Jogou").replace("VOCÊ", "você"), None))
        # Dano que não terminou em kill sua, somado por adversário.
        killed = {k["victim"] for k in r["kills"] if k["attacker"] == me}
        damage = defaultdict(lambda: [0, 0])
        for t, a, v, amount in r["damages"]:
            if a == me and v not in killed:
                damage[v] = [damage[v][0] + amount, t]
        for v, (amount, t) in damage.items():
            text = f"tirou {amount} de vida de {names[v]}, sem matar"
            out.append((t, f"VOCÊ {text}", text.capitalize().replace("inimigo", "Inimigo"), None))
    for b in r["bomb"]:
        if b["event"] in ("finish_plant", "defuse"):
            text = "Bomba plantada" if b["event"] == "finish_plant" else "Bomba desarmada"
            out.append((b["tick"], text, text, None))
    return sorted(out, key=lambda e: e[0])


def build(detail: dict, replays: dict[int, dict]) -> tuple[str, dict[str, dict]]:
    """Texto da partida e os lances citáveis: código -> {round, tick, clock, text, weapon}."""
    alias = aliases(detail["scoreboard"])
    real = {p["name"]: alias[p["steamid"]] for p in detail["scoreboard"] if p["name"]}
    info, lines, events = detail["info"], [], {}
    results = {"win": "vitória", "loss": "derrota", "tie": "empate"}
    lines.append(
        f"Mapa {info['map']}, {info['rounds_won']}-{info['rounds_lost']} ({results[info['result']]})"
    )

    lines.append("\n# Placar (K/D/A, ADR, KAST)")
    for p in detail["scoreboard"]:
        lines.append(
            f"{alias[p['steamid']]}: {p['kills']}/{p['deaths']}/{p['assists']}, "
            f"{p['adr'] or 0:.0f}, {p['kast'] or 0:.0f}%"
        )

    lines.append("\n# Métricas de VOCÊ (na partida | outros 9 jogadores | suas partidas anteriores)")
    for m in detail["metrics"]:
        if m["value"] is None:
            continue
        past = detail["history"].get(m["key"])
        cells = [f"{v:.2f}".rstrip("0").rstrip(".") if v is not None else "-" for v in (m["value"], m["reference"], past)]
        lines.append(f"{m['label']}{' (%)' if m['unit'] == '%' else ''}: {' | '.join(cells)} (amostra: {m['sample']} {m['sample_label']})")

    score = [0, 0]
    for r in detail["rounds"]:
        won = r["side"] == r["winner"]
        mine, theirs = (r["buy_ct"], r["buy_t"]) if r["side"] == "CT" else (r["buy_t"], r["buy_ct"])
        lines.append(
            f"\n# Rodada {r['num']}, de {r['side']}, {'ganha' if won else 'perdida'} por "
            f"{REASONS.get(r['reason'], r['reason'])}, placar antes {score[0]}-{score[1]}, "
            f"compra {BUYS.get(mine, '?')} contra {BUYS.get(theirs, '?')}"
        )
        score[0 if won else 1] += 1
        if (replay := replays.get(r["num"])) is None:
            continue
        q = _Round(replay, alias)
        if q.me is not None:
            lines.append(f"Caminho de VOCÊ: {q.path()}")
        signals = defaultdict(list)
        for m in r["mistakes"]:
            text = m["text"]
            for name in sorted(real, key=len, reverse=True):
                text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", real[name], text)
            signals[m["tick"]].append(text.replace("do aliado Aliado", "do Aliado"))
        found = _round_events(q)
        for n, (tick, text, short, weapon) in enumerate(found, 1):
            code = f"{r['num']}.{n}"
            events[code] = {"round": r["num"], "tick": tick, "clock": q.clock(tick), "text": short, "weapon": weapon}
            lines.append(f"[{code}] {q.clock(tick)} {text}")
            if "matou VOCÊ" in text:
                lines += [f"  sinal: {s}" for s in signals.pop(tick, [])]
        lines += [f"  sinal em {q.clock(t)}: {s}" for t, texts in signals.items() for s in texts]
    return "\n".join(lines), events
