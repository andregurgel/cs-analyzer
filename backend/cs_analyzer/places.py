"""Nome do lugar em um ponto do mapa, pelas áreas que o próprio jogo define."""

import json
import re
from functools import lru_cache

from awpy import data as awpy_data

LEVEL_MARGIN = 60  # quanto a altura do getpos pode passar da borda da área
NEAR = (0, 60, 120, 180)  # clique logo ao lado de uma área ainda conta
AROUND = [(0, 1), (1, 0), (0, -1), (-1, 0), (0.7, 0.7), (0.7, -0.7), (-0.7, -0.7), (-0.7, 0.7)]

# Só o que tem tradução usual; Jungle, Banana, Heaven etc. ficam como se fala.
LABELS = {
    "Apartments": "Apartamentos", "BackAlley": "Beco de trás", "Balcony": "Varanda", "Bridge": "Ponte",
    "BombsiteA": "Bomb A", "BombsiteB": "Bomb B", "BDoors": "Portas B", "Connector": "Conector",
    "CTSpawn": "Base CT", "TSpawn": "Base T", "Fountain": "Fonte", "Garage": "Garagem", "House": "Casa",
    "Kitchen": "Cozinha", "Ladder": "Escada de mão", "Library": "Biblioteca", "LongA": "Fundo A",
    "LongDoors": "Portas do fundo", "LowerMid": "Meio baixo", "LowerTunnel": "Túnel baixo", "Mid": "Meio",
    "MidDoors": "Portas do meio", "Middle": "Meio", "Outside": "Fora", "OutsideLong": "Fora do fundo",
    "OutsideTunnel": "Fora do túnel", "PalaceAlley": "Entrada do palácio", "PalaceInterior": "Palácio",
    "Ramp": "Rampa", "Roof": "Telhado", "Ruins": "Ruínas", "SecondMid": "Segundo meio", "Shop": "Mercado",
    "SideAlley": "Beco lateral", "Stairs": "Escada", "Street": "Rua", "TopofMid": "Topo do meio", "TRamp": "Rampa T",
    "Truck": "Caminhão", "Tunnel": "Túnel", "Tunnels": "Túneis", "TunnelStairs": "Escada do túnel",
    "Upstairs": "Andar de cima", "UpperTunnel": "Túnel alto", "Vents": "Dutos", "Water": "Água", "Window": "Janela",
}  # fmt: skip
MAP_LABELS = {("de_mirage", "SnipersNest"): "Janela"}


def label(map_name: str, name: str) -> str:
    known = MAP_LABELS.get((map_name, name)) or LABELS.get(name)
    return known or re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)


@lru_cache(maxsize=1)
def _areas() -> dict:
    return json.loads(awpy_data.callouts_path().read_bytes())


def _column(planes: list, x: float, y: float) -> tuple[float, float] | None:
    """Alturas (mínima, máxima) da área neste ponto; None se ele estiver fora dela."""
    low, high = float("-inf"), float("inf")
    for a, b, c, d in planes:
        rest = d - a * x - b * y
        if abs(c) < 1e-6:
            if rest < 0:
                return None
        elif c > 0:
            high = min(high, rest / c)
        else:
            low = max(low, rest / c)
    return (low, high) if low <= high else None


def _at(areas: list, x: float, y: float, z: float | None, wanted) -> str | None:
    for area in areas:
        column = _column(area["planes"], x, y)
        if not column:
            continue
        low, high = column
        if low - LEVEL_MARGIN <= z <= high + LEVEL_MARGIN if z is not None else wanted((low + high) / 2):
            return area["name"]
    return None


def find(map_name: str, x: float, y: float, z: float | None = None, level: str = "upper", lower: float | None = None):
    """Nome do lugar, ou None. Sem altura (marca feita no mapa), vale o andar escolhido."""

    def wanted(middle: float) -> bool:
        return lower is None or (middle < lower) == (level == "lower")

    areas = _areas().get(map_name, [])
    for distance in NEAR:
        for dx, dy in AROUND if distance else [(0, 0)]:
            name = _at(areas, x + dx * distance, y + dy * distance, z, wanted)
            if name:
                return label(map_name, name)
    # Em Train quase tudo fica no andar "inferior": vale o nome que houver no ponto.
    name = _at(areas, x, y, z, lambda _: True)
    return label(map_name, name) if name else None
