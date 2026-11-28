"""Onde investir (N4.2): population/where_to_invest.py e a página. Feeds e acessos sintéticos em
memória; escreve só em tmp_path."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from gtfs_processing.gtfs import GTFSData
from population.where_to_invest import (
    INVEST_COLUMNS,
    distance_matrix,
    group_places,
    line_passages,
    lines_near,
    where_to_invest,
)
from visualizations.invest_page import create_invest_html, short_name

MONDAY = date(2026, 11, 9)
# ~111 m por milésimo de grau de latitude.
LAT0, LON0 = 40.20, -8.40


def _points() -> pd.DataFrame:
    return pd.DataFrame({
        "nome": ["Parque (zona)", "Fábrica (sede)", "Hospital"],
        "categoria": ["emprego", "emprego", "outro"],
        "confianca": ["boa", "media", "boa"],
        "pessoas_estimadas": [100, 50, 900],
        "lat": [LAT0, LAT0, LAT0 + 0.02],
        "lon": [LON0, LON0, LON0],
    })


def _feed() -> GTFSData:
    """Linha 1: paragem P1 junto ao Parque, duas viagens no dia útil (+ uma ao domingo, que não conta).
    Linha 2: P2 a ~1,1 km do Parque e P3 junto ao Hospital, uma viagem."""
    stops = pd.DataFrame([("P1", LAT0 + 0.001, LON0), ("P2", LAT0 + 0.010, LON0), ("P3", LAT0 + 0.0201, LON0)],
                         columns=["stop_id", "stop_lat", "stop_lon"])
    calendar = pd.DataFrame([("U", 1, 1, 1, 1, 1, 0, 0, 20260101, 20261231), ("D", 0, 0, 0, 0, 0, 0, 1, 20260101, 20261231)],
                            columns=["service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
                                     "saturday", "sunday", "start_date", "end_date"])
    trips = pd.DataFrame({"trip_id": ["a1", "a2", "a3", "b1"], "service_id": ["U", "U", "D", "U"],
                          "route_id": ["r1", "r1", "r1", "r2"]})
    st = pd.DataFrame([("a1", "P1", 1), ("a2", "P1", 1), ("a3", "P1", 1), ("b1", "P2", 1), ("b1", "P3", 2)],
                      columns=["trip_id", "stop_id", "stop_sequence"])
    st["arrival_seconds"] = st["departure_seconds"] = 8 * 3600
    st["arrival_time"] = st["departure_time"] = "08:00:00"
    routes = pd.DataFrame({"route_id": ["r1", "r2"], "route_short_name": ["1", "2"]})
    return GTFSData(routes=routes, trips=trips, stop_times=st, stops=stops, shapes=pd.DataFrame(),
                    calendar=calendar, calendar_dates=pd.DataFrame())


def _access(values: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame({"nome": list(values), "populacao_acesso_media": list(values.values()),
                         "tempo_medio_ponderado_min": [30.0] * len(values)})


def test_places_with_the_same_coordinates_are_one_place() -> None:
    places = group_places(_points())
    assert list(places["nome"]) == ["Parque (zona) / Fábrica (sede)", "Hospital"]
    assert list(places["pontos"]) == [2, 1]
    assert places.iloc[0]["pessoas_estimadas"] == 150 and places.iloc[0]["confianca"] == "boa / media"


def test_line_passages_use_only_the_days_trips() -> None:
    passages = line_passages(_feed(), MONDAY)
    assert sorted(passages["trip_id"].unique()) == ["a1", "a2", "b1"]  # a3 é de domingo
    assert set(passages["line"]) == {"1", "2"}


def test_lines_near_gives_the_nearest_stop_and_the_trips_within_the_radius() -> None:
    near = lines_near(group_places(_points()), line_passages(_feed(), MONDAY), 500).set_index(["local", "line"])
    parque = "Parque (zona) / Fábrica (sede)"
    assert near.loc[(parque, "1"), "viagens"] == 2 and near.loc[(parque, "1"), "distancia_m"] < 150
    assert near.loc[(parque, "2"), "viagens"] == 0 and 1000 < near.loc[(parque, "2"), "distancia_m"] < 1200
    assert near.loc[("Hospital", "2"), "viagens"] == 1


def test_where_to_invest_orders_by_least_access_and_picks_the_nearest_line_with_hours() -> None:
    places = group_places(_points())
    near = lines_near(places, line_passages(_feed(), MONDAY), 500)
    parque = "Parque (zona) / Fábrica (sede)"
    freed = pd.DataFrame({"line": ["2", "9"], "horas_novas": [4.0, 0.0]})  # a 9 não tem horas: não conta
    table = where_to_invest(_access({parque: 900, "Hospital": 5000}), _access({parque: 1000, "Hospital": 800}),
                            places, near, freed)
    assert tuple(table.columns) == INVEST_COLUMNS
    assert list(table["local"]) == ["Hospital", parque]  # 800 < 1000 no cenário depois
    hosp, park = table.iloc[0], table.iloc[1]
    assert hosp["linhas_que_servem"] == "2 (1)" and park["linhas_que_servem"] == "1 (2)"
    assert park["linha_com_horas_mais_perto"] == "2" and park["horas_dessa_linha"] == 4.0
    assert (park["populacao_antes"], park["populacao_depois"]) == (900, 1000)


def test_distance_matrix_orders_lines_by_hours() -> None:
    places = group_places(_points())
    near = lines_near(places, line_passages(_feed(), MONDAY), 500)
    freed = pd.DataFrame({"line": ["1", "2"], "horas_novas": [1.0, 3.0]})
    m = distance_matrix(near, freed, ["Hospital"])
    assert list(m.index) == ["2", "1"] and list(m.columns) == ["Hospital"]
    assert m.loc["2", "Hospital"] < 50


def test_page_escapes_and_marks_lines_within_the_radius(tmp_path: Path) -> None:
    table = pd.DataFrame([{
        "local": "<Parque> (zona)", "pontos": 1, "categoria": "emprego", "pessoas_estimadas": 1,
        "populacao_antes": 100.0, "populacao_depois": 120.0, "tempo_antes_min": 40.0, "tempo_depois_min": 38.0,
        "linhas_que_servem": "1 (2), 2 (1), 3 (1), 4 (1), 5 (1), 6 (1), 7 (1)", "viagens_que_servem": 8,
        "linha_com_horas_mais_perto": "2", "distancia_linha_com_horas_m": 300.0, "horas_dessa_linha": 4.0,
    }], columns=list(INVEST_COLUMNS))
    matrix = pd.DataFrame({"<Parque> (zona)": [300.0, np.nan]}, index=["2", "1"])
    out = create_invest_html(tmp_path / "p.html", table, matrix, 35.5, 2, "C", "D", "09/11/2026", 30,
                             "das 08:00 às 09:40", 500, csv_path=tmp_path / "p.csv")
    page = Path(out).read_text(encoding="utf-8")
    assert "&lt;Parque&gt;" in page and "<Parque>" not in page
    assert "e mais 1" in page  # só as 6 primeiras linhas
    assert '<td class="trend-melhor">0,3</td>' in page and "<td>–</td>" in page
    assert (tmp_path / "p.csv").exists()
    assert short_name("A (x) / B - c (y)") == "A / B - c"
