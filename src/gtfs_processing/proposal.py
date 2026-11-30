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

Exequibilidade (N4.4, pedido do utilizador: nada de linhas "tracejadas" nem tempos impossíveis);
cada regra recusa a proposta e fica registada no PROVENANCE:
- terminal: uma viagem encurtada tem de acabar/começar num terminal que já existe no horário (a
  primeira ou a última paragem de alguma viagem) ou a <= PROPOSAL_TERMINAL_RADIUS_M de um - é onde
  um autocarro consegue dar a volta;
- cobertura: no dia do orçamento nenhuma paragem perde mais passagens do que as que lhe ficam,
  exceto se tiver uma estação de metro a <= WALK_SPEED_M_MIN x SPATIAL_OVERLAP_WALK_MIN (a mesma
  regra do "a par do metro"); cortar uma linha que é a única de uma paragem longe do metro é recusado;
- tempos: uma viagem de reforço só copia um modelo que parta a <= PROPOSAL_MODEL_WINDOW_MIN da
  hora nova (os tempos de percurso são os dessa altura do dia, com o trânsito dessa altura);
- frota: o máximo de viagens em curso ao mesmo tempo no dia do orçamento (autocarros na estrada
  na hora de ponta) não pode subir - uma viagem nova só cabe onde um corte libertou um autocarro.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from gtfs_processing.geo import haversine_m
from gtfs_processing.gtfs_probe import active_service_ids
from gtfs_processing.timeutil import hhmmss_to_seconds, seconds_to_hhmmss, series_hhmmss_to_seconds

Table = tuple[list[str], list[dict[str, str]]]

_TOP_KEYS = {"nome", "descricao", "dia_orcamento", "metro", "operacoes"}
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
    metro: str = ""   # pasta do metro de referência (relativa a data/gtfs/) para a regra da cobertura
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
    return Proposal(str(data["nome"]), str(data["descricao"]), day, tuple(ops), str(data["metro"]), sha256)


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


def _peak_in_service(trips: pd.DataFrame, st: pd.DataFrame, active: set[str]) -> tuple[int, str]:
    """Máximo de viagens em curso ao mesmo tempo no dia (primeira partida .. última chegada de cada
    viagem ativa) e a hora em que acontece pela primeira vez."""
    on_day = st[st["trip_id"].isin(trips.loc[trips["service_id"].isin(active), "trip_id"])]
    if on_day.empty:
        return 0, ""
    dep = series_hhmmss_to_seconds(on_day["departure_time"], "partida").groupby(on_day["trip_id"]).min()
    arr = series_hhmmss_to_seconds(on_day["arrival_time"], "chegada").groupby(on_day["trip_id"]).max()
    events = pd.concat([pd.Series(1, index=dep.to_numpy()), pd.Series(-1, index=arr.to_numpy())])
    events = events.groupby(level=0).sum().sort_index()  # na mesma hora, quem chega liberta o autocarro
    running = events.cumsum()
    return int(running.max()), seconds_to_hhmmss(int(running.idxmax()))


def fleet_peaks(before: tuple[pd.DataFrame, pd.DataFrame, set[str]],
                after: tuple[pd.DataFrame, pd.DataFrame, set[str]]) -> dict:
    """`maximo_em_curso` do PROVENANCE (regra da frota do build, `_peak_in_service`) para dois
    horários dados como (trips, stop_times, service_ids ativos no dia). Para pastas antigas cujo
    PROVENANCE não o tenha - a regra é a mesma, não uma cópia."""
    pb, pa = _peak_in_service(*before), _peak_in_service(*after)
    return {"antes": pb[0], "antes_as": pb[1], "depois": pa[0], "depois_as": pa[1]}


def provenance_budget(folder: Path | str) -> dict | None:
    """Orçamento e frota de uma pasta construída por uma proposta, lidos do PROVENANCE.json (passo
    PROPOSTA): {"dia", "autocarros_hora_retirados", "autocarros_hora_acrescentados", "saldo",
    "maximo_em_curso"} - "maximo_em_curso" é None se o PROVENANCE não o tiver (ver `fleet_peaks`).
    None se a pasta não tiver PROVENANCE ou não vier de uma proposta."""
    path = Path(folder) / "PROVENANCE.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    step = next((s for s in data.get("transformacoes", []) if isinstance(s, dict) and "orcamento" in s), None)
    if step is None:
        return None
    budget = dict(step["orcamento"])
    budget["maximo_em_curso"] = (step.get("exequibilidade") or {}).get("maximo_em_curso")
    return budget


def _passages(trips: pd.DataFrame, st: pd.DataFrame, active: set[str]) -> pd.Series:
    on_day = st[st["trip_id"].isin(trips.loc[trips["service_id"].isin(active), "trip_id"])]
    return on_day.groupby("stop_id")["trip_id"].nunique()


def _ordered(st: pd.DataFrame) -> pd.DataFrame:
    return st.assign(_seq=pd.to_numeric(st["stop_sequence"])).sort_values(["trip_id", "_seq"], kind="mergesort")


# --------------------------------------------------------------------------- aplicar


def apply_proposal(feed: dict[str, Table], proposal: Proposal, metro_stops: pd.DataFrame | None = None) -> dict:
    """Aplica `proposal` a `feed` (nome do ficheiro -> tabela, alterado no lugar) e devolve o
    registo para o PROVENANCE (operações com contagens e horas, orçamento, exequibilidade). Levanta
    ProposalError se uma operação não se aplicar ao feed, se o orçamento não fechar ou se uma regra
    de exequibilidade falhar. `metro_stops` (stop_lat, stop_lon) = estações do metro de referência
    para a regra da cobertura (None: nenhuma paragem conta como servida pelo metro)."""
    from config import (PROPOSAL_MODEL_WINDOW_MIN, PROPOSAL_TERMINAL_RADIUS_M, SPATIAL_OVERLAP_WALK_MIN,
                        WALK_SPEED_M_MIN)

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
    coords = stops.set_index("stop_id")[["stop_lat", "stop_lon"]].apply(pd.to_numeric, errors="coerce")
    ordered_all = _ordered(st)
    terminal_ids = sorted(set(ordered_all.groupby("trip_id").head(1)["stop_id"]) | set(ordered_all.groupby("trip_id").tail(1)["stop_id"]))
    term_xy = coords.reindex(terminal_ids).dropna()
    trips0, st0 = trips, st
    peak_before = _peak_in_service(trips, st, active)

    def nearest_terminal_m(stop_id: str) -> float:
        if stop_id in set(terminal_ids):
            return 0.0
        lat, lon = coords.loc[stop_id]
        return float(haversine_m(lat, lon, term_xy["stop_lat"].to_numpy(), term_xy["stop_lon"].to_numpy()).min())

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
            drop_idx, changed, new_ends = [], [], {}
            for trip_id, grp in ordered.groupby("trip_id", sort=False):
                flags = grp["_cut"].tolist()
                k = sum(flags)
                if not k:
                    continue
                if flags[:k] != [True] * k and flags[-k:] != [True] * k:
                    raise ProposalError(f"{where}: na viagem {trip_id} as paragens a remover não são uma ponta da viagem")
                if len(flags) - k < 2:
                    raise ProposalError(f"{where}: a viagem {trip_id} ficava com menos de 2 paragens (usa cortar)")
                end = grp["stop_id"].iloc[k] if flags[:k] == [True] * k else grp["stop_id"].iloc[-k - 1]
                if end not in new_ends:
                    new_ends[end] = nearest_terminal_m(end)
                    if new_ends[end] > PROPOSAL_TERMINAL_RADIUS_M:
                        raise ProposalError(f"{where}: a viagem {trip_id} passava a acabar/começar em {id_to_name.get(end, end)}, "
                                            f"a {new_ends[end]:.0f} m do terminal mais próximo (máximo {PROPOSAL_TERMINAL_RADIUS_M:.0f} m)")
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
                           "novos_terminais": {f"{id_to_name.get(s, s)} ({s})": round(d) for s, d in sorted(new_ends.items())},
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
            far = [d for d in op["partidas"] if abs(hhmmss_to_seconds(str(d)) - want) > PROPOSAL_MODEL_WINDOW_MIN * 60]
            if far:
                raise ProposalError(f"{where}: partidas {far} a mais de {PROPOSAL_MODEL_WINDOW_MIN:.0f} min do modelo "
                                    f"({op['modelo_partida']}): os tempos de percurso seriam de outra altura do dia")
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

    # exequibilidade da rede no fim (cobertura e frota)
    radius = WALK_SPEED_M_MIN * SPATIAL_OVERLAP_WALK_MIN
    before_p, after_p = _passages(trips0, st0, active), _passages(trips, st, active)
    lost = (before_p - after_p.reindex(before_p.index).fillna(0)).astype(int)
    lost = lost[lost > 0]
    checked, refused = [], []
    for sid, n_lost in lost.items():
        left = int(after_p.get(sid, 0))
        lat, lon = coords.loc[sid]
        metro_m = (float(haversine_m(lat, lon, metro_stops["stop_lat"].astype(float).to_numpy(),
                                     metro_stops["stop_lon"].astype(float).to_numpy()).min())
                   if metro_stops is not None and len(metro_stops) else float("inf"))
        ok = metro_m <= radius or left >= n_lost
        entry = {"paragem": f"{id_to_name.get(sid, sid)} ({sid})", "perde": int(n_lost), "ficam": left,
                 "metro_m": None if metro_m == float("inf") else round(metro_m)}
        (checked if ok else refused).append(entry)
    if refused:
        raise ProposalError(f"cobertura: {len(refused)} paragens perdiam mais passagens do que as que lhes ficam e não têm "
                            f"metro a <= {radius:.0f} m: {refused[:5]}")
    peak_after = _peak_in_service(trips, st, active)
    if peak_after[0] > peak_before[0]:
        raise ProposalError(f"frota: {peak_after[0]} viagens em curso ao mesmo tempo às {peak_after[1]} (o horário "
                            f"tinha no máximo {peak_before[0]}, às {peak_before[1]}): faltava um autocarro")
    feasibility = {
        "raio_terminal_m": PROPOSAL_TERMINAL_RADIUS_M, "janela_modelo_min": PROPOSAL_MODEL_WINDOW_MIN,
        "raio_metro_m": radius, "metro": proposal.metro,
        "paragens_que_perdem_passagens": len(checked),
        "paragens_que_perdem_mais": sorted(checked, key=lambda e: -e["perde"])[:10],
        "maximo_em_curso": {"antes": peak_before[0], "antes_as": peak_before[1],
                            "depois": peak_after[0], "depois_as": peak_after[1]},
    }

    budget = {"dia": proposal.dia_orcamento.isoformat(), "autocarros_hora_retirados": round(removed_h, 4),
              "autocarros_hora_acrescentados": round(added_h, 4), "saldo": round(removed_h - added_h, 4)}
    if added_h > removed_h + 1e-9:
        raise ProposalError(f"orçamento: acrescenta {added_h:.2f} autocarros·hora e só retira {removed_h:.2f} "
                            f"em {proposal.dia_orcamento} (tem de acrescentar <= retirar)")
    _put(feed, "trips.txt", trips)
    _put(feed, "stop_times.txt", st.drop(columns=[c for c in ("_seq", "_cut") if c in st.columns]))
    return {"proposta": proposal.nome, "descricao": proposal.descricao, "operacoes": report, "orcamento": budget,
            "exequibilidade": feasibility}
