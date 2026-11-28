"""Acessibilidade "chegar até à hora T" (N4.1): quanto tempo leva cada zona a chegar a um ponto.

As isócronas do projeto partem de um ponto (`overlap.compute_bgri_reachability_now`). Para "quem
chega a um local de trabalho em <= 30 min" a pergunta é a inversa: a partir de cada zona, qual a
partida mais tardia que ainda chega ao local até à hora T. Corre-se o MESMO RAPTOR sobre a vista
invertida no tempo de cada feed (`gtfs.time_reversed_view`): partir do local às H - T no feed
invertido equivale a chegar lá até T no real. O tempo de cada zona é T - a partida mais tardia
(inclui a folga à chegada, como qualquer medida "chegar até"); as caminhadas são simétricas.
"""

from __future__ import annotations

from config import REACHABILITY_MAX_MIN, REACHABILITY_MAX_TRANSFERS, WALK_SPEED_M_MIN
from gtfs_processing.gtfs import TIME_REVERSAL_HORIZON_S, time_reversed_view
from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss


def reversed_departure(arrival_time: str) -> str:
    """Hora de partida, no feed invertido, que corresponde a chegar até `arrival_time`."""
    return seconds_to_hhmmss(TIME_REVERSAL_HORIZON_S - hhmmss_to_seconds(arrival_time))


def arrive_by_reachability(
    merged_bgri,
    lat: float,
    lon: float,
    datasets: tuple[str, ...],
    day_str: str,
    arrival_time: str,
    walk_speed_m_min: float = WALK_SPEED_M_MIN,
    max_min: float = REACHABILITY_MAX_MIN,
    max_transfers: int = REACHABILITY_MAX_TRANSFERS,
):
    """Por zona BGRI: minutos para chegar a (lat, lon) até `arrival_time` (reach_min, reach_mode,
    reach_bin como em compute_bgri_reachability_now; reach_time = a hora de chegada)."""
    from overlap.overlap import compute_bgri_reachability_now

    reach = compute_bgri_reachability_now(
        merged_bgri=merged_bgri, origin_lat=lat, origin_lon=lon,
        datasets=tuple(time_reversed_view(d) for d in datasets), day_str=day_str,
        time_str=reversed_departure(arrival_time), walk_speed_m_min=walk_speed_m_min,
        max_min=max_min, max_transfers=max_transfers,
    )
    reach["reach_time"] = arrival_time
    return reach
