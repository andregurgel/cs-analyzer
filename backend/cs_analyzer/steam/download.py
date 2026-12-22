"""Baixa e descompacta demos dos servidores da Valve."""

import bz2
import re
import urllib.error
import urllib.request
from itertools import count
from pathlib import Path

from .matchlist_pb2 import MatchInfo

DEMO_URL = re.compile(r"https?://replay\d+\.valve\.net/730/\d+_\d+\.dem\.bz2")

CHECK_EVERY_MB = 20


class DemoExpired(Exception):
    pass


def last_round(info: MatchInfo):
    return info.roundstatsall[-1] if info.roundstatsall else info.roundstats_legacy


def match_id(info: MatchInfo) -> str:
    return str(last_round(info).reservationid)


def demo_name(info: MatchInfo) -> str:
    """Mesmo nome que o CS2 dá à demo baixada no jogo."""
    server = info.watchablematchinfo
    return f"match730_{int(match_id(info)):021d}_{server.tv_port:010d}_{server.server_ip}.dem"


def download(info: MatchInfo, folder: Path, check=lambda: None) -> Path:
    """`check` é chamado durante o download e o interrompe lançando uma exceção."""
    url = last_round(info).map
    if not DEMO_URL.fullmatch(url):
        raise DemoExpired
    target = folder / demo_name(info)
    partial = target.with_suffix(".part")
    unzip = bz2.BZ2Decompressor()
    try:
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as out:
            for n in count():
                if n % CHECK_EVERY_MB == 0:
                    check()
                if not (chunk := response.read(1 << 20)):
                    break
                out.write(unzip.decompress(chunk))
        if not unzip.eof:
            raise OSError("Download incompleto.")
        Path(f"{target}.info").write_bytes(info.SerializeToString())
        partial.replace(target)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 404, 410):
            raise DemoExpired from exc
        raise
    finally:
        partial.unlink(missing_ok=True)
    return target
