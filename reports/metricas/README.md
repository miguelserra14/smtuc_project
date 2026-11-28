# Números de controlo: antes e depois de cada troca de dados

Gerados por `scripts/snapshot_metrics.py` e `scripts/search_phase_shift.py`. Os ficheiros não se substituem: cada troca de dados acrescenta um snapshot novo e o diff contra o anterior.

**Registos em vigor** (auditoria de 2026-11-28): `em_vigor.csv` lista os registos que o código atual tem de reproduzir, número a número, e o cenário de cada um. Os outros ficheiros são história: ficaram para trás por mudanças intencionais, documentadas nos `diff_*.csv`.

- `python scripts/snapshot_metrics.py verificar` recalcula-os (um snapshot por cenário, cerca de 3 a 4 min) e sai com erro se algum número mudou, se faltar um registo ou se os dados já não forem os do registo. Corre-se antes de commitar qualquer mudança de cálculo ou de dados.
- Uma mudança intencional faz-se com registos novos, o diff contra os anteriores e a atualização do `em_vigor.csv`, tudo no mesmo commit.
- `test_snapshot_metrics` confere que a lista é coerente: cada registo existe e é do cenário indicado, e cada cenário do `config` tem registos com as secções por omissão. A 28/11/2026 os 17 registos em vigor saíram iguais.

| Ficheiro | O que é |
|---|---|
| `sintetico.csv` | **Antes** (D0.2, 2026-11-16): SMTUC Ep212 + Metro **sintético** fase 1 |
| `sintetico_fase2.csv` | Metro sintético da fase 2 com o SMTUC Ep212 a 2026-05-11 (slide da fase 2 até à D2.7; sem esperas da 54) |
| `oficial_fase2.csv` | **Fase 2 oficial** (D2.7): SMTUC Ep225 + Metro NeTEx AGIT a 2026-11-09, cenário `fase2`, com as esperas da 54 |
| `diff_sintetico_fase2_vs_oficial_fase2.csv` | Diferenças do slide da fase 2 ao trocar o sintético pelo oficial |
| `oficial_fase1.csv` | **Depois** (D1 passo 4, 2026-11-16): SMTUC Ep212 + **GTFS oficial** do Metro (fase 1), ainda com os desvios da 54 do sintético (−11 / −10) e o critério de busca antigo |
| `diff_sintetico_vs_oficial_fase1.csv` | Todas as diferenças entre os dois (305 números) |
| `oficial_fase1_desvios.csv` | O mesmo com os desvios **decididos** (−10 / 0) e o critério novo |
| `oficial_fase1_d24.csv` | D2.4 (mesmos dados): a 38 conta em Portagem com origem própria (Santa Clara) e as paragens do nó incluem as que ficam a ≤ 250 m. Linha de base até ao T3 |
| `oficial_fase1_t3.csv` | T3 (2026-11-24, mesmos dados): overlap temporal só com o serviço do dia de referência. É a linha de base atual (`test_snapshot_metrics.py`) |
| `oficial_fase2_t3.csv` | O mesmo para o cenário `fase2` |
| `oficial_fase2_norte.csv` | Cenário `fase2` (2026-11-24, mesmos dados): + o sentido informativo Portagem autocarro→metro para norte. Linha de base atual da fase 2 |
| `diff_oficial_fase2_t3_vs_norte.csv` | Diferenças (12 números novos, só esse sentido; a busca de fase não muda) |
| `oficial_fase2_ep212.csv` | **Cenário `fase2_ep212`** (N1, 2026-11-26): contrafactual, Metro fase 2 com o SMTUC Ep212 a 2026-11-09 (as mesmas 2373 viagens do Ep212 a 11/05). Separa as mudanças de setembro: `antes` → `fase2_ep212` é só o metro, `fase2_ep212` → `fase2` é só o horário SMTUC (Como Vou + o que mudou de março a setembro). Os registos `oficial_fase1_t3` e `oficial_fase2_norte` não mudaram |
| `n2_redundancia_antes.csv`, `n2_redundancia_fase2_ep212.csv`, `n2_redundancia_fase2.csv` | **Redundância viagem a viagem** (N2.1, 2026-11-26; só a secção opcional `redundancia`, `--secoes redundancia`): autocarros·km e autocarros·hora a par do metro no dia de referência de cada cenário, no total, por linha e por corredor do metro. Mesma regra da extensão a par do metro; nenhum número dos outros registos mudou. Regravados com `--force` no N2.2 só com 24 números novos cada (desperdício e semana-tipo; os outros iguais) |
| `oficial_fase1_sem54.csv`, `n2_redundancia_antes_sem54.csv` | **Cenário `antes_sem54`** (A′, N2.3, 2026-11-26): a rede da fase 1 sem a linha 54 (Ep212 filtrado em memória, vista `smtuc-sem-54`; mesmos metro e dia). Sem esperas nem busca da 54 (secções omitidas) |
| `n2_isocronas_nos_<cenário>.csv` (antes, antes_sem54, fase2_ep212, fase2) | **Isócronas a partir dos nós de integração** (N2.4, 2026-11-26; secção opcional `isocrona_nos`): estações Portagem e Portela, média das partidas de 10 em 10 min das 07:30 às 09:20 |
| `planeado_fase3.csv`, `planeado_fase3_metade.csv` | **PLANEADOS** (N3.3, 2026-11-27): cenários `fase3` (D) e `fase3_metade` (sensibilidade) = C com o metro planeado da Linha do Hospital (mesmo SMTUC Ep225, mesmo dia). Todas as secções, incluindo as opcionais `redundancia` e `isocrona_nos`. Não são dados oficiais |
| `n3_isocrona_huc_fase2.csv`, `n3_isocrona_huc_fase3.csv`, `n3_isocrona_huc_fase3_metade.csv` | N3.4 (2026-11-27): secção opcional `isocrona_huc` em C, D e na sensibilidade - isócronas a partir do ponto FIXO dos Hospitais (H.U.C.) (`config.HOSPITAL_ISOCHRONE_ORIGIN`, a estação do KMZ), média das partidas 07:30-09:20 |
| `proposta_e1.csv`, `proposta_e2.csv`, `proposta_e3.csv` | N4.5 (2026-11-28): secções por omissão dos cenários E1-E3 (HIPOTÉTICOS: D com o SMTUC de `data/propostas/E<n>.json`) |
| `n4_redundancia_fase3.csv`, `n4_redundancia_proposta_e1.csv` .. `_e3.csv` | N4.5: secção opcional `redundancia` em D e nas propostas |
| `n4_acesso_poi_proposta_e1.csv` .. `_e3.csv` | N4.5: secção opcional `acesso_poi` nas propostas |
| `n4_acesso_poi_fase2.csv`, `n4_acesso_poi_fase3.csv` | N4.1 (2026-11-28): secção opcional `acesso_poi` em C e D: por ponto de interesse do catálogo (todos os 28), a população que lá CHEGA em ≤ 30 min (pesquisa "chegar até" na vista invertida no tempo), média das chegadas 08:00-09:40 de 20 em 20 min |
| `diff_oficial_fase1_d24_vs_t3.csv`, `diff_oficial_fase2_vs_t3.csv` | Diferenças do T3 (só colunas `temporal_*`) |
| `diff_oficial_fase1_desvios_vs_d24.csv` | Diferenças da D2.4 (19 números: só esperas em Portagem e a busca de fase) |
| `busca_fase_54_oficial_fase1_com_38.csv` | Busca de desvio no cenário `antes` com a 38: daria 0 / −10 |
| `busca_fase_54_fase2_oficial.csv` | Busca de desvio na rede da **fase 2 oficial** (cenário `fase2_oficial`): −10 / 0, os valores adotados |
| `diff_oficial_fase1_vs_desvios.csv` | Diferenças da decisão dos desvios (26 números: só as propostas e a busca) |
| `busca_fase_54_sintetico.csv` | Busca de desvio da 54 no sintético, com transbordo a pé (passo 0.2: −11 / −9) |
| `busca_fase_54_sintetico_sem_transbordo.csv` | Idem com a regra antiga (transbordo 0): reproduz os −16 / −8 originais |
| `busca_fase_54_oficial_fase1.csv` | Busca de desvio da 54 com o Metro oficial, critério antigo (−20..+20 nas duas propostas) |
| `busca_fase_54_oficial_fase1_alargada_40.csv` | Idem de −40 a +40: mostra os ótimos espúrios fora de meio ciclo (−28 / +28) |
| `busca_fase_54_oficial_fase1_meio_ciclo.csv` | Busca com o critério **atual** (meio ciclo; sem regressões e menor espera total): −10 / 0 |

Para reproduzir: `python scripts/snapshot_metrics.py diff reports/metricas/sintetico.csv reports/metricas/oficial_fase1.csv`.

## Metro sintético → GTFS oficial (fase 1)

Só mudou o metro. SMTUC, BGRI, dia de referência (2026-05-11, 08:20) e parâmetros são iguais.

Verificação independente no ficheiro bruto oficial: 291 viagens por dia útil; 62 chegadas a Portagem vindas de Portela e 57 a Portela vindas de Portagem, iguais aos PDFs; 142 partidas de Portagem sentido Vale das Flores, com intervalo mediano de 7 min.

**Esperas da 54 no horário atual** (mediana em min; cobertura = % com espera ≤ 10 min):

| Sentido | Sintético | Oficial |
|---|---|---|
| Portagem metro→autocarro | 27 (24 %) | 26,0 (21 %) |
| Portagem autocarro→metro | 12 (43 %) | **2 (90 %)** |
| Portela metro→autocarro | 16 (23 %) | 15,3 (21 %) |
| Portela autocarro→metro | 14 (43 %) | **7,7 (67 %)** |

- **Autocarro→metro melhora muito** porque o sintético não tinha os vaivéns urbanos Portagem ↔ Vale das Flores (172 por dia útil no oficial, contando os dois sentidos).
- **Metro→autocarro quase não muda**: é a 54 (de 40 em 40 min) que limita a espera.
- **Transbordos a pé**: Portagem 1,40 min (32 m; antes 1,28) e Portela 2,42 min (113 m; antes 2,39).

**Overlap**:
- Temporal: 58,9 % → **92,3 %** dos candidatos espaciais (8255 → 14 115 ocorrências), por haver muito mais metros.
- Espacial: paragens em overlap 52 → 59; extensão de linhas SMTUC em overlap 85,4 → 103,6 km. As coordenadas são as oficiais, e há uma paragem nova (Alto de São João).
- Linhas com overlap: 68 → 68.

**Isócronas e população**: tempo médio ponderado 39,4 → 39,5 min; população a ≤ 10 min do estádio 14 441 → 14 141; população sem oferta 13 705 → 13 701. Variações abaixo de 3 %.

**Busca de desvio da 54** (ranking: mais sentidos melhorados, depois menos regressões, depois menor soma de medianas):

| Proposta | Sintético | Oficial |
|---|---|---|
| Otimizado (mesmas viagens) | −11: 3 melhorados / 1 regressão | −11: **2 / 2** (soma 50,2); −10: 1 / 0 (soma 50,2) |
| Melhorado (2.º autocarro, 20 min) | −9: 3 / 1; −10: 2 / 0 | −18: **3 / 1** (soma 39,4); −20: 2 / 0 (soma 34,7) |

## Decisão dos desvios (2026-11-16)

O critério de busca mudou:

- **Antes:** mais sentidos melhorados primeiro, com −20..+20 nas duas propostas.
- **Agora:** a busca fica em meio ciclo de cada proposta (±20 no otimizado, ±10 no melhorado). Escolhe-se o desvio que **não piora nenhum sentido**, com a menor espera total, e em empate o mais pequeno.

Com o critério antigo, os desvios grandes ganhavam por efeito de borda (a 1.ª ou a última viagem do dia a entrar ou sair) e aceitavam piorar um sentido para melhorar outro.

| Proposta | Desvio | Efeito (mediana, min) | Soma |
|---|---|---|---|
| Otimizado (mesmas viagens) | **−10** (era −11) | Portagem metro→autocarro 26,0 → 25,2; os outros 3 sentidos iguais | 50,2 |
| Melhorado (2.º autocarro, 20 min) | **0** (era −10) | Portagem metro→autocarro 26,0 → 15,0; os outros 3 sentidos iguais | 40,0 |

Com a regra antiga do transbordo (0 min), os desvios seriam −13 / −3.

## D2.4 e D2.6: linha 38 e desvios na rede da fase 2 (2026-11-16)

Decisões do utilizador:
- A 38 fica no nó de Portagem com **origem própria**. Antes partilhava a origem da 54 ("Portela do Mondego"), onde nunca passa, e contribuía 0 passagens. Agora conta no sentido Santa Clara → Polo II, que chega a Portagem vindo da margem esquerda, como a 54 vinda de Portela: 14 passagens por dia útil, com 3,23 min de transbordo a pé.
- Em Portagem, autocarro→metro continua a contar **só o sentido Vale das Flores/Serpins** (o da fase 1), mesmo na fase 2.
- **Um só par de desvios** para todos os cenários: −10 / 0, o ótimo da rede da fase 2.

Efeito no `antes` (`diff_oficial_fase1_desvios_vs_d24.csv`):
- Portagem metro→autocarro passa de 26,0 para 19,0 min de mediana, porque a 38 junta passagens à 54.
- Portagem autocarro→metro passa de 2 para 4 min, porque as chegadas da 38 são na paragem do Parque Manuel Braga, mais longe.
- Portela não muda.

Uma linha com viagens no dia que nunca passa no nó depois da sua origem passa a ser um **erro**. Antes contribuía 0 passagens sem aviso.

Busca na fase 2 oficial (`busca_fase_54_fase2_oficial.csv`):
- **Otimizado −10:** melhora 3 dos 4 sentidos sem piorar nenhum (soma das medianas 49,5 → 48,6).
- **Melhorado 0:** nenhum desvio evita piorar um sentido; o 0 é o de menor espera total (38,0).
- **No `antes`:** a busca daria 0 / −10. O −10 do otimizado só perde lá 0,1 min num sentido.

## Metro sintético → oficial na fase 2 (D2.7, 2026-11-16)

Mudam o metro (NeTEx oficial), o SMTUC (Ep225) e o dia (2026-11-09). Os números do slide da fase 2 passam a ser oficiais:
- **Overlap temporal:** 82,6 % → 97,8 % dos candidatos espaciais.
- **Overlap espacial:** estações em overlap 88 → 94 e linhas SMTUC com overlap 94 → 86. A extensão em overlap fica igual (338 km). O salto face aos 104 km da fase 1 vem da rede da fase 2 (Baixa, Coimbra B) e já existia no sintético.
- **Isócronas e população:** o tempo médio ponderado a partir do estádio passa de 37,9 para 35,7 min; as partidas por dia sobem 1,5 %.
- **Esperas da 54** (novas no slide): Portagem metro→autocarro 19,0 min e autocarro→metro 4,5 min; Portela 19,8 e 6,3 min (mediana).

## Overlap temporal só no dia de referência (T3, 2026-11-24)

Mesmos dados e parâmetros; muda só a regra do overlap temporal, aprovada pelo utilizador. Antes comparavam-se padrões semanais: as passagens de dias úteis, sábados e domingos somavam-se, e um serviço sem calendário contava como "partilhado". Agora contam só as viagens SMTUC e do metro que circulam no dia de referência (feriados como domingo), como nas outras métricas. Mudam só as colunas `temporal_*`; frequências, esperas, isócronas e população ficam iguais.

| | Antes: semana | Antes: dia | Fase 2: semana | Fase 2: dia |
|---|---|---|---|---|
| Passagens SMTUC junto ao metro | 15 292 | 4 971 | 35 553 | 10 294 |
| …com um metro a ≤ 5 min | 14 115 | 4 651 | 34 785 | 9 840 |
| % | 92,3 % | 93,6 % | 97,8 % | 95,6 % |
| Linhas com overlap temporal | 82 | 74 | 88 | 82 |

- As contagens descem cerca de 70 % por passarem de uma semana somada a um dia útil; a percentagem quase não muda.
- Deixam de ter overlap as linhas que não circulam no dia de referência: no `antes` 5F, 10F, 18F, 22F, 23F, 28F, 47F e 50M; na fase 2 18F, 22F, 23F, 28F, 36F e 47F.

## Portagem autocarro→metro para norte, informativo (2026-11-24)

Mesmos dados. Na fase 2 o metro continua de Portagem para Coimbra B (U1, S1) e para a República (U2, S2). O sentido norte é provavelmente o transbordo mais usado: a 54 termina em Parque 2 e a 38 segue ela própria para Polo II. Entra como **métrica informativa**, só no cenário `fase2` (decisão do utilizador):
- **Conta a primeira partida em qualquer dos ramos:** 153 partidas por dia, tantas como para sul (150).
- **Fica fora da busca do desvio de fase.** O par −10 / 0 continua a otimizar só os 4 sentidos. Com o norte no objetivo o ótimo mudava, mas só por ~0,1 min.
- **No `antes` não existe**, porque o metro acaba em Portagem. O snapshot do `antes` não muda.

| Portagem autocarro→metro (54+38, mediana) | atual | otimizado (−10) | melhorado (0) |
|---|---|---|---|
| Sul (sentido contado) | 4,5 min | 4,0 min | 4,5 min |
| Norte, qualquer ramo | 5,7 min | 5,8 min | 5,8 min |

Por ramo (análise de 2026-11-24, horário atual): só Coimbra B 9,8 min; só República 6,8 min (média 11,3 e p90 21, por causa de buracos de até 41 min).

Na mesma altura, uma origem ou um sentido que não existe no feed passa a ser um **erro**. Antes, a lista vazia de paragens desligava o filtro de sentido e contava os dois sentidos: o metro "vindo de Coimbra B" no feed da fase 1 dava as 257 passagens. Nenhum número publicado dependia disso.

## Metro novo com a rede antiga: cenário `fase2_ep212` (N1, 2026-11-26)

Contrafactual para separar as duas mudanças de setembro de 2026: o metro da fase 2 e a reorganização SMTUC do Como Vou. As duas entraram no **mesmo dia, 10/09/2026** (avisos SMTUC de 09/09; o GTFS Ep225 do Município só é válido a partir de 18/09), por isso a rede real nunca as separou: esta rede nunca existiu. O cenário junta o Metro da fase 2 ao SMTUC Ep212 no dia da fase 2. O `calendar.txt` do Ep212 vai até 31/12/2026, por isso não houve transformação de dados: são as mesmas 2373 viagens de 11/05.

| | `antes` (A) | `fase2_ep212` (B) | `fase2` (C) |
|---|---|---|---|
| Linhas SMTUC com troços a ≤ 240 m do metro | 68 | 94 | 86 |
| Paragens SMTUC a ≤ 240 m de uma estação | 59 | 96 | 94 |
| Extensão de linhas SMTUC a par do metro | 103,6 km | 398,2 km | 338,1 km |
| Passagens com um metro a ≤ 5 min | 93,6 % | 95,9 % | 95,6 % |
| Tempo médio a partir do estádio (ponderado) | 39,5 min | 35,3 min | 35,7 min |
| População a ≤ 10 min do estádio | 14 141 | 16 952 | 16 633 |
| População em subsecções sem oferta | 13 701 | 13 701 | 13 534 |
| Portagem metro→autocarro (54+38, mediana, atual) | 19,0 min | 18,5 min | 19,0 min |
| Portela metro→autocarro (54, mediana, atual) | 15,3 min | 19,8 min | 19,8 min |

- **O aumento do overlap vem do metro.** De A para B a extensão a par do metro passa de 104 para 398 km. De B para C o horário SMTUC **reduz-a** em 60 km e tira 8 linhas do overlap.
- **A espera na Portela piora por causa do metro.** O horário da 54 é o mesmo em A e B, e B já tem a espera de C.
- **B → C não é só o Como Vou.** O Ep212 é de 09/03/2026. Dos avisos SMTUC de março a setembro, a única alteração permanente antes do Como Vou é a reestruturação de 14/06 das linhas 5, 5T, 5F, 33 e 33R (as outras são obras, eventos ou horários sazonais); fica assinalada linha a linha nas diferenças de rede (`data/smtuc_alteracoes_2026.csv`). Procurar o horário em vigor a 09/09 fica para depois.
- **A busca do desvio de fase em B daria −10 / +1.** Fica só como registo: o par adotado continua a ser −10 / 0, o ótimo da fase 2.

## Redundância viagem a viagem (N2.1, 2026-11-26)

Registos `n2_redundancia_<cenário>.csv` (`--secoes redundancia`, código em `src/overlap/redundancy.py`). A regra de "a par do metro" é a mesma da extensão a par do metro: um troço entre duas paragens consecutivas ambas a ≤ 240 m de uma estação. Muda a unidade: em vez do percurso representativo de cada sentido, somam-se todas as viagens do dia de referência, cada uma com as suas paragens. Ficam as mesmas linhas das métricas por linha (número < 100), por isso as viagens são menos do que as 2373 do Ep212 com todas as linhas.

| Dia útil de referência | A (fase 1) | B (metro fase 2 + Ep212) | C (Como Vou) |
|---|---|---|---|
| Viagens SMTUC | 2110 | 2110 | 1970 |
| Autocarros·km | 16 472 | 16 472 | 16 055 |
| Autocarros·km a par do metro | 815 (4,9 %) | 2443 (14,8 %) | 1970 (12,3 %) |
| Autocarros·hora a par do metro | 70 | 194 | 150 |

- Conferido com as métricas por linha: por linha, autocarros·km a par do metro ÷ (viagens × extensão a par do metro por sentido) tem mediana 1,00 em A e em C. Os desvios vêm das viagens curtas e das variantes.
- O corredor do metro de cada troço são as estações mais próximas das duas pontas; as plataformas "(asc)"/"(desc)" contam como uma estação. Em A o mais carregado é Parque–Portagem; em B e C são Mercado–República e Açude–Casa do Sal.

## Desperdício: CO2 e ano estimado (N2.2, 2026-11-26)

Os fatores estão em `src/config.py` (`WASTE_*`), com as fontes de `reports/estatisticas.txt`: frota de 118 autocarros com 46 elétricos, repartida por igual por todas as linhas; 0,45 L/km e 2,68 kg CO2/L no gasóleo; 0,65 kWh/km e 0,097 kg CO2/kWh na eletricidade. Dá 0,76 kg CO2 por autocarro·km. Não há euros (decisão do utilizador).

O ano é uma **estimativa**: semana-tipo × 52. A semana-tipo é o dia útil de referência × 5 mais o sábado e o domingo mais próximos dele dentro do período do feed e fora de feriados. Cada dia usa o seu serviço GTFS. Não se descontam feriados nem agosto. O Ep225 só cobre até 12/11/2026, por isso não se podia usar a semana de 09/11 inteira; em todos os cenários o fim de semana é o anterior ao dia de referência.

| A par do metro | A (fase 1) | B (metro fase 2 + Ep212) | C (Como Vou) |
|---|---|---|---|
| Dia útil: autocarros·km / t CO2 | 815 / 0,6 | 2443 / 1,9 | 1970 / 1,5 |
| Sábado / domingo: autocarros·km | 566 / 370 | 1688 / 970 | 1123 / 644 |
| Ano estimado: autocarros·km | 260 600 | 773 400 | 604 100 |
| Ano estimado: autocarros·hora | 21 800 | 59 800 | 45 300 |
| Ano estimado: t CO2 | 198 | 588 | 459 |

- Substitui as contas à mão de `reports/estatisticas.txt` (503 574 km/ano e ~383 t CO2/ano na fase 1). Essas partiam de 85,4 km de extensão, viagens = 19 h ÷ intervalo médio e 365 dias iguais. Calculado viagem a viagem, a fase 1 dá cerca de metade.
- Linhas com mais CO2 por ano: A 7T, 24T, 33; B 7T, 29, 24T; C 5, 24T, 29.

## Rede da fase 1 sem a 54 (A′, N2.3, 2026-11-26)

O cenário `antes_sem54` é o `antes` com a linha 54 tirada do Ep212 em memória: não há ficheiros novos, e a cache de métricas tem assinatura própria. Comparado com `oficial_fase1_t3` (A), só mudam números ligados à 54:

- **Linhas:** desaparece a linha 54. Todas as outras linhas têm exatamente os mesmos números.
- **Overlap:** menos 1 linha e menos 1,7 km de extensão a par do metro (de 103,6 para 101,9 km).
- **População:** a população sem oferta e as isócronas do estádio não mudam (13 701 pessoas; 39,5 min). Só as partidas na área de influência das paragens descem 0,7 %: todas as subsecções servidas pela 54 têm outra linha.
- **Redundância:** a 54 faz 34,5 autocarros·km por dia útil a par do metro (4,2 % dos 815 de A).
- **Esperas da 54:** omitidas em A′, porque não há 54.

O contributo da 54 não aparece na cobertura nem no estádio. Fica para as isócronas a partir da Portela e da Portagem (N2.4) e para as esperas da integração.

## Isócronas a partir dos nós de integração (N2.4, 2026-11-26)

A origem é a estação do metro de cada nó (`INTEGRATION_SITES`). Não se usa uma só hora de partida: com uma hora só, uma linha de 40 em 40 min como a 54 conta ou não conforme a hora calha. Às 08:20, por exemplo, a 54 sai da Portela às 08:40 e da Portagem às 08:20, numa paragem a uns passos da estação, e nunca é apanhada. Por isso cada valor é a média das partidas de 10 em 10 min das 07:30 às 09:20 (`NODE_ISOCHRONE_*` no config): a de quem chega ao nó a uma hora qualquer da ponta da manhã.

| Média das partidas | A′ (sem a 54) | A (fase 1) | B (metro fase 2 + Ep212) | C (Como Vou) |
|---|---|---|---|---|
| Portela: tempo médio ponderado | 47,0 min | 46,0 min | 44,1 min | 43,9 min |
| Portela: população a ≤ 30 min | 51 136 | 52 375 | 55 978 | 57 313 |
| Portagem: tempo médio ponderado | 33,0 min | 33,0 min | 33,0 min | 33,5 min |
| Portagem: população a ≤ 30 min | 83 477 | 83 477 | 83 222 | 81 750 |

- **A 54 conta na Portela e não na Portagem.** A partir da Portela tira cerca de 1 min ao tempo médio e põe mais ~1 200 pessoas a ≤ 30 min. A partir da Portagem não muda nada: tudo o que a 54 alcança dali também se alcança por outras linhas.
- **O metro da fase 2 melhora a Portela** (A → B, −1,9 min). O Como Vou melhora-a um pouco mais (−0,2 min) e piora um pouco a Portagem (+0,5 min, −1 500 pessoas a ≤ 30 min).

## Fase 3 planeada: a Linha do Hospital (N3.3, 2026-11-27)

O horário é **assumido** (`data/gtfs/metro/fase3_planeado*`, `build_feeds.extend_to_hospital`). As viagens U2, U3 e S2 da República seguem até ao Pediátrico; na sensibilidade, só uma em cada duas. De C para D só muda o metro: o SMTUC (Ep225) e o dia (09/11/2026) são os mesmos.

| | C (Como Vou) | D (fase 3, planeado) | D, metade das viagens |
|---|---|---|---|
| Paragens SMTUC a ≤ 240 m de uma estação | 94 | 115 | 115 |
| Extensão de linhas SMTUC a par do metro | 338,1 km | 382,8 km | 382,8 km |
| Passagens nessas paragens com um metro a ≤ 5 min | 95,6 % | 96,1 % | 92,4 % |
| Autocarros·km a par do metro num dia útil | 1970 | 2404 | 2404 |
| Autocarros·hora a par do metro num dia útil | 150 | 186 | 186 |
| t CO₂ por ano a par do metro (estimativa) | 459 | 563 | 563 |
| Portagem: população a ≤ 30 min (média das partidas) | 81 750 | 82 424 | 82 133 |

- **A Linha do Hospital cria redundância nova.** Mais 434 autocarros·km por dia útil passam a correr a par do metro. As linhas que mais ganham extensão a par do metro são a 6, a 19T, a 36F, a 29 e a 16G.
- **Com metade das viagens, a redundância espacial é a mesma** (a regra só olha para a distância às estações). Só desce o overlap temporal: em menos passagens há um metro a ≤ 5 min.
- As esperas da 54, a busca do desvio de fase, a população sem oferta e o tempo médio a partir do estádio não mudam.

## O que a Linha do Hospital torna redundante (N3.4, 2026-11-27)

Página `outputs/redundancia/aumento_fase2_vs_fase3.html` (CSV ao lado, mais `_corredores.csv`). As isócronas dos HUC partem de um ponto fixo, que em C ainda não tem estação.

| | C (Como Vou) | D (fase 3, planeado) | D, metade das viagens |
|---|---|---|---|
| HUC: tempo médio ponderado (média das partidas) | 46,6 min | 41,6 min | 42,9 min |
| HUC: população a ≤ 30 min | 51 161 | 60 828 | 56 926 |
| Autocarros·hora a par do metro por ano (estimativa) | 45 298 | 56 258 | igual a D |

- **Capacidade ao lado da linha nova:** 35,5 autocarros·hora por dia útil (cerca de 10 960 por ano) nos corredores com uma estação nova numa ponta, de 19 linhas (a 36F só ao fim de semana). Todo o aumento C → D cai nesses corredores.
- **Linhas com mais aumento (autocarros·km/dia):** 7 (+119), 6 (+90), 29 (+55), 37 (+42) e 19T (+24).
- **Corredores com mais autocarros·km:** Celas – Sereia (92 km, 15 linhas) e Hospitais – Pediátrico (79 km, linhas 6, 6F, 7 e 35).
- **Duas frequências:** com metade das viagens, o overlap temporal destas linhas desce. Por exemplo, a 7 passa de 98 % para 85 % e a 6F de 89 % para 67 %.

## Acesso aos locais de trabalho e de convívio (N4.1, 2026-11-28)

Para cada um dos 28 pontos de interesse, a população que lá chega em ≤ 30 min de transportes públicos, em média pelas chegadas das 08:00 às 09:40. Usa-se a pesquisa "chegar até": o tempo de cada zona é a hora de chegada menos a partida mais tardia que ainda chega a tempo, e por isso inclui a folga à chegada. O acesso conta para todos os pontos, porque a localização é fiável mesmo quando a estimativa de pessoas tem confiança baixa.

- **A Linha do Hospital melhora o acesso aos sítios por onde passa:** ao Pediátrico chegam mais 14 591 pessoas (de 50 241 para 64 832), aos HUC mais 10 381, aos Polo III e ao IPO mais 9 000 a 9 500. Nos outros pontos a diferença é pequena.
- **Os piores servidos ficam iguais de C para D.** O Parque Industrial de Taveiro (incluindo a Critical Software e o IKEA) tem 6 589 pessoas e 68 min em média. A ESTeSC e o Hospital dos Covões rondam as 26 000 pessoas e os 51 min.
- **Média dos 28 pontos:** 51 903 pessoas em C e 54 390 em D.

## Propostas E1-E3 face a D (N4.5, 2026-11-28; hipotético)

Cada proposta é D com o SMTUC de `data/propostas/E<n>.json`: o mesmo metro planeado e o mesmo dia útil, 09/11/2026. Passam todas as regras de exequibilidade do `build_feeds` (máximo de 99 viagens em curso às 08:15, igual a D).

- **Acesso, em pessoas que chegam em ≤ 30 min.** Taveiro (Parque Industrial, Critical Software, IKEA) sobe de 6 589 para 8 599 nas três; a ESAC sobe de 44 511 para 47 510 e o ISCAC de 38 710 para 39 637. No E1 o IPO desce de 63 934 para 63 546. O E3 também sobe o Polo II (41 711 → 42 442), o IPN (51 892 → 52 287) e o ISEC (48 390 → 48 729). Média dos 28 pontos: 54 390 em D, 54 717 no E1, 54 744 no E2 e 54 799 no E3.
- **Redundância.** Os autocarros·hora a par do metro num dia útil passam de 185,7 em D para 180,4 no E1, 175,2 no E2 e 178,1 no E3; o E3 gasta parte das horas libertadas no 2.º autocarro da 54. A rede corre 1 017,0 autocarros·hora em D, 1 000,6 no E1, 999,3 no E2 e 1 011,7 no E3.
- **54, só no E3.** No horário "atual" do E3, com o 2.º autocarro real fora da ponta, a espera mediana metro→autocarro em Portagem desce de 19,0 para 13,7 min. Em Portela fica praticamente igual (19,8 → 19,0), mas a parte das esperas até 10 min sobe de 20,7 % para 37,9 %. Na proposta "melhorado" de D (2.º autocarro o dia todo, simulado) a mediana era 9,1 min em Portagem: a diferença é a ponta da manhã, onde não há autocarro livre.
