"""Propostas de rede SMTUC (N4.3, secção 4 "para onde mandar os autocarros"; HIPOTÉTICO).

Uma proposta é um ficheiro declarativo `data/propostas/E<n>.json` aplicado por
`scripts/build_feeds.py` (passo PROPOSTA) ao GTFS SMTUC, numa pasta nova. Nunca é um horário
oficial. Três operações (decisão do utilizador, 2026-11-28), todas com os tempos do PRÓPRIO
horário (nada de tempos inventados):

- `encurtar`: as viagens da linha deixam de fazer um troço numa das pontas (o que corre a par do
  metro). `remover_paragens` = stop_codes; em cada viagem que lá passa essas paragens têm de ser um
  início ou um fim contínuo da viagem (cortar a meio partiria o percurso: erro) e ficam pelo menos
  duas paragens. As restantes passagens ficam como estavam.
- `cortar`: a linha deixa de existir (todas as viagens, todos os dias).
- `reforcar`: viagens novas iguais a uma viagem-modelo da linha (mesmas paragens, mesmos tempos
  entre paragens, mesmo serviço = mesmos dias), a partir das horas `partidas`. O modelo é a viagem
  da linha que parte de `modelo_origem` (stop_code) às `modelo_partida` no dia do orçamento (tem de
  haver exatamente uma). Serve também o 2.º autocarro da 54.

Orçamento (decisão do utilizador): no `dia_orcamento`, os autocarros·hora ACRESCENTADOS (viagens
novas) não podem passar os RETIRADOS (viagens cortadas + troços encurtados). Autocarros·hora de uma
viagem = última chegada - primeira partida. Fora disso a proposta é recusada.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from gtfs_processing.gtfs_probe import active_service_ids
from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss, series_hhmmss_to_seconds

Table = tuple[list[str], list[dict[str, str]]]

_TOP_KEYS = {"nome", "descricao", "dia_orcamento", "operacoes"}
_OP_KEYS = {
    "encurtar": {"op", "linha", "remover_paragens", "motivo"},
    "cortar": {"op", "linha", "motivo"},
    "reforcar": {"op", "linha", "modelo_origem", "modelo_partida", "partidas", "motivo"},
}


class ProposalError(ValueError):
    pass


@dataclass(frozen=True)
class Proposal:
    nome: str
    descricao: str
    dia_orcamento: date
    operacoes: tuple[dict, ...]
    sha256: str = ""


def parse_proposal(data: dict, sha256: str = "") -> Proposal:
    """Valida a estrutura (chaves a mais ou a menos são erro, para uma gralha não passar calada)."""
    if not isinstance(data, dict) or set(data) != _TOP_KEYS:
        raise ProposalError(f"a proposta tem de ter exatamente as chaves {sorted(_TOP_KEYS)}")
    try:
        day = date.fromisoformat(str(data["dia_orcamento"]))
    except ValueError as exc:
        raise ProposalError(f"dia_orcamento inválido: {data['dia_orcamento']!r}") from exc
    ops = data["operacoes"]
    if not isinstance(ops, list) or not ops:
        raise ProposalError("operacoes tem de ser uma lista não vazia")
    for i, op in enumerate(ops, 1):
        kind = op.get("op") if isinstance(op, dict) else None
        if kind not in _OP_KEYS:
            raise ProposalError(f"operação {i}: op {kind!r} desconhecida (válidas: {sorted(_OP_KEYS)})")
        if set(op) != _OP_KEYS[kind]:
            raise ProposalError(f"operação {i} ({kind}): chaves {sorted(op)} != {sorted(_OP_KEYS[kind])}")
        if not str(op["motivo"]).strip():
            raise ProposalError(f"operação {i} ({kind}): falta o motivo")
        if kind == "encurtar" and not op["remover_paragens"]:
            raise ProposalError(f"operação {i} (encurtar): remover_paragens vazio")
        if kind == "reforcar" and not op["partidas"]:
            raise ProposalError(f"operação {i} (reforcar): partidas vazio")
    return Proposal(str(data["nome"]), str(data["descricao"]), day, tuple(ops), sha256)


def load_proposal(path: Path | str) -> Proposal:
    raw = Path(path).read_bytes()
    return parse_proposal(json.loads(raw.decode("utf-8")), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest())


# --------------------------------------------------------------------------- tabelas


def _frame(feed: dict[str, Table], name: str) -> pd.DataFrame:
    cols, rows = feed.get(name, ([], []))
    return pd.DataFrame(rows, columns=cols, dtype=str).fillna("")


def _put(feed: dict[str, Table], name: str, df: pd.DataFrame) -> None:
    feed[name] = (list(df.columns), df.to_dict("records"))


def _durations_h(st: pd.DataFrame) -> pd.Series:
    """Autocarros·hora de cada viagem: última chegada - primeira partida."""
    arr = series_hhmmss_to_seconds(st["arrival_time"], "chegada")
    dep = series_hhmmss_to_seconds(st["departure_time"], "partida")
    g = pd.DataFrame({"trip_id": st["trip_id"], "arr": arr, "dep": dep}).groupby("trip_id")
    return (g["arr"].max() - g["dep"].min()) / 3600.0


def _line_trips(trips: pd.DataFrame, routes: pd.DataFrame, line: str) -> pd.Series:
    route_ids = set(routes.loc[routes["route_short_name"] == str(line), "route_id"])
    if not route_ids:
        raise ProposalError(f"linha {line!r} não existe no feed (route_short_name)")
    return trips["route_id"].isin(route_ids)


def _ordered(st: pd.DataFrame) -> pd.DataFrame:
    return st.assign(_seq=pd.to_numeric(st["stop_sequence"])).sort_values(["trip_id", "_seq"], kind="mergesort")


# --------------------------------------------------------------------------- aplicar


def apply_proposal(feed: dict[str, Table], proposal: Proposal) -> dict:
    """Aplica `proposal` a `feed` (nome do ficheiro -> tabela, alterado no lugar) e devolve o
    registo para o PROVENANCE (operações com contagens e horas, orçamento). Levanta ProposalError
    se uma operação não se aplicar ao feed ou se o orçamento não fechar."""
    trips, st = _frame(feed, "trips.txt"), _frame(feed, "stop_times.txt")
    routes, stops = _frame(feed, "routes.txt"), _frame(feed, "stops.txt")
    freq = _frame(feed, "frequencies.txt")
    calendar = SimpleNamespace(trips=trips, calendar=_frame(feed, "calendar.txt"),
                               calendar_dates=_frame(feed, "calendar_dates.txt"))
    try:
        active = active_service_ids(calendar, proposal.dia_orcamento)
    except ValueError as exc:
        raise ProposalError(f"dia_orcamento {proposal.dia_orcamento}: {exc}") from exc
    code_to_id = dict(zip(stops["stop_code"], stops["stop_id"])) if "stop_code" in stops.columns else {}
    id_to_name = dict(zip(stops["stop_id"], stops["stop_name"])) if "stop_name" in stops.columns else {}

    def stop_ids(codes) -> set[str]:
        unknown = [c for c in map(str, codes) if c not in code_to_id]
        if unknown:
            raise ProposalError(f"stop_code desconhecidos: {unknown}")
        return {code_to_id[str(c)] for c in codes}

    def day_hours(trip_ids) -> float:
        on_day = trips.loc[trips["trip_id"].isin(trip_ids) & trips["service_id"].isin(active), "trip_id"]
        return float(_durations_h(st[st["trip_id"].isin(on_day)]).sum()) if len(on_day) else 0.0

    def touched_frequencies(trip_ids) -> None:
        if not freq.empty and freq["trip_id"].isin(trip_ids).any():
            raise ProposalError("viagens com frequencies.txt não são suportadas")

    report, removed_h, added_h, new_k = [], 0.0, 0.0, 0
    for i, op in enumerate(proposal.operacoes, 1):
        kind, line = op["op"], str(op["linha"])
        where = f"operação {i} ({kind} {line})"
        mask = _line_trips(trips, routes, line)
        line_ids = set(trips.loc[mask, "trip_id"])
        if not line_ids:
            raise ProposalError(f"{where}: a linha não tem viagens")
        if kind == "cortar":
            touched_frequencies(line_ids)
            h = day_hours(line_ids)
            n_day = int((mask & trips["service_id"].isin(active)).sum())
            trips = trips[~mask]
            st = st[~st["trip_id"].isin(line_ids)]
            removed_h += h
            report.append({"op": kind, "linha": line, "viagens": len(line_ids), "viagens_no_dia": n_day,
                           "horas_retiradas_no_dia": round(h, 4), "motivo": op["motivo"]})
        elif kind == "encurtar":
            cut = stop_ids(op["remover_paragens"])
            ordered = _ordered(st[st["trip_id"].isin(line_ids)])
            ordered = ordered.assign(_cut=ordered["stop_id"].isin(cut))
            drop_idx, changed = [], []
            for trip_id, grp in ordered.groupby("trip_id", sort=False):
                flags = grp["_cut"].tolist()
                k = sum(flags)
                if not k:
                    continue
                if flags[:k] != [True] * k and flags[-k:] != [True] * k:
                    raise ProposalError(f"{where}: na viagem {trip_id} as paragens a remover não são uma ponta da viagem")
                if len(flags) - k < 2:
                    raise ProposalError(f"{where}: a viagem {trip_id} ficava com menos de 2 paragens (usa cortar)")
                drop_idx += grp.index[grp["_cut"]].tolist()
                changed.append(trip_id)
            if not changed:
                raise ProposalError(f"{where}: nenhuma viagem da linha passa nessas paragens")
            touched_frequencies(changed)
            before = day_hours(changed)
            st = st.drop(index=drop_idx)
            h = before - day_hours(changed)
            removed_h += h
            n_day = int(trips.loc[trips["trip_id"].isin(changed), "service_id"].isin(active).sum())
            report.append({"op": kind, "linha": line, "paragens_removidas": sorted(map(str, op["remover_paragens"])),
                           "viagens": len(changed), "viagens_no_dia": n_day, "passagens_removidas": len(drop_idx),
                           "horas_retiradas_no_dia": round(h, 4), "motivo": op["motivo"]})
        else:  # reforcar
            origin = stop_ids([op["modelo_origem"]]).pop()
            ordered = _ordered(st[st["trip_id"].isin(trips.loc[mask & trips["service_id"].isin(active), "trip_id"])])
            first = ordered.groupby("trip_id", sort=False).head(1)
            want = hhmmss_to_seconds(str(op["modelo_partida"]))
            first_dep = series_hhmmss_to_seconds(first["departure_time"], "partida")
            match = first[(first["stop_id"] == origin) & (first_dep == want)]
            if len(match) != 1:
                raise ProposalError(f"{where}: {len(match)} viagens-modelo a partir de {op['modelo_origem']} às "
                                    f"{op['modelo_partida']} no dia do orçamento (esperada 1)")
            model_id = match["trip_id"].iloc[0]
            touched_frequencies([model_id])
            model_trip = trips[trips["trip_id"] == model_id].iloc[0]
            model_st = st[st["trip_id"] == model_id]
            same = first[first["stop_id"] == origin]
            existing = set(series_hhmmss_to_seconds(same["departure_time"], "partida"))
            new_trips, new_st = [], []
            for dep in op["partidas"]:
                t = hhmmss_to_seconds(str(dep))
                if t in existing:
                    raise ProposalError(f"{where}: já há uma viagem da linha a partir de {op['modelo_origem']} às {dep}")
                existing.add(t)
                new_k += 1
                trip_id = f"{proposal.nome}-{line}-{new_k}"
                if trip_id in set(trips["trip_id"]):
                    raise ProposalError(f"{where}: trip_id {trip_id} já existe")
                row = model_trip.copy()
                row["trip_id"] = trip_id
                if "block_id" in row.index:
                    row["block_id"] = ""
                new_trips.append(row)
                shift = t - want
                times = model_st.copy()
                times["trip_id"] = trip_id
                for col in ("arrival_time", "departure_time"):
                    times[col] = [seconds_to_hhmmss(s + shift) for s in series_hhmmss_to_seconds(model_st[col], col)]
                new_st.append(times)
            trips = pd.concat([trips, pd.DataFrame(new_trips)], ignore_index=True)
            st = pd.concat([st, *new_st], ignore_index=True)
            h = float(_durations_h(pd.concat(new_st)).sum())
            added_h += h
            report.append({"op": kind, "linha": line, "modelo": model_id,
                           "modelo_origem": f"{op['modelo_origem']} ({id_to_name.get(origin, origin)})",
                           "modelo_partida": str(op["modelo_partida"]), "viagens_novas": len(op["partidas"]),
                           "servico": model_trip["service_id"], "horas_acrescentadas_no_dia": round(h, 4),
                           "motivo": op["motivo"]})

    budget = {"dia": proposal.dia_orcamento.isoformat(), "autocarros_hora_retirados": round(removed_h, 4),
              "autocarros_hora_acrescentados": round(added_h, 4), "saldo": round(removed_h - added_h, 4)}
    if added_h > removed_h + 1e-9:
        raise ProposalError(f"orçamento: acrescenta {added_h:.2f} autocarros·hora e só retira {removed_h:.2f} "
                            f"em {proposal.dia_orcamento} (tem de acrescentar <= retirar)")
    _put(feed, "trips.txt", trips)
    _put(feed, "stop_times.txt", st.drop(columns=[c for c in ("_seq", "_cut") if c in st.columns]))
    return {"proposta": proposal.nome, "descricao": proposal.descricao, "operacoes": report, "orcamento": budget}
