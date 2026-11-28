"""Acesso aos locais de trabalho e de convívio (N4.1): quanta população chega a cada um.

Para cada ponto de interesse do catálogo (data/points_of_interest.csv, TODOS: a localização é
fiável mesmo quando a estimativa de pessoas é de confiança baixa) e cada hora de chegada da janela
POI_ACCESS_* do config, `overlap.arrive_by.arrive_by_reachability` dá o tempo de cada zona BGRI
para lá chegar até essa hora; conta a população das zonas a <= POI_ACCESS_THRESHOLD_MIN. O valor
do local é a MÉDIA pelas horas de chegada (como as isócronas dos nós, para não depender de uma hora
que calhe ou não com um autocarro).
"""

from __future__ import annotations

import pandas as pd

ACCESS_COLUMNS = (
    "nome", "categoria", "confianca", "pessoas_estimadas", "lat", "lon", "chegadas",
    "populacao_acesso_media", "populacao_acesso_min", "populacao_acesso_max", "tempo_medio_ponderado_min",
)


def arrival_deadlines() -> list[str]:
    """Horas de chegada da janela POI_ACCESS_* do config (fim exclusive)."""
    from config import POI_ACCESS_ARRIVAL_END, POI_ACCESS_ARRIVAL_START, POI_ACCESS_ARRIVAL_STEP_MIN
    from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss

    start, end = hhmmss_to_seconds(POI_ACCESS_ARRIVAL_START), hhmmss_to_seconds(POI_ACCESS_ARRIVAL_END)
    step = int(POI_ACCESS_ARRIVAL_STEP_MIN) * 60
    if step <= 0 or end <= start:
        raise ValueError(f"janela de chegada inválida: {POI_ACCESS_ARRIVAL_START}-{POI_ACCESS_ARRIVAL_END} / {POI_ACCESS_ARRIVAL_STEP_MIN} min")
    return [seconds_to_hhmmss(t) for t in range(start, end, step)]


def load_all_points(csv_path=None) -> pd.DataFrame:
    """Todos os pontos do catálogo (sem filtro de confiança), com nomes únicos."""
    from config import POINTS_OF_INTEREST_CSV
    from paths import project_path

    df = pd.read_csv(project_path(csv_path or POINTS_OF_INTEREST_CSV))
    repeated = sorted(df.loc[df["nome"].duplicated(), "nome"])
    if repeated:
        raise ValueError(f"nomes repetidos no catálogo de pontos de interesse: {repeated}")
    return df


def poi_access(merged, points: pd.DataFrame, datasets: tuple[str, ...], day_str: str,
               deadlines: list[str], threshold_min: float, reach_fn=None) -> pd.DataFrame:
    """Uma linha por ponto (ACCESS_COLUMNS). `reach_fn(merged, lat, lon, datasets, day_str,
    arrival_time)` devolve as zonas com reach_min (por omissão arrive_by_reachability)."""
    if reach_fn is None:
        from overlap.arrive_by import arrive_by_reachability as reach_fn
    pop = pd.to_numeric(merged["N_INDIVIDUOS"], errors="coerce").fillna(0.0).to_numpy()
    rows = []
    for p in points.itertuples(index=False):
        within, means = [], []
        for t in deadlines:
            reach = reach_fn(merged, float(p.lat), float(p.lon), datasets, day_str, t)
            minutes = pd.to_numeric(reach["reach_min"], errors="coerce").to_numpy()
            ok = minutes <= float(threshold_min)
            within.append(float(pop[ok].sum()))
            finite = pd.Series(minutes).replace([float("inf")], pd.NA).notna().to_numpy()
            weights = pop[finite]
            if weights.sum() > 0:
                means.append(float((minutes[finite] * weights).sum() / weights.sum()))
        rows.append({
            "nome": p.nome, "categoria": p.categoria, "confianca": p.confianca,
            "pessoas_estimadas": p.pessoas_estimadas, "lat": float(p.lat), "lon": float(p.lon),
            "chegadas": f"{deadlines[0]}-{deadlines[-1]}/{len(deadlines)}",
            "populacao_acesso_media": sum(within) / len(within),
            "populacao_acesso_min": min(within), "populacao_acesso_max": max(within),
            "tempo_medio_ponderado_min": sum(means) / len(means) if means else float("nan"),
        })
    return pd.DataFrame(rows, columns=list(ACCESS_COLUMNS))
