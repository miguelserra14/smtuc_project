"""Páginas de integração da 54 (visualizations/integration.py) geradas a sério (auditoria de 2026-11-30).

Até aqui só a montagem do HTML tinha teste (19 % do módulo): o resto - tabelas de esperas,
variantes otimizado/melhorado, sentido inverso, o resumo "espera mediana" e o mapa de calor por
faixa do dia que aparecem nos slides 1.5 e 4 - nunca corria fora do regenerate. Aqui gera-se cada
nó do cenário por omissão numa pasta temporária e exige-se que:
- as tabelas (CSV) sejam IGUAIS às publicadas em outputs/integration/ (o código e os dados atuais
  dão o que está nos slides);
- as medianas da página sejam as do registo em vigor (reports/metricas/oficial_fase1_t3.csv,
  secção esperas_54, a mesma que alimenta as páginas de comparação).
~3 s por nó."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

import visualizations.integration as integration
from config import INTEGRATION_SITES, LINE_54_MELHORADO_PHASE_SHIFT_MIN, LINE_54_OPTIMIZED_PHASE_SHIFT_MIN
from overlap.waits import wait_summary
from paths import PROJECT_ROOT
from tests.apoio.reference_data import require_reference_data

RECORD = PROJECT_ROOT / "reports" / "metricas" / "oficial_fase1_t3.csv"  # cenário por omissão (antes)


def _record_median(sense: str) -> float:
    rec = pd.read_csv(RECORD, dtype=str)
    row = rec[(rec["section"] == "esperas_54") & (rec["key"] == f"{sense} | atual") & (rec["metric"] == "median")]
    assert len(row) == 1, f"{sense} sem mediana no registo {RECORD.name}"
    return float(row["value"].iloc[0])


def _page_median(waits_csv: Path) -> float:
    return wait_summary(pd.read_csv(waits_csv)["wait_min"])["median"]


@pytest.mark.integration
@pytest.mark.parametrize("site", INTEGRATION_SITES, ids=[s["name"] for s in INTEGRATION_SITES])
def test_page_reproduces_the_published_tables_and_the_record(
    site: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_reference_data("smtuc", "metrobus")  # tabelas publicadas e registo calibrados para estes feeds
    monkeypatch.setattr(integration, "PROJECT_ROOT", tmp_path)  # tudo o que a página grava vai para tmp_path
    kwargs = {k: v for k, v in site.items() if k != "name"}
    lines = [site["line_number"]] if isinstance(site["line_number"], str) else list(site["line_number"])
    kwargs["line_number"] = lines if len(lines) > 1 else lines[0]  # como o regenerate

    result = integration.generate_connection_visualizations(
        phase_shift_min=LINE_54_OPTIMIZED_PHASE_SHIFT_MIN,
        melhorado_phase_shift_min=LINE_54_MELHORADO_PHASE_SHIFT_MIN,
        scenario=None,
        **kwargs,
    )

    page = Path(result["combined_html"]).read_text(encoding="utf-8")
    assert not re.findall(r"__[A-Z_]+__", page), "marcadores do template por substituir"
    tables = sorted(tmp_path.rglob("*.csv"))
    assert len(tables) >= 8  # atual / otimizado / melhorado, nos dois sentidos
    for table in tables:
        published = PROJECT_ROOT / table.relative_to(tmp_path)
        assert published.exists(), f"{published.relative_to(PROJECT_ROOT)} não está publicado"
        assert table.read_bytes().replace(b"\r\n", b"\n") == published.read_bytes().replace(b"\r\n", b"\n"), (
            f"{published.relative_to(PROJECT_ROOT)} difere do que o código calcula - correr o regenerate"
        )

    waits = Path(result["waits_csv"])
    for sense, csv in ((f"{site['name']} metro→bus", waits), (f"{site['name']} bus→metro", waits.with_name(f"{waits.stem}_reverso.csv"))):
        assert _page_median(csv) == pytest.approx(_record_median(sense), abs=0.005)
        assert f"espera mediana {_page_median(csv):.1f}" in page
