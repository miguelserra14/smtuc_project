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
  "operacoes": [
    {"op": "encurtar", "linha": "7", "remover_paragens": ["1234", "1235"], "motivo": "..."},
    {"op": "cortar", "linha": "6F", "motivo": "..."},
    {"op": "reforcar", "linha": "6", "modelo_origem": "1237", "modelo_partida": "06:50:00",
     "partidas": ["07:05:00", "07:35:00"], "motivo": "..."}
  ]
}
```

As chaves são exatamente estas. Uma chave a mais ou a menos é erro, para que uma gralha não passe calada. Cada operação precisa de um `motivo`. As linhas são números públicos (`route_short_name`) e as paragens são `stop_code`.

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
