"""As zonas que mais precisam (N4.0): population/underserved_ranking.py e a página.

Zonas sintéticas em memória (geopandas); escreve só em tmp_path."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

gpd = pytest.importorskip("geopandas")
from shapely.geometry import Point  # noqa: E402

from population.underserved_ranking import coverage_summary, nearest_stops, underserved_ranking  # noqa: E402
from visualizations.underserved_page import create_underserved_html  # noqa: E402

# Pontos em EPSG:3763 (metros) perto de Coimbra; quadrados de 100 m à volta.
_X0, _Y0 = -26_000.0, 62_000.0


def _zones(rows: list[tuple[str, float, float, float]]):
    """rows = (código, metros para leste, população, partidas)."""
    return gpd.GeoDataFrame(
        {
            "BGRI2021": [r[0] for r in rows],
            "N_INDIVIDUOS": [r[2] for r in rows],
            "supply_departures": [r[3] for r in rows],
            "underservice_score": [r[2] / (r[3] + 1.0) for r in rows],
        },
        geometry=[Point(_X0 + r[1], _Y0).buffer(50, cap_style=3) for r in rows],
        crs="EPSG:3763",
    )


def _stops(zones) -> pd.DataFrame:
    pts = zones.geometry.centroid.to_crs("EPSG:4326")
    return pd.DataFrame({"stop_name": ["Paragem <A>", "Paragem B"], "stop_lat": [pts.y.iloc[0], pts.y.iloc[2]],
                         "stop_lon": [pts.x.iloc[0], pts.x.iloc[2]]})


def test_ranking_orders_by_index_and_joins_the_previous_scenario() -> None:
    before = _zones([("z1", 0, 300, 0), ("z2", 500, 100, 9), ("z3", 1000, 50, 0)])
    after = _zones([("z1", 0, 300, 4), ("z2", 500, 100, 9), ("z3", 1000, 50, 0)])
    ranking = underserved_ranking(before, after, _stops(after), top_n=2)
    assert list(ranking["zona"]) == ["z1", "z3"]  # 300/5 = 60 > 50/1 = 50 > 100/10 = 10
    z1 = ranking.iloc[0]
    assert (z1["partidas_antes"], z1["partidas_depois"], z1["indice_antes"], z1["indice_depois"]) == (0, 4, 300, 60)
    assert z1["perto_de"] == "Paragem <A>" and z1["distancia_m"] < 1.0
    assert ranking.iloc[1]["perto_de"] == "Paragem B"


def test_ties_break_by_population_then_code() -> None:
    zones = _zones([("b", 0, 10, 0), ("a", 500, 10, 0), ("c", 1000, 20, 1)])
    # índice 10 nas três (10/1, 10/1, 20/2): a c tem mais população; a e b empatam e vão pelo código
    assert list(underserved_ranking(zones, zones, _stops(zones), top_n=3)["zona"]) == ["c", "a", "b"]


def test_coverage_summary_counts_zones_without_supply() -> None:
    s = coverage_summary(_zones([("z1", 0, 300, 0), ("z2", 500, 100, 9)]))
    assert s == {"populacao": 400.0, "populacao_sem_oferta": 300.0, "zonas": 2, "zonas_sem_oferta": 1}


def test_nearest_stops_needs_coordinates() -> None:
    with pytest.raises(ValueError, match="coordenadas"):
        nearest_stops([40.2], [-8.4], pd.DataFrame({"stop_name": ["x"], "stop_lat": [None], "stop_lon": [None]}))


def test_underserved_page(tmp_path: Path) -> None:
    before = _zones([("z1", 0, 300, 0), ("z2", 500, 100, 9), ("z3", 1000, 50, 0)])
    after = _zones([("z1", 0, 300, 4), ("z2", 500, 100, 9), ("z3", 1000, 50, 0)])
    ranking = underserved_ranking(before, after, _stops(after), top_n=3)
    csv = tmp_path / "s.csv"
    page = Path(create_underserved_html(tmp_path / "s.html", ranking, coverage_summary(before), coverage_summary(after),
                                        "C & cia", "D", "09/11/2026", 500.0, csv_path=csv)).read_text(encoding="utf-8")
    assert "C &amp; cia" in page and "Paragem &lt;A&gt;" in page and "<A>" not in page
    assert "As 3 zonas que mais precisam em D" in page
    assert "350" in page and "50" in page  # população sem oferta: 350 em C, 50 em D
    assert 'class="trend-melhor">−300' in page  # menos 300 pessoas sem oferta
    assert 'class="trend-melhor">+4' in page  # mais 4 partidas na z1
    assert len(pd.read_csv(csv)) == 3
