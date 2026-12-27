# Sala de controle da Performance

O desenho foi aprovado pelo Levi em 16/11/2026 ("o desenho está tudo ok"), depois de 17 rodadas num mockup com dado real:
`docs/mockups/sala-de-controle/index.html` (a referência de tudo o que está abaixo; `lateral.html` guarda os três desenhos
da lateral que ele comparou). Este documento é o que a tela TEM de ser. A regra dele: **tudo o que o Tempo real faz hoje
tem de estar aqui, transformado na visão nova.**

## Para que serve

Uma tela só para a Performance responder: o que está em falha agora, o que ninguém está acompanhando e o que apareceu de
novo. Ele pediu a partir do "Control room" de um portal de fora, sem o mapa, o diagrama e a ficha do sistema.

## A tela

- **Lateral: uma tabela das fontes do tempo real** (10/12/2026; até então, um cartão por fonte com três números
  grandes), com o nome por extenso ("Thopen · Banco de dados"). A fonte e a usina são linhas da mesma tabela, com as
  mesmas colunas: Str. (strings sem corrente), Ac. (em acompanhamento), Trk. (trackers sem OS / parados) e ETM (estações
  com alarme); a fonte é a soma das usinas dela. O número é dado, em letra clara: laranja só nas strings em que o
  acompanhamento não é igual às sem corrente. A seta abre as usinas embaixo da fonte, com o ponto da situação: sem
  comunicação (roxo; a da SunOp pausada também, com o motivo ao passar o mouse), crítica (vermelho), atenção (laranja),
  [desligada], normal (verde). Busca no padrão do Nexus (lupa,
  sem sugestão do navegador). O frescor à vista ("a cada 5 min · 11:01"). "Todas as fontes" é a primeira linha, preta.
- **Quatro cartões de número no alto** (fundo e canto, SEM borda colorida, os números na mesma linha): strings sem
  acompanhamento, trackers sem OS, estações com alarme sem OS, inversores abaixo sem parada que explique. Clicáveis.
- **Visão geral em abas** (todas as fontes ou uma fonte), cabendo na primeira tela, a tabela rolando por dentro:
  - **Strings**: "O que olhar primeiro" (Novo, Crítico agora, Ver agora, Acompanhar), "Há quanto tempo as strings estão
    paradas" (faixas clicáveis, com e sem OS) e a tabela por usina.
  - **Trackers**: por usina (parados, sem OS, perda) e os Insights recolhidos (o que apareceu de novo, em falha por dia).
  - **ETM**: as estações, alarme na frente.
  - **Geração**: os inversores abaixo dos demais (os 10 piores, os sem explicação por usina, os EXPLICADOS com o que explica).
- **A usina** (clicar na lateral ou numa linha):
  - **Strings**: a curva por string EM CIMA dos cartões (clicar num inversor troca o gráfico); os inversores POR CABINE,
    cada cabine recolhe; a string colorida (gerando, corrente baixa, sem corrente, trancada, inversor desligado); a
    quantidade em acompanhamento DIGITÁVEL (por usina, sem setas); a OS de performance como ícone de ferramenta no cartão
    do inversor; os comentários embaixo dos cartões.
  - **Trackers**: o MESMO gráfico do Tempo real (`_trkChartInline` do Monitoramento: De/Até até 5 dias, visão reduzida,
    Ruins/Bons/Todos, a legenda que filtra, o Alvo, os cartões que entram e saem, CSV, Expandir); depois "Agora" e
    "Quando parou", os dois RECOLHIDOS, nessa ordem; clicar no "Quando parou" abre o gráfico no dia.
  - **ETM**, **Abaixo dos demais** (a linha abre os dias; o dia abre a curva por string dele), **Geração e PR** (um botão
    alterna; clicar no inversor abre "o que aconteceu": o dia a dia contra a mediana, a DISPONIBILIDADE do inversor e da
    usina, as paradas que o cobrem, as strings que caíram, as OS), **Potência** (por usina | por inversor, com POA e GHI),
    **Conferir fontes** (a fonte × o SCADA da Grid, inversor a inversor) e **De-para** (a tabela do Modo de-para).
- **Gráficos**: período solar (06 às 18h) por padrão, "Dia inteiro" à mão; passar o mouse mostra TODOS os valores do
  instante; o rótulo do eixo acima da área e o "18h" inteiro; Exportar Excel em Geração/PR e Potência (datas na 1ª
  coluna, inversores pivotados, e a irradiação).

## Regras que ele deu

- **Trancar/destrancar string**: pede confirmação antes de gravar, e só o setor Performance pode.
- **Criar OS pela tela**: marcar um ou vários inversores → UMA OS para todos, com o texto pronto e a data do evento =
  quando aconteceu (a 1ª parada). Antes de criar, avisar se o inversor já teve OS de recomposição de string nos últimos
  **60 dias** e mostrar qual ("o técnico faz, fecha e não resolve"); a mais antiga aparece à parte. A consulta ao Fracttal
  é SÓ no clique de Criar OS e só dos inversores marcados (em 16/11, 22 consultas seguidas bateram o teto de 200/min).
- **Ocorrência nova**: o que parou desde a última vez da PESSOA ganha a marca "nova"; a marca some ao abrir o inversor.
  Dentro da usina, o inversor e a aba que guardam a novidade PULSAM (vermelho, sem sombra nem zoom) até o clique. A lista
  de fontes NÃO pulsa mais (Levi, 10/12/2026: "tira esse pulsar escroto"): a fonte e a usina levam só a contagem, parada. O cartão mostra a todos quem já
  viu e que já tem OS (evitar OS duplicada). No sino do Nexus, as novas chegam agrupadas POR USINA.
- **Acompanhamento** segue por usina (o `tracking` de hoje).
- **Disponibilidade por inversor**: a régua da Disponibilidade por OS (janela 06-18h, dia a dia, usina > cabine >
  inversor, união dos trechos); tem de sair do cálculo oficial, não de uma conta à parte.
- Movimento que informa (o pulso do inversor e da aba) roda mesmo com as animações do Windows desligadas.

## De onde vem o dado (o que já existe)

| O quê | Onde |
|---|---|
| Lateral e os números | `/api/entrada/tempo-real` (`grupos[].usinas[]`: `strings_faltando`, `strings_acomp`, `strings_nao_rec`, `trk_parados`, `trk_com_os`, `etm_alarmes`, `etm_os`) |
| Novo, em falha por dia, há quanto tempo, perda | `/api/painel/falhas?mes=` (`strings.episodios`, `strings.rows`, `trackers.rows`, `strings_os`) |
| Inversores e strings, trackers, ETM, curvas | as rotas de cada fonte que o Monitoramento já usa (`/api/pg/plant/<id>`, `/api/pg/trackers/<id>`, `.../chart?ini=&fim=`, `/api/pg/curva/<id>?data=`, e as equivalentes da API PV, SunOp, SolarEdge e scadaGridco) |
| Trancadas, acompanhamento, comentários, OS atribuída | `/api/state` e as rotas `/api/state/*` |
| OS de performance | `/api/os-performance?usina=` |
| OS de recomposição do inversor | `/api/painel/falhas/os?tipo=strings&usina=&inversor=&desde=` |
| Geração e PR, Potência | `/api/<fonte>/inversores/historico/<id>`, `/api/<fonte>/pr/<id>`, `/api/relatorio/potencia-ativa` |
| De-para | `/api/admin/de-para/usina?fonte=&id=` |
| Paradas do COS/Fracttal | livro `falhas_performance · disponibilidade_os_dia` no banco |

O que nasceu na entrega 3: `/api/sala/idade` (a idade além do mês), `/api/sala/visto` (o visto por pessoa),
`/api/sala/conferir` (o SCADA de agora), `/api/sala/exportar` (o Excel) e, no Nexus, a leitura do "abaixo dos demais"
(`/t/performance/sala-de-controle/abaixo`; a conta segue no `mural.py` do Conversor, que é o dono).

A novidade no sino do topo do Nexus entrou em 16/11 (`/api/sala/novas`, por usina).

O que ainda NÃO existe: a conferência com o SCADA para usinas que
ele não tem, ou tem com outro nome (falta a lista do COS e o de-para com o SCADA); o atalho para o prontuário da usina
(o Comando > Usinas abre pelo id do cadastro do Nexus, que a plataforma não conhece).

## Entregas

1. **Leitura** (`/painel/sala-de-controle`): a lateral, os números, a visão geral em abas e a usina com Strings, Trackers
   e ETM, lendo as rotas que já existem. Não grava nada.
2. **Ações** (feita em 16/11/2026): trancar com confirmação e só a Performance, acompanhamento, comentários, criar OS
   com o aviso. Gravam pelas rotas do Tempo real; a OS nasce na tela do OS Creator, aberta por cima, com todos os
   inversores marcados numa OS só. Detalhe em `plataforma/CLAUDE.md`.
3. **O que é novo** (feita em 16/11/2026): o "abaixo dos demais" (lido do Nexus, o dono da conta), Geração e PR,
   Potência e o Excel, o que aconteceu com o inversor pelo cálculo oficial da Disponibilidade, as ocorrências novas por
   pessoa com o pulso e o sino da tela por usina, a idade real das strings, a conferência com o SCADA e o de-para dentro
   da usina. Detalhe em `plataforma/CLAUDE.md`.

## Retornos depois de usar (16/11/2026)

As strings aparecem assim que a usina responde (os trackers e a estação chegam depois); a seta da fonte só abre e
recolhe; trancar várias strings com uma confirmação só; o botão do prontuário (Nexus > Comando > Usinas); e o que o SCADA
da Grid tem de tracker e de estação aparece na usina mesmo quando a fonte dela não traz, com o raio-x na visão geral.
Detalhe e medições em `plataforma/CLAUDE.md`.

## Retornos de 16/11/2026 (noite)

Valores no centro e cartões mais baixos na lateral; a engrenagem das Fontes do tempo real; as strings com mais de 2 h sem
corrente hoje (para ver de noite); dentro da usina, sem os números do alto e com os inversores em lista (ativas /
esperadas, diferença, o `+` das strings); a curva em cinza com o destaque no mouse, o dia inteiro por padrão; os sinais
da estação que a Entrada conta; a fonte só recorta a tela no clique do nome. E a curva de strings mais rápida, com o que
o Monitoramento do COS faz: um pedido por inversor e cópia no servidor (banco da Thopen), e o histórico gravado no COS
nas usinas da API PV que têm logger. Detalhe e medições em `plataforma/CLAUDE.md`.

## Retornos de 16/11/2026 (23h30)

A visão de strings mais limpa (o acompanhamento na lateral, uma linha de botões, a corrente em cada string), a Potência
com o dia inteiro, até 5 dias e a correlação com os trackers, as cores (geração azul, POA amarelo e GHI azul desde 26/11/2026; antes POA laranja e GHI amarelo), as linhas finas (1 de espessura nos gráficos de strings, trackers e ETM, 26/11/2026), o aviso
de fontes que não batem no lugar da aba Conferir fontes, o de-para real, o PR do mês ao lado do nome, a aba Ocorrências
(o que caiu junto em 10 min, com gráfico e Criar OS), os comentários na ordem data, nome e texto, e o tema claro. A
análise das requisições está em `docs/sala-de-controle-requisicoes.md`.

## Sugestões do Levi entregues em 05/12/2026

No fim das curvas dos inversores (Potência e Corrente das strings), a seta para o dia anterior e o próximo e o botão
para escolher o dia; na aba Strings, as setas em volta do dia. Em Strings e trackers, o período livre (ex.: 15/10 a
31/10), com as ocorrências que cruzaram o período e a parada que atravessa o mês numa linha só. Detalhe em
`plataforma/CLAUDE.md`.

## A curva das strings pelo logger do COS, sempre que ele a tem (11/12/2026)

Levi: "o COS guarda os dados de string até 90 dias e a gente não está aproveitando [...] para o histórico demora uns 15,
10, 20 segundos, e no monitoramento do COS é muito rápido"; e, à proposta, "Sim, tem que fazer. A curva das strings, se
tem no COS, tem que aparecer aí na sala de controle".

- **O que estava errado:** a curva do logger era atalho, não fonte. Só entrava com o inversor casado pelo nome E com a
  prova das strings guardada; sem a prova, a curva de hoje ia à API PV, que baixa o dia da usina inteira (medido: Cambé
  14,4 s na primeira vez). Das 106 usinas da API PV com logger no COS, 686 dos 846 inversores casavam e 374 tinham a prova.
- **Agora:** com par pelo nome, a curva vem do logger hoje e em qualquer dia; a prova é só a etiqueta do rodapé. Fica na
  fonte apenas o inversor em que as duas leituras discordaram.
- **O ganho real é pequeno (medido em 12/12 com o histórico de 10/12 dos dois lados):** dos 289 inversores casados pelo
  nome e nunca comparados, 286 estão em 27 usinas cujo logger NÃO lê string (só a corrente total do inversor, um MPPT:
  Altair, Barretos, Brodowski, Cambé, Ceilândia II, Cidade Gaúcha, Céu Azul, Mandaguaçu, Sapopema, Tanabi). Neles a curva
  de strings segue vindo da API PV (o logger responde sem strings e a Sala cai na fonte). Com a regra de 11/12 a curva
  pelo logger passou de 374 para 377 inversores, não para 663 (a conta de 11/12 era a dos nomes que casam).
- **Sem prova e sem corrente no dia, fica a fonte (12/12):** o Inversor 2.9 da Nova Londrina 2 tem as 21 entradas do logger
  em 0 A o dia inteiro, com 20 strings a ~8,5 A na API PV; a curva zerada do logger não entra no lugar da da fonte.
- **O que a comparação de 10/12 mostrou (API PV x logger, pico de 11:00 a 13:00):** onde os dois têm string (Vertentes,
  Nova Londrina 2), a de mesmo número difere 2 a 8% e os 5 inversores "contraditos" seguem contraditos (o logger marca 0 A
  onde a API PV tem ~8 A); o logger tem 4 a 5 strings a menos com corrente por inversor (só lê até a entrada 24). Nas
  usinas de um MPPT, a série única da API PV ("ST 01") vale cerca de 1/10 da corrente CC do inversor que o logger lê
  (9,4 a 11,1 vezes conforme a usina), e a do logger fecha com a potência do inversor (tensão x corrente). **O histórico
  da API PV do dia que acabou ainda não tem as horas de sol de madrugada** (11/12 pedido às 00:20 de 12/12: vazio das 07:30
  às ~16:00 nas 28 usinas; 10/12 completo).
- **O inversor do logger sem par** (215 em 45 usinas: o logger numera pelo endereço do equipamento) fica num quadro no
  fim da aba Strings, com os nomes e a numeração do logger e a curva no clique. Não se liga pela ordem.
- **O prazo:** a tela não diz mais "45 dias"; mostra o primeiro dia que o logger informa.
- **Falta:** casar esses 215 com os inversores da fonte por uma chave das duas (o nº de série). Regras e como medir de
  novo: `plataforma/CLAUDE.md`. Prova: `tests/test_sala_curva_logger_sempre_11_12.py`.

## Em aberto com o Levi

- (Fechado em 17/11) A Athon voltou ao histórico de potência ("pode ligar a Athon na potência"). A Axis segue fora.
- As cinco propostas da análise das requisições (aquecer depois da subida, a consulta do banco, a rota por usina no
  scadaGridco, gravar a API PV pela coleta, o estado por chave).

- (Fechado em 16/11, noite) Renomear e agrupar UFVs: só na Sala, e o grupo só junta (cada usina com os números dela).
  Está na 1ª aba da engrenagem.

- O corte do "Ver agora" (no mockup, 8 dias ou mais sem OS; agora com a idade real).
- (Fechado em 16/11) A Geração do mês "lenta" era a largada depois de um deploy: com o servidor assentado, 0,4 s.
- Buscar a OS do Fracttal por inversor parado sem depender do vínculo manual (custo: uma consulta por inversor).
- Onde entram "desligada" e "sem produção" na ordem de criticidade.
- A lista de usinas do Monitoramento do COS (ele diz que Altair, Linhares e Barretos estão lá; nenhuma está nas 21 do
  SCADA que a plataforma lê).
