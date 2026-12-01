"""Mapa de linhas sobrepostas (outputs/overlap/overlap_lines_map<sufixo>.html): o metro, o estádio,
os pontos de interesse e as linhas SMTUC com mais e menos overlap (e as junto ao estádio), mais a
caixa "Mostrar linha" (templates/lines_map_search.html) com os traçados e métricas de TODAS as linhas.

Até à auditoria de 2026-11-30 era uma única função de 260 linhas com o HTML/JS da caixa embutido, e
falhas na camada de pontos de interesse ou na caixa só imprimiam um aviso; agora levantam (o
regenerate regista-as).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

try:
    import folium
    from folium import FeatureGroup
except ImportError:  # pragma: no cover - dependência opcional (outro erro ao importar = falha, não "indisponível")
    folium = None

import pandas as pd

from config import STADIUM_COORD, STADIUM_RADIUS_M, STADIUM_MIN_EXTENSION_PCT, POINTS_OF_INTEREST_CSV
from gtfs_processing.scenarios import DEFAULT_METRO_DATASET, DEFAULT_SMTUC_DATASET
from gtfs_processing.gtfs import load_gtfs_cached
from overlap.overlap_db import iter_route_direction_stop_arrays, line_metrics_db_path, line_to_route_ids
from paths import project_path
from visualizations.basemap import new_map
from visualizations.io import read_template


def _select_lines(
    df: pd.DataFrame, top_n: int, bottom_n: int, stadium_n: int, stadium_radius_m: float, stadium_min_extension_pct: float
) -> tuple[list[str], list[str], list[str]]:
    """Linhas com mais overlap, com menos, e as que têm pelo menos `stadium_min_extension_pct`% da
    extensão a <= `stadium_radius_m` do estádio ordenadas por menor overlap (a mesma regra de
    overlap.overlap.line_low_overlap_near_stadium_top)."""
    by_overlap = ["overlap_pct", "overlap_extension_m"]
    top_lines = list(df.sort_values(by_overlap, ascending=False).head(top_n)["line"].astype(str))
    bottom_lines = list(df.sort_values(by_overlap, ascending=True).head(bottom_n)["line"].astype(str))
    stadium_lines: list[str] = []
    if {"radius_m", "radius_extension_pct"}.issubset(df.columns):
        near_stadium = df[
            (df["radius_extension_pct"].fillna(-1) >= stadium_min_extension_pct)
            & (df["radius_m"].sub(stadium_radius_m).abs().fillna(float("inf")) <= 1e-6)
        ]
        stadium_lines = list(near_stadium.sort_values(by_overlap, ascending=True).head(stadium_n)["line"].astype(str))
    return top_lines, bottom_lines, stadium_lines


def _add_metro_layer(m: object, gtfs_metro) -> None:
    """Metro pelas shapes; sem shapes.txt, liga as paragens pela ordem real das viagens (stop_sequence
    de uma viagem representativa por sentido), como nas linhas SMTUC, e marca as paragens."""
    metro_fg = FeatureGroup(name="Metrobus (shapes)", show=True)
    if not gtfs_metro.shapes.empty:
        for _sid, grp in gtfs_metro.shapes.groupby("shape_id"):
            pts = list(zip(grp["shape_pt_lat"].astype(float), grp["shape_pt_lon"].astype(float)))
            if len(pts) >= 2:
                folium.PolyLine(pts, color="#1976d2", weight=3, opacity=0.8).add_to(metro_fg)
    else:
        for rid in gtfs_metro.routes["route_id"].tolist():
            for lat_arr, lon_arr, _stop_ids, _count in iter_route_direction_stop_arrays(gtfs_metro, rid):
                pts = list(zip(lat_arr.tolist(), lon_arr.tolist()))
                if len(pts) >= 2:
                    folium.PolyLine(pts, color="#1976d2", weight=3, opacity=0.8).add_to(metro_fg)
        stops = gtfs_metro.stops.dropna(subset=["stop_lat", "stop_lon"])
        for _, s in stops.iterrows():
            folium.CircleMarker(location=(float(s.stop_lat), float(s.stop_lon)), radius=3, color="#1976d2", fill=True, fillOpacity=0.9).add_to(metro_fg)
    m.add_child(metro_fg)


def _reference_marker(location: tuple[float, float], popup: object) -> object:
    """Marcador amarelo dos pontos de referência (estádio e pontos de interesse)."""
    return folium.CircleMarker(
        location=location,
        radius=6,
        color="#000000",
        weight=1,
        fill=True,
        fill_color="#ffd600",
        fill_opacity=1.0,
        popup=popup,
    )


def _add_poi_layer(m: object, points_of_interest_csv: str | Path) -> None:
    """Pontos de interesse (population/points_of_interest.py tem a fonte de cada estimativa), agrupados
    por categoria (emprego / outro) para não encher o controlo de camadas. Um CSV em falta ou ilegível
    LEVANTA - antes era só um print e o mapa saía sem esta camada, com o regenerate verde."""
    poi_df = pd.read_csv(project_path(points_of_interest_csv))
    poi_groups = {
        "emprego": FeatureGroup(name="Polos de emprego", show=False),
        "outro": FeatureGroup(name="Outros locais concorridos", show=False),
    }
    for _, poi in poi_df.iterrows():
        fg = poi_groups.get(str(poi.get("categoria")))
        if fg is None:
            continue
        pessoas = poi.get("pessoas_estimadas")
        pessoas_str = "sem estimativa" if pd.isna(pessoas) else f"{int(pessoas):,}".replace(",", " ")
        confianca = poi.get("confianca", "-")
        popup = f"{poi['nome']}<br>Pessoas/dia estimadas: {pessoas_str} (confiança: {confianca})"
        _reference_marker((float(poi["lat"]), float(poi["lon"])), folium.Popup(popup, max_width=320)).add_to(fg)
    for fg in poi_groups.values():
        m.add_child(fg)


def _line_directions(gtfs_smtuc, route_ids: Iterable[str]) -> list[list[tuple[float, float]]]:
    """Traçado de cada sentido/variante das rotas (paragens pela ordem de uma viagem representativa)."""
    out: list[list[tuple[float, float]]] = []
    for rid in route_ids:
        for lat_arr, lon_arr, _stop_ids, _count in iter_route_direction_stop_arrays(gtfs_smtuc, rid):
            if len(lat_arr) >= 2:
                out.append(list(zip(lat_arr.tolist(), lon_arr.tolist())))
    return out


def _add_line_groups(
    m: object, gtfs_smtuc, line_map: dict, lines: Iterable[str], color: str, prefix: str, show: bool = False
) -> None:
    for line in lines:
        fg = FeatureGroup(name=f"{prefix} {line}", show=show)
        for pts in _line_directions(gtfs_smtuc, line_map.get(str(line), [])):
            folium.PolyLine(pts, color=color, weight=3, opacity=0.85).add_to(fg)
        m.add_child(fg)


def _lines_search_data(metrics_df: pd.DataFrame, line_map: dict, gtfs_smtuc) -> dict:
    """Dados da caixa "Mostrar linha": TODOS os sentidos/variantes de cada linha (segmentos da mesma
    polyline no mapa) e as suas métricas. Uma falha LEVANTA - antes era só um print e a caixa
    respondia "não encontrada" a qualquer linha."""
    lines_data: dict = {}
    for line in sorted(set(metrics_df["line"].tolist())):
        if line not in line_map:
            continue
        directions_coords = _line_directions(gtfs_smtuc, line_map.get(line, []))
        if not directions_coords:
            continue
        row = metrics_df[metrics_df["line"] == line].iloc[0].to_dict() if not metrics_df.empty else {}
        lines_data[line] = {
            "coords": directions_coords,
            "overlap_pct": row.get("overlap_pct", ""),
            "overlap_m": row.get("overlap_extension_m", ""),
            "extension_m": row.get("line_extension_m", ""),
        }
    return lines_data


def _with_search_box(page: str, lines_data: dict, map_var_name: str) -> str:
    """Insere a caixa "Mostrar linha" na página. O folium coloca o <script> que cria de facto o
    mapa (L.map(...)) DEPOIS do </body> (antes só de </html>): inserir antes de </body> corria antes
    de o mapa existir."""
    control_html = read_template("lines_map_search.html")
    control_html = control_html.replace("__LINES_DATA_JSON__", json.dumps(lines_data, ensure_ascii=False))
    control_html = control_html.replace("__MAP_VAR_NAME__", map_var_name)
    insert_at = page.rfind("</html>")
    if insert_at == -1:
        insert_at = page.rfind("</body>")
    if insert_at == -1:
        return page + control_html
    return page[:insert_at] + control_html + page[insert_at:]


def create_overlap_lines_map(
    output_path: Path | str,
    metrics_csv: str | Path | None = None,
    smtuc_dataset: str = DEFAULT_SMTUC_DATASET,
    metrobus_dataset: str = DEFAULT_METRO_DATASET,
    top_n: int = 5,
    bottom_n: int = 5,
    stadium_n: int = 5,
    stadium_radius_m: float = STADIUM_RADIUS_M,
    stadium_min_extension_pct: float = STADIUM_MIN_EXTENSION_PCT,
    points_of_interest_csv: str | Path = POINTS_OF_INTEREST_CSV,
) -> str:
    """Grava o mapa em `output_path` (com controlo de camadas) e devolve o caminho. Qualquer falha
    levanta (o regenerate regista-a): antes as camadas que falhavam eram engolidas em silêncio."""
    if folium is None:
        raise ImportError("folium não disponível para gerar o mapa de linhas")

    metrics_path = line_metrics_db_path(metrics_csv)
    if not metrics_path.exists():
        raise FileNotFoundError(f"Metrics CSV not found: {metrics_path}")
    df = pd.read_csv(metrics_path)
    if df.empty:
        raise ValueError("Metrics CSV is empty")
    df = df.copy()
    df["line"] = df["line"].astype(str)
    top_lines, bottom_lines, stadium_lines = _select_lines(
        df, top_n, bottom_n, stadium_n, stadium_radius_m, stadium_min_extension_pct
    )

    gtfs_smtuc = load_gtfs_cached(smtuc_dataset)
    gtfs_metro = load_gtfs_cached(metrobus_dataset)
    center = (float(STADIUM_COORD[0]), float(STADIUM_COORD[1]))
    m = new_map(center, zoom_start=13)

    _add_metro_layer(m, gtfs_metro)
    # Estádio: referência do filtro "linhas junto ao estádio" (a <= stadium_radius_m).
    stadium_fg = FeatureGroup(name="Estádio", show=True)
    _reference_marker(center, "Estádio").add_to(stadium_fg)
    m.add_child(stadium_fg)
    _add_poi_layer(m, points_of_interest_csv)

    line_map = line_to_route_ids(gtfs_smtuc)
    # As linhas Top abrem ligadas: na parede (sem rato) e nos slides o mapa "de linhas sobrepostas"
    # saía só com o metro, porque todas as camadas de linhas começavam desligadas.
    _add_line_groups(m, gtfs_smtuc, line_map, top_lines, "#2e7d32", "Top", show=True)
    _add_line_groups(m, gtfs_smtuc, line_map, bottom_lines, "#b71c1c", "Bottom")
    _add_line_groups(m, gtfs_smtuc, line_map, stadium_lines, "#f57c00", "Estádio")
    folium.LayerControl(collapsed=False).add_to(m)

    lines_data = _lines_search_data(df.fillna(""), line_map, gtfs_smtuc)
    page = _with_search_box(m.get_root().render(), lines_data, m.get_name())
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return str(out_path)
