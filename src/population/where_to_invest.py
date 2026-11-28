"""Onde investir (N4.2, secção 4): os locais de trabalho e de convívio onde chega menos gente num
cenário, cruzados com as linhas SMTUC que lá passam e com as que ficam com horas nos corredores da
Linha do Hospital (o orçamento, `redundancy.metro_extension_increase`).

O acesso vem de `population.poi_access.poi_access` (população que lá chega em <=
POI_ACCESS_THRESHOLD_MIN, média das chegadas POI_ACCESS_*). Pontos do catálogo com as MESMAS
coordenadas (ex.: o Parque Industrial de Taveiro, a Critical Software e o IKEA) dão exatamente o
mesmo acesso, por isso juntam-se num só local antes de calcular. As linhas e paragens vêm do próprio
horário do cenário, no seu dia de referência.

As zonas dos Censos mais mal servidas (página do N4.0) NÃO entram aqui: como ordená-las fica em
suspenso até se integrar o SIT (decisão do utilizador, 2026-11-28), porque o topo é periferia que
pode ser servida pelos autocarros regionais.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from gtfs_processing.geo import haversine_m
from gtfs_processing.gtfs_probe import active_service_ids
from overlap.overlap_db import line_to_route_ids

INVEST_COLUMNS = (
    "local", "pontos", "categoria", "pessoas_estimadas",
    "populacao_antes", "populacao_depois", "tempo_antes_min", "tempo_depois_min",
    "linhas_que_servem", "viagens_que_servem",
    "linha_com_horas_mais_perto", "distancia_linha_com_horas_m", "horas_dessa_linha",
)


def group_places(points: pd.DataFrame) -> pd.DataFrame:
    """Um local por par de coordenadas, pela ordem do catálogo. Colunas como as de
    `poi_access.load_all_points` (nome = nomes juntos com " / ", confianca e categoria juntas,
    pessoas_estimadas somadas) + `pontos` (quantos pontos do catálogo)."""
    key = list(zip(points["lat"].astype(float).round(6), points["lon"].astype(float).round(6)))
    df = points.assign(_key=key)
    rows = []
    for k, grp in df.groupby("_key", sort=False):
        def joined(col: str) -> str:
            return " / ".join(dict.fromkeys(grp[col].astype(str)))
        rows.append({
            "nome": joined("nome"), "categoria": joined("categoria"), "confianca": joined("confianca"),
            "pessoas_estimadas": float(pd.to_numeric(grp["pessoas_estimadas"], errors="coerce").fillna(0).sum()),
            "lat": float(grp["lat"].iloc[0]), "lon": float(grp["lon"].iloc[0]), "pontos": int(len(grp)),
        })
    return pd.DataFrame(rows, columns=["nome", "categoria", "confianca", "pessoas_estimadas", "lat", "lon", "pontos"])


def line_passages(gtfs, day: date) -> pd.DataFrame:
    """Cada passagem de uma viagem ativa em `day` numa paragem com coordenadas.
    Colunas: line, trip_id, stop_lat, stop_lon. Linha = número público (`line_to_route_ids`)."""
    active = active_service_ids(gtfs, day)
    route_to_line = {str(rid): line for line, rids in line_to_route_ids(gtfs).items() for rid in rids}
    trips = gtfs.trips[gtfs.trips["service_id"].astype(str).isin(active)][["trip_id", "route_id"]].copy()
    trips["line"] = trips["route_id"].astype(str).map(route_to_line)
    trips = trips.dropna(subset=["line"])
    st = gtfs.stop_times[gtfs.stop_times["trip_id"].isin(trips["trip_id"])][["trip_id", "stop_id"]]
    stops = gtfs.stops[["stop_id", "stop_lat", "stop_lon"]].dropna(subset=["stop_lat", "stop_lon"])
    out = st.merge(trips[["trip_id", "line"]], on="trip_id").merge(stops, on="stop_id")
    out["stop_lat"] = out["stop_lat"].astype(float)
    out["stop_lon"] = out["stop_lon"].astype(float)
    return out[["line", "trip_id", "stop_lat", "stop_lon"]].reset_index(drop=True)


def lines_near(places: pd.DataFrame, passages: pd.DataFrame, radius_m: float) -> pd.DataFrame:
    """Por local e linha: a distância da paragem da linha mais próxima (distancia_m) e as viagens do
    dia com uma paragem a <= `radius_m` (viagens; 0 se nenhuma). Colunas: local, line, distancia_m, viagens."""
    stops = passages.drop_duplicates(["line", "stop_lat", "stop_lon"])
    rows = []
    for p in places.itertuples(index=False):
        d_stop = haversine_m(float(p.lat), float(p.lon), stops["stop_lat"].to_numpy(), stops["stop_lon"].to_numpy())
        nearest = pd.Series(d_stop, index=stops.index).groupby(stops["line"]).min()
        d_all = haversine_m(float(p.lat), float(p.lon), passages["stop_lat"].to_numpy(), passages["stop_lon"].to_numpy())
        trips = passages.loc[d_all <= float(radius_m)].groupby("line")["trip_id"].nunique()
        for line, dist in nearest.items():
            rows.append({"local": p.nome, "line": str(line), "distancia_m": float(dist), "viagens": int(trips.get(line, 0))})
    return pd.DataFrame(rows, columns=["local", "line", "distancia_m", "viagens"])


def _line_sort_key(line: str) -> tuple:
    digits = "".join(ch for ch in line if ch.isdigit())
    return (int(digits) if digits else 10**6, line)


def where_to_invest(access_before: pd.DataFrame, access_after: pd.DataFrame, places: pd.DataFrame,
                    near: pd.DataFrame, freed: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por local (INVEST_COLUMNS), do que lhe chega MENOS gente em `access_after` para o
    que chega mais (empate: nome). `access_*` = poi_access sobre `places` (group_places); `near` =
    lines_near do cenário depois; `freed` = linhas com horas nos corredores das estações novas
    (colunas line, horas_novas > 0). linhas_que_servem = as linhas com viagens a <= raio, mais
    viagens primeiro ("7 (40), 3 (12)"); linha_com_horas_mais_perto = a de `freed` com a paragem
    mais próxima do local (empate: mais horas)."""
    a = access_after.set_index("nome")
    b = access_before.set_index("nome")
    freed = freed[freed["horas_novas"] > 0].assign(line=lambda d: d["line"].astype(str))
    hours = freed.set_index("line")["horas_novas"]
    rows = []
    for p in places.itertuples(index=False):
        here = near[near["local"] == p.nome]
        serving = here[here["viagens"] > 0].sort_values(["viagens", "line"], ascending=[False, True], kind="mergesort")
        cand = here[here["line"].isin(hours.index)].assign(horas=lambda d: d["line"].map(hours))
        cand = cand.sort_values(["distancia_m", "horas"], ascending=[True, False], kind="mergesort")
        best = cand.iloc[0] if not cand.empty else None
        rows.append({
            "local": p.nome, "pontos": int(p.pontos), "categoria": p.categoria, "pessoas_estimadas": p.pessoas_estimadas,
            "populacao_antes": float(b.loc[p.nome, "populacao_acesso_media"]),
            "populacao_depois": float(a.loc[p.nome, "populacao_acesso_media"]),
            "tempo_antes_min": float(b.loc[p.nome, "tempo_medio_ponderado_min"]),
            "tempo_depois_min": float(a.loc[p.nome, "tempo_medio_ponderado_min"]),
            "linhas_que_servem": ", ".join(f"{r.line} ({r.viagens})" for r in serving.itertuples(index=False)),
            "viagens_que_servem": int(serving["viagens"].sum()),
            "linha_com_horas_mais_perto": "" if best is None else str(best["line"]),
            "distancia_linha_com_horas_m": np.nan if best is None else float(best["distancia_m"]),
            "horas_dessa_linha": np.nan if best is None else float(best["horas"]),
        })
    out = pd.DataFrame(rows, columns=list(INVEST_COLUMNS))
    return out.sort_values(["populacao_depois", "local"], kind="mergesort").reset_index(drop=True)


def distance_matrix(near: pd.DataFrame, freed: pd.DataFrame, local_names: list[str]) -> pd.DataFrame:
    """Distância (m) da paragem mais próxima de cada linha de `freed` (linhas, mais horas primeiro;
    empate: número) a cada local de `local_names` (colunas, pela ordem dada); NaN se a linha não
    tem paragens com coordenadas nesse dia."""
    freed = freed[freed["horas_novas"] > 0].assign(line=lambda d: d["line"].astype(str))
    freed = freed.assign(_k=freed["line"].map(_line_sort_key))
    order = freed.sort_values(["horas_novas", "_k"], ascending=[False, True], kind="mergesort")["line"].tolist()
    piv = near[near["local"].isin(local_names)].pivot(index="line", columns="local", values="distancia_m")
    return piv.reindex(index=order, columns=local_names)
