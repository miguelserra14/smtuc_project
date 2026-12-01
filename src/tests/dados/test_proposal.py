"""Propostas de rede SMTUC (N4.3/N4.4): gtfs_processing/proposal.py e o passo PROPOSTA do
build_feeds - operações, orçamento e regras de exequibilidade (terminal, cobertura, tempos, frota).
Feed sintético em memória (tabelas como as do build_feeds); escreve só em tmp_path."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from gtfs_processing.proposal import ProposalError, apply_proposal, parse_proposal
from tests.apoio.script_loader import load_script

MONDAY = "2026-11-09"
# S1..S3 a ~1 km umas das outras; S4 a ~170 m de S3.
LATS = {1: 40.200, 2: 40.209, 3: 40.218, 4: 40.2195}


def _table(header: str, *rows: str):
    cols = header.split(",")
    return cols, [dict(zip(cols, r.split(","))) for r in rows]


def _feed() -> dict:
    """Linha 6: 6a C1->C4 às 08:00 (10 min entre paragens), 6b C4->C1 às 09:00, 6s ao sábado.
    Linha 7: 7a C1->C2 às 08:00. Terminais: S1, S2 e S4. No dia útil há no máximo 2 viagens em curso."""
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
                            *(f"S{i},C{i},Paragem {i},{lat},-8.4" for i, lat in LATS.items())),
        "calendar.txt": _table("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date"),
        "calendar_dates.txt": _table("service_id,date,exception_type", "U,20261109,1", "SAB,20261114,1"),
    }


def _metro(*stops: int) -> pd.DataFrame:
    """Estações de metro em cima das paragens dadas."""
    return pd.DataFrame({"stop_lat": [LATS[s] for s in stops], "stop_lon": [-8.4] * len(stops)})


def _proposal(*ops: dict, name: str = "E9"):
    return parse_proposal({"nome": name, "descricao": "teste", "dia_orcamento": MONDAY, "metro": "metro/x",
                           "operacoes": list(ops)})


def _trip_times(feed: dict, trip: str) -> list[tuple[str, str]]:
    rows = [r for r in feed["stop_times.txt"][1] if r["trip_id"] == trip]
    return [(r["stop_id"], r["departure_time"]) for r in sorted(rows, key=lambda r: int(r["stop_sequence"]))]


def _reinforce(**change) -> dict:
    return {"op": "reforcar", "linha": "6", "modelo_origem": "C1", "modelo_partida": "08:00:00",
            "partidas": ["08:15:00"], "motivo": "mais viagens", **change}


SHORTEN_34 = {"op": "encurtar", "linha": "6", "remover_paragens": ["C3", "C4"], "motivo": "x"}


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
    rec = apply_proposal(feed, _proposal({"op": "cortar", "linha": "6", "motivo": "a par do metro"}), _metro(1, 2, 3, 4))
    assert {r["trip_id"] for r in feed["trips.txt"][1]} == {"7a"}
    assert {r["trip_id"] for r in feed["stop_times.txt"][1]} == {"7a"}
    op = rec["operacoes"][0]
    assert (op["viagens"], op["viagens_no_dia"], op["horas_retiradas_no_dia"]) == (3, 2, 1.0)  # 2 x 30 min; o sábado não conta
    assert rec["orcamento"]["saldo"] == 1.0


def test_cut_refuses_to_leave_stops_without_service_far_from_the_metro() -> None:
    # sem metro: S3 e S4 ficavam sem nada; com metro só em S3/S4, S1 perde 2 e só lhe fica 1 (a 7a)
    for metro in (None, _metro(3, 4)):
        with pytest.raises(ProposalError, match="cobertura"):
            apply_proposal(_feed(), _proposal({"op": "cortar", "linha": "6", "motivo": "x"}), metro)


def test_shorten_drops_an_end_of_each_trip_and_keeps_the_other_times() -> None:
    feed = _feed()
    rec = apply_proposal(feed, _proposal(SHORTEN_34), _metro(3, 4))
    assert _trip_times(feed, "6a") == [("S1", "08:00:00"), ("S2", "08:10:00")]  # fim cortado
    assert _trip_times(feed, "6b") == [("S2", "09:20:00"), ("S1", "09:30:00")]  # início cortado
    op = rec["operacoes"][0]
    assert (op["viagens"], op["viagens_no_dia"], op["passagens_removidas"]) == (3, 2, 6)
    assert op["horas_retiradas_no_dia"] == pytest.approx(40 / 60, abs=1e-4)  # 20 min em cada uma das 2 do dia útil
    assert op["novos_terminais"] == {"Paragem 2 (S2)": 0}
    assert rec["exequibilidade"]["paragens_que_perdem_passagens"] == 2


@pytest.mark.parametrize("codes, message", [
    (["C2"], "não são uma ponta"),
    (["C2", "C3", "C4"], "menos de 2 paragens"),
])
def test_shorten_refuses_the_middle_and_too_short_trips(codes, message) -> None:
    with pytest.raises(ProposalError, match=message):
        apply_proposal(_feed(), _proposal({"op": "encurtar", "linha": "6", "remover_paragens": codes, "motivo": "x"}), _metro(1, 2, 3, 4))


def test_shorten_must_end_at_or_near_an_existing_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    import config

    only_4 = {"op": "encurtar", "linha": "6", "remover_paragens": ["C4"], "motivo": "x"}
    rec = apply_proposal(_feed(), _proposal(only_4), _metro(4))  # S3 fica a ~170 m do terminal S4
    assert 150 < rec["operacoes"][0]["novos_terminais"]["Paragem 3 (S3)"] < 200
    monkeypatch.setattr(config, "PROPOSAL_TERMINAL_RADIUS_M", 100.0)
    with pytest.raises(ProposalError, match="terminal mais próximo"):
        apply_proposal(_feed(), _proposal(only_4), _metro(4))


def test_reinforce_copies_the_model_trip_and_must_fit_the_budget() -> None:
    with pytest.raises(ProposalError, match="orçamento"):
        apply_proposal(_feed(), _proposal(_reinforce(partidas=["08:15:00", "08:45:00"])))
    feed = _feed()
    rec = apply_proposal(feed, _proposal({"op": "cortar", "linha": "7", "motivo": "x"},
                                         {"op": "encurtar", "linha": "6", "remover_paragens": ["C4"], "motivo": "x"},
                                         _reinforce()), _metro(1, 2, 4))
    new = [r for r in feed["trips.txt"][1] if r["trip_id"] == "E9-6-1"]
    assert new and new[0]["service_id"] == "U" and new[0]["block_id"] == ""
    # o modelo já vinha encurtado (C4 removida): a cópia tem os tempos do modelo + 15 min
    assert _trip_times(feed, "E9-6-1") == [("S1", "08:15:00"), ("S2", "08:25:00"), ("S3", "08:35:00")]
    b = rec["orcamento"]
    assert b["autocarros_hora_acrescentados"] == pytest.approx(20 / 60, abs=1e-4)
    assert b["autocarros_hora_retirados"] == pytest.approx(10 / 60 + 20 / 60, abs=1e-4)  # 7a + 2 x 10 min
    assert rec["exequibilidade"]["maximo_em_curso"]["depois"] <= rec["exequibilidade"]["maximo_em_curso"]["antes"]


@pytest.mark.parametrize("change, message", [
    ({"modelo_partida": "08:05:00"}, "0 viagens-modelo"),
    ({"partidas": ["08:00:00"]}, "já há uma viagem"),
    ({"partidas": ["09:30:00"]}, "outra altura do dia"),
    ({"modelo_origem": "C99"}, "stop_code desconhecidos"),
    ({"linha": "99"}, "não existe"),
])
def test_reinforce_refuses_a_missing_model_a_repeated_departure_or_other_running_times(change, message) -> None:
    with pytest.raises(ProposalError, match=message):
        apply_proposal(_feed(), _proposal({"op": "cortar", "linha": "7", "motivo": "x"}, _reinforce(**change)), _metro(1, 2))


def test_reinforce_needs_a_free_bus_at_that_time() -> None:
    # cortar a 7 só liberta um autocarro das 08:00 às 08:10; duas viagens novas às 08:10 e 08:20 com a
    # 6a ainda a correr davam 3 em curso às 08:20 (o horário tinha no máximo 2)
    with pytest.raises(ProposalError, match="frota"):
        apply_proposal(_feed(), _proposal({"op": "cortar", "linha": "7", "motivo": "x"},
                                          _reinforce(partidas=["08:10:00", "08:20:00"])), _metro(1, 2))


def test_budget_day_outside_the_feed_period_is_refused() -> None:
    p = parse_proposal({"nome": "E9", "descricao": "", "dia_orcamento": "2027-01-04", "metro": "metro/x",
                        "operacoes": [{"op": "cortar", "linha": "7", "motivo": "x"}]})
    with pytest.raises(ProposalError, match="dia_orcamento"):
        apply_proposal(_feed(), p)


def test_build_step_records_the_file_hash_and_checks_the_name_and_metro(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bf = load_script("build_feeds")
    monkeypatch.setattr(bf, "PROPOSALS_DIR", tmp_path / "propostas")
    monkeypatch.setattr(bf, "GTFS_DIR", tmp_path / "gtfs")
    metro = tmp_path / "gtfs" / "metro" / "x"
    metro.mkdir(parents=True)
    (metro / "PROVENANCE.json").write_text("{}", encoding="utf-8")
    (metro / "stops.txt").write_text(f"stop_id,stop_lat,stop_lon\nM1,{LATS[1]},-8.4\nM2,{LATS[2]},-8.4\n", encoding="utf-8")
    (tmp_path / "propostas").mkdir()
    body = {"nome": "E9", "descricao": "teste", "dia_orcamento": MONDAY, "metro": "metro/x",
            "operacoes": [{"op": "cortar", "linha": "7", "motivo": "x"}]}
    (tmp_path / "propostas" / "E9.json").write_text(json.dumps(body), encoding="utf-8")
    rec = bf.apply_proposal_file("E9")(_feed())
    assert rec["passo"].startswith("PROPOSTA") and len(rec["sha256"]) == 64 and rec["ficheiro"] == "data/propostas/E9.json"
    assert len(rec["exequibilidade"]["metro_stops_sha256"]) == 64
    (tmp_path / "propostas" / "E8.json").write_text(json.dumps(body), encoding="utf-8")  # nome errado lá dentro
    with pytest.raises(bf.BuildError, match="nome="):
        bf.apply_proposal_file("E8")(copy.deepcopy(_feed()))
    (tmp_path / "propostas" / "E9.json").write_text(json.dumps({**body, "metro": "metro/nao_existe"}), encoding="utf-8")
    with pytest.raises(bf.BuildError, match="metro de referência"):
        bf.apply_proposal_file("E9")(_feed())
    b = bf.proposal_build("E9", "teste")
    assert b.target == "smtuc/proposta_e9_ep225" and not b.versionado and b.raw == bf.SMTUC_EP225_RAW
