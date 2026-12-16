# 🏠 Alerta de Leilões de Imóveis

Robô que, todo dia às 7h (horário de Brasília), visita os sites oficiais dos leiloeiros,
separa os imóveis de **Araguari-MG, Uberlândia-MG e Catalão-GO**, atualiza um **painel web**
e manda um **e-mail** com o que apareceu de novo.

Tudo roda na nuvem do GitHub, de graça. Nada é instalado no seu notebook ou celular.

## Sites verificados

| Site | Quem é | O que traz |
|---|---|---|
| Caixa (venda-imoveis.caixa.gov.br) | Caixa Econômica Federal | Planilha oficial diária; diz se aceita financiamento |
| leiloesjudiciais.com.br | Vitrine oficial de vários leiloeiros | Leilões judiciais e extrajudiciais |
| leiloesuberlandia.com.br | Rodrigo de Oliveira Lopes, JUCEMG 613 | Leilões judiciais de Uberlândia e região |
| leiloesbrasilcassiano.com.br | Glener Brasil Cassiano, JUCEMG 470 | Leilões judiciais do Triângulo Mineiro |
| frazaoleiloes.com.br | Frazão Leilões | Imóveis de bancos (Itaú, Santander, Sicoob…) |
| megaleiloes.com.br | Mega Leilões | Judiciais e de bancos, por cidade |

## Como mudar cidades e filtros

Abra o arquivo **`config.yml`** no GitHub, clique no lápis ✏️, altere e clique em **Commit changes**.
Na próxima busca o robô já usa as novas regras. Exemplos:

* Adicionar uma cidade: escreva uma nova linha `- Uberaba-MG` em `cidades`.
* Só imóveis até R$ 300 mil: `preco_maximo: 300000`.
* Só casas e apartamentos: `tipos: [Casa, Apartamento]`.

## Como rodar na hora (sem esperar o dia seguinte)

Aba **Actions** → **Busca diária de leilões** → botão **Run workflow** → **Run workflow**.

## Pastas (para curiosos)

* `robo/fontes/` – um arquivo para cada site de leiloeiro.
* `robo/principal.py` – junta tudo, aplica os filtros, guarda o histórico.
* `robo/email_alerta.py` – monta e envia o e-mail.
* `docs/` – o painel (página web).
* `dados/historico.json` – tudo o que o robô já viu (para saber o que é novo).
* `.github/workflows/busca-diaria.yml` – o "despertador" que roda o robô todo dia.

## Avisos

* Os dados são copiados dos sites oficiais, mas **sempre confira o edital** antes de dar lance.
* Se um site mudar de layout, aquele site pode falhar. O e-mail avisa quando isso acontecer,
  e os outros sites continuam funcionando.
