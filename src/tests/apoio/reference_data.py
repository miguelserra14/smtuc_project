"""Impressões digitais dos feeds GTFS com que os testes de integração "com valores fixos" foram
calibrados (contagens de viagens, frequências, transbordos, desvios de fase...).

Esses valores só fazem sentido para ESTES dados. Quando os feeds mudarem (ex.: dados oficiais
AGIT, Fase D do roadmap), os testes que chamam `require_reference_data(...)` SALTAM em vez de
falhar, com a lista do que mudou. Mas um feed VERSIONADO no git (`versioned`) com outra impressão
digital faz FALHAR guardas/test_reference_data.py (também na CI; auditoria de 2026-11-30): mudar
dados de propósito obriga a atualizar REFERENCE_FINGERPRINTS no MESMO commit. Para isso:
confirmar os valores novos (correr os scripts/a regeneração e comparar), atualizar os números nos
testes e correr

    python src/tests/apoio/reference_data.py

para imprimir as impressões digitais novas e colá-las em REFERENCE_FINGERPRINTS abaixo.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __name__ == "__main__":  # corrido como script: pôr src/ no sys.path (o pytest fá-lo pelo pytest.ini)
    sys.path[:0] = [str(Path(__file__).resolve().parents[2])]

import pytest  # noqa: E402

from gtfs_processing.fingerprint import feed_fingerprint  # noqa: E402
from paths import PROJECT_ROOT as ROOT  # noqa: E402

REFERENCE_FINGERPRINTS: dict[str, str] = {
    # smtuc calibrado a 2026-11-13 (o metro sintético da fase 2, 90417259ec9abc60, foi arquivado
    # na D2.7 em data/_arquivo/sintetico/metro_fase2). "metrobus" passou a ser o GTFS OFICIAL do Metro
    # (fase 1) a 2026-11-16 (D1 passo 4) - valores revistos à mão contra o ficheiro bruto (291
    # viagens por dia útil; 62/57 chegadas a Portagem/Portela = PDFs oficiais). O sintético antigo
    # (b3f7170e307f7cc3) está em data/_arquivo/sintetico/metro_fase1.
    "smtuc": "864ee5237cafc617",
    "metrobus": "da23030383ae252e",
    # Fase 2 oficial (D2 passo 2, 2026-11-16), valores conferidos no ficheiro construído e nas
    # contagens da AGIT (validation.json): ver test_netex_to_gtfs.py.
    "smtuc_atual": "12aefeabe5782c22",
    "metro_fase2_oficial": "d66f8a075d3e6998",
}


def dataset_fingerprint(dataset: str) -> str | None:
    """sha256 (16 hex) dos ficheiros principais da pasta do dataset (gtfs.dataset_dir), com as quebras de linha
    normalizadas (CRLF/LF não muda a impressão digital). None se o dataset não existir."""
    from gtfs_processing.gtfs import dataset_dir

    try:
        folder = dataset_dir(dataset, ROOT)
    except KeyError:
        return None
    return feed_fingerprint(folder)


def versioned(dataset: str) -> bool:
    """True se os .txt do feed estão no git (e por isso também na CI): pasta sem PROVENANCE.json
    (o Ep212, posto à mão - o original já não existe no catálogo) ou com PROVENANCE sem
    `"versionado": false` (os feeds do Município - Ep225 e propostas - não estão no git)."""
    from gtfs_processing.gtfs import dataset_dir

    provenance = dataset_dir(dataset, ROOT) / "PROVENANCE.json"
    if not provenance.exists():
        return True
    return json.loads(provenance.read_text(encoding="utf-8")).get("versionado", True) is not False


def require_reference_data(*datasets: str) -> None:
    """Salta o teste se algum dos `datasets` não existir ou não for o feed de referência."""
    problems = []
    for dataset in datasets:
        fp = dataset_fingerprint(dataset)
        if fp is None:
            problems.append(f"{dataset}: não existe")
        elif fp != REFERENCE_FINGERPRINTS.get(dataset):
            problems.append(f"{dataset}: mudou ({fp} != {REFERENCE_FINGERPRINTS.get(dataset)})")
    if problems:
        pytest.skip(
            "valores fixos calibrados para outros dados GTFS - rever e atualizar "
            f"(ver src/tests/apoio/reference_data.py): {'; '.join(problems)}"
        )


if __name__ == "__main__":
    for name in REFERENCE_FINGERPRINTS:
        print(f'    "{name}": "{dataset_fingerprint(name)}",')
