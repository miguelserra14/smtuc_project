"""Paragens dos nós de integração (Portagem, Portela) e passagens das viagens por elas.

Que paragens pertencem a um nó (por id, nome e raio - config.INTEGRATION_STOP_RADIUS_M), de onde
vem cada linha (a origem define o sentido), a 1.ª passagem de cada viagem numa paragem e o sentido
do metro definido pelas paragens que vêm DEPOIS (nunca por direction_id/route_id). Usado pelas
tabelas da 54 (`overlap.transit`). Separado de transit.py na auditoria de 2026-11-30.
"""

from __future__ import annotations

import pandas as pd

from config import INTEGRATION_STOP_RADIUS_M
from gtfs_processing.geo import haversine_m
from gtfs_processing.timeutil import hhmmss_to_seconds


def matching_stop_ids(gtfs, stop_ref: str) -> list[str]:
    ref = str(stop_ref).strip()
    if not ref:
        return []

    stops = gtfs.stops.copy()
    if stops.empty or "stop_id" not in stops.columns:
        return []


    out: list[str] = []

    direct = stops[stops["stop_id"] == ref]["stop_id"].drop_duplicates().tolist()
    out.extend(direct)

    if "stop_name" not in stops.columns:
        return out

    names = stops["stop_name"].astype(str)
    exact = stops[names.str.lower() == ref.lower()]["stop_id"].drop_duplicates().tolist()
    out.extend(exact)

    partial = stops[names.str.contains(ref, case=False, na=False, regex=False)]["stop_id"].drop_duplicates().tolist()
    out.extend(partial)

    return list(dict.fromkeys(str(v) for v in out))


def node_stop_ids(gtfs, stop_ref: str, radius_m: float = INTEGRATION_STOP_RADIUS_M) -> list[str]:
    """Paragens de autocarro de um nó: as que correspondem a `stop_ref` (id, nome exato ou parte do
    nome) MAIS as que ficam a <= `radius_m` de alguma delas (as primeiras vêm primeiro).

    Só pelo nome, o nó dependia de como cada feed chama as paragens: no Ep225 a 54 sai de "Parque 2"
    (a 178 m do metro de Portagem) e a 38 passa lá em vez de em "Portagem" - o filtro por nome
    deixava o nó de Portela sem nenhuma viagem da 54, sem erro."""
    base = matching_stop_ids(gtfs, stop_ref)
    if not base or not radius_m:
        return base
    stops = gtfs.stops[["stop_id", "stop_lat", "stop_lon"]].copy()
    stops = stops.dropna(subset=["stop_lat", "stop_lon"])
    lat, lon = stops["stop_lat"].astype(float), stops["stop_lon"].astype(float)
    near: set[str] = set()
    for _, b in stops[stops["stop_id"].isin(base)].iterrows():
        dist = haversine_m(float(b["stop_lat"]), float(b["stop_lon"]), lat.to_numpy(), lon.to_numpy())
        near |= set(stops.loc[dist <= float(radius_m), "stop_id"])
    return base + sorted(near - set(base))


def origin_candidates_by_line(
    gtfs, bus_origin_ref: str | dict, line_values: list[str], radius_m: float = INTEGRATION_STOP_RADIUS_M
) -> dict[str, list[str]]:
    """`bus_origin_ref` = uma origem para todas as linhas (str) ou uma por linha ({linha: origem}).
    A origem define o sentido: só contam as passagens no nó de viagens que passaram ANTES nela."""
    if isinstance(bus_origin_ref, dict):
        refs = {str(k).strip(): v for k, v in bus_origin_ref.items()}
        missing = [line for line in line_values if line not in refs]
        if missing:
            raise ValueError(f"Origem em falta para a(s) linha(s) {', '.join(missing)} em bus_origin_ref={bus_origin_ref}")
        out = {line: node_stop_ids(gtfs, str(refs[line]), radius_m) for line in line_values}
    else:
        candidates = node_stop_ids(gtfs, str(bus_origin_ref), radius_m)
        out = {line: candidates for line in line_values}
    unknown = [line for line, cands in out.items() if not cands]
    if unknown:
        raise ValueError(
            f"Origem de autocarro não encontrada no feed para a(s) linha(s) {', '.join(unknown)} "
            f"(bus_origin_ref={bus_origin_ref}) - sem ela o sentido não seria filtrado"
        )
    return out


def bus_origin_label(bus_origin_ref: str | dict) -> str:
    """Texto da origem para tabelas/legendas: "Portagem" ou "54: Portela do Mondego; 38: Santa Clara"."""
    if isinstance(bus_origin_ref, dict):
        return "; ".join(f"{k}: {v}" for k, v in bus_origin_ref.items())
    return str(bus_origin_ref)


def check_origin_candidates(origin_candidates: list[str] | None) -> None:
    """`None` = sem filtro de sentido; uma lista VAZIA = pediu-se uma origem que não existe no feed.
    Antes as duas davam o mesmo (`bool([])` é False): uma origem desconhecida deixava de filtrar o
    sentido e contava as passagens dos DOIS sentidos, em silêncio (ex.: metro "vindo de Coimbra B"
    no feed da fase 1, que acaba em Portagem, devolvia todas as 257 passagens)."""
    if origin_candidates is not None and not list(origin_candidates):
        raise ValueError("Origem pedida sem paragens no feed (lista vazia) - o sentido não seria filtrado.")


def first_passages(
    gtfs, trips: pd.DataFrame, stop_ids: list[str], origin_candidates: list[str] | None
) -> pd.DataFrame:
    """Por viagem de `trips` e paragem de `stop_ids`: a 1.ª passagem (menor stop_sequence) - e,
    com `origin_candidates`, só se a viagem passou ANTES numa paragem de origem (a menor
    stop_sequence de origem tem de ser menor). Colunas trip_id, stop_id, stop_sequence,
    arrival_time. É a regra que `arrival_times_for_stop`, `arrival_events_for_stop` e
    `pick_best_target_stop_id` aplicavam com um ciclo Python por viagem (~20 s por
    regenerate); vetorizada, com os mesmos resultados."""
    check_origin_candidates(origin_candidates)
    st = gtfs.stop_times
    st = st[st["trip_id"].isin(trips["trip_id"])]
    if st.empty:
        return pd.DataFrame(columns=["trip_id", "stop_id", "stop_sequence", "arrival_time"])
    seq = pd.to_numeric(st["stop_sequence"])

    at = st.loc[st["stop_id"].isin([str(v) for v in stop_ids]), ["trip_id", "stop_id", "stop_sequence", "arrival_time"]]
    at = at.assign(_seq=seq.loc[at.index])
    at = at.sort_values(["trip_id", "stop_id", "_seq"], kind="mergesort").drop_duplicates(["trip_id", "stop_id"])
    if origin_candidates is not None:
        origin_set = {str(v) for v in origin_candidates}
        origin_seq = seq[st["stop_id"].isin(origin_set)].groupby(st.loc[st["stop_id"].isin(origin_set), "trip_id"]).min()
        before = at["trip_id"].map(origin_seq)
        at = at[before.notna() & (before < at["_seq"])]
    return at.drop(columns="_seq")


def arrival_times_for_stop(
    gtfs,
    trips: pd.DataFrame,
    target_stop_id: str,
    origin_candidates: list[str] | None = None,
) -> list[str]:
    if trips.empty:
        return []
    passages = first_passages(gtfs, trips, [str(target_stop_id)], origin_candidates)
    return sorted(set(passages["arrival_time"].astype(str)))


def arrival_events_for_stop(
    gtfs,
    trips: pd.DataFrame,
    target_stop_id: str,
    origin_candidates: list[str] | None = None,
    line_by_trip: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    if trips.empty:
        return []
    passages = first_passages(gtfs, trips, [str(target_stop_id)], origin_candidates)
    line_by_trip = line_by_trip or {}
    out = [
        {"time": str(t), "line": str(line_by_trip.get(str(trip_id), ""))}
        for trip_id, t in zip(passages["trip_id"], passages["arrival_time"])
    ]

    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for ev in sorted(out, key=lambda r: (hhmmss_to_seconds(str(r["time"])), str(r["line"]))):
        k = (str(ev["time"]), str(ev["line"]))
        if k in seen:
            continue
        seen.add(k)
        deduped.append(ev)
    return deduped


def pick_best_target_stop_id(
    gtfs,
    trips: pd.DataFrame,
    target_candidates: list[str],
    origin_candidates: list[str] | None = None,
) -> str:
    """Candidata servida por mais viagens (vindas da origem, se indicada); empate -> a 1.ª da
    lista."""
    if not target_candidates:
        raise ValueError("Sem paragens candidatas para o destino.")

    check_origin_candidates(origin_candidates)
    if len(target_candidates) == 1:
        return str(target_candidates[0])

    candidates = [str(v) for v in target_candidates]
    passages = first_passages(gtfs, trips, candidates, origin_candidates)
    scores = passages.groupby("stop_id")["trip_id"].nunique()
    best_stop, best_score = candidates[0], -1
    for cand in candidates:
        score = int(scores.get(cand, 0))
        if score > best_score:
            best_stop, best_score = cand, score
    return best_stop


def towards_arrival_times_for_stop(
    gtfs, trips: pd.DataFrame, target_stop_id: str, towards_candidates: list[str]
) -> list[str]:
    """Horas de passagem em `target_stop_id` das viagens que, DEPOIS dele, passam numa paragem de
    `towards_candidates` (o sentido define-se pelas paragens, não por `trips.direction_id`).

    O espelho de `arrival_times_for_stop` (que exige uma paragem de ORIGEM antes do alvo): aqui o
    alvo pode ser a própria origem da viagem (ex.: "Portagem" é a 1ª paragem do Metro sentido
    Serpins), por isso filtra-se pelo que vem a seguir. Substitui o antigo filtro por
    direction_id + route_id, que dependia da convenção de cada feed - no feed sintético o
    sentido 1 é "a partir de Portagem" e no GTFS oficial de 2025 é o 0 - e que trocava de
    sentido em silêncio ao trocar de dados. Viagens que TERMINAM no alvo (ex.: ramais da fase 2)
    não têm nada depois e ficam de fora sem precisar de filtrar a rota."""
    if trips.empty or not towards_candidates:
        return []
    st = gtfs.stop_times.copy()
    st = st[st["trip_id"].isin(trips["trip_id"])]
    if st.empty:
        return []
    st["seq"] = pd.to_numeric(st["stop_sequence"], errors="coerce")

    at_target = st[st["stop_id"] == str(target_stop_id)]
    towards = set(str(s) for s in towards_candidates) - {str(target_stop_id)}
    last_towards_seq = st[st["stop_id"].isin(towards)].groupby("trip_id")["seq"].max()
    at_target = at_target[at_target["trip_id"].map(last_towards_seq) > at_target["seq"]]
    return sorted(set(at_target["arrival_time"].astype(str).tolist()))
