"""Peças pequenas partilhadas pelos testes que usam feeds GTFS (reais ou sintéticos)."""

from __future__ import annotations

from pathlib import Path

import pytest

ESSENTIAL_FILES = ("routes.txt", "trips.txt", "stops.txt", "stop_times.txt")


def require_dataset(dataset: str) -> Path:
    """Pasta do dataset lógico (`gtfs.dataset_dir`); SALTA o teste se faltar algum ficheiro essencial
    (num clone sem os .txt fora do git, por exemplo)."""
    from gtfs_processing.gtfs import dataset_dir

    folder = dataset_dir(dataset)
    if not folder.exists() or any(not (folder / name).exists() for name in ESSENTIAL_FILES):
        pytest.skip(f"Dataset GTFS inválido/incompleto: {folder}")
    return folder


def hhmm_to_s(hhmm: str) -> int:
    """"08:05" -> 29100 (segundos desde a meia-noite), para escrever horários sintéticos à mão."""
    h, m = map(int, hhmm.split(":"))
    return h * 3600 + m * 60
