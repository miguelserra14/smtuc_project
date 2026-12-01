from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from config import OUTPUTS_INTEGRATION_DIR
from paths import PROJECT_ROOT
from overlap.phase import (
    build_waits_table,
    double_and_shift_reverse_schedule_bus_arrivals,
    double_and_shift_schedule_bus_times,
    shift_reverse_schedule_bus_arrivals,
    shift_schedule_bus_times,
)
from overlap.waits import none_if_nan, wait_summary
from overlap.connection_metrics import build_metro_bus_connection_metrics
from overlap.transit import (
    build_line_stop_vs_metro_table,
    build_reverse_stop_vs_metro_table,
    informative_reverse_senses as applicable_informative_senses,
    resolve_reference_day,
    safe_slug,
)
from gtfs_processing.scenarios import Scenario, get_scenario
from gtfs_processing.timeutil import hhmmss_to_seconds

from .io import read_template

try:
    import plotly.express as px
    import plotly.graph_objects as go
    import plotly.io as pio
except ImportError:  # pragma: no cover - dependência opcional (outro erro ao importar = falha, não "indisponível")
    px = None
    go = None
    pio = None


def _line_display(line_number: str | int | list[str | int] | tuple[str | int, ...]) -> str:
    if isinstance(line_number, (list, tuple, set)):
        items = [str(v).strip() for v in line_number if str(v).strip()]
        return "+".join(dict.fromkeys(items))
    text = str(line_number).strip()
    if "," in text:
        items = [p.strip() for p in text.split(",") if p.strip()]
        return "+".join(dict.fromkeys(items))
    return text


def _wait_summary(waits_df: pd.DataFrame) -> dict[str, float]:
    """Mediana e cobertura <= 10 min de uma tabela de esperas (regra de `overlap.waits`)."""
    waits = pd.to_numeric(waits_df["wait_min"], errors="coerce") if not waits_df.empty else []
    summary = wait_summary(waits)
    return {"median": summary["median"], "coverage10": summary["cov10"]}

def _wait_chart_traces(
    waits_df: pd.DataFrame,
    visible: bool,
    x_categories: list[str] | None = None,
    trigger_label: str = "Hora de chegada do metro",
    target_label: str = "Próximo autocarro",
    target_line_label: str = "Linha",
) -> tuple[list, pd.DataFrame]:
    """Constrói as barras de espera + sobreposições (0 min, sem ligação) para `waits_df`, com
    `visible` aplicado a todas as traces - usado para gerar o mesmo conjunto de traces várias
    vezes (horário atual, otimizado, melhorado) e trocar entre elas com um botão.

    `waits_df` guarda sempre as mesmas colunas (`metro_time`, `next_bus_time`,
    `next_bus_line`), mas o SIGNIFICADO troca consoante o sentido (ver
    `build_reverse_stop_vs_metro_table`): `trigger_label`/`target_label`/`target_line_label`
    deixam o chamador rotular o hover/eixo com o texto certo em vez de "metro"/"autocarro" fixos.

    `x_categories` (opcional): lista ordenada de horários (strings HH:MM:SS) partilhada por
    TODAS as variantes de uma mesma figura - cada linha de `waits_df` fica posicionada na sua
    posição real dentro desta lista, em vez de um índice 0..N-1 próprio a este `waits_df`. Sem
    isto, "otimizado" (chegadas desviadas no tempo) e sobretudo "melhorado" (o dobro das
    chegadas, no sentido inverso) ficavam com o eixo X desalinhado ou a transbordar para além dos
    rótulos do "atual" - ver `config.LINE_54_MELHORADO_PHASE_SHIFT_MIN`. Se omitido, usa-se a
    ordem posicional própria deste `waits_df` (comportamento antigo)."""
    waits_df_sorted = waits_df.copy()
    waits_df_sorted["metro_time_s"] = waits_df_sorted["metro_time"].apply(hhmmss_to_seconds)
    waits_df_sorted = waits_df_sorted.sort_values("metro_time_s").reset_index(drop=True)
    if x_categories:
        position_by_time = {t: i for i, t in enumerate(x_categories)}
        waits_df_sorted["index_label"] = waits_df_sorted["metro_time"].astype(str).map(position_by_time)
    else:
        waits_df_sorted["index_label"] = range(len(waits_df_sorted))

    zero_waits = waits_df_sorted[pd.to_numeric(waits_df_sorted["wait_min"], errors="coerce") == 0]
    no_link_waits = waits_df_sorted[waits_df_sorted["wait_class"] == "sem_ligacao"]
    bar_waits = waits_df_sorted[
        (pd.to_numeric(waits_df_sorted["wait_min"], errors="coerce") != 0)
        & (waits_df_sorted["wait_class"] != "sem_ligacao")
    ]

    bar_fig = px.bar(
        bar_waits,
        x="index_label",
        y="wait_min",
        color="wait_class",
        labels={"index_label": trigger_label, "wait_min": "Espera (min)"},
        color_discrete_map={"<=10": "#2a9d8f", "10-15": "#e9c46a", ">15": "#e76f51"},
        # Legenda sempre da espera mais curta para a mais longa (antes: ordem de aparição).
        category_orders={"wait_class": ["<=10", "10-15", ">15"]},
        hover_data={
            "metro_time": True,
            "next_bus_time": True,
            "next_bus_line": True,
            "wait_min": True,
            "transfer_min": True,
            "index_label": False,
        },
    )
    traces = list(bar_fig.data)
    for trace in traces:
        if getattr(trace, "hovertemplate", None):
            trace.hovertemplate = (
                trace.hovertemplate
                .replace("metro_time=", f"{trigger_label}=")
                .replace("next_bus_time=", f"{target_label}=")
                .replace("next_bus_line=", f"{target_line_label}=")
                .replace("transfer_min=", "Transbordo a pé, incluído (min)=")
            )

    if not zero_waits.empty:
        traces.append(
            go.Scatter(
                x=zero_waits["index_label"],
                y=[0] * len(zero_waits),
                mode="markers",
                name="0 min",
                marker={"size": 11, "color": "#2a9d8f", "line": {"width": 0.5, "color": "white"}},
                hovertemplate=(
                    f"{trigger_label}=%{{customdata[0]}}"
                    f"<br>{target_label}=%{{customdata[1]}}"
                    f"<br>{target_line_label}=%{{customdata[2]}}"
                    "<br>Espera (min)=0<extra></extra>"
                ),
                customdata=zero_waits[["metro_time", "next_bus_time", "next_bus_line"]].to_numpy(),
            )
        )

    if not no_link_waits.empty:
        traces.append(
            go.Scatter(
                x=no_link_waits["index_label"],
                y=[0] * len(no_link_waits),
                mode="markers",
                name="sem ligação",
                marker={"size": 11, "color": "#6c757d", "line": {"width": 0.5, "color": "white"}},
                hovertemplate="%{customdata[0]}<br>Sem ligação<extra></extra>",
                customdata=no_link_waits[["metro_time"]].to_numpy(),
            )
        )

    for trace in traces:
        trace.visible = visible

    return traces, waits_df_sorted


def _equity_heat_pivot(waits_df: pd.DataFrame) -> pd.DataFrame:
    period_labels = {
        "manha": "Manhã (6h-12h)",
        "meio_dia": "Meio Dia (12h-17h)",
        "tarde_noite": "Tarde-Noite (17h-24h)",
        "dia_inteiro": "Dia Inteiro (6h-24h)",
    }
    heat_records = []
    for period in ["manha", "meio_dia", "tarde_noite", "dia_inteiro"]:
        sub = waits_df if period == "dia_inteiro" else waits_df[waits_df["period"] == period]

        summary = wait_summary(pd.to_numeric(sub["wait_min"], errors="coerce"))
        cov10, lost15 = none_if_nan(summary["cov10"]), none_if_nan(summary["lost"])
        med_wait, mean_wait = none_if_nan(summary["median"]), none_if_nan(summary["mean"])

        heat_records.extend(
            [
                {"period": period_labels[period], "metric": "Cobertura <= 10 (%)", "value": cov10},
                {"period": period_labels[period], "metric": "Perda > 15 minutos (%)", "value": lost15},
                {"period": period_labels[period], "metric": "Espera Mediana (min)", "value": med_wait},
                {"period": period_labels[period], "metric": "Espera Média (min)", "value": mean_wait},
            ]
        )

    heat_df = pd.DataFrame(heat_records)
    return heat_df.pivot(index="metric", columns="period", values="value")


def _heat_trace(pivot: pd.DataFrame, visible: bool) -> object:
    """Mapa de calor da equidade por faixa do dia (uma variante de horário)."""
    return go.Heatmap(
        z=pivot.to_numpy(),
        x=list(pivot.columns),
        y=list(pivot.index),
        colorscale="YlOrRd",
        texttemplate="%{z}",
        colorbar={"title": "Valor"},
        visible=visible,
    )


_MAX_TIME_TICKS = 24


def _build_direction_figures(
    schedule_df: pd.DataFrame,
    variants: list[tuple[str, str, pd.DataFrame | None, str | None]],
    wait_title: str,
    equity_title: str,
    wait_trigger_label: str = "Hora de chegada do metro",
    wait_target_label: str = "Próximo autocarro",
    wait_target_line_label: str = "Linha",
) -> tuple[object, object, dict | None, pd.DataFrame]:
    """Constrói as 2 figuras (espera, equidade) para UM sentido de transbordo, com o horário
    "atual" sempre visível mais uma trace extra (visible=False) por cada variante de `variants` -
    ex.: "otimizado" (ver `config.LINE_54_OPTIMIZED_PHASE_SHIFT_MIN`) e "melhorado" (ver
    `config.LINE_54_MELHORADO_PHASE_SHIFT_MIN`) - selecionável por um botão Atual/Otimizado/
    Melhorado. Partilhado pelo sentido metro->bus e bus->metro (ver
    `build_reverse_stop_vs_metro_table`) - só mudam `schedule_df`/`variants` e os rótulos.

    Cada item de `variants` é `(key, label, schedule_df_variante, descricao)`; entradas com
    `schedule_df_variante=None` são ignoradas - permite ao chamador passar sempre a mesma lista
    de variantes possíveis e desligar uma condicionalmente sem a filtrar primeiro. Devolve também
    `waits_df` (atual), útil para o chamador gravar em CSV.

    As 2 figuras usam SEMPRE a mesma escala (eixo Y da espera, cor da equidade) nas variantes
    atual/otimizado/melhorado - sem isto o autorange do Plotly recalcula a escala consoante a
    variante visível e mascara a melhoria real (o eixo encolhe junto com os valores e as barras
    parecem na mesma). O gráfico de espera usa ainda um eixo X partilhado (união cronológica de
    todos os horários-gatilho de todas as variantes), necessário porque "melhorado" tem o dobro
    das chegadas no sentido inverso - um índice posicional próprio a cada variante desalinhava ou
    transbordava os rótulos do eixo."""
    active_variants = [(key, label, df, desc) for key, label, df, desc in variants if df is not None]

    waits_df = build_waits_table(schedule_df)
    waits_df_by_key = {"atual": waits_df}
    for key, _label, var_df, _desc in active_variants:
        waits_df_by_key[key] = build_waits_table(var_df)

    all_times: set[str] = set()
    for wdf in waits_df_by_key.values():
        all_times.update(str(v) for v in wdf["metro_time"].tolist() if str(v).strip())
    x_categories = sorted(all_times, key=hhmmss_to_seconds)

    # 1) Wait-time bar plot with point overlays for special cases
    waits_traces_current, _ = _wait_chart_traces(
        waits_df, visible=True, x_categories=x_categories, trigger_label=wait_trigger_label,
        target_label=wait_target_label, target_line_label=wait_target_line_label,
    )
    fig_wait = go.Figure(data=waits_traces_current)
    waits_indices: dict[str, list[int]] = {"atual": list(range(len(waits_traces_current)))}

    # 2) Period equity heatmap (cobertura <=10, perdas >15, espera média)
    heat_pivots = [_equity_heat_pivot(waits_df)]
    fig_heat = go.Figure(data=[_heat_trace(heat_pivots[0], visible=True)])
    equity_indices: dict[str, list[int]] = {"atual": [0]}

    cur_summary = _wait_summary(waits_df)
    labels_by_mode = {"atual": "Atual"}
    notes_by_mode: dict[str, str] = {}

    for key, label, var_df, desc in active_variants:
        labels_by_mode[key] = label
        waits_df_var = waits_df_by_key[key]

        waits_traces_var, _ = _wait_chart_traces(
            waits_df_var, visible=False, x_categories=x_categories, trigger_label=wait_trigger_label,
            target_label=wait_target_label, target_line_label=wait_target_line_label,
        )
        start = len(fig_wait.data)
        for trace in waits_traces_var:
            fig_wait.add_trace(trace)
        waits_indices[key] = list(range(start, start + len(waits_traces_var)))

        heat_pivot_var = _equity_heat_pivot(waits_df_var)
        heat_pivots.append(heat_pivot_var)
        start = len(fig_heat.data)
        fig_heat.add_trace(_heat_trace(heat_pivot_var, visible=False))
        equity_indices[key] = [start]

        var_summary = _wait_summary(waits_df_var)
        regresses = var_summary["median"] > cur_summary["median"]
        caveat = (
            " Este sentido/paragem piora ligeiramente face ao atual em troca de ganhos maiores "
            "nos outros sentidos/paragens, que esta visualização não mostra sozinha - o desvio "
            "foi escolhido a olhar para os 4 sentidos possíveis ao mesmo tempo (metro->bus e "
            "bus->metro, em Portela e em Portagem), não só para este."
            if regresses
            else ""
        )
        notes_by_mode[key] = (
            f"{label} ({desc}): espera mediana {cur_summary['median']:.1f} -> "
            f"{var_summary['median']:.1f} min, cobertura <=10min {cur_summary['coverage10']:.1f}% -> "
            f"{var_summary['coverage10']:.1f}%.{caveat}"
        )

    # Escala partilhada entre atual/otimizado/melhorado (ver docstring) - aplicada só agora que
    # todas as traces de cada figura já existem. Mutação feita sobre `fig_heat.data` (não sobre
    # os objetos `go.Heatmap` originais) porque `Figure.add_trace` guarda cópias internas - mutar
    # o objeto que foi passado para `add_trace` não afeta o que fica na figura.
    wait_maxes = [
        float(pd.to_numeric(wdf["wait_min"], errors="coerce").max())
        for wdf in waits_df_by_key.values()
        if pd.to_numeric(wdf["wait_min"], errors="coerce").notna().any()
    ]
    wait_y_max = (max(wait_maxes) * 1.05) if wait_maxes else 1.0

    equity_z_values = [hp.to_numpy(dtype=float) for hp in heat_pivots]
    equity_z_max = max((float(np.nanmax(z)) for z in equity_z_values if z.size), default=1.0)
    for tr in fig_heat.data:
        tr.zmin = 0
        tr.zmax = equity_z_max

    # Uma etiqueta HH:MM por barra ficava ilegível (40+ horas sobrepostas): no máximo
    # _MAX_TIME_TICKS etiquetas, espaçadas por igual; o hover continua a dar a hora exata.
    tick_step = max(1, -(-len(x_categories) // _MAX_TIME_TICKS))
    tick_positions = list(range(0, len(x_categories), tick_step))
    fig_wait.update_layout(
        title=wait_title,
        plot_bgcolor="white",
        xaxis={
            "title": wait_trigger_label,
            "tickmode": "array",
            "tickvals": tick_positions,
            "ticktext": [x_categories[i][:5] for i in tick_positions],
            "showgrid": False,
            "tickangle": -45,
        },
        yaxis={"title": "Espera (min)", "showgrid": True, "gridcolor": "#d9d9d9", "range": [0, wait_y_max]},
        legend_title_text="",
    )
    fig_heat.update_layout(
        title=equity_title,
        xaxis_title="Período",
        yaxis_title="Métrica",
        plot_bgcolor="white",
    )

    variants_payload = None
    if active_variants:
        variants_payload = {
            "modes": ["atual"] + [key for key, _, _, _ in active_variants],
            "labels": labels_by_mode,
            "notes": notes_by_mode,
            "waits": waits_indices,
            "equity": equity_indices,
        }

    return fig_wait, fig_heat, variants_payload, waits_df


def create_combined_integration_dashboard(
    output_path: Path | str,
    waits_fig: object,
    equity_fig: object,
    variants: dict | None = None,
    reverse: dict | None = None,
    informative: list[dict] | None = None,
) -> str:
    """Create a single HTML page with waits and equity in one document.

    `variants` (opcional) descreve as variantes de horário ("otimizado", "melhorado", ...) já
    embutidas nas figuras (como traces extra com `visible=False`) - ver o payload devolvido por
    `_build_direction_figures` (chaves `modes`, `labels`, `notes`, `waits`, `equity`). Sem isto, o
    grupo de botões Atual/Otimizado/Melhorado não é mostrado.

    `reverse` (opcional) descreve o sentido inverso (bus->metro, ver
    `build_reverse_stop_vs_metro_table`) a mostrar como 2 painéis extra na mesma página - deve
    ter as chaves `waits_fig`/`equity_fig` e opcionalmente `variants` (mesmo formato do parâmetro
    acima). Sem isto, a página só mostra o sentido metro->bus.

    `informative` (opcional): sentidos bus->metro extra, só informativos - lista de dicts com
    as chaves de `reverse` mais `heading` e `note` (texto, inserido com textContent).
    """
    if pio is None:
        raise ImportError("plotly.io nao esta disponivel para gerar visualizacoes")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    import json

    def _variants_json(payload: dict | None) -> str:
        # json.dumps produces valid, fully-escaped JS (quotes, backslashes, newlines...); only
        # "</" still needs manual escaping so an embedded note can never prematurely close the
        # surrounding <script> tag if it ever contained that substring.
        if not payload:
            return "null"
        return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    page = read_template("integration_dashboard.html")
    page = page.replace("__WAITS_JSON__", pio.to_json(waits_fig))
    page = page.replace("__EQUITY_JSON__", pio.to_json(equity_fig))
    page = page.replace("__VARIANTS_JSON__", _variants_json(variants))

    page = page.replace("__HAS_REVERSE__", "true" if reverse else "false")
    if reverse:
        page = page.replace("__WAITS_REV_JSON__", pio.to_json(reverse["waits_fig"]))
        page = page.replace("__EQUITY_REV_JSON__", pio.to_json(reverse["equity_fig"]))
        page = page.replace("__VARIANTS_REV_JSON__", _variants_json(reverse.get("variants")))
    else:
        page = page.replace("__WAITS_REV_JSON__", "null")
        page = page.replace("__EQUITY_REV_JSON__", "null")
        page = page.replace("__VARIANTS_REV_JSON__", "null")

    info_items = [
        {
            "heading": str(item.get("heading", "")),
            "note": str(item.get("note", "")),
            "waits": json.loads(pio.to_json(item["waits_fig"])),
            "equity": json.loads(pio.to_json(item["equity_fig"])),
            "variants": item.get("variants"),
        }
        for item in (informative or [])
    ]
    page = page.replace(
        "__INFORMATIVE_JSON__", json.dumps(info_items, ensure_ascii=False).replace("</", "<\\/")
    )

    output_path.write_text(page, encoding="utf-8")
    return str(output_path)


@dataclass(frozen=True)
class _Node:
    """Um nó de integração pedido (refs de config.INTEGRATION_SITES), o cenário e os desvios de fase."""

    metro_stop_ref: str
    bus_stop_ref: str
    line_number: str | int | list[str | int] | tuple[str | int, ...]
    day_str: str | None
    metro_origin_ref: str
    bus_origin_ref: str | dict
    scenario: Scenario
    shift_line: str
    optimized_shift: float | None
    melhorado_shift: float | None

    @property
    def file_base(self) -> str:
        """`line_<linha>_bus_<paragem>_metro_<paragem>` - o nome das tabelas em outputs/integration/."""
        return f"line_{safe_slug(self.line_number)}_bus_{safe_slug(self.bus_stop_ref)}_metro_{safe_slug(self.metro_stop_ref)}"


def _output_root(metro_stop_ref: str, output_subdir: str | None, sc: Scenario) -> Path:
    """Pasta da página: `<output_subdir><sufixo do cenário>`, ou portagem/portela pelo nome do nó."""
    base = PROJECT_ROOT / OUTPUTS_INTEGRATION_DIR
    if output_subdir:
        return base / f"{output_subdir}{sc.output_suffix}"
    stop_ref_norm = str(metro_stop_ref).strip().lower()
    if "portagem" in stop_ref_norm:
        return base / "portagem"
    if "portela" in stop_ref_norm:
        return base / "portela"
    return base


def _variant_descriptions(
    line: str, n_trips: int, optimized_shift: float | None, melhorado_shift: float | None
) -> tuple[str | None, str | None]:
    """Textos das propostas "otimizado" e "melhorado" (None = proposta desligada)."""
    optimized = (
        f"linha {line}, desvio de {optimized_shift:+.0f} min face ao horário atual, "
        f"mesmas {n_trips} viagens/dia e mesmo ciclo de 40 min - sem autocarros ou motoristas "
        f"extra; horário noturno fora de âmbito por agora"
        if optimized_shift is not None
        else None
    )
    melhorado = (
        f"linha {line} com 2 autocarros no mesmo ciclo de 40 min (desfasados 20 min "
        f"- frequência 40->20 min), desvio de {melhorado_shift:+.0f} min, "
        f"{n_trips} -> {2 * n_trips} viagens/dia - implica +1 autocarro/motorista face ao atual; "
        f"horário noturno fora de âmbito por agora"
        if melhorado_shift is not None
        else None
    )
    return optimized, melhorado


def _reverse_direction(
    node: _Node, towards_ref, csv_name: str | None, title_suffix: str, atual_dir: Path, n_trips: int, sample_date: str
) -> tuple[dict, pd.DataFrame, pd.DataFrame | None]:
    """Sentido bus->metro (tabela, propostas e figuras) para um sentido do metro. Os desvios
    aplicam-se sempre que pedidos (no sentido direto, só se a linha do desvio passar no nó)."""
    schedule_df_rev = build_reverse_stop_vs_metro_table(
        bus_stop_ref=node.bus_stop_ref,
        metro_stop_ref=node.metro_stop_ref,
        line_number=node.line_number,
        metro_towards_ref=towards_ref,
        day_str=node.day_str,
        bus_origin_ref=node.bus_origin_ref,
        output_csv_name=csv_name,
        output_dir=atual_dir,
        scenario=node.scenario,
    )
    schedule_df_rev_opt = (
        shift_reverse_schedule_bus_arrivals(schedule_df_rev, node.optimized_shift)
        if node.optimized_shift is not None
        else None
    )
    schedule_df_rev_melhorado = (
        double_and_shift_reverse_schedule_bus_arrivals(schedule_df_rev, node.melhorado_shift)
        if node.melhorado_shift is not None
        else None
    )
    optimization_desc, melhorado_desc = _variant_descriptions(
        node.shift_line, n_trips or len(schedule_df_rev), node.optimized_shift, node.melhorado_shift
    )
    fig_wait, fig_heat, variants_payload, waits_df = _build_direction_figures(
        schedule_df_rev,
        [
            ("otimizado", "Otimizado", schedule_df_rev_opt, optimization_desc),
            ("melhorado", "Melhorado", schedule_df_rev_melhorado, melhorado_desc),
        ],
        wait_title=f"Espera até à Próxima Partida de Metro{title_suffix} ({sample_date})",
        equity_title=f"Equidade Temporal de Ligações - sentido inverso{title_suffix} ({sample_date})",
        wait_trigger_label="Hora de chegada do autocarro",
        wait_target_label="Próxima partida de metro",
        wait_target_line_label="Sentido",
    )
    payload = {"waits_fig": fig_wait, "equity_fig": fig_heat, "variants": variants_payload}
    return payload, waits_df, schedule_df_rev_melhorado


def _informative_directions(
    node: _Node, senses: list[dict], atual_dir: Path, n_trips: int, sample_date: str
) -> tuple[list[dict], dict[str, pd.DataFrame]]:
    """Sentidos informativos (fora da busca de fase), com CSV próprio para não pisarem o do
    sentido principal (o nome por omissão de build_reverse_stop_vs_metro_table não tem o sentido)."""
    payloads: list[dict] = []
    waits: dict[str, pd.DataFrame] = {}
    for sense in senses:
        payload, waits_info, _ = _reverse_direction(
            node, sense["towards_refs"], f"reverse_{sense['key']}_{node.file_base}.csv", f" - {sense['key']}",
            atual_dir, n_trips, sample_date,
        )
        payload["heading"] = f"Sentido inverso: autocarro -> {sense['label']} (informativo)"
        payload["note"] = (
            "Indicador informativo: conta a primeira partida de metro em qualquer dos ramos ("
            + " / ".join(sense["towards_refs"])
            + "). Fica fora da busca do desvio de fase da 54: os desvios Otimizado/Melhorado "
            "foram escolhidos para os outros sentidos."
        )
        payloads.append(payload)
        waits[sense["key"]] = waits_info
    return payloads, waits


def _write_wait_tables(
    node: _Node,
    out_root: Path,
    prefix: str,
    waits_df: pd.DataFrame,
    schedule_df_opt: pd.DataFrame | None,
    schedule_df_melhorado: pd.DataFrame | None,
    waits_df_rev: pd.DataFrame | None,
    schedule_df_rev_melhorado: pd.DataFrame | None,
    informative_waits: dict[str, pd.DataFrame],
) -> Path:
    """Tabelas de esperas da página: atual/ (direto, inverso, informativos), otimizado/ e melhorado/
    (horário e esperas). Devolve o caminho do CSV de esperas do sentido direto."""
    atual_dir = out_root / "atual"
    waits_csv_path = atual_dir / f"{prefix}_wt.csv"
    waits_df.to_csv(waits_csv_path, index=False)
    if schedule_df_opt is not None:
        otimizado_dir = out_root / "otimizado"
        otimizado_dir.mkdir(parents=True, exist_ok=True)
        (otimizado_dir / f"{prefix}_wt_otimizado.csv").write_text(
            build_waits_table(schedule_df_opt).to_csv(index=False), encoding="utf-8"
        )
    if waits_df_rev is not None:
        waits_df_rev.to_csv(atual_dir / f"{prefix}_wt_reverso.csv", index=False)
    for key, waits_info in informative_waits.items():
        waits_info.to_csv(atual_dir / f"{prefix}_wt_reverso_{key}.csv", index=False)

    melhorado_dir = out_root / "melhorado"
    if schedule_df_melhorado is not None:
        melhorado_dir.mkdir(parents=True, exist_ok=True)
        schedule_df_melhorado.to_csv(melhorado_dir / f"{node.file_base}_melhorado.csv", index=False)
        (melhorado_dir / f"{prefix}_wt_melhorado.csv").write_text(
            build_waits_table(schedule_df_melhorado).to_csv(index=False), encoding="utf-8"
        )
    if schedule_df_rev_melhorado is not None:
        melhorado_dir.mkdir(parents=True, exist_ok=True)
        schedule_df_rev_melhorado.to_csv(melhorado_dir / f"reverse_{node.file_base}_melhorado.csv", index=False)
        (melhorado_dir / f"{prefix}_wt_reverso_melhorado.csv").write_text(
            build_waits_table(schedule_df_rev_melhorado).to_csv(index=False), encoding="utf-8"
        )
    return waits_csv_path


def generate_connection_visualizations(
    metro_stop_ref: str,
    bus_stop_ref: str,
    line_number: str | int | list[str | int] | tuple[str | int, ...],
    day_str: str | None = None,
    metro_origin_ref: str = "Portagem",
    bus_origin_ref: str | dict = "Portagem",
    output_prefix: str | None = None,
    output_subdir: str | None = None,
    fixed_html_name: str | None = None,
    phase_shift_min: float | None = None,
    phase_shift_line: str = "54",
    melhorado_phase_shift_min: float | None = None,
    reverse_metro_towards_ref: str | None = None,
    informative_reverse_senses: tuple[dict, ...] | list[dict] | None = None,
    scenario: str | Scenario | None = None,
) -> dict[str, str]:
    """
    Gera visualizacoes de coordenacao metro -> autocarro e grava HTML em outputs/integration.

    `scenario` (config.SCENARIOS; None = o cenário por omissão) escolhe os feeds e o dia de
    referência; um cenário com sufixo de saídas grava na subpasta `<output_subdir><sufixo>` para
    não pisar o cenário por omissão.

    `phase_shift_min` (opcional): se indicado, gera também uma proposta de horário otimizado -
    desloca só os horários de `phase_shift_line` por `phase_shift_min` minutos (mesmo número de
    viagens, mesmo ciclo) e embute um botão "Atual/Otimizado/Melhorado" em cada visualização.
    Ver `config.LINE_54_OPTIMIZED_PHASE_SHIFT_MIN` para o valor e o raciocínio por trás dele.

    `melhorado_phase_shift_min` (opcional): se indicado, gera também uma proposta "melhorado" -
    simula um 2º autocarro no ciclo de `phase_shift_line` (dobra a frequência de 40 para 20 min -
    implica +1 autocarro/motorista, ao contrário da proposta "otimizado") e desloca o conjunto
    por este valor. Ver `config.LINE_54_MELHORADO_PHASE_SHIFT_MIN`.

    `reverse_metro_towards_ref` (opcional): paragem de metro que define o sentido da partida
    apanhada no nó (ver `build_reverse_stop_vs_metro_table`); se indicada, gera TAMBÉM o sentido
    inverso (bus->metro) como 3 painéis extra na mesma página, cada um com o seu próprio botão
    Atual/Otimizado/Melhorado. Sem isto, só sai o sentido metro->bus.

    `informative_reverse_senses` (opcional, `INTEGRATION_SITES[*]["informative_reverse_senses"]`):
    sentidos bus->metro extra, só informativos (ex. Portagem -> norte na fase 2). Os que se
    aplicam ao cenário (`overlap.transit.informative_reverse_senses`) saem como mais 2 painéis
    cada, com os mesmos desvios de fase (que NÃO foram otimizados para eles).

    Retorna um dicionario com os caminhos dos ficheiros gerados.
    """
    if px is None or go is None or pio is None:
        raise ImportError("plotly nao esta disponivel para gerar visualizacoes")

    sc = get_scenario(scenario)
    node = _Node(metro_stop_ref, bus_stop_ref, line_number, day_str, metro_origin_ref, bus_origin_ref, sc,
                 phase_shift_line, phase_shift_min, melhorado_phase_shift_min)
    out_root = _output_root(metro_stop_ref, output_subdir, sc)
    out_root.mkdir(parents=True, exist_ok=True)
    # CSVs separados por subpasta: atual/, otimizado/ e melhorado/ (estas só se houver a proposta).
    atual_dir = out_root / "atual"
    atual_dir.mkdir(parents=True, exist_ok=True)

    table_kwargs = dict(metro_stop_ref=metro_stop_ref, bus_stop_ref=bus_stop_ref, line_number=line_number,
                        day_str=day_str, metro_origin_ref=metro_origin_ref, bus_origin_ref=bus_origin_ref,
                        output_dir=atual_dir, scenario=sc)
    schedule_df = build_line_stop_vs_metro_table(**table_kwargs)
    metrics_df = build_metro_bus_connection_metrics(**table_kwargs)

    # Data mostrada = dia de referência do cenário (o mesmo das tabelas acima).
    sample_date = resolve_reference_day(scenario=sc).strftime("%Y-%m-%d")
    line_display = _line_display(line_number)
    prefix = output_prefix or f"l{safe_slug(line_display)}"

    line_col = "bus_line_passage" if "bus_line_passage" in schedule_df.columns else "bus_line"
    bus_line_col = schedule_df[line_col].astype(str).str.strip()
    bus_lines_unique = list(dict.fromkeys(v for v in bus_line_col.tolist() if v)) or [line_display]
    n_trips = int((bus_line_col == phase_shift_line).sum())

    # Sentido direto: as propostas só se aplicam se a linha do desvio passar neste nó.
    line_here = phase_shift_line in bus_lines_unique
    optimized_shift = phase_shift_min if line_here else None
    melhorado_shift = melhorado_phase_shift_min if line_here else None
    schedule_df_opt = (
        shift_schedule_bus_times(schedule_df, phase_shift_line, optimized_shift) if optimized_shift is not None else None
    )
    schedule_df_melhorado = (
        double_and_shift_schedule_bus_times(schedule_df, phase_shift_line, melhorado_shift)
        if melhorado_shift is not None
        else None
    )
    optimization_desc, melhorado_desc = _variant_descriptions(phase_shift_line, n_trips, optimized_shift, melhorado_shift)
    fig_wait, fig_heat, variants_payload, waits_df = _build_direction_figures(
        schedule_df,
        [
            ("otimizado", "Otimizado", schedule_df_opt, optimization_desc),
            ("melhorado", "Melhorado", schedule_df_melhorado, melhorado_desc),
        ],
        wait_title=f"Espera até ao Próximo Autocarro ({sample_date})",
        equity_title=f"Equidade Temporal de Ligações ({sample_date})",
        wait_trigger_label="Hora de chegada do metro",
        wait_target_label="Próximo autocarro",
        wait_target_line_label="Linha",
    )

    reverse_payload = None
    waits_df_rev: pd.DataFrame | None = None
    schedule_df_rev_melhorado: pd.DataFrame | None = None
    if reverse_metro_towards_ref is not None:
        reverse_payload, waits_df_rev, schedule_df_rev_melhorado = _reverse_direction(
            node, reverse_metro_towards_ref, None, "", atual_dir, n_trips, sample_date
        )
    senses = applicable_informative_senses({"informative_reverse_senses": informative_reverse_senses or ()}, sc)
    informative_payloads, informative_waits = _informative_directions(node, senses, atual_dir, n_trips, sample_date)

    waits_csv_path = _write_wait_tables(
        node, out_root, prefix, waits_df, schedule_df_opt, schedule_df_melhorado,
        waits_df_rev, schedule_df_rev_melhorado, informative_waits,
    )

    combined_path = out_root / (fixed_html_name or f"{prefix}_all.html")
    create_combined_integration_dashboard(
        output_path=combined_path,
        waits_fig=fig_wait,
        equity_fig=fig_heat,
        variants=variants_payload,
        reverse=reverse_payload,
        informative=informative_payloads,
    )

    metrics_csv_name = f"line_{safe_slug(line_number)}_connection_metrics_{safe_slug(bus_stop_ref)}_vs_{safe_slug(metro_stop_ref)}.csv"
    return {
        "output_dir": str(out_root),
        "schedule_csv": str(atual_dir / f"{node.file_base}.csv"),
        "metrics_csv": str(atual_dir / metrics_csv_name),
        "combined_html": str(combined_path),
        "waits_csv": str(waits_csv_path),
        "metrics_rows": str(len(metrics_df)),
    }
