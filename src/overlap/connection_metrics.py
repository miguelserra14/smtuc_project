"""Métricas de coordenação metro -> autocarro num nó (CSV `line_<linha>_connection_metrics_*.csv`
de outputs/integration/): contagens, esperas (regra de `overlap.waits`), cobertura, perda, a maior
janela contínua de ligações perdidas e as mesmas contas por faixa do dia. Separado de transit.py
na auditoria de 2026-11-30.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import OUTPUTS_INTEGRATION_DIR
from gtfs_processing.scenarios import Scenario
from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss
from overlap.transit import build_line_stop_vs_metro_table, normalize_line_numbers, safe_slug
from overlap.waits import PERIODS, compute_transfer_waits, coverage_pct, none_if_nan, period_label, wait_summary
from paths import PROJECT_ROOT


def build_metro_bus_connection_metrics(
    metro_stop_ref: str,
    bus_stop_ref: str,
    line_number: str | int | list[str | int] | tuple[str | int, ...],
    day_str: str | None = None,
    metro_origin_ref: str = "Portagem",
    bus_origin_ref: str | dict = "Portagem",
    coverage_thresholds_min: tuple[int, ...] = (5, 10, 15),
    lost_connection_threshold_min: int = 15,
    output_csv_name: str | None = None,
    output_dir: str | Path | None = None,
    scenario: str | Scenario | None = None,
) -> pd.DataFrame:
    """
    Calcula métricas de coordenação metro -> autocarro e grava um CSV em outputs/integration.

    Por omissão escreve em `OUTPUTS_INTEGRATION_DIR` (tal como `build_line_stop_vs_metro_table`) -
    passa `output_dir` para escrever noutro sítio (ex.: subpasta `atual/` do dashboard).
    """
    schedule_df = build_line_stop_vs_metro_table(
        metro_stop_ref=metro_stop_ref,
        bus_stop_ref=bus_stop_ref,
        line_number=line_number,
        day_str=day_str,
        metro_origin_ref=metro_origin_ref,
        bus_origin_ref=bus_origin_ref,
        output_dir=output_dir,
        scenario=scenario,
    )

    if schedule_df.empty:
        metrics_df = pd.DataFrame(
            [
                {
                    "scope": "overall",
                    "metric": "metro_arrivals_count",
                    "value": 0,
                    "unit": "count",
                    "note": "Sem dados para calcular métricas",
                }
            ]
        )
    else:
        records, metro_times, waits_min = _overall_records(
            schedule_df, coverage_thresholds_min, lost_connection_threshold_min
        )
        records.extend(_critical_window_records(metro_times, waits_min, lost_connection_threshold_min))
        records.extend(_period_records(metro_times, waits_min, lost_connection_threshold_min))

        metrics_df = pd.DataFrame(records, columns=["scope", "metric", "value", "unit", "note"])

    line_values = normalize_line_numbers(line_number)
    line_slug = "_".join(safe_slug(v) for v in line_values) if line_values else safe_slug(str(line_number))

    csv_name = output_csv_name or (
        f"line_{line_slug}_connection_metrics_"
        f"{safe_slug(bus_stop_ref)}_vs_{safe_slug(metro_stop_ref)}.csv"
    )

    out_dir = Path(output_dir) if output_dir is not None else (
        PROJECT_ROOT / OUTPUTS_INTEGRATION_DIR
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics_df.to_csv(out_dir / csv_name, index=False)

    return metrics_df


def _overall_records(
    schedule_df: pd.DataFrame, coverage_thresholds_min: tuple[int, ...], lost_connection_threshold_min: float
) -> tuple[list[dict], list[int], list[float | None]]:
    """Métricas do dia inteiro (contagens, esperas, transbordo, cobertura até T min, perda); devolve
    também as horas das chegadas de metro e as esperas, para a janela crítica e as faixas do dia."""
    bus_times = sorted(
        {
            hhmmss_to_seconds(v)
            for v in schedule_df["bus_time"].astype(str).tolist()
            if str(v).strip()
        }
    )
    # Mesma regra (com transbordo a pé) que o gráfico de esperas - ver compute_transfer_waits.
    waits = compute_transfer_waits(schedule_df)
    metro_times = [w["trigger_s"] for w in waits]
    waits_min: list[float | None] = [w["wait_min"] for w in waits]
    transfer_values = pd.Series([w["transfer_min"] for w in waits if w["wait_min"] is not None], dtype="float")

    waits_series = pd.Series(waits_min, dtype="float")
    summary = wait_summary(waits_series, lost_after_min=lost_connection_threshold_min)  # regra única
    n_metro = len(metro_times)
    n_bus = len(bus_times)

    records: list[dict] = [
        {"scope": "overall", "metric": "metro_arrivals_count", "value": n_metro, "unit": "count", "note": ""},
        {"scope": "overall", "metric": "bus_arrivals_count", "value": n_bus, "unit": "count", "note": ""},
        {
            "scope": "overall",
            "metric": "bus_vs_metro_ratio",
            "value": round((n_bus / n_metro), 3) if n_metro else None,
            "unit": "ratio",
            "note": "passagens_autocarro / passagens_metro",
        },
        {
            "scope": "overall",
            "metric": "wait_median_min",
            "value": none_if_nan(summary["median"]),
            "unit": "min",
            "note": "tempo de espera para o próximo autocarro",
        },
        {
            "scope": "overall",
            "metric": "wait_p75_min",
            "value": none_if_nan(summary["p75"]),
            "unit": "min",
            "note": "tempo de espera para o próximo autocarro",
        },
        {
            "scope": "overall",
            "metric": "wait_p90_min",
            "value": none_if_nan(summary["p90"]),
            "unit": "min",
            "note": "tempo de espera para o próximo autocarro",
        },
        {
            "scope": "overall",
            "metric": "wait_max_min",
            "value": none_if_nan(summary["max"]),
            "unit": "min",
            "note": "tempo de espera para o próximo autocarro",
        },
        {
            "scope": "overall",
            "metric": "transfer_walk_median_min",
            "value": round(float(transfer_values.median()), 2) if not transfer_values.empty else None,
            "unit": "min",
            "note": "tempo mínimo de transbordo (caminhada + margem) já incluído nas esperas",
        },
    ]

    # Cobertura de ligação até T minutos
    for threshold in coverage_thresholds_min:
        coverage = coverage_pct(waits_series, threshold) if n_metro else 0.0
        records.append(
            {
                "scope": "overall",
                "metric": f"coverage_le_{int(threshold)}_min_pct",
                "value": round(coverage, 2),
                "unit": "pct",
                "note": "percentagem de chegadas de metro com autocarro ate T minutos",
            }
        )

    # Taxa de perda de ligação (espera > threshold ou sem autocarro seguinte)
    lost_rate = summary["lost"] if n_metro else 0.0
    records.append(
        {
            "scope": "overall",
            "metric": f"lost_connection_gt_{int(lost_connection_threshold_min)}_min_pct",
            "value": round(lost_rate, 2),
            "unit": "pct",
            "note": "espera superior ao limiar ou sem autocarro seguinte",
        }
    )
    return records, metro_times, waits_min


def critical_window(waits_min: list[float | None], lost_after_min: float) -> tuple[int, int] | None:
    """Índices (início, fim) da maior sequência CONTÍNUA de chegadas com ligação perdida (espera >
    `lost_after_min` ou sem autocarro); empate -> a primeira. None se nenhuma se perder."""
    bad_flags = [
        (w is None) or (float(w) > float(lost_after_min))
        for w in waits_min
    ]
    best_start = None
    best_end = None
    current_start = None
    for i, is_bad in enumerate(bad_flags):
        if is_bad and current_start is None:
            current_start = i
        if not is_bad and current_start is not None:
            if best_start is None or (i - 1 - current_start) > (best_end - best_start):
                best_start, best_end = current_start, i - 1
            current_start = None
    if current_start is not None:
        i = len(bad_flags)
        if best_start is None or (i - 1 - current_start) > (best_end - best_start):
            best_start, best_end = current_start, i - 1

    if best_start is None or best_end is None:
        return None
    return best_start, best_end


def _critical_window_records(metro_times: list[int], waits_min: list[float | None], lost_after_min: float) -> list[dict]:
    """Linhas critical_window_start/end/span_min do CSV (nenhuma sem janela crítica)."""
    window = critical_window(waits_min, lost_after_min)
    if window is None or not metro_times:
        return []
    start_s, end_s = metro_times[window[0]], metro_times[window[1]]
    return [
        {
            "scope": "overall",
            "metric": "critical_window_start",
            "value": seconds_to_hhmmss(start_s),
            "unit": "hh:mm:ss",
            "note": "inicio da maior janela continua de ligacoes perdidas",
        },
        {
            "scope": "overall",
            "metric": "critical_window_end",
            "value": seconds_to_hhmmss(end_s),
            "unit": "hh:mm:ss",
            "note": "fim da maior janela continua de ligacoes perdidas",
        },
        {
            "scope": "overall",
            "metric": "critical_window_span_min",
            "value": round((end_s - start_s) / 60.0, 2),
            "unit": "min",
            "note": "duracao entre primeira e ultima chegada de metro da janela critica",
        },
    ]


def _period_records(metro_times: list[int], waits_min: list[float | None], lost_after_min: float) -> list[dict]:
    """Por faixa do dia (overlap.waits.PERIODS, pela hora da chegada do metro): chegadas, mediana,
    p90, cobertura <= 10 min e perda."""
    records: list[dict] = []
    for label, _start_h, _end_h in PERIODS:
        idxs = [i for i, sec in enumerate(metro_times) if period_label(sec) == label]
        p_n = len(idxs)
        p_summary = wait_summary([waits_min[i] for i in idxs], lost_after_min=lost_after_min)

        records.extend(
            [
                {"scope": label, "metric": "metro_arrivals_count", "value": p_n, "unit": "count", "note": ""},
                {
                    "scope": label,
                    "metric": "wait_median_min",
                    "value": none_if_nan(p_summary["median"]),
                    "unit": "min",
                    "note": "tempo de espera para o próximo autocarro",
                },
                {
                    "scope": label,
                    "metric": "wait_p90_min",
                    "value": none_if_nan(p_summary["p90"]),
                    "unit": "min",
                    "note": "tempo de espera para o próximo autocarro",
                },
                {
                    "scope": label,
                    "metric": "coverage_le_10_min_pct",
                    "value": none_if_nan(p_summary["cov10"]),
                    "unit": "pct",
                    "note": "percentagem de chegadas com autocarro ate 10 minutos",
                },
                {
                    "scope": label,
                    "metric": f"lost_connection_gt_{int(lost_after_min)}_min_pct",
                    "value": none_if_nan(p_summary["lost"]),
                    "unit": "pct",
                    "note": "espera superior ao limiar ou sem autocarro seguinte",
                },
            ]
        )
    return records
