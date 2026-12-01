"""Vista invertida no tempo e pesquisa "chegar até" (N4.1): gtfs.reverse_time, overlap/arrive_by.py
e population/poi_access.py. Feeds sintéticos em memória; não escreve nada."""

from __future__ import annotations

import pandas as pd
import pytest

from gtfs_processing.gtfs import (
    GTFSData,
    TIME_REVERSAL_HORIZON_S,
    base_dataset,
    reverse_time,
    split_time_reversed,
    time_reversed_view,
)
from overlap.arrive_by import reversed_departure

H = 3600


def _feed() -> GTFSData:
    """A e B a ~2 km (longe para ir a pé). t1: A 08:00 -> B 08:20; t2: A 08:15 -> B 08:35;
    t3 (C -> A -> B, com paragem intermédia) 07:40 / 07:50 / 08:05."""
    stops = pd.DataFrame([("A", 40.20, -8.40), ("B", 40.218, -8.40), ("C", 40.182, -8.40)],
                         columns=["stop_id", "stop_lat", "stop_lon"])
    calendar = pd.DataFrame([("U", 1, 1, 1, 1, 1, 0, 0, 20260101, 20261231)],
                            columns=["service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
                                     "saturday", "sunday", "start_date", "end_date"])
    rows = [("t1", "A", 1, 8 * H, 8 * H), ("t1", "B", 2, 8 * H + 1200, 8 * H + 1200),
            ("t2", "A", 1, 8 * H + 900, 8 * H + 900), ("t2", "B", 2, 8 * H + 2100, 8 * H + 2100),
            ("t3", "C", 1, 7 * H + 2400, 7 * H + 2400), ("t3", "A", 2, 7 * H + 3000, 7 * H + 3060),
            ("t3", "B", 3, 8 * H + 300, 8 * H + 300)]
    st = pd.DataFrame(rows, columns=["trip_id", "stop_id", "stop_sequence", "arrival_seconds", "departure_seconds"])
    st["arrival_time"] = st["arrival_seconds"].map(lambda s: f"{s // H:02d}:{s % H // 60:02d}:00")
    st["departure_time"] = st["departure_seconds"].map(lambda s: f"{s // H:02d}:{s % H // 60:02d}:00")
    trips = pd.DataFrame({"trip_id": ["t1", "t2", "t3"], "service_id": "U", "route_id": "r"})
    return GTFSData(routes=pd.DataFrame({"route_id": ["r"], "route_short_name": ["1"]}), trips=trips, stop_times=st,
                    stops=stops, shapes=pd.DataFrame(), calendar=calendar, calendar_dates=pd.DataFrame())


def test_view_names() -> None:
    assert time_reversed_view("smtuc-sem-54") == "smtuc-sem-54@invertido"
    assert split_time_reversed("metro@invertido") == ("metro", True) and split_time_reversed("metro") == ("metro", False)
    assert base_dataset("smtuc-sem-54@invertido") == "smtuc"
    with pytest.raises(ValueError, match="já é"):
        time_reversed_view("metro@invertido")


def test_reverse_time_mirrors_order_and_times() -> None:
    rev = reverse_time(_feed())
    t3 = rev.stop_times[rev.stop_times["trip_id"] == "t3"].sort_values("stop_sequence")
    assert list(t3["stop_id"]) == ["B", "A", "C"]  # ao contrário
    a = t3[t3["stop_id"] == "A"].iloc[0]
    # em A: chegou 07:50, partiu 07:51 -> invertido: chega K - 07:51, parte K - 07:50
    assert (a["arrival_seconds"], a["departure_seconds"]) == (TIME_REVERSAL_HORIZON_S - (7 * H + 3060), TIME_REVERSAL_HORIZON_S - (7 * H + 3000))
    assert a["arrival_time"] == "40:09:00"  # 48:00 - 07:51
    twice = reverse_time(rev).stop_times.sort_values(["trip_id", "stop_sequence"]).reset_index(drop=True)
    orig = _feed().stop_times.sort_values(["trip_id", "stop_sequence"]).reset_index(drop=True)
    for col in ("stop_id", "arrival_seconds", "departure_seconds", "arrival_time", "departure_time"):
        assert twice[col].tolist() == orig[col].tolist()


def test_reverse_time_refuses_times_beyond_the_horizon() -> None:
    feed = _feed()
    st = feed.stop_times.copy()
    st.loc[0, "arrival_seconds"] = TIME_REVERSAL_HORIZON_S + 1
    with pytest.raises(ValueError, match="horas acima"):
        reverse_time(GTFSData(**{**feed.__dict__, "stop_times": st}))


@pytest.fixture
def synthetic_feeds(monkeypatch: pytest.MonkeyPatch):
    from overlap import overlap

    feed = _feed()
    feeds = {"x": feed, "x@invertido": reverse_time(feed)}
    monkeypatch.setattr(overlap, "load_gtfs_cached", lambda name: feeds[name])
    return overlap


@pytest.mark.parametrize("deadline, expected_min_at_a", [
    ("08:30:00", 30.0),   # t2 chega às 08:35, tarde: só serve a t1 (parte 08:00)
    ("08:40:00", 25.0),   # t2 (parte 08:15) chega às 08:35
    ("08:10:00", 19.0),   # só a t3: parte de A às 07:51, chega a B às 08:05
])
def test_arrive_by_gives_the_latest_departure_that_still_arrives(synthetic_feeds, deadline, expected_min_at_a) -> None:
    # Chegar a B até `deadline`: a partir de A, o tempo é deadline - partida mais tardia que chega a tempo.
    lat_b, lon_b = 40.218, -8.40
    stops = synthetic_feeds._reachable_stops_multimodal_now(
        datasets=("x@invertido",), origin_lat=lat_b, origin_lon=lon_b, day_str="2026-11-09",
        time_str=reversed_departure(deadline), max_min=120,
    ).set_index("stop_id")
    assert stops.loc["A", "reach_min"] == pytest.approx(expected_min_at_a)


def test_arrive_by_c_uses_the_through_trip(synthetic_feeds) -> None:
    stops = synthetic_feeds._reachable_stops_multimodal_now(
        datasets=("x@invertido",), origin_lat=40.218, origin_lon=-8.40, day_str="2026-11-09",
        time_str=reversed_departure("08:10:00"), max_min=120,
    ).set_index("stop_id")
    assert stops.loc["C", "reach_min"] == pytest.approx(30.0)  # parte de C às 07:40


def test_reversed_departure() -> None:
    assert reversed_departure("08:30:00") == "39:30:00"


def test_poi_access_averages_over_arrival_times() -> None:
    from population.poi_access import poi_access

    merged = pd.DataFrame({"N_INDIVIDUOS": [100, 50, 10]})
    points = pd.DataFrame({"nome": ["Polo"], "categoria": ["emprego"], "confianca": ["boa"], "pessoas_estimadas": [500],
                           "lat": [40.2], "lon": [-8.4]})
    minutes = {"08:00:00": [10.0, 40.0, float("inf")], "08:20:00": [10.0, 20.0, float("inf")]}

    def fake_reach(m, lat, lon, datasets, day, t):
        return pd.DataFrame({"reach_min": minutes[t]})

    row = poi_access(merged, points, ("x",), "2026-11-09", list(minutes), 30, reach_fn=fake_reach).iloc[0]
    assert (row["populacao_acesso_min"], row["populacao_acesso_max"], row["populacao_acesso_media"]) == (100, 150, 125)
    assert row["tempo_medio_ponderado_min"] == pytest.approx(((10 * 100 + 40 * 50) / 150 + (10 * 100 + 20 * 50) / 150) / 2)
    assert row["chegadas"] == "08:00:00-08:20:00/2"


def test_points_catalog_has_unique_names_and_deadlines_follow_the_config(monkeypatch: pytest.MonkeyPatch) -> None:
    import config
    from population.poi_access import arrival_deadlines, load_all_points

    assert len(load_all_points()) >= 1
    monkeypatch.setattr(config, "POI_ACCESS_ARRIVAL_START", "08:00:00")
    monkeypatch.setattr(config, "POI_ACCESS_ARRIVAL_END", "09:00:00")
    monkeypatch.setattr(config, "POI_ACCESS_ARRIVAL_STEP_MIN", 20)
    assert arrival_deadlines() == ["08:00:00", "08:20:00", "08:40:00"]
