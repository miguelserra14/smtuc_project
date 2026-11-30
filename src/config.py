from __future__ import annotations

WALK_SPEED_M_MIN = 80.0
TEMPORAL_OVERLAP_MAX_MIN = 5.0

# Reachability tuning parameters
REACHABILITY_MAX_MIN = 60.0
REACHABILITY_MAX_BOARDING_WALK_MIN = 10.0
REACHABILITY_MAX_TRANSFER_WALK_MIN = 5.0
REACHABILITY_MAX_TRANSFERS = 2

# Dia/hora de referência: um por cenário (SCENARIOS, mais abaixo), resolvidos via
# gtfs_processing.scenarios.scenario_reference_day() (= overlap.transit.resolve_reference_day()).
# USE_FIXED_REFERENCE_DAY=True usa o dia/hora fixos de cada cenário (reprodutível); False usa o dia
# útil mais próximo de "hoje" em todos os cenários (dinâmico - só serve com feeds em vigor hoje).
USE_FIXED_REFERENCE_DAY: bool = True

# Feriados (ver gtfs_processing/gtfs_probe.active_service_ids): os feeds GTFS deste projeto não
# marcam os feriados em calendar_dates.txt, por isso sem isto um feriado a uma 6ª feira era
# avaliado com o horário de dia útil. Com FERIADOS_COMO_DOMINGO=True, nesses dias usa-se o
# serviço de domingo ("Domingos e Feriados") - exceto se o próprio feed já tiver uma exceção em
# calendar_dates.txt para essa data (aí manda o feed). Os feriados móveis são calculados a partir
# da Páscoa de cada ano (offset em dias), por isso não é preciso atualizar esta lista todos os anos.
FERIADOS_COMO_DOMINGO: bool = True
FERIADOS_FIXOS_MMDD: tuple[str, ...] = (
    "01-01",  # Ano Novo
    "04-25",  # Dia da Liberdade
    "05-01",  # Dia do Trabalhador
    "06-10",  # Dia de Portugal
    "08-15",  # Assunção de Nossa Senhora
    "10-05",  # Implantação da República
    "11-01",  # Todos os Santos
    "12-01",  # Restauração da Independência
    "12-08",  # Imaculada Conceição
    "12-25",  # Natal
    "07-04",  # Feriado municipal de Coimbra (Rainha Santa Isabel)
)
FERIADOS_MOVEIS_OFFSET_PASCOA: tuple[int, ...] = (
    -2,  # Sexta-feira Santa
    0,  # Domingo de Páscoa
    60,  # Corpo de Deus
)

# Minutos de caminhada para considerar uma paragem/segmento SMTUC "perto" de uma paragem Metrobus -
# fonte única de todo o overlap espacial (overlap_pct, candidatos temporais, eventos); não
# duplicar esta constante. Usado como `walk_speed_m_min * SPATIAL_OVERLAP_WALK_MIN`.
SPATIAL_OVERLAP_WALK_MIN = 3.0

# Desperdício dos autocarros a par do metro (N2.2, overlap/redundancy.py): fatores para passar
# autocarros·km a CO2. Valores e fontes compilados em reports/estatisticas.txt (fontes 1, 8 e 9):
# frota SMTUC fev/2025 = 118 autocarros, 46 elétricos (coimbra.pt), repartida por igual por todas
# as linhas (não há dados de que veículo serve que linha); consumos típicos da literatura (não da
# frota SMTUC); gasóleo 2,68 kg CO2/L (combustão direta); eletricidade 0,097 kg CO2/kWh (APA, 2025).
# O ano é uma ESTIMATIVA: semana do dia de referência (2.ª a domingo, cada dia com o seu serviço
# GTFS) x WASTE_WEEKS_PER_YEAR, sem descontar feriados nem agosto.
WASTE_FLEET_TOTAL = 118
WASTE_FLEET_ELECTRIC = 46
WASTE_DIESEL_L_PER_KM = 0.45
WASTE_ELECTRIC_KWH_PER_KM = 0.65
WASTE_DIESEL_KG_CO2_PER_L = 2.68
WASTE_GRID_KG_CO2_PER_KWH = 0.097
WASTE_WEEKS_PER_YEAR = 52

# Isócronas a partir dos nós de integração (N2.4, snapshot "isocrona_nos"): em vez de uma só hora
# de partida (uma linha de 40 em 40 min, como a 54, conta ou não conforme a hora calha), a MÉDIA
# das isócronas com partidas de NODE_ISOCHRONE_START a NODE_ISOCHRONE_END (exclusive), de
# NODE_ISOCHRONE_STEP_MIN em NODE_ISOCHRONE_STEP_MIN minutos - a de quem chega ao nó a uma hora
# qualquer da ponta da manhã. Origem = a estação do metro do nó (INTEGRATION_SITES metro_stop_ref).
NODE_ISOCHRONE_START = "07:30:00"
NODE_ISOCHRONE_END = "09:30:00"
NODE_ISOCHRONE_STEP_MIN = 10
# Isócrona a partir dos Hospitais (N3.4, snapshot "isocrona_huc"): coordenada FIXA da estação
# "Hospitais (H.U.C.)" no KMZ oficial (Paragens LH; test_kmz confere-a), a MESMA em todos os
# cenários - em C ainda não há lá estação, por isso C -> D mede o que a Linha do Hospital muda
# para quem parte dos HUC. Mesma janela de partidas que os nós (NODE_ISOCHRONE_*).
HOSPITAL_ISOCHRONE_ORIGIN = ("Hospitais (H.U.C.)", 40.220792, -8.410586)
# Acesso aos locais de trabalho e de convívio (N4.1, snapshot "acesso_poi", population/poi_access.py):
# população que CHEGA a cada ponto de interesse em <= POI_ACCESS_THRESHOLD_MIN (pesquisa "chegar
# até", overlap/arrive_by.py), média das horas de chegada de POI_ACCESS_ARRIVAL_START a _END
# (exclusive) de POI_ACCESS_ARRIVAL_STEP_MIN em POI_ACCESS_ARRIVAL_STEP_MIN minutos - as horas de
# entrada no trabalho/escola. 20 min de passo: 28 pontos x 6 chegadas ~2 min por cenário.
POI_ACCESS_ARRIVAL_START = "08:00:00"
POI_ACCESS_ARRIVAL_END = "10:00:00"
POI_ACCESS_ARRIVAL_STEP_MIN = 20
POI_ACCESS_THRESHOLD_MIN = 30

# Origem/destino de exemplo dos testes de percurso (test_overlap.py). Por omissão são pontos
# PÚBLICOS (Estação Coimbra-B e Polo I, do catálogo population/points_of_interest.py); valores
# pessoais (ex.: casa/trabalho) vão em src/config_local.py, que o git ignora - ver o fim deste ficheiro.
HOME_COORD = (40.22521, -8.4407)  # Estação Coimbra-B
WORK_COORD = (40.2075, -8.42611)  # Universidade de Coimbra - Polo I
STADIUM_COORD = (40.203809, -8.407904)
# TODO: acrescentar outras origens de referência (Vale das Flores, ...) e documentar que métricas
# usa cada uma (os HUC já são origem desde o N3.4: HOSPITAL_ISOCHRONE_ORIGIN).
OVERLAP_TABLE_TOP_N = 5
OVERLAP_SCAN_TOP_N = 10000
UNDERSERVED_TOP_N = 20
STADIUM_RADIUS_M  = 2000.0
CATCHMENT_M = 500.0
STADIUM_MIN_EXTENSION_PCT = 50.0

# Raio do painel "Estádio a X km" na dashboard de população - propositadamente separado de
# STADIUM_RADIUS_M, que é partilhado por outras análises que não devem mudar de raio só por
# causa deste painel específico.
POPULATION_STADIUM_MAP_RADIUS_M = 3000.0

OUTPUTS_POPULATION_DIR = "outputs/population"
# N4.0: painel de população (heatmap + índice de subserviço) por cenário ->
# OUTPUTS_POPULATION_DIR/bgri<sufixo>.html (o do cenário por omissão continua bgri.html); e, por
# par de UNDERSERVED_PAGES, as UNDERSERVED_TOP_N zonas que mais precisam no segundo cenário, com o
# primeiro ao lado -> OUTPUTS_POPULATION_DIR/subservico_<antes>_vs_<depois>.{html,csv}.
POPULATION_PAGE_SCENARIOS: tuple[str, ...] = ("antes", "fase3")
UNDERSERVED_PAGES: tuple[tuple[str, str], ...] = (("fase2", "fase3"),)
# N4.2 "onde investir" (population/where_to_invest.py + visualizations/invest_page.py): por par
# (antes, depois) de INVEST_PAGES, os locais do catálogo de pontos de interesse onde chega menos gente
# no segundo cenário (acesso POI_ACCESS_*), as linhas SMTUC a <= CATCHMENT_M e as que têm horas nos
# corredores das estações novas do metro (o orçamento), com uma matriz linha x os INVEST_WORST_N
# piores locais -> OUTPUTS_INVEST_DIR/onde_<antes>_vs_<depois>.{html,csv}. As zonas dos Censos ficam
# de fora até se integrar o SIT (decisão do utilizador).
# Exequibilidade das propostas (N4.4, gtfs_processing/proposal.py): uma viagem encurtada acaba
# num terminal que já existe ou a <= PROPOSAL_TERMINAL_RADIUS_M de um; uma viagem de reforço copia
# um modelo que parta a <= PROPOSAL_MODEL_WINDOW_MIN da hora nova (tempos dessa altura do dia).
PROPOSAL_TERMINAL_RADIUS_M = 200.0
PROPOSAL_MODEL_WINDOW_MIN = 60.0
OUTPUTS_INVEST_DIR = "outputs/investir"
# (fase3, proposta_e<n>) (revisão N5): o mesmo metro, por isso sem orçamento novo - a página mostra
# o acesso a cada local em D e na proposta (o orçamento da proposta está nas diferenças de rede).
INVEST_PAGES: tuple[tuple[str, str], ...] = (
    ("fase2", "fase3"),
    ("fase3", "proposta_e1"), ("fase3", "proposta_e2"), ("fase3", "proposta_e3"),
)
INVEST_WORST_N = 8
OUTPUTS_OVERLAP_DIR = "outputs/overlap"
OUTPUTS_INTEGRATION_DIR = "outputs/integration"
# Comparações lado a lado de dois cenários (D2.5; ver visualizations/scenario_comparison.py): uma
# página + CSV por par em OUTPUTS_COMPARISON_DIR/<antes>_vs_<depois>.{html,csv}. Desde o N1 são
# pares que mudam UMA coisa de cada vez (só o metro; só o horário SMTUC), usados nos slides da
# secção 2; antes -> fase2 (mudam os dois) fica só no separador do dashboard master.
OUTPUTS_COMPARISON_DIR = "outputs/comparacao"
COMPARISON_PAIRS: tuple[tuple[str, str], ...] = (
    ("antes_sem54", "antes"),  # contributo da linha 54 (secção 1.5)
    ("antes", "fase2_ep212"),  # efeito do metro da fase 2
    ("fase2_ep212", "fase2"),  # efeito do horário SMTUC (Como Vou + mudanças de março a setembro)
    ("antes", "fase2"),        # os dois juntos (visão geral, só no master)
    ("fase2", "fase3"),        # N3: a Linha do Hospital (planeada), mesmo SMTUC e mesmo dia
    ("fase2", "fase3_metade"),  # N3: sensibilidade - metade das viagens prolongadas
    ("fase3", "proposta_e1"),  # N4.5: as propostas (só o horário SMTUC muda face a D)
    ("fase3", "proposta_e2"),
    ("fase3", "proposta_e3"),
)
# Síntese da escada (revisão N5, slide antes das conclusões): um degrau por linha, lido dos CSV das
# páginas de comparação acima -> OUTPUTS_COMPARISON_DIR/sintese.html. Cada par tem de estar em
# COMPARISON_PAIRS (não se recalcula nada).
SYNTHESIS_PAIRS: tuple[tuple[str, str], ...] = (
    ("antes_sem54", "antes"),
    ("antes", "fase2_ep212"),
    ("fase2_ep212", "fase2"),
    ("fase2", "fase3"),
    ("fase2", "fase3_metade"),
    ("fase3", "proposta_e1"),
    ("fase3", "proposta_e2"),
    ("fase3", "proposta_e3"),
)
# Diferenças de rede SMTUC linha a linha (N1.3, overlap/network_diff.py): pares de cenários com
# o mesmo metro e horários SMTUC diferentes -> OUTPUTS_COMPARISON_DIR/rede_<antes>_vs_<depois>.
# {html,csv}, com as linhas assinaladas pelos avisos SMTUC de SMTUC_LINE_CHANGES_CSV.
NETWORK_DIFF_PAIRS: tuple[tuple[str, str], ...] = (
    ("fase2_ep212", "fase2"),
    ("fase3", "proposta_e1"), ("fase3", "proposta_e2"), ("fase3", "proposta_e3"),  # N4.5
)
SMTUC_LINE_CHANGES_CSV = "data/smtuc_alteracoes_2026.csv"
# Redundância autocarro x metro (N2.5, visualizations/redundancy_page.py): um ranking por cenário
# em OUTPUTS_REDUNDANCY_DIR/ranking<sufixo>.{html,csv} e, para cada par de NETWORK_DIFF_PAIRS, o
# que o horário novo fez às REDUNDANCY_TOP_N linhas mais redundantes do anterior
# (OUTPUTS_REDUNDANCY_DIR/medidas_<antes>_vs_<depois>.{html,csv}).
OUTPUTS_REDUNDANCY_DIR = "outputs/redundancia"
REDUNDANCY_TOP_N = 15
# O que um metro novo faz à redundância (N3.4): (antes, depois, sensibilidade ou None), mesmo SMTUC
# -> OUTPUTS_REDUNDANCY_DIR/aumento_<antes>_vs_<depois>.{html,csv}: linhas que passam a correr a par
# do metro, capacidade nos corredores das estações novas e overlap temporal (a sensibilidade só
# muda as frequências do metro, por isso só entra no overlap temporal).
METRO_EXTENSION_PAGES: tuple[tuple[str, str, str | None], ...] = (("fase2", "fase3", "fase3_metade"),)
# e, para os mesmos pares (N3.5, slide s3_capacidade), capacidade_<antes>_vs_<depois>.{html,csv}: as
# horas SMTUC nos corredores das estações novas, linha a linha.
# Página do horário assumido da Linha do Hospital (N3.5, slide s3_linha): troços e tempos do
# PROVENANCE do feed planeado e o serviço num dia útil na estação HOSPITAL_ISOCHRONE_ORIGIN, em
# cada cenário de HOSPITAL_LINE_PAGE_SCENARIOS -> OUTPUTS_PLANNED_DIR/linha_hospital.html.
OUTPUTS_PLANNED_DIR = "outputs/fase3"
HOSPITAL_LINE_PAGE_SCENARIOS: tuple[str, ...] = ("fase3", "fase3_metade")

LINE_METRICS_DB_PATH = "outputs/overlap/line_metrics_db.csv"

# Frequência média das linhas (coluna avg_freq_min / "Frequência média (min)" nos dashboards), ver
# overlap_db._line_avg_frequency_min: no dia de referência, por sentido, mediana dos intervalos
# entre passagens numa paragem de referência dentro desta janela horária [início, fim); o valor da
# linha é a média dos sentidos. A janela evita que os buracos da noite/madrugada distorçam o valor.
FREQUENCY_WINDOW_START_H = 7
FREQUENCY_WINDOW_END_H = 20
# Feeds GTFS: nome lógico (o que o código usa: chaves de cache, impressões digitais, ids globais
# de paragens) -> pasta em GTFS_DIR. Trocar de dados = apontar o nome para OUTRA pasta aqui; uma
# pasta nunca é reutilizada com outro conteúdo (ver data/README.md). Resolver: gtfs.dataset_dir().
# Os feeds sintéticos foram todos arquivados em data/_arquivo/sintetico/ (D1 passo 5, D2.7).
GTFS_DIR = "data/gtfs"
DATASET_DIRS: dict[str, str] = {
    "smtuc": "smtuc/antigo_ep212",            # SMTUC Ep212 (pré-set 2026)
    # Metro fase 1 (até 09/09/2026) OFICIAL desde a D1 passo 4: GTFS de 2025-12-19 construído de
    # data/raw por scripts/build_feeds.py (ver PROVENANCE.json). Antes era um feed sintético.
    "metrobus": "metro/fase1_gtfs_20251219",
    # Fase 2 OFICIAL (D2), construídos por scripts/build_feeds.py (ver PROVENANCE.json): SMTUC Ep225
    # do Município (válido 2026-09-18..2026-11-12; .txt fora do git) e Metro NeTEx da AGIT de
    # 2026-11-11 convertido para GTFS. Substituíram o "metrobus_fase2" sintético (D2.7).
    "smtuc_atual": "smtuc/atual_ep225",
    "metro_fase2_oficial": "metro/fase2_netex_20261111",
    # PLANEADOS (N3.2): o metro da fase 2 com a Linha do Hospital ASSUMIDA (sem horário oficial),
    # construídos por scripts/build_feeds.py a partir do NeTEx da fase 2 e do KMZ oficial (ver o
    # PROVENANCE.json de cada pasta): todas as viagens U2/U3/S2 da República prolongadas até ao
    # Pediátrico, e a sensibilidade com uma em cada duas. Só para os cenários planeados (fase 3).
    "metro_fase3_planeado": "metro/fase3_planeado_20261111",
    "metro_fase3_planeado_metade": "metro/fase3_planeado_metade_20261111",
    # PROPOSTAS (N4.5, hipotético): o SMTUC Ep225 com as alterações de data/propostas/E<n>.json
    # (build_feeds.PROPOSALS, passo PROPOSTA; .txt fora do git como os do Ep225).
    "smtuc_proposta_e1": "smtuc/proposta_e1_ep225",
    "smtuc_proposta_e2": "smtuc/proposta_e2_ep225",
    "smtuc_proposta_e3": "smtuc/proposta_e3_ep225",
    # Sintéticos arquivados em data/_arquivo/sintetico/ (ver o README de lá para reproduzir
    # reports/metricas/sintetico.csv e sintetico_fase2.csv).
}

# Cenários de análise (D2.3; ver gtfs_processing/scenarios.py): que SMTUC e que Metro (nomes
# lógicos de DATASET_DIRS) se comparam, em que dia/hora de referência, e o sufixo dos ficheiros
# gerados (outputs/overlap/line_metrics_db<sufixo>.csv, overlap_*<sufixo>.html, ...). O cenário
# por omissão tem sufixo vazio. Cada cenário tem o SEU dia: as redes antes e depois da fase 2 não
# têm nenhum dia em comum (Ep212 + Metro fase 1 até 09/09/2026; Ep225 + Metro fase 2 depois).
# "label" (opcional; por omissão o nome) é o nome curto das páginas de comparação. Na narrativa
# da apresentação (visualizations/presentation_content.py, SCENARIO_LADDER) antes = degrau A,
# antes_sem54 = A′, fase2_ep212 = B, fase2 = C e fase3 = D (fase3_metade = sensibilidade de D). "exclude_lines" (opcional) retira linhas SMTUC
# do feed (vista gtfs.dataset_view, sem ficheiros novos).
SCENARIOS: dict[str, dict[str, object]] = {
    "antes": {
        "description": "Antes da fase 2 do Metro: SMTUC Ep212 + Metro fase 1 (GTFS oficial 2025-12-19)",
        "label": "Fase 1",
        "smtuc": "smtuc",
        "metro": "metrobus",
        "reference_day": "2026-05-11",
        "reference_time": "08:20:00",
        "output_suffix": "",
    },
    # CONTRAFACTUAL (N2.3, 2026-11-26): a rede da fase 1 SEM a linha 54 (degrau A′ da narrativa,
    # secção 1.5 "impacto da 54"). A 54 começou a 23/02/2026 (aviso SMTUC de 18/02), antes do
    # Ep212 (09/03): não há horário oficial sem ela, por isso é o Ep212 com a linha filtrada em
    # memória ("exclude_lines": vista "smtuc-sem-54", sem dados novos). Sem páginas de
    # integração nem esperas da 54 (não há 54).
    "antes_sem54": {
        "description": "Contrafactual: a rede da fase 1 (SMTUC Ep212 + Metro fase 1) sem a linha 54",
        "label": "Fase 1 sem a 54",
        "smtuc": "smtuc",
        "exclude_lines": ("54",),
        "metro": "metrobus",
        "reference_day": "2026-05-11",
        "reference_time": "08:20:00",
        "output_suffix": "_sem54",
    },
    # CONTRAFACTUAL (N1, 2026-11-26): o metro da fase 2 com o horário SMTUC Ep212, no dia da fase
    # 2. Separa as duas mudanças de setembro de 2026: antes -> fase2_ep212 é só o metro;
    # fase2_ep212 -> fase2 é só o horário SMTUC (o Como Vou, mais as alterações de março a
    # setembro que o Ep212 ainda não tem). O calendar.txt do Ep212 vai até 31/12/2026 ("Dias
    # Uteis"), por isso cobre 09/11 sem transformar dados: são as mesmas viagens de 11/05.
    "fase2_ep212": {
        "description": "Contrafactual: Metro fase 2 (NeTEx AGIT 2026-11-11) com o SMTUC Ep212 (horário de março, anterior ao Como Vou)",
        # Mesmo nome que o degrau B da escada (presentation_content.SCENARIO_LADDER): um só nome por degrau.
        "label": "Metro novo, rede antiga",
        "smtuc": "smtuc",
        "metro": "metro_fase2_oficial",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_fase2_ep212",
    },
    # Fase 2 com dados OFICIAIS (D2.7; até lá era o metro sintético com o SMTUC Ep212): slide
    # dedicado da fase 2. 2026-11-09 é uma 2ª feira dentro dos dois feeds (Ep225 até 12/11) e
    # depois do início do bilhete intermodal (1/10).
    "fase2": {
        "description": "Fase 2 do Metro (desde 10/09/2026), OFICIAL: SMTUC Ep225 + Metro NeTEx AGIT 2026-11-11",
        "label": "Como Vou",
        "smtuc": "smtuc_atual",
        "metro": "metro_fase2_oficial",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_fase2",
    },
    # PLANEADOS (N3.3, 2026-11-27): a fase 3 (Linha do Hospital, março de 2027) não tem horário
    # oficial. É o cenário fase2 (C) com o metro planeado de data/gtfs/metro/fase3_planeado*
    # (build_feeds.extend_to_hospital) - MESMO SMTUC e MESMO dia de C (o Ep225 só cobre até
    # 12/11/2026), por isso fase2 -> fase3 muda só o metro. fase3_metade é a sensibilidade do
    # horário assumido (uma em cada duas viagens prolongadas). Slides: selo "cenário planeado".
    "fase3": {
        "description": "PLANEADO: fase 3 (Linha do Hospital assumida, U2/U3/S2 prolongados até ao Pediátrico) com o SMTUC Ep225",
        "label": "Fase 3 (planeado)",
        "smtuc": "smtuc_atual",
        "metro": "metro_fase3_planeado",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_fase3",
    },
    "fase3_metade": {
        "description": "PLANEADO (sensibilidade): fase 3 com só metade das viagens prolongadas até ao Pediátrico, SMTUC Ep225",
        "label": "Fase 3, metade das viagens (planeado)",
        "smtuc": "smtuc_atual",
        "metro": "metro_fase3_planeado_metade",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_fase3_metade",
    },
    # PROPOSTAS (N4.5, degrau E; hipotético): D (fase3) com o SMTUC de uma proposta aprovada (N4.4,
    # data/propostas/E<n>.json) - o MESMO metro planeado e o MESMO dia de D, por isso fase3 -> E<n>
    # muda só o horário SMTUC.
    "proposta_e1": {
        "description": "PROPOSTA (hipotético) E1: fase 3 planeada com o SMTUC de data/propostas/E1.json (a 7 acaba nos HUC; +2 viagens da 21R para Taveiro)",
        "label": "E1 (proposta)",
        "smtuc": "smtuc_proposta_e1",
        "metro": "metro_fase3_planeado",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_proposta_e1",
    },
    "proposta_e2": {
        "description": "PROPOSTA (hipotético) E2: fase 3 planeada com o SMTUC de data/propostas/E2.json (a 6 e a 6F acabam na Praça da República; +2 viagens da 21R para Taveiro)",
        "label": "E2 (proposta)",
        "smtuc": "smtuc_proposta_e2",
        "metro": "metro_fase3_planeado",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_proposta_e2",
    },
    "proposta_e3": {
        "description": "PROPOSTA (hipotético) E3: fase 3 planeada com o SMTUC de data/propostas/E3.json (o E2 e o 2.º autocarro da 54 fora da ponta da manhã)",
        "label": "E3 (proposta)",
        "smtuc": "smtuc_proposta_e3",
        "metro": "metro_fase3_planeado",
        "reference_day": "2026-11-09",
        "reference_time": "08:20:00",
        "output_suffix": "_proposta_e3",
        # O 2.º autocarro da 54 já está no horário: as páginas mostram só o horário em vigor, sem as
        # variantes otimizado/melhorado (Scenario.wait_variants; decisão do utilizador, N4.6).
        "wait_variants": False,
    },
}
DEFAULT_SCENARIO = "antes"

DEFAULT_BGRI_GPKG_PATH = "data/dadospopulacaoBGRI/BGRI2021_0603.gpkg"
DEFAULT_BGRI_LAYER = "BGRI2021_0603"
DEFAULT_OUTPUT_GAP_CSV = "outputs/population/bgri_transport_gap.csv"

# Catálogo de polos de emprego e outros locais concorridos (ver population/points_of_interest.py
# para a fonte/raciocínio de cada estimativa - este CSV é gerado a partir desse ficheiro).
POINTS_OF_INTEREST_CSV = "data/points_of_interest.csv"

# Transbordo metro <-> autocarro (visualizations/integration.py, overlap/transit.py): tempo mínimo
# para mudar de veículo = distância real entre as duas paragens usadas ÷ WALK_SPEED_M_MIN + esta
# margem (sair do veículo, atravessar, chegar antes da partida). Antes assumia-se 0 min - ligações
# "à mesma hora" contavam como perfeitas, apesar de as paragens estarem a 20-250 m.
TRANSFER_BUFFER_MIN = 1.0

# Raio (m) à volta das paragens de autocarro com o nome pedido que ainda contam como o mesmo nó /
# a mesma origem (overlap.transit._node_stop_ids). 250 m cobre Parque 2 (a 178 m do metro de
# Portagem, de onde a 54 sai no Ep225) e as paragens de Portagem (até 248 m do metro), sem chegar
# à paragem seguinte de cada linha.
INTEGRATION_STOP_RADIUS_M = 250.0

# Os 2 nós de integração linha 54 <-> Metrobus analisados (fonte única para
# scripts/regenerate.py e scripts/search_phase_shift.py - não duplicar estes argumentos).
INTEGRATION_SITES: tuple[dict, ...] = (
    {
        "name": "Portagem",  # chegadas a Portagem vindas da margem esquerda: 54 (de Portela) + 38 (de Santa Clara)
        "metro_stop_ref": "Portagem",
        "bus_stop_ref": "Portagem",
        "line_number": ("54", "38"),
        "metro_origin_ref": "Portela",
        # Origem POR LINHA (decidido a 2026-11-16, D2.4): a 38 nunca passa em Portela do Mondego
        # (Santa Clara <-> Polo II), por isso com uma origem comum contribuía 0 passagens e o nó
        # era só a 54. Santa Clara -> Polo II passa em "Portagem (Parque Manuel Braga)" (Ep212) /
        # "Parque 2" (Ep225), como a 54 vinda de Portela.
        "bus_origin_ref": {"54": "Portela do Mondego", "38": "Santa Clara (Junta de Freguesia)"},
        "output_prefix": "l54_38",
        "output_subdir": "portagem",
        "fixed_html_name": "l54_38_all.html",
        # Sentido do metro apanhado no nó (bus->metro): o que passa DEPOIS em Vale das Flores =
        # sentido Serpins. Por paragem e não por direction_id/route_id: esses códigos mudam de feed
        # para feed (sintético: sentido 1 / rota LOUSA; GTFS oficial 2025: sentido 0 / rota 3606).
        "reverse_metro_towards_ref": "Vale das Flores",
        # Sentido NORTE (bus->metro), só INFORMATIVO (decidido a 2026-11-24): na fase 2 o metro
        # continua de Portagem para Coimbra B (U1/S1) e para a República (U2/S2) - provavelmente
        # o transbordo mais usado (a 54 termina em Parque 2; a 38 segue ela própria para Polo
        # II). Conta qualquer ramo (mediana fase 2: 4,5 min sul vs 5,7 min norte). Aparece na
        # página de integração, nos snapshots (esperas_54) e na comparação, mas NÃO entra na
        # busca do desvio de fase (o par -10/0 continua a otimizar só os 4 sentidos acima; com
        # o norte no objetivo o ótimo mudava por ~0,1 min). Não existe na fase 1 (o metro acaba
        # em Portagem); existe em todos os cenários com o metro da fase 2. Ver
        # overlap.transit.informative_reverse_senses.
        "informative_reverse_senses": (
            {
                "key": "norte",
                "label": "metro para norte (Coimbra B ou República)",
                "towards_refs": ("Coimbra B", "República"),
                "scenarios": ("fase2", "fase2_ep212", "fase3", "fase3_metade", "proposta_e1", "proposta_e2", "proposta_e3"),
            },
        ),
    },
    {
        "name": "Portela",  # Portagem -> Portela, linha 54
        "metro_stop_ref": "Portela",
        "bus_stop_ref": "Portela do Mondego",
        "line_number": "54",
        "metro_origin_ref": "Portagem",
        "bus_origin_ref": "Portagem",
        "output_prefix": "l54",
        "output_subdir": "portela",
        "fixed_html_name": "l54_all.html",
        "reverse_metro_towards_ref": "Portagem",  # sentido Portagem, a passar por Portela
    },
)

# Desvios de fase da linha 54 em Portela/Portagem, decididos com `scripts/search_phase_shift.py`:
# busca em meio ciclo de cada proposta e escolha do desvio com menos regressões e, depois, a menor
# espera total dos 4 sentidos (transbordo a pé incluído). Correr de novo e atualizar aqui sempre
# que os horários mudarem.
# DECIDIDO a 2026-11-16 (D2.4/D2.6): um só par para todos os cenários, o ótimo da REDE DA FASE 2
# (cenário fase2: SMTUC Ep225 + Metro NeTEx), que é para onde vai a proposta. No cenário
# "antes" (com a 38 já a contar em Portagem) a busca daria 0 / -10; o -10 otimizado só perde lá
# 0,1 min num sentido (Portagem metro->bus 19.02 -> 19.13).
# Histórico (reports/metricas/busca_fase_54_*.csv): metro sintético -11/-10 (sem transbordo
# -16/-8); metro oficial fase 1 sem a 38: -10 / 0.

# "otimizado": mesmo nº de viagens e ciclo de 40 min, só desloca a partida. Na fase 2, -10 min
# melhora 3 dos 4 sentidos sem piorar nenhum (soma das medianas 49.5 -> 48.6; Portagem
# metro->bus 19.0 -> 18.5, Portagem bus->metro 4.5 -> 4.0, Portela bus->metro 6.3 -> 6.3).
LINE_54_OPTIMIZED_PHASE_SHIFT_MIN = -10.0

# "melhorado": 2º autocarro no ciclo (40 -> 20 min, +1 autocarro/motorista), SEM desvio. Na fase 2
# nenhum desvio do melhorado evita piorar 1 sentido; 0 é o de menor espera total (soma 38.0:
# Portagem metro->bus 19.0 -> 9.1, Portela metro->bus 19.8 -> 17.7; piora Portela bus->metro
# 6.3 -> 6.8).
LINE_54_MELHORADO_PHASE_SHIFT_MIN = 0.0

# Parede FeedNPlay (feednplay_dashboard.html) - toggles independentes: FEEDNPLAY_CLICK_TO_ADVANCE
# liga/desliga poder clicar/tocar nas zonas ◀/▶ (o dwell fica sempre ativo); FEEDNPLAY_PREVIEW_MODE
# troca a escala de fonte da parede por um tamanho de secretária normal, para pré-visualizar no PC.
FEEDNPLAY_CLICK_TO_ADVANCE: bool = True
FEEDNPLAY_PREVIEW_MODE: bool = True
FEEDNPLAY_PREVIEW_BASE_FONT_PX = 16

# Mapa base dos mapas Folium (visualizations/basemap.py). A CARTO (Positron) exige chave desde
# set/2026 - sem ela os tiles saem com a marca "API KEY REQUIRED". Chave gratuita para uso não
# comercial, sem conta: https://carto.com/basemaps/apikey. Põe-na em src/config_local.py (fica
# visível no HTML gerado, como qualquer chave de tiles, mas fora do git). None = Esri Light Gray.
BASEMAP_CARTO_KEY: str | None = None


r"""
Runbook (comandos manuais) - caminhos relativos à raiz do repo; o executável do Python é o do
ambiente conda `smtuc312` (o teu caminho pessoal pode ir num docstring de src/config_local.py).

Regenerar tudo (sai com código 1 se alguma secção falhar):
    python scripts/regenerate.py

Servir e ver no browser (a partir da raiz do repo):
    python -m http.server 8000

Nota: todas as datas mostradas nas visualizações vêm de resolve_reference_day(scenario=...),
controlada por USE_FIXED_REFERENCE_DAY acima - por omissão (True) cada cenário usa o seu dia fixo
(SCENARIOS[...]["reference_day"]); com a flag a False usam o dia útil mais próximo de "hoje". Um
dia fora do período coberto por um feed do cenário faz o regenerate abortar (ServiceCalendarError).

http://localhost:8000/outputs/dashboard.html
http://localhost:8000/outputs/mockups_dashboard.html
http://localhost:8000/outputs/feednplay_dashboard.html
http://localhost:8000/outputs/overlap/overlap_reachability_now.html
http://localhost:8000/outputs/overlap/overlap_lines_map.html
http://localhost:8000/outputs/overlap/overlap_temporal_breakdown.html
http://localhost:8000/outputs/population/bgri.html

Integração linha 54 <-> Metrobus (nós em INTEGRATION_SITES; cada página tem os sentidos
metro->autocarro e autocarro->metro, espera de transbordo e equidade temporal):
http://localhost:8000/outputs/integration/portela/l54_all.html
http://localhost:8000/outputs/integration/portagem/l54_38_all.html
Outros cenários: as mesmas páginas em integration/<nó><sufixo>/ (ex.: portela_fase2/,
portagem_fase2_ep212/); overlap/isócronas em overlap/*<sufixo>.html.

Comparações de cenários (COMPARISON_PAIRS; números de scripts/snapshot_metrics.py):
http://localhost:8000/outputs/comparacao/antes_sem54_vs_antes.html   (só a linha 54)
http://localhost:8000/outputs/comparacao/antes_vs_fase2_ep212.html   (só o metro)
http://localhost:8000/outputs/comparacao/fase2_ep212_vs_fase2.html   (só o horário SMTUC)
http://localhost:8000/outputs/comparacao/antes_vs_fase2.html         (os dois)
"""


# ------------------------------------------------------------------------------------------------
# Valores locais/privados: src/config_local.py (ignorado pelo git; modelo em config_local.example.py)
# ------------------------------------------------------------------------------------------------
# Carregado pelo caminho deste ficheiro (não por import), para funcionar igual a partir de
# qualquer ponto de entrada (testes, scripts). Só pode SOBREPOR constantes que já existam
# aqui (um nome desconhecido é quase sempre um erro de escrita - avisa em vez de o ignorar).
def _apply_local_overrides() -> list[str]:
    import importlib.util
    from pathlib import Path

    path = Path(__file__).with_name("config_local.py")
    if not path.exists():
        return []
    spec = importlib.util.spec_from_file_location("_smtuc_config_local", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    applied: list[str] = []
    for name, value in vars(module).items():
        if not name.isupper():
            continue
        if name not in globals():
            print(f"[WARNING] config_local.py: '{name}' não existe em config.py - ignorado")
            continue
        globals()[name] = value
        applied.append(name)
    return applied


LOCAL_OVERRIDES: list[str] = _apply_local_overrides()
