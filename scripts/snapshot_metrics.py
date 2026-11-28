"""Snapshot dos números de controlo do projeto e comparação entre snapshots (passo D0.2).

Para cada troca de dados (Fase D: metro oficial, fase 2, SIT) ou refatoração de cálculo (Fases
4/5), tira-se um snapshot ANTES e outro DEPOIS e compara-se: o que mudou fica explícito em vez
de se descobrir nos slides.

    python scripts/snapshot_metrics.py snapshot sintetico                       # cenário por omissão
    python scripts/snapshot_metrics.py snapshot oficial_fase2 --cenario fase2   # feeds + dia do cenário
    python scripts/snapshot_metrics.py snapshot teste --metro outro_metro       # cenário com outro feed
    python scripts/snapshot_metrics.py diff reports/metricas/sintetico.csv reports/metricas/metro_2025.csv
    python scripts/snapshot_metrics.py diff A.csv B.csv --check                 # exit 1 se algo mudou
    python scripts/snapshot_metrics.py verificar [--cenario fase2]              # registos em vigor (exit 1 se mudou)

Formato (CSV longo, uma linha por número): section, key, metric, value. As linhas com
section="meta" descrevem COMO foi calculado (datasets, impressões digitais, dia/hora, parâmetros,
commit) e não contam como diferença no diff. Os valores são arredondados a 4 casas.

Secções:
  linhas          por linha SMTUC: frequência, viagens no dia, overlap espacial/temporal, raio do estádio
  overlap_resumo  totais do overlap (os do rodapé/slide de overlap) e rankings top/bottom 5
  esperas_54      espera mediana, cobertura <=10 min e perda >15 min por sentido nos nós
                  INTEGRATION_SITES, para o horário atual e as propostas com os desvios do config;
                  inclui os sentidos informativos do cenário (ex. "Portagem bus→metro (norte)" só
                  na fase 2), que não entram na busca de fase
  busca_fase_54   melhor desvio de fase de cada proposta (scripts/search_phase_shift.py)
  isocrona        população e zonas por faixa de tempo a partir do estádio, e por modo
  populacao       população sem oferta (total e no raio do painel do estádio), top 10 de subserviço
  redundancia     (opcional, só com --secoes) autocarros·km e ·hora a par do metro viagem a viagem
                  no dia de referência (overlap/redundancy.py): totais, por linha e por corredor
                  do metro; desperdício (CO2 e ano estimado pela semana-tipo, N2.2).
  isocrona_nos    (opcional) isócronas a partir de cada nó de integração (INTEGRATION_SITES:
                  Portagem, Portela; origem = a estação do metro desse nome no feed do cenário),
                  MÉDIA das partidas da janela NODE_ISOCHRONE_* do config: população média por
                  faixa e tempo médio ponderado (médio, melhor e pior partida) (N2.4).
  isocrona_huc    (opcional) o mesmo a partir dos Hospitais (H.U.C.): coordenada fixa
                  HOSPITAL_ISOCHRONE_ORIGIN do config, igual em todos os cenários (N3.4).
  acesso_poi      (opcional) por ponto de interesse do catálogo, a população que lá CHEGA em
                  <= POI_ACCESS_THRESHOLD_MIN (pesquisa "chegar até"), média das horas de
                  chegada POI_ACCESS_* (N4.1); ~2 min por cenário.
As secções opcionais ficam fora das por omissão para os registos antigos continuarem comparáveis.

Nada é escrito em outputs/: o cache de métricas é copiado para uma pasta temporária e as tabelas
intermédias vão para lá. Um snapshot existente NÃO é substituído sem --force (é uma linha de base).

`verificar` (auditoria de 2026-11-28): recalcula com o código atual os registos EM VIGOR
(reports/metricas/em_vigor.csv: registo, cenário) - um snapshot por cenário com as secções dos
seus registos - e compara número a número; exit 1 se algum número mudou, se faltar um registo ou
se os dados (impressões digitais) já não forem os do registo. Correr antes de commitar qualquer
mudança de cálculo ou de dados (~3-4 min); uma mudança intencional = registos novos + em_vigor.csv.

Os feeds e o dia/hora de referência vêm do cenário (--cenario, config.SCENARIOS); --smtuc/--metro
trocam só o feed (o dia continua o do cenário). Todas as secções, incluindo as esperas da 54,
usam o mesmo cenário.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import pandas as pd  # noqa: E402

COLUMNS = ["section", "key", "metric", "value"]
SECTIONS = ("linhas", "overlap_resumo", "esperas_54", "busca_fase_54", "isocrona", "populacao")
# Secções que só entram quando pedidas (--secoes): os registos já gravados não as têm.
OPTIONAL_SECTIONS = ("redundancia", "isocrona_nos", "isocrona_huc", "acesso_poi")
ALL_SECTIONS = SECTIONS + OPTIONAL_SECTIONS
DEFAULT_OUT_DIR = ROOT / "reports" / "metricas"
CURRENT_RECORDS_CSV = DEFAULT_OUT_DIR / "em_vigor.csv"
DECIMALS = 4

# Colunas de outputs/overlap/line_metrics_db.csv que entram na secção "linhas".
LINE_METRICS = (
    "avg_freq_min",
    "ref_day_trips",
    "overlap_pct",
    "overlap_extension_m",
    "line_extension_m",
    "overlap_stops",
    "total_stops",
    "radius_extension_pct",
    "temporal_overlaps_count",
    "temporal_overlaps_pct",
    "temporal_spatial_candidates_count",
)


class Snapshot:
    """Acumula as linhas (section, key, metric, value) de um snapshot."""

    def __init__(self) -> None:
        self.rows: list[dict[str, object]] = []

    def add(self, section: str, key: object, metric: str, value: object) -> None:
        self.rows.append({"section": section, "key": str(key), "metric": metric, "value": _normalize(value)})

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame(self.rows, columns=COLUMNS)
        dup = df.duplicated(["section", "key", "metric"], keep=False)
        if dup.any():
            raise ValueError(f"chaves repetidas no snapshot: {df[dup].head().to_dict('records')}")
        return df


def _normalize(value: object) -> object:
    """Números arredondados (int quando inteiros), NaN/inf como texto, o resto como str."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)) or hasattr(value, "item"):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        if math.isnan(number):
            return "nan"
        if math.isinf(number):
            return "inf" if number > 0 else "-inf"
        rounded = round(number, DECIMALS)
        return int(rounded) if rounded == int(rounded) else rounded
    return str(value)


# --------------------------------------------------------------------------- secções


def _section_lines(snap: Snapshot, metrics: pd.DataFrame) -> None:
    for _, row in metrics.sort_values("line", key=lambda s: s.astype(str)).iterrows():
        for col in LINE_METRICS:
            if col in metrics.columns:
                snap.add("linhas", row["line"], col, row[col])


def _section_overlap_summary(snap: Snapshot, metrics_csv: Path) -> None:
    from visualizations.dashboard import load_overlap_stats

    stats = load_overlap_stats(metrics_csv) or {}
    for name, value in sorted((stats.get("temporal_summary") or {}).items()):
        if isinstance(value, (int, float, str)) and not str(name).endswith("_fmt"):
            snap.add("overlap_resumo", "total", name, value)
    for ranking in ("top5", "bottom5", "bottom5_stadium"):
        for i, row in enumerate(stats.get(ranking) or [], start=1):
            snap.add("overlap_resumo", f"{ranking}_{i:02d}", "line", row.get("line"))


def _section_redundancy(snap: Snapshot, scenario) -> None:
    from overlap.redundancy import scenario_waste

    waste = scenario_waste(scenario)
    red = waste.reference
    for name, value in waste.summary().items():
        snap.add("redundancia", "desperdicio", name, value)
    for row in waste.week.itertuples(index=False):
        for col in ("dia", "peso", "viagens", "km_metro", "horas_metro"):
            snap.add("redundancia", f"semana-tipo {row.tipo}", col, getattr(row, col))
    for name, value in red.totals().items():
        snap.add("redundancia", "total", name, value)
    for row in red.by_line.sort_values("line", key=lambda s: s.astype(str)).itertuples(index=False):
        for col in ("viagens", "km", "km_metro", "pct_km_metro", "horas_metro"):
            snap.add("redundancia", f"linha {row.line}", col, getattr(row, col))
    for row in red.by_corridor.itertuples(index=False):
        key = f"corredor {row.station_a} - {row.station_b}"
        for col in ("km_metro", "horas_metro", "passagens"):
            snap.add("redundancia", key, col, getattr(row, col))


def _load_phase_search():
    spec = importlib.util.spec_from_file_location("search_phase_shift", ROOT / "scripts" / "search_phase_shift.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _section_waits(snap: Snapshot, workdir: Path, with_search: bool, scenario) -> None:
    from config import LINE_54_MELHORADO_PHASE_SHIFT_MIN, LINE_54_OPTIMIZED_PHASE_SHIFT_MIN

    search = _load_phase_search()
    schedules = search.load_schedules(workdir, scenario=scenario)
    informative = search.load_informative_schedules(workdir, scenario=scenario)
    shifts = {"atual": 0.0, "otimizado": LINE_54_OPTIMIZED_PHASE_SHIFT_MIN, "melhorado": LINE_54_MELHORADO_PHASE_SHIFT_MIN}
    for sense, df in {**schedules, **informative}.items():
        for variant, shift in shifts.items():
            m = search.sense_metrics(search._variant(variant, sense, df, float(shift)))
            for metric in ("median", "cov10", "lost15"):
                snap.add("esperas_54", f"{sense} | {variant}", metric, m[metric])
            snap.add("esperas_54", f"{sense} | {variant}", "shift_min", shift)
    if with_search:
        results, _ = search.search(schedules)  # só os 4 sentidos (sem os informativos), critério do script
        for variant in ("otimizado", "melhorado"):
            best = search.best(results, variant)
            for metric in ("shift_min", "melhorados", "regressoes", "soma_medianas"):
                snap.add("busca_fase_54", variant, metric, best[metric])


def _isochrone_rows(snap: Snapshot, section: str, prefix: str, reach: pd.DataFrame) -> None:
    """Faixas de tempo, modos e tempo médio ponderado de uma isócrona (`prefix` antes de cada chave:
    "" no estádio, as chaves de sempre; "<nó> | " nos nós de integração)."""
    reach_pop = pd.to_numeric(reach["N_INDIVIDUOS"], errors="coerce").fillna(0.0)
    snap.add(section, f"{prefix}origem", "hora_partida", str(reach["reach_time"].iloc[0]) if len(reach) else "")
    for band in ("0-10", "10-15", "15-30", "30-60", ">60"):
        mask = reach["reach_bin"] == band
        snap.add(section, f"{prefix}faixa {band}", "populacao", reach_pop[mask].sum())
        snap.add(section, f"{prefix}faixa {band}", "zonas", int(mask.sum()))
    for mode in sorted(reach["reach_mode"].unique()):
        snap.add(section, f"{prefix}modo {mode}", "populacao", reach_pop[reach["reach_mode"] == mode].sum())
    finite = reach["reach_min"].replace([float("inf")], pd.NA).dropna().astype(float)
    weights = reach_pop.loc[finite.index]
    if weights.sum() > 0:
        snap.add(section, f"{prefix}total", "tempo_medio_ponderado_min", float((finite * weights).sum() / weights.sum()))


def node_departure_times() -> list[str]:
    """Horas de partida da janela NODE_ISOCHRONE_* do config (fim exclusive)."""
    from config import NODE_ISOCHRONE_END, NODE_ISOCHRONE_START, NODE_ISOCHRONE_STEP_MIN
    from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss

    start, end, step = hhmmss_to_seconds(NODE_ISOCHRONE_START), hhmmss_to_seconds(NODE_ISOCHRONE_END), int(NODE_ISOCHRONE_STEP_MIN) * 60
    if step <= 0 or end <= start:
        raise ValueError(f"janela das isócronas dos nós inválida: {NODE_ISOCHRONE_START}-{NODE_ISOCHRONE_END} / {NODE_ISOCHRONE_STEP_MIN} min")
    return [seconds_to_hhmmss(t) for t in range(start, end, step)]


def _node_isochrone_rows(snap: Snapshot, node: str, merged, lat: float, lon: float, datasets, day_str: str,
                         section: str = "isocrona_nos") -> None:
    from config import REACHABILITY_MAX_TRANSFERS
    from overlap.overlap import compute_bgri_reachability_now

    bands = ("0-10", "10-15", "15-30", "30-60", ">60")
    pops: dict[str, list[float]] = {b: [] for b in bands}
    means: list[float] = []
    times = node_departure_times()
    for time_str in times:
        reach = compute_bgri_reachability_now(
            merged_bgri=merged, origin_lat=lat, origin_lon=lon, datasets=datasets,
            day_str=day_str, time_str=time_str, max_transfers=REACHABILITY_MAX_TRANSFERS,
        )
        pop = pd.to_numeric(reach["N_INDIVIDUOS"], errors="coerce").fillna(0.0)
        for band in bands:
            pops[band].append(float(pop[reach["reach_bin"] == band].sum()))
        finite = reach["reach_min"].replace([float("inf")], pd.NA).dropna().astype(float)
        weights = pop.loc[finite.index]
        if weights.sum() > 0:
            means.append(float((finite * weights).sum() / weights.sum()))
    key = f"{node} | "
    snap.add(section, f"{key}origem", "partidas", f"{times[0]}-{times[-1]}/{len(times)}")
    for band in bands:
        snap.add(section, f"{key}faixa {band}", "populacao_media", sum(pops[band]) / len(times))
    within_30 = sum(sum(pops[b]) for b in ("0-10", "10-15", "15-30")) / len(times)
    snap.add(section, f"{key}total", "populacao_30min_media", within_30)
    if means:
        snap.add(section, f"{key}total", "tempo_medio_ponderado_min", sum(means) / len(means))
        snap.add(section, f"{key}total", "melhor_partida_min", min(means))
        snap.add(section, f"{key}total", "pior_partida_min", max(means))


def _poi_access_rows(snap: Snapshot, merged, datasets, day_str: str) -> None:
    from config import POI_ACCESS_THRESHOLD_MIN
    from population.poi_access import arrival_deadlines, load_all_points, poi_access

    table = poi_access(merged, load_all_points(), datasets, day_str, arrival_deadlines(), POI_ACCESS_THRESHOLD_MIN)
    for r in table.itertuples(index=False):
        key = f"{r.nome} | total"
        snap.add("acesso_poi", f"{r.nome} | origem", "chegadas", r.chegadas)
        for col in ("populacao_acesso_media", "populacao_acesso_min", "populacao_acesso_max", "tempo_medio_ponderado_min"):
            snap.add("acesso_poi", key, col, getattr(r, col))
    snap.add("acesso_poi", "resumo", "pontos", len(table))
    snap.add("acesso_poi", "resumo", "populacao_acesso_media_dos_pontos", float(table["populacao_acesso_media"].mean()))


def integration_node_origins(metro_dataset: str) -> list[tuple[str, float, float]]:
    """(nó, lat, lon) de cada INTEGRATION_SITES: a estação do metro `metro_stop_ref` no feed."""
    from config import INTEGRATION_SITES
    from gtfs_processing.gtfs import load_gtfs_cached
    from gtfs_processing.gtfs_probe import resolve_stop_id

    gtfs = load_gtfs_cached(metro_dataset)
    stops = gtfs.stops.assign(stop_id=gtfs.stops["stop_id"].astype(str)).set_index("stop_id")
    out = []
    for site in INTEGRATION_SITES:
        stop = stops.loc[resolve_stop_id(gtfs, site["metro_stop_ref"])]
        out.append((str(site["name"]), float(stop["stop_lat"]), float(stop["stop_lon"])))
    return out


def _section_population(snap: Snapshot, datasets: tuple[str, str], day_str: str, time_str: str, workdir: Path,
                        with_isochrone: bool, with_population: bool, with_nodes: bool = False,
                        with_hospital: bool = False, with_poi: bool = False) -> None:
    from config import POPULATION_STADIUM_MAP_RADIUS_M, REACHABILITY_MAX_TRANSFERS, STADIUM_COORD
    from overlap.overlap import compute_bgri_reachability_now
    from population.data_processing import compute_underserved_zones, filter_zones_by_distance

    merged = compute_underserved_zones(
        day_str=day_str, datasets=datasets, output_csv_path=str(workdir / "bgri_transport_gap.csv")
    )
    pop = pd.to_numeric(merged["N_INDIVIDUOS"], errors="coerce").fillna(0.0)

    if with_population:
        no_supply = merged["supply_departures"] <= 0
        snap.add("populacao", "total", "populacao", pop.sum())
        snap.add("populacao", "total", "zonas", len(merged))
        snap.add("populacao", "total", "partidas", merged["supply_departures"].sum())
        snap.add("populacao", "sem_oferta", "populacao", pop[no_supply].sum())
        snap.add("populacao", "sem_oferta", "zonas", int(no_supply.sum()))
        near = filter_zones_by_distance(merged, distance_m=POPULATION_STADIUM_MAP_RADIUS_M)
        near_pop = pd.to_numeric(near["N_INDIVIDUOS"], errors="coerce").fillna(0.0)
        near_no_supply = near["supply_departures"] <= 0
        key = f"raio_estadio_{int(POPULATION_STADIUM_MAP_RADIUS_M)}m"
        snap.add("populacao", key, "populacao", near_pop.sum())
        snap.add("populacao", key, "populacao_sem_oferta", near_pop[near_no_supply].sum())
        snap.add("populacao", key, "zonas_sem_oferta", int(near_no_supply.sum()))
        top = merged.sort_values(["underservice_score", "BGRI2021"], ascending=[False, True]).head(10)
        for i, (_, row) in enumerate(top.iterrows(), start=1):
            snap.add("populacao", f"top_subservico_{i:02d}", "bgri", row["BGRI2021"])
            snap.add("populacao", f"top_subservico_{i:02d}", "score", row["underservice_score"])

    if with_isochrone:
        reach = compute_bgri_reachability_now(
            merged_bgri=merged, origin_lat=STADIUM_COORD[0], origin_lon=STADIUM_COORD[1], datasets=datasets,
            day_str=day_str, time_str=time_str, max_transfers=REACHABILITY_MAX_TRANSFERS,
        )
        _isochrone_rows(snap, "isocrona", "", reach)

    if with_nodes:
        for node, lat, lon in integration_node_origins(datasets[1]):
            _node_isochrone_rows(snap, node, merged, lat, lon, datasets, day_str)

    if with_hospital:
        from config import HOSPITAL_ISOCHRONE_ORIGIN

        name, lat, lon = HOSPITAL_ISOCHRONE_ORIGIN
        _node_isochrone_rows(snap, str(name), merged, float(lat), float(lon), datasets, day_str, section="isocrona_huc")

    if with_poi:
        _poi_access_rows(snap, merged, datasets, day_str)


# --------------------------------------------------------------------------- snapshot


def _git_commit() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True)
        return head.stdout.strip() + ("+alterações" if dirty.stdout.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return "desconhecido"


def _add_meta(snap: Snapshot, phase: str, smtuc: str, metro: str, day_str: str, time_str: str,
              scenario_name: str) -> None:
    import config
    from gtfs_processing.fingerprint import feed_fingerprint

    snap.add("meta", "snapshot", "fase", phase)
    snap.add("meta", "snapshot", "cenario", scenario_name)
    snap.add("meta", "snapshot", "criado_em", date.today().isoformat())
    snap.add("meta", "snapshot", "commit", _git_commit())
    snap.add("meta", "dados", "smtuc", smtuc)
    snap.add("meta", "dados", "metro", metro)
    from gtfs_processing.gtfs import dataset_dir

    # Pelo papel (smtuc/metro) e não pelo nome do dataset, para o diff mostrar "mudou" ao trocar de feed.
    for role, dataset in (("smtuc", smtuc), ("metro", metro)):
        folder = dataset_dir(dataset, ROOT)
        snap.add("meta", "dados", f"pasta_{role}", folder.relative_to(ROOT).as_posix())
        snap.add("meta", "dados", f"impressao_digital_{role}", feed_fingerprint(folder) or "ausente")
    snap.add("meta", "dados", "dia_referencia", day_str)
    snap.add("meta", "dados", "hora_isocrona", time_str)
    for name in (
        "WALK_SPEED_M_MIN", "CATCHMENT_M", "TRANSFER_BUFFER_MIN", "FREQUENCY_WINDOW_START_H", "FREQUENCY_WINDOW_END_H",
        "TEMPORAL_OVERLAP_MAX_MIN", "SPATIAL_OVERLAP_WALK_MIN", "STADIUM_RADIUS_M", "REACHABILITY_MAX_MIN",
        "REACHABILITY_MAX_TRANSFERS", "LINE_54_OPTIMIZED_PHASE_SHIFT_MIN", "LINE_54_MELHORADO_PHASE_SHIFT_MIN",
    ):
        if hasattr(config, name):
            snap.add("meta", "parametros", name, getattr(config, name))


def _metrics_cache(scenario, workdir: Path) -> tuple[pd.DataFrame, Path]:
    """Métricas por linha a partir de uma CÓPIA do cache publicado do cenário (reaproveita-o se
    ainda for válido - a chave do cache confere datasets, dia e parâmetros; senão recalcula na
    cópia) - outputs/ nunca é tocado."""
    from config import LINE_METRICS_DB_PATH
    from gtfs_processing.scenarios import scenario_output_path
    from overlap.overlap_db import build_line_metrics_db

    published = ROOT / scenario_output_path(LINE_METRICS_DB_PATH, scenario)
    copy = workdir / "line_metrics_db.csv"
    if published.exists():
        shutil.copyfile(published, copy)
    metrics = build_line_metrics_db(db_path=str(copy), scenario=scenario)
    return metrics, copy


def take_snapshot(phase: str, smtuc: str | None = None, metro: str | None = None,
                  sections: tuple[str, ...] = SECTIONS, workdir: Path | None = None,
                  scenario: str | None = None) -> pd.DataFrame:
    """`scenario` (config.SCENARIOS; None = o por omissão) dá os feeds e o dia/hora; `smtuc`/`metro`
    substituem só o feed respetivo (cenário ad hoc com o mesmo dia)."""
    import dataclasses

    from gtfs_processing.scenarios import excluded_integration_lines, get_scenario
    from overlap.transit import resolve_reference_day

    unknown = set(sections) - set(ALL_SECTIONS)
    if unknown:
        raise ValueError(f"secções desconhecidas: {sorted(unknown)} (válidas: {', '.join(ALL_SECTIONS)})")
    sc = get_scenario(scenario)
    sc = dataclasses.replace(sc, smtuc=smtuc or sc.smtuc, metro=metro or sc.metro)
    smtuc, metro = sc.smtuc, sc.metro
    day_str = resolve_reference_day(scenario=sc).isoformat()
    # Hora fixa SEMPRE (mesmo com USE_FIXED_REFERENCE_DAY=False) para o snapshot ser reprodutível.
    time_str = sc.reference_time

    snap = Snapshot()
    _add_meta(snap, phase, smtuc, metro, day_str, time_str, sc.name)
    if sc.exclude_lines:
        snap.add("meta", "dados", "linhas_excluidas_smtuc", ";".join(sc.exclude_lines))
    skipped: list[str] = []

    with tempfile.TemporaryDirectory(prefix="snapshot_") as tmp:
        work = Path(workdir) if workdir else Path(tmp)
        if {"linhas", "overlap_resumo"} & set(sections):
            print(f"[snapshot] métricas por linha ({smtuc} + {metro})...")
            metrics, metrics_csv = _metrics_cache(sc, work)
            if "linhas" in sections:
                _section_lines(snap, metrics)
            if "overlap_resumo" in sections:
                _section_overlap_summary(snap, metrics_csv)

        wants_waits = {"esperas_54", "busca_fase_54"} & set(sections)
        if wants_waits and excluded_integration_lines(sc):
            # Cenário sem a 54 (N2.3): não há esperas a medir. Fica registado como secção omitida.
            print(f"[snapshot] esperas da 54 omitidas: o cenário retira {', '.join(excluded_integration_lines(sc))}")
            skipped.extend(s for s in ("esperas_54", "busca_fase_54") if s in sections)
        elif wants_waits:
            print("[snapshot] esperas da 54" + (" + busca de fase (meio ciclo)" if "busca_fase_54" in sections else "") + "...")
            _section_waits(snap, work, with_search="busca_fase_54" in sections, scenario=sc)

        if {"isocrona", "populacao", "isocrona_nos", "isocrona_huc", "acesso_poi"} & set(sections):
            print("[snapshot] população BGRI" + (" + isócronas do estádio" if "isocrona" in sections else "")
                  + (" + isócronas dos nós" if "isocrona_nos" in sections else "")
                  + (" + isócronas dos HUC" if "isocrona_huc" in sections else "")
                  + (" + acesso aos pontos de interesse" if "acesso_poi" in sections else "") + "...")
            _section_population(snap, (smtuc, metro), day_str, time_str, work,
                                with_isochrone="isocrona" in sections, with_population="populacao" in sections,
                                with_nodes="isocrona_nos" in sections, with_hospital="isocrona_huc" in sections,
                                with_poi="acesso_poi" in sections)

        if "redundancia" in sections:
            print("[snapshot] redundância viagem a viagem...")
            _section_redundancy(snap, sc)

    snap.add("meta", "snapshot", "secoes", ";".join(s for s in sections if s not in skipped))
    snap.add("meta", "snapshot", "secoes_omitidas", ";".join(skipped))
    return snap.frame()


def write_snapshot(df: pd.DataFrame, path: Path, force: bool = False) -> Path:
    path = Path(path)
    if path.exists() and not force:
        raise FileExistsError(f"{path} já existe (é uma linha de base) - usa --force para substituir")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        df.to_csv(tmp, index=False, encoding="utf-8", lineterminator="\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


# --------------------------------------------------------------------------- diff


def read_snapshot(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path}: não é um snapshot (faltam colunas {sorted(missing)})")
    return df[COLUMNS]


def _as_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def diff_snapshots(before: pd.DataFrame, after: pd.DataFrame, tol: float = 1e-6) -> pd.DataFrame:
    """Uma linha por número que mudou, apareceu ou desapareceu (meta incluída, marcada como tal).
    Colunas: section, key, metric, before, after, delta, delta_pct, status."""
    keys = ["section", "key", "metric"]
    merged = before.rename(columns={"value": "before"}).merge(
        after.rename(columns={"value": "after"}), on=keys, how="outer", indicator=True
    )
    rows = []
    for rec in merged.to_dict("records"):
        a, b = rec.get("before"), rec.get("after")
        status = {"left_only": "removido", "right_only": "novo"}.get(rec["_merge"])
        delta = delta_pct = None
        if status is None:
            fa, fb = _as_float(a), _as_float(b)
            if fa is not None and fb is not None and math.isfinite(fa) and math.isfinite(fb):
                if abs(fb - fa) <= tol:
                    continue
                delta = fb - fa
                delta_pct = (delta / abs(fa) * 100.0) if fa != 0 else None
                status = "mudou"
            elif a == b or (fa is not None and fb is not None and fa == fb):
                continue
            else:
                status = "mudou"
        rows.append({**{k: rec[k] for k in keys}, "before": "" if pd.isna(a) else a, "after": "" if pd.isna(b) else b,
                     "delta": delta, "delta_pct": delta_pct, "status": status})
    out = pd.DataFrame(rows, columns=[*keys, "before", "after", "delta", "delta_pct", "status"])
    order = {s: i for i, s in enumerate(("meta", *ALL_SECTIONS))}
    return out.sort_values(keys, key=lambda s: s.map(order).fillna(99) if s.name == "section" else s).reset_index(drop=True)


def _print_diff(diff: pd.DataFrame) -> None:
    data = diff[diff["section"] != "meta"]
    meta = diff[diff["section"] == "meta"]
    if not meta.empty:
        print("Contexto diferente (meta):")
        for r in meta.itertuples():
            print(f"  {r.key}/{r.metric}: {r.before or '-'} -> {r.after or '-'}")
    if data.empty:
        print("Nenhum número mudou.")
        return
    print(f"{len(data)} números diferentes:")
    for section, group in data.groupby("section", sort=False):
        print(f"\n[{section}] {len(group)}")
        for r in group.itertuples():
            pct = f" ({r.delta_pct:+.1f}%)" if isinstance(r.delta_pct, float) and math.isfinite(r.delta_pct) else ""
            print(f"  {r.key} | {r.metric}: {r.before or '-'} -> {r.after or '-'}{pct}  [{r.status}]")


# --------------------------------------------------------------------------- verificar


def load_current_records(path: Path = CURRENT_RECORDS_CSV) -> list[tuple[str, str]]:
    """(registo, cenário) de cada registo em vigor, pela ordem do ficheiro."""
    with open(path, encoding="utf-8", newline="") as fh:
        rows = [(r["registo"].strip(), r["cenario"].strip()) for r in csv.DictReader(fh) if r.get("registo", "").strip()]
    names = [r for r, _ in rows]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ValueError(f"{path}: registos repetidos {repeated}")
    return rows


def _meta(df: pd.DataFrame, metric: str) -> str:
    m = df[(df["section"] == "meta") & (df["metric"] == metric)]
    return str(m["value"].iloc[0]) if len(m) else ""


def record_sections(df: pd.DataFrame) -> tuple[str, ...]:
    """Secções que o registo tem (meta "secoes"), pela ordem de ALL_SECTIONS."""
    listed = {s for s in _meta(df, "secoes").split(";") if s}
    return tuple(s for s in ALL_SECTIONS if s in listed)


_FINGERPRINTS = ("impressao_digital_smtuc", "impressao_digital_metro")


def verify_records(records: list[tuple[str, str]], records_dir: Path = DEFAULT_OUT_DIR, snapshot_fn=None) -> list[dict]:
    """Para cada cenário, um snapshot (`snapshot_fn`, por omissão take_snapshot) com a união das
    secções dos seus registos; cada registo compara-se só nas SUAS secções (meta ignorada). Uma
    linha por registo: registo, cenario, estado ("igual", "diferente", "dados mudaram",
    "cenário errado", "em falta"), diferencas (DataFrame do diff_snapshots)."""
    snapshot_fn = snapshot_fn or take_snapshot
    results: list[dict] = []
    frames: dict[str, pd.DataFrame] = {}
    for name, scen in records:
        path = Path(records_dir) / f"{name}.csv"
        if not path.exists():
            results.append({"registo": name, "cenario": scen, "estado": "em falta", "diferencas": None})
            continue
        df = read_snapshot(path)
        if _meta(df, "cenario") != scen:
            results.append({"registo": name, "cenario": scen, "estado": f"cenário errado ({_meta(df, 'cenario') or '?'})",
                            "diferencas": None})
            continue
        frames[name] = df
    for scen in dict.fromkeys(s for n, s in records if n in frames):
        names = [n for n, s in records if s == scen and n in frames]
        wanted = set().union(*(record_sections(frames[n]) for n in names))
        fresh = snapshot_fn(f"verificar_{scen}", scenario=scen, sections=tuple(s for s in ALL_SECTIONS if s in wanted))
        for name in names:
            df = frames[name]
            if any(_meta(df, fp) != _meta(fresh, fp) for fp in _FINGERPRINTS):
                results.append({"registo": name, "cenario": scen, "estado": "dados mudaram", "diferencas": None})
                continue
            secs = record_sections(df)
            diff = diff_snapshots(df[df["section"].isin(secs)], fresh[fresh["section"].isin(secs)])
            diff = diff[diff["section"] != "meta"].reset_index(drop=True)
            results.append({"registo": name, "cenario": scen, "estado": "igual" if diff.empty else "diferente",
                            "diferencas": diff})
    order = {n: i for i, (n, _) in enumerate(records)}
    return sorted(results, key=lambda r: order[r["registo"]])


def _print_verification(results: list[dict]) -> int:
    bad = 0
    for r in results:
        diff = r["diferencas"]
        extra = f" ({len(diff)} números)" if r["estado"] == "diferente" else ""
        print(f"  {r['registo']:32s} {r['cenario']:14s} {r['estado']}{extra}")
        if r["estado"] != "igual":
            bad += 1
        if r["estado"] == "diferente":
            for d in diff.head(10).itertuples():
                print(f"      [{d.section}] {d.key} | {d.metric}: {d.before or '-'} -> {d.after or '-'}  [{d.status}]")
    print(f"[verificar] {len(results) - bad}/{len(results)} registos iguais ao código atual")
    return 1 if bad else 0


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_snap = sub.add_parser("snapshot", help="calcula e grava reports/metricas/<fase>.csv")
    p_snap.add_argument("fase", help="nome do snapshot (ex.: sintetico, oficial_fase1_d24, oficial_fase2)")
    p_snap.add_argument("--cenario", default=None, help="cenário de config.SCENARIOS (feeds + dia/hora; por omissão o DEFAULT_SCENARIO)")
    p_snap.add_argument("--smtuc", default=None, help="troca o SMTUC do cenário (nome lógico em config.DATASET_DIRS)")
    p_snap.add_argument("--metro", default=None, help="troca o metro do cenário (nome lógico em config.DATASET_DIRS)")
    p_snap.add_argument("--secoes", default=",".join(SECTIONS), help=f"lista separada por vírgulas (por omissão {','.join(SECTIONS)}; opcionais: {','.join(OPTIONAL_SECTIONS)})")
    p_snap.add_argument("--out", type=Path, default=None, help="ficheiro de saída (por omissão reports/metricas/<fase>.csv)")
    p_snap.add_argument("--force", action="store_true", help="substitui um snapshot existente")

    p_diff = sub.add_parser("diff", help="compara dois snapshots")
    p_diff.add_argument("antes", type=Path)
    p_diff.add_argument("depois", type=Path)
    p_diff.add_argument("--tol", type=float, default=1e-6, help="diferença numérica ignorada (absoluta)")
    p_diff.add_argument("--csv", type=Path, default=None, help="grava a tabela de diferenças neste CSV")
    p_diff.add_argument("--check", action="store_true", help="exit 1 se algum número (fora de meta) mudou")

    p_ver = sub.add_parser("verificar", help="recalcula os registos em vigor (em_vigor.csv) e falha se algum mudou")
    p_ver.add_argument("--cenario", action="append", default=None, help="só este cenário (pode repetir)")
    p_ver.add_argument("--lista", type=Path, default=CURRENT_RECORDS_CSV, help="CSV registo,cenario (por omissão em_vigor.csv)")

    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

    if args.command == "verificar":
        records = load_current_records(args.lista)
        if args.cenario:
            unknown = set(args.cenario) - {s for _, s in records}
            if unknown:
                parser.error(f"cenários sem registos em vigor: {sorted(unknown)}")
            records = [r for r in records if r[1] in args.cenario]
        return _print_verification(verify_records(records, Path(args.lista).parent))

    if args.command == "snapshot":
        if not args.fase.replace("_", "").replace("-", "").isalnum():
            parser.error("nome da fase: só letras, números, _ e -")
        out = args.out or DEFAULT_OUT_DIR / f"{args.fase}.csv"
        if out.exists() and not args.force:
            print(f"[ERRO] {out} já existe (é uma linha de base) - usa --force para substituir", file=sys.stderr)
            return 2
        sections = tuple(s.strip() for s in args.secoes.split(",") if s.strip())
        df = take_snapshot(args.fase, smtuc=args.smtuc, metro=args.metro, sections=sections, scenario=args.cenario)
        write_snapshot(df, out, force=args.force)
        print(f"[snapshot] {int((df['section'] != 'meta').sum())} números -> {out}")
        return 0

    diff = diff_snapshots(read_snapshot(args.antes), read_snapshot(args.depois), tol=args.tol)
    _print_diff(diff)
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        diff.to_csv(args.csv, index=False)
    changed = int((diff["section"] != "meta").sum())
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
