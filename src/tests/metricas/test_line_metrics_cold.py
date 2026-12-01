"""Métricas por linha CALCULADAS a frio (auditoria de 2026-11-30).

`overlap_db.build_line_metrics_db` devolve a cache publicada em outputs/overlap/ sempre que a chave
bate certo - e bate sempre (o CSV é versionado), por isso `_compute_line_metrics` (overlap %,
extensões, frequência, overlap temporal por linha) nunca corria em nenhum teste, nem na CI. Aqui
calcula-se com a cache vazia numa pasta temporária e compara-se com o CSV publicado, chave incluída:
se o código ou os dados mudarem sem o regenerate, isto falha. ~10 s."""

from __future__ import annotations

from pathlib import Path

import pytest

from gtfs_processing.scenarios import get_scenario, scenario_output_path
from overlap import overlap_db as odb
from paths import PROJECT_ROOT
from tests.apoio.feeds import require_dataset


@pytest.mark.integration
def test_cold_computation_reproduces_the_published_cache(tmp_path: Path) -> None:
    sc = get_scenario()  # o cenário por omissão (feeds versionados: corre também na CI)
    for dataset in sc.datasets:
        require_dataset(dataset)
    published = PROJECT_ROOT / scenario_output_path(odb.LINE_METRICS_DB_PATH, sc)
    fresh = tmp_path / published.name

    lines = odb.build_line_metrics_db(scenario=sc, db_path=str(fresh))

    assert fresh.exists(), "a cache vazia tinha de ser calculada e gravada na pasta temporária"
    assert len(lines) > 50 and lines["overlap_pct"].between(0, 100).all()
    # CRLF/LF à parte (o git pode converter no checkout), o mesmo ficheiro byte a byte.
    assert fresh.read_bytes().replace(b"\r\n", b"\n") == published.read_bytes().replace(b"\r\n", b"\n"), (
        f"{published.relative_to(PROJECT_ROOT)} não é o que o código calcula com os dados atuais - "
        "correr python scripts/regenerate.py (e rever a mudança)"
    )
