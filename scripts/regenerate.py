"""Regenera todos os HTML do projeto: população, overlap/isócronas (todos os cenários),
integração da 54 (todos os cenários), comparação antes vs fase 2 e os dashboards master,
apresentação e FeedNPlay.

Uso (não precisa de PYTHONPATH - o script põe src/ no sys.path, como os outros de scripts/):
    python scripts/regenerate.py

Valida primeiro o dia de referência de cada cenário contra os seus feeds (sai com 1 sem gerar nada
se algum estiver fora do período), corre cada secção registando falhas/saltos/avisos e sai com 1 se
alguma secção ou artefacto falhar.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from config import (  # noqa: E402
    CATCHMENT_M,
    COMPARISON_PAIRS,
    INTEGRATION_SITES,
    INVEST_PAGES,
    INVEST_WORST_N,
    OUTPUTS_INVEST_DIR,
    POI_ACCESS_ARRIVAL_STEP_MIN,
    POI_ACCESS_THRESHOLD_MIN,
    LINE_54_MELHORADO_PHASE_SHIFT_MIN,
    LINE_54_OPTIMIZED_PHASE_SHIFT_MIN,
    NETWORK_DIFF_PAIRS,
    OUTPUTS_COMPARISON_DIR,
    OUTPUTS_REDUNDANCY_DIR,
    REDUNDANCY_TOP_N,
    METRO_EXTENSION_PAGES,
    HOSPITAL_ISOCHRONE_ORIGIN,
    HOSPITAL_LINE_PAGE_SCENARIOS,
    FREQUENCY_WINDOW_END_H,
    FREQUENCY_WINDOW_START_H,
    OUTPUTS_PLANNED_DIR,
    POPULATION_PAGE_SCENARIOS,
    UNDERSERVED_PAGES,
    UNDERSERVED_TOP_N,
    OUTPUTS_OVERLAP_DIR,
    OUTPUTS_POPULATION_DIR,
    POPULATION_STADIUM_MAP_RADIUS_M,
    REACHABILITY_MAX_TRANSFERS,
    SMTUC_LINE_CHANGES_CSV,
    STADIUM_COORD,
    SYNTHESIS_PAIRS,
)
from gtfs_processing.gtfs import dataset_dir, load_gtfs_cached  # noqa: E402
from gtfs_processing.gtfs_probe import (  # noqa: E402
    ServiceCalendarError,
    active_service_ids,
    feed_service_period,
    is_public_holiday,
)
from gtfs_processing.scenarios import (  # noqa: E402
    excluded_integration_lines,
    get_scenario,
    scenario_names,
    scenario_output_path,
    scenario_reference_time,
)
from overlap import network_diff  # noqa: E402
from overlap.overlap import compute_bgri_reachability_now  # noqa: E402
from overlap.overlap_db import line_metrics_db_path, load_line_metrics_db  # noqa: E402
from overlap.redundancy import metro_extension_increase, new_stations, scenario_waste  # noqa: E402
from overlap.transit import resolve_reference_day  # noqa: E402
from population.data_processing import (  # noqa: E402
    compute_poi_underservice,
    compute_underserved_zones,
    filter_zones_by_distance,
    project_root,
    require_bgri_data,
    require_geo_stack,
)
from visualizations import (  # noqa: E402
    create_feednplay_dashboard_html,
    create_master_dashboard_html,
    create_overlap_lines_map,
    create_overlap_reachability_map,
    create_population_dashboard_html,
    create_presentation_dashboard_html,
    create_temporal_overlap_breakdown_html,
    generate_connection_visualizations,
    write_folium_html,
)
from visualizations.dashboard import load_overlap_stats, overlap_stats_footer_html  # noqa: E402
from visualizations.network_diff_page import create_network_diff_html, default_note_html  # noqa: E402
from visualizations.redundancy_page import (  # noqa: E402
    create_capacity_html,
    create_extension_html,
    create_measures_html,
    create_ranking_html,
)
from visualizations.hospital_line_page import create_hospital_line_html, extension_step  # noqa: E402
from visualizations.scenario_comparison import create_scenario_comparison_html  # noqa: E402

# Registo do que correu mal / foi saltado durante a execução, para o resumo final e o exit code.
# Antes cada secção engolia o seu erro com um print e o script acabava sempre com "CONCLUÍDA" e
# exit code 0, mesmo com secções inteiras por gerar (ex.: integração saltada por um
# UnicodeEncodeError de um print com "→" quando o stdout estava redirecionado).
_FAILURES: list[tuple[str, str]] = []
_SKIPPED: list[tuple[str, str]] = []
_WARNINGS: list[tuple[str, str]] = []


def _record_failure(section: str, exc: BaseException) -> None:
    """Uma secção/artefacto que devia ter sido gerado e não foi - faz o script sair com código 1."""
    import traceback

    print(f"[ERROR] {section}: {type(exc).__name__}: {exc}")
    traceback.print_exc()
    _FAILURES.append((section, f"{type(exc).__name__}: {exc}"))


def _record_skip(section: str, reason: str) -> None:
    """Secção saltada por falta de uma dependência/dados opcionais (não conta como falha)."""
    print(f"[WARNING] {section}: saltado - {reason}")
    _SKIPPED.append((section, reason))


def _record_warning(section: str, reason: str) -> None:
    """Artefacto gerado, mas com conteúdo opcional em falta (não conta como falha)."""
    print(f"[WARNING] {section}: {reason}")
    _WARNINGS.append((section, reason))


def _configure_utf8_output() -> None:
    """Força UTF-8 no stdout/stderr. Com o output redirecionado (pipe, ficheiro de log, tarefa
    agendada) o Python no Windows usa a codepage cp1252, que não tem "→" - um único print com
    esse carácter lançava UnicodeEncodeError e abortava a secção onde estava."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def _print_summary() -> int:
    """Imprime o resumo da execução e devolve o exit code (1 se houve alguma falha)."""
    print("\n" + "=" * 60)
    if _FAILURES:
        print(f"[ERROR] REGENERAÇÃO INCOMPLETA - {len(_FAILURES)} falha(s):")
        for section, msg in _FAILURES:
            print(f"   - {section}: {msg}")
    else:
        print("[SUCCESS] REGENERAÇÃO CONCLUÍDA SEM FALHAS")
    for label, items in (("saltado(s)", _SKIPPED), ("aviso(s)", _WARNINGS)):
        if items:
            print(f"[WARNING] {len(items)} {label}:")
            for section, msg in items:
                print(f"   - {section}: {msg}")
    print("=" * 60)
    return 1 if _FAILURES else 0


def _validate_reference_day() -> bool:
    """Confirma, ANTES de gerar qualquer HTML, que o dia de referência de CADA cenário
    (config.SCENARIOS) pode ser avaliado nos feeds desse cenário (dentro do período de cada
    calendário, service_id ligáveis às trips). Sem isto, um dia fora do período só rebentava a
    meio, secção a secção, e cada secção engolia o erro. Devolve False (e explica porquê) se algum
    feed falhar; feeds ausentes são só avisados."""
    ok = True
    for name in scenario_names():
        sc = get_scenario(name)
        day = resolve_reference_day(scenario=sc)
        holiday_note = " (feriado - avaliado como domingo)" if is_public_holiday(day) else ""
        print(f"[INFO] Cenário {name}: dia de referência {day.isoformat()} ({day.strftime('%A')}){holiday_note}")
        for dataset in sc.datasets:
            if not _require_dataset(dataset):
                continue
            gtfs = load_gtfs_cached(dataset)
            period = feed_service_period(gtfs)
            try:
                services = active_service_ids(gtfs, day)
            except ServiceCalendarError as exc:
                print(f"[ERROR] {name}/{dataset}: {exc}")
                ok = False
                continue
            n_trips = int(gtfs.trips["service_id"].astype(str).isin(services).sum())
            print(f"[INFO]   {dataset}: período {period}, serviços ativos {sorted(services)}, {n_trips}/{len(gtfs.trips)} viagens")
            if n_trips == 0:
                print(f"[WARNING] {name}/{dataset}: nenhuma viagem ativa em {day.isoformat()} - as visualizações deste feed ficarão vazias.")
    return ok


def _require_dataset(dataset: str) -> Path:
    """Verifica se um dataset GTFS está disponível."""
    from gtfs_processing.gtfs import dataset_dir

    d = dataset_dir(dataset, project_root())
    required = ["routes.txt", "trips.txt", "stops.txt", "stop_times.txt"]
    if not d.exists() or any(not (d / f).exists() for f in required):
        print(f"[WARNING] Dataset GTFS inválido/incompleto: {d}")
        return None
    return d


def _underserved(sc, gpkg):
    """Zonas BGRI com o índice de subserviço do cenário `sc` (grava o CSV do gap do cenário)."""
    return compute_underserved_zones(
        day_str=resolve_reference_day(scenario=sc).strftime("%Y-%m-%d"),
        catchment_m=CATCHMENT_M,
        datasets=sc.datasets,
        bgri_gpkg_path=str(gpkg),
        bgri_layer="BGRI2021_0603",
        population_col="N_INDIVIDUOS",
        output_csv_path=scenario_output_path(f"{OUTPUTS_POPULATION_DIR}/bgri_transport_gap.csv", sc),
    )


def _population_page(sc, gpkg, out_dir: Path):
    """Painel de população de um cenário -> bgri<sufixo>.html (o do cenário por omissão é
    bgri.html). Devolve as zonas, para as páginas de subserviço não as recalcularem."""
    day_str = resolve_reference_day(scenario=sc).strftime("%Y-%m-%d")
    print(f"[INFO] {sc.name}: dia {day_str}, a calcular as zonas subservidas...")
    merged = _underserved(sc, gpkg)

    # Filtrar zonas ao raio do painel "Estádio a X km" (POPULATION_STADIUM_MAP_RADIUS_M, já em
    # metros). Propositadamente separado de STADIUM_RADIUS_M, que é partilhado por outras análises.
    merged_2km = filter_zones_by_distance(merged, distance_m=POPULATION_STADIUM_MAP_RADIUS_M)

    # Camada opcional de polos de emprego/locais concorridos (só confiança boa/média - ver
    # points_of_interest.py) para os painéis de índice de subserviço; sem ela os painéis ficam
    # sem o botão "Com POI"/"Sem POI" (aviso registado).
    try:
        poi_df = compute_poi_underservice(day_str=day_str, catchment_m=CATCHMENT_M, datasets=sc.datasets)
    except Exception as e:
        _record_warning(f"população {sc.name}", f"camada de pontos de interesse não calculada: {e}")
        poi_df = None

    dashboard_html = out_dir / Path(scenario_output_path("bgri.html", sc)).name
    create_population_dashboard_html(
        dashboard_html,
        merged,
        merged_2km,
        day_str,
        title=f"Painel de População: {sc.display_name}",
        stadium_radius_m=POPULATION_STADIUM_MAP_RADIUS_M,
        poi_df=poi_df,
    )
    print(f"[SUCCESS] Dashboard população ({sc.name}): {dashboard_html}")
    return merged


def regenerate_population_htmls() -> None:
    """Painéis de população por cenário de POPULATION_PAGE_SCENARIOS (bgri<sufixo>.html; N4.0) e,
    por par de UNDERSERVED_PAGES, as zonas que mais precisam no segundo cenário com o primeiro ao
    lado (subservico_<antes>_vs_<depois>.{html,csv})."""
    print("\n" + "=" * 60)
    print("[INFO] Regenerando HTMLs de População...")
    print("=" * 60)

    try:
        require_geo_stack()
    except RuntimeError as e:  # só "indisponível"; outro erro = falha
        _record_skip("população", f"geostack não disponível: {e}")
        return
    try:
        gpkg = require_bgri_data()
    except RuntimeError as e:  # só "indisponível"; outro erro = falha
        _record_skip("população", f"dataset BGRI não disponível: {e}")
        return

    out_dir = project_root() / OUTPUTS_POPULATION_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    merged_by_scenario = {}
    for name in POPULATION_PAGE_SCENARIOS:
        sc = get_scenario(name)
        if not _require_dataset(sc.smtuc) or not _require_dataset(sc.metro):
            _record_skip(f"população {name}", f"datasets GTFS {sc.smtuc}/{sc.metro} não disponíveis")
            continue
        try:
            merged_by_scenario[name] = _population_page(sc, gpkg, out_dir)
        except Exception as e:
            _record_failure(f"população {name}", e)

    from population.underserved_ranking import coverage_summary, underserved_ranking
    from visualizations.underserved_page import create_underserved_html

    for before_name, after_name in UNDERSERVED_PAGES:
        stem = f"subservico_{before_name}_vs_{after_name}"
        before, after = get_scenario(before_name), get_scenario(after_name)
        if not all(_require_dataset(d) for d in (before.smtuc, before.metro, after.smtuc, after.metro)):
            _record_skip(f"população {stem}", "datasets GTFS não disponíveis")
            continue
        try:
            mb = merged_by_scenario[before_name] if before_name in merged_by_scenario else _underserved(before, gpkg)
            ma = merged_by_scenario[after_name] if after_name in merged_by_scenario else _underserved(after, gpkg)
            ranking = underserved_ranking(mb, ma, load_gtfs_cached(after.smtuc).stops, top_n=UNDERSERVED_TOP_N)
            created = create_underserved_html(
                out_dir / f"{stem}.html", ranking, coverage_summary(mb), coverage_summary(ma),
                before.display_name, after.display_name, resolve_reference_day(scenario=after).strftime("%d/%m/%Y"),
                CATCHMENT_M, csv_path=out_dir / f"{stem}.csv",
            )
            print(f"[SUCCESS] Zonas que mais precisam ({stem}): {created}")
        except Exception as e:
            _record_failure(f"população {stem}", e)


def regenerate_overlap_htmls() -> None:
    """Overlap/isócronas do cenário por omissão (slide "Overlap")."""
    regenerate_overlap_scenario_htmls(get_scenario().name)


def regenerate_overlap_other_scenarios_htmls() -> None:
    """Overlap/isócronas de TODOS os outros cenários de config.SCENARIOS (fase 2, contrafactual
    fase2_ep212, ...), cada um com o seu sufixo. Antes só gerava o "fase2", escrito à mão."""
    default = get_scenario().name
    for name in scenario_names():
        if name != default:
            regenerate_overlap_scenario_htmls(name)


def regenerate_overlap_scenario_htmls(scenario: str) -> None:
    """Isócronas a partir do estádio + mapa de linhas de UM cenário, com os feeds, o dia/hora de
    referência e o sufixo de ficheiros desse cenário (ex.: `_fase2`, para não pisar os do cenário
    por omissão). Só o cenário por omissão leva o rodapé de estatísticas no mapa de isócronas e a
    página de breakdown temporal - são as do slide "Overlap" original (ver `PRESENTATION_TABS`).

    Antes havia duas funções quase iguais (uma por cenário); esta é a única."""
    sc = get_scenario(scenario)
    is_default = not sc.output_suffix
    section = "overlap" if is_default else f"overlap {sc.name}"
    print("\n" + "=" * 60)
    print(f"[INFO] Regenerando HTMLs de Overlap (cenário {sc.name})...")
    print("=" * 60)

    missing = [d for d in sc.datasets if not _require_dataset(d)]
    if missing:
        _record_skip(section, f"dataset {', '.join(missing)} não disponível")
        return
    try:
        require_geo_stack()
        gpkg = require_bgri_data()
    except RuntimeError as e:  # só "indisponível"; outro erro = falha
        _record_skip(section, f"geostack/BGRI não disponível: {e}")
        return

    try:
        out_dir = project_root() / OUTPUTS_OVERLAP_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        # Cache de métricas validada/atualizada ANTES de qualquer leitura do CSV do disco (rodapé,
        # mapa de linhas, breakdown): só recalcula se dados/parâmetros/código mudaram.
        print(f"[INFO] Verificando cache de métricas de linha ({sc.name})...")
        load_line_metrics_db(scenario=sc)
        metrics_csv = line_metrics_db_path(scenario=sc)

        # Dia/hora das isócronas = os do cenário (os mesmos da integração e da população).
        day_str = resolve_reference_day(scenario=sc).strftime("%Y-%m-%d")
        reach_time_str = scenario_reference_time(sc)
        print(f"[INFO] Isócronas ({sc.name}): data/hora de referência {day_str} {reach_time_str or '(agora)'}")

        merged = compute_underserved_zones(
            day_str=day_str,
            catchment_m=CATCHMENT_M,
            datasets=sc.datasets,
            bgri_gpkg_path=str(gpkg),
            bgri_layer="BGRI2021_0603",
            population_col="N_INDIVIDUOS",
            output_csv_path=scenario_output_path(f"{OUTPUTS_POPULATION_DIR}/bgri_transport_gap.csv", sc),
        )
        reach_gdf = compute_bgri_reachability_now(
            merged_bgri=merged,
            origin_lat=STADIUM_COORD[0],
            origin_lon=STADIUM_COORD[1],
            datasets=sc.datasets,
            day_str=day_str,
            time_str=reach_time_str,
            max_transfers=REACHABILITY_MAX_TRANSFERS,
        )
        selected_time = str(reach_gdf["reach_time"].iloc[0]) if not reach_gdf.empty else "00:00:00"
        fig_map = create_overlap_reachability_map(
            reach_gdf=reach_gdf,
            origin_lat=STADIUM_COORD[0],
            origin_lon=STADIUM_COORD[1],
            day_str=day_str,
            time_str=selected_time,
        )

        footer_html = None
        if is_default:
            try:
                footer_html = overlap_stats_footer_html(load_overlap_stats(metrics_csv))
            except Exception as e:
                _record_warning(section, f"rodapé de estatísticas omitido: {e}")
        reachability_html = Path(scenario_output_path(out_dir / "overlap_reachability_now.html", sc))
        write_folium_html(fig_map, reachability_html, footer_html=footer_html)
        print(f"[SUCCESS] Mapa de reachability ({sc.name}): {reachability_html}")
    except Exception as e:
        _record_failure(section, e)
        return

    try:
        created = create_overlap_lines_map(
            output_path=Path(scenario_output_path(out_dir / "overlap_lines_map.html", sc)),
            metrics_csv=metrics_csv,
            smtuc_dataset=sc.smtuc,
            metrobus_dataset=sc.metro,
        )
        print(f"[SUCCESS] Mapa de linhas ({sc.name}): {created}")
    except Exception as e:
        _record_failure(f"{section}: mapa de linhas", e)

    if is_default:
        try:
            created = create_temporal_overlap_breakdown_html(
                output_path=out_dir / "overlap_temporal_breakdown.html", metrics_csv=metrics_csv
            )
            print(f"[SUCCESS] Breakdown overlap temporal: {created}")
        except Exception as e:
            _record_failure(f"{section}: breakdown temporal", e)


def regenerate_integration_htmls() -> None:
    """Regenera HTMLs de integração (Portagem e Portela) de TODOS os cenários: o cenário por
    omissão em `integration/<subpasta>/`, os outros em `integration/<subpasta><sufixo>/`."""
    for name in scenario_names():
        regenerate_integration_scenario_htmls(name)


def regenerate_integration_scenario_htmls(scenario: str | None = None) -> None:
    """Regenera os HTMLs de integração de um cenário (None = o cenário por omissão)."""
    sc = get_scenario(scenario)
    section = "integração" if not sc.output_suffix else f"integração {sc.name}"
    print("\n" + "=" * 60)
    print(f"[INFO] Regenerando HTMLs de Integração (cenário {sc.name})...")
    print("=" * 60)
    excluded = excluded_integration_lines(sc)
    if excluded:
        # Por desenho (N2.3), não é uma falha nem falta de dados: o cenário não tem estas linhas.
        print(f"[INFO] {sc.name} retira a(s) linha(s) {', '.join(excluded)}: sem páginas de integração.")
        return

    if not _require_dataset(sc.smtuc) or not _require_dataset(sc.metro):
        _record_skip(section, f"datasets GTFS {sc.smtuc}/{sc.metro} não disponíveis")
        return

    try:
        day_str = resolve_reference_day(scenario=sc).strftime("%Y-%m-%d")
        print(f"[INFO] Usando data: {day_str}")

        # Nós de integração definidos uma só vez em config.INTEGRATION_SITES (também usados por
        # scripts/search_phase_shift.py, que procura os desvios de fase abaixo).
        for site in INTEGRATION_SITES:
            lines = [site["line_number"]] if isinstance(site["line_number"], str) else list(site["line_number"])
            label = f"{section} {site['name']} ({'+'.join(lines)})"
            print()
            print(f"[INFO] Gerando {label}: {site['metro_origin_ref']} → {site['metro_stop_ref']}...")
            kwargs = {k: v for k, v in site.items() if k != "name"}
            kwargs["line_number"] = lines if len(lines) > 1 else lines[0]
            try:
                results = generate_connection_visualizations(
                    day_str=day_str,
                    phase_shift_min=LINE_54_OPTIMIZED_PHASE_SHIFT_MIN,
                    melhorado_phase_shift_min=LINE_54_MELHORADO_PHASE_SHIFT_MIN,
                    scenario=sc.name,
                    **kwargs,
                )
                print(f"[SUCCESS] {label}: {results.get('combined_html', 'N/A')}")
            except Exception as e:
                _record_failure(label, e)

    except Exception as e:
        _record_failure(section, e)


# Secções do snapshot que a página de comparação usa (sem "linhas" nem a busca de fase, que é a
# parte lenta e não entra na página).
_COMPARISON_SECTIONS = ("overlap_resumo", "esperas_54", "isocrona", "populacao", "isocrona_nos", "isocrona_huc", "redundancia")


def _load_snapshot_module():
    """`scripts/snapshot_metrics.py` carregado por caminho (scripts/ não é um pacote): a página de
    comparação usa EXATAMENTE os números de controlo de reports/metricas/, não uma cópia do cálculo."""
    path = project_root() / "scripts" / "snapshot_metrics.py"
    spec = importlib.util.spec_from_file_location("snapshot_metrics", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def regenerate_comparison_html() -> None:
    """Páginas de comparação de cenários (D2.5; pares desde o N1): um snapshot por cenário de
    COMPARISON_PAIRS, tirado uma só vez e reaproveitado por todos os pares (nada gravado em
    outputs/ pelo snapshot) -> outputs/comparacao/<antes>_vs_<depois>.{html,csv} por par.
    Corre depois das secções de overlap, para reaproveitar o cache de métricas já atualizado.
    Um par com um feed em falta é saltado; os outros continuam."""
    section = "comparação de cenários"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando comparação de cenários...")
    print("=" * 60)

    names = list(dict.fromkeys(name for pair in COMPARISON_PAIRS for name in pair))
    available = set()
    for name in names:
        sc = get_scenario(name)
        if _require_dataset(sc.smtuc) and _require_dataset(sc.metro):
            available.add(name)
        else:
            _record_skip(section, f"{name}: datasets GTFS {sc.smtuc}/{sc.metro} não disponíveis")
    pairs = [pair for pair in COMPARISON_PAIRS if set(pair) <= available]
    if not pairs:
        return
    try:
        require_geo_stack()
        require_bgri_data()
    except RuntimeError as e:  # só "indisponível"; outro erro = falha
        _record_skip(section, f"geostack/BGRI não disponível (isócronas e população): {e}")
        return

    try:
        snapshot_metrics = _load_snapshot_module()
        snaps = {
            name: snapshot_metrics.take_snapshot(f"pagina_{name}", scenario=name, sections=_COMPARISON_SECTIONS)
            for name in names
            if any(name in pair for pair in pairs)
        }
    except Exception as e:
        _record_failure(section, e)
        return

    out_dir = project_root() / OUTPUTS_COMPARISON_DIR
    for before_name, after_name in pairs:
        stem = f"{before_name}_vs_{after_name}"
        try:
            created = create_scenario_comparison_html(
                out_dir / f"{stem}.html",
                before=snaps[before_name],
                after=snaps[after_name],
                csv_path=out_dir / f"{stem}.csv",
            )
            print(f"[SUCCESS] Comparação de cenários ({stem}): {created}")
        except Exception as e:
            _record_failure(f"{section} {stem}", e)


def _line_changes():
    """Avisos SMTUC (SMTUC_LINE_CHANGES_CSV) ou None se o ficheiro não existir."""
    path = project_root() / SMTUC_LINE_CHANGES_CSV
    return network_diff.load_line_changes(path) if path.exists() else None


def _network_diff(before, after, changes):
    """Diferenças de rede SMTUC entre dois cenários, com as métricas por linha e os avisos."""
    day_b = resolve_reference_day(scenario=before)
    day_a = resolve_reference_day(scenario=after)
    gtfs_b, gtfs_a = load_gtfs_cached(before.smtuc), load_gtfs_cached(after.smtuc)
    diff = network_diff.compare_networks(
        network_diff.line_profiles(gtfs_b, day_b),
        network_diff.line_profiles(gtfs_a, day_a),
        network_diff.stop_coordinates(gtfs_b),
        network_diff.stop_coordinates(gtfs_a),
    )
    diff = network_diff.add_line_metrics(diff, load_line_metrics_db(scenario=before), load_line_metrics_db(scenario=after))
    return network_diff.annotate_line_changes(diff, changes)


def regenerate_redundancy_html() -> None:
    """Redundância autocarro x metro (N2.5): ranking de cada cenário -> outputs/redundancia/
    ranking<sufixo>.{html,csv}; e, por par de NETWORK_DIFF_PAIRS, o que o horário novo fez às
    linhas mais redundantes do anterior -> medidas_<antes>_vs_<depois>.{html,csv}; e, por página de
    METRO_EXTENSION_PAGES (N3.4), o que o metro novo faz à redundância -> aumento_<antes>_vs_<depois>."""
    section = "redundância"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando páginas de redundância...")
    print("=" * 60)
    out_dir = project_root() / OUTPUTS_REDUNDANCY_DIR
    wastes = {}
    for name in scenario_names():
        sc = get_scenario(name)
        if not _require_dataset(sc.smtuc) or not _require_dataset(sc.metro):
            _record_skip(f"{section} {name}", f"datasets GTFS {sc.smtuc}/{sc.metro} não disponíveis")
            continue
        stem = scenario_output_path("ranking.html", sc)[: -len(".html")]
        try:
            wastes[name] = scenario_waste(sc)
            created = create_ranking_html(out_dir / f"{stem}.html", wastes[name], sc.display_name,
                                          top_n=REDUNDANCY_TOP_N, csv_path=out_dir / f"{stem}.csv")
            print(f"[SUCCESS] Ranking de redundância ({name}): {created}")
        except Exception as e:
            _record_failure(f"{section} {name}", e)
    changes = _line_changes()
    for before_name, after_name in NETWORK_DIFF_PAIRS:
        stem = f"medidas_{before_name}_vs_{after_name}"
        if before_name not in wastes or after_name not in wastes:
            _record_skip(f"{section} {stem}", "falta o ranking de um dos cenários")
            continue
        before, after = get_scenario(before_name), get_scenario(after_name)
        try:
            created = create_measures_html(
                out_dir / f"{stem}.html", wastes[before_name], wastes[after_name], _network_diff(before, after, changes),
                before.display_name, after.display_name, top_n=REDUNDANCY_TOP_N, csv_path=out_dir / f"{stem}.csv",
            )
            print(f"[SUCCESS] Medidas nas linhas mais redundantes ({stem}): {created}")
        except Exception as e:
            _record_failure(f"{section} {stem}", e)
    for before_name, after_name, sensitivity in METRO_EXTENSION_PAGES:
        stem = f"aumento_{before_name}_vs_{after_name}"
        names = [before_name, after_name] + ([sensitivity] if sensitivity else [])
        if any(name not in wastes for name in names):
            _record_skip(f"{section} {stem}", "falta o ranking de um dos cenários")
            continue
        try:
            temporal = {get_scenario(name).display_name: load_line_metrics_db(scenario=name) for name in names}
            created = create_extension_html(
                out_dir / f"{stem}.html", wastes[before_name], wastes[after_name],
                _ordered_new_stations(before_name, after_name), get_scenario(before_name).display_name,
                get_scenario(after_name).display_name, temporal, top_n=REDUNDANCY_TOP_N, csv_path=out_dir / f"{stem}.csv",
            )
            print(f"[SUCCESS] Aumento da redundância com o metro novo ({stem}): {created}")
        except Exception as e:
            _record_failure(f"{section} {stem}", e)
        cap = f"capacidade_{before_name}_vs_{after_name}"
        try:
            created = create_capacity_html(
                out_dir / f"{cap}.html", wastes[before_name], wastes[after_name], _ordered_new_stations(before_name, after_name),
                get_scenario(after_name).display_name, top_n=REDUNDANCY_TOP_N, csv_path=out_dir / f"{cap}.csv",
            )
            print(f"[SUCCESS] Capacidade nos corredores das estações novas ({cap}): {created}")
        except Exception as e:
            _record_failure(f"{section} {cap}", e)


def regenerate_hospital_line_html() -> None:
    """Horário assumido da Linha do Hospital (N3.5) -> OUTPUTS_PLANNED_DIR/linha_hospital.html: os
    troços do PROVENANCE do metro do primeiro cenário de HOSPITAL_LINE_PAGE_SCENARIOS e o serviço
    num dia útil na estação dos HUC em cada um."""
    section = "linha do hospital"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando página da Linha do Hospital (planeado)...")
    print("=" * 60)
    from gtfs_processing.gtfs import dataset_dir
    from gtfs_processing.hospital_line import station_service
    from gtfs_processing.kmz import HOSPITAL_UP
    from overlap.redundancy import station_name

    scenarios = [get_scenario(name) for name in HOSPITAL_LINE_PAGE_SCENARIOS]
    missing = [sc.metro for sc in scenarios if not _require_dataset(sc.metro)]
    if not scenarios or missing:
        _record_skip(section, f"datasets do metro planeado não disponíveis: {missing}")
        return
    try:
        station = str(HOSPITAL_ISOCHRONE_ORIGIN[0])
        terminus = station_name(HOSPITAL_UP[-1])
        day = resolve_reference_day(scenario=scenarios[0])
        step = extension_step(dataset_dir(scenarios[0].metro) / "PROVENANCE.json")
        services = {
            sc.display_name: station_service(load_gtfs_cached(sc.metro), resolve_reference_day(scenario=sc), station,
                                             terminus, (FREQUENCY_WINDOW_START_H, FREQUENCY_WINDOW_END_H))
            for sc in scenarios
        }
        created = create_hospital_line_html(project_root() / OUTPUTS_PLANNED_DIR / "linha_hospital.html", step, services,
                                            station, day.strftime("%d/%m/%Y"))
        print(f"[SUCCESS] Linha do Hospital (horário assumido): {created}")
    except Exception as e:
        _record_failure(section, e)


def regenerate_invest_html() -> None:
    """Onde investir (N4.2) por par de INVEST_PAGES -> OUTPUTS_INVEST_DIR/onde_<antes>_vs_<depois>.
    {html,csv}: acesso aos locais do catálogo nos dois cenários (~2 min cada, calculado uma só vez por
    cenário mesmo que entre em vários pares), linhas do horário do segundo e as horas SMTUC nos
    corredores das estações novas do metro. Um par sem estações novas (mesmo metro, ex.: fase 3 ->
    proposta, revisão N5) sai sem orçamento: a página mostra só o acesso nos dois cenários."""
    section = "onde investir"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando a página onde investir...")
    print("=" * 60)
    from population.poi_access import arrival_deadlines, load_all_points, poi_access
    from population.where_to_invest import distance_matrix, group_places, line_passages, lines_near, where_to_invest
    from visualizations.invest_page import create_invest_html

    try:
        require_geo_stack()
        require_bgri_data()
    except RuntimeError as e:  # só "indisponível"; outro erro = falha
        _record_skip(section, str(e))
        return
    import pandas as pd

    out_dir = project_root() / OUTPUTS_INVEST_DIR
    access: dict = {}  # por cenário: o mesmo cenário em vários pares calcula-se uma vez
    for before_name, after_name in INVEST_PAGES:
        stem = f"onde_{before_name}_vs_{after_name}"
        before, after = get_scenario(before_name), get_scenario(after_name)
        missing = [d for sc in (before, after) for d in sc.datasets if not _require_dataset(d)]
        if missing:
            _record_skip(f"{section} {stem}", f"datasets GTFS não disponíveis: {missing}")
            continue
        try:
            places = group_places(load_all_points())
            deadlines = arrival_deadlines()
            for sc in (before, after):
                if sc.name in access:
                    continue
                day_str = resolve_reference_day(scenario=sc).strftime("%Y-%m-%d")
                print(f"[INFO] {sc.name}: acesso a {len(places)} locais ({len(deadlines)} chegadas)...")
                merged = compute_underserved_zones(day_str=day_str, datasets=sc.datasets, output_csv_path=None)
                access[sc.name] = poi_access(merged, places, sc.datasets, day_str, deadlines, POI_ACCESS_THRESHOLD_MIN)
            stations = _ordered_new_stations(before_name, after_name)
            if stations:
                freed = metro_extension_increase(scenario_waste(before), scenario_waste(after), stations)
                freed = freed[freed["horas_novas"] > 0]
            else:  # mesmo metro: sem estações novas, sem orçamento novo
                freed = pd.DataFrame({"line": pd.Series(dtype=str), "horas_novas": pd.Series(dtype=float)})
            day = resolve_reference_day(scenario=after)
            near = lines_near(places, line_passages(load_gtfs_cached(after.smtuc), day), CATCHMENT_M)
            table = where_to_invest(access[before_name], access[after_name], places, near, freed)
            matrix = distance_matrix(near, freed, table["local"].head(INVEST_WORST_N).tolist())
            created = create_invest_html(
                out_dir / f"{stem}.html", table, matrix, float(freed["horas_novas"].sum()), int(len(freed)),
                before.display_name, after.display_name, day.strftime("%d/%m/%Y"), POI_ACCESS_THRESHOLD_MIN,
                f"das {deadlines[0][:5]} às {deadlines[-1][:5]} de {POI_ACCESS_ARRIVAL_STEP_MIN} em {POI_ACCESS_ARRIVAL_STEP_MIN} min",
                CATCHMENT_M, underserved_href=(f"../population/subservico_{before_name}_vs_{after_name}.html"
                                             if (before_name, after_name) in UNDERSERVED_PAGES else None),
                csv_path=out_dir / f"{stem}.csv",
            )
            print(f"[SUCCESS] Onde investir ({stem}): {created}")
        except Exception as e:
            _record_failure(f"{section} {stem}", e)


def _ordered_new_stations(before_name: str, after_name: str) -> tuple[str, ...]:
    """Estações novas do metro de `after`, pela ordem da Linha do Hospital a subir quando lá estão."""
    from gtfs_processing.kmz import HOSPITAL_UP
    from overlap.redundancy import station_name

    order = {station_name(s): i for i, s in enumerate(HOSPITAL_UP)}
    return tuple(sorted(new_stations(before_name, after_name), key=lambda s: (order.get(s, len(order)), s)))


def _proposal_budget(before, after) -> dict | None:
    """Orçamento e frota da proposta de `after` (revisão N5), do PROVENANCE.json da pasta do seu
    SMTUC; None se essa pasta não vier de uma proposta. Um PROVENANCE sem a frota calcula-a com a
    regra do build (`proposal.fleet_peaks`), no dia do orçamento."""
    from datetime import date

    from gtfs_processing.proposal import fleet_peaks, provenance_budget

    budget = provenance_budget(dataset_dir(after.smtuc_base))
    if budget is None or budget.get("maximo_em_curso"):
        return budget
    day = date.fromisoformat(str(budget["dia"]))
    feeds = [load_gtfs_cached(sc.smtuc) for sc in (before, after)]
    budget["maximo_em_curso"] = fleet_peaks(*[(g.trips, g.stop_times, active_service_ids(g, day)) for g in feeds])
    return budget


def regenerate_synthesis_html() -> None:
    """Síntese da escada (revisão N5): uma linha por par de SYNTHESIS_PAIRS, lida dos CSV que
    regenerate_comparison_html acabou de escrever (os mesmos números, nada recalculado) ->
    OUTPUTS_COMPARISON_DIR/sintese.html."""
    section = "síntese da escada"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando a síntese da escada de cenários...")
    print("=" * 60)
    from visualizations.synthesis_page import create_synthesis_html

    out_dir = project_root() / OUTPUTS_COMPARISON_DIR
    try:
        created = create_synthesis_html(out_dir / "sintese.html", SYNTHESIS_PAIRS, out_dir)
        print(f"[SUCCESS] Síntese: {created}")
    except Exception as e:
        _record_failure(section, e)


def regenerate_network_diff_html() -> None:
    """Diferenças de rede SMTUC linha a linha (N1.3) para cada par de NETWORK_DIFF_PAIRS ->
    outputs/comparacao/rede_<antes>_vs_<depois>.{html,csv}. Usa o cache de métricas por linha de
    cada cenário (já atualizado pelas secções de overlap) e os avisos de SMTUC_LINE_CHANGES_CSV."""
    section = "diferenças de rede"
    print("\n" + "=" * 60)
    print("[INFO] Regenerando diferenças de rede SMTUC...")
    print("=" * 60)

    changes = _line_changes()
    if changes is None:
        _record_warning(section, f"sem avisos SMTUC ({SMTUC_LINE_CHANGES_CSV} não existe): linhas sem anotação")
    out_dir = project_root() / OUTPUTS_COMPARISON_DIR
    for before_name, after_name in NETWORK_DIFF_PAIRS:
        stem = f"rede_{before_name}_vs_{after_name}"
        before, after = get_scenario(before_name), get_scenario(after_name)
        if not _require_dataset(before.smtuc) or not _require_dataset(after.smtuc):
            _record_skip(f"{section} {stem}", f"datasets SMTUC {before.smtuc}/{after.smtuc} não disponíveis")
            continue
        try:
            day_b = resolve_reference_day(scenario=before)
            day_a = resolve_reference_day(scenario=after)
            diff = _network_diff(before, after, changes)
            created = create_network_diff_html(
                out_dir / f"{stem}.html",
                diff,
                before_label=before.display_name,
                after_label=after.display_name,
                note_html=default_note_html(day_b.strftime("%d/%m/%Y"), day_a.strftime("%d/%m/%Y")),
                csv_path=out_dir / f"{stem}.csv",
                budget=_proposal_budget(before, after),
            )
            print(f"[SUCCESS] Diferenças de rede ({stem}): {created}")
        except Exception as e:
            _record_failure(f"{section} {stem}", e)


def regenerate_master_dashboard() -> None:
    """Regenera o dashboard master."""
    print("\n" + "=" * 60)
    print("[INFO] Regenerando Dashboard Master...")
    print("=" * 60)
    
    try:
        root = project_root()
        dashboard_path = root / "outputs" / "dashboard.html"
        
        print("[INFO] Gerando dashboard master...")
        created = create_master_dashboard_html(dashboard_path)
        print(f"[SUCCESS] Dashboard master: {created}")
        
    except Exception as e:
        _record_failure("dashboard master", e)


def regenerate_presentation_dashboard() -> None:
    """Regenera o dashboard de mockups da apresentacao."""
    print("\n" + "=" * 60)
    print("[INFO] Regenerando Dashboard de Mockups...")
    print("=" * 60)

    try:
        root = project_root()
        dashboard_path = root / "outputs" / "mockups_dashboard.html"

        print("[INFO] Gerando dashboard de mockups...")
        created = create_presentation_dashboard_html(dashboard_path)
        print(f"[SUCCESS] Dashboard mockups: {created}")

    except Exception as e:
        _record_failure("dashboard de mockups", e)


def regenerate_feednplay_dashboard() -> None:
    """Regenera o esqueleto do dashboard para a parede FeedNPlay."""
    print("\n" + "=" * 60)
    print("[INFO] Regenerando Dashboard FeedNPlay (esqueleto)...")
    print("=" * 60)

    try:
        root = project_root()
        dashboard_path = root / "outputs" / "feednplay_dashboard.html"

        print("[INFO] Gerando dashboard FeedNPlay...")
        created = create_feednplay_dashboard_html(dashboard_path)
        print(f"[SUCCESS] Dashboard FeedNPlay: {created}")

    except Exception as e:
        _record_failure("dashboard FeedNPlay", e)


def main() -> None:
    """Executa regeneração completa de todos os HTMLs. Sai com código 1 se o dia de referência
    for inválido ou se alguma secção/artefacto falhar (ver _print_summary)."""
    _configure_utf8_output()
    print("\n" + "=" * 60)
    print("REGENERANDO TODOS OS HTMLS DA DASHBOARD")
    print("=" * 60 + "\n")

    if not _validate_reference_day():
        print("[ERROR] Dia de referência inválido para pelo menos um feed GTFS - nada foi regenerado.")
        sys.exit(1)

    # Regenerar em ordem. Um erro que escape a uma secção (fora dos try de cada artefacto) é
    # registado como falha dessa secção e as seguintes correm na mesma (auditoria de 2026-11-30:
    # antes os require_* apanhavam qualquer Exception e um erro real passava por "indisponível").
    for section in (
        regenerate_population_htmls,
        regenerate_overlap_htmls,
        regenerate_overlap_other_scenarios_htmls,
        regenerate_integration_htmls,
        regenerate_comparison_html,
        regenerate_network_diff_html,
        regenerate_redundancy_html,
        regenerate_hospital_line_html,
        regenerate_invest_html,
        regenerate_synthesis_html,
        regenerate_master_dashboard,
        regenerate_presentation_dashboard,
        regenerate_feednplay_dashboard,
    ):
        try:
            section()
        except Exception as exc:
            _record_failure(section.__name__, exc)

    exit_code = _print_summary()
    print("[INFO] Ver: python -m http.server 8000 (raiz do repo) -> http://localhost:8000/outputs/dashboard.html")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

