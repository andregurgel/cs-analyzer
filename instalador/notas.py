"""Escreve as notas da versão atual, para publicar no GitHub: python notas.py <versão> <saída>."""

import json
import sys
from pathlib import Path

data = json.loads((Path(__file__).parents[1] / "backend/cs_analyzer/novidades.json").read_text("utf-8"))
found = next((v for v in data["versoes"] if v["versao"] == sys.argv[1]), None)
if found is None:
    sys.exit(f"Descreva a versão {sys.argv[1]} em backend/cs_analyzer/novidades.json.")
Path(sys.argv[2]).write_text("".join(f"- {item}\n" for item in found["itens"]), "utf-8")
if not data["repositorio"]:
    print("AVISO: 'repositorio' vazio em novidades.json: esta versão não vai avisar sobre atualizações.")
