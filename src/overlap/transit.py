"""Tabelas metro vs autocarro da linha 54 nos nós de integração (os dois sentidos do transbordo).

`build_line_stop_vs_metro_table` (metro -> autocarro) e `build_reverse_stop_vs_metro_table`
(autocarro -> metro) devolvem e gravam em CSV o MESMO esquema de colunas, que a regra das esperas
(`overlap.waits.compute_transfer_waits`), as propostas de horário (`overlap.phase`), as páginas
(`visualizations.integration`), as métricas de ligação (`overlap.connection_metrics`) e a busca de
fase leem. As paragens dos nós e o sentido vêm de `overlap.nodes`. Até à auditoria de 2026-11-30
este ficheiro tinha também os nós, a regra do transbordo, as métricas e as sugestões de percurso
(~1300 linhas).
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pandas as pd

from config import OUTPUTS_INTEGRATION_DIR
from paths import PROJECT_ROOT
from gtfs_processing.gtfs import load_gtfs_cached
from gtfs_processing.gtfs_probe import active_service_ids
from gtfs_processing.timeutil import hhmmss_to_seconds
from gtfs_processing.scenarios import Scenario, get_scenario, scenario_reference_day
from overlap.nodes import (
    arrival_events_for_stop,
    arrival_times_for_stop,
    bus_origin_label,
    matching_stop_ids,
    node_stop_ids,
    origin_candidates_by_line,
    pick_best_target_stop_id,
    towards_arrival_times_for_stop,
)
from overlap.waits import transfer_minutes


# Nota: a resolução de service_id ativos para um dia (incluindo o fallback por alias de
# dia-da-semana para feeds como o metrobus, onde trips.txt usa "WD"/"SAT"/"SUN" mas
# calendar.txt usa "Dias Uteis"/"Sabados"/"Domingos e Feriados") vive agora em
# `gtfs_processing.gtfs_probe.active_service_ids` - único sítio, usado por todos os
# chamadores (antes só este módulo tinha o fallback, deixando reachability/isócronas,
# sugestões de percurso e o score de população a excluir sempre o metrobus).


def safe_slug(value: str) -> str:
    """Texto -> slug ASCII [a-z0-9_] para nomes de ficheiros. É o que nomeia os CSV de
    `outputs/integration/`, por isso visualizations.integration usa ESTA função para os voltar a
    encontrar (antes tinha uma cópia própria que mantinha letras acentuadas - nomes divergentes)."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", str(value).strip().lower())
    cleaned = cleaned.strip("_")
    return cleaned or "value"


def normalize_line_numbers(line_number: str | int | list[str | int] | tuple[str | int, ...]) -> list[str]:
    if isinstance(line_number, (list, tuple, set)):
        raw = [str(v).strip() for v in line_number if str(v).strip()]
    else:
        text = str(line_number).strip()
        if "," in text:
            raw = [p.strip() for p in text.split(",") if p.strip()]
        else:
            raw = [text] if text else []
    return list(dict.fromkeys(raw))


def resolve_reference_day(day_str: str | None = None, scenario: str | Scenario | None = None) -> date:
    """Dia de referência de um cenário (config.SCENARIOS; None = config.DEFAULT_SCENARIO) - usado
    por todas as visualizações com horários GTFS (integração, isócronas, população, métricas).

    `day_str` é IGNORADO de propósito (mantido por compatibilidade): o dia não se escolhe em cada
    chamada, vem do cenário e de config.USE_FIXED_REFERENCE_DAY - ver
    gtfs_processing.scenarios.scenario_reference_day. Para outro dia, outro cenário."""
    _ = day_str
    return scenario_reference_day(scenario)


# Esquema ÚNICO das tabelas dos dois sentidos (ver build_reverse_stop_vs_metro_table): é o
# contrato que overlap.waits.compute_transfer_waits, overlap.phase e as páginas leem.
TABLE_COLUMNS = [
    "idx",
    "bus_line",
    "bus_line_passage",
    "bus_stop",
    "bus_time",
    "metro_stop",
    "metro_time_from_origin",
    "origin_ref",
    "date",
    "bus_stop_id",
    "metro_stop_id",
    "target_transfer_min",
    "trigger_transfer_min",
]


def _trips_on_day(gtfs, day: date) -> pd.DataFrame:
    """Viagens com serviço em `day`. Filtra SEMPRE (mesmo com o conjunto vazio = dia sem serviço) -
    ver active_service_ids."""
    trips = gtfs.trips.copy()
    return trips[trips["service_id"].isin(active_service_ids(gtfs, day))]


def _write_table(rows: list[dict], output_dir: str | Path | None, csv_name: str) -> pd.DataFrame:
    """Tabela com TABLE_COLUMNS (sem linhas = só o cabeçalho), gravada em `output_dir` - por omissão
    OUTPUTS_INTEGRATION_DIR, a pasta partilhada do dashboard; um teste passa o seu tmp_path."""
    out_df = pd.DataFrame(rows, columns=TABLE_COLUMNS) if rows else pd.DataFrame(columns=TABLE_COLUMNS)
    out_dir = Path(output_dir) if output_dir is not None else PROJECT_ROOT / OUTPUTS_INTEGRATION_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_dir / csv_name, index=False)
    return out_df


def _resolve_bus_arrival_events(
    gtfs_bus,
    day: date,
    bus_target_candidates: list[str],
    bus_origin_by_line: dict[str, list[str]],
    line_number: str | int | list[str | int] | tuple[str | int, ...],
) -> tuple[list[dict[str, str]], str, str]:
    """Resolve os eventos de chegada de autocarro (uma ou mais linhas) a uma paragem, filtrados
    por sentido (`bus_origin_by_line`: paragens de origem de CADA linha). Partilhado por
    `build_line_stop_vs_metro_table` e `build_reverse_stop_vs_metro_table` - a mesma resolução de
    linha->paragem->sentido serve os dois sentidos da comparação com o metro.

    Devolve `(bus_events, line_label, line_slug)`. Cada linha é resolvida de forma totalmente
    independente das outras (paragem física e sentido próprios): ao combinar várias linhas (ex.
    54+38) uma linha não pode contaminar a escolha da paragem nem o sentido das outras.

    Uma linha com viagens no dia mas NENHUMA a passar no nó depois da sua origem levanta
    ValueError: antes contribuía 0 passagens em silêncio (a 38 "vinda de Portela", que nunca lá
    passa; a 54 no Ep225, que sai de Parque 2) e o gráfico saía vazio ou só com outra linha. Uma
    linha sem viagens nesse dia (dia sem serviço) continua a dar 0.
    """
    line_values = normalize_line_numbers(line_number)
    if not line_values:
        raise ValueError("Linha(s) não indicada(s).")
    line_label = "+".join(line_values)
    line_slug = "_".join(safe_slug(v) for v in line_values)

    routes = gtfs_bus.routes.copy()
    if "route_short_name" in routes.columns:
        routes["route_short_name"] = routes["route_short_name"].astype(str)
    else:
        routes["route_short_name"] = ""

    all_bus_trips = _trips_on_day(gtfs_bus, day)

    route_to_line = {}
    if "route_short_name" in routes.columns:
        route_to_line = dict(
            zip(
                routes["route_id"].tolist(),
                routes["route_short_name"].astype(str).str.strip().tolist(),
            )
        )

    # A linha identifica-se pelo número público (route_short_name). O route_id só serve quando o
    # feed não tem números públicos nenhuns: nos feeds SMTUC antigos o route_id "54" é a linha 5F
    # (Pedrulha-Portagem) e a 54 verdadeira tem route_id 684/685 - recorrer ao route_id quando o
    # número não existe apanhava a linha errada em silêncio (ex.: Ep202, que ainda não tinha a 54).
    short_names = routes["route_short_name"].str.strip()
    use_route_id = not short_names.replace({"nan": "", "None": ""}).astype(bool).any()
    match_col = routes["route_id"].str.strip() if use_route_id else short_names

    bus_events: list[dict[str, str]] = []
    missing = [v for v in line_values if not (match_col == v).any()]
    if missing:
        raise ValueError(
            f"Linha(s) não encontrada(s) no feed: {', '.join(missing)} (procuradas em "
            f"{'route_id' if use_route_id else 'route_short_name'})"
        )
    for line_val in line_values:
        route_ids = routes[match_col == line_val]["route_id"].drop_duplicates().tolist()

        line_trips = all_bus_trips[all_bus_trips["route_id"].isin(route_ids)]
        if line_trips.empty:
            continue

        line_origins = bus_origin_by_line[line_val]
        line_target_stop_id = pick_best_target_stop_id(
            gtfs=gtfs_bus,
            trips=line_trips,
            target_candidates=bus_target_candidates,
            origin_candidates=line_origins,
        )
        line_by_trip = {
            str(row["trip_id"]): str(route_to_line.get(str(row["route_id"]), str(row["route_id"]))).strip()
            for _, row in line_trips[["trip_id", "route_id"]].iterrows()
        }
        line_events = arrival_events_for_stop(
            gtfs=gtfs_bus,
            trips=line_trips,
            target_stop_id=line_target_stop_id,
            origin_candidates=line_origins,
            line_by_trip=line_by_trip,
        )
        if not line_events:
            raise ValueError(
                f"Linha {line_val}: {len(line_trips)} viagens em {day.isoformat()}, mas nenhuma passa no nó "
                f"(paragens {bus_target_candidates[:6]}) depois da origem pedida (paragens {line_origins[:6]}) - "
                "origem ou paragem erradas para este feed?"
            )
        # Paragem física usada por esta linha (pode ser diferente entre linhas no mesmo nó - ex.:
        # Portagem tem várias) - necessária para o tempo de transbordo de cada passagem.
        for ev in line_events:
            ev["stop_id"] = str(line_target_stop_id)
        bus_events.extend(line_events)

    bus_events = sorted(bus_events, key=lambda ev: (hhmmss_to_seconds(str(ev["time"])), str(ev["line"])))
    return bus_events, line_label, line_slug


def build_line_stop_vs_metro_table(
    metro_stop_ref: str,
    bus_stop_ref: str,
    line_number: str | int | list[str | int] | tuple[str | int, ...],
    day_str: str | None = None,
    metro_origin_ref: str = "Portagem",
    bus_origin_ref: str | dict = "Portagem",
    output_csv_name: str | None = None,
    output_dir: str | Path | None = None,
    scenario: str | Scenario | None = None,
) -> pd.DataFrame:
    """
    Gera uma tabela comparando horários de autocarro e metro numa paragem de destino.

    `bus_origin_ref`: origem (sentido) do autocarro, uma para todas as linhas ou {linha: origem}.
    As paragens de autocarro do nó e da origem incluem as que ficam a <=
    config.INTEGRATION_STOP_RADIUS_M das que correspondem ao nome (ver `node_stop_ids`).

    Requer apenas: nome/id da paragem de metro, nome/id da paragem de autocarro e número da linha.
    Os feeds (SMTUC e Metro) e o dia de referência vêm de `scenario` (config.SCENARIOS; None = o
    cenário por omissão).

    Por omissão escreve o CSV em `OUTPUTS_INTEGRATION_DIR` (o mesmo diretório partilhado usado
    pelo dashboard). Passa `output_dir` (ex.: `tmp_path` de um teste) para escrever noutro sítio
    sem afetar os ficheiros publicados.
    """
    sc = get_scenario(scenario)
    day = resolve_reference_day(day_str, scenario=sc)

    gtfs_bus = load_gtfs_cached(sc.smtuc)
    gtfs_metro = load_gtfs_cached(sc.metro)

    # Candidate ids para filtrar sentido (ex.: Portagem -> Portela)
    line_values = normalize_line_numbers(line_number)
    bus_origin_by_line = origin_candidates_by_line(gtfs_bus, bus_origin_ref, line_values)
    metro_origin_candidates = matching_stop_ids(gtfs_metro, str(metro_origin_ref))
    bus_target_candidates = node_stop_ids(gtfs_bus, str(bus_stop_ref))
    metro_target_candidates = matching_stop_ids(gtfs_metro, str(metro_stop_ref))

    if not bus_target_candidates:
        raise ValueError(f"Paragem de autocarro não encontrada: {bus_stop_ref}")
    if not metro_target_candidates:
        raise ValueError(f"Paragem de metro não encontrada: {metro_stop_ref}")
    if not metro_origin_candidates:
        # Sem isto o sentido deixava de ser filtrado (ver overlap.nodes.check_origin_candidates).
        raise ValueError(f"Paragem de metro (origem/sentido) não encontrada: {metro_origin_ref}")

    metro_trips = _trips_on_day(gtfs_metro, day)

    metro_stop_id = pick_best_target_stop_id(
        gtfs=gtfs_metro,
        trips=metro_trips,
        target_candidates=metro_target_candidates,
        origin_candidates=metro_origin_candidates,
    )

    bus_events, line_label, line_slug = _resolve_bus_arrival_events(
        gtfs_bus, day, bus_target_candidates, bus_origin_by_line, line_number
    )
    bus_times = [ev["time"] for ev in bus_events]
    bus_lines = [ev["line"] for ev in bus_events]
    bus_stop_ids = [ev.get("stop_id", "") for ev in bus_events]
    transfer_by_stop = {
        sid: transfer_minutes(gtfs_metro, metro_stop_id, gtfs_bus, sid) for sid in dict.fromkeys(bus_stop_ids) if sid
    }
    metro_times = arrival_times_for_stop(
        gtfs=gtfs_metro,
        trips=metro_trips,
        target_stop_id=metro_stop_id,
        origin_candidates=metro_origin_candidates,
    )

    n = max(len(bus_times), len(metro_times))
    csv_name = output_csv_name or f"line_{line_slug}_bus_{safe_slug(bus_stop_ref)}_metro_{safe_slug(metro_stop_ref)}.csv"
    rows = []
    for i in range(n):
        rows.append(
            {
                "idx": i + 1,
                "bus_line": line_label,
                "bus_line_passage": bus_lines[i] if i < len(bus_lines) else "",
                "bus_stop": str(bus_stop_ref),
                "bus_time": bus_times[i] if i < len(bus_times) else "",
                "metro_stop": str(metro_stop_ref),
                "metro_time_from_origin": metro_times[i] if i < len(metro_times) else "",
                "origin_ref": str(metro_origin_ref),
                "date": day.strftime("%Y-%m-%d"),
                # Transbordo metro -> esta paragem de autocarro (alinhado com bus_time).
                "bus_stop_id": bus_stop_ids[i] if i < len(bus_stop_ids) else "",
                "metro_stop_id": str(metro_stop_id),
                "target_transfer_min": transfer_by_stop.get(bus_stop_ids[i]) if i < len(bus_stop_ids) else None,
                "trigger_transfer_min": 0.0 if i < len(metro_times) else None,
            }
        )

    return _write_table(rows, output_dir, csv_name)


def informative_reverse_senses(site: dict, scenario: str | Scenario | None = None) -> list[dict]:
    """Sentidos bus->metro EXTRA de um nó (`site["informative_reverse_senses"]`, config) que se
    aplicam ao cenário: só informativos - entram nas páginas de integração, nos snapshots e na
    comparação, mas NUNCA no objetivo da busca de desvio de fase (`scripts/search_phase_shift.py`
    usa só `reverse_metro_towards_ref`). Cada um: `key` (sufixo do sentido, ex. "norte"),
    `label`, `towards_refs` e `scenarios` (onde existe - ex. o norte de Portagem só na fase 2:
    no feed da fase 1 o metro acaba em Portagem). Um cenário fora de `scenarios` -> nada; num
    cenário de `scenarios` as paragens têm de existir (build_reverse_stop_vs_metro_table rebenta)."""
    name = get_scenario(scenario).name
    return [dict(sense) for sense in site.get("informative_reverse_senses", ()) if name in sense["scenarios"]]


def build_reverse_stop_vs_metro_table(
    bus_stop_ref: str,
    metro_stop_ref: str,
    line_number: str | int | list[str | int] | tuple[str | int, ...],
    metro_towards_ref: str | tuple[str, ...] | list[str],
    day_str: str | None = None,
    bus_origin_ref: str | dict = "Portagem",
    output_csv_name: str | None = None,
    output_dir: str | Path | None = None,
    scenario: str | Scenario | None = None,
) -> pd.DataFrame:
    """
    Gera a tabela do sentido INVERSO de `build_line_stop_vs_metro_table`: em vez de "quanto
    tempo espera quem chega de metro pelo próximo autocarro", mede "quanto tempo espera quem
    chega de autocarro pela próxima partida de metro".

    `metro_towards_ref` identifica o sentido do metro que continua a viagem a partir de
    `metro_stop_ref`: só contam as viagens que passam numa paragem com este nome/id DEPOIS de
    `metro_stop_ref` (ex.: em Portagem, "Vale das Flores" = sentido Serpins). Usa-se uma paragem
    e não `trips.direction_id`/`route_id` porque esses códigos mudam de feed para feed (ver
    `towards_arrival_times_for_stop`). Vários nomes (tuplo/lista) = um sentido com vários ramos:
    conta a viagem que passar DEPOIS em qualquer um deles (ex.: Portagem na fase 2,
    `("Coimbra B", "República")` = sentido norte, ver `informative_reverse_senses`); cada nome tem
    de existir no feed.

    Devolve o MESMO esquema de colunas que `build_line_stop_vs_metro_table`
    (`bus_time`/`bus_line_passage`, `metro_time_from_origin`) mas com o conteúdo trocado, DE
    PROPÓSITO: `bus_time`/`bus_line_passage` passam a conter as PARTIDAS de metro (rotuladas
    "Metro" - é o que se quer apanhar) e `metro_time_from_origin` passa a conter as CHEGADAS de
    autocarro (é o que desencadeia a espera). Isto mantém o contrato de colunas que
    `build_waits_table` e as funções de visualização em `visualizations/integration.py` já
    esperam, para as reutilizar sem alterações nos dois sentidos.
    """
    sc = get_scenario(scenario)
    day = resolve_reference_day(day_str, scenario=sc)

    gtfs_bus = load_gtfs_cached(sc.smtuc)
    gtfs_metro = load_gtfs_cached(sc.metro)

    bus_origin_by_line = origin_candidates_by_line(gtfs_bus, bus_origin_ref, normalize_line_numbers(line_number))
    bus_target_candidates = node_stop_ids(gtfs_bus, str(bus_stop_ref))
    metro_target_candidates = matching_stop_ids(gtfs_metro, str(metro_stop_ref))
    towards_refs = [metro_towards_ref] if isinstance(metro_towards_ref, str) else list(metro_towards_ref)
    if not towards_refs:
        raise ValueError("Sentido do metro (metro_towards_ref) não indicado.")
    metro_towards_candidates: list[str] = []
    for ref in towards_refs:
        found = matching_stop_ids(gtfs_metro, str(ref))
        if not found:
            # Um ramo em falta tem de rebentar (não só "nenhum"): senão o sentido perdia-o em silêncio.
            raise ValueError(f"Paragem de metro (sentido) não encontrada: {ref}")
        metro_towards_candidates.extend(found)
    metro_towards_candidates = list(dict.fromkeys(metro_towards_candidates))

    if not bus_target_candidates:
        raise ValueError(f"Paragem de autocarro não encontrada: {bus_stop_ref}")
    if not metro_target_candidates:
        raise ValueError(f"Paragem de metro não encontrada: {metro_stop_ref}")

    metro_trips = _trips_on_day(gtfs_metro, day)

    metro_stop_id = pick_best_target_stop_id(
        gtfs=gtfs_metro,
        trips=metro_trips,
        target_candidates=metro_target_candidates,
    )
    metro_departure_times = towards_arrival_times_for_stop(
        gtfs=gtfs_metro,
        trips=metro_trips,
        target_stop_id=metro_stop_id,
        towards_candidates=metro_towards_candidates,
    )

    bus_events, line_label, line_slug = _resolve_bus_arrival_events(
        gtfs_bus, day, bus_target_candidates, bus_origin_by_line, line_number
    )
    # (hora, paragem) únicos: com várias linhas, a mesma hora pode chegar a paragens diferentes,
    # cada uma com o seu tempo de transbordo até ao metro.
    bus_arrivals = sorted(
        {(str(ev["time"]), str(ev.get("stop_id", ""))) for ev in bus_events},
        key=lambda a: (hhmmss_to_seconds(a[0]), a[1]),
    )
    bus_arrival_times = [time for time, _ in bus_arrivals]
    transfer_by_stop = {
        sid: transfer_minutes(gtfs_bus, sid, gtfs_metro, metro_stop_id) for _, sid in bus_arrivals if sid
    }

    n = max(len(bus_arrival_times), len(metro_departure_times))
    csv_name = output_csv_name or (
        f"reverse_line_{line_slug}_bus_{safe_slug(bus_stop_ref)}_metro_{safe_slug(metro_stop_ref)}.csv"
    )
    rows = []
    for i in range(n):
        rows.append(
            {
                "idx": i + 1,
                "bus_line": "Metro",
                "bus_line_passage": "Metro",
                "bus_stop": str(metro_stop_ref),
                "bus_time": metro_departure_times[i] if i < len(metro_departure_times) else "",
                "metro_stop": str(bus_stop_ref),
                "metro_time_from_origin": bus_arrival_times[i] if i < len(bus_arrival_times) else "",
                "origin_ref": bus_origin_label(bus_origin_ref),
                "date": day.strftime("%Y-%m-%d"),
                # Transbordo desta paragem de autocarro -> metro (alinhado com metro_time_from_origin,
                # que nesta tabela invertida guarda as chegadas de autocarro).
                "bus_stop_id": bus_arrivals[i][1] if i < len(bus_arrivals) else "",
                "metro_stop_id": str(metro_stop_id),
                "target_transfer_min": 0.0 if i < len(metro_departure_times) else None,
                "trigger_transfer_min": transfer_by_stop.get(bus_arrivals[i][1]) if i < len(bus_arrivals) else None,
            }
        )

    return _write_table(rows, output_dir, csv_name)

