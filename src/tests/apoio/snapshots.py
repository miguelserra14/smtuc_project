"""Snapshots de métricas sintéticos (formato de scripts/snapshot_metrics.py) dos quatro degraus
usados nas páginas de comparação: A (BEFORE), B (MIDDLE), A′ (SEM54) e C (AFTER). Partilhados por
paginas/test_scenario_comparison.py e pipeline/test_regenerate.py; só em memória."""

from __future__ import annotations

import pandas as pd


def make_snapshot(scenario: str, day: str, values: dict[tuple[str, str, str], object]) -> pd.DataFrame:
    rows = [
        ("meta", "snapshot", "cenario", scenario),
        ("meta", "dados", "dia_referencia", day),
        ("meta", "dados", "hora_isocrona", "08:20:00"),
        ("meta", "dados", "smtuc", f"smtuc_{scenario}"),
        ("meta", "dados", "metro", f"metro_{scenario}"),
        ("overlap_resumo", "total", "walk_distance_threshold", "240"),
        ("overlap_resumo", "total", "TEMPORAL_OVERLAP_MAX_MIN", "5"),
    ]
    rows += [(*k, str(v)) for k, v in values.items()]
    return pd.DataFrame(rows, columns=["section", "key", "metric", "value"])


BEFORE = make_snapshot("antes", "2026-05-11", {
    ("overlap_resumo", "total", "overlap_lines"): 68,
    ("overlap_resumo", "total", "total_overlap_extension_m"): 103560.8,
    ("overlap_resumo", "total", "temporal_overlap_pct"): 92.3,
    ("isocrona", "total", "tempo_medio_ponderado_min"): 39.5,
    ("isocrona", "faixa 0-10", "populacao"): 14141,
    ("populacao", "sem_oferta", "populacao"): 13701,
    ("esperas_54", "Portagem metro→bus | atual", "median"): 19.0,
    ("esperas_54", "Portela metro→bus | atual", "median"): 15.3,
})
# Cenário do meio (N1): mesmo SMTUC do BEFORE, mesmo metro do AFTER.
MIDDLE = make_snapshot("fase2_ep212", "2026-11-09", {
    ("overlap_resumo", "total", "total_overlap_extension_m"): 398216.5,
    ("esperas_54", "Portagem metro→bus | atual", "median"): 18.5,
})
MIDDLE.loc[MIDDLE["metric"] == "smtuc", "value"] = "smtuc_antes"
MIDDLE.loc[MIDDLE["metric"] == "metro", "value"] = "metro_fase2"
# A′ (N2.3): o SMTUC do BEFORE sem a 54 (vista do dataset), o mesmo metro; sem esperas da 54.
SEM54 = make_snapshot("antes_sem54", "2026-05-11", {
    ("overlap_resumo", "total", "total_overlap_extension_m"): 100000.0,
    ("populacao", "sem_oferta", "populacao"): 14000,
})
SEM54.loc[SEM54["metric"] == "smtuc", "value"] = "smtuc_antes-sem-54"
SEM54.loc[SEM54["metric"] == "metro", "value"] = "metro_antes"
AFTER = make_snapshot("fase2", "2026-11-09", {
    ("overlap_resumo", "total", "overlap_lines"): 86,
    ("overlap_resumo", "total", "total_overlap_extension_m"): 338075.3,
    ("overlap_resumo", "total", "temporal_overlap_pct"): 97.84,
    ("isocrona", "total", "tempo_medio_ponderado_min"): 35.6858,
    ("isocrona", "faixa 0-10", "populacao"): 16633,
    ("populacao", "sem_oferta", "populacao"): 13534,
    ("esperas_54", "Portagem metro→bus | atual", "median"): 18.965,  # arredonda para 19,0
    ("esperas_54", "Portagem metro→bus | otimizado", "median"): 18.535,
    ("esperas_54", "Portagem metro→bus | melhorado", "median"): 9.08,
    ("esperas_54", "Portela metro→bus | atual", "median"): 19.75,
    ("esperas_54", "Portela metro→bus | otimizado", "median"): 19.75,
    ("esperas_54", "Portela metro→bus | melhorado", "median"): 17.68,
})
