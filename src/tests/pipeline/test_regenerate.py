"""Testes do entrypoint scripts/regenerate.py (passo 0.4 do roadmap): output UTF-8 mesmo com
stdout redirecionado, registo de falhas por secção e exit code != 0 quando algo falha.

Não geram HTML nenhum: as secções reais são substituídas por stubs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from paths import PROJECT_ROOT as ROOT
from tests.apoio.script_loader import SCRIPTS_DIR, load_script

regen = load_script("regenerate")

SECTIONS = (
    "regenerate_population_htmls",
    "regenerate_overlap_htmls",
    "regenerate_overlap_other_scenarios_htmls",
    "regenerate_integration_htmls",
    "regenerate_comparison_html",
    "regenerate_network_diff_html",
    "regenerate_redundancy_html",
    "regenerate_hospital_line_html",
    "regenerate_invest_html",
    "regenerate_synthesis_html",
    "regenerate_master_dashboard",
    "regenerate_presentation_dashboard",
    "regenerate_feednplay_dashboard",
)


@pytest.fixture(autouse=True)
def _clean_registry(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(regen, "_FAILURES", [])
    monkeypatch.setattr(regen, "_SKIPPED", [])
    monkeypatch.setattr(regen, "_WARNINGS", [])
    # Não mexer no sys.stdout do pytest (capture) - testado à parte num subprocesso.
    monkeypatch.setattr(regen, "_configure_utf8_output", lambda: None)


def _stub_sections(monkeypatch: pytest.MonkeyPatch, calls: list[str], failing: str | None = None) -> None:
    for name in SECTIONS:
        def _stub(_name: str = name) -> None:
            calls.append(_name)
            if _name == failing:
                try:
                    raise RuntimeError("boom")
                except RuntimeError as exc:
                    regen._record_failure(_name, exc)
        monkeypatch.setattr(regen, name, _stub)


def test_sections_list_covers_every_section_of_main() -> None:
    # Os testes do main() substituem as secções de SECTIONS; uma secção que falte aqui corre a
    # sério sobre os dados e escreve em outputs/ (aconteceu com a redundância e a Linha do Hospital).
    import inspect
    import re

    called = re.findall(r"^\s+(regenerate_\w+),$", inspect.getsource(regen.main), flags=re.MULTILINE)
    assert called and list(called) == list(SECTIONS)


def test_summary_exit_code() -> None:
    assert regen._print_summary() == 0
    regen._record_skip("x", "sem geostack")
    regen._record_warning("y", "sem POI")
    assert regen._print_summary() == 0  # saltos e avisos não são falhas
    regen._record_failure("z", ValueError("falhou"))
    assert regen._print_summary() == 1


def test_summary_lists_every_problem(capsys: pytest.CaptureFixture[str]) -> None:
    regen._record_failure("integração Portela (54)", KeyError("stop"))
    regen._record_skip("overlap fase 2", "dataset metrobus_fase2 não disponível")
    regen._print_summary()
    out = capsys.readouterr().out
    assert "REGENERAÇÃO INCOMPLETA - 1 falha(s)" in out
    assert "integração Portela (54): KeyError" in out
    assert "overlap fase 2: dataset metrobus_fase2 não disponível" in out
    assert "SEM FALHAS" not in out


def test_main_all_ok_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    _stub_sections(monkeypatch, calls)
    monkeypatch.setattr(regen, "_validate_reference_day", lambda: True)
    with pytest.raises(SystemExit) as exc_info:
        regen.main()
    assert exc_info.value.code == 0
    assert calls == list(SECTIONS)


def test_main_one_section_failing_exits_one_but_runs_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    _stub_sections(monkeypatch, calls, failing="regenerate_integration_htmls")
    monkeypatch.setattr(regen, "_validate_reference_day", lambda: True)
    with pytest.raises(SystemExit) as exc_info:
        regen.main()
    assert exc_info.value.code == 1
    assert calls == list(SECTIONS)  # uma falha não impede as secções seguintes
    assert [s for s, _ in regen._FAILURES] == ["regenerate_integration_htmls"]


def test_main_records_an_unexpected_error_and_runs_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    # Um erro que escapa à própria secção (fora dos try de cada artefacto) é uma falha dessa secção.
    calls: list[str] = []
    _stub_sections(monkeypatch, calls)

    def _crash() -> None:
        calls.append("regenerate_comparison_html")
        raise ValueError("snapshot partido")

    _crash.__name__ = "regenerate_comparison_html"
    monkeypatch.setattr(regen, "regenerate_comparison_html", _crash)
    monkeypatch.setattr(regen, "_validate_reference_day", lambda: True)
    with pytest.raises(SystemExit) as exc_info:
        regen.main()
    assert exc_info.value.code == 1
    assert calls == list(SECTIONS)
    assert regen._FAILURES == [("regenerate_comparison_html", "ValueError: snapshot partido")]


def test_only_an_unavailable_geo_stack_is_a_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    # require_geo_stack/require_bgri_data levantam RuntimeError quando falta o pacote/ficheiro:
    # isso é um "salto". Qualquer outro erro sobe (e o main regista-o como falha) - antes um
    # `except Exception` tornava, p.ex., um GeoPackage corrompido num salto e o regenerate ficava verde.
    monkeypatch.setattr(regen, "require_geo_stack", lambda: (_ for _ in ()).throw(RuntimeError("sem geopandas")))
    regen.regenerate_population_htmls()
    assert [s for s, _ in regen._SKIPPED] == ["população"] and regen._FAILURES == []

    monkeypatch.setattr(regen, "require_geo_stack", lambda: (_ for _ in ()).throw(ValueError("gpkg corrompido")))
    with pytest.raises(ValueError, match="gpkg corrompido"):
        regen.regenerate_population_htmls()


def test_main_invalid_reference_day_generates_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    _stub_sections(monkeypatch, calls)
    monkeypatch.setattr(regen, "_validate_reference_day", lambda: False)
    with pytest.raises(SystemExit) as exc_info:
        regen.main()
    assert exc_info.value.code == 1
    assert calls == []


def test_real_integration_section_records_failure_instead_of_swallowing(monkeypatch: pytest.MonkeyPatch) -> None:
    # A secção de integração real, com a geração a rebentar: tem de ficar registada como falha
    # (antes era só um print [WARNING] e o script acabava "CONCLUÍDA" com exit 0).
    monkeypatch.setattr(regen, "_require_dataset", lambda d: Path("."))

    def _boom(**kwargs):
        raise UnicodeEncodeError("charmap", "→", 0, 1, "character maps to <undefined>")

    monkeypatch.setattr(regen, "generate_connection_visualizations", _boom)
    regen.regenerate_integration_htmls()
    expected = []
    for name in _with_integration():  # o cenário por omissão sai sem o nome
        prefix = "integração" if not regen.get_scenario(name).output_suffix else f"integração {name}"
        expected += [f"{prefix} Portagem (54+38)", f"{prefix} Portela (54)"]
    assert [s for s, _ in regen._FAILURES] == expected
    assert "integração fase2 Portela (54)" in expected and "integração fase2_ep212 Portela (54)" in expected
    assert not any("antes_sem54" in name for name in expected)  # sem a 54 não há integração


def _with_integration() -> list[str]:
    """Cenários com páginas de integração: todos menos os que retiram a 54/38 (N2.3, A′)."""
    return [n for n in regen.scenario_names() if not regen.excluded_integration_lines(n)]


def test_overlap_section_covers_every_other_scenario(monkeypatch: pytest.MonkeyPatch) -> None:
    # N1: o overlap/isócronas sai para TODOS os cenários (antes só o "fase2", escrito à mão).
    seen: list[str] = []
    monkeypatch.setattr(regen, "regenerate_overlap_scenario_htmls", seen.append)
    regen.regenerate_overlap_other_scenarios_htmls()
    assert seen == [n for n in regen.scenario_names() if n != regen.get_scenario().name]
    assert "fase2_ep212" in seen and "fase2" in seen


def test_integration_section_covers_every_scenario(monkeypatch: pytest.MonkeyPatch) -> None:
    # Cada cenário de config.SCENARIOS gera as suas páginas de integração (a fase 2 grava em
    # integration/<subpasta>_fase2/), com o SEU dia de referência e o seu nome de cenário.
    monkeypatch.setattr(regen, "_require_dataset", lambda d: Path("."))
    calls: list[tuple[str, str, str]] = []

    def _fake(**kwargs):
        calls.append((kwargs["scenario"], kwargs["day_str"], kwargs["output_subdir"]))
        return {"combined_html": "x"}

    monkeypatch.setattr(regen, "generate_connection_visualizations", _fake)
    regen.regenerate_integration_htmls()
    assert regen._FAILURES == []
    by_scenario: dict[str, set[str]] = {}
    for scenario, day, _subdir in calls:
        by_scenario.setdefault(scenario, set()).add(day)
    assert set(by_scenario) == set(_with_integration())
    assert "antes_sem54" in regen.scenario_names() and "antes_sem54" not in by_scenario
    for name, days in by_scenario.items():
        expected = regen.resolve_reference_day(scenario=regen.get_scenario(name)).strftime("%Y-%m-%d")
        assert days == {expected}
    assert len(calls) == len(_with_integration()) * len(regen.INTEGRATION_SITES)


def test_utf8_output_survives_redirected_stdout() -> None:
    """Corre num subprocesso com o stdout num pipe (o caso que rebentava: cp1252 sem "→") e SEM
    PYTHONIOENCODING/PYTHONUTF8, para reproduzir as condições reais."""
    code = (
        "import importlib.util as u;"
        "s = u.spec_from_file_location('r', r'%s'); r = u.module_from_spec(s); s.loader.exec_module(r);"
        "r._configure_utf8_output();"
        "print('Portela → Portagem · REGENERAÇÃO CONCLUÍDA')"
    ) % (SCRIPTS_DIR / "regenerate.py")
    env = {k: v for k, v in __import__("os").environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, env=env, cwd=ROOT, timeout=300)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert "Portela → Portagem · REGENERAÇÃO CONCLUÍDA" in proc.stdout.decode("utf-8")


def test_without_fix_redirected_stdout_really_breaks() -> None:
    """Controlo: confirma que o problema existe sem a correção (senão o teste acima não prova nada).
    Só se aplica quando a codificação por omissão de um pipe não é UTF-8 (Windows/cp1252)."""
    env = {k: v for k, v in __import__("os").environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    probe = subprocess.run([sys.executable, "-c", "import sys; print(sys.stdout.encoding)"], capture_output=True, env=env, timeout=60)
    if "utf" in probe.stdout.decode().lower():
        pytest.skip("stdout redirecionado já é UTF-8 neste sistema")
    proc = subprocess.run([sys.executable, "-c", "print('→')"], capture_output=True, env=env, timeout=60)
    assert proc.returncode != 0 and b"UnicodeEncodeError" in proc.stderr


def test_comparison_section_writes_page_and_csv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # D2.5/N1: a secção tira UM snapshot por cenário de COMPARISON_PAIRS (aqui falso), mesmo que
    # entre em vários pares, e grava página + CSV por par em <raiz>/outputs/comparacao/ (aqui
    # tmp_path); erro no snapshot = falha registada.
    from tests.apoio.snapshots import AFTER, BEFORE, MIDDLE, SEM54

    taken: list[tuple[str, tuple[str, ...]]] = []

    class _FakeSnapshot:
        @staticmethod
        def take_snapshot(phase, scenario=None, sections=()):
            taken.append((scenario, tuple(sections)))
            return {"antes_sem54": SEM54, "antes": BEFORE, "fase2_ep212": MIDDLE, "fase2": AFTER, **planned}[scenario]

    def _planned(name: str):
        # N3: fase 3 planeada = o snapshot de C com outro metro (mesmo SMTUC, mesmo dia).
        snap = AFTER.copy()
        snap.loc[snap["metric"] == "cenario", "value"] = name
        snap.loc[snap["metric"] == "metro", "value"] = f"metro_{name}"
        return snap

    planned = {name: _planned(name) for name in ("fase3", "fase3_metade")}

    def _proposal(name: str):
        # N4.5: proposta = o snapshot de D com outro SMTUC (mesmo metro, mesmo dia).
        snap = planned["fase3"].copy()
        snap.loc[snap["metric"] == "cenario", "value"] = name
        snap.loc[snap["metric"] == "smtuc", "value"] = f"smtuc_{name}"
        return snap

    planned.update({f"proposta_e{n}": _proposal(f"proposta_e{n}") for n in (1, 2, 3)})

    monkeypatch.setattr(regen, "_require_dataset", lambda d: Path("."))
    monkeypatch.setattr(regen, "require_geo_stack", lambda: None)
    monkeypatch.setattr(regen, "require_bgri_data", lambda: Path("."))
    monkeypatch.setattr(regen, "project_root", lambda: tmp_path)
    monkeypatch.setattr(regen, "_load_snapshot_module", lambda: _FakeSnapshot)
    regen.regenerate_comparison_html()
    assert regen._FAILURES == []
    assert sorted(s for s, _ in taken) == sorted({n for pair in regen.COMPARISON_PAIRS for n in pair})
    assert all("busca_fase_54" not in secs and "linhas" not in secs for _, secs in taken)
    out = tmp_path / "outputs" / "comparacao"
    for before, after in regen.COMPARISON_PAIRS:
        assert (out / f"{before}_vs_{after}.html").exists() and (out / f"{before}_vs_{after}.csv").exists()
    assert "338,1 km" in (out / "antes_vs_fase2.html").read_text(encoding="utf-8")
    assert "só muda o <strong>horário do SMTUC</strong>" in (out / "fase2_ep212_vs_fase2.html").read_text(encoding="utf-8")

    def _boom(*a, **k):
        raise RuntimeError("snapshot falhou")

    monkeypatch.setattr(_FakeSnapshot, "take_snapshot", staticmethod(_boom))
    regen.regenerate_comparison_html()
    assert [s for s, _ in regen._FAILURES] == ["comparação de cenários"]


def test_snapshot_module_loads_from_scripts() -> None:
    module = regen._load_snapshot_module()
    assert set(regen._COMPARISON_SECTIONS) <= set(module.ALL_SECTIONS)


def test_redundancy_section_writes_rankings_and_measures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # N2.5: um ranking por cenário (sufixo do cenário) e uma página de medidas por par de
    # NETWORK_DIFF_PAIRS, em <raiz>/outputs/redundancia/; erro num cenário = falha registada.
    import pandas as pd

    from tests.apoio.redundancia import make_waste

    monkeypatch.setattr(regen, "_require_dataset", lambda d: Path("."))
    monkeypatch.setattr(regen, "project_root", lambda: tmp_path)
    monkeypatch.setattr(regen, "scenario_waste", lambda sc: make_waste({"5": 10.0}))
    diff = pd.DataFrame({"linha_antes": ["5"], "linha_depois": ["5"], "estado": ["igual"], "aviso": [""]})
    monkeypatch.setattr(regen, "_network_diff", lambda b, a, c: diff)
    monkeypatch.setattr(regen, "_ordered_new_stations", lambda b, a: ("Celas",))
    metrics = pd.DataFrame({"line": ["5"], "temporal_overlaps_count": [1], "temporal_spatial_candidates_count": [2],
                            "temporal_overlaps_pct": [50.0]})
    monkeypatch.setattr(regen, "load_line_metrics_db", lambda scenario=None: metrics)
    regen.regenerate_redundancy_html()
    assert regen._FAILURES == []
    out = tmp_path / "outputs" / "redundancia"
    for name in regen.scenario_names():
        stem = regen.scenario_output_path("ranking.html", name)[: -len(".html")]
        assert (out / f"{stem}.html").exists() and (out / f"{stem}.csv").exists()
    assert (out / "ranking.html").exists() and (out / "ranking_sem54.html").exists()
    for before, after in regen.NETWORK_DIFF_PAIRS:
        assert (out / f"medidas_{before}_vs_{after}.html").exists()
    # N3.4: uma página do aumento por METRO_EXTENSION_PAGES
    for before, after, _ in regen.METRO_EXTENSION_PAGES:
        assert (out / f"aumento_{before}_vs_{after}.html").exists() and (out / f"aumento_{before}_vs_{after}.csv").exists()
        assert (out / f"capacidade_{before}_vs_{after}.html").exists()  # N3.5

    def _boom(sc):
        raise RuntimeError("falhou")

    monkeypatch.setattr(regen, "scenario_waste", _boom)
    regen.regenerate_redundancy_html()
    assert len([s for s, _ in regen._FAILURES if s.startswith("redundância ")]) == len(regen.scenario_names())


def test_population_section_writes_a_page_per_scenario_and_the_underserved_pages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # N4.0: bgri<sufixo>.html por cenário de POPULATION_PAGE_SCENARIOS (o do cenário por omissão
    # continua bgri.html) e subservico_<a>_vs_<b> por par de UNDERSERVED_PAGES; os cálculos pesados
    # (zonas BGRI, POI, feeds) são substituídos - escreve só em tmp_path.
    import types

    from tests.apoio.populacao import make_stops, make_zones

    zones = make_zones([("z1", 0, 300, 0), ("z2", 500, 100, 9), ("z3", 1000, 50, 0)])
    computed = []
    monkeypatch.setattr(regen, "project_root", lambda: tmp_path)
    monkeypatch.setattr(regen, "_require_dataset", lambda d: Path("."))
    monkeypatch.setattr(regen, "require_geo_stack", lambda: None)
    monkeypatch.setattr(regen, "require_bgri_data", lambda: tmp_path / "bgri.gpkg")
    monkeypatch.setattr(regen, "_underserved", lambda sc, gpkg: computed.append(sc.name) or zones)
    monkeypatch.setattr(regen, "filter_zones_by_distance", lambda m, distance_m: m)
    monkeypatch.setattr(regen, "compute_poi_underservice", lambda **kw: None)
    titles = {}

    def fake_dashboard(path, merged, merged_2km, day_str, title, stadium_radius_m, poi_df):
        titles[Path(path).name] = title
        Path(path).write_text("ok", encoding="utf-8")

    monkeypatch.setattr(regen, "create_population_dashboard_html", fake_dashboard)
    monkeypatch.setattr(regen, "load_gtfs_cached", lambda d: types.SimpleNamespace(stops=make_stops(zones)))
    regen.regenerate_population_htmls()
    assert regen._FAILURES == []
    out = tmp_path / "outputs" / "population"
    for name in regen.POPULATION_PAGE_SCENARIOS:
        page = Path(regen.scenario_output_path("bgri.html", name)).name
        assert (out / page).exists()
        assert titles[page].endswith(regen.get_scenario(name).display_name)
    assert (out / "bgri.html").exists()  # o cenário por omissão mantém o nome de sempre
    for before, after in regen.UNDERSERVED_PAGES:
        assert (out / f"subservico_{before}_vs_{after}.html").exists() and (out / f"subservico_{before}_vs_{after}.csv").exists()
    # as zonas de um cenário com painel não se recalculam para a página de subserviço
    assert len(computed) == len(set(regen.POPULATION_PAGE_SCENARIOS) | {n for p in regen.UNDERSERVED_PAGES for n in p})
