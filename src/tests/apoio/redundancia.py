"""Tabelas de redundância/desperdício sintéticas (`overlap.redundancy.Waste`) partilhadas pelos testes
das métricas (metricas/test_redundancy.py), das páginas (paginas/test_redundancy_page.py) e do
regenerate (pipeline/test_regenerate.py). Fatores redondos: 1 kg CO2 por km, 52 semanas."""

from __future__ import annotations

from datetime import date

import pandas as pd

from overlap.redundancy import Redundancy, Waste, WasteFactors

MONDAY = date(2026, 11, 9)

FACTORS = WasteFactors(fleet_total=1, fleet_electric=0, diesel_l_per_km=1.0, electric_kwh_per_km=0.0,
                       diesel_kg_co2_per_l=1.0, grid_kg_co2_per_kwh=0.0, weeks_per_year=52)


def make_waste(lines: dict[str, float], corridors: list[tuple[str, str, float]] | None = None) -> Waste:
    """lines = {linha: km a par do metro}; corridors = (estação a, estação b, km). Semana com dia útil,
    sábado e domingo; nomes com "<b>" para os testes de escape das páginas."""
    by_line = pd.DataFrame({
        "line": list(lines), "viagens": [10] * len(lines), "km": [100.0] * len(lines),
        "km_metro": list(lines.values()), "pct_km_metro": [v for v in lines.values()],
        "horas": [5.0] * len(lines), "horas_metro": [1.0] * len(lines), "viagens_com_troco_metro": [10] * len(lines),
    }).sort_values("km_metro", ascending=False, kind="mergesort").reset_index(drop=True)
    corridors = corridors or [("Alfa", "Beta", 3.0), ("Gama", "Gama", 1.0)]
    by_corridor = pd.DataFrame({
        "station_a": [c[0] for c in corridors], "station_b": [c[1] for c in corridors],
        "km_metro": [c[2] for c in corridors], "horas_metro": [0.5] * len(corridors),
        "passagens": [4] * len(corridors), "linhas": ["5;<b>"] * len(corridors),
    })
    week = pd.DataFrame({"tipo": ["dia útil", "sábado", "domingo"], "dia": ["2026-11-09", "2026-11-07", "2026-11-08"],
                         "peso": [5, 1, 1], "viagens": [10, 5, 2], "km": [100.0, 50.0, 20.0],
                         "km_metro": [by_line["km_metro"].sum(), 1.0, 1.0], "horas_metro": [1.0, 0.5, 0.5]})
    line_week = by_line[["line", "km_metro", "horas_metro"]].assign(km_metro=lambda d: d["km_metro"] * 7)
    ref = Redundancy("x", MONDAY, by_line, by_corridor)
    return Waste("x", ref, week, line_week, FACTORS)


def make_extension_waste(lines: dict[str, tuple[float, float]], line_corridors: list[tuple]) -> Waste:
    """lines = {linha: (km_metro, horas_metro)} no dia; line_corridors = (linha, a, b, km, horas, passagens).
    A semana-tipo é o dia x 7 (pesos já aplicados)."""
    by_line = pd.DataFrame({"line": list(lines), "viagens": 10, "km": 100.0,
                            "km_metro": [v[0] for v in lines.values()], "pct_km_metro": 0.0, "horas": 5.0,
                            "horas_metro": [v[1] for v in lines.values()], "viagens_com_troco_metro": 1})
    lc = pd.DataFrame(line_corridors, columns=["line", "station_a", "station_b", "km_metro", "horas_metro", "passagens"])
    corridors = lc.groupby(["station_a", "station_b"], as_index=False).agg(
        km_metro=("km_metro", "sum"), horas_metro=("horas_metro", "sum"), passagens=("passagens", "sum"),
        linhas=("line", lambda s: ";".join(sorted(s))))
    week = pd.DataFrame({"tipo": ["dia útil"], "dia": ["2026-11-09"], "peso": [5], "viagens": [10], "km": [100.0],
                         "km_metro": [by_line["km_metro"].sum()], "horas_metro": [by_line["horas_metro"].sum()]})
    line_week = by_line[["line", "km_metro", "horas_metro"]].assign(km_metro=lambda d: d["km_metro"] * 7,
                                                                   horas_metro=lambda d: d["horas_metro"] * 7)
    lc_week = lc.assign(km_metro=lc["km_metro"] * 7, horas_metro=lc["horas_metro"] * 7, passagens=lc["passagens"] * 7)
    return Waste("x", Redundancy("x", MONDAY, by_line, corridors, lc), week, line_week, FACTORS, lc_week)
