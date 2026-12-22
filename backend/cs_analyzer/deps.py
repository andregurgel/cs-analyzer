"""Dependências comuns às rotas."""

from fastapi import Header, HTTPException


def local_action(x_cs_analyzer: str | None = Header(None)) -> None:
    """Ações só com o cabeçalho do app: outro site aberto no navegador não consegue enviá-lo."""
    if not x_cs_analyzer:
        raise HTTPException(403, "Cabeçalho X-CS-Analyzer ausente.")
