"""Números nas páginas em PT-PT - regra ÚNICA de formatação, arredondamento das diferenças e
tendências (auditoria de 2026-11-30).

Antes viviam como funções privadas de `scenario_comparison` (`_number`, `_fmt_number`,
`_fmt_delta`, `_trend`) importadas por outras seis páginas, e `dashboard`, `invest_page`,
`underserved_page` e `network_diff_page` tinham cópias próprias.
"""

from __future__ import annotations


def to_number(value: object) -> float | None:
    """Número de um valor de snapshot/CSV (texto ou número); None se vazio, inválido ou NaN."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number  # NaN -> None


def fmt_number(value: float | None, decimals: int = 0, unit: str = "") -> str:
    """Formato PT-PT: espaço nos milhares, vírgula decimal ("14 141", "103,6 km", "92,3 %")."""
    if value is None:
        return "–"
    text = f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")
    return f"{text} {unit}".strip() if unit else text


def fmt_delta(before: float | None, after: float | None, decimals: int, unit: str) -> str:
    """Diferença entre os valores ARREDONDADOS como aparecem na página (47,0 -> 46,0 dá "−1,0",
    nunca "−0,9"), pelo mesmo critério de `trend_label`: quem lê faz a conta de cabeça."""
    if before is None or after is None:
        return "–"
    delta = round(round(after, decimals) - round(before, decimals), decimals)
    if delta == 0:
        return "="
    sign = "+" if delta > 0 else "−"
    return f"{sign}{fmt_number(abs(delta), decimals, unit)}"


def trend_label(before: float | None, after: float | None, better: str, decimals: int) -> str:
    """"melhor"/"pior"/"" comparando os valores ARREDONDADOS como aparecem na página (19,0 -> 19,0
    nunca é "melhor"); `better` = "lower"/"higher" ("" = indicador neutro)."""
    if not better or before is None or after is None:
        return ""
    before, after = round(before, decimals), round(after, decimals)
    if after == before:
        return ""
    improved = (after < before) if better == "lower" else (after > before)
    return "melhor" if improved else "pior"
