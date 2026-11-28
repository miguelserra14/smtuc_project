"""Página das zonas que mais precisam de transporte num cenário (N4.0, secção 4 "onde investir").

Mesma casca das páginas de comparação (templates/scenario_comparison.html). Tudo o que vem dos
dados é escapado; as notas de método são texto fixo do projeto.
"""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from .io import _read_template
from .scenario_comparison import _fmt_delta, _fmt_number, _trend


def _delta_cell(before: float | None, after: float | None, better: str) -> str:
    trend = _trend(before, after, better, 0)
    cls = f' class="trend-{trend}"' if trend else ""
    return f"<td{cls}>{_fmt_delta(before, after, 0, '')}</td>"


def _num(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def create_underserved_html(
    output_path: Path | str,
    ranking: pd.DataFrame,
    summary_before: dict[str, float],
    summary_after: dict[str, float],
    label_before: str,
    label_after: str,
    day_label: str,
    catchment_m: float,
    csv_path: Path | str | None = None,
) -> str:
    """`ranking` = population.underserved_ranking.underserved_ranking; `summary_*` =
    coverage_summary de cada cenário. Com `csv_path`, grava o ranking nesse CSV."""
    lb, la = html.escape(label_before), html.escape(label_after)
    radius = _fmt_number(catchment_m)

    def total_row(name: str, key: str) -> str:
        b, a = summary_before[key], summary_after[key]
        return (f"<tr><th scope=\"row\">{html.escape(name)}</th><td>{_fmt_number(b)}</td><td>{_fmt_number(a)}</td>"
                f"{_delta_cell(b, a, 'lower')}</tr>")

    totals = (total_row("População sem oferta", "populacao_sem_oferta")
              + total_row("Zonas sem oferta", "zonas_sem_oferta"))
    rows = "".join(
        "<tr>"
        f"<th scope=\"row\">{html.escape(str(r.perto_de))}<br><span>{html.escape(str(r.zona))} · {_fmt_number(r.distancia_m)} m</span></th>"
        f"<td>{_fmt_number(r.populacao)}</td>"
        f"<td>{_fmt_number(_num(r.partidas_antes))}</td>"
        f"<td>{_fmt_number(_num(r.partidas_depois))}</td>"
        f"{_delta_cell(_num(r.partidas_antes), _num(r.partidas_depois), 'higher')}"
        f"<td>{_fmt_number(_num(r.indice_depois))}</td>"
        "</tr>"
        for r in ranking.itertuples(index=False)
    )
    body = f"""
<section>
  <h2>Cobertura: {lb} → {la}</h2>
  <table>
    <thead><tr><th scope="col">Dia útil ({html.escape(day_label)})</th><th scope="col">{lb}</th><th scope="col">{la}</th><th scope="col">Diferença</th></tr></thead>
    <tbody>{totals}</tbody>
  </table>
  <p class="note">Uma zona (subsecção estatística dos Censos 2021) fica sem oferta quando não tem nenhuma partida de autocarro ou de metro a ≤ {radius} m no dia útil de referência.</p>
</section>
<section>
  <h2>As {len(ranking)} zonas que mais precisam em {la}</h2>
  <table>
    <thead><tr><th scope="col">Zona (paragem mais próxima)</th><th scope="col">População</th><th scope="col">Partidas a ≤ {radius} m<br><span>{lb}</span></th><th scope="col">Partidas a ≤ {radius} m<br><span>{la}</span></th><th scope="col">Diferença</th><th scope="col">Índice de subserviço<br><span>{la}</span></th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <p class="note">Índice de subserviço = população ÷ (partidas a ≤ {radius} m + 1): numa zona sem oferta é a própria população. Cada zona é identificada pela paragem SMTUC mais próxima do seu centro (código da subsecção e distância por baixo); a paragem mais próxima pode ficar fora dos {radius} m.</p>
</section>
<p class="note sources">Dados: Censos 2021 (INE, BGRI); SMTUC / Município de Coimbra; Metro Mondego (AGIT).</p>
"""
    if csv_path is not None:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        ranking.to_csv(csv_path, index=False)
    page = _read_template("scenario_comparison.html")
    page = page.replace("__TITLE__", html.escape(f"Onde falta transporte: {label_after}")).replace("__BODY__", body)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(page, encoding="utf-8")
    return str(output_path)
