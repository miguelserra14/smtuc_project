"""Esperas metro <-> autocarro - regras ÚNICAS (auditoria de 2026-11-30).

- A espera de cada chegada: `compute_transfer_waits` (o transbordo a pé = `transfer_minutes`:
  distância real ÷ velocidade + margem); usada pelas tabelas, gráficos, métricas e busca de fase.
- O resumo dessas esperas: mediana, cobertura até 10 min, perda acima de 15 min (ou sem
  ligação), por faixa do dia. Antes havia quatro cópias destas contas - a busca de fase e os
  snapshots (`scripts/search_phase_shift.sense_metrics`), o resumo e o mapa de calor das páginas
  da 54 (`visualizations/integration.py`) e o CSV de métricas de ligação
  (`overlap.connection_metrics`) -, iguais por acaso e não por construção.

Não importa nenhum outro módulo de `overlap`, para poder ser importado por `transit`, `phase` e
`connection_metrics` sem ciclos.
"""

from __future__ import annotations

import math
from typing import Iterable

import pandas as pd

from config import TRANSFER_BUFFER_MIN, WALK_SPEED_M_MIN
from gtfs_processing.geo import haversine_m
from gtfs_processing.timeutil import hhmmss_to_seconds

GOOD_WAIT_MIN = 10.0  # "cobertura": espera até 10 min (inclusive)
LOST_WAIT_MIN = 15.0  # "perda": espera acima de 15 min, ou nenhum autocarro

# Faixas do dia pela hora da chegada que dispara a espera: (nome, hora inicial, hora final exclusiva).
PERIODS = (("manha", 6, 12), ("meio_dia", 12, 17), ("tarde_noite", 17, 24))


def _stop_latlon(gtfs, stop_id: str) -> tuple[float, float]:
    row = gtfs.stops[gtfs.stops["stop_id"] == str(stop_id)]
    if row.empty:
        raise ValueError(f"Paragem sem coordenadas: {stop_id}")
    return float(row.iloc[0]["stop_lat"]), float(row.iloc[0]["stop_lon"])


def transfer_minutes(
    gtfs_a,
    stop_a: str,
    gtfs_b,
    stop_b: str,
    walk_speed_m_min: float = WALK_SPEED_M_MIN,
    buffer_min: float = TRANSFER_BUFFER_MIN,
) -> float:
    """Tempo mínimo (min) para mudar entre duas paragens (de feeds possivelmente diferentes):
    distância real a pé ÷ velocidade + margem fixa (ver config.TRANSFER_BUFFER_MIN)."""
    dist = haversine_m(*_stop_latlon(gtfs_a, stop_a), *_stop_latlon(gtfs_b, stop_b))
    return round(dist / float(walk_speed_m_min) + float(buffer_min), 2)


def _optional_minutes(value: object) -> float:
    """Minutos de transbordo de uma célula da tabela: vazio/NaN/ausente -> 0 (tabelas antigas,
    sem as colunas de transbordo, continuam a funcionar com o comportamento anterior)."""
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(out) else out


def _non_empty_time(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text if text and text.lower() != "nan" else None


def compute_transfer_waits(schedule_df: pd.DataFrame) -> list[dict]:
    """Regra ÚNICA de espera no transbordo, partilhada pelo gráfico (visualizations/integration.py)
    e pelas métricas (`build_metro_bus_connection_metrics`).

    Lê o contrato de colunas das tabelas de `build_line_stop_vs_metro_table` /
    `build_reverse_stop_vs_metro_table`: `metro_time_from_origin` = chegadas que desencadeiam a
    espera ("gatilhos"), `bus_time` (+ `bus_line_passage`) = partidas a apanhar ("alvos").
    `trigger_transfer_min` / `target_transfer_min` (opcionais, alinhadas com cada coluna) somam o
    tempo de transbordo a pé; um alvo só é apanhável se partir em ou depois de
    `gatilho + transbordo`. Antes não havia transbordo nenhum: uma partida à mesma hora da chegada
    contava como ligação perfeita de 0 min, fisicamente impossível.

    Devolve, por gatilho (ordenado), `trigger_s`, `transfer_min`, `target_s`/`target_time`/
    `target_line` (None se não houver ligação) e `wait_min` = minutos entre a chegada e a partida
    apanhada (inclui a caminhada) ou None.
    """
    if schedule_df is None or schedule_df.empty:
        return []
    line_col = next((c for c in ("bus_line_passage", "bus_line") if c in schedule_df.columns), None)

    targets: list[tuple[int, float, str, str]] = []
    triggers: set[tuple[int, float]] = set()
    for row in schedule_df.to_dict("records"):
        target_time = _non_empty_time(row.get("bus_time"))
        if target_time:
            line = str(row.get(line_col, "")).strip() if line_col else ""
            targets.append((hhmmss_to_seconds(target_time), _optional_minutes(row.get("target_transfer_min")), target_time, line))
        trigger_time = _non_empty_time(row.get("metro_time_from_origin"))
        if trigger_time:
            triggers.add((hhmmss_to_seconds(trigger_time), _optional_minutes(row.get("trigger_transfer_min"))))
    targets.sort(key=lambda tg: (tg[0], tg[3]))

    out: list[dict] = []
    for trigger_s, trigger_tr in sorted(triggers):
        target = next((tg for tg in targets if tg[0] >= trigger_s + (trigger_tr + tg[1]) * 60.0 - 1e-6), None)
        out.append(
            {
                "trigger_s": trigger_s,
                # Sem ligação -> None (não 0.0, que se leria como "transbordo instantâneo").
                "transfer_min": round(trigger_tr + target[1], 2) if target else None,
                "target_s": target[0] if target else None,
                "target_time": target[2] if target else "",
                "target_line": target[3] if target else "",
                "wait_min": round((target[0] - trigger_s) / 60.0, 2) if target else None,
            }
        )
    return out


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
