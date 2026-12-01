"""Catálogo de pontos de interesse: a FONTE é a lista POINTS_OF_INTEREST de
population/points_of_interest.py, mas o código lê data/points_of_interest.csv, que só se atualiza à
mão. Sem este teste (auditoria de 2026-11-30) uma edição da lista sem exportar mudava os números da
lista para quem a lê e não os das páginas. Escreve só em tmp_path."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import POINTS_OF_INTEREST_CSV
from paths import project_path
from population.points_of_interest import POINTS_OF_INTEREST, export_to_csv

REGENERATE = "cd src && python -m population.points_of_interest"


def test_published_csv_is_the_export_of_the_list(tmp_path: Path) -> None:
    exported = export_to_csv(tmp_path / "poi.csv").read_bytes().replace(b"\r\n", b"\n")
    published = project_path(POINTS_OF_INTEREST_CSV).read_bytes().replace(b"\r\n", b"\n")
    assert exported == published, f"data/points_of_interest.csv desatualizado face à lista - regenerar com: {REGENERATE}"


def test_names_are_unique_and_coordinates_inside_coimbra() -> None:
    df = pd.read_csv(project_path(POINTS_OF_INTEREST_CSV))
    assert len(df) == len(POINTS_OF_INTEREST)
    assert df["nome"].is_unique
    # caixa larga à volta do concelho de Coimbra: apanha lat/lon trocadas ou um sinal perdido
    assert df["lat"].between(40.05, 40.35).all() and df["lon"].between(-8.65, -8.25).all()
