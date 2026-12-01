"""Mapa de linhas sobrepostas (visualizations/lines_map.py; 16 % de cobertura até à auditoria de
2026-11-30). A camada de pontos de interesse e a caixa "Mostrar linha" falhavam só com um print:
o mapa saía incompleto e o regenerate ficava verde. Agora falham a sério. Escreve só em tmp_path."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("folium")

from tests.apoio.feeds import require_dataset  # noqa: E402
from visualizations.lines_map import create_overlap_lines_map  # noqa: E402


@pytest.fixture
def feeds() -> None:
    require_dataset("smtuc")
    require_dataset("metrobus")


def _lines_data(page: str) -> dict:
    """O JSON das linhas embutido para a caixa "Mostrar linha"."""
    match = re.search(r"var __LINES_DATA__ = (\{.*?\});\n", page, flags=re.DOTALL)
    assert match, "dados da caixa 'Mostrar linha' não encontrados na página"
    return json.loads(match.group(1))


@pytest.mark.integration
def test_map_has_the_poi_layer_and_every_line_in_the_search_box(feeds: None, tmp_path: Path) -> None:
    page = Path(create_overlap_lines_map(tmp_path / "linhas.html")).read_text(encoding="utf-8")
    assert "__LINES_DATA_JSON__" not in page
    assert "Polos de emprego" in page and "Outros locais concorridos" in page
    data = _lines_data(page)
    assert len(data) > 50 and all(len(v["coords"]) >= 1 for v in data.values())


@pytest.mark.integration
def test_missing_or_broken_poi_catalog_fails(feeds: None, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        create_overlap_lines_map(tmp_path / "a.html", points_of_interest_csv=tmp_path / "nao_existe.csv")
    broken = tmp_path / "poi.csv"
    broken.write_text("nome,categoria\nX,emprego\n", encoding="utf-8")  # sem lat/lon
    with pytest.raises(KeyError):
        create_overlap_lines_map(tmp_path / "b.html", points_of_interest_csv=broken)
