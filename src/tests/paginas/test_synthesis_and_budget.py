"""Revisão N5 (ronda 2): síntese da escada lida dos CSV das comparações, orçamento das propostas na
página de diferenças de rede e "onde investir" sem estações novas. Só dados sintéticos em memória;
escreve só em tmp_path."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

import config
from gtfs_processing.proposal import fleet_peaks, provenance_budget
from population.where_to_invest import INVEST_COLUMNS
from visualizations.invest_page import create_invest_html
from visualizations.network_diff_page import _budget_html
from visualizations.presentation_content import SCENARIO_LADDER
from visualizations.synthesis_page import create_synthesis_html, synthesis_rows


def _comparison_csv(path: Path, rows: dict[tuple[str, str, str], tuple[str, str]]) -> None:
    lines = ["tabela,indicador,variante,antes,depois"]
    lines += [f'{t},"{i}",{v},{a},{d}' for (t, i, v), (a, d) in rows.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_every_scenario_is_one_ladder_step_and_synthesis_pairs_have_pages() -> None:
    owners = {name: [s["id"] for s in SCENARIO_LADDER if name in s.get("scenarios", ())] for name in config.SCENARIOS}
    assert all(len(steps) == 1 for steps in owners.values()), owners
    assert set(config.SYNTHESIS_PAIRS) <= set(config.COMPARISON_PAIRS)  # não se recalcula nada


def test_synthesis_reads_the_comparison_csvs_and_marks_the_nature(tmp_path: Path) -> None:
    portela = "isocrona_nos/Portela | total/tempo_medio_ponderado_min"
    _comparison_csv(tmp_path / "antes_sem54_vs_antes.csv", {
        ("indicadores", "redundancia/total/horas_metro", ""): ("67.05", "70.1667"),
        ("indicadores", portela, ""): ("46.958", "46.0133"),
        ("esperas_54_mediana_min", "Portagem metro→autocarro", "atual"): ("", "19.02"),
    })
    _comparison_csv(tmp_path / "fase2_vs_fase3.csv", {
        ("indicadores", "redundancia/total/horas_metro", ""): ("150.19", "185.72"),
    })
    rows = synthesis_rows([("antes_sem54", "antes"), ("fase2", "fase3")], tmp_path)
    first, second = rows
    assert first["tags"] == "A′ → A" and first["natures"] == ["contrafactual"]
    assert second["tags"] == "C → D" and second["natures"] == ["planeado"]
    hours, portela_cell, *_rest, wait = first["cells"]
    assert (hours["before"], hours["after"], hours["delta"], hours["trend"]) == ("67", "70", "+3", "pior")
    # mesma regra das páginas de comparação: diferença dos valores arredondados (47,0 -> 46,0 = −1,0)
    assert (portela_cell["delta"], portela_cell["trend"]) == ("−1,0 min", "melhor")
    assert (wait["before"], wait["delta"]) == ("–", "–")  # sem 54 em A′: nunca um número inventado
    page = Path(create_synthesis_html(tmp_path / "s.html", [("fase2", "fase3")], tmp_path)).read_text(encoding="utf-8")
    assert "cenário planeado" in page and "C → D" in page
    with pytest.raises(FileNotFoundError):
        synthesis_rows([("fase3", "proposta_e1")], tmp_path)


def test_budget_comes_from_the_provenance_and_the_fleet_from_the_build_rule(tmp_path: Path) -> None:
    assert provenance_budget(tmp_path) is None  # sem PROVENANCE
    (tmp_path / "PROVENANCE.json").write_text(json.dumps({"transformacoes": [{
        "passo": "PROPOSTA",
        "orcamento": {"dia": "2026-11-09", "autocarros_hora_retirados": 17.5553,
                      "autocarros_hora_acrescentados": 1.1667, "saldo": 16.3886},
        "exequibilidade": {"maximo_em_curso": {"antes": 99, "antes_as": "08:15:00", "depois": 99, "depois_as": "08:15:00"}},
    }]}), encoding="utf-8")
    budget = provenance_budget(tmp_path)
    assert budget["saldo"] == 16.3886 and budget["maximo_em_curso"]["depois"] == 99
    block = _budget_html(budget)
    assert "09/11/2026" in block and "17,6" in block and "1,2" in block and "16,4" in block
    assert "99 às 08:15 → 99 às 08:15" in block
    assert _budget_html(None) == ""

    # Frota de um PROVENANCE antigo: a mesma regra do build (viagens em curso ao mesmo tempo).
    trips = pd.DataFrame({"trip_id": ["a", "b", "c"], "service_id": ["s", "s", "x"]})
    st = pd.DataFrame({"trip_id": ["a", "a", "b", "b", "c", "c"],
                       "arrival_time": ["08:00:00", "08:30:00", "08:10:00", "08:40:00", "08:05:00", "08:20:00"],
                       "departure_time": ["08:00:00", "08:30:00", "08:10:00", "08:40:00", "08:05:00", "08:20:00"]})
    peaks = fleet_peaks((trips, st, {"s"}), (trips[trips["trip_id"] != "b"], st, {"s"}))
    assert peaks == {"antes": 2, "antes_as": "08:10:00", "depois": 1, "depois_as": "08:00:00"}


def test_invest_page_without_new_stations_has_no_budget(tmp_path: Path) -> None:
    # fase 3 -> proposta: o mesmo metro, por isso nem orçamento nem linhas "com horas nos corredores".
    table = pd.DataFrame([{
        "local": "Taveiro", "pontos": 3, "categoria": "emprego", "pessoas_estimadas": 1,
        "populacao_antes": 6589.0, "populacao_depois": 8599.0, "tempo_antes_min": 68.0, "tempo_depois_min": 60.0,
        "linhas_que_servem": "21R (16)", "viagens_que_servem": 16,
        "linha_com_horas_mais_perto": "", "distancia_linha_com_horas_m": float("nan"), "horas_dessa_linha": float("nan"),
    }], columns=list(INVEST_COLUMNS))
    out = create_invest_html(tmp_path / "e1.html", table, pd.DataFrame(columns=["Taveiro"]), 0.0, 0,
                             "Fase 3 (planeado)", "E1 (proposta)", "09/11/2026", 30, "das 08:00 às 09:40", 500)
    page = Path(out).read_text(encoding="utf-8")
    assert "O orçamento</h2>" not in page and "corredores novos mais perto" not in page
    assert "não há estações novas" in page and 'class="trend-melhor">+2 010' in page
