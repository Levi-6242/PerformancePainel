# Análise de inversores (16/12/2026)

O painel de desvio de inversores da **Gabriela (Performance)**, na plataforma e no Nexus (Performance › Análise de
inversores, logo abaixo da Análise das usinas). Levi, 16/12/2026: "a Gabriela fez essa visão aí, eu quero que você
coloque [...] como análise de inversores logo abaixo de análise das usinas, e aí eu vou olhar como está no Nexus, e uma
parte eu vou trazer para análise das usinas, outra parte eu vou adicionar, tirar". **É a primeira versão para ele olhar**:
o que vai para a Análise das usinas e o que sai é decisão dele.

O painel dela era um artefato do Claude (um `index.html` que lia os .xlsx da pasta 04. Backups no navegador, com o guia
"Painel de Desvio de Inversores · guia de lógica, cálculos e replicação"). Aqui as contas e as regras são as do guia,
seção por seção; mudou só de onde o dado vem.

## Onde mora

| Peça | Arquivo |
|---|---|
| Tela | `plataforma/templates/analise_inversores.html` (`/painel/analise-de-inversores`) |
| Contas e leitura das abas | `plataforma/analise_inversores.py` (sem Flask; cada constante cita a seção do guia) |
| Rotas | `plataforma/app.py`, bloco "A Análise de inversores" (`_ai_livro`, `_ai_cad`, `/api/analise/inversores/*`) |
| Mapa da porta | `porta_nexus.MAPA` (plataforma) e `nexus/performance/porta.py` (Nexus, o dono); 13 telas, assinatura `47413fefea0b3c63` |
| Menu do Nexus | `nexus/torres/performance/__init__.py`, `Tela("analise-de-inversores", ..., do_setor=SID.PERFORMANCE)` |
| Prova | `tests/test_analise_inversores_16_12.py` (o exemplo do guia: TIM100, Inversor 2.8, 02/11/2026, −6,8%) |

## De onde vem o dado (o que mudou em relação ao painel dela)

| No painel dela | Aqui |
|---|---|
| `BD_Performance.xlsx` e `BD_Thopen.xlsx` da pasta de backups | os mesmos BDs **do banco** (`bd_api`, a versão que a plataforma inteira lê). Lidos uma vez por versão e guardados em disco (`cache_analise_inversores_<carteira>.pkl`, ~6 MB, relido em 0,1 s); o worker lê de noite quando o BD muda (ver "Velocidade") |
| `Cadastro_Strings_Claude.xlsx` (strings com prioridade) | **Base › Equipamentos do Nexus** (a estrutura publicada) sobre a aba Equipamentos: `ESPERADO_INV_DISP` e `POWER_INV_DISP`, os mesmos da Sala. Inversor sem strings se acerta lá |
| Alteração local de strings no navegador | não existe: o cadastro é um só |
| ✎ do Notion (📓 Diário) | a **observação do inversor da Análise das usinas** (`analise_obs` no estado), que a equipe já escreve |
| `data.json` publicado pelo Claude, botão Importar, Recarregar agora | não existem: a tela lê o banco na hora |
| Exportar Excel | ainda não (pedir se fizer falta) |

kWp da usina, nesta ordem (guia, 2.2): Dados Gerais Usinas (MWp × 1000, Thopen) → Info Geral → a linha "UFV" do
Equipamentos (`_pot_ufv`) → a soma do kWp dos inversores. Meta e PR previsto do mês: Info Mensal (Geral) e, na Thopen,
**Dados Mensais 2026** (meta em kWh e PR do ano) sobre o Dados Mensais (que tem o PR previsto vazio em 2025). Falhas: a aba
Falhas do BD_Performance (vale para as duas carteiras). De-para das abas do BD_Thopen: o do guia (`DEPARA_THOPEN`).

## As regras (resumo do guia; o detalhe está no código)

- **Aba de usina**: cabeçalho na linha 1, 2 ou 3 com `Usina` e `Data`; inversores pelo número (1.1, 1.2 … 1.10); POA
  usado = `IPOA (kWh/m²) DEF` ou a primeira `IPOA` (fora o Previsto); GHI = colunas com `GHI`; medidor = `Multimedidor` /
  `Energia Produzida` somados. `0` = OFF, vazio = sem dado. Abas com "backup" ou "hist" e sem coluna de inversor saem.
- **Normalização**: strings (padrão), kWp ou geração bruta. Se **um** inversor não tem o divisor, **todos** vão pela bruta,
  com a faixa amarela.
- **Referência do dia**: mediana dos normalizados > 0 (padrão), o melhor da usina ou o melhor do SKID (o número antes do
  ponto). Desvio = (normalizado − referência) ÷ referência. OFF ≤ −99,5%; ofensor abaixo do limite (−5%, ajustável).
- **Cores do mapa** (limite L): ≥ L neutro; até min(L−5 p.p.; −10%) rosa; até min(L−15; −20%) salmão; até
  min(L−45; −50%) vermelho; abaixo vinho; OFF preto; sem dado hachurado.
- **PR do período** só com dias de POA entre 0,5 e 10 kWh/m². **Ocorrências**: dias seguidos abaixo do limite (o dia sem
  dado não interrompe), pela energia perdida, com a falha do inversor, da usina ("UFV") ou do SKID ("UG nn").
- **ETM suspeito** (6.3): crítico = POA zerado com geração, fora de 0,5–10, congelado (3 dias iguais ou mais, a sequência
  toda), geração × POA com PR < 50% ou > 100%; atenção = POA < GHI, ETM 1 × ETM 2 > 20%, inversores × medidor > 5%.
- **Visão da carteira**: PR do dia contra o PR previsto do mês, cores −3 / −8 / −15 p.p.; POA anômalo hachurado ("!");
  linhas da maior queda média para a menor (sem previsto no fim).

## Rotas (todas só leitura, debaixo de `/api/analise`, então o gestor lê)

- `GET /api/analise/inversores/usinas?carteira=geral|thopen` — as abas com até que dia cada uma tem dado.
- `GET /api/analise/inversores/usina?carteira=&usina=<aba>&de=&ate=&ref=&norm=&limite=<%>` — o mapa, os indicadores, as
  ocorrências, os SKIDs, o ranking e o dado da ETM do período (até 400 dias).
- `GET /api/analise/inversores/carteira?carteira=&de=&ate=` — o PR diário de todas as usinas e a qualidade da ETM.

## Velocidade (16/12/2026)

Medido no servidor logo depois da subida (17:43): a 1ª leitura do BD_Thopen levou **133 s** no web, em pleno período
solar (12 s nesta máquina; o BD_Performance, 7 s), disputando o processador com as outras telas; e a carteira que saía da
memória pagava tudo de novo. Desde então: quem lê grava o livro em disco por versão do BD (a versão vem primeiro no
arquivo, para conferir sem carregar o resto), e reiniciar ou tirar da memória relê do disco em 0,1 s; o worker
(`_ai_prepara_loop`, de 15 em 15 min, **só fora das 06–18 h**) lê a carteira cujo BD mudou, então o fechamento das 23:30
já está lido de manhã. Um BD trocado no meio do dia ainda custa a 1ª leitura a quem abrir primeiro.

## Como provar

- `python -m pytest -q tests/test_analise_inversores_16_12.py` (o exemplo do guia, as regras de ETM, a carteira, as rotas).
- Bancada sem o app inteiro: um Flask de 80 linhas que sobe o template e as três rotas com `analise_inversores` e os BDs da
  pasta `plataforma/bases` (16/12/2026: TIM100 de novembro dá PR 73,8%, pior inversor 3.8 com −11,5%, 27,8 MWh abaixo
  da referência; o 2.8 em 02/11 dá 55,49 kWh/string contra 59,53, −6,8%, como no guia).
- No servidor: `GET /api/analise/inversores/usinas?carteira=thopen` e conferir o "dado até" de uma usina contra o BD.

## Cuidados (do guia)

Zero no BD é OFF (falta de comunicação lançada como 0 aparece como desligado: confirmar no supervisório antes de abrir
OS). Sem strings completas, um desvio fixo pode ser só cadastro. O desvio entre inversores não depende do POA: um POA
ruim invalida o PR, não a comparação. Os limites são escolhas do time e podem ser revistos.
