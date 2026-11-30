"""Todo o texto dos slides da apresentação (títulos, descrições, legendas, listas, etc.).

Consumido por `_default_presentation_tabs()` em `dashboard.py`, que por sua vez alimenta tanto
`presentation_dashboard.html` (mockups) como `feednplay_dashboard.html` (parede FeedNPlay) - os
dois partilham exatamente o mesmo conteúdo. Para mudar o texto que aparece em qualquer slide,
edita só este ficheiro; não é preciso mexer em `dashboard.py` nem nos templates.

Narrativa (decidida a 2026-11-26): abertura -> 1 fase 1 -> 1.5 linha 54 -> 2 Como Vou -> 3 fase 3
-> 4 proposta -> fecho. Cada secção responde a UMA pergunta com UMA comparação entre degraus da
escada de cenários (`SCENARIO_LADDER`), que diferem numa só coisa - é isto que impede misturar as
três teses (fontes de redundância / impacto das medidas tomadas / redundância por resolver e onde
investir).

Campos comuns a todos os slides, além dos de cada kind:
- "section": id de `SECTIONS`; sem ele o slide é de abertura/fecho e não leva etiqueta de secção.
  Os slides de uma secção ficam seguidos e as secções na ordem de `SECTIONS`.
- "ladder": ids de `SCENARIO_LADDER` que o slide mostra ([X] = um cenário; [X, Y] = comparação
  X -> Y). Obrigatório em todos os slides de uma secção, exceto o divisor: cada slide diz que
  cenário está a mostrar.

Kinds novos desta narrativa:
- "section": divisor de secção (número, pergunta, tese e a escada com a comparação destacada; o
  texto vem de `SECTIONS`, o slide só diz qual);
- "ladder": a escada completa, na abertura;
- "pending": slide ainda por construir - "status" diz em que passo do plano entra, "shows" o que
  vai mostrar.

`dashboard._default_presentation_tabs()` resolve "section"/"ladder" em "section_meta"/
"ladder_meta" (o que os templates leem) e rebenta com ids desconhecidos.

Uma exceção ao "só texto": a chave "stats" dos slides de kind "overlap" não vive aqui - é
calculada em tempo real a partir do cache de métricas por linha do cenário do slide (ver
`load_overlap_stats` e `_OVERLAP_TAB_SCENARIO` em `dashboard.py`), porque são dados.

Regra dos textos: nenhum número escrito à mão. Os parâmetros (minutos a pé, raios, limiares) vêm de
`config` pelas constantes `_P_*` abaixo; os resultados ficam nas páginas geradas (iframes).
"""

from __future__ import annotations

from typing import Any

from config import (
    CATCHMENT_M,
    POI_ACCESS_THRESHOLD_MIN,
    POPULATION_STADIUM_MAP_RADIUS_M,
    SPATIAL_OVERLAP_WALK_MIN,
    TEMPORAL_OVERLAP_MAX_MIN,
    WALK_SPEED_M_MIN,
)


def _num(value: float) -> str:
    """Parâmetro do config em PT-PT, sem casas decimais inúteis (3.0 -> "3", 1.5 -> "1,5")."""
    return f"{float(value):g}".replace(".", ",")


_P_WALK_MIN = _num(SPATIAL_OVERLAP_WALK_MIN)
_P_WALK_M = _num(WALK_SPEED_M_MIN * SPATIAL_OVERLAP_WALK_MIN)
_P_TEMPORAL_MIN = _num(TEMPORAL_OVERLAP_MAX_MIN)
_P_CATCHMENT_M = _num(CATCHMENT_M)
_P_POI_MIN = _num(POI_ACCESS_THRESHOLD_MIN)
_P_STADIUM_KM = _num(POPULATION_STADIUM_MAP_RADIUS_M / 1000)

# Natureza de cada degrau: "oficial" (dados oficiais tal e qual), "contrafactual" (dados oficiais
# recombinados: uma rede que não existiu nesse dia), "planeado" (horário assumido - leva o selo
# "cenário planeado" em todos os slides que o mostram) ou "hipotetico" (proposta desta análise, sobre
# um cenário planeado). "scenarios" = os cenários de config.SCENARIOS que o degrau representa (D inclui
# a sensibilidade "metade"; E as três propostas) - usado pela página de síntese.
SCENARIO_LADDER: list[dict[str, Any]] = [
    {
        "id": "A",
        "tag": "A",
        "scenarios": ["antes"],
        "title": "Fase 1",
        "detail": "Horário SMTUC de março (Ep212) + Metro fase 1",
        "day": "11/05/2026",
        "nature": "oficial",
        "status": "existe",
    },
    {
        "id": "A_sem54",
        "tag": "A′",
        "scenarios": ["antes_sem54"],
        "title": "Fase 1 sem a 54",
        "detail": "Horário SMTUC de março (Ep212) sem a linha 54 + Metro fase 1",
        "day": "11/05/2026",
        "nature": "contrafactual",
        "status": "existe",
    },
    {
        "id": "B",
        "tag": "B",
        "scenarios": ["fase2_ep212"],
        "title": "Metro novo, rede antiga",
        "detail": "Horário SMTUC de março (Ep212) + Metro fase 2",
        "day": "09/11/2026",
        "nature": "contrafactual",
        "status": "existe",
    },
    {
        "id": "C",
        "tag": "C",
        "scenarios": ["fase2"],
        "title": "Como Vou",
        "detail": "Como Vou (Ep225) + Metro fase 2",
        "day": "09/11/2026",
        "nature": "oficial",
        "status": "existe",
    },
    {
        "id": "D",
        "tag": "D",
        "scenarios": ["fase3", "fase3_metade"],
        "title": "Fase 3",
        "detail": "Como Vou + Metro fase 2 + Linha do Hospital (horário assumido, medido no dia útil de referência do Como Vou)",
        "day": "09/11/2026",
        "nature": "planeado",
        "status": "existe",
    },
    {
        "id": "E",
        "tag": "E",
        "scenarios": ["proposta_e1", "proposta_e2", "proposta_e3"],
        "title": "Proposta",
        "detail": "Fase 3 com os autocarros redundantes redirecionados (três versões, E1 a E3)",
        "day": "09/11/2026",
        "nature": "hipotetico",
        "status": "existe",
    },
]

# Uma entrada por secção, na ordem da apresentação. "compare" = os degraus que a secção compara
# (destacados no divisor); "context" = degraus mostrados só como contexto (destaque mais fraco).
SECTIONS: list[dict[str, Any]] = [
    {
        "id": "s1",
        "number": "1",
        "title": "Fase 1",
        "period": "set 2025 – set 2026",
        "thesis": "Maiores fontes de redundância",
        "question": "Onde é que o SMTUC e o Metrobus mais se sobrepõem, e quanto custa essa sobreposição?",
        "compare": ["A"],
        "context": [],
        "note": "Só diagnóstico, sem medidas. A fase 1 é representada por um dia útil de maio de 2026, com o horário SMTUC Ep212 (em vigor desde 09/03/2026): não há horários SMTUC oficiais de setembro de 2025 a março de 2026.",
    },
    {
        "id": "s1_5",
        "number": "1.5",
        "title": "Linha 54",
        "period": "desde 23/02/2026",
        "thesis": "Impacto das medidas tomadas",
        "question": "O que acrescentou a linha 54, criada para ligar Portagem e Portela ao metro?",
        "compare": ["A_sem54", "A"],
        "context": [],
        "note": "A 54 (Portagem – Portela, via Polo II) entrou em funcionamento a 23/02/2026, a meio da fase 1 (aviso SMTUC de 18/02/2026). Compara-se a mesma rede com e sem a 54.",
    },
    {
        "id": "s2",
        "number": "2",
        "title": "Como Vou",
        "period": "desde 10/09/2026",
        "thesis": "Impacto das medidas tomadas",
        "question": "O que mudou o Como Vou, descontado o efeito do metro novo?",
        "compare": ["B", "C"],
        "context": ["A"],
        "note": "O metro da fase 2 e o Como Vou entraram no mesmo dia, 10/09/2026, por isso a rede real nunca separou os dois efeitos. O cenário B separa-os: A → B mede o metro novo (o horário SMTUC é o mesmo; muda o dia útil de referência); B → C, com o mesmo metro e o mesmo dia, mede só o horário SMTUC.",
    },
    {
        "id": "s3",
        "number": "3",
        "title": "Fase 3",
        "period": "março 2027",
        "thesis": "Redundância por resolver",
        "question": "Que autocarros passam a repetir o percurso do metro quando este chegar aos Hospitais?",
        "compare": ["C", "D"],
        "context": [],
        "note": "A Linha do Hospital prolonga até ao Pediátrico a linha da fase 2 que acaba na República. As estações são as oficiais (mapa do Metro Mondego); o horário é assumido.",
    },
    {
        "id": "s4",
        "number": "4",
        "title": "Proposta",
        "period": "a partir de março 2027",
        "thesis": "Onde investir",
        "question": "Para onde levar os autocarros que a fase 3 torna redundantes?",
        "compare": ["D", "E"],
        "context": [],
        "note": "A capacidade libertada na secção 3 é o orçamento. Cada proposta é medida com o mesmo painel de indicadores das secções anteriores.",
    },
]

PRESENTATION_TABS: list[dict[str, Any]] = [
    # =====================================================================================
    # Abertura
    # =====================================================================================
    {
        "id": "intro",
        "label": "Introdução",
        "kind": "hero",
        "description": "Do primeiro ano de Metrobus à fase 3.",
        "title": "SMTUC: A caminho da complementaridade",
        "subtitle": "O que o Metrobus mudou em Coimbra, o que o SMTUC já fez e o que deve preparar para a fase 3",
        "lead": "Um ano de Metrobus, duas respostas do SMTUC (a linha 54 e o Como Vou) e a Linha do Hospital a chegar em março de 2027. A análise separa cada passo para medir o efeito de cada um.",
        "highlights": [
            "1 · Fase 1: onde está a redundância",
            "1.5 · Linha 54: o que acrescentou",
            "2 · Como Vou: o que mudou na rede",
            "3 · Fase 3: o que fica redundante com o hospital",
            "4 · Proposta: para onde levar os autocarros",
        ],
    },
    {
        "id": "metodologia",
        "label": "Metodologia",
        "kind": "methodology",
        "description": "Como os dados de SMTUC, Metrobus e população entram no mesmo fluxo de análise.",
        "note": (
            "Horários oficiais do SMTUC e do Metro Mondego num dia útil de referência, cruzados com a "
            "população dos Censos 2021 e com os principais locais de trabalho. Quatro termos atravessam a "
            f"apresentação. «A par do metro»: troço de autocarro entre duas paragens a ≤ {_P_WALK_MIN} min a pé "
            f"({_P_WALK_M} m) de uma estação. «Autocarros·hora»: horas de condução somadas viagem a viagem. "
            "«Tempo a partir de um ponto»: tempo médio de viagem até cada zona, ponderado pelos residentes. "
            "«Espera»: minutos entre chegar e partir no transbordo, com o caminho a pé, pela mediana do dia. "
            "O tempo a partir do estádio parte sempre do mesmo ponto e à mesma hora em todos os cenários, para "
            "que a diferença venha só da rede."
        ),
        "steps": ["Horários oficiais", "Dia útil de referência", "Escada de cenários", "Mesmo painel em todas as secções"],
        "source_tags": [
            "SMTUC", "Metrobus", "População", "Locais de trabalho", "Locais de convívio",
            "Dados: AGIT / dados.gov.pt (CC BY 4.0), Município de Coimbra, INE (BGRI 2021)",
        ],
        "iframes": [
            {
                "title": "Heatmap de população",
                "src": "population/bgri.html?show=heatmap",
                "caption": "Distribuição da população por Coimbra.",
            },
            {
                "title": "Índice de subserviço",
                "src": "population/bgri.html?show=choropleth",
                "caption": "Primeira leitura da pressão de serviço.",
            },
        ],
    },
    {
        "id": "cenarios",
        "label": "Cenários",
        "kind": "ladder",
        "description": "Cada secção compara dois cenários que diferem numa só coisa.",
        "note": "Comparar a rede antes e depois de setembro de 2026 mistura duas mudanças: o metro da fase 2 e o Como Vou. A escada separa-as: cada degrau muda uma coisa, cada secção mede um degrau e todas usam o mesmo painel (autocarros a par do metro, tempos de viagem, população sem paragem, esperas da 54).",
    },
    # =====================================================================================
    # Secção 1: fase 1 (cenário A) - maiores fontes de redundância
    # =====================================================================================
    {"id": "secao_1", "label": "1 · Fase 1", "kind": "section", "section": "s1"},
    # "stats" é anexado em tempo real (ver dashboard.py).
    {
        "id": "overlap",
        "label": "A par do metro na fase 1",
        "kind": "overlap",
        "section": "s1",
        "ladder": ["A"],
        "description": "Onde a rede SMTUC corre a par do metro, no espaço e no tempo.",
        "note": (
            f"Uma paragem SMTUC está a par do metro se ficar a até {_P_WALK_MIN} minutos a pé ({_P_WALK_M} m) de "
            f"uma estação; há coincidência horária se, nessa paragem, passar um metro até {_P_TEMPORAL_MIN} "
            "minutos antes ou depois do autocarro. Quanto pesa cada linha, viagem a viagem, está no slide seguinte."
        ),
        "iframes": [
            {
                "title": "Acessibilidade e coincidência horária",
                "src": "overlap/overlap_reachability_now.html",
                "caption": "Tempo de viagem a partir do estádio, com a coincidência horária nas paragens.",
            },
            {
                "title": "Linhas a par do metro",
                "src": "overlap/overlap_lines_map.html",
                "caption": "A verde, as linhas com maior parte do percurso junto ao metro.",
            },
        ],
    },
    # N2: páginas de regenerate_redundancy_html (viagem a viagem; números só dos dados).
    {
        "id": "s1_ranking",
        "label": "Maiores fontes de redundância",
        "kind": "scenario-compare",
        "section": "s1",
        "ladder": ["A"],
        "description": "As linhas e os troços do metro onde mais autocarros fazem o mesmo percurso que o metro, e o que isso custa.",
        "note": "Conta-se cada viagem do dia útil, com as suas paragens: um troço por onde passam muitos autocarros pesa tantas vezes quantas as passagens. O ano é uma estimativa pela semana-tipo do horário; o CO₂ usa a frota SMTUC repartida por igual pelas linhas. Esta lista é a referência a que as secções 2 e 3 voltam.",
        "table": {
            "title": "Redundância autocarro × metro na fase 1",
            "src": "redundancia/ranking.html",
            "caption": "Autocarros·km, horas e CO₂ a par do metro, por linha e por troço do metro.",
        },
    },
    # =====================================================================================
    # Secção 1.5: linha 54 (A′ -> A) - impacto das medidas tomadas
    # =====================================================================================
    {"id": "secao_1_5", "label": "1.5 · Linha 54", "kind": "section", "section": "s1_5"},
    {
        "id": "s1_5_contributo",
        "label": "O que a 54 acrescenta",
        "kind": "scenario-compare",
        "section": "s1_5",
        "ladder": ["A_sem54", "A"],
        "description": "A mesma rede da fase 1, com e sem a linha 54: só muda essa linha.",
        "note": "Não há horário oficial sem a 54, por isso retira-se a linha do horário de março. A cobertura e o tempo a partir do estádio não mudam: as diferenças estão no tempo a partir da estação da Portela e na redundância, porque a própria 54 corre em parte a par do metro. Os tempos a partir das estações são a média das partidas da ponta da manhã.",
        "table": {
            "title": "Indicadores: fase 1 sem a 54 → fase 1",
            "src": "comparacao/antes_sem54_vs_antes.html",
            "caption": "A par do metro, população sem paragem, tempos a partir do estádio e das estações de Portagem e da Portela, redundância.",
        },
    },
    # "scenarios" (opcional, por coluna): botões que trocam o iframe entre cenários; o primeiro é
    # o que abre (= "current.src"). "optimized" (opcional): cartão por baixo do iframe, com o
    # título "optimized_title" (por omissão "Versão otimizada").
    {
        "id": "integracao",
        "label": "Esperas entre a 54 e o metro",
        "kind": "comparison",
        "section": "s1_5",
        "ladder": ["A"],
        "description": "Esperas no transbordo entre a 54 e o metro, em Portagem e na Portela, na fase 1.",
        "note": "As esperas incluem o tempo a pé entre a paragem e a estação; mostra-se o horário em vigor na fase 1. A 10 de setembro de 2026 a rede mudou duas vezes no mesmo dia: o metro chegou à Baixa e o SMTUC reorganizou as linhas.",
        "columns": [
            {
                "title": "Portagem",
                "subtitle": "Linha 54 + 38",
                "current": {
                    "title": "Fase 1",
                    "src": "integration/portagem/l54_38_all.html?variantes=0",
                    "caption": "Fase 1, sentido Portela → Portagem.",
                },
            },
            {
                "title": "Portela",
                "subtitle": "Linha 54",
                "current": {
                    "title": "Fase 1",
                    "src": "integration/portela/l54_all.html?variantes=0",
                    "caption": "Fase 1, sentido Portagem → Portela.",
                },
            },
        ],
    },
    # =====================================================================================
    # Secção 2: Como Vou (B -> C, com A -> B como contexto) - impacto das medidas tomadas
    # =====================================================================================
    {"id": "secao_2", "label": "2 · Como Vou", "kind": "section", "section": "s2"},
    # Páginas de comparação por pares (regenerate_comparison_html, config.COMPARISON_PAIRS): A -> B
    # é só o metro, B -> C só o horário SMTUC. A comparação A -> C (os dois juntos) fica só no
    # separador do dashboard master.
    {
        "id": "efeito_metro",
        "label": "Só o metro novo",
        "kind": "scenario-compare",
        "section": "s2",
        "ladder": ["A", "B"],
        "description": "O que mudou só por causa do metro da fase 2: o horário SMTUC é o mesmo nos dois lados.",
        "note": "Contexto da secção. Com a fase 2 o metro passa a ir à Baixa, a Coimbra B e à República e a correr ao lado de muito mais rede SMTUC - antes de o SMTUC mudar uma única linha.",
        "table": {
            "title": "Indicadores: fase 1 → metro novo, rede antiga",
            "src": "comparacao/antes_vs_fase2_ep212.html",
            "caption": "A par do metro, tempos de viagem, população sem paragem e esperas da linha 54.",
        },
        "iframes": [
            {
                "title": "Linhas a par do metro: fase 1",
                "src": "overlap/overlap_lines_map.html",
                "caption": "Fase 1 (11/05/2026).",
            },
            {
                "title": "Linhas a par do metro: metro novo, rede antiga",
                "src": "overlap/overlap_lines_map_fase2_ep212.html",
                "caption": "As mesmas linhas SMTUC, com o metro da fase 2 (09/11/2026).",
            },
        ],
    },
    {
        "id": "s2_rede",
        "label": "O que mudou na rede",
        "kind": "scenario-compare",
        "section": "s2",
        "ladder": ["B", "C"],
        "description": "As linhas SMTUC antes e depois do Como Vou, com o mesmo metro e o mesmo dia.",
        "note": "Linha a linha: cortadas, novas, com percurso alterado ou só com ajustes de paragens. A rede de comparação é a de março, por isso as linhas reestruturadas em junho aparecem assinaladas como anteriores ao Como Vou. A extensão a par do metro desta tabela soma só as linhas com viagens no dia; a do slide seguinte soma todas as linhas do horário.",
        "table": {
            "title": "Diferenças de rede, linha a linha",
            "src": "comparacao/rede_fase2_ep212_vs_fase2.html",
            "caption": "Viagens no dia, paragens mantidas / deslocadas / retiradas / novas e extensão a par do metro de cada linha com viagens no dia.",
        },
    },
    {
        "id": "como_vou",
        "label": "Só o Como Vou",
        "kind": "scenario-compare",
        "section": "s2",
        "ladder": ["B", "C"],
        "description": "O que mudou só por causa do horário SMTUC: o metro e o dia são os mesmos nos dois lados.",
        "note": "Mesmo metro, mesmo dia: a diferença é toda do horário SMTUC - o Como Vou e, antes dele, a reestruturação de junho de algumas linhas (assinaladas nas diferenças de rede).",
        "table": {
            "title": "Indicadores: metro novo, rede antiga → Como Vou",
            "src": "comparacao/fase2_ep212_vs_fase2.html",
            "caption": "A par do metro, tempos de viagem, população sem paragem e esperas da linha 54.",
        },
        "iframes": [
            {
                "title": "Linhas a par do metro: rede antiga",
                "src": "overlap/overlap_lines_map_fase2_ep212.html",
                "caption": "Horário SMTUC de março, com o metro da fase 2 (09/11/2026).",
            },
            {
                "title": "Linhas a par do metro: Como Vou",
                "src": "overlap/overlap_lines_map_fase2.html",
                "caption": "Como Vou (09/11/2026).",
            },
        ],
    },
    {
        "id": "s2_redundancias",
        "label": "As maiores redundâncias depois do Como Vou",
        "kind": "scenario-compare",
        "section": "s2",
        "ladder": ["B", "C"],
        "description": "O que o Como Vou fez às linhas que mais corriam a par do metro, e quais ficam no topo depois dele.",
        "note": "Mesmo metro, mesmo dia: a diferença é só do horário SMTUC. Cada linha leva o estado das diferenças de rede e o aviso SMTUC. As que continuam no topo do ranking do Como Vou são a redundância por resolver: o ponto de partida da fase 3.",
        "table": {
            "title": "As linhas mais redundantes antes do Como Vou, e depois",
            "src": "redundancia/medidas_fase2_ep212_vs_fase2.html",
            "caption": "Autocarros·km por dia útil a par do metro, linha a linha, com o que mudou em cada uma.",
        },
        "iframes": [
            {
                "title": "Ranking do Como Vou",
                "src": "redundancia/ranking_fase2.html",
                "caption": "Como Vou (09/11/2026): as linhas e os troços do metro com mais redundância.",
            },
        ],
    },
    {
        "id": "integracao_fase2",
        "label": "A 54 depois do Como Vou",
        "kind": "comparison",
        "section": "s2",
        "ladder": ["B", "C"],
        "description": "Esperas no transbordo entre a 54 e o metro, com o Como Vou.",
        "note": "O mesmo cálculo da secção 1.5, com o Como Vou; o botão mostra o mesmo metro com o horário SMTUC de março, para separar o que mudou com o Como Vou. Na Portagem aparece também, só como informação, o sentido norte (para Coimbra B ou República), que só existe com o metro da fase 2.",
        "columns": [
            {
                "title": "Portagem",
                "subtitle": "Linha 54 + 38",
                "current": {
                    "title": "Como Vou",
                    "src": "integration/portagem_fase2/l54_38_all.html?variantes=0",
                    "caption": "Sentido Portela → Portagem.",
                },
                "scenarios": [
                    {"label": "Como Vou (C)", "src": "integration/portagem_fase2/l54_38_all.html?variantes=0"},
                    {"label": "Metro novo, rede antiga (B)", "src": "integration/portagem_fase2_ep212/l54_38_all.html?variantes=0"},
                ],
            },
            {
                "title": "Portela",
                "subtitle": "Linha 54",
                "current": {
                    "title": "Como Vou",
                    "src": "integration/portela_fase2/l54_all.html?variantes=0",
                    "caption": "Sentido Portagem → Portela.",
                },
                "scenarios": [
                    {"label": "Como Vou (C)", "src": "integration/portela_fase2/l54_all.html?variantes=0"},
                    {"label": "Metro novo, rede antiga (B)", "src": "integration/portela_fase2_ep212/l54_all.html?variantes=0"},
                ],
            },
        ],
    },
    # =====================================================================================
    # Secção 3: fase 3 (C -> D, planeado) - redundância por resolver
    # =====================================================================================
    {"id": "secao_3", "label": "3 · Fase 3", "kind": "section", "section": "s3"},
    # N3.5: páginas de regenerate_hospital_line_html e regenerate_redundancy_html (números só dos
    # dados). O selo "cenário planeado" vem do degrau D (nature "planeado").
    {
        "id": "s3_linha",
        "label": "A Linha do Hospital",
        "kind": "scenario-compare",
        "section": "s3",
        "ladder": ["C", "D"],
        "description": "As estações novas entre a República e o Pediátrico, com um horário assumido.",
        "note": "As estações e a via são as do mapa oficial do Metro Mondego; o horário não existe ainda. Assume-se que as viagens que hoje acabam na República seguem até ao Pediátrico, com a mesma frequência, e que cada troço novo demora o que demoraria à velocidade média do troço urbano Loja do Cidadão – República. Como o horário é assumido, mede-se também uma variante com metade das viagens prolongadas.",
        "table": {
            "title": "Linha do Hospital: tempos assumidos e serviço nos Hospitais",
            "src": "fase3/linha_hospital.html",
            "caption": "Troços, distâncias na via e tempos; passagens e intervalo num dia útil nas duas variantes do horário.",
        },
        "iframes": [
            {
                "title": "Linhas a par do metro: Como Vou",
                "src": "overlap/overlap_lines_map_fase2.html",
                "caption": "Como Vou (09/11/2026), metro até à República.",
            },
            {
                "title": "Linhas a par do metro: fase 3",
                "src": "overlap/overlap_lines_map_fase3.html",
                "caption": "O mesmo horário SMTUC, com a Linha do Hospital (cenário planeado).",
            },
        ],
    },
    # Os botões da 1.ª coluna mostram a sensibilidade do horário assumido (metade das viagens
    # prolongadas, cenário fase3_metade); os da 2.ª, o que fica redundante de novo e o ranking todo.
    {
        "id": "s3_redundancia",
        "label": "Redundância por resolver",
        "kind": "comparison",
        "section": "s3",
        "ladder": ["C", "D"],
        "description": "O que a Linha do Hospital acrescenta à redundância que o Como Vou deixou ficar.",
        "note": "Mesmo horário SMTUC, mesmo dia: só muda a Linha do Hospital. As linhas que sobem a Celas e aos Hospitais passam a correr a par do metro. Como o horário do metro é assumido, o botão mostra a variante com metade das viagens prolongadas: a redundância é a mesma (depende só da distância às estações), mas o tempo a partir dos Hospitais e a coincidência horária mudam.",
        "columns": [
            {
                "title": "Indicadores",
                "subtitle": "Como Vou → fase 3",
                "current": {
                    "title": "Indicadores: Como Vou → fase 3",
                    "src": "comparacao/fase2_vs_fase3.html",
                    "caption": "A par do metro, tempos a partir do estádio, das estações e dos Hospitais, população sem paragem, redundância.",
                },
                "scenarios": [
                    {"label": "Fase 3 (D)", "src": "comparacao/fase2_vs_fase3.html"},
                    {"label": "Metade das viagens", "src": "comparacao/fase2_vs_fase3_metade.html"},
                ],
            },
            {
                "title": "O que fica redundante",
                "subtitle": "Linha a linha",
                "current": {
                    "title": "O que a Linha do Hospital torna redundante",
                    "src": "redundancia/aumento_fase2_vs_fase3.html",
                    "caption": "Linha a linha, com a coincidência horária nas duas variantes do horário; o botão mostra toda a redundância por resolver.",
                },
                "scenarios": [
                    {"label": "O que a fase 3 acrescenta", "src": "redundancia/aumento_fase2_vs_fase3.html"},
                    {"label": "Ranking da fase 3", "src": "redundancia/ranking_fase3.html"},
                ],
            },
        ],
    },
    {
        "id": "s3_capacidade",
        "label": "O orçamento da secção 4",
        "kind": "scenario-compare",
        "section": "s3",
        "ladder": ["C", "D"],
        "description": "Quanto tempo de condução SMTUC fica ao lado da Linha do Hospital, e de que linhas.",
        "note": "Conta-se cada viagem do dia útil nos troços junto às estações novas; o ano é a estimativa pela semana-tipo. É o tempo de condução que pode ir para outro lado se estas linhas deixarem de repetir o percurso do metro: o orçamento da secção 4. Mede-se em autocarros·hora, não em autocarros: quantos veículos isso dá depende de como se reorganizarem as linhas.",
        "table": {
            "title": "Autocarros nos corredores das estações novas",
            "src": "redundancia/capacidade_fase2_vs_fase3.html",
            "caption": "Autocarros·hora e ·km por dia útil e por ano, linha a linha.",
        },
    },
    # =====================================================================================
    # Secção 4: proposta (D -> E, planeado/hipotético) - onde investir
    # =====================================================================================
    {"id": "secao_4", "label": "4 · Proposta", "kind": "section", "section": "s4"},
    # N4.2 / N4.5 / N4.6: páginas de regenerate_invest_html, regenerate_comparison_html (pares
    # (fase3, proposta_e<n>)), regenerate_network_diff_html e da integração por cenário. As três
    # versões da proposta (data/propostas/E<n>.json, aprovadas a 2026-11-28) partilham o degrau E;
    # os botões trocam entre elas. Números só dos dados.
    {
        "id": "s4_onde",
        "label": "Onde chega menos gente",
        "kind": "scenario-compare",
        "section": "s4",
        # A página põe o Como Vou (C) ao lado da fase 3 (D), para comparar: o slide declara os dois.
        "ladder": ["C", "D"],
        "description": "Os locais de trabalho e de convívio onde chega menos gente quando a Linha do Hospital estiver a funcionar.",
        "note": f"Para cada local conta-se a população que lá chega de transportes públicos em {_P_POI_MIN} minutos ou menos, à hora de entrada no trabalho ou na escola, na fase 3 e, ao lado, com o Como Vou. Também ficam as linhas que já lá passam e as que têm horas nos corredores da Linha do Hospital: o orçamento. As zonas rurais mais longe da rede SMTUC ficam para quando os autocarros regionais (SIT) estiverem integrados.",
        "table": {
            "title": "Onde chega menos gente na fase 3",
            "src": "investir/onde_fase2_vs_fase3.html",
            "caption": "Do local pior servido para o melhor, com as linhas que lá passam e as que têm horas nos corredores novos.",
        },
        "iframes": [
            {
                "title": "Zonas sem oferta",
                "src": "population/subservico_fase2_vs_fase3.html",
                "caption": "As zonas dos Censos que mais precisam de transporte; como pesá-las fica para depois do SIT.",
            },
        ],
    },
    {
        "id": "s4_proposta",
        "label": "O que a proposta muda",
        "kind": "comparison",
        "section": "s4",
        "ladder": ["D", "E"],
        "description": "Três versões da rede com os autocarros redirecionados: o painel, a rede com o orçamento e onde passa a chegar mais gente.",
        "note": "Cada versão encurta linhas que repetem a Linha do Hospital e põe parte das horas libertadas onde chega menos gente. Todas cumprem as regras de exequibilidade: terminais que já existem, nenhuma paragem longe do metro perde mais passagens do que as que lhe ficam, viagens novas copiadas de viagens reais e nunca mais autocarros na estrada do que hoje na ponta. O que limita é a frota na ponta da manhã, não as horas.",
        "columns": [
            {
                "title": "Indicadores",
                "subtitle": "Fase 3 → proposta",
                "current": {
                    "title": "Painel de indicadores",
                    "src": "comparacao/fase3_vs_proposta_e1.html",
                    "caption": "A par do metro, tempos de viagem, população sem paragem, esperas da 54, redundância.",
                },
                "scenarios": [
                    {"label": "E1", "src": "comparacao/fase3_vs_proposta_e1.html"},
                    {"label": "E2", "src": "comparacao/fase3_vs_proposta_e2.html"},
                    {"label": "E3", "src": "comparacao/fase3_vs_proposta_e3.html"},
                ],
                "optimized_title": "As três versões",
                "optimized": [
                    "E1: a 7 deixa de subir à Praça da República e acaba nos Hospitais; mais viagens para Taveiro.",
                    "E2: a 6 e a 6F acabam na Praça da República, com transbordo para o metro; mais viagens para Taveiro.",
                    "E3: o E2 e um 2.º autocarro na 54 fora da ponta da manhã.",
                ],
            },
            {
                "title": "O que muda na rede",
                "subtitle": "Linha a linha",
                "current": {
                    "title": "Diferenças de rede",
                    "src": "comparacao/rede_fase3_vs_proposta_e1.html",
                    "caption": "Só mudam as linhas da proposta; as outras ficam iguais.",
                },
                "scenarios": [
                    {"label": "E1", "src": "comparacao/rede_fase3_vs_proposta_e1.html"},
                    {"label": "E2", "src": "comparacao/rede_fase3_vs_proposta_e2.html"},
                    {"label": "E3", "src": "comparacao/rede_fase3_vs_proposta_e3.html"},
                ],
            },
            {
                "title": "Onde chega gente",
                "subtitle": "Local a local",
                "current": {
                    "title": "Onde investir: fase 3 → proposta",
                    "src": "investir/onde_fase3_vs_proposta_e1.html",
                    "caption": "População que chega a cada local de trabalho e de convívio, na fase 3 e com a proposta.",
                },
                "scenarios": [
                    {"label": "E1", "src": "investir/onde_fase3_vs_proposta_e1.html"},
                    {"label": "E2", "src": "investir/onde_fase3_vs_proposta_e2.html"},
                    {"label": "E3", "src": "investir/onde_fase3_vs_proposta_e3.html"},
                ],
            },
        ],
    },
    {
        "id": "s4_54",
        "label": "Um 2.º autocarro na 54",
        "kind": "comparison",
        "section": "s4",
        "ladder": ["D", "E"],
        "description": "O 2.º autocarro da 54 como viagens reais, com horas que a fase 3 liberta.",
        "note": "No E3 o 2.º autocarro da 54 faz parte do horário: o gráfico mostra as viagens reais. Fora da ponta da manhã a 54 passa mais vezes; na ponta não há autocarro livre, porque a frota já está toda na estrada. O botão mostra a fase 3 sem a proposta.",
        "columns": [
            {
                "title": "Portagem",
                "subtitle": "Linha 54 + 38",
                "current": {
                    "title": "Proposta E3",
                    "src": "integration/portagem_proposta_e3/l54_38_all.html?variantes=0",
                    "caption": "Sentido Portela → Portagem.",
                },
                "scenarios": [
                    {"label": "E3 (2.º autocarro real)", "src": "integration/portagem_proposta_e3/l54_38_all.html?variantes=0"},
                    {"label": "Fase 3 (D)", "src": "integration/portagem_fase3/l54_38_all.html?variantes=0"},
                ],
            },
            {
                "title": "Portela",
                "subtitle": "Linha 54",
                "current": {
                    "title": "Proposta E3",
                    "src": "integration/portela_proposta_e3/l54_all.html?variantes=0",
                    "caption": "Sentido Portagem → Portela.",
                },
                "scenarios": [
                    {"label": "E3 (2.º autocarro real)", "src": "integration/portela_proposta_e3/l54_all.html?variantes=0"},
                    {"label": "Fase 3 (D)", "src": "integration/portela_fase3/l54_all.html?variantes=0"},
                ],
            },
        ],
    },
    # =====================================================================================
    # Fecho
    # =====================================================================================
    # Síntese (revisão N5): uma linha por degrau da escada, lida dos CSV das páginas de comparação
    # (regenerate_synthesis_html, config.SYNTHESIS_PAIRS); sem secção, por isso sem "ladder".
    {
        "id": "sintese",
        "label": "Síntese",
        "kind": "scenario-compare",
        "description": "Cada degrau da escada medido com os mesmos indicadores, do contributo da 54 às propostas.",
        "note": "Os números são os das páginas de comparação de cada secção. Os degraus contrafactuais, planeados e hipotéticos estão marcados.",
        "table": {
            "title": "O que mudou em cada degrau",
            "src": "comparacao/sintese.html",
            "caption": "Antes → depois e a diferença; verde = melhor, vermelho = pior.",
        },
    },
    {
        "id": "conclusao",
        "label": "Conclusões",
        "kind": "closing",
        "description": "O que a apresentação quer deixar claro no final.",
        "headline": "Cada fase do metro pede uma resposta do SMTUC, e a da fase 3 pode ser preparada já.",
        "lead": "Na fase 1, parte do serviço SMTUC já corria a par do metro. A 54 encurtou as viagens a partir da estação da Portela e o Como Vou tirou serviço de ao lado do metro; a Linha do Hospital vai pôr mais horas de autocarro ao lado do metro. Essas horas podem ir para onde hoje chega menos gente: o limite é a frota na ponta da manhã, não as horas.",
        "points": [
            "Medir uma mudança de cada vez separa o efeito do metro do efeito do horário SMTUC.",
            "As horas de autocarro que a fase 3 põe ao lado do metro são o orçamento para os locais onde chega menos gente.",
            "Antes de março de 2027 dá para decidir para onde vão: as propostas já cumprem o orçamento e a frota de hoje.",
        ],
    },
    {
        "id": "agradecimentos",
        "label": "Agradecimentos",
        "kind": "thanks",
        "title": "Obrigado",
        "subtitle": "Miguel Serra, DEI-FCTUC, 2026",
        "contacts": ["miguel.serra@student.dei.uc.pt"],
    },
]
