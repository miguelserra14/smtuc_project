"""Resumo das esperas metro <-> autocarro - regra ÚNICA (auditoria de 2026-11-30).

As esperas em si vêm de `overlap.transit.compute_transfer_waits` (uma por chegada; None = sem
ligação). Este módulo só as resume: mediana, cobertura até 10 min, perda acima de 15 min (ou sem
ligação), por faixa do dia. Antes havia quatro cópias destas contas - a busca de fase e os
snapshots (`scripts/search_phase_shift.sense_metrics`), o resumo e o mapa de calor das páginas da
54 (`visualizations/integration.py`) e o CSV de métricas de ligação
(`transit.build_metro_bus_connection_metrics`) -, iguais por acaso e não por construção.

Só depende de pandas, para poder ser importado por `transit` e por `phase` sem ciclos.
"""

from __future__ import annotations

from typing import Iterable

import pandas as pd

GOOD_WAIT_MIN = 10.0  # "cobertura": espera até 10 min (inclusive)
LOST_WAIT_MIN = 15.0  # "perda": espera acima de 15 min, ou nenhum autocarro

# Faixas do dia pela hora da chegada que dispara a espera: (nome, hora inicial, hora final exclusiva).
PERIODS = (("manha", 6, 12), ("meio_dia", 12, 17), ("tarde_noite", 17, 24))


def period_label(seconds: int) -> str:
    """Faixa do dia ("manha", "meio_dia", "tarde_noite") de uma hora em segundos; "fora_faixa" fora delas."""
    hour = int(seconds // 3600)
    for name, start_h, end_h in PERIODS:
        if start_h <= hour < end_h:
            return name
    return "fora_faixa"


def wait_class(wait_min: float | None) -> str:
    """Classe de uma espera para as tabelas: "<=10", "10-15", ">15" ou "sem_ligacao"."""
    if wait_min is None:
        return "sem_ligacao"
    if wait_min <= GOOD_WAIT_MIN:
        return "<=10"
    if wait_min <= LOST_WAIT_MIN:
        return "10-15"
    return ">15"


def _as_series(waits: Iterable[float | None]) -> pd.Series:
    return waits.astype("float") if isinstance(waits, pd.Series) else pd.Series(list(waits), dtype="float")


def coverage_pct(waits: Iterable[float | None], threshold_min: float = GOOD_WAIT_MIN) -> float:
    """% das chegadas com autocarro até `threshold_min` minutos (sem ligação conta como falha); NaN sem chegadas."""
    s = _as_series(waits)
    return float((s <= float(threshold_min)).sum() / len(s) * 100.0) if len(s) else float("nan")


def lost_pct(waits: Iterable[float | None], threshold_min: float = LOST_WAIT_MIN) -> float:
    """% das chegadas com espera acima de `threshold_min` ou sem ligação; NaN sem chegadas."""
    s = _as_series(waits)
    return float(((s > float(threshold_min)) | s.isna()).sum() / len(s) * 100.0) if len(s) else float("nan")


def wait_summary(waits: Iterable[float | None], lost_after_min: float = LOST_WAIT_MIN) -> dict[str, float]:
    """Resumo de uma lista de esperas (minutos; None/NaN = sem ligação).

    `n` conta todas as chegadas; mediana, média e percentis só as que têm ligação; cobertura e
    perda dividem por todas. Valores sem definição (lista vazia, nenhuma ligação) saem NaN - cada
    chamador decide se mostra "–", None ou 0."""
    s = _as_series(waits)
    valid = s.dropna()
    nan = float("nan")
    return {
        "n": float(len(s)),
        "median": float(valid.median()) if len(valid) else nan,
        "mean": float(valid.mean()) if len(valid) else nan,
        "p75": float(valid.quantile(0.75)) if len(valid) else nan,
        "p90": float(valid.quantile(0.90)) if len(valid) else nan,
        "max": float(valid.max()) if len(valid) else nan,
        "cov10": coverage_pct(s, GOOD_WAIT_MIN),
        "lost": lost_pct(s, lost_after_min),
    }


def none_if_nan(value: float, decimals: int | None = 2) -> float | None:
    """NaN -> None; senão o valor arredondado a `decimals` casas (None = sem arredondar)."""
    if value != value:
        return None
    return round(value, decimals) if decimals is not None else value
