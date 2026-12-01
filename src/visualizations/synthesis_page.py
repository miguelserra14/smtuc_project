"""Síntese da escada de cenários (revisão N5, slide antes das conclusões): uma linha por degrau
(config.SYNTHESIS_PAIRS, do contributo da 54 às propostas) e os mesmos indicadores em todas.

Não recalcula nada: lê o CSV de cada página de comparação (`outputs/comparacao/<a>_vs_<b>.csv`,
escrito por `scenario_comparison.write_comparison_csv` a partir dos snapshots de
`scripts/snapshot_metrics.py`), por isso os números são exatamente os que o público viu nas
secções. Formato, diferença e cor com as mesmas funções das páginas de comparação (diferença dos
valores arredondados). A natureza de cada degrau (contrafactual, planeado, hipotético) vem de
`presentation_content.SCENARIO_LADDER`, como nos selos dos slides.
"""

from __future__ import annotations

import csv
import html
from dataclasses import dataclass
from pathlib import Path

from gtfs_processing.scenarios import get_scenario

from .io import read_template
from .presentation_content import SCENARIO_LADDER
from .formatting import fmt_delta, fmt_number, to_number, trend_label
from .scenario_comparison import WAIT_SENSES

NATURE_BADGES = {"contrafactual": "contrafactual", "planeado": "cenário planeado", "hipotetico": "proposta hipotética"}


@dataclass(frozen=True)
class SynthesisColumn:
    label: str
    tabela: str  # coluna "tabela" do CSV da comparação
    indicador: str  # coluna "indicador"
    variante: str = ""  # coluna "variante" ("atual" nas esperas da 54)
    decimals: int = 0
    unit: str = ""
    better: str = "lower"  # sentido em que a mudança é melhoria


def synthesis_columns() -> tuple[SynthesisColumn, ...]:
    """Os indicadores da síntese: a redundância (a tese das secções 1 a 4), os tempos a partir da
    Portela e dos Hospitais, a população sem paragem e a espera da 54 na Portagem. Nomes dos nós e
    parâmetros vêm do config, como nas páginas de comparação."""
    from config import CATCHMENT_M, HOSPITAL_ISOCHRONE_ORIGIN, INTEGRATION_SITES

    portela = next(str(site["name"]) for site in INTEGRATION_SITES if "portela" in str(site["name"]).lower())
    huc = str(HOSPITAL_ISOCHRONE_ORIGIN[0])
    portagem_wait = WAIT_SENSES[0]  # "Portagem metro→bus"
    return (
        SynthesisColumn("Autocarros·hora a par do metro, dia útil", "indicadores", "redundancia/total/horas_metro"),
        SynthesisColumn(f"Tempo médio a partir da estação {portela}", "indicadores",
                        f"isocrona_nos/{portela} | total/tempo_medio_ponderado_min", decimals=1, unit="min"),
        SynthesisColumn(f"Tempo médio a partir dos {huc}", "indicadores",
                        f"isocrona_huc/{huc} | total/tempo_medio_ponderado_min", decimals=1, unit="min"),
        SynthesisColumn(f"População sem paragem a ≤ {fmt_number(CATCHMENT_M)} m", "indicadores",
                        "populacao/sem_oferta/populacao"),
        SynthesisColumn(f"Espera mediana, {portagem_wait.replace('bus', 'autocarro')} (54)", "esperas_54_mediana_min",
                        portagem_wait.replace("bus", "autocarro"), variante="atual", decimals=1, unit="min"),
    )


def _ladder_step(scenario: str) -> dict:
    for step in SCENARIO_LADDER:
        if scenario in step.get("scenarios", ()):
            return step
    raise ValueError(f"cenário {scenario!r} não está em nenhum degrau de SCENARIO_LADDER (chave 'scenarios')")


def read_comparison_csv(path: Path | str) -> dict[tuple[str, str, str], tuple[str, str]]:
    """{(tabela, indicador, variante): (antes, depois)} de um CSV de `write_comparison_csv`."""
    with Path(path).open(encoding="utf-8", newline="") as fh:
        return {(r["tabela"], r["indicador"], r["variante"]): (r["antes"], r["depois"]) for r in csv.DictReader(fh)}


def synthesis_rows(pairs, comparison_dir: Path | str) -> list[dict]:
    """Uma linha por par: degraus, nomes, naturezas e, por indicador, antes/depois/diferença/cor.
    Um par sem CSV levanta (a secção do regenerate regista a falha); um indicador sem valor num dos
    lados sai "–", nunca um número inventado."""
    columns = synthesis_columns()
    rows = []
    for before, after in pairs:
        path = Path(comparison_dir) / f"{before}_vs_{after}.csv"
        if not path.exists():
            raise FileNotFoundError(f"síntese: falta {path} (corre primeiro a comparação de cenários)")
        values = read_comparison_csv(path)
        steps = [_ladder_step(before), _ladder_step(after)]
        cells = []
        for col in columns:
            raw_b, raw_a = values.get((col.tabela, col.indicador, col.variante), ("", ""))
            b, a = to_number(raw_b or None), to_number(raw_a or None)
            cells.append({
                "before": fmt_number(b, col.decimals, col.unit),
                "after": fmt_number(a, col.decimals, col.unit),
                "delta": fmt_delta(b, a, col.decimals, col.unit),
                "trend": trend_label(b, a, col.better, col.decimals),
            })
        rows.append({
            "pair": (before, after),
            "tags": f"{steps[0]['tag']} → {steps[1]['tag']}",
            "names": f"{get_scenario(before).display_name} → {get_scenario(after).display_name}",
            "natures": list(dict.fromkeys(s["nature"] for s in steps if s["nature"] in NATURE_BADGES)),
            "cells": cells,
        })
    return rows


def _render_body(rows: list[dict]) -> str:
    columns = synthesis_columns()
    head = "".join(f'<th scope="col">{html.escape(c.label)}</th>' for c in columns)
    body = []
    for r in rows:
        badges = "".join(f' <span class="badge nature-{html.escape(n)}">{html.escape(NATURE_BADGES[n])}</span>' for n in r["natures"])
        cells = "".join(
            "<td{cls}>{before} → {after}<br><span class=\"delta\">{delta}</span></td>".format(
                cls=f' class="trend-{c["trend"]}"' if c["trend"] else "",
                before=html.escape(c["before"]), after=html.escape(c["after"]), delta=html.escape(c["delta"]),
            )
            for c in r["cells"]
        )
        body.append(
            f'<tr><th scope="row"><strong>{html.escape(r["tags"])}</strong>{badges}<br>'
            f'<span class="name">{html.escape(r["names"])}</span></th>{cells}</tr>'
        )
    return f"""
<section>
  <h2>O que mudou em cada degrau da escada</h2>
  <table class="synthesis">
    <thead><tr><th scope="col">Degrau</th>{head}</tr></thead>
    <tbody>{''.join(body)}</tbody>
  </table>
  <p class="note">Antes → depois e, por baixo, a diferença: <span class="trend-melhor">melhor</span>, <span class="trend-pior">pior</span>.
  Cada linha é a página de comparação desse par (mesmos números). Tempos de viagem: média ponderada pelos residentes;
  esperas da 54: mediana das ligações do dia.</p>
</section>
"""


def create_synthesis_html(output_path: Path | str, pairs, comparison_dir: Path | str, title: str = "Síntese da escada de cenários") -> str:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    page = read_template("scenario_comparison.html")
    page = page.replace("__TITLE__", html.escape(title))
    page = page.replace("__BODY__", _render_body(synthesis_rows(pairs, comparison_dir)))
    output_path.write_text(page, encoding="utf-8")
    return str(output_path)
