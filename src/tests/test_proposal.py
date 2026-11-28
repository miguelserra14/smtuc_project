"""Propostas de rede SMTUC (N4.3): gtfs_processing/proposal.py e o passo PROPOSTA do build_feeds.
Feed sintético em memória (tabelas como as do build_feeds); escreve só em tmp_path."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from gtfs_processing.proposal import ProposalError, apply_proposal, parse_proposal
from tests.script_loader import load_script

MONDAY = "2026-11-09"


def _table(header: str, *rows: str):
    cols = header.split(",")
    return cols, [dict(zip(cols, r.split(","))) for r in rows]


def _feed() -> dict:
    """Linha 6: 6a C1->C4 às 08:00 (10 min entre paragens), 6b C4->C1 às 09:00, 6s ao sábado.
    Linha 7: 7a C1->C2 às 08:00."""
    st = []
    for trip, order, start in (("6a", "1234", 8), ("6b", "4321", 9), ("6s", "1234", 8)):
        for k, s in enumerate(order):
            t = f"{start:02d}:{10 * k:02d}:00"
            st.append(f"{trip},{t},{t},S{s},{k + 1}")
    st += ["7a,08:00:00,08:00:00,S1,1", "7a,08:10:00,08:10:00,S2,2"]
    return {
        "routes.txt": _table("route_id,route_short_name", "r6,6", "r7,7"),
        "trips.txt": _table("route_id,service_id,trip_id,block_id", "r6,U,6a,B1", "r6,U,6b,B1", "r6,SAB,6s,B2", "r7,U,7a,B3"),
        "stop_times.txt": _table("trip_id,arrival_time,departure_time,stop_id,stop_sequence", *st),
        "stops.txt": _table("stop_id,stop_code,stop_name,stop_lat,stop_lon",
                            *(f"S{i},C{i},Paragem {i},40.2,-8.4" for i in range(1, 5))),
        "calendar.txt": _table("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date"),
        "calendar_dates.txt": _table("service_id,date,exception_type", "U,20261109,1", "SAB,20261114,1"),
    }


def _proposal(*ops: dict, name: str = "E9"):
    return parse_proposal({"nome": name, "descricao": "teste", "dia_orcamento": MONDAY, "operacoes": list(ops)})


def _trip_times(feed: dict, trip: str) -> list[tuple[str, str]]:
    rows = [r for r in feed["stop_times.txt"][1] if r["trip_id"] == trip]
    return [(r["stop_id"], r["departure_time"]) for r in sorted(rows, key=lambda r: int(r["stop_sequence"]))]


def test_parse_refuses_typos_and_missing_reasons() -> None:
    with pytest.raises(ProposalError, match="chaves"):
        _proposal({"op": "cortar", "linha": "6", "motivo": "x", "linhas": "7"})
    with pytest.raises(ProposalError, match="motivo"):
        _proposal({"op": "cortar", "linha": "6", "motivo": " "})
    with pytest.raises(ProposalError, match="desconhecida"):
        _proposal({"op": "apagar", "linha": "6", "motivo": "x"})
    with pytest.raises(ProposalError, match="exatamente"):
        parse_proposal({"nome": "E1", "operacoes": []})


def test_cut_removes_every_trip_and_counts_only_the_budget_day() -> None:
    feed = _feed()
    rec = apply_proposal(feed, _proposal({"op": "cortar", "linha": "6", "motivo": "a par do metro"}))
    assert {r["trip_id"] for r in feed["trips.txt"][1]} == {"7a"}
    assert {r["trip_id"] for r in feed["stop_times.txt"][1]} == {"7a"}
    op = rec["operacoes"][0]
    assert (op["viagens"], op["viagens_no_dia"], op["horas_retiradas_no_dia"]) == (3, 2, 1.0)  # 2 x 30 min; o sábado não conta
    assert rec["orcamento"]["saldo"] == 1.0


def test_shorten_drops_an_end_of_each_trip_and_keeps_the_other_times() -> None:
    feed = _feed()
    rec = apply_proposal(feed, _proposal({"op": "encurtar", "linha": "6", "remover_paragens": ["C3", "C4"], "motivo": "x"}))
    assert _trip_times(feed, "6a") == [("S1", "08:00:00"), ("S2", "08:10:00")]  # fim cortado
    assert _trip_times(feed, "6b") == [("S2", "09:20:00"), ("S1", "09:30:00")]  # início cortado
    op = rec["operacoes"][0]
    assert (op["viagens"], op["viagens_no_dia"], op["passagens_removidas"]) == (3, 2, 6)
    assert op["horas_retiradas_no_dia"] == pytest.approx(40 / 60, abs=1e-4)  # 20 min em cada uma das 2 do dia útil


@pytest.mark.parametrize("codes, message", [
    (["C2"], "não são uma ponta"),
    (["C2", "C3", "C4"], "menos de 2 paragens"),
])
def test_shorten_refuses_the_middle_and_too_short_trips(codes, message) -> None:
    with pytest.raises(ProposalError, match=message):
        apply_proposal(_feed(), _proposal({"op": "encurtar", "linha": "6", "remover_paragens": codes, "motivo": "x"}))


def test_reinforce_copies_the_model_trip_and_must_fit_the_budget() -> None:
    reinforce = {"op": "reforcar", "linha": "6", "modelo_origem": "C1", "modelo_partida": "08:00:00",
                 "partidas": ["08:15:00", "24:05:00"], "motivo": "mais viagens"}
    with pytest.raises(ProposalError, match="orçamento"):
        apply_proposal(_feed(), _proposal(reinforce))
    feed = _feed()
    rec = apply_proposal(feed, _proposal({"op": "cortar", "linha": "7", "motivo": "x"},
                                         {"op": "encurtar", "linha": "6", "remover_paragens": ["C4"], "motivo": "x"},
                                         {**reinforce, "partidas": ["08:15:00"]}))
    new = [r for r in feed["trips.txt"][1] if r["trip_id"] == "E9-6-1"]
    assert new and new[0]["service_id"] == "U" and new[0]["block_id"] == ""
    # o modelo já vinha encurtado (C4 removida): a cópia tem os tempos do modelo + 15 min
    assert _trip_times(feed, "E9-6-1") == [("S1", "08:15:00"), ("S2", "08:25:00"), ("S3", "08:35:00")]
    b = rec["orcamento"]
    assert b["autocarros_hora_acrescentados"] == pytest.approx(20 / 60, abs=1e-4)
    assert b["autocarros_hora_retirados"] == pytest.approx(10 / 60 + 20 / 60, abs=1e-4)  # 7a + 2 x 10 min


@pytest.mark.parametrize("change, message", [
    ({"modelo_partida": "08:05:00"}, "0 viagens-modelo"),
    ({"partidas": ["08:00:00"]}, "já há uma viagem"),
    ({"modelo_origem": "C99"}, "stop_code desconhecidos"),
    ({"linha": "99"}, "não existe"),
])
def test_reinforce_refuses_a_missing_model_or_a_repeated_departure(change, message) -> None:
    op = {"op": "reforcar", "linha": "6", "modelo_origem": "C1", "modelo_partida": "08:00:00",
          "partidas": ["08:15:00"], "motivo": "x", **change}
    with pytest.raises(ProposalError, match=message):
        apply_proposal(_feed(), _proposal({"op": "cortar", "linha": "7", "motivo": "x"}, op))


def test_budget_day_outside_the_feed_period_is_refused() -> None:
    p = parse_proposal({"nome": "E9", "descricao": "", "dia_orcamento": "2027-01-04",
                        "operacoes": [{"op": "cortar", "linha": "7", "motivo": "x"}]})
    with pytest.raises(ProposalError, match="dia_orcamento"):
        apply_proposal(_feed(), p)


def test_build_step_records_the_file_hash_and_checks_the_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bf = load_script("build_feeds")
    monkeypatch.setattr(bf, "PROPOSALS_DIR", tmp_path)
    body = {"nome": "E9", "descricao": "teste", "dia_orcamento": MONDAY,
            "operacoes": [{"op": "cortar", "linha": "7", "motivo": "x"}]}
    (tmp_path / "E9.json").write_text(json.dumps(body), encoding="utf-8")
    feed = _feed()
    rec = bf.apply_proposal_file("E9")(feed)
    assert rec["passo"].startswith("PROPOSTA") and len(rec["sha256"]) == 64 and rec["ficheiro"] == "data/propostas/E9.json"
    (tmp_path / "E8.json").write_text(json.dumps(body), encoding="utf-8")  # nome errado lá dentro
    with pytest.raises(bf.BuildError, match="nome="):
        bf.apply_proposal_file("E8")(copy.deepcopy(_feed()))
    b = bf.proposal_build("E9", "teste")
    assert b.target == "smtuc/proposta_e9_ep225" and not b.versionado and b.raw == bf.SMTUC_EP225_RAW
    assert date.fromisoformat(MONDAY).weekday() == 0
