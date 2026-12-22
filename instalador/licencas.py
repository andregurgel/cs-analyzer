"""Reúne as licenças do que vai no instalador: python licencas.py <node_modules> <saída>."""

import json
import sys
from importlib.metadata import distributions
from pathlib import Path

modules, output = Path(sys.argv[1]), Path(sys.argv[2])
BUILD_ONLY = {"pip", "setuptools", "altgraph", "pefile", "pyinstaller-hooks-contrib"}
parts: dict[str, str] = {}


def is_license(name: str) -> bool:
    return name.lower().startswith(("license", "licence", "copying", "notice"))


for dist in distributions():
    name = dist.metadata["Name"]
    if name.lower() in BUILD_ONLY:
        continue
    texts = [
        dist.locate_file(f).read_text("utf-8", "replace") for f in dist.files or [] if is_license(f.name)
    ]
    declared = dist.metadata.get("License-Expression") or dist.metadata.get("License", "").split("\n")[0]
    parts[f"{name} {dist.version}"] = "\n\n".join(texts) or f"Licença: {declared or 'não informada'}"

# O pacote do awpy não traz o texto da licença.
awpy = next(k for k in parts if k.startswith("awpy "))
parts[awpy] = Path(__file__).with_name("licenca-awpy.txt").read_text("utf-8")

parts["boiler-writter 1.7.0"] = (
    Path(__file__).with_name("licenca-boiler-writter.txt").read_text("utf-8")
)

python_license = Path(sys.base_prefix) / "LICENSE.txt"
parts["Python " + sys.version.split()[0]] = python_license.read_text("utf-8", "replace")

# Dependências de produção do frontend, inclusive as indiretas.
root = json.loads((modules.parent / "package.json").read_text("utf-8"))
queue = [*root["dependencies"], "tailwindcss"]
seen = set()
while queue:
    name = queue.pop()
    folder = modules / name
    if name in seen or not (folder / "package.json").exists():
        continue
    seen.add(name)
    package = json.loads((folder / "package.json").read_text("utf-8"))
    texts = [f.read_text("utf-8", "replace") for f in folder.iterdir() if f.is_file() and is_license(f.name)]
    parts[f"{name} {package['version']}"] = "\n\n".join(texts) or f"Licença: {package.get('license')}"
    if name != "shadcn":  # as dependências dele são da linha de comando e não vão na página
        queue += package.get("dependencies", {})

line = "=" * 80
output.write_text(
    "O CS Analyzer inclui os componentes abaixo.\n\n"
    + "\n\n".join(f"{line}\n{k}\n{line}\n{parts[k].strip()}" for k in sorted(parts, key=str.lower)),
    "utf-8",
)
print(len(parts), "licenças; sem texto:", [k for k, v in parts.items() if v.startswith("Licença:")])
