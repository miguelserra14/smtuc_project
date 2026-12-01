"""Testes de tests/apoio/reference_data.py: os testes com valores fixos têm de SALTAR (não falhar) quando
os feeds GTFS mudam, e de continuar a correr quando só mudam as quebras de linha; mas um feed
versionado no git diferente da referência FALHA (auditoria de 2026-11-30)."""

from __future__ import annotations

from pathlib import Path

import pytest

import config
import tests.apoio.reference_data as ref
from gtfs_processing.gtfs import dataset_dir


@pytest.fixture(autouse=True)
def _fake_datasets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Os feeds falsos "x"/"y" resolvem-se como os reais: config.DATASET_DIRS -> data/gtfs/<pasta>."""
    monkeypatch.setattr(config, "DATASET_DIRS", {**config.DATASET_DIRS, "x": "falso/x", "y": "falso/y"})


def _feed(root: Path, name: str, trips: bytes = b"route_id,service_id,trip_id\nR,WD,T1\n") -> Path:
    folder = root / config.GTFS_DIR / "falso" / name
    folder.mkdir(parents=True)
    (folder / "trips.txt").write_bytes(trips)
    (folder / "stops.txt").write_bytes(b"stop_id,stop_name\nA,Alfa\n")
    return folder


def test_fingerprint_ignores_line_endings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    folder = _feed(tmp_path, "x")
    lf = ref.dataset_fingerprint("x")
    (folder / "trips.txt").write_bytes((folder / "trips.txt").read_bytes().replace(b"\n", b"\r\n"))
    assert ref.dataset_fingerprint("x") == lf


def test_fingerprint_changes_with_content_and_missing_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    folder = _feed(tmp_path, "x")
    before = ref.dataset_fingerprint("x")
    (folder / "trips.txt").write_bytes(b"route_id,service_id,trip_id\nR,WD,T2\n")
    assert ref.dataset_fingerprint("x") != before
    assert ref.dataset_fingerprint("nao_existe") is None


def test_require_reference_data_skips_on_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    _feed(tmp_path, "x")
    monkeypatch.setattr(ref, "REFERENCE_FINGERPRINTS", {"x": ref.dataset_fingerprint("x")})
    ref.require_reference_data("x")  # igual -> não salta

    monkeypatch.setattr(ref, "REFERENCE_FINGERPRINTS", {"x": "0000000000000000"})
    with pytest.raises(pytest.skip.Exception, match="x: mudou"):
        ref.require_reference_data("x")
    with pytest.raises(pytest.skip.Exception, match="y: não existe"):
        ref.require_reference_data("y")


def test_versioned_follows_the_provenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    assert ref.versioned("x")  # sem PROVENANCE (posto à mão, como o Ep212): está no git
    folder = _feed(tmp_path, "y")
    (folder / "PROVENANCE.json").write_text('{"versionado": false}', encoding="utf-8")
    assert not ref.versioned("y")
    (folder / "PROVENANCE.json").write_text('{"ficheiros": {}}', encoding="utf-8")
    assert ref.versioned("y")


def test_versioned_feeds_are_the_reference_ones() -> None:
    """Feeds VERSIONADOS no git (Ep212, metros): impressão digital diferente FALHA, também na CI.

    Até à auditoria de 2026-11-30 este teste SALTAVA (e na CI saltava sempre, por faltar o Ep225):
    um .txt do Ep212 - a única pasta em uso sem PROVENANCE.json - alterado por engano deixava a
    suite verde, com os testes de valores fixos e a linha de base a saltar. Mudar dados de
    propósito = `python src/tests/apoio/reference_data.py` e atualizar REFERENCE_FINGERPRINTS no
    MESMO commit (revendo os testes com valores fixos)."""
    problems = [
        f"{d}: {ref.dataset_fingerprint(d) or 'não existe'} != {expected}"
        for d, expected in ref.REFERENCE_FINGERPRINTS.items()
        if ref.versioned(d) and ref.dataset_fingerprint(d) != expected
    ]
    assert not problems, "feeds versionados diferentes da referência (editados por engano?): " + "; ".join(problems)


def test_every_feed_without_provenance_is_pinned() -> None:
    """Um feed sem PROVENANCE.json não é conferido pelo test_feed_validation (que compara as pastas
    construídas com a sua PROVENANCE): a única proteção é a impressão digital daqui. (Pastas em
    falta são do test_dataset_dir; "x"/"y" são os feeds falsos da fixture deste ficheiro.)"""
    unpinned = [
        d for d in config.DATASET_DIRS
        if dataset_dir(d).exists() and not (dataset_dir(d) / "PROVENANCE.json").exists()
        and d not in ref.REFERENCE_FINGERPRINTS
    ]
    assert not unpinned, f"feeds sem PROVENANCE e sem impressão digital em REFERENCE_FINGERPRINTS: {unpinned}"


def test_local_feeds_match_reference() -> None:
    """Feeds fora do git (Ep225 do Município): salta onde não existirem (CI) ou se mudaram de propósito."""
    local = [d for d in ref.REFERENCE_FINGERPRINTS if not ref.versioned(d)]
    if any(ref.dataset_fingerprint(d) is None for d in local):
        pytest.skip("feeds fora do git não disponíveis nesta máquina")
    current = {d: ref.dataset_fingerprint(d) for d in local}
    expected = {d: ref.REFERENCE_FINGERPRINTS[d] for d in local}
    if current != expected:
        pytest.skip(f"feeds locais mudaram - rever testes com valores fixos e atualizar: {current}")
