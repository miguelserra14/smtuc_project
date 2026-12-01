"""Mapa de isócronas (bandas de 10 min) a partir de uma origem fixa, com a isócrona "dinâmica"
que segue o rato ou a presença detetada pela câmara FeedNPlay (estimativa no browser: tempo da zona
+ diferença de distância a pé, ver o roadmap 1.3).

O JavaScript e a legenda vivem em templates/ (reachability_mouse_origin.js,
reachability_dynamic_iso.js, reachability_legend.html), preenchidos por marcadores __NOME__. Até à
auditoria de 2026-11-30 eram ~400 linhas de f-strings dentro de uma única função de 517 linhas, e a
velocidade a pé do JS estava escrita à mão em vez de vir de config.WALK_SPEED_M_MIN.
"""

from __future__ import annotations

import geopandas as gpd

try:
    import folium
except ImportError:  # pragma: no cover - dependência opcional (outro erro ao importar = falha, não "indisponível")
    folium = None

from config import WALK_SPEED_M_MIN
from visualizations.basemap import new_map
from visualizations.io import read_template

# Cor de cada banda de 10 min (a mesma escala no JS da isócrona dinâmica).
COLOR_BY_BAND = {
    "0-10": "#1a9850",
    "10-20": "#66bd63",
    "20-30": "#a6d96a",
    "30-40": "#fee08b",
    "40-50": "#f46d43",
    "50-60": "#d73027",
}


def _fill(template_name: str, values: dict[str, object]) -> str:
    """Template de templates/ com cada `__CHAVE__` trocado por `str(valor)`."""
    text = read_template(template_name)
    for key, value in values.items():
        text = text.replace(f"__{key}__", str(value))
    return text


def band_from_reach(minutes: float | None) -> str:
    """Banda de 10 min ("0-10" ... "50-60") de um tempo em minutos; sem tempo -> a última."""
    if minutes is None:
        return "50-60"
    val = float(minutes)
    if val <= 10:
        return "0-10"
    if val <= 20:
        return "10-20"
    if val <= 30:
        return "20-30"
    if val <= 40:
        return "30-40"
    if val <= 50:
        return "40-50"
    return "50-60"


def _vertex_count(geom: object) -> int:
    if geom is None or geom.is_empty:
        return 0
    gtype = geom.geom_type
    if gtype == "Polygon":
        ext = len(getattr(geom.exterior, "coords", []))
        holes = sum(len(r.coords) for r in geom.interiors)
        return int(ext + holes)
    if gtype == "MultiPolygon":
        return int(sum(_vertex_count(g) for g in geom.geoms))
    if hasattr(geom, "coords"):
        return int(len(geom.coords))
    return 0


def _simplify_for_web(gdf_metric: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Simplifica os polígonos (CRS métrico) para o HTML não ficar enorme, sem valores fixos: a
    tolerância escala com a extensão do mapa e com o número total de vértices."""
    total_vertices = int(sum(_vertex_count(geom) for geom in gdf_metric.geometry.values))
    minx, miny, maxx, maxy = gdf_metric.total_bounds
    diagonal_m = float(((maxx - minx) ** 2 + (maxy - miny) ** 2) ** 0.5)
    if total_vertices > 0 and diagonal_m > 0:
        dynamic_tolerance_m = diagonal_m / max(total_vertices ** 0.5 * 3.0, 1.0)
        if dynamic_tolerance_m > 0:
            gdf_metric = gdf_metric.copy()
            gdf_metric.geometry = gdf_metric.geometry.simplify(dynamic_tolerance_m, preserve_topology=True)
    return gdf_metric


def _dynamic_zones(reach_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Zonas válidas em WGS84 com tempo, centro, área (km²), banda e modo, prontas para o mapa e o JS."""
    gdf = reach_gdf[reach_gdf.geometry.notna()].copy()
    gdf = gdf[gdf.geometry.is_valid].copy()
    gdf["reach_min"] = gdf["reach_min"].astype(float)

    try:
        metric_crs = gdf.estimate_utm_crs()
        gdf_metric = gdf.to_crs(metric_crs) if metric_crs else gdf.to_crs("EPSG:3857")
    except Exception:
        gdf_metric = gdf.to_crs("EPSG:3857")
    gdf_metric = _simplify_for_web(gdf_metric)

    gdf_ll = gdf_metric.to_crs("EPSG:4326").copy()
    gdf_centers = gdf_metric.copy()
    gdf_centers.geometry = gdf_centers.geometry.centroid
    gdf_centers_ll = gdf_centers.to_crs("EPSG:4326")
    gdf_ll["center_lat"] = gdf_centers_ll.geometry.y.astype(float)
    gdf_ll["center_lon"] = gdf_centers_ll.geometry.x.astype(float)
    gdf_ll["area_km2"] = (gdf_metric.geometry.area.astype(float) / 1_000_000.0)

    zones = gdf_ll[["reach_min", "center_lat", "center_lon", "reach_mode", "area_km2", "geometry"]].copy()
    zones = zones[zones.geometry.notna()].copy()
    zones = zones[zones.geometry.is_valid].copy()
    if zones.empty:
        return zones
    zones["band_label"] = zones["reach_min"].map(band_from_reach)
    zones["band_mode"] = zones["reach_mode"].fillna("transporte público").astype(str)
    return zones


def _style_fn(feature: dict) -> dict:
    label = str(feature["properties"].get("band_label", "50-60"))
    return {
        "fillColor": COLOR_BY_BAND.get(label, "#1a9850"),
        "color": "#ffffff",
        "weight": 1.3,
        "dashArray": None,
        "fillOpacity": 0.55,
    }


def _add_mouse_origin_marker(map_obj: object, origin_lat: float, origin_lon: float, day_str: str, time_str: str) -> None:
    script = _fill("reachability_mouse_origin.js", {
        "MAP": map_obj.get_name(), "ORIGIN_LAT": origin_lat, "ORIGIN_LON": origin_lon, "DAY": day_str, "TIME": time_str,
    })
    map_obj.get_root().script.add_child(folium.Element(script))


def _add_dynamic_isochrones(map_obj: object, iso_layer: object, origin_lat: float, origin_lon: float) -> None:
    script = _fill("reachability_dynamic_iso.js", {
        "MAP": map_obj.get_name(), "ISO_LAYER": iso_layer.get_name(),
        "ORIGIN_LAT": origin_lat, "ORIGIN_LON": origin_lon, "WALK_M_PER_MIN": WALK_SPEED_M_MIN,
    })
    map_obj.get_root().script.add_child(folium.Element(script))


def _legend_html(day_str: str, time_str: str, zones: gpd.GeoDataFrame) -> str:
    area = {
        band: float(zones.loc[zones["band_label"] == band, "area_km2"].sum())
        for band in COLOR_BY_BAND
    }
    modes = zones["reach_mode"].astype(str)
    pt_count = int((modes == "transporte público").sum())
    walk_count = int((modes == "a pé").sum())
    no_pt_warning = (
        "<div style='margin-top:6px; color:#9c2f00; font-size:11px;'><strong>Aviso:</strong> sem vantagem de transporte público para o horário calculado.</div>"
        if pt_count == 0
        else ""
    )
    values = {f"A{i}": f"{area[band]:.3f}" for i, band in enumerate(COLOR_BY_BAND)}
    values.update({
        "AT": f"{area['0-10'] + area['10-20']:.3f}",
        "DAY": day_str, "TIME": time_str,
        "PT_COUNT": pt_count, "WALK_COUNT": walk_count, "NO_PT_WARNING": no_pt_warning,
    })
    return _fill("reachability_legend.html", values)


def create_overlap_reachability_map(
    reach_gdf: gpd.GeoDataFrame,
    origin_lat: float,
    origin_lon: float,
    day_str: str,
    time_str: str,
) -> object:
    """Mapa de isócronas com bandas de 10 min a partir de uma origem fixa."""
    if folium is None:
        raise ImportError("folium não está disponível para gerar visualizações de mapa")

    # Nota: NÃO usar resolve_reference_day(day_str) aqui - essa função ignora
    # deliberadamente o argumento recebido e devolve o dia do cenário por omissão (ver
    # docstring em overlap/transit.py), o que reescrevia silenciosamente o dia escolhido pelo
    # chamador (ex.: o dia de outro cenário, config.SCENARIOS) só na legenda, apesar dos dados
    # terem sido calculados para o dia certo.
    zones = reach_gdf.copy() if not reach_gdf.empty and "geometry" in reach_gdf.columns else None
    if zones is not None:
        zones = _dynamic_zones(zones)
    if zones is None or zones.empty:
        m = new_map([origin_lat, origin_lon], zoom_start=13, control_scale=True)
        _add_mouse_origin_marker(m, origin_lat, origin_lon, day_str, time_str)
        return m

    m = new_map([origin_lat, origin_lon], zoom_start=13, control_scale=True, prefer_canvas=False)
    iso_layer = folium.GeoJson(
        data=zones,
        name="Isócronas (10 min)",
        smooth_factor=0.9,
        style_function=_style_fn,
        tooltip=folium.GeoJsonTooltip(
            fields=["band_label", "area_km2", "band_mode"],
            aliases=["Intervalo (min)", "Área (km²)", "Modo dominante"],
            localize=True,
            sticky=True,
            style=(
                "background-color: #ffffff;"
                " color: #222222;"
                " border: 1px solid #999999;"
                " border-radius: 4px;"
                " box-shadow: 0 1px 3px rgba(0,0,0,0.2);"
                " padding: 6px;"
                " font-size: 12px;"
            ),
        ),
    ).add_to(m)

    _add_mouse_origin_marker(m, origin_lat, origin_lon, day_str, time_str)
    _add_dynamic_isochrones(m, iso_layer, origin_lat, origin_lon)
    m.get_root().html.add_child(folium.Element(_legend_html(day_str, time_str, zones)))
    folium.LayerControl(collapsed=False).add_to(m)
    return m
