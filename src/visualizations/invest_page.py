"""Página "onde investir" (N4.2, secção 4): os locais onde chega menos gente na fase 3, as linhas que
lá passam e as que ficam com horas nos corredores da Linha do Hospital.

Mesma casca das páginas de comparação (templates/scenario_comparison.html). Tudo o que vem dos
dados é escapado; as notas de método são texto fixo do projeto.
"""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from .io import _read_template
from .scenario_comparison import _fmt_delta, _fmt_number, _trend


def _num(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def short_name(name: str) -> str:
    """Nome curto de um local (cada parte até ao primeiro parêntese), para cabeçalhos."""
    return " / ".join(part.split(" (")[0].strip() for part in str(name).split(" / "))


def _serving(text: str, shown: int = 6) -> str:
    parts = [p for p in str(text).split(", ") if p]
    if not parts:
        return "nenhuma"
    more = f" e mais {len(parts) - shown}" if len(parts) > shown else ""
    return html.escape(", ".join(parts[:shown])) + more


def create_invest_html(
    output_path: Path | str,
    table: pd.DataFrame,
    matrix: pd.DataFrame,
    freed_hours: float,
    freed_lines: int,
    label_before: str,
    label_after: str,
    day_label: str,
    threshold_min: float,
    arrivals_label: str,
    radius_m: float,
    underserved_href: str | None = None,
    csv_path: Path | str | None = None,
) -> str:
    """`table` = population.where_to_invest.where_to_invest; `matrix` = distance_matrix dos locais
    piores; `freed_hours`/`freed_lines` = autocarros·hora por dia útil e linhas nos corredores das
    estações novas. Com `csv_path`, grava `table` nesse CSV.

    Sem estações novas entre os dois cenários (`freed_lines == 0`, ex.: fase 3 -> proposta, o mesmo
    metro) não há orçamento novo: a página mostra só quanto chega a cada local nos dois cenários,
    sem o bloco do orçamento, sem a coluna e sem a matriz das linhas com horas nos corredores (o
    orçamento da proposta está na página de diferenças de rede)."""
    has_budget = freed_lines > 0
    lb, la = html.escape(label_before), html.escape(label_after)
    radius = _fmt_number(radius_m)
    thr = _fmt_number(threshold_min)

    rows = []
    for r in table.itertuples(index=False):
        before, after = _num(r.populacao_antes), _num(r.populacao_depois)
        trend = _trend(before, after, "higher", 0)
        cls = f' class="trend-{trend}"' if trend else ""
        freed = (f"{html.escape(str(r.linha_com_horas_mais_perto))} a {_fmt_number(_num(r.distancia_linha_com_horas_m))} m"
                 f"<br><span>{_fmt_number(_num(r.horas_dessa_linha), 1)} autocarros·hora</span>"
                 if r.linha_com_horas_mais_perto else "–")
        rows.append(
            "<tr>"
            f"<th scope=\"row\">{html.escape(str(r.local))}<br><span>{html.escape(str(r.categoria))}</span></th>"
            f"<td>{_fmt_number(before)}</td><td>{_fmt_number(after)}</td>"
            f"<td{cls}>{_fmt_delta(before, after, 0, '')}</td>"
            f"<td>{_fmt_number(_num(r.tempo_depois_min), 0)}</td>"
            f"<td class=\"text\">{_serving(r.linhas_que_servem)}</td>"
            + (f"<td>{freed}</td>" if has_budget else "")
            + "</tr>"
        )

    head = "".join(f"<th scope=\"col\">{html.escape(short_name(c))}</th>" for c in matrix.columns)
    cells = []
    for line, values in matrix.iterrows():
        tds = []
        for v in values:
            v = _num(v)
            cls = ' class="trend-melhor"' if v is not None and v <= radius_m else ""
            text = "–" if v is None else _fmt_number(v / 1000.0, 1)
            tds.append(f"<td{cls}>{text}</td>")
        cells.append(f"<tr><th scope=\"row\">{html.escape(str(line))}</th>{''.join(tds)}</tr>")

    link = (f' A lista das zonas dos Censos com menos oferta está na <a href="{html.escape(underserved_href)}">página do subserviço</a>.'
            if underserved_href else "")
    budget_section = f"""
<section>
  <h2>O orçamento</h2>
  <table class="counts">
    <thead><tr><th scope="col">{la}, dia útil ({html.escape(day_label)})</th><th scope="col">Valor</th></tr></thead>
    <tbody>
      <tr><th scope="row">Autocarros·hora nos corredores das estações novas</th><td>{_fmt_number(freed_hours, 1)}</td></tr>
      <tr><th scope="row">Linhas SMTUC que lá correm</th><td>{_fmt_number(freed_lines)}</td></tr>
    </tbody>
  </table>
  <p class="note">É o tempo de condução que fica ao lado da Linha do Hospital e que pode ser levado para outro sítio (página da capacidade). A proposta da secção 4 não pode acrescentar mais autocarros·hora do que os que retira.</p>
</section>""" if has_budget else """
<p class="note">O metro é o mesmo nos dois cenários: não há estações novas nem orçamento novo nesta página. O orçamento da proposta (horas retiradas, acrescentadas e saldo) está na página de diferenças de rede.</p>"""
    freed_head = '<th scope="col">Linha com horas nos corredores novos mais perto</th>' if has_budget else ""
    matrix_section = f"""
<section>
  <h2>Que linhas com horas nos corredores novos passam perto dos {len(matrix.columns)} piores</h2>
  <table>
    <thead><tr><th scope="col">Linha</th>{head}</tr></thead>
    <tbody>{''.join(cells)}</tbody>
  </table>
  <p class="note">Distância em km da paragem da linha mais próxima de cada local, no dia útil de referência de {la}; a verde as que já passam a ≤ {radius} m. Linhas ordenadas pelos autocarros·hora nos corredores das estações novas, mais primeiro. Uma linha perto de um local é candidata a reforço (mais viagens) ou a desvio, com as horas que deixa de fazer a par do metro.</p>
</section>""" if has_budget else ""
    body = budget_section + f"""
<section>
  <h2>Os locais onde chega menos gente em {la}</h2>
  <table>
    <thead><tr><th scope="col">Local</th><th scope="col">Pessoas que chegam em ≤ {thr} min<br><span>{lb}</span></th><th scope="col">Pessoas que chegam em ≤ {thr} min<br><span>{la}</span></th><th scope="col">Diferença</th><th scope="col">Tempo médio (min)<br><span>{la}</span></th><th scope="col">Linhas SMTUC a ≤ {radius} m<br><span>viagens no dia, mais primeiro</span></th>{freed_head}</tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="note">Pessoas que chegam = população dos Censos 2021 que chega ao local de transportes públicos (autocarro, metro e a pé) em ≤ {thr} min, em média pelas chegadas {html.escape(arrivals_label)} (hora de entrada no trabalho ou na escola). O tempo de cada zona é a hora de chegada menos a partida mais tardia que ainda chega a tempo, por isso inclui a espera no destino; o tempo médio é o das pessoas que lá chegam, pesado pela população. Locais do catálogo com as mesmas coordenadas aparecem juntos.</p>
</section>""" + matrix_section + f"""
<section>
  <h2>O que fica de fora</h2>
  <p class="note">As zonas dos Censos mais mal servidas são sobretudo aldeias a mais de 2 km de qualquer paragem SMTUC, que podem ser servidas pelos autocarros regionais (SIT) ou pela CP. Como pesá-las fica para quando o SIT estiver integrado.{link}</p>
</section>
<p class="note sources">Dados: Censos 2021 (INE, BGRI); SMTUC / Município de Coimbra; Metro Mondego (AGIT); catálogo de pontos de interesse do projeto (data/points_of_interest.csv).</p>
"""
    if csv_path is not None:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(csv_path, index=False)
    page = _read_template("scenario_comparison.html")
    page = page.replace("__TITLE__", html.escape(f"Onde investir: {label_after}")).replace("__BODY__", body)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(page, encoding="utf-8")
    return str(output_path)
