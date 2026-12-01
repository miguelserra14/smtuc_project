"""Zonas BGRI e paragens sintéticas (geopandas) partilhadas por populacao/test_underserved_ranking.py e
pipeline/test_regenerate.py. Quem importa este módulo salta sem geopandas."""

from __future__ import annotations

import pandas as pd
import pytest

gpd = pytest.importorskip("geopandas")
from shapely.geometry import Point  # noqa: E402

# Pontos em EPSG:3763 (metros) perto de Coimbra; quadrados de 100 m à volta.
_X0, _Y0 = -26_000.0, 62_000.0


def make_zones(rows: list[tuple[str, float, float, float]]):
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


def make_stops(zones) -> pd.DataFrame:
    pts = zones.geometry.centroid.to_crs("EPSG:4326")
    return pd.DataFrame({"stop_name": ["Paragem <A>", "Paragem B"], "stop_lat": [pts.y.iloc[0], pts.y.iloc[2]],
                         "stop_lon": [pts.x.iloc[0], pts.x.iloc[2]]})
