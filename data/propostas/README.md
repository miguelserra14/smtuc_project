# Propostas de rede SMTUC (secção 4, HIPOTÉTICO)

Cada proposta `E<n>.json` descreve alterações à rede SMTUC Ep225. `scripts/build_feeds.py` aplica-a no passo PROPOSTA (`gtfs_processing/proposal.py`) e grava o resultado numa pasta nova, `data/gtfs/smtuc/proposta_e<n>_ep225/`. Nenhuma proposta é um horário oficial.

- Só entram no build as propostas listadas em `PROPOSALS` no `build_feeds.py`, e só depois de aprovadas pelo utilizador.
- O sha256 do ficheiro fica no `PROVENANCE.json` da pasta. Mudar a proposta muda o build, e a versão nova vai para outra pasta.
- Os `.txt` da pasta ficam fora do git, como os do Ep225 de que derivam; só o `PROVENANCE.json` é versionado.

## Formato

```json
{
  "nome": "E1",
  "descricao": "uma frase",
  "dia_orcamento": "2026-11-09",
  "metro": "metro/fase3_planeado_20261111",
  "operacoes": [
    {"op": "encurtar", "linha": "7", "remover_paragens": ["1234", "1235"], "motivo": "..."},
    {"op": "cortar", "linha": "6F", "motivo": "..."},
    {"op": "reforcar", "linha": "6", "modelo_origem": "1237", "modelo_partida": "06:50:00",
     "partidas": ["07:05:00", "07:35:00"], "motivo": "..."}
  ]
}
```

`metro` é a pasta do metro de referência (relativa a `data/gtfs/`), usada na regra da cobertura; o sha256 do seu `stops.txt` fica no PROVENANCE. As chaves são exatamente estas. Uma chave a mais ou a menos é erro, para que uma gralha não passe calada. Cada operação precisa de um `motivo`. As linhas são números públicos (`route_short_name`) e as paragens são `stop_code`.

## Operações

Todas usam os tempos do próprio horário. Aplicam-se pela ordem do ficheiro.

- **`encurtar`:** as viagens da linha deixam de fazer o troço `remover_paragens`.
  - Em cada viagem que lá passa, essas paragens têm de formar o início ou o fim da viagem, seguidas. Um corte a meio partiria o percurso e é recusado.
  - Cada viagem tem de ficar com pelo menos 2 paragens.
  - As outras passagens ficam como estavam.
- **`cortar`:** a linha deixa de ter viagens, em todos os dias.
- **`reforcar`:** acrescenta viagens novas iguais à viagem-modelo, uma por hora de `partidas`.
  - A viagem-modelo é a viagem da linha que parte de `modelo_origem` às `modelo_partida` no `dia_orcamento`. Tem de existir exatamente uma.
  - As viagens novas têm as mesmas paragens, os mesmos tempos entre paragens e o mesmo serviço, ou seja, correm nos mesmos dias que o modelo.
  - Os ids são `E<n>-<linha>-<k>` e o `block_id` fica vazio.
  - Não pode repetir uma partida que a linha já tenha da mesma origem nesse dia.
  - O 2.º autocarro da 54 faz-se com esta operação.

## Orçamento

No `dia_orcamento`, os autocarros·hora acrescentados não podem passar os retirados:

- os **acrescentados** são as viagens novas;
- os **retirados** são as viagens cortadas mais os troços encurtados;
- os **autocarros·hora de uma viagem** são a última chegada menos a primeira partida.

Se o orçamento não fechar, o build falha. O `PROVENANCE.json` regista, para cada operação, as viagens tocadas e as horas, e no fim o saldo.

## Exequibilidade

Uma proposta tem de poder ser operada. Não pode deixar uma linha aos bocados nem usar tempos que não existem. O build falha se alguma destas regras não se cumprir, e o resultado de cada uma fica no `PROVENANCE.json`, em `exequibilidade`.

- **Terminal:** uma viagem encurtada acaba ou começa num terminal que já existe no horário, ou seja, na primeira ou na última paragem de alguma viagem. Também serve uma paragem a `PROPOSAL_TERMINAL_RADIUS_M` (200 m) ou menos de um terminal, como o outro lado da rua. É aí que o autocarro consegue dar a volta.
- **Sem buracos:** só se corta numa ponta da viagem (ver `encurtar`), por isso uma linha nunca fica com troços em falta a meio.
- **Cobertura:** no dia do orçamento, nenhuma paragem pode perder mais passagens do que as que lhe ficam de outras linhas. A exceção é uma paragem com estação de metro a 3 min a pé (240 m) ou menos, a mesma regra do "a par do metro". Assim não se corta a única linha de uma paragem longe do metro.
- **Tempos:** uma viagem de reforço só copia um modelo que parta a `PROPOSAL_MODEL_WINDOW_MIN` (60 min) ou menos da hora nova. Os tempos de percurso são os dessa altura do dia, com o trânsito dessa altura.
- **Frota:** o máximo de viagens em curso ao mesmo tempo no dia do orçamento não pode subir. Esse máximo é o número de autocarros na estrada na hora de ponta; no Ep225 são 99, às 08:15. Uma viagem nova na ponta só cabe se um corte libertar um autocarro a essa hora. É uma aproximação otimista, porque não conta o tempo parado nos terminais, mas é relativa: compara a proposta com o horário de onde parte.

## Propostas aprovadas (2026-11-28)

Constroem-se e comparam-se todas no N4.5. O efeito previsto está medido face a D, como população que chega em ≤ 30 min, com chegadas das 08:00 às 09:40.

- **`E1.json`:** a 7 deixa de fazer o troço HUC – Praça da República, que corre a par da Linha do Hospital. Ficam 2 viagens novas da 21R para Taveiro, às 07:50 e às 09:05.
- **`E2.json`:** em vez da 7, a 6 e a 6F passam a acabar e a começar na Praça da República, com transbordo para o metro. Ficam as mesmas 2 viagens da 21R.
- **`E3.json`:** o E2 mais o 2.º autocarro da 54, fora da ponta das 07:15 às 08:45 (37 viagens).

Ficou de fora um reforço da 6 para os Covões, por decisão do utilizador. Não mudava a medida: a ESTeSC e o Hospital dos Covões estão mal servidos pela distância, não pela frequência. Encurtar a 7 e a 6 ao mesmo tempo é recusado pela regra da cobertura.
