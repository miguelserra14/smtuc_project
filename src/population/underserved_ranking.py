"""As zonas que mais precisam de transporte num cenário, e como estavam no anterior (N4.0).

Usa o índice de subserviço de sempre (`operations_population.compute_bgri_population_transport_gap`:
população ÷ (partidas a <= CATCHMENT_M no dia de referência + 1)); aqui só se ordena, se junta o
cenário anterior e se dá um nome legível a cada zona. O BGRI só tem códigos, por isso cada zona é
identificada pela paragem SMTUC mais próxima do seu centroide (nome e distância, do próprio
horário), sem nomes escritos à mão.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from gtfs_processing.geo import haversine_m

ID_COL = "BGRI2021"
POP_COL = "N_INDIVIDUOS"
RANKING_COLUMNS = (
    "zona", "perto_de", "distancia_m", "populacao",
    "partidas_antes", "partidas_depois", "indice_antes", "indice_depois",
)


def zone_centroids_wgs84(merged) -> pd.DataFrame:
    """Centroide de cada zona (calculado em EPSG:3763, metros) em lat/lon. Colunas: zona, lat, lon."""
    metric = merged if str(merged.crs).upper() == "EPSG:3763" else merged.to_crs("EPSG:3763")
    pts = metric.geometry.centroid.to_crs("EPSG:4326")
    return pd.DataFrame({"zona": merged[ID_COL].astype(str).to_numpy(), "lat": pts.y.to_numpy(), "lon": pts.x.to_numpy()})


def nearest_stops(lat: np.ndarray, lon: np.ndarray, stops: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(nome, distância em m) da paragem com coordenadas mais próxima de cada ponto."""
    stops = stops.dropna(subset=["stop_lat", "stop_lon"])
    if stops.empty:
        raise ValueError("feed sem paragens com coordenadas")
    d = haversine_m(np.asarray(lat)[:, None], np.asarray(lon)[:, None],
                    stops["stop_lat"].astype(float).to_numpy()[None, :], stops["stop_lon"].astype(float).to_numpy()[None, :])
    i = d.argmin(axis=1)
    return stops["stop_name"].astype(str).to_numpy()[i], d[np.arange(len(i)), i]


def coverage_summary(merged) -> dict[str, float]:
    """População total, população e zonas sem oferta (0 partidas a <= CATCHMENT_M)."""
    pop = pd.to_numeric(merged[POP_COL], errors="coerce").fillna(0.0)
    none = pd.to_numeric(merged["supply_departures"], errors="coerce").fillna(0.0) <= 0
    return {"populacao": float(pop.sum()), "populacao_sem_oferta": float(pop[none].sum()),
            "zonas": int(len(merged)), "zonas_sem_oferta": int(none.sum())}


def underserved_ranking(before, after, stops: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    """As `top_n` zonas com maior índice de subserviço em `after` (empate: mais população, depois o
    código), com as partidas e o índice em `before` e a paragem mais próxima (de `stops`)."""
    def frame(m) -> pd.DataFrame:
        return pd.DataFrame({
            "zona": m[ID_COL].astype(str).to_numpy(),
            "populacao": pd.to_numeric(m[POP_COL], errors="coerce").fillna(0.0).to_numpy(),
            "partidas": pd.to_numeric(m["supply_departures"], errors="coerce").fillna(0.0).to_numpy(),
            "indice": pd.to_numeric(m["underservice_score"], errors="coerce").to_numpy(),
        })

    a, b = frame(after), frame(before).set_index("zona")
    top = a.sort_values(["indice", "populacao", "zona"], ascending=[False, False, True], kind="mergesort").head(top_n)
    centroids = zone_centroids_wgs84(after).set_index("zona").loc[top["zona"]]
    names, dist = nearest_stops(centroids["lat"].to_numpy(), centroids["lon"].to_numpy(), stops)
    out = pd.DataFrame({
        "zona": top["zona"].to_numpy(),
        "perto_de": names,
        "distancia_m": dist,
        "populacao": top["populacao"].to_numpy(),
        "partidas_antes": top["zona"].map(b["partidas"]).to_numpy(),
        "partidas_depois": top["partidas"].to_numpy(),
        "indice_antes": top["zona"].map(b["indice"]).to_numpy(),
        "indice_depois": top["indice"].to_numpy(),
    })
    return out[list(RANKING_COLUMNS)].reset_index(drop=True)
