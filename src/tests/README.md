# Testes

Uma pasta por etapa do fluxo de dados (obter → ler → calcular → mostrar → regenerar). Cada ficheiro
testa um módulo; o módulo está no docstring do ficheiro.

| Pasta | O que cobre | Código testado |
|---|---|---|
| `guardas/` | o próprio arnês: a guarda de `outputs/`, `reports/` e `data/` e as impressões digitais dos dados de referência | `conftest.py`, `apoio/reference_data.py` |
| `dados/` | obter e construir os feeds: descarga verificada, build com PROVENANCE, NeTEx → GTFS, KMZ, Linha do Hospital, propostas E1-E3, validação de todos os feeds em uso | `scripts/fetch_feeds.py`, `scripts/build_feeds.py`, `gtfs_processing/{netex_to_gtfs,kmz,hospital_line,proposal}.py` |
| `feeds/` | ler os feeds: horas e distâncias, carregamento e cache, pastas e vistas de dataset, calendário e feriados, cenários | `gtfs_processing/{gtfs,gtfs_probe,timeutil,geo,scenarios}.py` |
| `metricas/` | os números: overlap espacial e temporal, frequência, cache de métricas por linha, isócronas (RAPTOR), chegar-até, redundância e CO2, diferenças de rede | `overlap/{overlap,overlap_db,arrive_by,redundancy,network_diff}.py` |
| `integracao_54/` | linha 54 nos nós de Portagem e Portela: transbordos, resolução de linhas e sentidos, resumo das esperas, busca de desvios, páginas da 54 | `overlap/{nodes,waits,transit,connection_metrics,phase}.py`, `visualizations/integration.py`, `scripts/search_phase_shift.py` |
| `populacao/` | BGRI, zonas sem oferta, onde investir, catálogo de pontos de interesse (lista = CSV) | `population/*.py` |
| `paginas/` | páginas HTML, mapa de linhas e dashboards: formatação PT-PT, escapes, narrativa dos slides | `visualizations/*.py` |
| `pipeline/` | os scripts de topo: secções do regenerate e registos de métricas (`snapshot_metrics`) | `scripts/{regenerate,snapshot_metrics}.py` |
| `apoio/` | **sem testes**: código partilhado (carregar scripts, impressões digitais, dados sintéticos) | — |

```
pytest                                   # tudo (~2 min)
pytest -m "not integration"              # sem os testes que leem os GTFS e a BGRI do disco
pytest src/tests/metricas                # uma pasta
pytest src/tests/feeds/test_calendar.py::test_normal_days
```

## Regras

- **Só se escreve em `tmp_path`.** O `conftest.py` desta pasta compara `outputs/`, `reports/` e `data/`
  antes e depois de CADA teste (e da sessão). Julgar sempre pelo código de saída, nunca pela última linha.
- **Valores fixos calibrados para dados concretos** (contagens, frequências, esperas) chamam
  `tests.apoio.reference_data.require_reference_data(...)`: saltam se os feeds mudarem. Mas um feed
  **versionado no git** (Ep212, metros) com outra impressão digital faz FALHAR `guardas/`, também
  na CI: mudar dados de propósito = rever os valores e correr `python src/tests/apoio/reference_data.py`
  (imprime as impressões digitais novas para `REFERENCE_FINGERPRINTS`) no MESMO commit.
- **Publicado = calculado**: `metricas/test_line_metrics_cold.py` e `integracao_54/test_integration_page.py`
  recalculam em `tmp_path` e comparam com o que está em `outputs/`; mudar o cálculo obriga a
  correr o regenerate no mesmo commit.
- **Scripts** de `scripts/` carregam-se com `tests.apoio.script_loader.load_script("nome")`.
- **Um teste nunca importa outro ficheiro de teste**: o que for partilhado vai para `apoio/`.
- **Nomes de ficheiro únicos** em todas as pastas (o pytest importa-os pelo nome, sem `__init__.py`).
- **Pastas sem o nome de um pacote de `src/`** (`overlap`, `population`...): `src/tests` está no
  `sys.path` durante os testes.
