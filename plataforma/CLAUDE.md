# Plataforma de Performance + ronda de trackers

Flask na porta **5050**, uso interno (3 a 6 analistas). `app.py` tem ~19,5 mil linhas — **nunca
peça para lê-lo inteiro**; trabalhe por busca ou por trecho. Ver o `CLAUDE.md` da raiz para as
convenções gerais e a regra `_AQUI` × `_RAIZ`.

## Rodar e reiniciar

Python real desta máquina (NÃO use `python` puro — o alias do WindowsApps sobe um segundo
processo e você fica com dois `app.py` disputando a 5050):

```
C:\Users\Levi Maia\AppData\Local\Python\pythoncore-3.14-64\python.exe   # com log
C:\Users\Levi Maia\AppData\Local\Python\pythoncore-3.14-64\pythonw.exe  # sem janela (normal)
```

Ritual, sempre nesta ordem:

1. `py -m py_compile app.py` — **nunca** reinicie sem compilar antes.
2. Matar **por CommandLine**, não por nome:
   `Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*app.py*" }`.
   Confira quantos PIDs voltaram — **é comum aparecerem dois**; mate todos.
3. Esperar ~4 s e subir a partir desta pasta: `Start-Process pythonw app.py -WindowStyle Hidden`.
4. Confirmar com `GET http://127.0.0.1:5050/healthz` em laço (sobe em 4–10 s).

Para diagnosticar, suba com `python.exe -u` e `-RedirectStandardOutput` num `.log`: o prewarm
imprime o tempo de cada etapa, que é a forma mais rápida de achar lentidão.

**Cópia de prova noutra porta (porta única com o Nexus, 09/10/2026).** Para provar mudança sem tocar na 5050 (a ponte do
OS Creator), suba a worktree com `python plataforma/subir_copia_de_prova.py --porta 5150` (o `__main__` do `app.py` fixa a
5050). É o boot do modo WEB, sem `worker.py`: nada de prewarm, coleta, ronda, fechamento nem backfill; nenhum pedido sai
para SunOp ou API PV, e nada que não seja GET/HEAD/OPTIONS sai da máquina (Fracttal, API db_performace, Graph); o estado vai
para uma pasta no TEMP (`GRIDCO_CACHE_DIR`/`GRIDCO_DADOS_DIR`), nunca para o da plataforma de verdade. Com
`--copiar-estado-de "<pasta plataforma/ principal>" --acompanhar` ela mostra os números da principal (copia o snapshot e
o estado, só lendo a origem, e recopia o snapshot quando o worker publica outro). O import ainda LÊ o cadastro da API
db_performace (GET, ~1 min). Credenciais: `.env` e `tokens.txt` da raiz e `plataforma/tokens_runtime.json`, copiados à
mão (gitignorados). Cookie é por host, não por porta: a cópia em 127.0.0.1 divide o `session` com a 5050 e com o Nexus
local, então use um perfil de navegador só da prova. Moldura, cookies e `postMessage` (mesma origem, como no servidor) se
provam pela `ferramentas/porta_local.py` do Nexus, com as duas cópias atrás dela.

**Não precisa de restart:** `templates/relatorio.html`, `whats_ronda.json` (os knobs da lista de parados da ronda) e `tokens_runtime.json` — todos relidos a cada uso.
Qualquer `.py` ou os demais templates precisam.

**A ronda depende do guardião.** `ronda_guardian.py` roda pela Tarefa Agendada do Windows
"GridCo Ronda Guardian" e sobe o servidor se ele cair, para a ronda das 08:25/13:15 disparar.
A tarefa aponta para o caminho **desta pasta** — se mover o arquivo, atualize a tarefa, senão
a ronda morre em silêncio. **O guardião só reconhece o `app.py`/`worker.py` DESTA pasta** (`_eh_da_plataforma`): pelo
caminho completo dela, ou pelo nome solto com o processo RODANDO nela (a pasta de trabalho vem do psutil; sem ele, o nome
solto conta, na dúvida). Os dois casos que criaram a regra: em 29/09/2026 qualquer python com "app.py" na linha contava (o
Nexus em temp/Nexus/app.py também) e a 5050 ficou fechada 20 min; em 11/10/2026, no reinício do PC, o Nexus subiu pelo nome
solto (`pythonw app.py`, com a pasta dele), o guardião subiu só o worker e a 5050 (a ponte do OS Creator) ficou fechada até
ser subida à mão. Teste: `tests/test_ronda_guardian.py`.

## Armadilhas que já custaram caro

- **Hooks do Flask parecem código morto.** `@app.before_request`, `@app.after_request` e rotas não
  têm chamador visível num scan estático. **Nunca remova** por "não é usado".
- **Ler `.xlsx` sempre de uma cópia.** O Excel/OneDrive tranca o arquivo (`Errno 13`). Use
  `_bd_readable_path()`, que copia uma vez por versão do arquivo. Não volte a copiar por chamada:
  o caminho temporário fixo permitia uma thread truncar o arquivo enquanto outra lia.
- **As planilhas são 100% API desde 25/08** (decisão do Levi). BD_Performance, BD_Thopen e Tickets
  vêm da Gridco Performance API (`app.gridco.com.br/db_performace`), materializadas em
  `plataforma/bases/` pelo `bd_api.py` (laço no worker, 30 min). **Os caminhos do OneDrive foram
  removidos dos resolvedores de propósito** — não os recoloque "por garantia": as duas fontes
  divergem de formas silenciosas (cache de fórmula, lock, sync sobrescrevendo). Emergência = env
  `BD_PERF_PATH`/`TICKETS_PATH`/`BD_THOPEN_PATH`. O espelho NÃO tem tabelas nomeadas (a API não
  as expõe): os leitores resolvem por aba + assinatura de colunas. Ainda fora da API: o
  Budget/Comentários da Polaris (só o 5080 usa). Os CSVs da 2C (e-mail) saíram do código em 03/10/2026.
- **O schema `dbt` do banco congela.** É um pipeline da Thopen, não nosso. Quando congela, puxe das
  tabelas cruas `public.raw_*` (`raw_inverter`, `raw_tracker`, `raw_weather_station`): mesmo dado em
  `json_data`, hypertable indexada, ordens de grandeza mais rápido. Já foi feito para trackers, ETM,
  geração, PR e potência.
- **Fuso do banco:** `public.raw_*` é `timestamptz` (UTC); as views `dbt.*` são timestamp ingênuo em
  hora local. Converta sempre com `AT TIME ZONE 'America/Sao_Paulo'`. Filtro escrito sem isso pode
  **zerar o resultado silenciosamente** (aconteceu: "últimas 2 horas" caiu no futuro e voltou vazio).
- **Janela de tempo muda comportamento.** Ao filtrar "últimas N horas", lembre que usina muda há dias
  precisa continuar aparecendo para acender o alerta de falha de comunicação — senão ela some da
  tela em vez de alertar.
- **Trabalho pesado no processo web trava todos** (GIL). Um rebuild degrada os outros usuários em até
  1000×. Não coloque `pandas`/`openpyxl`/SQL longo no caminho de uma requisição.

## Arquitetura de cache (importante para desempenho)

Os dados vivem em cache na memória e são servidos em 2–4 ms. **São dois processos:** o `worker.py`
roda o `_prewarm_loop` e PUBLICA em `cache_snapshot.json`; o `app.py` só LÊ e serve. No web,
`_swr` com cache vencido devolve `stale` e **não reconstrói** — era justamente a reconstrução no
caminho da requisição que travava todo mundo pelo GIL. (Isto resolveu o gargalo antigo; o
`GRIDCO_SOLO=1` volta ao modo de um processo só.)

**Data e hora em texto se leem pelo `datas.ler_data`, nunca pelo `datetime.strptime` (21/12/2026).** O `strptime` passa por
uma trava única do processo a cada chamada; com várias threads lendo hora em laço e outras ocupando o processador, a
trava vira fila e cada chamada espera a vez do GIL. Medido fora do servidor (8 threads lendo + 3 calculando): 3,9 mil
chamadas/s contra 2,8 milhões/s sem a trava. Foi o que parou o worker em 21/12: a tabela da API PV ficou nas 13:15 e o
pacote das ocorrências nas 13:00 até a noite, com 22 das 23 pilhas em `strptime` paradas na linha da trava (é também a
conta que não fechava em 15/12: a Altair 3 com 3.370 s de volta para 83 s de rede e 8,7 s de processador). O `ler_data`
devolve o mesmo valor e recusa o mesmo texto; `tests/test_data_sem_trava_21_12.py` recusa `strptime(` em qualquer outro
módulo da plataforma. No mesmo dia, o `_valor_no_tempo` da régua dos trackers (a 2ª conta mais pesada) passou a busca
binária, com o mesmo valor ponto a ponto. Worker lento: ler `/api/sala/largada` e contar a FOLHA das `pilhas` antes de
culpar a fonte ou a memória.

**A tabela da API PV sai na 1ª passada, e as novas tentativas têm prazo (21/12/2026).** O `fetch_all` lê as usinas em três
passadas (8 juntas, 4 juntas, uma de cada vez) e só publicava no fim da 3ª: a API PV que demora numa usina segurava as
outras (24/09: ~2 h; 15/12: 534 s, 196 s e 6.745 s; 21/12, já sem a trava: 1ª passada pronta antes das 19:12 e nada no ar
às 19:22). Agora a 1ª passada publica na hora (`parcial`, `_publica_a_1a`); a usina que ainda vai ser tentada fica com a
linha que já estava no ar (`_linhas_em_espera`), sem virar "sem comunicação" antes da hora nem entrar no `_last_known`. A
marca `em_espera` é a hora em que essa linha foi lida: a tabela sai com a hora nova, e sem ela a leitura antiga virava
"Telemetria parada" ou "desligada" (a Sala mede a idade pela hora da leitura, `_atraso_e_da_tabela`, `_usina_desligada_de`). A 2ª e a 3ª param no tempo que a 1ª levou (ou no `CACHE_TTL`, o maior) e esperam o
disjuntor da API PV fechar (`_pv_disj_espera`: com ele aberto a tentativa falha na hora; às 20:27 a 2ª passada gastou 90
usinas em 125 s e recuperou 1). Quem fica sem a vez (`_pv_ficaram_sem_vez`) vai na frente na volta seguinte e, até lá,
fica com a linha do ar se ela é de até 1 h: sem a vez não é "sem comunicação". No diário (`voltas`): `parcial_s` = quando a 1ª saiu, `sem_vez` =
quantas ficaram. Prova: `tests/test_tabela_sai_na_1a_passada_21_12.py`. A `medida` separa agora `rede_s` (até o
cabeçalho), `corpo_s` e `mb` (o corpo da resposta, que não era contado: Belo Jardim, 690 s com 13 s de "rede") e `cpu_s`:
`corpo_s` alto com `mb` baixo é a API PV mandando devagar, ou o processo sem a vez de ler: `cpu_proc_s` do pulso perto do
`s` da volta diz que é o processo. O ciclo das ocorrências diz quanto levou cada passo (`passos`, `/api/painel/falhas/ciclo`).

**A tabela da API PV lê só o trecho novo do dia (22/12/2026, `pv_trecho.py`, `_pv_ultimas_do_inversor`).** O
`day_inverter` não aceita período e devolve o dia inteiro: às 22:49 de 21/12 uma volta baixou 1.351 MB em 26 min, com o
worker em 5 GB, e a tabela usa no máximo dois registros por inversor (o último e o último com corrente: `build_summary` e
`_pv_plant_inversores_busca`). A resposta vem do mais novo para o mais antigo, então a tabela lê do começo até onde já tinha
lido e fecha a conexão. Regras que seguram o dado:
- o corte recua até o inversor mais atrasado dos que leram nas últimas 3 h, menos 15 min;
- a usina é lida inteira na 1ª leitura do processo, na 1ª hora do dia (a API PV ainda devolve o dia de ontem) e de hora em
  hora, espalhada entre as voltas; o inversor que estreia no dia já mais atrasado que a folga só entra nela;
- na leitura inteira a mesma resposta diz o que o trecho daria, e a diferença, hora ou valor, sai no log e em `diferentes`, e a
  usina que divergiu passa a ser lida inteira pelo resto do dia;
- usina que responder fora de ordem é lida inteira sempre.
**Quem precisa da curva do dia (ocorrências, PR, Análise) segue no `_pv_dia_do_inversor`; campo novo na tabela que use mais
que esses dois registros não pode sair daqui.** `PV_TRECHO=0` no ambiente volta à leitura inteira. No diário
(`voltas[].medida.trecho`): `trecho`, `inteiras`, `conferidas`, `diferentes` (tem de ser 0) e `mb_do_dia` contra o `mb` lido.
A v2 aceita `init` e `end` no `custom_query`, mas gasta a cota histórica (200 mil por mês; a tabela pediria ~800 mil).
Prova: `tests/test_pv_trecho_22_12.py`.

**TTL por cache.** O padrão é `CACHE_TTL` (300s). Um cache pode ter validade própria pela chave
`"_ttl"` — é o caso do SunOp/Axis, em `SUNOP_TTL` (600s, pedido do Levi: status de trackers e
inversores a cada 10 min). O `_` no nome mantém a chave **fora do snapshot**: é configuração, não
estado, e o `_cache_load` faz `update` sem apagá-la. **ETM e trackers da SunOp: 2 min** (`SUNOP_RAPIDO_S`, 08/12/2026,
Levi: "bora deixar os trackers e ETM mais rápidos"): saíram do ciclo do prewarm (que passa de 5 min esperando a API PV)
para o laço próprio `_sunop_rapido_loop`, pelo mesmo filtro (`_prewarm_filtra_noturno`) e o mesmo `_prewarm_um_cache`;
de noite só a ETM passa, de 10 em 10 min. Uma volta = ~4 POSTs de curva de tracker + 1 de last_values da ETM (~2.400
por dia a mais). Prova: `tests/test_ciclo_nao_espera_trackers.py` e `tests/test_sunop_janela_noturna.py`.

**Pausa noturna da SunOp.** Fora de 05:40–18:20 (`_sunop_janela_curva`), o `_prewarm_filtra_noturno`
tira do ciclo as 6 tarefas que dependem de CURVA da SunOp/Axis e mantém as 3 baratas (last_values) —
é o `ts_max` delas que acende falha de comunicação, então a madrugada não fica cega. ~7.3 mil
requisições a menos por noite. **O portão vale só para o reaquecimento de HOJE:** a primitiva
`_sunop_analog_history` fica aberta porque o `_fecha_dia_loop` (01:30) e os backfills horários
trabalham dias PASSADOS de madrugada, e `force=1`/drill é ação do usuário. Nunca mover o portão
para dentro da busca — há teste travando isso.

**Curva de tracker é INCREMENTAL no dia corrente** (`_sunop_trk_curvas`): busca a partir do último
ponto menos 30 min e funde por timestamp (valor novo vence), com uma busca CHEIA por hora para
reconciliar correção que a SunOp faça atrás. ~76% menos payload; a contagem de requisições NÃO muda
(o lote do `analog_values` é de 600 pathnames, `SUNOP_LOTE_PATHNAMES`). Dia passado e cache sem `cheio_h` sempre buscam
cheio. Ao mexer nisso, o teste que importa é o de EQUIVALÊNCIA — fusão errada não dá erro, ela deforma a curva, que é o
insumo de "parado por amplitude".

**Cota da SunOp: 1 milhão por mês NA CONTA desde 01/11/2026** (`SUNOP_COTA_MES`; plano "free-100000-2026-11" no
`/v3/usage/me`: 100 mil por usina x 10, ~33 mil/dia, para TODOS os usuários juntos). O `/v3/usage/tenant` dá a conta
inteira e o `/v3/usage/users` (de administrador; o nosso token responde) diz quem gastou: em dezembro/2026 outro usuário
da conta passou do milhão de 01 a 04/12 (~478 mil/dia), e o extrato estima US$ 0,0005 por requisição acima dele (estimativa
do extrato; fatura, só a SunOp confirma). Até outubro eram 100 mil/mês. **O histórico abaixo é de setembro (29/09/2026)**,
com a cota velha. O extrato oficial (`GET {SUNOP_DATA}/v2/usage/me`, com o
token de API; o `/usage/*` não é cobrável e o dia deles é em UTC, consolidado em lotes) deu **323.816 de 01 a 29/09** e
~22 mil/dia desde 24/09, para um teto de ~3.300/dia. Cortes, todos em `tests/test_sunop_cota_cortes.py`:
- **Status em lotes que atravessam usinas** (`_sunop_last_values_multi`, `SUNOP_LV_LOTE = 1000`): a tabela ia em 19 POSTs
  por leitura (500 por usina) e vai em 7; a ETM ia em 10 (1 por usina) e vai em 1. Nova × antiga com a SunOp de verdade:
  7.002 pathnames, nenhum valor diferente com o mesmo carimbo. Lote que falha deixa sem dados só quem estava nele.
- **`check_token` com validade de 15 min** (`SUNOP_TOKEN_VALIDO_S`): `get_sunop_token` validava na rede a cada chamada e
  `ensure_sunop_meta` (no começo de ~20 montadores) montava o cabeçalho antes do teste de cache. A validade cai quando o
  `/plants` recusa o token (as sessões web já foram derrubadas no servidor em 03/09).
- **Contador completo** (`/api/sunop/uso`): conta o serviço de configuração (`cfg:`), separa a Axis (`axis:`, outra
  conta) e soma ao arquivo do processo anterior — antes cada restart regravava o dia por cima. `_total` é a nossa cota.
- **`SUNOP_COLETA=ronda` no PC** (tokens.txt dele; o padrão, `completa`, é o do servidor): o PC fazia a MESMA coleta do
  servidor. Em modo ronda fica só o que a ronda usa — "SunOp trackers" e "SunOp disponibilidade", com a curva refeita de
  hora em hora (`SUNOP_TRK_TTL_RONDA`; a ronda busca o dia inteiro com `force` na hora de sair e o dia anterior vem do
  fechamento das 01:30). Sem tabela, ETM, strings, Axis, backfill da Falhas nem a Athon na Entrada do PC — quem olha é o
  servidor. Os testes rodam em `completa` por padrão (trava no `conftest.py`): o modo vem do tokens.txt da máquina.
- **A Athon do PC vem do servidor** (12/10/2026, Levi: "a maioria das usinas do tempo real estão sem comunicação"):
  em modo ronda a tabela da Athon não era montada desde 29/09, e o tempo real do PC (o que o Nexus local mostra)
  julgava as 10 usinas pela tabela de 29/09 16:10 — 7 "sem comunicação" e 3 "desligadas", com as 10 normais no
  servidor. O worker do PC lê a tabela que o servidor já montou (`_build_sunop_espelho`, tarefa "SunOp espelho" no
  lugar da "SunOp"; `GET /api/sunop/data` com a senha do painel, a mesma nas duas máquinas, por sessão) e a aba
  serve com `espelho` e sem "SunOp pausada". Nenhum pedido à SunOp; falhou, o SWR segura o último espelho bom. Só a
  Athon (a Axis está sem token nos dois). `SUNOP_ESPELHO_URL` (padrão o servidor), `SUNOP_ESPELHO=0` desliga. Teste:
  `tests/test_sunop_espelho_servidor.py`.
- **Curva de tracker das usinas numa baixa só** (`_sunop_trk_curvas_varias`, mesmo método das strings de 02/09:
  cheia junto em 00:00, incrementais na menor janela; regras em `_sunop_trk_janela`/`_sunop_trk_funde`), chamada antes
  do laço no resumo, na disponibilidade e nos parados: 9 POSTs viraram 3. Nova × antiga real: 80.338 pontos, diferença
  só no quarto de hora ainda aberto (a média dele anda entre as buscas).
- **A Entrada conta os parados da Athon pelo resumo do worker** (`_entrada_trk_do_resumo`, resumo de até 30 min): o
  processo web refazia as curvas de tracker a cada 30 min só para contar. Parados iguais nas 9 usinas (97); "com
  ticket" pelo `parados_com`, o da coluna Tickets.
- **O contador diz de quem é a curva**: `analog_values:trk`, `:str`, `:etm` (pelos pathnames do pedido).
- **O gêmeo mora no servidor; o do PC está desligado de propósito desde 30/09/2026** (corte: um banco só; rodando nos
  dois, os bancos divergem e as chamadas às fontes dobram). Medido em 11/10/2026: o do servidor respondeu em 0,5 s, fontes
  com 13–21 min, `modelar` às 02:14 UTC; o único ReadTimeout (proxy de 30 s) foi às 03:11 UTC, na manutenção diária do
  banco dele. No PC o `/gemeo/` dá 503 sempre: a página diz o porquê (`_gemeo_porque`: no Windows, "desligado de propósito";
  no servidor, timeout = manutenção, tente de novo), em navy para quem navega (a moldura do Nexus) e em texto para o resto
  (Levi, 11/10: "EM gêmeo digital não está dando para acessar!" — a moldura mostrava só "fora do ar (ConnectionError)").
- **A ronda automática pelo WhatsApp saiu em 02/12/2026** (Levi: "o WhatsApp morreu"): o laço e o vigia (fora do worker
  desde 465dc64), o envio, o log (`whats_log.json`), o estado (`whats_enviados.json`, `whats_watchdog.json`), as rotas
  `/api/ronda/whats/*` (status, QR, reiniciar, grupos, testar, prévia), a análise e o book lidos dos grupos
  (`/api/ronda/analise`, `/api/ronda/book`), as observações por usina da mensagem (`/api/ronda/obs`, `trackers_notas`),
  a tela `?antiga=1` do `/ronda/monitor` (`ronda_monitor.html`) com a aba "Envio pelo WhatsApp" do mural e o
  `Rodar Ronda Agora.bat`/`rodar_ronda.ps1`. **Fica:** a lista de parados de todas as fontes (`_ronda_parados_all`, com o
  histórico da recorrência em `trackers_parados_hist.jsonl` e a `/api/ronda/recorrentes`) e os knobs dela no
  `whats_ronda.json` (`excluir_usinas`, `ronda_disp_min`, lidos por `_whats_cfg`); hoje sem chamador, à espera do próximo
  corte. A janela da SunOp para a ronda (`_sunop_libera_ronda`) ficou, inerte (ninguém a abre). Os avisos de link pelo
  WhatsApp dos scripts do túnel (`subir_tunel.ps1`, `tunel_guardian.ps1`, o da Thopen) são best-effort e ficaram.
- **Os cortes de 29/09 tiraram só ~15%** (oficial de 30/09: 19.477). A curva de tracker era 86% do resto (8.707 no
  servidor, 9.331 no PC em ronda). **Vazamento (01/10):** a SunOp devolve curva vazia para os trackers da MTS100, o
  `_sunop_eventos_calc` grava a usina assim mesmo (`eventos []`, `cobertura 0`, `classes None`), o dia das
  Ocorrências de Perdas ficava "parcial" nos 92 dias desde 01/07 e o `_perdas_ocor_warm_loop` rebaixava, de hora em
  hora, a curva de cada usina da Athon de cada dia, uma por uma. Agora usina com cobertura 0 não deixa o dia parcial
  (`_trk_ev_sem_curva`), quem a curva de reserva classificou conta como visto (o dia fecha e vai para o cache) e a
  reserva vem numa baixa só. O aquecimento em si saiu do worker em 12/10/2026 (ver "Teto de memória do worker"). Régua antiga × nova
  com dado real: 0 ocorrências diferentes nos 23 dias de curva parcial — tirar também a de cobertura parcial (1ª
  versão, no ar por engano às 10:10 de 01/10 no 1302d77 de outra sessão) sumia com 168. Detalhe e medição:
  `docs/sunop-economia-requisicoes.md`.
- **Teste não grava arquivo de estado** (`conftest.ARQUIVOS_DE_ESTADO`, conferido por `tests/test_isolamento_estado.py`):
  um teste da cota chamava o `_sunop_eventos_calc` de verdade e às 09:51 de 01/10 o `trk_eventos.json` do PC (11,7 MB)
  virou 388 bytes, até o worker regravar da memória. Arquivo de estado novo (`_p_dado`/`_p_cache`) entra na lista.
- **Teto de 30 mil por dia (08/12/2026**, Levi: "conseguimos fazer até 30000 pelo SunOp por dia!"; era 3.000 desde
  04/10) **e domingo sem SunOp (04/10/2026**, Levi: "domingo não faz requisições"; "só a ronda
  poderá"). `_sunop_pausa()` → `None`/`"domingo"`/`"teto"`; teto por máquina (`SUNOP_TETO_DIA`: 29.700 servidor, 300 PC),
  contando a Axis e o serviço de configuração. Fecha `_sunop_req`, validação do token, `/plants` e o livro de trackers (só
  banco); o prewarm tira as tarefas da SunOp. A ronda abre a janela (`_sunop_libera_ronda`, em `_ronda_coleta_do_slot`) e
  a retentativa do mesmo horário reaproveita a coleta por 10 min. A retenção segura o último dado bom sem prazo; o que a
  tela diz dele está logo abaixo. O `conftest` desliga a pausa (`SUNOP_PAUSA_LIGADA`); `SUNOP_PAUSA=0` desliga em produção.
  **Token web vencido não vai à rede** (`_sunop_web_vencido`): o da Athon (23/07) e o da Axis (17/07) custavam ~2.850
  recusas por dia no servidor. A Axis está sem dado desde julho: falta o `AXIS_API_TOKEN`. Teste:
  `tests/test_sunop_teto_domingo.py`.
- **A leitura que a pausa segura não diz como a usina está agora (27/12/2026).** Domingo à tarde, seis usinas da Athon em
  vermelho, "Usina sem produção": a linha segurada era a das 23h38 da véspera, potência zero porque era noite, e a régua a
  lia como de agora, com sol. Regra (`_leitura_sem_sol`, no `_macro_status`): **com sol agora, a leitura feita sem sol não
  prova usina parada, inversor parado nem string sem corrente; na pausa, a de outro dia também não, mesmo com sol.** Na
  pausa a usina sai `sem_comm` com `fonte_pausada` ("SunOp pausada (domingo)", "SunOp pausada (teto do dia)") e a causa com a
  hora ("… · última leitura 26/12 23:38"); nas outras fontes fica "ok" com "Sem sol na última leitura (…)" até as 2 h da
  Telemetria parada (com a tabela da fonte atrasada, até ela sair: a frase da cor diz a hora da tabela). A usina parada DE
  VERDADE, com leitura de hoje com sol, segue vermelha, também na pausa. Antes das 7h a hora da leitura se mede pela altura
  do sol (a das 06:55 de dezembro vale); sem o estado no cadastro, pela janela fixa.
  - A linha segurada leva `retido` e `pausa` (`_sunop_linha_retida`), refeitos a cada volta. **Não levam `pausa`** a que o
    scadaGridco lê (`fonte_strings`; se calou no domingo, é telemetria parada) e a que já estava muda antes
    (`falha_comunicacao`): essa segue "Sem comunicação", no "Crítico agora" e no Início. O logger que dorme todo fim de tarde
    também chega mudo, e leva: calou com o sol, medido quando a pausa começou (a meia-noite do domingo; no teto, agora).
  - A OS de religamento aberta não faz da pausada uma "Usina desligada" (`_usina_desligada_de`): ela não calou, ninguém a
    leu. A marca do analista segue valendo.
  - `fonte_pausada` vai no rollup, na Entrada (`/api/entrada/tempo-real`) e nas partes da usina dividida. Quem conta: na
    Sala ela é lilás, com o texto na coluna Situação, **fora do "Crítico agora"** e, na lista, abaixo de quem tem problema
    de verdade (`pesoSit`); no Início não soma em "sem comunicação"; no quadro de Comunicação o detalhe da célula é a causa.
    Sem sol, nada muda (a frota dorme), nem para o logger que dorme com ela (`_calada_sem_falha`); a usina aberta sem cópia
    guardada do detalhe diz a pausa também à noite, e não o erro da fonte (`semNova`).
  - Na usina de várias plantas, a soma só refaz a causa que fala de número (`critico`, `atencao`, `sem_producao`): na "ok" e
    na `sem_comm` fica a da planta que decidiu. Refeita, a usina verde dizia "2 inversor(es) parado(s)". Com a cor do logger
    do COS (`via_cos`), a hora da fonte não entra na conta: ela é velha por definição.
  - O detalhe (`/api/sunop/plant`) leva `idade_s` sempre, e `retido` já na primeira resposta, que sai antes de a releitura em
    fundo registrar a falha. Na Sala, a cópia segurada (ou com mais de 15 min) não reconta as strings da linha, diz "leitura
    de 26/12 às 19:30" e é relida por baixo de 6 em 6 s, no máximo cinco vezes (`esperaNova`: a cópia nova pode demorar).
    Com a SunOp pausada, só na volta de 5 min em que a pausa já acabou (`soltaSeguradas`), que também relê o detalhe lido ao
    vivo em outro dia (depois das 7h) e esquece a falha que a pausa causou. Antes, a tela aberta de domingo para segunda
    ficava com os inversores do sábado.
  - **As outras abas da usina na pausa.** Trackers sem nenhuma leitura no dia: "nenhuma leitura hoje", e não "0 parados" com
    "Todos os trackers seguindo o alvo" (`trkAgora`; Jacundá 1, 119 trackers que só a SunOp lê), e o cartão do tracker sem
    leitura no dia é lilás, não verde. Com leitura no dia, a aba mostra os trackers mesmo com as strings paradas ("cada
    leitura mora no lugar dela", na seção da Sala). Estação: a análise que o servidor segura é a de sábado; a aba diz "sem
    leitura hoje" e a hora da última, sem alarme, e a visão geral não a lista. Nas outras fontes a regra é a de "A estação
    acompanha a volta da tela", na seção da Sala.
  - Teste: `tests/test_sala_sunop_pausada_27_12.py`.
- **Para não repetir (cota da SunOp):** dia fechado sem dado na fonte é resultado, não pendência; laço que refaz
  dia passado tem teto de tentativas; curva da SunOp vai em lote, nunca usina por usina num laço de dias; credencial
  vencida não vai à rede; depois de cada mudança que toca a SunOp, medir o `/api/sunop/uso` das duas máquinas por 1 h
  contra o teto de ~140/h.

**Curva da SunOp pelo acervo do gêmeo (FASE 4, `_sunop_analog_history`).** O gêmeo guarda em UTC; a plataforma lê a
SunOp na hora da usina. Desde 28/09 a janela vai ao gêmeo em UTC e o carimbo volta na hora da usina, no texto da SunOp,
pelo fuso de CADA usina (`_sunop_fuso_usina`: estado da Info Geral → `sol.fuso`, reserva Brasília). Antes o drill de dia
passado saía 3 h adiantado, a pré-análise de ETM da Athon parava (TypeError: carimbo com e sem fuso no mesmo diagnóstico,
parada desde as 08:50 de 28/09) e o PR pegava o EPD da véspera (MRO100 21/09: 1.902 kWh por inversor em vez de 1.198).
Dois testes travam os dois lados: `tests/test_fase4_fuso_da_usina.py` (inclui o fuso do `gemeo/config.toml` igual ao da
plataforma) e o contrato em `gemeo/tests/test_app_curva_fase4.py` — a rota devolve UTC; se o gêmeo passar a devolver hora
local, a plataforma converte duas vezes. O acervo tem strings e trackers pela metade (30–43 dos 48 quartos de hora de
06–18 h por dia, marca d'água da ingestão) e strings a 15 min contra 5 da SunOp: dia passado pelo gêmeo pode vir com
buraco. E o gêmeo que serve só PARTE de uma chamada não economiza pedido — a SunOp recebe o POST do mesmo jeito (190 de
5.036 chamadas de 22 a 28/09: pré-análise de ETM e drill de strings).

**Trackers da API PV têm laço próprio (`_pv_trk_loop`, 22/09/2026) — fora do ciclo do prewarm.** A varredura
baixa o dia inteiro de cada usina (8,8–13,8 MB) e levou **897 s** medida sozinha, contra ~3 min de todo o resto
do ciclo. Dentro da ETAPA 3, que só acaba quando a última tarefa acaba, ela fazia o ciclo inteiro durar ~16 min
em vez de 5 — era o "atualizado 17:48 sobre leitura de 16:54" que o Levi via. No boot, a 1ª volta do laço
espera a 1ª aba principal sair (`_ABA_PRINCIPAL_SAIU`, com teto): a **largada do worker é a hora mais
disputada** — ~25 laços começam juntos sob o mesmo GIL, e boot + ETAPA 1 + aba principal, que custam ~3,6 min
sozinhos, levaram **23 min** no servidor (26 aqui) do boot até a publicação. Consequência prática: cada deploy
deixa a tela com dado velho por uns 20+ min. Não recoloque "PV trackers" no `outros` do ciclo.

⚠️ **Armadilha ao mexer no `_prewarm_um_cache`.** Para caches de TTL próprio a margem é o
**período do ciclo**, não 30s fixos, e isso não é preciosismo: com margem fixa, um cache cujo TTL é
MAIOR que o ciclo é pulado numa volta e refeito só na seguinte — o período efetivo vira **2× o
ciclo** (TTL 600 com ciclo de 8,8 min dá 17,7 min, o dobro do que se pediu). A pergunta certa não é
"já venceu?", é "aguenta até eu passar aqui de novo?". Essa regra vale **só** para quem tem `_ttl`:
aplicá-la aos demais os faria reconstruir mais cedo em ciclo curto, ou seja, MAIS requisições.

**API PV fora do ar não pode travar as outras fontes (24/09/2026).** O ciclo é UM só, em série: ETAPA 2 = aba da
API PV, ETAPA 3 = Athon, Axis, SEMP, Alves Lima, 2C, ETMs e banco, ETAPA 4 = as caras (PR e parados da API PV
entre elas). Em 24/09 a API PV parou de responder às 09:10 (às 14:35 o `/authenticate` não respondia em 150 s):
cada chamada esperava o timeout inteiro, as três passadas do `fetch_all` somavam horas, e às 14:42 o banco da
Thopen tinha leitura das 14:40 enquanto a plataforma mostrava a das 13:50 — o Levi viu TODAS as fontes "sem
comunicação". Três travas: (1) **disjuntor da API PV** (`_PvDisjuntor`, montado no `_http()` só para o host
dela): `PV_DISJ_FALHAS` falhas de REDE seguidas → toda chamada falha na hora (`PVForaDoAr`, subclasse de
`ConnectionError`) por `PV_DISJ_ABERTO_S`; resposta HTTP de erro não conta, a API está viva; (2) **teto na
ETAPA 2** (`_prewarm_aba_principal`, `PREWARM_ABA_PRINCIPAL_MAX_S`): passou, a aba segue em fundo; (3) na ETAPA 3
quem depende da API PV vai por último (`PREWARM_DEPENDEM_API_PV` — tarefa nova da API PV entra nesse conjunto;
um teste confere que os nomes existem no laço), e **quem o teto deixou sem começar vai na frente do seu grupo na
volta seguinte** (`_PREWARM_FICARAM`, `_prewarm_ordem_etapa3`, 30/09/2026): com a fila sempre igual, o fim dela nunca
rodava com a API PV lenta — a tabela de strings da 2C parou em 13:46 no servidor e a análise de ETM dela em 12:32,
enquanto SEMP e Alves Lima, antes na fila, eram refeitas às 15:56. Não muda quantas rodam juntas, só quem entra. Não troque o disjuntor por timeout menor: a API LENTA (48 s por
usina às 12h do mesmo dia) responde, e é por isso que a 1ª passada espera 90 s (`PV_TIMEOUT_1A_PASSADA`).

**Teto em TODA etapa, e nada em dobro (24/09/2026, 15:51).** Uma hora depois, o mesmo defeito com o banco da Thopen:
ele passou a comprimir os dados antigos (TimescaleDB) e a consulta da tabela do Banco (`_pg_build_snapshot`, 30 dias
com `DISTINCT ON`) foi de ~3 s para **83 s sozinha**. Com cópias dela no web e no worker, na plataforma local do PC do
Levi e as órfãs que cada restart deixa rodando no banco, nenhuma terminava — e a ETAPA 3, que só acabava com a última
tarefa, segurou a Athon de novo. `_prewarm_paralelo` espera no máximo `PREWARM_ETAPA_MAX_S`; quem passa segue em
fundo e a volta seguinte não começa outra igual (`_PREWARM_EM_VOO`). E o web não reconstrói mais a tabela do Banco
vencida (`_MODO_WEB` em `_pg_get_snapshot`, como o `_swr`). Consulta órfã no banco se vê em `pg_stat_activity`
(`client_addr` do servidor, `query_start` antes do restart) e sai com `pg_cancel_backend` — é leitura, nada muda.
A consulta em si foi trocada no mesmo dia: em vez de ordenar 30 dias de leituras inteiras, cada dispositivo do cadastro
(`tb_devices`) busca a sua mais nova pelo índice `(device_id, timestamp DESC)` com `LIMIT 1` — 7,8 s contra 875 s
da antiga com o banco carregado, e 6.020 linhas iguais na MESMA foto do banco (`REPEATABLE READ`, o jeito de comparar
duas consultas enquanto o dado chega). Não volte ao `DISTINCT ON` em janela longa: o banco comprime o que passa de 7
dias, segmentado por `device_id`.

**Abrir usina da API PV (drill, `_pv_plant_inversores`, 24/09/2026).** Com a API PV lenta, abrir a Santana do Ipanema
(24 inversores) levava 1–2 min: `day_inverter`, lista de usinas e `plant_devices` iam uma depois da outra (18,5 + 10 +
10,6 s), e à noite a combiner de CADA inversor era consultada (24 chamadas, todas 429). Agora as três vão em paralelo,
os dispositivos vêm do cache de 30 min do `_pv_plant_devices` (só guarda resposta boa — o `_pv_dev_names` guarda até a
falha), a combiner só é consultada em usina String Box do cadastro ou inversor gerando (a porta do `build_summary`), e
combiner que falhou espera `PV_COMB_ESPERA_FALHA_S`. Medido na mesma hora: 34,8 → 11,0 s, resultado idêntico.
**Falha no drill não é usina vazia (30/09/2026, Guatambu 2: "fica 'carregando inversores...' (...) do nada o nome
some").** Passados os 90 s da tela com a API PV lenta, o `loadPlant` guardava `[]` calado (e o 504 `{error}` da rota
também), e reabrir não tentava de novo — o `RD.plants` só se esvazia recarregando a página. Agora a falha vai para
`RD.plantErro` com o motivo e "Tentar de novo" e não fica guardada; aos 10 s a linha diz que está esperando
(`RD.plantLento`); vazio de verdade diz "A fonte não devolveu inversores". No servidor, uma busca por usina de cada
vez (`_pv_plant_em_voo`): quem chega no meio espera a que está correndo e leva o memo de 90 s dela, em vez de abrir
uma segunda igual na API que já está lenta; se ela falhou, quem esperou leva a mesma falha (`_pv_plant_falha`) — às
21:48 a Guatambu 4 deu 504 aos 60 s e a abertura que esperava fez outra busca, 504 aos 120 s. Quem chega depois da
falha tenta de novo. Testes: `test_drill_usina_falha_visivel.py`, `test_drill_api_pv_rapido.py`.
**A linha da usina pelo drill (12/10/2026**, Levi: "quando abrisse e o resultado desse que a diferença é menor ou maior
automaticamente atualizaria o número de diferença da UFV"). A linha vem da tabela montada minutos antes; o drill busca na
hora (SMP100 às 17:23: linha −2 da tabela das 17:18, inversores 5.2 −3 e 6.1 −8). Com o drill mais novo que a linha,
`_resumoDrill` troca ativas, esperadas e diferença pelas dos inversores NA CONTA (diferença = soma das faltas, a régua do
`_dif_por_inversor`; desligado, com OS e sem visão ficam fora, como no drill; inversor na conta sem esperadas = fica a
linha), com o ícone e o título dizendo de quando. Tabela mais nova vence. Reabrir a usina depois de 2 min busca os
inversores de novo sem apagar a lista (a releitura que falha mantém a anterior). Só na tela: a Entrada e o Painel NOC
seguem a tabela. Teste: `tests/test_linha_usina_pelo_drill.py`.

**Teto de memória do worker (11/10/2026).** O worker subiu às 00:39 de 11/10 e às 22:52 tinha 5,5 GB (0,3 GB livres de 20
no PC, na hora do fechamento das 23:30; o PC já tinha travado na noite anterior), e cada restart voltava a passar de 3 GB
em 15 min. Medido DENTRO do worker vivo (`sys.remote_exec` do Python 3.14, script só de leitura, com o Levi autorizando —
o processo não para): às 23:45, 4,3 GB privados; o `_pv_trk_dia_cache` (dia cru de trackers da API PV, também o das
plantas da 2C) era 1,8 GB — 86 entradas de hoje com 3,9 milhões de pontos, ontem, e plantas da 2C de 03/07 e 06/07 com
~273 mil pontos cada, trazidas pelo `_perdas_ocor_warm_loop`; o memo da 2C, 96 MB; o `_trk_eventos`, 88 MB; o resto,
miúdo. "Dia fechado nunca expira" tinha virado "nunca SAI": cada dia vivido (~1–1,8 GB) e cada dia antigo que um laço
tocasse ficavam até o restart — e a reciclagem das 03:00 só vale com 12 h no ar. A regra agora (`PV_TRK_DIA_TETO_PONTOS`
= 1,5 milhão de pontos ≈ 330 MB, `PV_TRK_DIA_OCIOSO_S` = 2 h, `_pv_trk_dia_poda`): HOJE fica fora; o PASSADO tem teto,
imposto na hora de guardar e no faxineiro; passou dele, sai primeiro o que foi lido UMA vez (varredura: aquecimentos, o
ontem que virou passado à meia-noite), o mais antigo antes, e o RELIDO fica — é o backfill da hora relendo os mesmos
pares de cobertura baixa (julho a outubro, 2–7 mil pontos cada), que não pode rebaixá-los da API PV, que é paga; nem "o
dia mais antigo primeiro" nem LRU puro serviam. Dia passado ocioso há 2 h sai. Vale também no web desde 22/10/2026 (ver
"Os caches da API PV com prazo e teto também no web"; até ali era só no worker). O
memo da 2C (`_2c_trk_memo_poda`) e a marca de "dia vazio" (`_2C_TRK_VAZIO_S`) só guardam o que ainda servem. Prova:
`tests/test_worker_memoria_teto.py` — inclusive o MESMO backfill com e sem teto, acervo de eventos e curvas idênticos
(o que sai é dia fechado e volta igual; custa uma busca, não um número).
**A válvula pela memória e o relatório que chega aos grandes (02/12/2026; auditoria de 02/11, achados 6 e 10).** Raio-X do Nexus em 02/12/2026: o worker de 3,1 GB às 16:20 para 4,5 GB e 0,8 GB no swap às 17:13 e 5,1 GB e 1,2 GB às 17:40, com a máquina de 14,9 GB trocando com o disco e o banco e o Nexus lentos juntos; de manhã ele tinha ~21 h no ar, porque a reciclagem das 03:00 saía por `return`, que espera as threads de fundo. Agora (`worker.py`, `motivo_para_reciclar`): memória própria + swap no `GRIDCO_WORKER_TETO_MB` ou acima saía já (código 75) e o serviço o subia de volta. **Desde 03/12/2026, o reinício tem hora marcada** (Levi: "reinicie o worker sempre antes de iniciar [...] às 7 horas da manhã e às 8 horas da noite"): às 06:30, para o worker estar aquecido e o banco calmo às 07:00, e às 20:00 (`REINICIOS`, com 30 min de janela e pelo menos 1 h no ar); fora deles, só no `GRIDCO_WORKER_CRITICO_MB` (6.500, com 2 h no ar). O caso: às 14:20 de 03/12 o teto de 4,5 GB reciclou no meio do expediente, e a subida do worker (o BD inteiro do banco e ~35 caches juntos) pôs o disco em 64% de espera; o banco, na mesma máquina, ficou lento, e o Nexus inteiro esperou por ele. O teto de 4,5 GB, as janelas da ronda e a reciclagem das 03:00 saíram. O relatório de memória (`_relatorio_memoria_worker`) mede primeiro os caches do faxineiro e os de `_RELATORIO_PRIMEIRO`, depois os contêineres com mais itens, e só então o resto: na ordem do sys.modules os 3 s acabavam antes dos grandes, e o Raio-X dizia "parou no teto de tempo" sem nenhuma variável. Prova: `tests/test_worker_valvula_02_12.py` e `tests/test_worker_relatorio_ordem_02_12.py`.
**O dia de trackers compacto (02/11/2026, auditoria do worker, achado 7; num bloco só desde 28/12/2026).** O cache guarda a
curva, o alvo e a última leitura de cada usina e dia num bloco cada (`_pv_trk_compacta`, `compacto.py`): a lista de horas uma
vez e as posições de cada tracker num `array('d')`, com NaN no lugar de None. São ~8 B por ponto contra ~218 do `{x, y}`. O
`_pv_trk_dia` monta a curva de sempre na saída, a cada leitura (quem lê pode mexer nela sem mexer no cache); com
`curva=False` (o overview e a ronda da 2C, que só querem a última leitura e saber se há curva) a curva segue fechada.
**Compacto não bastava**: solto em ~600 pedaços por usina, ele foi o cache que mais prendeu memória já solta nas quatro
medidas de 27 e 28/12 (de 143 a 261 MB). Refeito fora do servidor com 88 usinas e 8 threads: o que ele ocupa em páginas de
207 para 47 MB, e o que prende de 101 para 2; ler o cache inteiro, de 0,6 para 0,3 s. Prova:
`tests/test_worker_trackers_compactos.py` e `tests/test_trackers_num_bloco_28_12.py`. A validade do dia de hoje é pela hora
(`_pv_trk_dia_ttl`, achado 9): 30 min
das 06h às 19h e na última hora (23h, para o dia fechar completo como antes); de noite e de madrugada, as 12 h da
combiner. Das 19h à meia-noite o dia inteiro era baixado de novo ~10 vezes por usina (~7 a 11 GB por noite da API PV).
Prova: `tests/test_worker_trackers_noite.py`.
**O worker mais enxuto (02/11/2026, auditoria do worker, achados 16 a 20).** A combiner guarda um texto por leitura, não
um por string (~65 MB dos 199 MB do `_pv_comb_cache`), e a 2C um datetime por minuto para todos os trackers do dia (o
`strptime` por ponto eram ~860 mil por montagem). O túnel só sobe no PC Windows (a ronda do WhatsApp e o vigia dela
saíram em 02/12/2026). Saíram, sem chamador nenhum no repositório: a leitura da planilha de Tickets para o
`TICKETS_OS` (`load_tickets_os`; o `/api/os-performance` lê o Fracttal), o `_pv_curva_warm_kick`, o
`_perdas_trk_eventos_fonte` (da aba Perdas que saiu em 12/10) e a lista `_whats_log` (a tela lê o disco desde 11/10).
Prova: `tests/test_worker_enxuto.py` e a suíte inteira.
**Aquecimentos da aba Perdas antiga: fora do worker (12/10/2026, Levi: "extirpa essa porcaria que não serve para nada";
a tela de verdade é a Falhas do Diagnóstico).** O `_perdas_ocor_warm_loop`, o `_perdas_pv_warm_dm1_loop` e as
ocorrências que o fechamento das 01:30 montava enchiam o `_PERDAS_OCOR_CACHE` e o `_pv_trk_dia_cache` DO WORKER, que o
web nunca lê (dois processos, duas memórias — sobra do modo SOLO); para isso baixavam da API PV os dias de julho da 2C a
cada boot. A Falhas lê `trk_eventos.json`, `perdas_strings.json` e `paradas_book.json` (`falhas_job.py`), que o laço de
eventos, o backfill da hora e o fechamento seguem enchendo. Não há gêmeo de strings para tirar: o aquecimento "strings
SunOp/Axis" do ciclo também alimenta o sino e o relatório (`_strings_problema_rows`).
**A aba Perdas do Monitoramento saiu inteira (12/10/2026, Levi: "tira a aba Perdas do menu também — destrói essa
porcaria").** Ela vivia no iframe do Tempo real (`/monitor?fonte=…&embed=1`), ao lado de Strings, ETM, Geração, Trackers,
PR e Curva. Saíram a vista, o item do menu e o `?view=perdas` (cai em Strings), as 9 rotas que só ela usava (ocorrências e
parados de tracker, strings zeradas e ocorrências, qualidade do dado, os quatro exports) e o que só elas alcançavam
(cache e classificação das ocorrências, cobertura por curva, `_str_ev_rows_range`). FICAM, porque outras telas leem:
`/api/perdas/<fonte>/trackers/paradas-hist` (painéis de usina e de portfólio), `/api/perdas/fechamento` (status do
fechamento das 01:30) e a curva de reserva `_trk_ocor_curva_list` (rota de depuração `/api/trk/regua/diff`). Prova:
`tests/test_perdas_fora.py`. O backfill do mês do PV (`_trk_ev_pv_mes(force=True)`) reenfileirava a cada hora os ~1.263
pares (usina, dia) que nunca classificam (cobertura 0), ~2,4 h por volta, com o `_trk_ev_hoje_loop` parado enquanto
isso. Desde 02/11/2026 (auditoria do worker, achado 5) o par de dia passado tem o teto de tentativas por boot
(`_trk_ev_bf_att`, `("pv", dia, usina)`), o force das outras fontes também (`_trk_ev_backfill_fontes`), e o dia de hoje
antes da janela (`TRK_EV_WIN_INI`, 06:00) não vira pedido. Prova: `tests/test_worker_backfill_teto.py`.
**Medido de novo em 20/10/2026 (chat de desempenho do Nexus).** O Raio-X do Nexus no servidor (7,1 GB) mostrou a
máquina com 0,2 GB livres e 3,2 GB no swap às 14:17, este worker com 3 GB às 14:45 e 3,3 GB às 16:12, quando o Nexus
inteiro travou esperando o disco (ele com 1,5 GB no swap). Dentro do worker do PC (`sys.remote_exec`, só leitura, Levi
autorizando), às 15:18, 4,4 GB privados: `_pv_trk_dia_cache` 1,6 GB (o dia de HOJE, 88 usinas e 2,6 milhões de pontos
às 15:24, fora do teto de propósito, ~218 B por ponto `{x, y}`; o passado no teto, 1,47 de 1,5 milhão), o
`_2c_str_dia_cache` 518 MB (hoje e ontem), `_pv_comb_cache` 282 MB, `fonte_api._cache` 171 MB, o resto miúdo; e ~1,3 GB
do próprio processo (o que o alocador guarda depois de liberado). Duas correções, sem mudar nenhum dado:
- **As strings da 2C com um datetime por minuto** (`_2c_strings_dia_api`): cada ponto (datetime, A) tinha o seu
  datetime (48 B de ~112) e um `strptime`; agora o minuto é um objeto só para todas as strings do dia. Dia sintético de
  1.056 strings e 824 mil pontos: de 88 para 57 MB, montado em 5,6 s contra 2 a 3 min, igual valor a valor ao cálculo
  antigo. Teste: `test_o_mesmo_minuto_e_um_objeto_so_nas_strings_do_dia` (`tests/test_2c_sem_email.py`).
- **A memória solta volta ao Linux** (`_limita_arenas` no começo do `worker.py`, `_devolve_memoria` depois de cada
  passada do faxineiro): no máximo 2 arenas de malloc (sem limite, as ~30 threads abrem até 8 por núcleo e a sobra fica
  espalhada) e `malloc_trim(0)`. Só no Linux (no PC nada muda); o efeito se mede no servidor, pelo Raio-X do Nexus
  (seção "Quem ocupa a memória da máquina"). Desde 28/12/2026 o worker devolve a cada 2 min ("A página vazia que não
  volta", abaixo). Teste: `tests/test_worker_devolve_memoria.py`.
- **O worker sobe com o malloc da glibc** (02/11/2026, auditoria do worker, achado 8; `_alocador_do_sistema` no topo do
  `worker.py`): o limite de arenas e o trim só valem para a glibc, e objeto de até 512 B (quase todo ponto de curva) vem
  do pymalloc, cujos blocos de 1 MiB só voltam ao sistema 100% vazios (a sobra de ~1,3 GB acima). No Linux o worker se
  reinicia pelo exec com `PYTHONMALLOC=malloc`, antes do `import app`; a volta é `GRIDCO_PYMALLOC=1` no ambiente do
  serviço. O efeito se mede no RSS de 12 h do Raio-X. Teste: `tests/test_worker_alocador.py`.
O dia de hoje dos trackers em formato compacto (o "não mexa nos trackers agora" de 20/10) saiu em 02/11/2026: ver "O dia
de trackers compacto", acima; as respostas das telas não mudam.
**O relatório de memória do worker, que o Raio-X do Nexus mostra (20/10/2026, à noite).** No servidor o worker foi de
3,7 para 5,0 GB (com o swap) entre 16:12 e 16:38 de 20/10, rápido demais para o que se mediu no PC: um backfill que só
roda lá, e a medição de dentro (`sys.remote_exec`) só dava no PC. A cada passada do faxineiro, depois de devolver a
memória, o worker (`_relatorio_memoria_worker`) estima POR AMOSTRA (`_tamanho_estimado`: contêiner com mais de 100 itens
tem os 10 que parecem maiores medidos um a um e 10 dos outros pela média; também o objeto comum, pelos atributos e
`__slots__`) e com teto de 8 s de processador quanto cada variável dos módulos da plataforma ocupa, e grava em
`/dev/shm/gridco_plataforma_worker.json` (`RELATORIO_MEMORIA_ARQ`; a memória compartilhada da máquina, que o Nexus, outro
usuário, lê sem configuração: por isso 0644) as 12 maiores, a memória do processo e o histórico das últimas 3 h (18
passadas). Gravado com outro nome e trocado de uma vez: o processo morto no meio deixa o relatório anterior inteiro. Só no
Linux; não muda nenhum dado. O Raio-X do Nexus (seção "Dentro do worker da plataforma") mostra cada variável agora × ~1 h
antes e avisa quando o relatório passa de 30 min (o worker parou de anotar). Teste: `tests/test_worker_relatorio_memoria.py`.
**A conta mora no `medida_memoria.py` desde 25/12/2026**, o mesmo arquivo do Nexus (`nexus/casca/medida_memoria.py`: mudou
num, leve ao outro). Antes ela media só os 10 PRIMEIROS itens de um dicionário grande (uma variável de 338 MB saía com
1,7), o teto era de relógio (contava a espera pelas outras threads e parava no meio) e o que não coubesse ficava de fora
para sempre; agora o que faltou abre a passada seguinte, e cada medida guarda a hora dela (`medida_em`). O relatório traz
`soma_mb` (tudo, não só as 12 maiores), `faltam` e `em_uso_mb` (o `mallinfo2` da glibc 2.33+). Na tarde do mesmo dia, com
1.990 MB já soltos e presos no worker 3 h depois de subir, entraram o que separa as causas: `biblioteca_mb` e
`paginas_grandes_mb` (`/proc/self/smaps_rollup`), `livre_mb` e `livre_pedacos` (o tamanho médio do pedaço livre: abaixo de
4 KB o `malloc_trim` não devolve) e `devolveu_mb` e `apos_devolver_mb` (a memória antes e depois do trim). Prova:
`tests/test_medida_memoria_25_12.py`.
**A causa, e a regra que ficou: curva guardada vai num bloco só** (`compacto.py`, 25/12/2026). A linha nova do Raio-X, às
18:45: bibliotecas 45 MB, páginas grandes 16 MB, 2,8 milhões de pedaços livres de ~2,7 KB, e ~1,8 GB presos depois de um
trim que tirou 1,8 GB. O cache guarda pontos soltos, e cada um prende a página de 4 KB em que caiu, no meio da resposta que
foi solta. Trocar o alocador não resolve: no Linux, com dados inventados, os mesmos 778 mil pontos (184 MB em uso) seguravam
976 (pymalloc), 1.000 (mimalloc) e 1.082 MB (glibc); num bloco por resposta, 76 MB na glibc e 348 no pymalloc. Por isso a
glibc fica. Nesse formato: `_sg_curvas` (281 MB) e as `curvas` do `_pv_comb_cache` (269 MB com o resto). Quem lê recebe uma
cópia igual à de antes; abrir a de um inversor com o dia inteiro custa ~17 ms (medido no PC). Cache novo de curva nasce
assim. Na 2ª parte, no mesmo dia, mais quatro (~300 MB somadas): `_2c_str_dia_cache` (um bloco por usina; `so=` abre só o
dela, e as últimas leituras ficam anotadas ao lado), `_sunop_str_hist` e o `_axis_str_hist` (a hora do último ponto em
`ultimo`, para a janela da busca não abrir a curva), `_PV_SG_REGS` e `_pg_trk_curva_cache`; abrir custa de 5 a 55 ms (no PC).
Prova: `tests/test_curvas_num_bloco_25_12.py`. Desde 28/12/2026, também o dia dos trackers da API PV (acima) e o índice da
disponibilidade (`_frac_disp_mem`), que ocupava 18 MB e prendia 102: ~80 mil objetos viraram 15 (no arquivo do PC).
**Dado que não é curva, mas é grande e se lê por parte, vai em `compacto.EmBlocos`** (28/12/2026): lê-se como o dicionário,
e só a chave pedida se abre, numa cópia. No índice da disponibilidade é um bloco por mês (abrir dezembro custa ~14 ms;
novembro, ~31, no PC). O que se pergunta item a item num laço fica em `soltos` (a `comunicacao`: a cascata e o relatório a
consultam OS por OS). E quem lê os meses todos a cada pedido guarda a própria resposta enquanto o índice é o mesmo:
`_religamentos_abertos_usina` roda a cada tabela e a cada tempo real, e abrir tudo custaria ~45 ms por pedido. Leitor novo do
índice que varra os meses a cada pedido faz o mesmo. Prova: `tests/test_indice_disp_em_bloco_28_12.py`.
**O livro grande do banco também** (`compacto.Linhas`, `cobertura.Decisoes(em_bloco=True)`, 28/12/2026). O `_DPF`, que o
Raio-X mostrou prendendo de 26 a 70 MB, não é o livro das falhas: é a dimensão de equipamento do Modo de-para. O worker
guardava as 49 mil linhas soltas e a árvore inteira delas só para traduzir o código dos trackers. Agora as linhas ficam num
bloco (cada `for` abre uma cópia: quem precisa delas toda hora guarda o que tirou), a tradução guarda só os códigos
(`depara_fracttal.codigos`), e a árvore (`Foto`) só existe com o Modo de-para aberto, no web. Refeito no PC com uma dimensão
inventada do mesmo tamanho: de 618 mil objetos e 59 MB para 41 mil e 9, o que prende de 19 a 27 MB para 3 a 7, e os códigos
traduzidos iguais. Dado novo da dimensão que se use o dia todo entra em `codigos`, não chama a `Foto`. Prova:
`tests/test_depara_foto_em_bloco_28_12.py`.
**Os blocos encolheram as curvas, mas não o preso** (27/12/2026): com tudo parado às 00:50, 1.096 MB em uso e 1.872 presos.
O tamanho de uma variável não diz quanto ela prende, então o worker passou a contar as páginas de 4 KB que cada uma toca
(`medida_memoria.paginas_presas`, `_presas_passada`): com 1 h e com 4 h no ar, e só com folga de memória, porque percorre os
objetos um a um. Sai no relatório (`presas`) e no Raio-X, "Quem prende a memória já liberada". **Nunca pelo
`gc.get_objects()`**: ele devolve lista e tupla ainda pela metade, e ler uma derrubou o processo no teste; o que as funções
seguram vem das variáveis delas (`sys._current_frames`). Prova: `tests/test_paginas_presas_27_12.py`.
**A medida ampliada** (27/12/2026): olhando só as 30 maiores variáveis, 1.827 de 3.432 MB ficaram "sem dono", e isso não dizia
se era dado pequeno, biblioteca ou página vazia. Agora vão todas as variáveis (as que menos prendem numa linha só), o cache
escondido em função e as bibliotecas (`resto_do_processo`), e `medida_heap.py` percorre os pedaços da glibc por
`/proc/self/mem`: cada página fica com dono, só com dado sem dono (pelo tipo escrito no próprio pedaço) ou vazia. Só vale com
`PYTHONMALLOC=malloc`. Os filhos de um objeto vêm do `gc.get_referents`, não do `__dict__`: no Python 3.13+ pedir o
`__dict__` cria um dicionário para cada objeto. O que ocupa memória (`pagemap`) se lê ANTES de percorrer: a leitura toca página
que já voltou, e o Linux passa a mostrá-la como presente sem ocupar nada (a 1ª medida do servidor deu 4.808 MB "vazios" num
processo de 2.960). Prova: `tests/test_medida_ampla_27_12.py` (os dois últimos só rodam no Linux).
**A página vazia que não volta** (28/12/2026) era quase toda memória solta depois da última devolução. A medida deu 498 MB às
07:36 e 1.866 às 12:59: a devolução tinha sido minutos antes, e no meio vinham o relatório e a conta de todas as variáveis,
com os outros laços soltando memória o tempo todo. Agora ela devolve logo antes de ler as páginas e outra vez no fim:
`vazias_mb` é, no máximo, o que não volta: `vazias_topo_mb`, dentro dele, é o fim livre de cada arena, que o `malloc_trim` não
leva, e a página que outro laço ocupou de novo durante a leitura também cai ali. O que se soltou no meio sai em
`solto_antes_mb` e `solto_lendo_mb`, e o `total_mb` é o do mesmo instante. Os três mudaram de sentido: não compare com as
medidas de antes. Vazias de centenas com o topo pequeno, em duas medidas seguidas, dizem que há outra causa.
**O worker devolve a cada 2 min** (`_devolve_loop`; `GRIDCO_DEVOLVE_S=0` desliga), e não de 10 em 10: de uma vez à outra eram
de 1,5 a 2,2 GB já soltos, que a máquina inteira segurava. O `malloc_trim` tranca a arena enquanto percorre os pedaços livres,
e quem pedir memória a ela espera com o GIL na mão: por isso a espera entre duas é de pelo menos 100 vezes a última (no máximo
1% do tempo) e cada uma anota quanto tirou e quanto demorou (`devolucoes`, no histórico do relatório; a última em
`devolveu_s`). As devoluções e a última medida, sem os tipos, saem também em `/api/sala/largada`, chave `memoria`. A linha "A
última devolução tirou" do Raio-X cai por isso: é só o que se soltou em 2 min. O web, que atende gente, segue de 10 em 10 até
se ver essa duração no servidor. Prova: `tests/test_paginas_vazias_28_12.py` (a arena da glibc escrita numa memória de teste);
o ganho e a duração só o servidor diz.
**O registro das falhas de strings não se abre inteiro** (`dias_em_bloco.py`, 27/12/2026). `falhas_strings.json` crescia
~235 MB de memória por mês e a conta das falhas e os backfills o seguravam até o fim. `_falhas_persistir_mortas` devolve um
`DiasEmBloco`: lê-se como o dicionário, um dia aberto por vez, e a gravação copia o texto dos dias que não mudaram (arquivo
idêntico; de 6,1 para 0,3 s no PC). No `falhas_job.montar`, não junte os dias todos numa lista nem ordene os `items()`: abre
tudo de novo. Novembro remontado nas duas formas: pacote idêntico, pico 347 MB menor e ~25 s a mais por montagem (no PC).
Prova: `tests/test_falhas_dias_em_bloco_27_12.py` e `tests/ferramentas/remonta_pacote.py`.

**O web também se mede (21/10/2026).** Raio-X do Nexus às 14:55 de 21/10: o processo WEB (este `app.py` no waitress)
foi de 0,8 GB às 14:36 para 3,1 GB e 0,7 GB no swap, 11 a 30 min depois do deploy das 14:25, com a máquina em 0,2 GB
livres e o disco ocupado 71% do tempo; o relatório e a devolução de memória só rodavam no worker. No modo web, o
`__main__` limita o malloc a 2 arenas (`_limita_arenas`, como o worker) antes de subir as vigias e o `_memoria_web_loop`,
que a cada 10 min devolve a memória livre (`_devolve_memoria`) e grava o mesmo relatório em
`/dev/shm/gridco_plataforma_web.json` (`RELATORIO_MEMORIA_ARQ_WEB`); o Raio-X do Nexus mostra "Dentro do web da
plataforma". O web não roda o faxineiro inteiro, só as podas dos dois caches da API PV (abaixo) e, desde 02/12/2026, o
prazo e o teto dos outros caches (o parágrafo seguinte). Teste: `tests/test_web_relatorio_memoria.py`.

**O web com o malloc da glibc e o faxineiro sem os trackers (02/12/2026).** Raio-X do Nexus em 02/12/2026, ~21 h depois
do último reinício: o web com 4,3 GB e 1,0 GB no swap e o worker com 5,0 GB e 0,4 GB; a máquina de 14,9 GB trocava com
o disco (30% do tempo esperando), o banco, na mesma máquina, ficou lento, e o Nexus inteiro esperava por ele (30 pedidos
presos em 24 h). O relatório de dentro do web só explicava ~550 MB (os eventos dos trackers 243 MB; a curva da SunOp,
208 MB em 1.767 entradas, contra o teto de 300 no worker). Duas coisas que o worker tinha e o web não:
- **o malloc da glibc** (`_alocador_do_sistema_web`, no começo do `app.py`, só quando ele é o programa e antes do
  import pesado): no Linux o web se reinicia pelo exec com `PYTHONMALLOC=malloc`, como o worker desde 02/11. A volta é
  a mesma, `GRIDCO_PYMALLOC=1` no ambiente do serviço;
- **o prazo e o teto do faxineiro** (`_poda_por_prazo_e_teto`, a parte do `_janitor_passada` que o worker já fazia),
  a cada 10 min no `_memoria_web_loop`, sobre `_JANITOR_REG_WEB`: a mesma lista do worker, inclusive os caches de trackers desde 09/12/2026 (de 02/12 a
  09/12 eles ficavam de fora pelo "não mexa nos trackers agora" de 20/10, e cada usina e dia aberto na Sala ficava no
  web até o reinício: 2,3 GB às 14:08 e 3,6 GB às 15:03 de 09/12). O que sai volta igual quando pedido de novo,
  ao custo de uma leitura da fonte. Na mesma data entraram na lista três caches da SunOp que só cresciam, um dia por entrada
  para sempre: os eventos de tracker (`_sunop_ev_gridco`, o dict de `_sunop_ev_cache["gridco"]`), as ocorrências de
  string (`_sunop_str_ev_cache`, que ainda viajava inteiro no snapshot) e a mediana das strings (`_sunop_str_med_cache`),
  com 48 h. A rota `/api/axis/usinas` (a aba "Axis SunOp", que não existe mais) saiu; as outras rotas `/api/axis/*` ficam:
  estão presas a testes e à lista de leitura do Nexus e não ocupam memória (a instância "axis" da SunOp não tem
  credencial; a Axis de verdade vem pelo scadaGridco).
O efeito se mede no Raio-X do Nexus ("Quem ocupa a memória da máquina" e "Dentro do web da plataforma"), em horas de
uso. Teste: `tests/test_web_memoria_02_12.py`.

**Os caches da API PV com prazo e teto também no web (22/10/2026).** O relatório do web, às 08:51 de 22/10, mostrou dois
caches da API PV parados desde antes das 07:59, com a máquina em 0,5 GB livres e 3,6 GB no swap: o dia de trackers
(`_pv_trk_dia_cache`, 545 MB em 19 dias de usina abertos no gráfico de trackers) e o dia de strings
(`_spv_hist_recs`, 493 MB em 3 dias; o "~6 MB cada" do código era a usina de 4 inversores, e a de 20 tem ~28,8 mil
registros no dia, ~165 MB). Levi: "resolva esses da API PV que estão atrapalhando". Agora:
- o dia de strings sai quando ninguém o relê há `SPV_HIST_OCIOSO_S` (20 min: o drill e o CSV do mesmo dia vêm em
  minutos), e a soma dos registros tem teto (`SPV_HIST_TETO_REGISTROS`; sai o lido há mais tempo, e o que acabou de
  entrar fica, mesmo sozinho acima dele), além dos 3 dias de antes (`_spv_hist_poda`, na hora de guardar, a cada 10 min no
  web e no faxineiro do worker);
- a poda do dia de trackers (o passado parado há 2 h e o teto de 1,5 milhão de pontos, ver "Teto de memória do worker")
  vale também no web, na hora de guardar e a cada 10 min. Ficava só no worker porque a aba Perdas lia esse cache no web
  sem buscar; a aba saiu em 12/10, e o único leitor que não busca um dia passado é a rota de depuração da régua.
O que sai é dia FECHADO: pedido de novo, volta igual, ao custo de uma busca na API PV (no dia de strings, 1 consulta da
cota histórica da conta). Os combiners da API PV (`_pv_comb_cache`, 159 MB no worker) ficam como estão: é o dia de hoje
de cada usina, trocado a cada leitura, não acumula. Teste: `tests/test_api_pv_caches_no_web.py`.

## Telas substituídas: a Sala de controle e a Análise das usinas (02/12/2026)

Decisão do Levi (02-03/12/2026): o Tempo real (a Entrada e o Monitoramento, com as abas Strings e Trackers), o Painel
NOC, o Diagnóstico de usina, a Disponibilidade e o Gêmeo digital saíram; a **Sala de controle** (`/painel/sala-de-controle`)
e a **Análise das usinas** (`/painel/analise-das-usinas`) ficaram no lugar, com as MESMAS APIs. No mapa da porta são 13
telas desde 16/12/2026, com a Análise de inversores (assinatura `47413fefea0b3c63`).
- **O endereço antigo redireciona (302, não 404)**, para os favoritos e os links das telas que ficaram:
  `/`, `/tempo-real`, `/tempo-real/<fonte>`, `/monitor`, `/monitoramento`, `/v2` e `/teste` levam à Sala; `/painel`,
  `/painel/usina/<id>` e `/gerencial/disponibilidade` levam à Análise. A lista mora em `porta_nexus.ENDERECOS_ANTIGOS`
  (o app liga cada regra à `_tela_substituida`, com o `_prefixo()`; a consulta não vai junto). Sem login: só redireciona
  a caminho fixo, e a tela nova é que pede o login com o next dela (o "Entrar pelo Nexus" acha a tela no mapa). O `/`
  com a fase 3 ligada vai ao Nexus antes, como sempre.
- **Fica:** o `/painel/falhas` (Strings e trackers no desenho da Sala, que a Sala embute com `?embed=1`; fora do menu do
  Nexus), o `/ronda/monitor` (o mural da ronda do App de Campo), o proxy `/gemeo/*` (outro processo) e as APIs, inclusive
  a `/api/gerencial/disponibilidade` (a Análise e o Gerencial leem).
- **O que só elas liam saiu junto:** o sino (`notif.js`, `_notif_ciclo`, `/api/notificacoes` e o aviso de inversor do
  padrão no sino, `_inv_padrao_notificar`; o padrão por inversor FICA, o status de crítico do macro e da Sala depende
  dele), o "todos os trackers parados desde" (`_trk_parada_*`, `/api/pv/trackers/parada`), a qualidade de dado da 2C
  (`_qualidade_*`, `/api/qualidade`; o módulo `qualidade.py` fica) e a geração pivô da aba Geração do Monitoramento
  (`_pg_gerpivo_get`, `/api/<fonte>/geracao-pivo` e os Excel dela, o `/api/<fonte>/etm-pivo/export`).
- **Os arquivos:** saíram os templates do Painel NOC (`painel_portfolio.html`), do Diagnóstico (`painel_usina.html` e
  `painel_usina_v2.html`) e da Disponibilidade (`disponibilidade.html`), com os testes que só liam essas telas, e o
  `_serve_redesign`/`_serve_html_cru`. A Entrada e o Monitoramento (`docs/redesign/Entrada.html` e
  `Monitoramento (novo design).html`) ficaram no `docs/`, sem servir: uns 60 testes leem regras deles, várias copiadas
  pela Sala ("a regra de lá"). As seções deste documento que falam do Monitoramento descrevem esse código de referência;
  separar o que é regra viva da Sala do que morreu com a tela é um corte próprio.
- Prova: `tests/test_telas_substituidas.py` (cada endereço, o prefixo, o que fica e não redireciona).

## Ponte do Nexus: chave só de leitura e sub-caminho (04/10/2026)

O Nexus (`Grid-Co-CODE/nexus`, torre Performance → Tempo real) mostra a Entrada e o Monitoramento desta plataforma por
uma ponte, só leitura (Levi: "tudo da plataforma, só leitura", "em paralelo por enquanto"; a meta é a plataforma morar
100% no Nexus). A ponte manda `X-Nexus-Leitura` (= `NEXUS_LEITURA_TOKEN`, no `.env`/tokens.txt, nunca no git) e
`X-Forwarded-Prefix: /t/performance/plataforma`. Com a chave, o `_auth_gate` deixa passar só o que
`leitura_nexus.permitido` aceita (páginas do tempo real, leituras das fontes e 3 POSTs de consulta); gravação é 403,
mesmo com a plataforma aberta. Toda resposta que o portão deixou passar pela chave leva `X-Nexus-Leitura-Ok: 1`
(`_nexus_confirma_a_chave`; nunca em 401/403 nem em pedido sem a chave): a ponte do Nexus só mostra resposta que o traga,
porque uma plataforma sem `NEXUS_LEITURA_TOKEN` ignora a chave e responderia a tudo, inclusive gravação. **Rota nova numa
página do tempo real precisa entrar na lista** —
`test_a_lista_cobre_as_rotas_das_paginas` quebra se não entrar. O modo sub-caminho passou a pôr o prefixo nos
atributos `src`/`href`/`action` do HTML, nos links criados depois da carga e no `window.open`; a Entrada lê o nível
pelo caminho sem o prefixo (`_partesDoCaminho`). Sem chave e sem prefixo, nada muda.

**A chave também recusa os parâmetros que disparam trabalho** (`PARAMETROS_QUE_DISPARAM`: `force`, `forcar`, `run`, `backfill`) e o `/api/perdas/fechamento`, mesmo em GET; `/static` passa (já é público).

**Pedido do Nexus não fala com a API PV (05/10/2026**, Levi: "por hora não puxa nada da API da thopen, estou tentando
economizar requests e tenho medo que duplique as chamadas"). A API PV (`*.pvoperation.com*`) atende Thopen, SEMP, Alves
Lima e 2C-API. Pelo Nexus vale só o que a plataforma já tem. Três travas, todas em `leitura_nexus.py`:
- `NEGADOS_API_PV`: o drill que abre a usina na API PV na hora é 403 pela chave (rodaria, falharia e poderia guardar a
  falha no cache de todo mundo). Lista espelhada na ponte do Nexus (`nexus/performance/ponte.py`).
- `instalar_trava_api_pv` (chamada logo depois do `_http()`): em pedido do Nexus o `requests` recusa o host da API PV
  com `PVForaDoAr` (não conta no disjuntor), e a marca segue para a thread e para a TAREFA de pool que o pedido abrir —
  o operário do pool é de todo mundo, por isso a marca vai no `submit`, não na thread.
- O pedido do Nexus não monta cache: `_swr` serve o que tem (ou `aquecendo`), a Entrada não dispara o build e a tabela
  do Banco (`_pg_get_snapshot`) não é consultada com o cache frio — era a consulta de até 83 s no banco da Thopen, achada
  pelo mesmo teste na suíte inteira. Montar com a API PV travada guardaria para todo mundo um cache sem ela.
Medido com a rede cortada antes da trava: 10 rotas da chave chamavam a API PV (no pedido, nos operários do pool da SEMP e
da 2C e no build da Entrada); depois, nenhuma. `tests/test_nexus_sem_api_pv.py` chama TODA rota GET que a chave alcança
com a rede cortada e falha se alguma falar com a API PV; rota nova que vá à API PV na hora entra em `NEGADOS_API_PV`.

**O que o calço do sub-caminho NÃO cobre:** atribuição direta de `.src`/`location.href` com caminho absoluto no JavaScript (use `window.__pfx(...)`, como a Entrada faz com a moldura do Monitoramento), `url()` em CSS, `srcset`, `<meta refresh>`, e "Abrir em nova guia"/copiar link de `<a>` criado depois da carga (o clique e o clique do meio são corrigidos na hora).

Testes: `tests/test_leitura_nexus.py`, `tests/test_prefixo_subcaminho.py`.

A ponte FICA no código até a Operação em tempo real (visão "Pelo banco") entrar no Nexus; no menu do Nexus quem abre o
Tempo real passa a ser a moldura da porta única (seção abaixo). A chave `X-Nexus-Leitura` sai na fase 3; a lista dela
(`permitido`) não mudou com o gestor, que tem a sua (`permitido_gestor`).

## Porta única com o Nexus: passe, perfis e modo Nexus (09/10/2026)

**A rolagem das páginas que abrem nas abas das Chaves das fontes do Nexus** (/tokens e /admin/tempo-real) é a
do Nexus desde 28/11/2026 (Levi: "Em chave das fontes o scroll não está no formato nexus"): fina, #243154 sobre
transparente, como a da Sala de controle. Página nova que abre numa moldura do Nexus leva a mesma regra no `<style>`.

Levi, 09/10/2026: "a partir de segunda quero o Nexus como link principal; o Nexus será o centro de tudo, precisamos trazer
o tempo real de performance painel para o Nexus". Desenho aprovado: "uma porta, dois motores"
(`docs/superpowers/specs/2026-10-09-performance-no-nexus-design.md`, no repositório do Nexus). O Nexus é a porta (menu,
login, endereço); a plataforma continua o motor e desenha as próprias telas DENTRO de uma moldura (iframe) do Nexus, na
mesma origem (`app.gridco.com.br/nexus` e a raiz). Código: `porta_nexus.py` (puro: mapa, passe, perfis), o bloco "Porta
única" no `_auth_gate` e logo abaixo dele no `app.py`, `leitura_nexus.permitido_gestor`.

**Inerte sem as variáveis** (a plataforma sobe por push na main; nada pode mudar antes de a T.I. pôr as chaves). Sem
`NEXUS_SSO_CHAVE`: `/painel/nexus/*` é 404 e nenhuma resposta muda (nem modo Nexus, nem CSP, nem perfis).

| Variável (`.env`/`tokens.txt`) | Para quê |
|---|---|
| `NEXUS_SSO_CHAVE` | chave do passe, a MESMA do `.env` do Nexus; 32+ caracteres aleatórios (`secrets.token_urlsafe(32)`); menor = desligada, com aviso no log |
| `PLATAFORMA_ANALISTAS` | e-mails (vírgula) ou `*`: entram como analista (tudo o que a senha faz). Decisão do Levi: começa com `*` |
| `PLATAFORMA_GESTORES` | e-mails ou `*`: gestor, só leitura. O e-mail escrito vence o `*`; escrito nas duas (ou `*` nas duas), vale gestor |
| `NEXUS_PORTA_PRINCIPAL` | **fase 3, desligada vazia**: com `/nexus/` (ou `http://127.0.0.1:5070/` no PC), o `/` leva ao Nexus (logado ou não; nunca dentro de moldura) e o login oferece "Entrar pelo Nexus", com a senha virando reserva. O botão leva à tela do `next` (`<valor sem a barra final>/t/<torre>/<tela>?p=<next>`, `_entrar_pelo_nexus_href`) quando ela é do mapa, e ao Início quando não é (auditoria B6, mais abaixo). Na fase 4 (o Caddy manda o `/` ao Nexus, que mora na raiz) use o endereço completo `https://app.gridco.com.br/`: o `/` sozinho mandaria o `/` ao próprio `/`, em laço, para quem chegasse direto ao waitress |

**O passe (contrato com o Nexus).** A página da tela no Nexus faz um POST (formulário escondido, `target` = a moldura;
sem JavaScript, um botão "Abrir") para `/painel/nexus/entrar` com o campo `passe` = `base64url(json) + "." +
base64url(HMAC-SHA256(json))`, sem `=` (aceito com ou sem). A assinatura é sobre os BYTES do JSON do primeiro segmento.
JSON: `{"v": 1, "email", "nome", "admin": true|false (NEXUS_ADMINS), "destino": "/tela?query", "vence": epoch em s (no
máximo 60 s à frente; mais que 65 s é recusado), "numero": 16 a 128 de [A-Za-z0-9_-]}`. A plataforma confere formato,
assinatura (`compare_digest`), versão, vencimento (número finito: o JSON sem `NaN`/`Infinity`, que deixavam o passe sem
vencer), e-mail, destino (só tela do mapa, caminho local; nada de redirecionamento aberto; nenhum segmento que,
decodificado, seja `.`/`..` ou traga barra: `/gemeo/%2e%2e/tokens` o navegador resolve como `/tokens`) e, por último, o número (uso único; guarda os dos últimos 2 min, em memória: o web é um processo só). Passou:
`session.clear()` e abre a sessão DELA (`auth`, `auth_kind="nexus"`, `user`=e-mail, `nome`, `perfil`, `admin_nexus`,
`nexus_ate` = agora + 12 h, `nexus_chave` = HMAC da chave), não permanente (o cookie some ao fechar o navegador) e 303 para
o destino. Recusa: página "Abra de novo pelo Nexus" com o motivo, 403, sessão nenhuma. Fora das listas: "Sem acesso à
Performance", 403. Nos dois casos a sessão de PASSE que já estivesse aberta no navegador cai junto (a da senha fica):
na cópia de 10/10, depois de um gestor, um login fora das listas via "Sem acesso" e seguia com a sessão do gestor. O passe
e o Sair só valem da MESMA origem (`_de_outra_origem`: `Sec-Fetch-Site` só `same-origin`/`none`; sem ele, `Origin` deste
endereço; `null` não): `same-site` também é recusado, porque no servidor qualquer subdomínio de gridco.com.br é
`same-site` e uma página ali entregaria o passe do atacante (login trocado) ou forçaria o Sair. POST, nunca na URL:
o passe leva o e-mail. O Sair do Nexus faz POST (`target=_top`) em `/painel/nexus/sair` com `volta` = o caminho para onde
seguir (só caminho deste endereço); encerra só a sessão do passe (a da senha fica).

**A cada pedido da sessão do passe** (`_portao_da_sessao_do_passe`): vencida (12 h) ou chave trocada/retirada → sessão
apagada, segue como quem não entrou (spec 8: trocar a chave derruba o passe, não a senha); perfil refeito pelas listas
de hoje; gravação (método fora de GET/HEAD/OPTIONS) só da mesma origem (403 "pedido de outro site": antes, um
`<form enctype=text/plain>` de qualquer site gravava em nome do analista); administração só com `admin_nexus`, em
qualquer perfil (`porta_nexus.ROTAS_SO_ADMIN`: `/tokens`, `/api/tokens*`, `/api/admin/*` (as bases do espelho e os
caminhos do servidor) e, desde 19/12/2026, `/api/painel/falhas/insumos`, `/sombra` e `/regua` (os registros inteiros,
a prova e a volta atrás da régua das ocorrências; sem isso o gestor os alcançava pelo prefixo `/api/painel/falhas`);
as rotas do WhatsApp da ronda saíram com ele em 02/12/2026); 403 página/JSON (a senha segue como
hoje); gestor só passa no
`permitido_gestor` (403 "somente leitura (perfil gestor)") e o pedido dele leva `g.nexus_so_leitura`, que faz o
`pedido_do_nexus()` valer: a API PV fica travada (a mesma trava da ponte) e o pedido não monta cache. Quem grava pelo passe
fica no diário com o e-mail (`_quem_na_sessao`, no lugar de "senha compartilhada").

**O cookie** (`_SessaoDaPlataforma`, só com a chave): `SameSite=Lax`, e `Secure` quando o pedido chegou por https
(o waitress 3 apaga cabeçalho de proxy não confiável: com a chave, o `serve()` confia no 127.0.0.1, o Caddy, só
para o esquema, `_waitress_atras_do_caddy`; o IP e o Host seguem os de sempre). Sem a chave, o
`session=...; HttpOnly; Path=/` e o waitress de sempre. Lax não
atrapalha a moldura (mesma origem) nem o bookmarklet da Plataforma (rota pública, sem cookie). Revisão adversarial de
10/10/2026, com os testes no fim de `tests/test_porta_nexus.py`.

**Gestor** (`leitura_nexus.permitido_gestor`): as páginas de toda tela do mapa, as leituras da ponte mais `_GET_GESTOR`
(as das outras telas), `POSTS_DE_CONSULTA_GESTOR` (os 3 da ponte + `/api/fracttal/os`), sem `force/forcar/run/backfill`,
sem `/api/perdas/fechamento`, sem `NEGADOS_API_PV_GESTOR` (o lado API PV do Diagnóstico: `/api/diagnostico/pv/`,
`/api/painel/correlacao/pv/`, `/api/plant/`, `/api/spv/usina/`...). Para o gestor a tela de uma usina da Thopen abre sem o
que vem da API PV na hora: é o combinado ("sem abrir a API PV na hora"). Rota nova numa tela entra em `_GET_GESTOR`,
`POSTS_DE_CONSULTA_GESTOR` ou `GRAVACOES_GESTOR` — `test_a_lista_do_gestor_cobre_as_rotas_das_telas` lê os templates.

**Modo Nexus.** Página com sessão do passe E `Sec-Fetch-Dest: iframe` sai com `class="modo-nexus"` no `<html>` (posta pelo
servidor, `_porta_do_nexus_na_resposta`), o CSS `html.modo-nexus [data-casca]{display:none}` e um calço que avisa a
moldura `postMessage({tipo: "nexus:rota", caminho}, location.origin)` na carga e a cada `pushState`/`replaceState`/
`popstate`; `caminho` = `pathname + search`, sem o prefixo. Só a página de cima da moldura avisa (o `/monitor?embed=1`
que o Tempo real embute é moldura dentro da moldura). Cada template marca com `data-casca` o que é navegação da
plataforma (a marca, "← Início", "‹ Entrada", "Monitoramento", a barra do Monitoramento); contexto da tela ("←
Portfólio", "Relatório semanal Thopen", "Disponibilidade") fica. `test_toda_pagina_com_link_para_a_entrada_o_marca_como_casca`
quebra se um `<a href="/">` novo ficar sem a marca. `/` na moldura leva a `/tempo-real` (o menu do Nexus faz o papel da
Entrada). Na moldura SEM sessão (venceu), em vez do login por senha dentro do Nexus: "Abra de novo pelo Nexus", 401, com
a senha num link `target=_top` de reserva. Navegador sem `Sec-Fetch-Dest`: a tela com os dois menus, funcionando.

**O sino das telas antigas saiu em 02/12/2026** (o `static/notif.js`, o `_notif_ciclo` de 30 em 30 min e as rotas
`/api/notificacoes`), com o Tempo real, o Painel NOC e o Diagnóstico, as únicas telas que o liam. O aviso do Nexus é o
`/api/sala/novas` (seção da Sala de controle). A caixa `notif` do `ufv_state` ficou só com o aviso de usina nova das
Fontes do tempo real (`_cob_avisa_novas`), que ninguém mais lê na tela (a própria Fontes do tempo real mostra as novas).

**`Content-Security-Policy: frame-ancestors 'self'`** em toda resposta HTML, só com a chave (spec, fase 1: "desligados
sem a chave"); junta-se a uma CSP que já exista. Investigado em 09/10 antes de ligar: ninguém de fora emoldura a
plataforma. A Entrada embute o `/monitor` na mesma origem; o casco `/os/` do OS Creator Web embute as próprias abas na
mesma origem; a ponte do Nexus busca no servidor e não repassa este cabeçalho; o supervisório da Engenharia emoldurado no
OS Creator é de outro endereço e não é a plataforma; o Thopen (Railway) e o App de Campo não emolduram nada daqui. No PC,
porta diferente é OUTRA origem: a moldura só abre atrás da `ferramentas/porta_local.py` do Nexus (como no servidor).

**O tema do Nexus nas telas (12/10/2026**, Levi: "em Falhas de strings e trackers falta o tema claro"). A aba de Falhas
era sempre navy na moldura; agora o navy vale só com o Nexus no escuro (`html.modo-nexus:not([data-tema="claro"])`), e o
claro usa o claro do Nexus (desde o redesenho de 20/10/2026; antes, as cores da identidade do site). O tema vem do cookie `nexus_tema` (ou do localStorage `nexus.tema`) antes da 1ª
pintura, e o botão do Nexus troca a tela na hora pelo evento `storage` (chega às molduras da mesma origem). Tela nova com
navy próprio no modo Nexus segue a mesma régua. Teste: `tests/test_falhas_tema_nexus.py`. **Sem botão de tema dentro do
Nexus (13/10/2026**, Levi: "tira o botão de tema das telas da plataforma também", depois de o 2º cabeçalho sair): o Painel
NOC (`#darkBtn`, `painelDark`) e a Visão gerencial (`#tema`, `ger.tema`) marcam o botão com `data-casca` e, no modo Nexus,
seguem o tema do Nexus pela mesma régua (cookie, localStorage, `storage`; o NOC remonta o histórico, que pinta com as cores
do tema). Quem diz "no Nexus" é o `window.gcModoNexus` do calço, e não o nome da classe: fora do Nexus a página sai sem
ele (`test_porta_nexus`). Fora do Nexus, cada tela segue com o botão e a escolha dela. Teste:
`tests/test_tema_nexus_noc_gerencial.py`.

**Os responsáveis de cada usina, pela moldura (12/10/2026**, Levi: "Quero um filtro de responsável -> Visão gerencial").
O nome da pessoa só existe decifrado no Nexus (no banco o cadastro guarda as pessoas cifradas, e a plataforma não tem a
chave, de propósito). A Visão gerencial, dentro da moldura, pede `postMessage({tipo: "nexus:pede-responsaveis"},
location.origin)` à janela de cima e recebe `{tipo: "nexus:responsaveis", mapa}` — {chave do nome da usina: {"om":
responsável O&M, "gestor": gestor de contrato}}, `null` sem o cadastro —; aceita só da `window.parent` e da mesma origem.
A chave do nome (`_chaveUsina`) é a MESMA do `chave` do Nexus (`nexus/performance/responsaveis.py`: sem acento,
minúsculo, pontuação vira espaço, romano vira número): mudou num lado, muda no outro no mesmo trabalho. O seletor
"Responsável" (O&M e gestor, com quantas usinas cada um tem) só aparece com o mapa, e recorta junto com o Cliente
(`deriva`, que refaz o portfólio no recorte). Medido em 12/10 contra o Gerencial do PC: 140 de 161 usinas casam; as 21
sem ligação no de-para publicado ficam fora quando um responsável é escolhido (o título do seletor diz quantas). Fora do
Nexus o seletor não aparece. Teste: `tests/test_gerencial_filtro_responsavel.py`.

**A unidade em título de caixa-alta fica como se escreve (16/11/2026**, Fillipe: "Ajustar para kWh/m2", sobre o "RECURSO
SOLAR · POA (KWH/M²)" do Gerencial). O título e o cabeçalho de tabela são `text-transform:uppercase`, que também subia a
unidade: kWh/m² virava KWH/M² e MWh virava MWH. No `gerencial.html`, a unidade vai num `<span class="un">` (`.un{text-
transform:none}`): o título do recurso solar e as colunas Gerada e Meta P50 da tabela de usinas. Unidade nova num título
em caixa-alta entra do mesmo jeito.

**A Visão gerencial no celular (25/12/2026**, Levi, vendo o Nexus no telefone: "deixar mais responsivo"). A tabela "Por
cliente" não tinha a caixa que rola (`.tblwrap`) e empurrava a página (413 px num telefone de 375), e das tabelas de usinas
só se via a primeira coluna. Até 820 px (onde o Nexus troca de desenho) a linha da usina vira um bloco, com o rótulo de
cada número no `data-rot` da célula: coluna nova nas tabelas `.tusi` leva o dela. O estilo dos filtros e da cascata saiu do
`style=""` para a folha (`.filtros`, `.casc-l`), senão o `@media` não o alcança. No computador nada muda. Teste:
`tests/test_gerencial_no_celular_25_12.py`.

**O mapa** (`porta_nexus.MAPA`, spec 5.6) é a CÓPIA do mapa do Nexus (o dono): 13 telas, ids do Nexus (Performance
`sala-de-controle`, `analise-das-usinas`, `analise-de-inversores` (16/12/2026), `gerencial`, `monitor-ronda` = "Rondas de Trackers", `comentarios`
(03/11/2026, `/painel/comentarios`); Relatórios `relatorio`, `relatorio-semanal` e `potencia-ativa`; COS
`acompanhamento`; Base `chaves-fontes`, `fontes-tempo-real` e `de-para-equipamentos`, só admin). Em 02/12/2026 saíram
`tempo-real`, `noc`, `diagnostico`, `strings-trackers`, `disponibilidade` e `gemeo` (decisão do Levi: a Sala de controle
e a Análise das usinas os substituíram, com as mesmas APIs); os endereços antigos ficam no `FORA_DO_MAPA` e redirecionam
(seção "Telas substituídas", abaixo). Os relatórios foram para a torre Relatórios em
13/10/2026 (Levi: "vai para a central de emissão no Nexus > Relatórios [...] Sai da parte de Performance!"): no Nexus
eles abrem pela Central de emissão, filtrados pelo setor; aqui só muda a torre (o `/t/<torre>/<tela>` do "Entrar pelo
Nexus"). Os dois lados conferem o mesmo texto canônico (`texto_canonico_do_mapa`, uma linha `torre|tela|caminho|tambem|admin`
por tela) pela assinatura `47413fefea0b3c63` (desde 16/12/2026, com a Análise de inversores; `a367b456b4b85a40` de 02/12, sem as telas substituídas) (`test_o_mapa_e_a_copia_do_nexus`): mudou lá, muda aqui. Em 11/10/2026 o Histórico da plataforma
(`/historico-plataforma`, `historico_pv.html`) foi APAGADO, rota e template (Levi: "Pode matar a seção histórico da
plataforma!"); as APIs que ele lia (`/api/pv/trackers` e o gráfico por tracker) ficam, servem a outras telas. Rota de página nova entra no `MAPA` ou no
`FORA_DO_MAPA` com o porquê (`test_toda_rota_de_pagina_tem_lugar_no_mapa`).

**Provado de ponta a ponta no PC (10/10/2026)**, esta cópia de prova com a chave e a cópia do Nexus da branch da porta
única, atrás de um proxy que imita o Caddy nos dois modos (prefixo `/nexus` cortado, o servidor de hoje, também com a
camada de reescrita da T.I. junto; e raiz, a fase 4), Chrome sem janela a 1440 px:
- as 13 telas abrem na moldura com `modo-nexus` e nenhum `data-casca` visível; o número da moldura é o MESMO da tela
  direta no mesmo minuto (Tempo real, Painel NOC, Strings e trackers, Gerencial, Disponibilidade, Monitor da ronda,
  Acompanhamento COS, de 47 a 4.310 números por tela); o `?p=` acompanha o clique dentro da tela (Tempo real -> fonte,
  "investigar" do Painel NOC -> Diagnóstico, "Visão Gerencial" da Disponibilidade -> Gerencial) e o F5 volta ao lugar;
- a sessão `session` desta plataforma e a `nexus_sessao` do Nexus vivem juntas (entrar numa não derruba a outra);
- analista grava (um comentário na `ufv_state.json` da cópia, apagado em seguida; a da pasta principal não mudou); o
  gestor lê as 11 telas e leva 403 ao gravar, no `?force=1`, no `/tokens` e no lado API PV (o gráfico do Histórico da
  plataforma fica vazio para ele: é o combinado); fora das listas, "Sem acesso" e a sessão de passe cai;
- os passes repetido, adulterado (admin, destino ou assinatura), vencido (62 s), com destino fora do mapa, na URL (405) e
  de outro site são recusados, com o motivo, e nenhuma sessão abre; o Sair do Nexus apaga a sessão do passe;
- moldura sem sessão (a de 12 h venceu): "Abra de novo pelo Nexus", 401, e o item do menu reabre com passe novo; outra
  origem (`localhost` emoldurando `127.0.0.1`) é bloqueada pelo `frame-ancestors`, a mesma origem abre;
- sem a chave: `/painel/nexus/*` = 404, nenhuma CSP, nenhum modo Nexus, e o Tempo real do Nexus segue pela ponte;
- fase 3 ligada: o `/` leva ao `/nexus/` (logado ou não), o login oferece "Entrar pelo Nexus" e, na moldura, o `/` vira o
  `/tempo-real`. No Git Bash o valor `/nexus/` vira caminho do Windows (use `MSYS_NO_PATHCONV=1`): a fase 3 fica
  desligada, com o aviso no log;
- abrir pela moldura custa ~100 ms a mais que direto (a página do Nexus, o POST do passe e o 303). O gêmeo deu 503 (não
  está de pé no PC). A `porta_local.py` do Nexus guardava cookies entre clientes até 10/10/2026 (corrigido lá).

**Revisão adversarial, provada de novo no PC (10/10/2026, de madrugada)**, as mesmas cópias e o mesmo proxy, modos
prefixo e raiz:
- o passe e o Sair só da mesma origem: `same-site`, `Origin` de outro host, `Origin: null` e `cross-site` dão 403 sem
  abrir sessão; `same-origin` e `Origin` deste endereço abrem; passe com `"vence": NaN` e com destino
  `/gemeo/%2e%2e/tokens` dão 403;
- com sessão de analista, o POST `text/plain` de outro site (e o `same-site`, e o `Origin` de fora sem
  `Sec-Fetch-Site`) leva 403 "pedido de outro site" e nada é gravado; o da mesma origem grava (na cópia; a pasta
  principal não mudou);
- analista sem admin leva 403 em `/api/admin/bases` e no POST `/api/admin/base/...`; o admin lê;
- o cookie sai `SameSite=Lax`; atrás de https sai `Secure` também, mas só depois de o `serve()` confiar no Caddy para o
  esquema (`_waitress_atras_do_caddy`): a primeira rodada mostrou que o waitress 3 apagava o `X-Forwarded-Proto`;
- a página do Entrar do Nexus encerra a sessão do passe (`/api/state` 200 -> 401); as 13 telas, o analista que grava,
  o gestor e o Sair seguem como na prova da véspera; sem a chave, 404 em `/painel/nexus/*`, nenhuma CSP e o cookie da
  senha sem `SameSite`, como hoje.

**Antes de alguém depender no servidor:** sondar `POST /painel/nexus/entrar` — tem de responder `Server: waitress` com
`Via: 1.1 Caddy` (404 sem a chave), nunca 502 vazio do Caddy.

**A sessão venceu no meio da tela: número que não veio não vira zero (10/10/2026, auditoria A5).** A sessão do passe
vale 12 h fixas; depois todo `/api/` dá 401 `{"error": "não autenticado"}`, e as telas que releem sozinhas desenhavam o
erro como dado: o Painel NOC (`/api/macro` a cada 60 s) mostrava "Energia perdida 0,0 MWh" numa tela de NOC (provado no
código de antes: 10,0 → 0,0 MWh). Regra, que vale para TODA tela, com e sem a chave (a sessão da senha também vence, em 30
dias): **só resposta 2xx vira número; a leitura que falha não troca nada, fica o último valor com a hora dele, e a faixa
diz por quê.** Peças:
- `aviso_de_sessao.js` (`gcSessaoDaPlataforma`), injetado INLINE logo depois do `<head>` de toda página da plataforma
  (`_aviso_de_sessao_na_resposta`; não no `/login` nem no que é de outro serviço pelo proxy: `/gemeo/`, `/os/`). Não vai
  por `/static/`: com o Nexus na raiz o Caddy manda `/static/*` ao Nexus, menos fonts, logos e notif.js. Embrulha o
  `fetch`: 401 de uma rota `/api/` deste endereço = sessão vencida. Na moldura (o calço do modo Nexus marca
  `window.gcModoNexus`; só a página logo abaixo do topo) mostra "Sessão vencida: abrindo de novo pelo Nexus" e manda
  `postMessage({tipo: 'nexus:sessao-vencida', caminho}, location.origin)` (o caminho sem o prefixo, como o `nexus:rota`),
  no máximo 1 vez a cada 60 s; aos 15 s sem reabrir, acrescenta "clique de novo no item do menu". **Contrato com o
  Nexus**: a moldura, ao receber, pede um passe novo e reabre o mesmo `?p=`, também no máximo 1 vez a cada 60 s, e
  renova sozinha antes das 12 h. Fora do Nexus: "Sessão vencida: entre de novo", com o link do login que volta à tela. O
  `/monitor?embed=1` que o Tempo real embute passa o aviso para a página de cima (quem a moldura conhece) e só se lembra
  dele. `falhou(motivo, quando[, fim])`/`voltou()`: a faixa "Não atualizou (...): os números na tela são de ..." para
  rede/500; `fim` troca o resto da frase na tela que lê uma vez e não tem número velho nem tenta de novo (o Diagnóstico);
- cada tela guarda o último valor: Painel NOC (`_lerOk`; o "carregando" do web recém-subido também não vira 0 usinas;
  sem nenhuma leitura, "—", nunca 0,0 MWh), Tempo real/Entrada (o 401 virava "Fonte desconhecida" no nível 3 e martelava a
  cada 8 s; agora 60 s), Monitoramento (`fetchJSON` dá erro no 401 sempre e, com `exigeOk`, em qualquer não-2xx; sem
  `rows` a tela desenhava os EXEMPLOS do protótipo — 76 usinas, 505 strings — e os cards de exemplo somem com erro na
  tela), Disponibilidade ("Calculando a primeira varredura…"), Monitor da ronda ("DESLIGADA", "FORA DO AR"), Strings e
  trackers e Gerencial (mês apagado; o seletor volta ao mês da tela), Chaves das fontes ("Precisam de você: 0" em verde),
  Acompanhamento COS ("Montando o índice"). O mês com `erro` também não é mês: o `/api/gerencial` com a leitura do PG
  falhando (mês passado, ou o corrente sem snapshot: web que subiu sem ele, plataforma local depois do TTL de 300 s)
  responde **503** `{"erro", "usinas": []}`, nunca 200; com 200 o Painel NOC trocava o mês bom pelo vazio ("Energia
  perdida 0,0 MWh", "0 MWp", "Mês/PG <agora>" como se fosse fresco; revisão adversarial de 10/10/2026, provado com o PG
  simulado fora), e o seletor de usinas do Nexus não dizia que o Gerencial faltou. O Painel NOC (`boot`) e o Gerencial
  (`load`) também recusam corpo com `erro`, venha com o status que vier. Conferidas e já certas:
  Criador de relatório e Relatório semanal (conferem `d.ok`, não releem sozinhos). O Diagnóstico NÃO estava certo (a
  carga do `boot()` desenhava o corpo do erro): ver "Diagnóstico de usina com a fonte fora", logo abaixo.

**Diagnóstico de usina com a fonte fora: não é usina parada (10/10/2026, prova da porta única).** Com a API PV em 504, o
`/painel/usina/<id>` mostrava "Inversores 0 · 0 sem produção", "Strings 0 / 0 ativas", "Hoje 0 kWh · PR mediana 0%" e
"A fonte não devolveu inversores para esta usina": a tela de uma usina parada. Duas causas, as duas corrigidas: a tela
lia `fetch(...).then(r => r.json())` e desenhava o corpo do erro como dado; e várias rotas engoliam a falha da fonte e
respondiam 200 com vazio. Regra: **cada leitura falha por conta própria; a que não veio mostra "—" e o selo "Fonte X não
respondeu (HTTP 504) às HH:MM: sem leitura — não é ...", e o zero DE VERDADE (a fonte respondeu, e é zero: de madrugada,
usina sem tracker, sem OS) continua 0.** A diferença vem do backend:
- rotas que agora dizem que falharam (o corpo segue no formato de sempre, mais `erro`, `fonte` e `fonte_ok: false`, porque a
  tela antiga `?antigo=1` e o Painel NOC leem o JSON sem olhar o status): `/api/plant/<id>` 504 também com o dict de erro
  da API PV (o 429 da cota virava a usina montada pelo cadastro, TODOS os inversores desligados); `/api/diagnostico/pv/<id>`
  504 (era "Sem anomalias — usina dentro do esperado"); `/api/pv/trackers/<id>` (e a 2C pela API PV) 502 e fora do cache
  (era 0 trackers por 5 min); `/api/pv/trackers/<id>/chart` 502 quando a API PV e a reserva não responderam (intervalo com
  dia faltando: 200 com `parcial`); `/api/pg/trackers/<id>` e o `/chart` 503 com o PG fora (a falha fica só
  `_PG_TRK_FALHA_S` = 30 s no cache); `/api/pg/plant/<id>` 503 com o snapshot frio (o pedido do Nexus só lê o que existe);
  `/api/spv/usina/<id>` 502 com o dict de erro (era "Sem dados de inversores"); `/api/solaredge/plant/<id>` 502 quando a
  lista de dispositivos não veio; `/api/fracttal/os` 502 (a 1ª falha encerra a busca, o que chegou antes vai `parcial`; o
  `_frac_wos_raw` não guarda mais a falha como "sem OS" por 10 min, nem o `_frac_ativo_exato` como "ativo não existe" por
  12 h); `/api/os-performance` 502 quando não há índice nenhum porque o Fracttal não respondeu a varredura (a página que
  falha não é mais "fim da lista": o índice anterior fica, nada é gravado, e por `FRAC_OSPERF_FALHA_S` = 60 s não se varre
  de novo); `/api/cascata` segue 200, com `fracttal_ok`/`fracttal_erro` (queda de energia e equipamento) e `trk_ok`/`trk_erro`
  (livro de paradas).
- a régua de "falhou" das funções muito dubladas nos testes NÃO ganha parâmetro novo: o `_pg_trk_plant_curvas` deixa o
  motivo na entrada do cache (`_pg_trk_curvas_erro` lê), o `_pv_trk_grafico` em `_pv_trk_graf_falha` e o `se_devices` em
  `_se_dev_falha` (quem chama confere se a falha é deste pedido, `ts >= início`). As que já tinham lista opcional
  (`falhas=` no `_frac_os_filtradas`/`_frac_wos_raw`/`_frac_ativo`) ficaram assim.
- a tela (`painel_usina_v2.html`): `_dgLer(url, {exige, ms, post})` é a régua do `_lerOk` do Painel NOC — só 2xx com dado;
  401 é da faixa de sessão; corpo com `fonte_ok: false`, ou com `erro` no lugar da lista que a leitura promete, também é
  falha. `FALHA[k]` por leitura (plant, irma, diag, trk, fracttal, osPerf, desde 11/10 eday, plantVelho, pr e invpr — ver
  o parágrafo seguinte — e, no modo histórico, hInv/hDisp/hMen/hDia/hTk);
  `_dgSelo(k, oQue)` escreve o selo; `_dgFaixa()` junta as fontes fora numa linha da faixa do `aviso_de_sessao.js`
  (`falhou(motivo, '', fim)`). Os 5 cartões, as abas Inversores, Trackers (com a releitura que falha num dia já lido: fica a
  última leitura boa DAQUELE dia, com a hora), Curvas (a falha não recua mais para ontem como se fosse "ainda sem curva"),
  Mês (motor de diagnóstico, cascata com o degrau sem leitura em "—", OS, mapa de strings, cards de tracker) e o modo
  histórico (`?hist=1`: "todos no alvo", "ainda não tem quebra por inversor" e "fora do Fracttal" saíam do corpo do 500).
  PR que não respondeu é "PR mediana —" (o `false*100` dava 0%). A planta irmã (Nova Londrina) que não respondeu tira a
  usina inteira dos cartões, com o nome dela no selo.

**A leitura que veio pela metade também não vira zero (11/10/2026, revisão adversarial do conserto acima).** Nove
caminhos em que uma PARTE da leitura falhava e a tela seguia afirmando; regra: **o que depende de uma leitura que faltou
fica sem leitura, mesmo que a rota dele tenha respondido.**
- **OS por inversor dependem da lista de inversores.** O POST do `/api/fracttal/os` leva os nomes que a fonte devolveu;
  com a fonte fora ele ia vazio, a rota respondia 200 só com as OS da usina e o cartão dizia "Fracttal · OS abertas 0" — é
  o print da prova (P_2f). Com `FALHA.plant`/`FALHA.irma` (`_osInvSemLista`) o cartão fica "—" com o selo da fonte que
  faltou, e a lista de OS diz que só tem as do nível da usina, nunca "Nenhuma OS". A irmã que respondeu entra: o
  `completarIrmas` pede as OS de novo com os inversores das duas plantas (antes os da irmã nunca iam), com `_osSeq` para a
  resposta velha não sobrescrever a nova.
- **Energia do dia do PG e da RenoGrid vem do PR do dia** (`_inv_eday_do_pr`), que não tem reserva velha. Com o PG fora e o
  snapshot ainda servido (no web o `_pg_get_snapshot` serve o velho sem limite de idade), todo `eday` vinha None e às 10:00
  a tela dizia "30 sem produção" e "Hoje 0 kWh". O `/api/pg/plant` e o `/api/solaredge/plant` (este pelo
  `_se_eday_falha`, mesma régua do `_se_dev_falha`) mandam `eday_ok: false` + `eday_erro`; a tela liga `FALHA.eday`: "Hoje
  —" com o selo e o `v2Status` deixa de tomar `eday` nulo como prova de inversor parado. O `/api/pg/plant` manda também
  `cache_ts`, `snapshot_idade_s` e `snapshot_velho` (acima de `PG_SNAPSHOT_VELHO_S` = 30 min): os números ficam, com
  "não atualizou (snapshot de N min): números da leitura das HH:MM" (`FALHA.plantVelho`, sem faixa).
- **As strings do PG não esperam o banco (17/12/2026).** Levi, na Ipixuna 1 da Sala: "essa demora toda para ler strings
  [...] essa fonte vem do nosso PG e a resposta é praticamente instantânea". As strings saem do snapshot em memória
  (0,02 s), mas o `/api/pg/plant` pedia o PR do dia (`_pg_pr_get`) para o `eday`: vencida a cópia de 5 min, a conta ia
  ao banco DENTRO do pedido e com a trava de todos. Às 10:58 o servidor perdeu o caminho até o banco ("No route to host"
  e "timeout expired", 12 a 22 s por tentativa; do notebook a porta abria em 0,1 s; voltou às 11:07, com o PR em 13,8 s),
  e cada usina aberta esperava a sua tentativa e a dos outros (13 s e 18 s seguidos). Agora o drill lê
  `_pg_pr_sem_esperar`: a última conta que houver, na hora, com `eday_em` (hora da conta); a conta nova roda em fundo
  (`_pg_pr_em_fundo`, uma por vez); depois de uma falha, o banco só é tentado de novo passados `PG_PR_PAUSA_S` (60 s), e
  a falha vai em `eday_aviso`. Sem conta nenhuma do dia (1ª abertura do dia ou logo depois de um reinício), espera no
  máximo `PG_PR_ESPERA_S` (2 s) e, sem ela, segue o `eday_ok: false` de antes. O `/api/pg/pr` e a Análise seguem
  esperando a conta (é o dado delas). Na Sala, o snapshot velho do PG (`snapshot_velho`) vira o selo "leitura do banco
  das HH:MM, há N min" em cor de alerta (`dr.banco`): sem ele, a Ipixuna 1 mostrava as strings das 10:50 como de agora.
  Prova: `tests/test_sala_pg_strings_sem_esperar_banco_17_12.py`.
- **SunOp sem ler** (pausa de domingo, teto do dia, borda aberta, Axis sem token de API e web vencido): o
  `_sunop_plant_build` devolvia `[]` e o `/api/sunop/plant` respondia 200 com a lista vazia ("Inversores 0", "Hoje 0
  kWh"). O motivo fica em `_so_plant_falha` (`_sunop_motivo_sem_leitura` diz qual: pausa, borda, credencial) e a rota
  responde **502**; com um drill bom guardado, serve o retido com `retido: true`, `erro_releitura` e `cache_ts` = hora da
  leitura (`lido` na entrada do cache, porque o `ts` é renovado para não reconstruir a cada pedido); `idade_s` vai sempre. O
  `/api/sunop/trackers/<usina>` (e Axis) com a usina fora do metadata responde **503** (não pede o metadata: é chamada
  paga); usina no metadata sem tracker segue 200 com `tem_trackers: false`, que é o zero de verdade.
- **De-para do Fracttal sem leitura não é "usina fora do Fracttal".** O `_frac_codebase_index` lia a página que pegou 429
  como fim da lista e gravava o parcial por 12 h; agora levanta, fica o índice anterior, nada é gravado e por
  `FRAC_CB_FALHA_S` = 60 s não se varre de novo (`_frac_cb_falha`). O `_frac_fractall_map` com o xlsx travado no boot frio
  marca `_frac_bd_falha`. `_frac_depara_falha(usina)` diz se a usina sem entrada é falta de leitura; o `/api/fracttal/os` e
  o `/api/os-performance` respondem 502, e a `/api/cascata` põe em `fracttal_ok: false`.
- **PR do mês por inversor (BD_Performance).** O `_bdperf_pr_inv` guardava a falha (planilha travada) 30 min no cache com
  `inversores: {}`; agora não guarda e o `/api/inv/pr-mes` responde **503**. Na tela, `FALHA.invpr`: pílulas "—", selo no
  mapa de strings e a lista de diagnósticos não afirma "Sem anomalias — usina dentro do esperado" (enquanto o PR do mês
  não chega, "Cruzando com o PR do mês…"). Trocar o mês limpa o PR anterior antes de pedir. O PR do mês é pedido em TODA
  saída do mapa de strings (`renderHeat` → `loadInvPR` no `finally`): com o drill fora, String Box ou tudo trancado ele
  nunca era pedido.
- **PR do dia que não respondeu** (`/api/pv/pr/<id>`: `day_inverter` com o dict de erro, ou `day_meteo` fora — era 200 com
  todo PR nulo) responde **502** (`falha`/`falha_ipoa` no dict do `_pv_pr_collect`/`_pv_pr_compute`). Na tela, `FALHA.pr`:
  o cartão Inversores diz "abaixo dos pares: <selo>" em vez de "0 abaixo dos pares" em verde, e a linha que só estaria "ok"
  vira "PR sem leitura" (cinza).
- **Motor de diagnóstico sem os trackers** (`_pv_trackers_analise` com `fonte_ok: false`): o R-09 dizia "sem tracker
  travado associado" e mandava olhar a combiner. Agora o payload leva `trk_ok`/`trk_erro`, o R-09 diz "trackers sem
  leitura: não dá para descartar tracker" (confiança baixa) e os cards de tracker por inversor ficam `sem_leitura`.
- **PDF de strings** (`/api/spv/pdf`): o `api_spv_usina` devolve `(Response, 502)` desde 10/10, e o `.get_json()` da tupla
  derrubava o PDF inteiro com 500. A usina sem leitura sai numa página "Usinas sem leitura neste relatório" (nunca "Todas
  as strings OK"); só usinas sem leitura = 502 com a lista.
- **Monitoramento** (`docs/redesign/Monitoramento (novo design).html`, `loadPlant`): o corpo de falha com `inversores: []`
  passava pelo `!d.inversores` e a linha dizia "A fonte não devolveu inversores desta usina"; erro com a lista vazia, ou
  `fonte_ok: false`, é falha ("Não consegui carregar os inversores", com "Tentar de novo").
Fica de fora, de propósito: o `gerencial.html`, que lê a `/api/cascata` e a `/api/fracttal/os` sem olhar
`fracttal_ok`/status (segue sem eventos de OS com o Fracttal fora, como antes). Testes (a página do Diagnóstico saiu em
02/12/2026 e os testes dela com ela; ficam os do backend): `tests/test_diagnostico_fonte_fora.py` (cada rota com a fonte
dublada fora e o zero de verdade ao lado) e
`tests/test_diagnostico_leitura_parcial.py` (os nove caminhos de 11/10, com o zero de verdade ao lado; o harness ganhou
`antes=` para relógio fixo e rota que responde conforme o corpo do POST). Rodados contra o código de antes: os de falha
quebram (25 de 63 nos três arquivos, incluído o do Monitoramento), os de zero de verdade passam nos dois.
Prova no navegador (Chromium, 1440 px), app da worktree na 5151 com a rede cortada, dados falsos e sessão de 15 s, atrás
de uma moldura de teste: a moldura recebeu `nexus:sessao-vencida` com `/painel` (e `/tempo-real/athon` quando o 401 veio
do `/monitor` embutido), uma vez só em 60 s; os números ficaram (12,5 MWh) e a faixa apareceu centrada. Essa prova achou
dois erros que o node não via (a faixa com `left:50%` encolhia para metade da tela; a tela embutida, depois de passar o
aviso para cima, cobria a explicação com "Não atualizou"), corrigidos.

**As três pontas da prova (11/10/2026, cópia com navegador).** (1) A faixa de aviso (`aviso_de_sessao.js`) fica
EMBAIXO (`bottom:12px`) e tem "×": no topo, com cinco fontes fora, tinha 77 px e cobria o seletor de dia e o "← Portfólio"
(não dava para trocar o dia). O "×" fecha só aquele aviso: o mesmo texto não volta sozinho, um diferente volta; o "voltou"
zera. A faixa do Diagnóstico cita só as FONTES (`API PV, Fracttal`); o motivo e a hora ficam no selo de cada cartão. (2)
Sem sol não há PR no PG: abaixo de `PR_IPOA_MIN` (0,05 kWh/m² no dia) o PR é `None` ("—") — às 03:00 a estação lia ruído
e a tela dizia "PR mediana −0%"; com sol e geração zero o PR 0% continua (usina parada de verdade), e sai `0.0`, nunca
`-0.0`. (3) `/api/pv/pr/<id>` com a autenticação ou a lista de usinas da API PV fora responde 502 `{erro, fonte, fonte_ok}`
(era 500 em HTML, e a lista que falhava virava 404 "usina não encontrada"); a usina que não existe continua 404. Prova:
`tests/test_diagnostico_pontas_11_10.py`.

**"Entrar pelo Nexus" volta à tela pedida (10/10/2026, auditoria B6).** Abrir uma tela pelo Nexus troca a sessão de
30 dias da senha pela do passe (12 h, que some ao fechar o navegador); no dia seguinte o favorito cai no
`/login?next=/painel` e o botão levava ao Início do Nexus. `_entrar_pelo_nexus_href`: o `next` passa pela régua do
`_login_next` e pelo `destino_permitido` do passe (é o que o Nexus vai pedir com ele) e vira
`<NEXUS_PORTA_PRINCIPAL sem a barra final>/t/<torre>/<tela>?p=` com o caminho como o navegador o escreve; fora do mapa,
o Início. Inerte sem a fase 3. O `next` chega de dois jeitos, e o `?p=` tem de sair igual nos dois: o do portão vem
DECODIFICADO (`/painel/usina/São Bento`, ele monta `quote(caminho)`) e o da faixa "Sessão vencida: entre de novo" vem JÁ
codificado (`encodeURIComponent(location.pathname+search)`). Até a revisão adversarial de 10/10/2026 o botão codificava
de novo o segundo (`S%25C3%25A3o`) e o Diagnóstico abria com o nome `S%C3%A3o%20Bento`: leituras pelo nome vazias, falso
"sem OS/sem meta". Regra: o escape que já existe fica (`%` a salvo; `%` solto, sem dois hexadecimais, vira `%25`), os
sinais que o navegador deixa crus ficam crus (`+` na query é espaço) e só acento, espaço, aspas e `#` são codificados.
Decodificar e codificar de novo não serve: o `%26` de um nome (`A%26B`) viraria `&`.

**O next do login não sai deste endereço (revisão adversarial de 10/10/2026).** Uma régua só,
`_caminho_deste_endereco`, para o `_login_next` (senha), o `oauth_next` e o botão do login Microsoft e o "Entrar pelo
Nexus": começa com uma barra, não com duas, e sem caractere de controle (`\x00-\x1f`, `\x7f`) nem barra invertida. Antes,
com sessão aberta, `/login?next=/%09/mal.exemplo.com/entrar` respondia 302 para `//mal.exemplo.com/entrar`: o navegador
(regra de URL do WHATWG) e o Werkzeug tiram TAB/LF/CR e leem a barra invertida como barra, e sobra o endereço de outro
site. O espaço passa de propósito (o next do portão vem decodificado, e espaço no meio do caminho não muda de endereço).
O `volta` do `/painel/nexus/sair` segue com a régua dele, mais estrita (recusa também o espaço: vem do Nexus, codificado).

**Avisos para quem não é admin (10/10/2026, auditoria B12).** `gcSessaoDaPlataforma.semAdmin` (o app.py marca quem
entrou pelo passe sem `admin_nexus`): a curva das strings com o token da PV Plataforma vencido diz "peça a um
administrador do Nexus" em vez de mandar à tela Tokens (`_curvaMotivoTxt` no Monitoramento, pelo `globalThis`: os testes da curva rodam a função sozinha no node; `tokens(msg)` no Diagnóstico,
que troca o "Renove/Cole um na tela Tokens." do `_SPV_MOTIVO_MSG`). O "Reiniciar serviço" das Rondas de Trackers mostra o
403 na hora ("Só administradores reiniciam o serviço") em vez de girar ~80 s.

Testes: `tests/test_porta_nexus.py` (passe válido, vencido, adulterado, repetido, na URL, de outro site; destino fora do
mapa; fora das listas; analista grava; gestor 403 ao gravar e lê cada tela do mapa; `/tokens` só admin; sem chave, 404 e
nada muda; troca de chave e 12 h derrubam a sessão; frame-ancestors em todo HTML; modo Nexus só com o passe na moldura;
`/` na moldura; fase 3 desligada e ligada), `tests/test_porta_nexus_gestor_sem_api_pv.py` (toda rota GET do gestor com a
rede cortada: nenhuma fala com a API PV; tirando a marca `nexus_so_leitura`, o `/api/entrada/tempo-real` falava),
`tests/test_sessao_vencida_sem_numero_falso.py` (o aviso no node: moldura, 60 s, só `/api/` deste endereço, fora do
Nexus, embutido; a injeção; cada tela com 401/500 rodando o código da própria página; o `/api/gerencial` com o PG fora
dá 503 e o Painel NOC/Gerencial não zeram com `erro`; o link "Entrar" da faixa encadeado pelo `/login` até o `?p=` que
o Nexus lê, igual a `location.pathname+search`) e `tests/test_porta_nexus_destino_e_avisos.py` (o "Entrar pelo Nexus"
com destino, os avisos de B12 e o next com `%09`/`%0a`/`%0d`/`%5C` na senha, no GET com sessão e no login Microsoft).

## Comentários das usinas: o autor da sessão e a tela Comentários (03/11/2026)

Levi, 03/11/2026: "Gostaria de um sistema mais sofisticado de comentários! Ao comentar em tempo real não precisar digitar
o nome, já puxa automático. Ter um campo na performance de Comentários." Regra pura em `comentarios.py`; rotas no
`app.py` (`/api/state/comment/*`, `/api/comentarios`, `/painel/comentarios`); tela `templates/comentarios.html`.

- **O dado não mudou de lugar**: `comments_thread` do `ufv_state.json` (`{chave: [{nick, texto, ts}]}`), o mesmo do Tempo
  real (modal da usina), do Painel NOC (gaveta e o cartão "Comentários da UFV") e do Diagnóstico (`painel_usina_v2` e o
  antigo). O `estado_backup` copia ao banco só chave, nick, ts e texto (aba `comentarios`): nada novo vai ao banco. Dois
  campos novos e opcionais no item, só no arquivo: `email` (de quem escreveu, com identidade) e `usina` (o nome que a
  tela mostrava). Restaurado do banco, o comentário volta sem os dois: fica "de ninguém conhecido" (só o admin do Nexus
  apaga) e o nome sai da cache.
- **Quem tem identidade** (`comentarios.identidade`): a sessão do passe do Nexus (`user` = e-mail, `nome` do login) e a do
  Microsoft. Não têm: a senha compartilhada, a chave de leitura da ponte e a **senha de administrador do Nexus**
  (`admin@nexus.invalid`, "Administrador do Nexus (senha)"): é uma senha de várias pessoas, e o nome dela não diria quem
  escreveu, então ali a tela pede o nome como pela senha.
- **O autor**: com identidade, o SERVIDOR põe `nick = nome da sessão` e o `email`, e ignora o `nick` do corpo; sem ela, o
  nick é obrigatório (400), como sempre. Vale também para o desligamento (`/api/state/usina-desligada`), a OS atribuída
  (`/api/state/os-atribuir`) e o "Quem está fechando" dos tickets de strings (`_tk_str_gravar`: `"<nome> (plataforma)"`).
  Nesses três o e-mail NÃO vai junto: a marca de desligada sai na linha da usina de toda tela, inclusive pela ponte.
- **O apagar** (`/api/state/comment/del`): com identidade, só o próprio (pelo `email`) ou o admin do Nexus (`admin_nexus`
  do passe); senão 403 "Só quem escreveu (ou um administrador do Nexus) apaga este comentário." e nada sai. Pela senha,
  como antes (qualquer um apaga, inclusive o de quem entrou pelo Nexus: a senha é da equipe que já apagava tudo).
- **O e-mail não sai para tela nenhuma**: o `/api/state`, as respostas do add/del e o `/api/comentarios` passam a conversa
  por `comentarios.para_tela` (tira o `email`, põe `pode_apagar` e `meu` desta sessão). A tela só mostra o "x" de quem
  pode; o servidor confere de novo.
- **`window.gcEu`** (`_gc_eu_js`, injetado na frente do `aviso_de_sessao.js` em toda página): `{identificado, nome,
  apaga_todos, grava}`, sem e-mail. Síncrono, para o "Seu nome" nem aparecer a quem entrou pelo Nexus (o modal do Tempo
  real diz "Comentando como <nome>", o Painel NOC e o Diagnóstico escondem o nick e trocam o placeholder). `grava` é falso
  para o gestor e para a ponte: o modal e a tela dizem "Somente leitura". O `<` do JSON vira escape unicode (um nome com
  `</script>` não fecha o script); o HTML sai `no-store`. O `/api/eu` (abre/grava admin) não mudou.
- **A chave** = `<prefixo>:<plant_id>`, o prefixo da TELA em que foi escrita (`VKEY` do Monitoramento: `pv`, `pg`, `so`,
  `ax`, `se`, `owen`, `semp`, `al`, `c2`, `gy`, `sal`, `apo`; o `KEYPFX` do Painel NOC grava a Axis como `so`). A mesma
  usina em duas abas tem duas conversas (de propósito: é a regra de antes). Na tela Comentários o nome vem das caches que
  já estão na memória (`_comentarios_usinas_conhecidas`, as mesmas do `_portfolio_rollup`; nada vai à fonte), depois do
  `usina` do comentário mais novo, e por último a própria chave, com "usina sem nome na leitura de agora".
- **A tela `/painel/comentarios`** (no Nexus: Performance → Comentários, porta única): todos os comentários, mais novos
  primeiro; busca (texto, autor e usina, sem acento nem caixa), usina, autor e período (de/até, inclusive); e só esses
  filtros, sem corte padrão. "Abrir no tempo real" leva a `/monitor?fonte=<fonte>&usina=<id>&comentarios=1`, que abre a
  usina com a conversa (o deep link do Monitoramento); Responder escreve na conversa da mesma chave; Apagar só aparece
  para quem pode. Só a resposta 2xx troca a lista (a falha deixa a de antes, com a faixa). O gestor lê (`/api/comentarios`
  no `_GET_GESTOR`); a chave da ponte não alcança.
- **O comentário automático da OS criada** (03/11/2026, Levi: "quando eu crio uma OS de performance já vira um
  comentário automático: '<Levi> criou uma OS de <String> para o <inversor X>' + 'Observação da OS'"):
  `POST /api/state/comment/os` com `{chave, usina, tipo, criadas: [{folio, ativo, observacao}], quem}` grava "<Nome>
  criou a OS <nº> de <tipo> para o <ativo>" e, na linha de baixo, "Observação: <a da OS>", com `origem: "os"`, `folio` e
  `link_os` (`/os/os/folio/<nº>`, o OS Creator do Nexus). Quem chama é quem SABE que a OS saiu, com o nº: o Criar OS dos
  trackers do Monitoramento (`_trkOsComentario`, depois do `/os/api/performance/criar`; o nº de cada tracker que não
  falhou, na ordem do `folios`) e a página de criar OS de Performance do OS Creator do Nexus (`perf.js`,
  `comentarNaPlataforma`, com o `comentario` que a rota devolve), que é onde nascem as OS de strings (`_osLink`) e de ETM
  (`abrirOsEtm`): o Tempo real põe `comentario=<chave>` no link. Sem nº (a criação falhou, ou a agrupada sem número),
  nada. **Um por OS**: o nº já comentado em qualquer conversa não grava de novo (`repetidas`). Sem a chave (a OS criada
  direto no OS Creator), vai para `os:<usina sem acento>`: aparece na tela Comentários pelo nome do Fracttal e em nenhuma
  aba do tempo real (adivinhar a fonte pelo nome seria inventar). O autor é o da sessão; sem identidade, o login do
  Fracttal que o OS Creator manda (`quem`), senão "OS Creator". **Só o admin do Nexus apaga** o automático (nem o autor,
  nem a senha: é registro, não conversa). A tela Comentários marca "OS criada · nº" com o link e filtra pelo Tipo
  (escritos ou OS criadas). Limite conhecido: o OS Creator do Nexus fala com a plataforma pelo navegador (mesma origem no
  servidor): sem a sessão da plataforma aberta naquele navegador (nunca abriu uma tela da Performance), 401 e a OS fica
  sem o comentário; no PC, com o `/os/*` indo ao oem, só os trackers comentam.
- **Prova**: `tests/test_comentarios.py` (a regra pura, as rotas com passe, senha, senha de admin do Nexus e gestor, o
  `gcEu` com `</script>` no nome, o desligamento, a OS atribuída e o ticket, a tela e o modal do Tempo real no node, o
  mapa). Mutação em 03/11/2026: autor do corpo, apagar sem conferir, e-mail na tela, `gcEu` sem escape, modal pedindo o
  nome sempre, período sem o "de", ticket com o digitado e a senha de admin virando pessoa: as oito quebram a suíte. Do
  automático da OS: a OS repetida gravando de novo, a sem nº virando comentário, o autor apagando o automático, os
  trackers casando o nº pelo índice de todos e o Tipo sem filtrar; no Nexus, comentar a OS que falhou e mandar sem a OS
  sair (`tests/test_oscreator_perf_comentario.py`): as sete quebram.

## Diagnóstico: o que já tem tratamento (fase 1, 27/10/2026)

**Para que serve.** Era a tela NEXUS > PERFORMANCE > DIAGNÓSTICO (`/painel/usina/<id>`, `painel_usina_v2.html`), que saiu
em 02/12/2026 (a Análise das usinas a substituiu; o endereço redireciona). A regra e a rota abaixo ficam. Levi, 27/10/2026: cada problema sai com CAUSA PROVÁVEL + PROVA +
AÇÃO, e o que já tem tratamento vai para um grupo "Explicado / em tratamento", deixando na frente só o que ninguém está
olhando. A lista (`renderDiags`) agora tem "Sem tratamento N" na frente (a tabela de sempre) e, embaixo, um `<details>`
recolhido "Explicado / em tratamento N" com inversor/escopo · problema · causa provável · prova (o nº da OS com link
`/os/os/folio/<n>`, o mesmo das Falhas) · desde · ação. Faixa âmbar = em tratamento (OS ou chamado aberto), verde =
explicado (a OS que tirou o ativo já fechou). Um nível de superfície, sem emoji (saíram o `causaIco` da linha e o da frase
"Sem anomalias").

**A regra (fase 1, SEM parâmetro: nenhum limite de dias, nenhum filtro), em `diag_tratamento.py` (puro):**
- **OS de desligamento/religamento no período que cobre o ativo = explicado.** Desligamento/religamento = os tipos da
  Disponibilidade (`disponibilidade.TIPOS_ALVO`: Religamento, Religamento Remoto, Corretiva Emergencial), lidos do índice
  que o worker já monta para o Gerencial (`_frac_disp_dados`, o `frac_disp_index.json`; as `oss` do mês, sem as `excl`).
  Nenhuma chamada nova ao Fracttal. Cobrir = a hierarquia da Disponibilidade: OS da usina inteira cobre todo inversor; a
  da cabine N, os inversores da cabine N (a cabine vem do `inversores` do índice; sem ele, do N de "Inversor N.M"); a do
  inversor, só ele. Período: o problema DE AGORA (motor da fonte R-07..R-10, o básico das strings) só se explica pela OS que
  pega hoje (aberta, ou fechada hoje); o problema DO MÊS (`_per:'mes'`: "Subperformance mensal", "abaixo da meta",
  "Usina abaixo da meta no mês", este só pelas OS da usina inteira) pela que pegou algum dia do mês (o mês do seletor do
  PR). A prova leva as horas de sol que a OS tirou no mês (`h_solar` do índice): a regra não pesa, mas quem lê vê se 2 h
  de religamento "explicam" um mês abaixo da meta.
- **Chamado de garantia aberto para o ativo = em tratamento, "Aguardando fabricante há N dias"** (`verificacao`: "Chamado
  em verificação (aberto há N dias)"). Fonte: o Acompanhamento de chamados do Nexus, NÃO a planilha de tickets (regra de
  12/10/2026): o livro `nexus_chamados · fato_chamado` (situação `aberto`/`verificacao`), lido pelo `cobertura.Decisoes` +
  `depara_fracttal.LivroEmFundo` (cópia de 10 min em `nexus_chamados.json`; o Nexus regrava aos :50). Usina = o site
  (`site_fracttal` = a "Usina Fractall" do cadastro). Ativo = o código, pela régua da Disponibilidade (INVR/DINV N.M =
  inversor; CABN/SKID/QGBT/PECN/DTRF N = cabine; o code-base sozinho = usina). N dias = hoje − `data_id_abertura` (a da nota
  na OS retroativa). Chamado de tracker (ETKR), NCU, RSU, estação e o inversor de almoxarifado (`-PGINVR`) NÃO ligam a
  problema nesta fase (vão em `outros`): o nº do tracker do Fracttal não tem de-para provado com o do supervisório.
- **A OS aberta que a tela já lê do Fracttal** (`OSBYINV`, Corretiva inclusive: o "Acompanhar OS" que já existia) também
  põe o problema em tratamento: alguém está olhando.
- Fase 2 (sujidade, vegetação, rondas) espera os limites do Levi (dias sem limpeza, dias sem ronda): não invente.

**Rota:** `GET /api/diagnostico/tratamento?usina=<nome de exibição>&mes=AAAA-MM` → `{usina, cabines, inversores, outros}`
(cada inversor já com tudo o que o cobre), `os_ok`/`os_erro` (índice frio, mês fora do índice, mês do BD_Thopen) e
`chamados_ok`/`chamados_erro`. A leitura que faltou fica dita: a tela põe tudo na frente com o selo "não cruzei com as OS
de desligamento e os chamados: o que está abaixo pode já ter tratamento", nunca "sem tratamento" afirmado. O gestor do
Nexus alcança pelo prefixo `/api/diagnostico` do `_GET_GESTOR` (só leitura, sem API PV); a ponte não precisa.

**Medida no dado real (27/10/2026 ~15h, só leitura: o índice do servidor pela `/api/gerencial/disponibilidade`, o PR do
mês pela `/api/inv/pr-mes` das 136 usinas e o livro de chamados do banco; os problemas DE AGORA não entraram, porque o
motor lê a API PV na hora):** 68 problemas do mês em 136 usinas; 61 iriam para "Explicado / em tratamento" (25 usinas) e 7
ficariam na frente. Dos 61: 12 com OS aberta, 8 com chamado aberto do inversor, e 41 SÓ por OS já fechada no mês (37 delas
de "Usina abaixo da meta no mês" pela OS da usina inteira) — 20 desses 41 somam menos de 12 h de sol fora. É o ponto a
decidir com o Levi: a regra pedida não pesa a OS contra o tamanho do problema. Dos 247 chamados em aberto, 96 são de
inversor/cabine/usina (os outros 151, tracker e afins, ficam em `outros`); 3 da Nobres não ligam porque a Classificação 1
do Fracttal diz "RenoGrid - Nobres 1 - CE" e o cadastro (e o próprio ativo RNGD-NBS100) "MT" — Levi, 27/10: "Nobres muda
para MT", e depois "não tem como editar, faça uma adaptação": a rota soma aos sites da usina o `g1` (o site como o
Fracttal escreve) das OS que a Disponibilidade já ligou a ela, em qualquer mês do índice — a Disponibilidade casa pelo
miolo, sem a UF. A OS de outra usina não ensina site. A Barretos (Fracttal
1.21–1.40 = cadastro 2.1–2.20) foi resolvida no mesmo dia por `disponibilidade.INV_RENUMERADO`.

**Como provar:** `tests/test_diagnostico_tratamento.py` (os casos reais de Barretos 1 em 27/10: OS 17016 aberta no 1.14,
OS 15510 da cabine 1 fechada em 13/10, OS 16520 da usina de madrugada, chamado 17159 do 1.1 com a Sungrow há 127 dias,
chamado de tracker e de almoxarifado fora; a rota; a página inteira no node). Mutações conferidas: a OS fechada valendo
para hoje, o chamado concluído contando, a cabine sem cobrir, a OS excluída contando, a tela sem o período, a tela sem
separar, o OSBYINV de fora e o N de dias errado quebram os testes.

## Fontes do tempo real (11/10/2026)

Levi: "Antes o controle do que entra e o que não entra em tempo real estava sendo do Claude, eu passava as instruções e o
claude inseria ao meu gosto. Precisamos de um espaço para administração do que entra no tempo real onde eu possa através da
fonte permitir qual usina entra e qual não entra." Até aqui a lista de cada fonte morava em constantes (`PV_FONTES`,
`scadagridco.FONTES`), no Full O&M do BD_Performance (só a API PV principal) e em "tudo que a conta devolve" (SunOp,
SolarEdge, banco) — e mudar exigia commit e deploy. Regras dele, na mesma conversa: **usina nova espera a liberação, com
notificação**; a escolha vale no **Tempo real, no Monitoramento, no Painel NOC e na ronda**; usina tirada **para de ser
coletada** (os dias fora ficam sem dado).

- **A tela**: `/admin/tempo-real` (`templates/fontes_tempo_real.html`), no Nexus como Base · Fontes do tempo real; só admin
  do Nexus (`so_admin` no mapa; a API mora em `/api/admin/tempo-real/{fontes,decidir,migrar}`). A sessão da senha entra,
  como no `/tokens`. Por fonte: a lista do que ela devolveu, a situação (no tempo real / fora / nova) e os botões Tirar,
  Incluir, Liberar e Manter fora.
- **O dado**: livro `nexus_tempo_real · fato_decisao_cobertura` (registrado no catálogo do Nexus), uma linha por decisão,
  só acrescenta (`cobertura.Decisoes.acrescentar`: relê, grava inteiro, confere a contagem). O vigente é a última decisão
  de cada fonte × chave nativa. Sem pessoa no banco (leitura aberta): quem decidiu vai a `logs/cobertura.log`. PC e
  servidor leem o MESMO livro, com cache de 60 s e a última leitura boa em `cobertura_decisoes.json`.
- **Trava contra apagar o histórico** (20/10/2026, governança do Nexus, ao abrir o `nexus_falhas`; vale para os três livros
  que a `Decisoes` grava: `nexus_tempo_real`, `nexus_depara` e `nexus_falhas`). O "relê, grava inteiro" tinha um buraco: o
  `_ler_banco` devolve [] quando a listagem `/api/sheets` omite a aba por um instante, e o sync com `replace=true` gravava
  só as linhas novas — o livro inteiro trocado pela decisão do momento —, com a conferência passando (ela compara com o
  que acabou de enviar). Agora o `acrescentar` recusa (`GravacaoErro`) pela mesma conta do `livros._conferir_antes` do
  Nexus: (1) a releitura com MENOS linhas do que a última leitura boa desta máquina (memória, ou a cópia em disco no
  processo recém-ligado) não grava — inclusive quando `/api/workbooks` e `/api/sheets` somem juntos e o livro pareceria
  novo (o POST de livro aceita chave que já existe e o replace apagaria tudo); (2) livro que existe e voltou vazio só
  grava se o banco disser que ele não tem aba (`sheet_count` 0: o livro criado cuja 1ª gravação caiu no sync, como a do
  De-para em 11/10 — sem isso ele ficaria travado para sempre); sem o `sheet_count`, ou com aba, é soluço e não grava.
  Livro novo de verdade grava. Teste: `tests/test_decisoes_trava_historico.py` (revisão adversarial de 20/10).
- **Foto de hoje (migração)**: uma fonte só é governada depois das linhas `migracao` (botão "Começar a controlar com a foto
  de hoje"): incluir para o que aparecia pela regra de antes (`_cob_visivel_hoje`: Full O&M na `pv`, a lista fixa nas de ids
  fixos, tudo nas outras), excluir para o resto do inventário. Sem a foto, a fonte segue como antes; a `pv` recusa a foto
  com o Full O&M descarregado (a regra de antes viraria "todas").
- **Onde o filtro mora (a lista de cada fonte, antes da coleta)**: `_cob_filtra` registra o inventário
  (`cobertura_inventario.json`), devolve só as incluídas e avisa a usina nova no sino (tipo `usina_nova`, uma vez por
  usina). API PV: `_pv_plantas_da_fonte` (pv, semp, alveslima, 2capi) e `_pv_monitorada` nos montadores que liam o
  `FULL_OM` (trackers, PR, ocorrências, backfill, curva); o `_pv_trk_plant` é podado na LEITURA (`_pv_trk_itens`: o drill,
  o App e o snapshot também o enchem); `INV_PADRAO_PLANTAS` e `QUALIDADE_PLANTAS`. 2C: plantas em `_2c_strings_dia_api` e
  `_2c_trk_*`, e `_2c_codigos()` (o código sai só quando TODAS as plantas dele saem: tirando só as plantas, os parados
  ligariam o errout). SunOp: o `/plants` em `ensure_sunop_meta` e o meta em `_sunop_meta_monitorada` (os laços perguntam ao
  meta, que também recebe usina pelo drill e pelo snapshot). Banco: depois da consulta, no snapshot, trackers, ETM e PR
  (chave como texto: int nas strings, str nos trackers). SolarEdge: em `fetch_all_solaredge` e `_se_pr_build`, nunca no
  `se_sites` (o drill o usa). scadaGridco: `_sg_build`. **Reserva da exibição**: o `add()` do `_portfolio_rollup`, antes da
  disputa "pior vence" e da soma das fatias. O drill por id não é filtrado (quem abre a usina tirada pelo endereço ainda a vê).
- **O que fica de fora de propósito**: o índice do App de Campo (`_campo_index`, o App é do campo); o `excluir_usinas` do
  `whats_ronda.json` (tira da ronda sem tirar do tempo real, como a Salto Pirapora); o Full O&M como escopo de contrato
  (Gerencial, Disponibilidade, relatório semanal).
- **O de-para diz quem está fora** (08/12/2026, Levi, na Sapopema do Nexus: "Nenhuma fonte de dados chega a esta usina [...] porquê está aparecendo só três opções de fonte?"). A Sapopema (API PV 18750016, "Sapopema (39)") estava EXCLUÍDA desde a foto da migração de 11/10 e o `/api/admin/de-para` só lista o tempo real: no Nexus ela não aparecia nem como fonte da usina nem no "Ligar uma fonte". Incluída pela tela às 12:21 de 08/12 (ela voltou ao O&M em 14/11). Agora o `/api/admin/de-para` leva `fora_do_tempo_real` (`_cob_fora_do_tempo_real`: o inventário das fontes governadas menos as incluídas, com a situação e a data da decisão), e o Nexus diz o porquê na usina. Fora pela mesma foto, sem decisão depois (08/12): Aparecida do Taboado (4), Colares, Macaíba 2.1/2.2, Monte Aprazível, Pacaembu 1.1/1.2, Rondonópolis, Sol Maior GD I-V, Umuarama; novas sem decisão: Tabuleiros 1-3. Teste: `tests/test_cobertura_tempo_real.py` (`test_o_de_para_diz_quem_esta_fora_do_tempo_real`).
- **A usina que a fonte DEIXOU DE LISTAR não some mais (15/12/2026).** Caso: em 11/12, depois das 17:20, o `/plants` da
  conta principal da API PV parou de devolver 17 plantas da Thopen que estavam incluídas (Segredo 1.1 a 1.5, Pharma 2, 3 e
  4, Cipó-Guaçu 1 a 3, Sarandi 1 e 2, Santo Antônio da Platina 1 e 2, Alvares Machado e Santo Anastácio). O ciclo monta a
  tabela a partir da lista, então elas saíram da Sala, da Entrada e da ronda em silêncio; a Ana Barros percebeu em 15/12
  ("tem algumas usinas que não tem aparecido para mim na sala de controle [...] Segredo e Pharmas são casos"). As usinas
  estavam gerando (o logger do COS lia): a causa é de fora (a conta na PV Operation), e o erro do código era calar. Levi,
  à proposta de manter na tela com o motivo e avisar: "Sim, pode fazer". Agora:
  - **Quem sumiu**: `cobertura.sumidas(fonte, chaves, estado)` = a incluída vigente que a lista de agora não trouxe. O
    `Inventario.registrar` guarda quem saiu em `saiu` (nome, `visto_em`, `saiu_em`) e esquece quem voltou (antes a lista
    nova apagava o nome). `_pv_fora_da_lista(fonte)` não vai à rede: usa a `_plants_cache` da volta; as contas OEM só
    entram com `oem_ok` (a lista delas veio de verdade). **Sem lista (a API fora) ou sem decisão (fonte não governada)
    nada se afirma.** Sem espera: a marca sai na 1ª volta sem a usina e some na 1ª volta com ela.
  - **A linha fica**: o `_build_data_payload` acrescenta a de cada sumida: a última leitura guardada (`_last_known`) ou
    só o nome (`_pv_nome_guardado`: a última leitura, depois o inventário e o `falhas_pv_dev.json`, depois o cadastro),
    com `sem_dados`, `falha_comunicacao` e **`fora_da_fonte`**. A marca segue até a Entrada (`_macro_item`, as partes do
    `_somar_partes_da_usina`, `_entrada_partes`) e a causa vira "A API PV deixou de listar esta usina · última leitura em
    DD/MM HH:MM" (`_fora_da_fonte_causa`). Sem dado não se inventa: é sem comunicação, com a data do último dado.
  - **O drill não gasta cota**: `/api/plant/<id>` da planta marcada responde 409 `fora_da_fonte` com o motivo, sem
    chamar a fonte paga (fora da conta ela só devolveria erro).
  - **O aviso cedo**: `sala_controle.fora_da_fonte_da_entrada` (a marca da Entrada, planta por planta) e
    `Avisos.da_fonte` soltam UM aviso por fonte, tipo `fonte`, com as usinas que saíram desde o último (um por usina
    seriam 17; Levi em 08/12: "Ficou muita notificação"), no mesmo `/api/sala/avisos` (`_sala_avisos_da_fonte`, uma vez
    por Entrada montada). A memória (`fora` no `sala_avisos.json`) só esquece a usina que a fonte VOLTOU a listar: logo
    depois de um reinício a Entrada vem sem ela, e esquecer ali repetiria o aviso a cada subida. Quem mostra é o sino do
    Nexus (`performance/sala_avisos.py`), só no sino, não no pop-up. **O Nexus sobe antes**: o tipo que ele não conhece é
    descartado e a cópia dele anda para frente sem o aviso. A tela Fontes do tempo real já tinha o chip "sumiu"; agora
    com o nome da usina (`api_cob_fontes`).
  - **A que a conta oem@ enxerga volta a ser lida por ela (17/12/2026).** Levi: "lá na própria API PV tá aparecendo
    normalmente". Medido nesse dia: a conta oem@ lista as 17 e lê o dia de 14 delas (Segredo 1.1: 8 inversores, leitura
    das 14:39, nome dos inversores no `plant_devices`, que em 31/07 essa conta negava); Segredo 1.3 a 1.5 e Nova Iguaçu
    2.1/2.2 não têm leitura nenhuma hoje nas duas contas, e a Matão 1 só o multimedidor (inversores sem dado desde
    30/11). O `get_plants` junta à lista da principal a usina que a tela manda incluir na `pv`, a principal não trouxe e
    a oem@ trouxe (`_pv_resgate_da_oem`), e guarda os ids em `_PV_PELA_OEM`. A usina segue na aba da Thopen
    (`_pv_fonte_de` = None); só o token muda: `_pv_token_for` e `_pv_tok_da_conta` (nos ajudantes que recebem o token da
    principal: `_pv_dia_do_inversor`, `_pv_meteo_do_dia`, `_pv_dev_names`, `_pv_devices_map`, `_spv_day_records`) dão
    o da oem@ **só** a essas; as outras usinas não mudam de conta. A lista da oem@ que não veio fica com o último resgate
    bom; a que a principal voltar a listar sai do resgate; sem decisão da tela nada se resgata. A recoleta segue só com
    a principal (a do coletor). O snapshot leva o resgate ao web (`pv_pela_oem`). Teste: `tests/test_thopen_pela_oem_17_12.py`.
    **O coletor da noite lê pela principal**: o BD_Thopen dessas usinas parou em 10/12 (a Pharma IV na Análise, 17/12).
- **O alarme de temperatura (17/12/2026).** Levi: "quero que fique mostrando o sensor de temperatura em tempo real. Caso
  chegue a 50 graus, manda um alarme [...] Manda notificação avisando", do inversor e do módulo, "caso tenha". Confirmou
  os **50 °C** sabendo que às 12:17 eram 121 das 172 usinas com a média dos inversores acima (12 em 65 °C), e escolheu
  **um aviso por usina por dia**. A régua é `TEMP_AVISO_C`; o `TEMP_ALERT` (65 °C, o status da usina) não mudou. Leitura
  fora de 0 a 100 °C é sensor podre (0, 6553,5): não entra em nada (`_temp_ok`).
  **O AVISO É SÓ DA ALVES LIMA** (`TEMP_AVISO_FONTES`; Levi, 17/12, uma hora depois de subir, com 23 avisos soltos: "esse
  alarme de temperatura eu quero só para Alves Lima, tá? Pode tirar de todas as outras usinas"). A leitura segue em todas
  as fontes, na tela, sem o vermelho; os avisos já soltos das outras saem do `sala_avisos.json` uma vez por processo
  (`Avisos.so_temperatura_de`, flag `_sala_temp_limpo`). O Nexus guarda cópia em memória: os já recebidos somem lá no
  próximo reinício dele.
  - **O inversor**: os três montadores do resumo que leem temperatura por inversor (API PV `build_summary`, SunOp
    `process_plant_sunop`, SCADA da Grid `_sg_avalia`) mandam `temp_max`, `temp_max_inv` (o nome como o drill escreve;
    na API PV pelo `plant_devices`, que tem cache) e `temp_n_aviso` (`_temp_mais_quente`); o `_macro_item` leva ao
    rollup, e a usina fatiada fica com o mais quente das fatias (`_somar_partes_da_usina`). O banco da Thopen e a SE não
    mandam temperatura de inversor no resumo: não alarmam pelo inversor.
  - **O módulo**: as análises da estação (`temp_mod` = `{agora, pico, em, ts}`, `_temp_mod_do_dia`) da API PV, SEMP,
    Alves Lima e 2C (`tempMod`/`tempCell1/2`; `TempMod` quando a estação vem do SCADA da Grid), do banco da Thopen (a
    coluna `module_temperature` na consulta de `_build_pg_analise_payload`) e do SCADA da Grid (`temp_modulo` de
    `etm_do_dia`). SunOp, Axis e Owen ficaram de fora (não lemos temperatura de módulo nelas).
  - **O aviso**: `_sala_quentes` junta o rollup (só as linhas de `fonte` em `TEMP_AVISO_FONTES`, leitura de hoje, sem
    `sem_comm`) e o módulo (só a análise da estação da Alves Lima, leitura da última hora, a usina casada no rollup) e
    `Avisos.da_temperatura` solta `{"tipo": "temperatura", "usina", "temp": {inv, c, n, mod}, "inv"}` na 1ª vez do dia de
    cada usina (memória `quente` no `sala_avisos.json`, que o `atualizar` preserva). A 1ª vez que roda só semeia (como o
    `atualizar`) e sem o rollup montado espera. Chega em até 5 min (o ciclo do rollup). O Nexus mostra no sino e no
    pop-up, em vermelho, e abre a Sala no inversor (só o módulo: `aba=etm`, que o `PEDIDO` passou a aceitar). **O Nexus
    sobe antes.**
  - **Na Sala**: coluna "Temp." na linha do inversor (aba Strings); na aba ETM, "Temperatura do módulo" com a de agora e
    o pico do dia. O vermelho a partir de 50 °C só no grupo `alveslima` (`tempCel(t, u.g)`, `TEMP_ALARME_G`): cor só onde
    sai aviso. Prova: `tests/test_sala_temperatura_50c_17_12.py`.
  - **Na Sala** (`sala_controle.html`): a usina segue na lista como sem comunicação, com a causa. Na aba Strings, com
    logger no COS, entra a leitura do logger no formato de sempre (`cosParaDrill`) com "a API PV deixou de listar esta
    usina, e a leitura de agora dela é a do logger"; sem logger (ou sem dar para ligar), o motivo e o quadro do logger,
    sem "Não consegui ler" nem "Tentar de novo" (repetir só devolveria o mesmo).
  - **O que a bancada mostrou, e o que mudou por isso.** (1) O quadro do logger ficava preso em "Lendo os inversores no
    logger do COS…": o `cosProv` só redesenhava quando o pedido da leitura era DELE; com ela já pedida por outro (a
    conferência da frota, ou a usina aberta pelo link do sino antes de a lista do COS chegar) ninguém redesenhava. Na
    usina normal a resposta da API PV (10 a 60 s) redesenha e escondia isso; aqui a falha vem na hora. Agora ele espera a
    leitura que estiver no ar (`cosProv.esp`, uma espera só) e redesenha a usina aberta. (2) A usina cuja fonte falhou
    ANTES de a lista do COS chegar nunca tentava o formato de sempre pelo logger (o `lerUsina` só pede com o COS lido):
    o `detalhe` tenta, uma vez (`COST`). (3) **Pelo logger, a usina fora da lista não soma strings fora na lista**
    (`recontaStrings`): o logger lê menos entradas que a API PV em parte das usinas (a Alvares Machado, 17 das 20 de
    cada inversor), e ela subia ao topo com 30 strings "fora" que não estão fora. O detalhe mostra o que o logger lê,
    com o aviso "a diferença abaixo não soma na lista enquanto a fonte não voltar"; a linha da lista segue como a de
    toda usina sem comunicação. Na fonte só fora do ar por um tempo a conta segue como era (decisão do Levi em aberto:
    se ele quiser que conte, é tirar a guarda do `recontaStrings`).
  - **O que o COS tinha das 17 em 15/12 (10:50)**: com inversores e strings, Alvares Machado, Cipó-Guaçu 1 a 3 e a
    Santo Anastácio (só os inversores 1.6 a 1.10 casam: o logger chama os dela de INV06 a INV16); a Segredo 1.1 e 1.2 só
    com a potência de cada inversor (o logger não traz strings) e sem dizer de qual planta é cada um; a Segredo 1.3 a
    1.5 (SEG02) e as Pharmas 3 e 4 sem leitura no SCADA; Pharma 2, Sarandi 1 e 2 e Santo Antônio da Platina 1 e 2 sem
    logger (pedir à Automação).
  - **Só nas fontes da API PV** (pv, semp, alveslima, 2capi). SunOp, SolarEdge, banco e scadaGridco seguem como antes
    (não foi pedido; o `cobertura.sumidas` serve a qualquer fonte quando for).
  - Prova: `tests/test_fonte_deixou_de_listar_15_12.py` (4 puros + 7 do app: a tabela guarda a linha, o nome sem
    leitura guardada, nada se afirma sem lista, a causa e a marca, a planta de usina agrupada, o drill sem chamada
    paga, o aviso uma vez), `tests/test_sala_cos_logger_de_varias_plantas_15_12.py` (8, as funções reais da tela no
    node) e a bancada sem janela (Edge headless, a tela real com a Entrada e o COS de produção de 15/12 mais as
    sumidas): a Alvares Machado com os 10 inversores e as strings pelo logger, a Segredo 1.1 com o quadro dos 16 do
    logger, a Pharma 3 só com o motivo.
- **Armadilhas**: a frota Thopen vem pela `pv` E pela `pg` (o rollup junta pelo nome): para tirar uma usina da Thopen de
  todas as telas, tirar nas duas. Os cards da Entrada guardam o pacote até a próxima montagem (até 30 min). A SunOp retém o
  último payload bom quando nenhuma linha tem dado (`_sunop_guarda_vazio`, até 30 min e sem prazo na pausa de domingo/teto).
  Na SolarEdge, Xavantina 2 e Colider 2 usam a irradiância da 1 (`SE_IRR_MIRROR`): tirar a 1 deixa a 2 sem PR. O livro de
  ocorrências do tracker_watch não fecha as abertas de quem saiu.
- **Estado (11/10/2026)**: foto de hoje gravada às 09:24 pelo servidor em 8 fontes — pv (115 incluídas, 31 fora: as sem
  Full O&M), pg 22, solaredge 7, semp 2, alveslima 1, 2capi 7, greenyellow 2, salenergia 5 (192 linhas no livro). Prova
  valor a valor, antes × depois da recoleta: as 10 tabelas de strings, o Painel NOC (115) e os cards da Entrada com as
  MESMAS usinas (0 diferença). A Athon entrou às 21:02, pela lista do catálogo da API da SunOp (Levi: "puxe pela API
  todas as plantas, aí está sua foto! São todas da Athon"): as 10 da tabela, todas incluídas (202 linhas no livro); servidor e
  PC com as 10 no tempo real e no Painel NOC. A Axis, sem token, segue na regra de antes. Armadilha achada no caminho: com a lista da SunOp em cache (e sempre na pausa) o `ensure_sunop_meta`
  voltava antes do filtro — corrigido (a lista fica inteira como inventário e o filtro vale também na volta antecipada).
- **Desligar**: `TEMPO_REAL_COBERTURA=0` numa máquina (nada é filtrado). Banco ilegível sem cópia em disco: nada é filtrado.
  Os testes rodam com o filtro desligado (`conftest._cobertura_desligada_por_padrao`). Testes: `tests/test_cobertura_tempo_real.py`.

## De-para de equipamentos (11/10/2026)

Levi: "quero que o de-para da equipamentos seja feito na plataforma de forma intuitiva" (e, na mesma noite, "RESOLVA"). O
de-para morava em lugares que ninguém via: a aba Equipamentos do BD_Performance (chave "Usina Supervisório", sincronizada do
Excel pelo coletor), constantes no código (`PV_NOME_POR_ID`, `PV_NOME_API_ALIAS`, `PV_ALIAS_CODIGO`, `PV_INV_NOMES`,
`scadagridco.FONTES`) e a ordem dos ids. No mesmo dia ele quebrou quatro vezes em silêncio (a API renomeou a Ipixuna e a
Morada Nova e as duas ficaram sem esperadas; a União com 6 de 12 inversores e o grupo 2 rotulado como 1).

- **A tela**: `/admin/de-para` (`templates/depara.html`), no Nexus como Base · De-para de equipamentos, só admin (API em
  `/api/admin/de-para`, `/usina`, `/decidir`, `/sugerir`). Desde 20/10/2026 a tela tem duas abas: **Por usina**, a 1ª (a
  tabela do Modo de-para, uma usina por linha: seção "Modo de-para" abaixo), e **Diagnóstico**, com o que segue aqui. O
  diagnóstico (`depara_diag.py`, puro): por fonte e
  usina, como liga ao cadastro (ponte pelo id, do código ou da tela, com o nome que a API escreve; apelido no código; pelo
  nome), as esperadas DO CADASTRO, inversores fonte × cadastro e de onde vem o nome de cada inversor. **Crítico** = SEM
  DE-PARA (a linha não tem esperadas E o nome dela não alcança usina nenhuma do cadastro — `_dp_chaves_da_linha`: apelido,
  chave exata ou nome de exibição; só nas contas da API PV, na Athon e na Axis, onde a ligação é esta — o scadaGridco liga pelo `_sg_cadastro`, e no servidor sem o token dele as 7 da GreenYellow e da Sal Energia viravam falsas; vem com a **sugestão pelo nome**, `depara.parecidas`) ou sem esperadas no cadastro
  (string morta não acusa; com a régua por inversor vigiando, atenção); **atenção** = inversores ≠ cadastro, ou nome pela
  ORDEM (= inversor sem de-para); **informação** = provisório (`PV_INV_PROVISORIOS`, some quando a tela decide a usina).
  Lê as tabelas de strings já montadas (nenhum pedido às fontes); fonte que a máquina não leu aparece "não lida". Caso que
  criou o "sem de-para" (12/10/2026): 5 usinas da Thopen "sem esperadas" eram outra coisa — a API escreve "Itaja 1 (228)"
  e "Pharma 2 (644)", o cadastro tem "Itaja 1 (551)" e "Pharma 2". A sugestão exige o MESMO número ("Itaja 1" nunca
  sugere "Itaja 2") e avisa quando o número entre parênteses é outro (228 × 551: conferir se é a mesma usina).
- **As esperadas são as do cadastro, não as da leitura**: o `str_esp` da linha da API PV já vem descontado (inversor sem
  visão, rampa, desligado, com OS) e a String Box à noite fica com 0 — a 1ª versão deu 20 falsos "sem esperadas". A linha
  da API PV leva `str_esp_cadastro` e `nome_api` (`_pv_cadastro_da_linha`, também na linha sem dados).
- **A chave sem strings também é do cadastro para o de-para (09/12/2026).** O de-para conhecia só o `ESPERADO`, que nasce
  das "Strings Ativas": a chave com inversores e nenhuma string ficava fora. A Sapopema (39), 20 inversores no Nexus e
  nenhuma string, dava 400 "não está no cadastro" na ponte pelo id (`/decidir`), embora a lista do Modo de-para
  (`/api/admin/de-para/cadastro`, que lê o `EQUIP_NAMES`) a mostrasse; e a Monte Aprazivel (9) e as Sol Maior GD I a V,
  incluídas no tempo real em 09/12 com o nome igual à chave, viravam "sem de-para" falsas. Agora o de-para
  (`_dp_chaves_cadastro`/`_dp_no_cadastro`: índice pelo nome, ponte, lista da ponte, editor, `_pv_chave_da_linha`) olha
  o `ESPERADO` E o `EQUIP_NAMES`: a usina liga, e o diagnóstico diz o que de fato falta ("sem strings esperadas no
  cadastro"). O `ESPERADO` não mudou (as contas de strings seguem só com quem tem strings). No ar em 10/12 00:57, a
  Sapopema ligou sozinha pelo nome (a API PV a manda como "Sapopema (39)"; a ponte não foi preciso). O editor de
  inversores da conta principal (`_dp_editor_inv_pv`) também casa pelo nome do cadastro (`EQUIP_NAMES`), não só pelas
  esperadas: sem isso marcava os 20 inversores da Sapopema "sem" e mandava "ligar a usina primeiro" (10/12). Prova:
  `tests/test_depara_chave_sem_strings_09_12.py`.
- **A lista abre em "Pendentes"** (crítico e atenção); "Todas" mostra as 176. Levi, 12/10/2026: "não deveria aparecer
  usina que já estão ligadas, a não ser que eu tirasse um filtro", "pode aumentar a tela, não precisa ser uma barra lateral
  toda espremida", "em NOVO ao invés de manter tem que alertar que está sem de-para".
- **O editor** ("Ligar" na usina sem de-para, "Editar" nas outras; uma janela grande no centro, usina à esquerda e
  inversores à direita): a **ponte da usina pelo id** nas contas da API PV (pv, semp, alveslima, 2capi) e o **apelido pelo
  nome** nas fontes que mandam o nome como chave (sunop e axis, "CPP100": `depara.FONTES_APELIDO`; antes era editar a
  "Usina Supervisório" no Excel e subir a planilha). A Thopen do banco NÃO: a chave dela é o id da usina no banco (8, 9,
  31…) e o nome da linha já é o de exibição — a 1ª versão a incluía e o editor chamava de "sem de-para" usina ligada. O
  editor acha a ligação pelo nome pelo MESMO caminho do diagnóstico (`_dp_pelo_nome`: chave, exibição, apelido do código). A lista do cadastro ESCONDE as usinas que outra fonte já liga
  (`_dp_cadastro_usinas`, campo `ligada_a`, sem contar a própria usina e sem as cópias dos apelidos, como "Sete Lagoa");
  "Mostrar também as já ligadas" as traz. A sugestão pelo nome vem pré-escolhida só quando não há o que conferir. E o
  **nome de cada inversor**
  onde o código liga pelo id (conta oem@: semp, alveslima, 2capi; scadaGridco: greenyellow, salenergia, apolo), com a origem de
  cada nome (tela, código, ordem do cadastro), "Confirmar como está" e a **sugestão pelo kWh do BD** (conta oem@: o Eday de
  cada id nos 3 últimos dias fechados × as colunas da aba da usina no BD_Performance, um para um, com o erro e a confiança;
  custa até 3 consultas da cota histórica da API PV; coluna vazia no BD não fecha nada e a tela diz). O inversor sem
  de-para (nome pela ordem, ou sem nome) aparece em âmbar com "Sem de-para: escolha o inversor do cadastro" no lugar de
  "manter". **Inversor a inversor na conta principal da API PV (12/10/2026**, Levi: "consigo ligar usinas mas não consigo
  ligar inversor a inversor, precisamos ter essa visualização"): `pv` entrou em `depara.FONTES_INVERSOR`, pelo id do
  inversor (que não muda quando a API renomeia). O editor (`_dp_editor_inv_pv`) lista os inversores que a API mandou hoje
  (o `day_inverter`; sem resposta, os do `plant_devices` com "inv" no nome), com o nome da API, o que vale hoje e a origem:
  "casa pelo nome" (o `_equip_lookup` acha no cadastro da usina), "sem de-para" (não acha: as esperadas dele não entram) ou
  "decidido na tela". Sem a usina no cadastro (a Itaja 1 (228) antes da ponte), pede para ligar a usina primeiro. A decisão
  vale nos DOIS lugares que dão nome ao inversor da conta principal: `_pv_dev_names` e `_pv_plant_devices`, na saída (o
  cache de 30 min guarda a resposta da API; o nome da API fica em `device_name_api`). "Confirmar como está" só manda os
  nomes que são do cadastro. O inversor das outras fontes que mandam o nome (Athon, Axis, banco, RenoGrid) e a usina da
  Thopen do banco e da RenoGrid (a chave é um id e a linha não traz o nome do cadastro) ainda se corrigem no cadastro.
- **O editor abre sem esperar a API PV (13/10/2026)**. Levi: "Gostaria de entender porquê demora tanto para carregar o
  de-para de uma usina [...] Não é aceitável essa demora toda". Não era o banco: cada abertura do editor de uma usina da
  API PV fazia, na hora, o POST `day_inverter` (o dia inteiro de leituras, fonte paga, até 10 s) só para saber QUAIS
  inversores mandaram dado hoje e, com o cache frio, o `plant_devices` (até 20 s). Medido no PC: 0,8 a 4,6 s por
  abertura, a 2ª igual à 1ª; as do scadaGridco, que não vão à API PV, 0,07 s. Agora a linha da tabela de strings
  (`build_summary`, o ciclo do worker de 5 em 5 min, que já faz esse day_inverter) leva `inv_ids_hoje`, e o
  `_dp_ids_hoje_api_pv` lê de lá (`_dp_ids_da_tabela`, tabela de até 30 min); fora dela, a API uma vez, com 4 s de espera
  (era 10: no servidor, logo depois do deploy e com a API PV em ReadTimeout, cada abertura levava 10,3 s), guardada 10 min
  quando responde e 2 min quando falha (`_DP_HOJE_MEMO`). O nome que a API dá a cada inversor vem do que já foi lido (`_dp_nomes_api`: o cache do
  plant_devices de qualquer idade, o do `_pv_dev_names`, a cópia das Falhas em disco), e a API só sem nenhum deles.
  Prova: `tests/test_depara_editor_rapido.py` (o editor com a API PV proibida).
- **Inversor sem de-para à vista no Tempo real (13/10/2026)**. Levi, com Sete Lagoas e Tupi Paulista abertas ("esp —" em
  todos os inversores e a linha com diferença 0): "é preciso eu saber isso sem eu precisar ficar abrindo a usina, e tem
  que abrir um atalho direto para o de-para". O caso: na conta oem@ (2C) o de-para em código chamava os inversores de
  "Inversor 1.x" e o cadastro tinha "INVERSOR01".. (24 e 20 esperadas); a linha fechava pelo total (236 e 400) e o
  diagnóstico dizia "ok", porque só conferia a QUANTIDADE de inversores. Agora a linha da API PV (`build_summary`) leva
  `inv_sem_esp` e os nomes (`_pv_inv_sem_esperadas`): o nome de cada inversor pelo MESMO caminho do drill (plant_devices,
  de-para da oem@ com a tela por cima, ordem do cadastro) e **sem rede** (a API PV é paga): o plant_devices só do cache,
  depois o `_pv_dev_names_cache`, depois a cópia em disco da rotina das Falhas (`falhas_pv_dev.json`, 7 dias); sem nenhum,
  não diz nada (campo ausente). **A cópia cobre a conta principal INTEIRA desde 22/10/2026** (`_falhas_pv_dev`), não só as
  usinas que já tiveram falha de string, e a que ainda não tem nome vai primeiro: as Pharmas 3 e 4 (sem visão de string)
  nunca entravam, chegavam ao Modo de-para como "INV-368373" e a tela mostrava os 6 do cadastro de novo como "sem leitura
  agora" (Levi: "duplicou a quantidade de inversores de pharmas 3 pharmas 4"). A tela não acrescenta linha do cadastro
  quando alguma linha da fonte não casa com a chave (`semLeituraDe`, regra geral desde 26/10/2026: ver "Os inversores sem
  leitura agora" no Modo de-para); a linha que veio só com o número diz "a plataforma ainda não tem o nome
deste inversor (a API PV mandou só o número; chega no próximo ciclo)" — o texto antigo, "sem o nome do inversor na fonte",
fazia parecer que a API PV não tinha o nome (Levi: "como assim sem nome na fonte?"). O diagnóstico acusa em **atenção** ("N de M inversor(es) sem esperadas: o nome que chega
  (...) não casa com o cadastro") e marca `sem_depara = "inversor"`. Na tela: a etiqueta âmbar "sem de-para · N inv." na
  linha da usina, a barra na usina aberta e o título da diferença dizendo que ela é a da usina inteira. O atalho
  (`/admin/de-para?editar=fonte|id`, que abre o editor já na usina) só aparece para quem abre a página dele (`/api/eu`:
  `abre_admin`, que é o passe com admin, a senha ou o Microsoft); para os outros, o aviso diz para pedir a um
  administrador. Prova: `tests/test_depara_inversor_sem_esperadas.py`.
  **O atalho abre uma janela por cima da tela (13/10/2026)**. Levi: "Essa forma taca um bloco minúsculo de ridículo na
  tela abaixo dos cards de KPI e lota de scroll [...] pode aparecer um visual sobrepondo a tela e dando um blur de fundo";
  "Esse scroll lateral não serve para nada!". O atalho era um link comum: dentro da Entrada, ele trocava o iframe do
  Monitoramento pela página do de-para, e o editor (janela fixa) ficava preso no iframe, com rolagem dentro de rolagem.
  Agora o clique chama `gcAbrirDepara`: o Monitoramento embutido pede à Entrada (`postMessage {gc:'depara'}`, mesma
  origem, só `/admin/de-para`) e ela abre `gcDeparaJanela`, um iframe de 1.280 px que cobre a tela inteira com o fundo
  desfocado; fora do embutido, a própria página abre. O de-para com `?janela=1` mostra só o editor (desde 07/12/2026 com `&usina=<nome>` vindo da janela "Ligar a..." do Nexus: o nome vai para a busca da lista e a usina fica escolhida quando o nome é de UMA usina do cadastro; Levi: "aparece uma janela pequena onde não tem nem o nome da UFV filtrado"; a lista ocupa a altura da janela); o Fechar e o Esc dele
  mandam `{gc:'depara-fechar'}` à tela de baixo, que fecha (o clique fora também). O href segue no link (botão do meio
  abre numa aba). Provado numa cópia de prova: a janela cobre 1600×950, o Fechar e o clique fora fecham. Prova:
  `tests/test_depara_janela.py`.
  **A mesma janela cria as OS do Tempo real (13/10/2026)**, Levi: "Em performance > tempo real > criar OS ao invés de
  direcionar para o OS Creator aparece a tela de criação de OS sobrepondo toda a tela dando um blur de fundo, assim que a
  pessoa finaliza a OS só aparece a notificação de criação!". O "Criar OS" das strings e o da ETM chamam `gcAbrirOs`
  (antes, `window.open` numa aba nova, ou uma lista de links quando eram várias OS): o embutido pede à Entrada
  (`{gc:'os', links}`), que abre `gcOsJanela`, uma FILA na mesma janela (uma OS por inversor, "Criar OS (2 de 3)") com
  `/os/performance/criar?...&janela=1`. A ponte do OS Creator no Nexus (`_JANELA_OS`) entrega a tela sem o topo e avisa
  `{gc:'os-criada', mensagem, detalhes}` quando o POST da criação deu certo: sai a notificação (`gcAviso`, no pé da tela,
  7 s) e abre a próxima; a última fecha. Fechar no meio avisa quantas foram criadas e quantas ficaram. Só links do OS
  Creator (`/os/...`) entram na fila. Na janela, o "×" fora do canto fecha (a tela do OS Creator não tem Fechar).
- **O dado**: livro `nexus_depara · fato_decisao_depara` (`depara.py`, no catálogo do Nexus), só acrescenta, gravado pela
  mesma `cobertura.Decisoes` (relê, grava inteiro, confere a contagem; cache de 60 s e a última leitura boa em
  `depara_decisoes.json`). O cadastro entra pela chave de negócio (Usina Supervisório, Equipamento Supervisório), que a
  rota confere antes de gravar; vazio = desfaz. Quem decidiu vai a `logs/depara.log`. O apelido usa a mesma linha:
  `usina_fonte` = o nome exatamente como a fonte escreve, `inversor_fonte` vazio (`linha_apelido`); o coletor as ignora
  (só lê semp/alveslima/2capi com ids numéricos).
- **Onde vale**: a decisão VENCE a constante (livro ilegível sem cópia = só o código, como antes). Ponte: `_pv_nome_do_cadastro`
  (no `get_plants`: vale na próxima leitura da lista, até 5 min). Inversor da conta oem@: o nome que a API dá, com o
  decidido da fonte dela por cima (`_pv_inv_da_tela`, desde 10/12/2026); sem nome da API, `_pv_inv_nomes_de` (o
  `_pv_nome_2c` do drill, curvas, CSV e falhas; a qualidade; os ids do dia passado por inversor). scadaGridco:
  `scadagridco.SOBREPOR`, que o `nome_inversor` pergunta antes do mapa e da ordem. Apelido: `_aplica_alias_api_cadastro`
  (o MESMO caminho do `PV_NOME_API_ALIAS`: copia a entrada do cadastro para o nome da fonte, nunca sobrescreve), no fim do
  `load_equipamentos`; o `_dp_estado` relê o cadastro numa thread (`_dp_recarregar_cadastro`) quando a leitura do livro
  traz apelido novo ou desfeito — nesta máquina na hora (o `decidir` chama), na outra em até 60 s. **O coletor segue o mesmo livro**
  (`coletar_semp.com_a_tela`, ver o CLAUDE.md dele): na usina de coluna direta o nome do cadastro vira a coluna do BD pela
  aba Equipamentos; nome que não vira coluna fica de fora, com aviso.
- **Fica no código, de propósito**: os apelidos por nome (`PV_NOME_API_ALIAS`/`PV_ALIAS_CODIGO`: Sete Lagoa e União), que
  o resto do código usa com o nome da API — trocar por ponte mudaria o nome interno dessas usinas. A tela os mostra.
- **O Nexus lê a cascata da Análise da usina pela ponte (01/12/2026)**: a Visão do gestor do Nexus (Usinas 360°) detalha o "Ofensor não mapeado" no clique com `GET /api/cascata?usina=&ano=&mes=` pela chave `X-Nexus-Leitura` (`leitura_nexus._GET_EXATO`, só o caminho exato; o resto do Painel NOC segue fora da ponte, `force`/`run` seguem negados e o pedido do Nexus não abre a API PV). Sem isto a ponte levava 403 e o Nexus dizia "a Análise da usina não respondeu agora (a plataforma respondeu 403)". Prova: `tests/test_leitura_nexus.py::test_a_cascata_da_analise_passa_so_pelo_caminho_exato`.
- **O técnico vê a usina da Sala no Nexus (29/12/2026)**: a tela da usina da Visão do técnico (Nexus, `nexus/torres/tecnico/usina_hoje.py`) mostra a potência de hoje contra a irradiância, inversor por inversor e as quedas do mês (Levi: "seria interessante eles conseguirem ver a visão de Usina da Sala de Controle"). Lê pela chave `X-Nexus-Leitura` `GET /api/sala/curva-dia` e `GET /api/painel/falhas/mural` (`leitura_nexus._GET_EXATO`, só o caminho exato; as duas só leem arquivo) e a análise da estação, que já passava. **As contas da aba Usina (`templates/_sala_usina.html`: `somaUsina`, `faixas`, `defeito`, `solDe`, `solServe`, `kwhDaCurva`) têm cópia em Python lá**: mudou aqui, muda lá no mesmo trabalho. Sem a rota liberada o Nexus só não mostra os blocos. Prova: `tests/test_leitura_nexus.py::test_a_usina_da_sala_passa_so_pelo_caminho_exato`.
- **O Nexus lê o histórico desta plataforma pela ponte (09/12/2026)**: a aba Atualizações do Início do Nexus lia só o git do Nexus (Levi: "eu fiz várias coisas de performance e não está aparecendo"). `GET /api/atualizacoes` (`_atualizacoes_git`, cache de 10 min) devolve o git log dos últimos 400 dias desta pasta, com a lista FECHADA de campos `sha, em, assunto, corpo, autor, pais` (o que o repositório público já mostra), e só pela chave `X-Nexus-Leitura` no caminho exato (`leitura_nexus._GET_EXATO`) ou com sessão. O Nexus mistura com o dele e marca "Performance" (`nexus/casca/versao.py`). Mudou o formato aqui, muda lá. Prova: `tests/test_atualizacoes_para_o_nexus_09_12.py`.
- **O Nexus lê o De-para pela ponte (13/11/2026)**: Levi, "o equipamentos das usinas tem que ser junto do de para de
  equipamentos, pois um complementa o outro". O Nexus mostra o De-para numa aba de Base → Equipamentos das usinas, e
  lê `/api/admin/de-para` e `/api/admin/de-para/usina` pela chave `X-Nexus-Leitura` (`leitura_nexus._GET_EXATO`).
  Vale só o caminho exato: o resto da administração do de-para, o Modo de-para do Tempo real, segue fora. O `/decidir`
  é POST e a ponte recusa; o `/sugerir` abre a API PV e recusa o pedido do Nexus. No `/usina`, a trava da API PV
  vale, então nada abre a API PV na hora. Quem decide o par continua sendo esta tela (o editor), aberta pelo Nexus
  numa janela. Prova: `tests/test_leitura_nexus.py::test_a_ponte_le_o_de_para_e_nao_grava`.
- `DEPARA_TELA=0` desliga numa máquina; os testes rodam desligados (`conftest._depara_desligado_por_padrao`). Testes:
  `tests/test_depara_equipamentos.py`.

## Estrutura do Nexus no lugar da aba Equipamentos (13/10/2026)

**Desde 27/11/2026, SÓ o Nexus: a aba Equipamentos não é mais lida** (Levi: "NÃO PODE EXISTIR ABA ANTIGA, TUDO TEM QUE
SER NOVO E INTERLIGAR"; "Resolva"). O Nexus publica no mesmo livro a **visão total** (`aba_equipamentos_total`): o mesmo
formato, de TODAS as usinas com estrutura nele, marcadas ou não, sem comparar com a aba. Com ela inteira (pelo menos
`estrutura_nexus.TOTAL_MIN_LINHAS` = 1.500 linhas; a de 27/11 tem 2.662 de 141 usinas), o `_equipamentos_df` devolve
`estrutura_nexus.so_nexus_df(total)` e a aba nem é aberta; os quatro leitores abaixo saem dela. Vazia, curta ou ilegível
sem cópia (o leitor é outro `cobertura.Decisoes`, `estrutura_nexus_total.json` do cache), vale o caminho de antes (a aba
com as marcadas por cima). `ESTRUTURA_FONTE=aba` volta ao de antes numa máquina; `/api/estrutura-nexus` e o
`_EN_ESTADO["fonte"]` dizem qual valeu. A grafia que só a aba sabia vai fixa no código (`GRAFIAS_FIXAS`: a Assis Skid 1
de espaço duplo, como a API PV manda; `FRACTTAL_FIXO`: Belo Jardim, Matões 2, Timon 1 e 2 como o Fracttal escreve),
copiada da aba uma vez. Antes da virada o Nexus migrou para ele o que só a aba tinha (`nexus/cadastro/CLAUDE.md`, "A
migração única da aba"). **Prova, valor a valor** (o cadastro carregado pelos dois caminhos com o banco real,
`r158_cadastro_antigo_x_novo.py`): nenhuma chave com inversor some (Aruanã (56) → Aruanã e Segredo 1.2 a 1.5 (643) →
(889) a (892) trocam de nome para o que a API PV manda; União → UNI, pelo `PV_ALIAS_CODIGO`); mudam só os valores que o
Nexus tem diferentes da aba (Ipixuna 2: 164 → 177 strings, o 2.13 com 13; Indaiatuba 1: 216 → 212; Rodrigues 2.1 e 2.3:
57 → 68 e 27 → 34, com o kWp da regra pela potência contratual). Prova: `tests/test_cadastro_so_nexus_27_11.py`.
O que segue abaixo é o caminho de antes (a reserva).

Levi, com a tela Base > Equipamentos das usinas pronta no Nexus: "pode fazer todas as fases! vamos pra cima!". O Nexus
publica a visão `nexus_estrutura_usina · aba_equipamentos` (o formato da aba Equipamentos, com os IDs do Nexus no fim) das
chaves que o Levi marcou "no lugar da aba". Aqui (`estrutura_nexus.py`), **toda leitura da aba** passa por
`_equipamentos_df()`: a aba do BD_Performance com as linhas de UFV, UG e inversor dessas chaves trocadas pelas da visão
(chave efetiva = "Usina Supervisório" ou, sem ela, "Usina", o `us` do `load_equipamentos`). São quatro leitores: o
`load_equipamentos` (ESPERADO, ESPERADO_INV, EQUIP_NAMES, USINA_DISPLAY, FULL_OM, STRING_BOX, POWER_* e, desde 20/10/2026,
FRAC_COD_INV, FRAC_COD_INV_DISP, FRAC_COD_CAB e EQUIP_PARENTE), o `_frac_fractall_map`, o `_disp_equip_linhas` e o
cadastro das Falhas (`falhas_job.cadastro_da_aba`, desde 20/10/2026). Até 20/10 este parágrafo dizia "nenhum outro lê a
aba", e estava errado: o `falhas_job.montar` fazia o próprio `pd.read_excel` e as strings e o kWp do Nexus não chegavam
ao kWp da string das Falhas. Agora o `pd.read_excel(... "Equipamentos")` mora só em `_aba_equipamentos_df` (o
`tests/test_modo_depara_backend.py` prende a montagem das Falhas no `_equipamentos_df`).
- Leitura: o mesmo `cobertura.Decisoes` do de-para (cópia de 60 s, a última boa em `estrutura_nexus.json` do cache),
  criado no 1º uso (o `load_equipamentos` roda no import, antes do `cobertura`). Livro que não existe, vazio ou
  ilegível sem cópia = a aba inteira, como antes.
- Recarga: o `maybe_reload_equipamentos` (o vigia do web a cada 60 s e o ciclo do worker) relê o cadastro quando a
  impressão da visão (`estrutura_nexus.marca`) muda, mesmo com o BD parado; a carga zera a cópia de 12 h do mapa do
  "Usina Fractall" e da disponibilidade. O log da carga diz "Nexus: N chave(s) no lugar da aba (M linhas da aba trocadas)".
- `GET /api/estrutura-nexus` (com login): ligado, as chaves (inversores e strings de cada uma), as linhas trocadas, quando
  o cadastro carregou e se a visão mudou desde então.
- **A grafia da chave é a da aba** (`estrutura_nexus.herda_grafia`, 20/10/2026): a troca compara as chaves pelo `texto()`
  (espaços juntados), e a linha da visão HERDA a "Usina Supervisório" e a "Usina" como a aba as escreve quando o texto bate.
  O caso: a aba e a API PV escrevem "Assis Chateaubriand  Skid 1 (79)" (espaço duplo) e o Nexus grava com o `texto()`;
  marcada no lugar da aba, a visão entrava com a grafia do Nexus, o `load_equipamentos` guardava a chave de espaço único e
  o `build_summary` (que procura pela grafia exata da API) deixava a usina sem esperadas, kWp, nome de exibição e Full O&M,
  sem aviso nenhum. Chave que a aba não tem fica como o Nexus escreve. Prova: `tests/test_estrutura_nexus.py`
  (`test_a_chave_com_espaco_duplo_herda_a_grafia_da_aba`, pela chave da API tudo segue preenchido depois de marcada).
- **O "Usina Fractall" também herda a grafia da aba** (`grafias_fracttal`, 2ª revisão final de 21/10/2026), pela MESMA
  chave e quando o `texto()` bate (só os espaços): o `_frac_usina_ent` (e o `_frac_depara_falha`) procura a usina no índice
  de code-base pela description EXATA do Fracttal, e a Belo Jardim ("Thopen - Belo Jardim  1 - PE", espaço duplo na aba,
  no Fracttal e nas Ligações) marcada com o nome de espaços juntados ia de {cb: BJD100, site: 46256021} para None: sem o
  badge de OS abertas, sem as OS no Diagnóstico e no drill, a cascata de queda (h_rede/h_equip) em 0 e sem a estação pelo
  code-base. O Nexus passou a escrever o nome como as Ligações o têm, e o acento diferente ele mesmo acusa (a chave não
  marca). Outras três da aba têm espaço irregular no nome do Fracttal (Matões 2, Timon 1 e 2). Prova:
  `tests/test_estrutura_nexus.py::test_belo_jardim_o_nome_do_fracttal_herda_a_grafia_da_aba_e_segue_no_fracttal`.
- `ESTRUTURA_NEXUS=0` desliga numa máquina; os testes rodam desligados (o conftest põe `ESTRUTURA_NEXUS=0`) e o
  `tests/test_estrutura_nexus.py` liga e dubla a visão. O gêmeo faz o mesmo em `gemeo/gemeo/ingest/cadastro.py`
  (`sobrepor_nexus`, com a mesma herança da grafia, a da chave e a do "Usina Fractall"; a versão do cadastro leva o
  `updated_at` do livro), o coletor no
  `load_name_mapping` (desligado por padrão, ver o CLAUDE.md dele; **a herança da grafia NÃO está lá**: o repositório do
  coletor tem trabalho de outra sessão sem commit, e quem ligar o `load_name_mapping` tem de pôr a mesma regra antes) e o
  Nexus nas Ligações. A regra é a mesma nos quatro.
- **Prova (13/10/2026):** a Altair (6 chaves, 46 linhas na visão) montada no Nexus pelo "Trazer da aba", com a aba real:
  os 13 mapas do cadastro iguais com e sem a visão (só a UFV difere em 5e-12 kWp, fórmula da aba × potência real do
  Registro mestre). No teste, a usina igual à aba não muda nenhum mapa e a esperada acompanha o Nexus quando muda.

## Modo de-para (20/10/2026)

- **10/11/2026, três pedidos do Levi no print da Nova Londrina 1** (`static/depara_tabela.js`, prova em
  `tests/test_depara_tabela_telas.py::test_supervisorio_em_coluna_propria_inversor_digitavel_e_desconsiderar_o_repetido`):
  (1) "quando repete o inversor é pq muitas vezes foi substituído, tem que ter o botão 'desconsiderar o equipamento'": o
  equipamento que repete na fonte (mesmo nome do supervisório, como os dois "INVERSOR02") ganha o botão em cada linha,
  com ou sem pendência; é o antigo "deixar de fora" (não vai no pedido, o Nexus não mexe nele), agora com esse nome e a
  situação "desconsiderado". **Gravado desde 10/11/2026** ("faça o desconsiderar ficar gravado"): o clique grava na hora
  no estado da plataforma (`depara_desconsiderados`, chave `fonte|plant_id|id do inversor na fonte`, com nome, usina,
  quem e quando; rotas `GET /api/admin/de-para/desconsiderados` e `POST /api/admin/de-para/desconsiderar`), e na
  abertura seguinte o equipamento volta desconsiderado sem contar como mexido; o "desfazer" tira. Não vai ao livro do
  de-para. Grava quem grava o de-para (`grava_admin`).
- **10/12/2026, o desconsiderado vale no tempo real e no Nexus** (Levi, prints da Segredo: "Quando tiver inversores sem
  par deve ter a opção de ignorar"; "Inversor 3.4 tem dois na fonte porém eu não consigo escolher qual eu quero
  visualizar, acaba ficando ligado em dois"). Na Segredo 1.3 a API PV lista dois INVERSOR04: o 365073 (nº de série
  `A2342902158@1787587001`, o "@" é a marca do SUBSTITUÍDO, 24/08/2026) e o 391033 (o novo); os dois ligavam pelo nome.
  Agora, **só na conta principal (`pv`)**: `_dp_desconsiderados()` (memo pela data do `ufv_state.json`, olhada no máximo
  a cada 10 s; a rota zera na gravação) e `_dp_desc_ids(pid)`; `_pv_dia_do_inversor` tira as leituras desconsideradas
  (cobre a linha da usina, as curvas, o PR) e o drill `_pv_plant_inversores_busca` tira leitura e dispositivo. O editor
  `/api/admin/de-para/usina` (fonte `pv`) diz por linha `desconsiderado` e `substituido` (esn com "@", do
  `_pv_devs_cache`), na usina `desconsidera: true` (o Nexus oferece o botão), e mantém o desconsiderado na lista para o
  "Desfazer". O Nexus grava pela rota de sempre (`/api/admin/de-para/desconsiderar`, pela sessão do passe; gestor é 403,
  como no decidir). Conta oem@ e scadaGridco seguem como antes. Prova: `tests/test_depara_desconsiderar_tempo_real.py`.
- **10/12/2026, a conta oem@ segue o nome que a Sala usa** (Levi, União 1 e 2: "Fui tirar a chave do supervisório UNI
  [...] a ligação ainda continuou ligada ao uni, modelo antigo. Ao excluir a fonte UNI tem que desfazer os de-para na
  ligação dos inversores tbm"). Desde 26/10/2026 a API manda o nome dos inversores dessa conta ("UG1 INVERSOR01".."UG2
  INVERSOR06" na União) e o drill nomeia por ele; o editor seguia no de-para em código ("UNI_Inv_1.1") e punha esses
  nomes como alvo, e o cartão do Nexus dizia "12 de 12 ligados" ao lado do aviso "12 de 12 sem esperadas" (a Sala nunca
  usou o código ali). Tirar a chave do cadastro não mudava nada no cartão. Agora: (1) o editor da conta oem@ segue a
  ordem do drill: o decidido na tela, o nome da API (`nome_api`, só o guardado: `_dp_nomes_api(pid, rede=False)`; origem
  `nome` se casa com o cadastro, `sem` se não), o código, a ordem do cadastro. Só o código e a ordem entram como alvo
  fora do cadastro: o decidido para um nome que saiu do cadastro (a chave desligada) fica sem par, à vista para ligar de
  novo. (2) **O decidido para a fonte da conta oem@ vale na Sala** (`_pv_inv_da_tela` lê `_DP_OEM` na usina oem@, `pv` na
  conta principal): antes só o da conta principal ia por cima do nome da API, e a ligação feita no Nexus na União não
  chegaria à Sala. Os decididos que já existiam (Araputanga e Sete Lagoas, INVERSOR01..10) são iguais ao nome da API:
  nada muda nelas. Prova: `tests/test_depara_oem_nome_da_api.py`.
- **10/12/2026, caixa de junção não é inversor no editor**: sem a leitura de hoje (Segredo 1.3/1.4/1.5 sem dados), o
  editor caía no plant_devices e listava tudo que tinha "inv" no nome OU nome vazio, e as combiners (COMBINER, sem nome)
  viravam "id 753 (sem nome na fonte)" sem par. Com o tipo do dispositivo em memória (`_dp_dispositivos`), só INVERTER;
  sem ele, a régua do nome de antes. (2) "Tire essas setas de cima e baixo para as strings": o campo virou texto numérico
  (`inputmode="numeric"`, 2 dígitos). (3) "A coluna do nome do inversor do supervisório tem que ter uma coluna própria aí
  a coluna inversor é digitável": a 1ª coluna é o Supervisório (o nome que a fonte manda e o id), a 2ª é o Inversor,
  campo de texto que vem preenchido (o do cadastro, senão o do Fracttal ligado) e vai no Salvar como `nome` quando
  editado (`s.nome`, também conta como mexido). A tabela tem 10 colunas.

Levi, com o protótipo aprovado: "Boa, é isso mesmo. Implementa no tempo real e adapta na base o de-para para ficar nesse
padrão de tabela e apresentar uma usina por linha". No Tempo real (fontes da API PV, só admin) e na Base · De-para de
equipamentos, a tela liga cada inversor da fonte ao ativo do Fracttal, à cabine (sempre a CABN: "foque em cabine") e à
usina do Registro mestre, com as strings corretas e o kWp pela regra do Levi. **Quem grava é o Nexus** (a estrutura das
usinas, `/t/base/equipamentos/depara/salvar`, que também marca a chave "no lugar da aba"); a ponte da fonte segue no
`POST /api/admin/de-para/decidir` daqui. Esta seção tem o lado de **backend** da plataforma (o que ela lê para a tela e os
leitores do cadastro que passam a seguir o que o Nexus grava) e, no fim, **as telas** (o componente, o Tempo real e a Base).

- **Leitores (fase 0, sem mudar número com a visão vazia)**:
  - as Falhas leem o cadastro pelo `_equipamentos_df` (`falhas_job.cadastro_da_aba`). Prova (20/10, aba real do espelho e
    da cópia de 11:41): CAD_INV 2.183, CAD_UFV 146, CLIENTE_DE 146 e CAD_INV_DISP 2.183 iguais valor a valor, lidos direto
    e pelo caminho novo; o teste refaz a prova com a aba que o `import app` leu;
  - a visão do Nexus ganhou **"Código Fracttal"** no fim (`estrutura_nexus.CAB`; na linha do inversor e na da UG). O
    `load_equipamentos` monta `FRAC_COD_INV {chave: {nrm(equip_sup) e nrm(Equipamento): código}}`, `FRAC_COD_INV_DISP
    {nrm(Usina): {nrm(Equipamento): código}}` (os chamadores do `_frac_inv_code` passam o nome de exibição), `FRAC_COD_CAB
    {chave: {N da UG: código da CABN}}` e `EQUIP_PARENTE {chave: {equip_sup: "UG 02"}}`; a aba não tem a coluna, então
    sem o Nexus os três FRAC_COD ficam vazios. Os quatro passam pelo `_aplica_alias_api_cadastro` como os outros mapas;
  - `_frac_inv_code`: o código **gravado** primeiro (`_frac_cod_gravado`), o derivado do nome depois. O caso: na Pharma
    II o derivado dá THPN-PHS200-INVR1.1 (a "Usina Fractall" da aba é a árvore de antes de 22/09) e o Fracttal de hoje
    tem THPN-PHS100-INVR2.1.
- **Rotas novas (só leitura, só admin: moram debaixo de `/api/admin`)**, a regra pura em `depara_fracttal.py`:
  - `GET /api/admin/de-para/fracttal/usinas` → `{usinas: [{codigo, nome, cliente, usina_id, cabines: [{codigo, nome}],
    fonte}], fonte: "foto", lido_em, foto_em, carregando}`;
  - `GET /api/admin/de-para/fracttal/arvore?codigo=` (aceita o código-base: ITA100 acha THOPEN-ITA100; ambíguo, como o
    IPX100 da 2C e da Thopen, não acha) → `{codigo, nome, cliente, usina_id, cabines: [{codigo, nome, inversores:
    [{codigo, nome, descricao, cabine_por}]}], sem_cabine, fonte: "foto"|"fracttal", lido_em, foto_em, fora_da_foto,
    pendente, aviso?}`;
  - `GET /api/admin/de-para/registro` → `{usinas: [{usina_id, codigo, nome, status, kwp, kwp_de, cliente}], lido_em}`.
  - Sem leitura nenhuma do banco ainda nesta máquina: 503 com `carregando`.
  - `GET /api/admin/de-para/cadastro` (20/10, da memória, nada à rede) → `{chaves: [{chave, exibicao, inversores: [{esup,
    nome, esp, kwp, ug}]}], carregado_em}`: as chaves do cadastro DESTA plataforma (o ESPERADO: a aba com as chaves do
    Nexus por cima), sem os apelidos do nome da API ("Sete Lagoa"). A tela usa para quatro coisas: oferecer a chave da aba
    que o Nexus ainda não tem (a "Coração 2 (112)"), mostrar o inversor da chave que não leu agora, mandar ao Nexus o nome
    do cadastro de cada inversor (e conhecer o que ele vai semear da aba para a conta do kWp) e saber que a chave escolhida
    não está na aba nem no Nexus (pendência: o Nexus a recusa).
  - **`POST /api/admin/de-para/decidir`** (a ponte, que já existia) aceita a chave na grafia do Nexus e grava a do cadastro
    (pelo `texto()`, quando é uma só: "Assis Chateaubriand Skid 1 (79)" → "Assis Chateaubriand  Skid 1 (79)", a que a fonte
    procura) e, com a chave fora do ESPERADO, relê a visão do Nexus AGORA (`_en_leitor().linhas(forcar=True)` +
    `maybe_reload_equipamentos`) antes de recusar (`_dp_alvo_no_cadastro`): a ponte vem segundos depois do salvar do Nexus,
    e a chave que só existe lá dava 400 "não está no cadastro" sempre, até o vigia de 60 s.
  - **`/api/eu`** ganhou `grava_admin` = abre a administração e não é gestor (o perfil do passe). O gestor que é admin do
    Nexus abre (lê) e não grava: no Modo de-para o Nexus gravava a estrutura e a ponte levava 403, gravação pela metade.
- **De onde vem**: a árvore é a dimensão de equipamento do Nexus (`nexus_equipamentos · dim_equipamento`, a FOTO dos
  ativos de 22/09; cópia de 3 h, a última boa em `depara_dim_equipamento.json` do cache); o Registro é o `cadastro_nexus ·
  usinas` (10 min, `depara_registro_usinas.json`), só as colunas que não são sensíveis, e o cliente pelo `clientes`. A
  leitura do banco vai numa thread (`LivroEmFundo`, sobre os `vencida`/`sem_rede` do `cobertura.Decisoes`): com cópia, o
  pedido sai na hora; sem nenhuma, espera a 1ª leitura até 20 s; banco fora e sem cópia, não prende os seguintes por 60 s.
  A indexação da foto (22,5 mil membros, ~0,15 s) é uma vez por leitura, e só para esta tela: a tradução do código dos
  trackers usa os `depara_fracttal.codigos`, sem a árvore (28/12/2026).
  **O ativo que trocou de código no Fracttal entra uma vez** (25/12/2026: o PCM trocou 11,5 mil, de 70 usinas): a dimensão
  guarda o antigo e o de hoje, e a coluna `equipamento_atual_id` diz qual vale; a `Foto` tira o antigo da árvore, os
  `codigos` o tiram dos prefixos, e o `achar` da usina ainda aceita o código que ela já teve (`Foto.antigos`).
- **A árvore**: o inversor cai na CABN **subindo pelo `pai_id`** (Itajá: INVR1.1 → QGBT1 → SKID1 → CABN1; na Altair os 40
  inversores caem na CABN1, a cabine é uma só); sem pai até uma cabine, pelo número do código (INVR2.x → a CABN2 da usina,
  se houver uma; `cabine_por: "codigo"`); sem os dois, `sem_cabine` (a Qair Cascavel, INVR → PECN → USINA: 187). O nome
  sai **do código** ("Inversor 2.1", "Cabine 2"), nunca da descrição: 2.380 das 2.477 descrições trazem marca e modelo, e o
  número tirado delas acertaria 39 de 1.743 (o "1" do "H1"). Medido na foto de 20/10: 2.477 inversores, 2.217 pelo pai, 39
  pelo código, 221 sem cabine; 147 usinas (144 da foto + THPN-PHS100, APOL-GVT200 e APOL-RDP100, que só existem pelos
  códigos que o PCM gravou).
- **Fora da foto** (a raiz não está na foto, ou alguma cabine/inversor entrou só pelo código: a Pharmas refeita como
  THPN-PHS100 com CABN2/3/4, a Apolo, a Faro): a rota devolve a árvore da foto **já**, com `pendente: true`, e a
  `BuscaFracttal` lê no próprio Fracttal em fundo (`items/{código}` e `items/?location_code=` de pai em pai, só pelos
  locais; 1 pedido por segundo, uma usina de cada vez, numa thread; a cota de 200/min é da empresa) e guarda 7 dias em
  `depara_fracttal_arvores.json`. O próximo pedido sai com `fonte: "fracttal"`, e a lista de usinas passa a levar a lida
  por cima da foto. Filtro que o Fracttal ignora (devolve o catálogo inteiro, 23 mil) falha alto; árvore de mais de 150
  pedidos também. Sem `FRACTTAL_CLIENT_ID` nesta máquina, nada vai ao Fracttal e a resposta leva o `aviso`.
- **kWp do Registro** (decisão 3 do Levi, alterada em 20/10: "onde não tem potência real, vai usar potência contratual"):
  `potencia_real` × 1.000 (`kwp_de: "real"`); vazia, zero ou ilegível (o "0,,643" da Rodrigues II) → `potencia_contratual`
  × 1.000 (`"contratual"`); sem as duas, `kwp` vazio. No banco de 20/10: 190 real, 68 contratual, 0 sem as duas.
- **`inv_resumo` nas linhas das contas da API PV** (`/api/data`, `/api/semp/data`, `/api/alveslima/data`,
  `/api/2capi/data`): `[{id, nome_api, nome, ativas, total, esp, sem_visao, esup?}]`, montado no `build_summary` com o que o ciclo
  já leu (`_pv_inv_resumo`; o nome pelo mesmo caminho sem rede do `_pv_inv_sem_esperadas`, agora `_pv_nomes_sem_rede`):
  é o que dá ao modo uma linha por inversor de TODAS as usinas da fonte sem abrir o drill de cada uma (pago na hora).
  `ativas` = None no inversor sem visão ou em rampa, 0 no desligado por potência (como o drill); `esp` = as esperadas do
  CADASTRO, sem os descontos da leitura. Tamanho estimado sobre o snapshot de 20/10 (as 120 linhas da `pv` com um resumo
  por inversor, nomes da cópia das Falhas): `/api/data` 83 → 191 KB; com o gzip, que é o que trafega, 7,5 → 14,7 KB.
  **`esup` (26/10/2026), só na conta oem@** (semp, alveslima, 2capi): o Equipamento Supervisório do cadastro, na grafia
  dele, pelo de-para POR ID da plataforma (`_pv_inv_esup_por_id` sobre o `_pv_inv_nomes_de`: o PV_INV_NOMES com as
  decisões da tela De-para por cima), só quando casa com o cadastro da chave; com ele, `nome` e `esp` são os desse
  inversor do cadastro, e o `nome_api` segue o da fonte. Caso: a União (18772125) passou a vir com o nome da fonte
  ("UG1 INVERSOR01".., que vence o de-para por id no `_pv_nomes_sem_rede` porque o nome guardado vem antes), e nenhum
  casava com o "UNI_Inv_1.1".. da chave "UNI" (dado do servidor em 26/10: `inv_sem_esp` 12, `esp` vazio nos 12).
- **Drill da API PV** (`/api/plant/<id>` e o da 2C pela `owen`): por inversor, `nome_fracttal` ("Inversor N.M" do código
  gravado) e `cabine` ("Cabine N"), só quando houver (`_dp_rotulos_fracttal`). O `nome` NÃO muda (decisão 5 do Levi): é a
  chave dos tickets, do padrão de 30 dias, das OS e a coluna do BD. A `cabine` só sai quando a UG do inversor ("Equipamento
  Parente") tem a CABN GRAVADA (`FRAC_COD_CAB`, procurado na chave e no nome de exibição da usina, porque a UG mora na chave
  da UFV): até a revisão de 20/10 ela vinha do "Equipamento Parente" da aba para a frota inteira, sem ninguém usar o modo,
  e onde a UG da aba é o SKID (294 inversores, a Altair entre eles: UG 01 a 05 debaixo de uma CABN1 só) o drill de todo
  mundo passava a dizer "Cabine 3" para um SKID. Sem a CABN gravada, o drill fica como era (a cabine do nome).
- **Quem alcança** (`leitura_nexus.py`): a chave da ponte não alcança nada disto (fora de `permitido`;
  `ADMIN_DAS_PAGINAS` diz ao teste das páginas que é de propósito) e o `decidir` está nas `GRAVACOES`; o gestor admin do
  Nexus lê pelo `_GET_GESTOR` ("/api/admin/de-para") e não grava. Nenhuma das rotas chama a API PV nem a SunOp.
- **Coletor e gêmeo**: o gêmeo lê a visão por nome de coluna e não usa o código (`gemeo/tests/test_ingest_cadastro.py`
  prova que a coluna a mais não muda o cadastro) e herda a grafia da aba na chave, como aqui. O coletor (`load_name_mapping`,
  desligado por padrão) converte a visão para o cabeçalho da aba e descarta a coluna nova; NÃO foi editado (há trabalho de
  outra sessão sem commit naquele repositório) e faltam lá duas coisas antes de ligar o `load_name_mapping`: registrar no
  CLAUDE.md dele a coluna "Código Fracttal" e pôr a herança da grafia da chave (a Assis Skid 1 de espaço duplo).
- Testes: `tests/test_modo_depara_backend.py` (as Falhas pelo `_equipamentos_df` com a aba real, o código gravado vence o
  derivado, a árvore da Itajá pela foto e da Pharmas pelo código e pelo Fracttal dublado, o Registro, o leitor em fundo, o
  `inv_resumo` sem API PV, o drill e a cabine só com a CABN gravada, o `grava_admin` do gestor, a ponte que relê a visão e
  aceita a grafia do Nexus, a rota do cadastro); `tests/test_estrutura_nexus.py` (os quatro mapas novos entram na prova
  "igual à aba"; a Assis Skid 1 de espaço duplo segue com o cadastro inteiro pela chave da API depois de marcada);
  `tests/test_leitura_nexus.py` (a ponte não alcança, o gestor lê).
- **`chave_cadastro` na linha das contas da API PV** (`_pv_chave_da_linha`, no `build_summary`): a chave do cadastro a que
  a linha liga HOJE (o nome por dentro depois da ponte; nos apelidos do código, a chave de verdade: "Sete Lagoa" → "Sete
  Lagoas", "União" → "UNI"). Sem ligação (a Itaja 1 (228)), a linha não leva o campo. É com ela que a tela pede ao Nexus o
  estado e decide se precisa gravar a ponte.

### As telas (20/10/2026)

- **O componente** `static/depara_tabela.js` (`window.DeparaTabela`): a tabela do protótipo aprovado, a MESMA nas duas telas
  (uma linha por inversor agrupada pela usina da fonte; Inversor · Com corrente agora · Strings corretas · Usina no
  Registro mestre · kWp do inversor · Usina no Fracttal · Cabine · Inversor no Fracttal · Situação; tracejado = sugestão,
  cheio = conferido; Conferido e desfazer por linha, "conferir todos os sugeridos", a barra fixa no rodapé com Salvar). A
  regra pura (sugestões, conta do kWp) fica em `DeparaTabela.regras` e os testes a rodam no node. Lê: as linhas da tabela
  da fonte (`inv_resumo` + `chave_cadastro`, nada novo à API PV), `/api/admin/de-para/fracttal/usinas|arvore|registro|cadastro`,
  a "Usina Fractall" da aba (`/api/os-creator/fractall-usinas`), o `/api/eu` e o estado do Nexus.
- **Quem grava** (revisão de 20/10): o `grava_admin` do `/api/eu`. Sem ele (o gestor que é admin do Nexus), a tabela abre só
  de leitura, com o motivo nas fontes e na barra, e o Salvar não sai; no Tempo real o botão nem aparece (`_dpPode` pede
  `RD.gravaAdmin`): o gestor confere na Base.
- **A chave é comparada pela forma normalizada** (`nk` = o `texto()` do Nexus, espaços juntados): a "Assis Chateaubriand
  Skid 1 (79)" da aba (espaço duplo) e a do Nexus (único) são UMA chave na lista, na conta e no "já está no Nexus". Pela
  igualdade exata a tela somava os inversores do Nexus e os da tela como membros diferentes (no ensaio da Itajá, 216,3 kWp no
  lugar de 324,5) e pulava a ponte. Ao Nexus vai a grafia DELE (`chaveParaNexus`); à ponte, a do cadastro da plataforma.
- **As opções de chave** são a de hoje, as do Nexus para a usina do Registro e as do cadastro da plataforma (a rota
  `/cadastro`) com o mesmo nome-base e o mesmo número da planta ("Coração 2" → "Coração 2 (112)", marcada "da aba
  Equipamentos"). A sugestão automática segue a de antes (a de hoje, ou a do Nexus com o mesmo número). **A "Nova chave"
  (o nome que a fonte manda, fora da aba) saiu** (2ª revisão final, 21/10/2026): ela nunca vale no lugar da aba (os leitores
  não a conhecem), o Nexus a gravava como a chave da usina e prendia nela os códigos do Fracttal (na Pharma 3 (851),
  escolhida a "Pharma 3 (851)" e depois a "Pharma 3" da aba, as 6 linhas ficavam "já está no Inversor 1.m (Pharma 3 (851))
  no Nexus" para sempre), e o Nexus agora a recusa. A planta sem opção nenhuma (Itaja 1 e 2 (228/229), Pharma 3 e 4
  (851/852) de hoje, quando o cadastro não tem a chave do número) fica em "falta a chave do cadastro: esta planta não tem
  chave na aba Equipamentos nem no Nexus (ligue a chave na Base > Equipamentos das usinas)"; a chave escolhida que não está
  na aba nem no Nexus é pendência com o porquê.
- **Os inversores sem leitura agora**: o `inv_resumo` só traz quem leu no ciclo; o inversor da chave escolhida que está no
  cadastro (ou no Nexus) e não leu vira uma linha "sem leitura agora", com as strings do cadastro, editáveis. Começa "de
  fora" (o Nexus não mexe nele) quando a sugestão não fecha — na Sapopema, os 2 parados sem strings; com tudo sugerido (o
  INVERSOR04 parado da Coração 2 → COR100-INVR2.4, 20 strings), vai como os outros, a conferir. "incluir" põe de volta.
  Troca de chave refaz essas linhas. Na `pv` de 20/10 (a bancada): 3 linhas, as da Ouro Branco 4 (773), cadastro com 7 e a
  API lendo 4. A linha de fora que o Nexus já tem segue na conta dele e mostra o kWp que ELE vai gravar (os 3 parados da Ouro
  Branco 4, com 17 strings no Nexus, vão de 145,2 a 133,7 junto com os outros), não "o de hoje".
  **Só entram quando TODAS as linhas da fonte casaram** com algum inversor da chave (`casamentoDe`: o cadastro pelo
  `cadDoInv`, o Nexus pelo `invNexus` ou o nome do cadastro da chave de hoje): aí os que sobram são de fato os que não
  leram. Com uma linha sem casar, nenhuma entra (não se sabe qual do cadastro ela é). Os dois casos, com print do Levi: a
  Pharma 3 (851) de 22/10 (a fonte só com o número, "INV-368373": 12 linhas para 6) e a "União 1 e 2" de 26/10 (a fonte com
  nome, "UG1 INVERSOR01", e a chave "UNI" com "UNI_Inv_1.1": 24 linhas para 12, o kWp dividido por 413 strings, 194,4 por
  inversor, e tudo "inversor repetido"). O conserto de 22/10 só cobria o "INV-<id>".
- **A linha solta** (`linhaSolta`, 26/10/2026): a linha da fonte que não casa com a chave **enquanto a chave ainda tem
  inversor sem linha** pode ser o mesmo equipamento com outro nome. Ela é pendência vermelha "o nome da fonte (“X”) não casa
  com o cadastro da chave “Y”: ligue os inversores no editor da ponte", não salva, fica fora da conta do kWp (a semente da
  aba já conta o inversor do cadastro; contada também, a União dividia por 413) e fora do "repetido". Com todos os da chave
  já casados, a linha que sobra é inversor a mais de verdade e vai como novo. Motivo: o salvar do Nexus acha o inversor
  pelo supervisório e, sem ele, pelo NOME; o pedido de 26/10 da União (supervisório "UG1 INVERSOR01", `nome` vazio) achava
  nenhum e ia criar um com o "Inversor N.M" do código, recusado (409) só por coincidir com o nome de um semeado da aba: com
  um código de outro número, nasceria um 2º inversor para o mesmo equipamento.
- **O inversor do cadastro para a linha da fonte** (`cadDoInv`, e o `invNexus` pelo mesmo nome): pelo `esup` do de-para por
  id (a conta oem@, ver `inv_resumo`) e depois pelo nome da fonte; em cada um, pelo Equipamento Supervisório e, sem ele, pelo
  nome do cadastro igual. A Pharma II manda "Inversor 1.1" e a aba e o Nexus têm a "Pharma 2" com INVERSOR01 =
  "Inversor 1.1": só pelo supervisório, a tela contava os 6 duas vezes no kWp (12 membros) e punha os 6 de novo como "sem
  leitura agora". Com o `esup`, a União liga os 12 ao cadastro (401322 = UNI_Inv_1.1, 401313 = UNI_Inv_2.1) e o pedido ao
  Nexus leva o supervisório e o nome do CADASTRO (o Nexus acha o que semeou da aba; nenhum inversor novo).
- **As strings corretas sugeridas**: do Nexus, senão do cadastro da chave, senão da LEITURA de agora. A da leitura é
  pendência "confira as strings: vieram da leitura de agora" até o Conferido DA LINHA (o "conferir todos" não as confere;
  digitar também resolve): 155 inversores da aba não têm Strings Ativas, e uma string parada na hora viraria "não esperada"
  para sempre e entraria na divisão do kWp. A troca de chave passa a sugestão da leitura às strings do cadastro da nova.
- **O nome do inversor no pedido** (`nome`): o do cadastro da chave escolhida para o Equipamento Supervisório (vazio quando
  não há). O inversor que o Nexus cria nasce com o "Equipamento" da aba, a coluna do BD (decisão 5), e não com o
  "Inversor N.M" do código: na Coração 2 a aba diz "Inversor 1.1" e o Fracttal INVR2.1. O inversor do Nexus é achado pela
  chave e pelo Equipamento Supervisório, e sem ele pelo nome do cadastro dentro da usina (o mesmo do salvar do Nexus).
- **O Nexus na mesma origem**: a tela roda dentro da moldura do Nexus (porta única), e o Nexus é a página de CIMA; o prefixo
  dele é o que vem antes do `/t/` no caminho dela (`/nexus/t/performance/tempo-real` → `/nexus`; na raiz, vazio), e o pedido
  leva o cookie `nexus_sessao` (caminho `/nexus`). Estado: `GET <prefixo>/t/base/equipamentos/depara/estado?chaves=A|B&usinas=93`
  (até 400 de cada num pedido só, abaixo de 7 KB de URL, desde 11/11/2026: em lotes de 50, um atrás do outro, a Base fazia
  3 pedidos para as ~150 chaves, e no servidor cada um custa a conferência da marca do livro no banco, 0,6 a 2,3 s; o Nexus
  de antes recusa mais de 50 com 400 e a tela volta aos lotes de 50; o Salvar segue em lotes de 50). **Fora da moldura não há Nexus**: a tela mostra e sugere, e o Salvar fica desligado dizendo
  "abra pelo Nexus". Na bancada, `window.GC_NEXUS_BASE` força o prefixo.
- **As sugestões** (contrato e `levantamento/cobertura.md`): usina do Fracttal pela "Usina Fractall" da aba, pelo código no
  nome, pelo nome-base com o número e pelas irmãs do mesmo código-base; vence a que casa mais ativos DIFERENTES pelo CÓDIGO
  N.M (o N.M do nome, ou o número da planta com o do inversor; diferentes desde 26/10/2026: a "União 1 e 2" tem o 2 no nome,
  e pelo número da planta os 12 caíam nos 6 INVR2.m, empatando com os 12 do N.M), e no empate a árvore mais nova — a Pharma II casa os 6 na
  THPN-PHS100 de hoje e também na PHS200 da foto, que não existe mais no Fracttal. Planta com rótulo de subusina
  ("Ceilandia 1.2 (90)", "Junco 2.1 (134)"): o número é o N do rótulo e o nome do cadastro vence o empate (lido como planta 2,
  a Ceilandia 1.2 ia para os INVR2.x: 33 erros). Registro: a usina da chave no Nexus, a do Fracttal, o código cheio, o fim do
  código (só se de UMA usina: o IPX100) e a irmã com o número da planta. Chave: a de hoje; senão a da usina do Registro com o
  mesmo número da planta ("Itaja 1 (228)" → "Itaja 1 (551)"); "Nova chave" (o nome da fonte) só por escolha. **Medido em
  20/10** sobre as cópias do banco e as 120 linhas da `pv` do levantamento: **839 de 841** inversores com o ativo que a
  plataforma já liga hoje (a sugestão do protótipo acertava 481); entrar no modo, ~100 ms de conta no node.
- **O kWp mostrado é o que o Nexus vai gravar**, com a conta DELE (`contaKwp`, a mesma regra do salvar do Nexus):
  - o kWp da usina é o do estado do Nexus (`kwp`/`kwp_de` do GET, o Registro com que ele calcula); a cópia do Registro da
    plataforma (`/registro`, 10 min) só vale sem o Nexus e no rótulo da lista. As duas diferentes: a faixa diz "a cópia desta
    tela diz X; o Nexus grava com Y: vale o do Nexus" (no ensaio da Itajá com 2.700 no Nexus e 2.596 na cópia, a tela
    mostrava 324,5 "igual ao de hoje" e o Nexus gravava 337,5);
  - a usina INTEIRA do Registro no Nexus (todas as chaves dela), com as usinas que vão no Salvar por cima e a própria linha;
    a chave que o Nexus ainda não tem entra como ele a vai semear da aba antes do remendo (todos os inversores do cadastro
    dela, com as strings e o kWp da aba): a Coração 2 (112) dá 3.250 ÷ 80 × 20 = 812,5, com "250,0 → 812,5" na linha (o
    Registro de 3.250 é só o da Coração 1, e a regra vale assim: decisão do Levi, "aplica direto");
  - o inversor vivo sem strings corretas fica com o kWp de antes, e ele sai do Registro ANTES de dividir pelos que têm
    strings (a soma da usina continua o Registro: na Sapopema, 3.196 − 2 × 159,8 ÷ 288 strings = 159,8 nos 18; antes, 3.515,6,
    +10%); se os de antes já somam o Registro, a usina fica com a pendência e o Nexus a recusaria;
  - sem potência no Registro (nem real nem contratual), ninguém muda: "fica o de antes" (0 ou vazio NUNCA por cima de dado);
  - **a chave irmã** (2ª revisão final, 21/10/2026): outra planta da tela na MESMA usina do Registro, com uma chave da aba
    que o Nexus ainda não tem, vai no mesmo Salvar ou nenhuma das duas vai (pendência "a chave X (de Y) também é desta usina
    do Registro e ainda não está no Nexus: confira e salve as duas juntas", `irmaFora`, calculada com o que vai no Salvar).
    A Coração 2 salva sozinha dividia os 3.250 do Registro só pelas 80 strings dela (812,5 por inversor) e, com a Coração 1
    (111) seguindo pela aba, a usina somaria 6.500 nos leitores; juntas, 3.250 ÷ 320 × 20 = 203,125. Conta também a irmã
    SEM chave escolhida que tem, entre as opções, uma chave da aba fora do Nexus (revisão do acerto final, 21/10/2026: no
    dado real as duas Coração chegam sem chave, e escolhida só a "Coração 2 (112)" ela ia sozinha; pendência "Coração 1
    também é desta usina do Registro e a chave dela ainda não está no Nexus: escolha a chave de Coração 1..."). O Nexus
    recusa o mesmo caso pelas Ligações (quando a Usina Fractall da irmã está nelas; a da Coração 1 (111) não está);
  - **duas CABN de mesmo número na mesma usina do Registro** (a Ipixuna do Pará, usina 56: a Santa Cecilia 1 na
    IPX100-CABN1 e a 2 na 2C-IPX100-CABN1) caíam na mesma "UG 01" sem pendência, e o Nexus recusava a usina a cada Salvar.
    Agora é pendência nas plantas dela (também quando a UG de mesmo número já tem outro código no Nexus), com o porquê.
    Como nomear a 2ª CABN1 é regra nova, a levar ao Levi; até lá, "deixar de fora" as linhas de uma das plantas;
  - a cabine da faixa é a do Nexus que a CABN vai ocupar (a que tem o código, senão a "UG NN" de mesmo número), com os
    inversores do Nexus que já estão nela. "hoje → novo" quando muda. Sem o Nexus, só a tela (e a faixa diz isso).
- **Salvar**: só as usinas MEXIDAS (mudou algo ou conferiu) e sem pendência; as mexidas com pendência ficam de fora e a barra
  diz quantas. O "já está no X no Nexus" só se isenta quando o X vai no MESMO Salvar (a conta repete até parar de mudar):
  isento por estar em qualquer usina da tela, o código que o Nexus ainda tinha numa usina com pendência passava e o Nexus
  recusava o lote inteiro com 409. Primeiro o Nexus (`POST <prefixo>/t/base/equipamentos/depara/salvar`, lotes de até 50
  chaves, nunca partindo uma usina: o selo é da usina, e o 2º pedido dela daria 409; e as usinas que trocam códigos do
  Fracttal entre si no MESMO pedido, porque o Nexus confere "um código num inversor vivo só" por pedido: a THPN-PHS100 é um
  site só para as Pharmas 2, 3 e 4, e a troca dos blocos entre a 2 e a 3 em dois pedidos era recusada nos dois, sempre. A
  usina lida no Fracttal de hoje NÃO vai mais num pedido só dela: a recusa do código fora da dimensão volta com a culpada e o
  resto vai de novo), depois a ponte (`/api/admin/de-para/decidir`). Cada usina diz o que foi. As regras da resposta:
  - **a recusa 4xx que é de uma usina** traz o `usina_id` (e a `usina_supervisorio`) dela: a tela tira essa usina do lote e
    manda o resto de novo, no máximo 3 vezes; ela diz "o Nexus recusou esta usina (motivo)";
  - **sem resposta, estouro de 180 s, o 500 do Nexus ("leia o estado de novo") e o 502/504**: não se sabe se o Nexus
    gravou. A tela relê as usinas do lote pelo GET, e **espera** (2ª revisão final, 21/10/2026): o pedido abandonado
    continua no Nexus, e a releitura na hora devolvia o selo de antes; a tela dizia "como antes: salve de novo", guardava o
    selo velho, o Nexus gravava segundos depois e o 2º Salvar levava 409 sem a ponte. Agora: o selo que mudou quer dizer que
    gravou (o pedido é um passo só) e segue para a ponte, com a marca relida do estado (a chave que não vale no lugar da
    aba vira aviso); o selo igual só é "como antes: salve de novo" com o Nexus dizendo `gravando: false`; com ele gravando
    (ou sem dizer, um Nexus de antes), relê a cada 15 s até 5 min e meio (o teto do sync do livro é 300 s) e, sem saber até
    lá, diz "não se sabe se o Nexus gravou: recarregue daqui a alguns minutos", sem trocar a base da usina pelo selo relido
    (ela segue pendente). A releitura que falha diz "não se sabe" com as duas falhas. Os tempos são `esperaSelo`/`prazoSelo`
    das opções (os testes usam milissegundos). A recusa 4xx e o 503 em JSON do Nexus (o banco fora antes de gravar) são
    "nada foi gravado";
  - **a resposta que não é JSON** (o `_tela` do Nexus devolve 403 em HTML para quem não é admin e HTML com status 200 sem a
    chave do cadastro) diz quem respondeu, o quê (a página e o título) e o que quer dizer, nunca "HTTP 200 sem JSON";
  - **os avisos do Nexus** vão com a usina: o que cita a chave (“…”) com a usina da fonte dela, o da usina (o nome do
    Registro, "(usina N)") com a 1ª usina dela no pedido, o resto no fim; o "não vale no lugar da aba porque…" em destaque
    (vermelho), na barra e no cabeçalho da usina até o próximo Salvar;
  - **a manchete diz o que não vale no lugar da aba** (2ª revisão final, 21/10/2026): gravar no Nexus já não quer dizer valer
    nos leitores (a usina vale por inteiro ou nada, ver o CLAUDE.md do Nexus), e a manchete dizia em verde "De-para salvo ...
    Vale no tempo real em até 1 min" com toda chave em `nao_marcada`. Ela conta as chaves que não valem pela `marcacao` do
    Nexus (no caminho "respondeu tarde", pelo `substitui_aba` do estado relido) e fica âmbar: "Gravado no Nexus: N usina(s);
    K chave(s) NÃO valem no lugar da aba (...): nelas os leitores seguem com a aba, e o tempo real não muda".
- **A ponte** (depois do Nexus, só onde ele gravou): nenhuma quando a chave é a de hoje (pela forma normalizada) ou quando a
  linha NÃO tem `nome_api` e já se chama como a chave; com `nome_api` (a ponte por id renomeou a planta) e a chave igual a
  ele, a ponte vai VAZIA ("sem ponte": vale o nome da API, que é a chave); senão, a chave como o cadastro da plataforma a
  escreve. A ponte que falha NÃO vira a base da usina: ela fica "ponte pendente" (dito no cabeçalho, na Situação e na
  barra) e o Salvar seguinte manda SÓ o decidir, sem ir ao Nexus de novo, enquanto a chave escolhida for a mesma. **A ponte
  pendente vem do ESTADO** (2ª revisão final, 21/10/2026; `ponteDerivada`), não só da memória da instância: o Tempo real
  cria uma a cada "Modo de-para" e a Base uma por carga, e reaberta a Itaja 1 (228) aparecia "ligada e conferida", com
  "sugestão: a ponte grava ao salvar" e o Salvar desligado. Há ponte pendente quando a chave escolhida não é a de hoje, o
  Nexus já tem essa chave na usina do Registro e todo inversor da fonte que vai está nela com o código do Fracttal e
  Conferido (o rastro do Salvar; os 1.932 do "Ligar pela aba" não têm código). **Usina com pendência (do grupo ou de linha)
  não grava ponte nenhuma**, nem a derivada nem a que ficou pendente nesta instância (revisão do acerto final, 21/10/2026,
  `comPendencia`): a Coração 2 sem ligação recebia a sugestão "Coração 1 (111)", os INVERSOR01..03 dela casavam pelo nome
  com os da Coração 1 gravados e conferidos, e a ponte derivava com a pendência vermelha "a chave também está em Coração 1"
  na tela; um Salvar só da Pharma II mandava junto o decidir Coração 2 → "Coração 1 (111)" (a planta passava a ler o
  cadastro da outra). O "Sair do modo de-para" do Tempo real
  pergunta também pelas pontes pendentes (`pontesPendentes()`), não só pelas usinas mexidas.
- **"Deixar de fora"** (por linha com pendência): a API PV ainda lista o inversor trocado ("INVERSOR 2.1 (old)",
  "INVERSOR03-Cancelado", "INVERSOR02 - Antigo"), que casa o mesmo ativo do novo e prendia a usina inteira no "inversor
  repetido". A linha de fora não vai no pedido (o remendo do Nexus não mexe nela) nem na conta; tudo de fora não salva (a
  chave iria "no lugar da aba" sem inversor). O `inv_resumo` de verdade só traz quem leu hoje, então isto deve ser raro.
- **Desenho**: um `<tbody>` por usina; a mudança redesenha só as usinas que alcança (a mesma usina do Registro, a mesma chave,
  os mesmos códigos). Medido na bancada (`pv` inteira, 990 linhas): a tabela inteira são 2,7 MB de HTML e ~520 ms; um
  Conferido, ~57 ms. Na 2ª rodada (20/10, no node, o mesmo dado): 993 linhas, 2,8 MB, **192 ms** a tabela inteira; o perfil
  mostrou o `kw` criando um `Intl.NumberFormat` a cada chamada (~230 ms por desenho) e o "mexido" da usina calculado em cada
  linha: com os dois guardados, de 843 ms para 192. A sugestão segue acertando 839 de 841. As listas grandes (258 usinas do
  Registro, 147 do Fracttal) só ganham as opções quando a pessoa abre o select (`data-lazy`).
- **Tempo real** (`docs/redesign/Monitoramento (novo design).html`): botão "Modo de-para" ao lado do Criar OS só com
  `RD.abreAdmin` E `RD.gravaAdmin`, na aba Strings, nas contas da API PV (pv, semp, alveslima, 2capi; a 2C da tela é `owen`) e com o
  `inv_resumo` na linha (`_dpPode`/`_dpBtn`); `state.dpMode`; o Criar OS fica desabilitado; os chips de status somem; a barra
  `#gc-dpbar` entra no `_prendeOverlays`; `setSource`/`setView` saem do modo (`_dpSair`); "Sair do modo de-para" com
  mudança não salva pergunta antes. A busca da tela filtra as usinas do modo. **Abre com UMA LINHA POR USINA, recolhida**
  (26/10/2026, Levi: "No modo de-para gostaria de escolher qual usina quero ver o de-para antes, atualmente está expandindo
  tudo!"): o componente vai com `resumo: true` e sem `blocos`, o mesmo resumo da Base (as mesmas colunas) sem o bloco por
  conta, porque a tela já é de uma fonte e já está dentro do cartão "Detalhamento por Usina" (um nível de superfície só); o
  Abrir de cada usina dá a tabela por inversor só dela (só ela é desenhada), dá para abrir várias, e a barra do Salvar
  aparece com usina aberta, mexida ou resultado. No drill, `renderInversor` mostra o
  `nome_fracttal` com o da fonte embaixo ("na fonte Inversor 1.1") e a `cabine` do cadastro no lugar da do nome; o `name`
  segue sendo a chave. A `gcDeparaJanela` e o atalho "sem de-para" (o editor da ponte) ficam.
- **Base · De-para** (`templates/depara.html`): aba **Por usina** (padrão) com um bloco por conta da API PV e UMA USINA POR
  LINHA (Usina na fonte · Chave do cadastro · Usina no Registro mestre · Usina no Fracttal · Inversores ligados/na fonte ·
  Strings corretas · kWp · Situação · Abrir → a tabela por inversor dela); aba **Diagnóstico** com o de antes; o `?editar=` e
  o `?janela=1` abrem o editor da ponte como sempre (na janela, a aba Por usina nem carrega). As outras fontes (banco, Athon,
  Axis, RenoGrid, scadaGridco) seguem só no Diagnóstico: o resumo por inversor é das contas da API PV. Tema: navy aberta direto
  e na janela; na moldura, o do Nexus (`nexus_tema`/`nexus.tema`, o claro em `html.modo-nexus[data-tema="claro"]:not(.janela)`).
- **Armadilhas**: (1) o componente NÃO vem de `/static/`: com o Nexus na raiz o Caddy manda `/static/*` ao Nexus (menos
  fontes, logos e notif.js), e o `/static/depara_tabela.js` dava 404 no servidor (conferido em 21/10/2026, antes do 1º
  push; o botão sumiria calado, porque o `_dpPode` exige `window.DeparaTabela`). Ele sai por `/admin/de-para/tabela.js`
  (`depara_tabela_js`, só admin pelo `so_admin`, no `FORA_DO_MAPA`); a Base o pede no `<script>`, e o Monitoramento só
  para quem grava (`_dpCarrega`, depois do /api/eu; os outros levariam o login em HTML no lugar do script). (2) A foto do Fracttal é de 22/09: usina refeita depois que ainda aparece na aba
  com o nome velho (a PHS200) só sai certa porque a mais nova casa os inversores; com nomes que não casam em nenhuma, vale a da
  aba. (3) O Conferido é da linha: a falta da chave (do grupo) segura só o Salvar.
- Testes: `tests/test_depara_tabela_telas.py` (Itajá e Pharmas, o número do código, a subusina, a conta do kWp, a tabela, o
  Conferido, o repetido, o "deixar de fora", o Salvar e as duas falhas parciais, sem o Nexus, a Base com uma usina por linha, o
  botão só para admin, o molde do Criar OS, o drill e a `chave_cadastro`; e os da 1ª revisão, com os casos reais: a conta da
  Sapopema com os sem strings, o "fica o de antes" sem Registro, a Coração 2 com a chave da aba, o parado e o nome do
  cadastro, a Assis Skid 1 de espaço duplo, a usina recusada que sai do lote, o gestor só leitura, a ponte pendente, o kWp
  do Nexus, as strings da leitura, o código que o Nexus tem numa usina que não vai, a releitura pelo selo, a ponte com
  `nome_api`, os avisos por usina e a resposta que não é JSON; e os da 2ª revisão final de 21/10: a "Nova chave" fora da
  lista e a chave fora da aba e do Nexus como pendência, a ponte pendente que volta ao reabrir, a releitura que espera o
  Nexus (o selo velho no meio da gravação, o `gravando`, o prazo), a troca de códigos entre usinas num pedido só, as duas
  CABN de mesmo número, a manchete com as chaves que não valem, a chave irmã da Coração; e os de 26/10, com o dado do
  servidor da União: sem o de-para por id não duplica nem salva e a conta não conta duas vezes, com ele liga ao cadastro e
  o pedido leva o supervisório do cadastro, o "sem leitura agora" só com todas as linhas casadas, e o Tempo real com uma
  usina por linha). `tests/test_modo_depara_backend.py` tem o `esup` da União pelo id. Mutações
  (`scratchpad .../r2_plat/mutar_plat.py`, as de 21/10 em `scratchpad .../r3/mutar_r3.py` e as de 26/10 em
  `scratchpad .../uniao/mutar.py`): cada regra quebrada de
  propósito faz o teste dela falhar. Bancada: as páginas reais com as leituras dubladas pelas cópias
  do banco e o Nexus imitado em `/nexus` (o script ficou no scratchpad da sessão de 20/10).

## Meta do mês no banco para o Nexus (12/10/2026)

Levi: "Agora temos em um canto só as metas da performance, a disponibilidade, o tanto que o ativo parou, o tempo que o COS
demora para abrir a OS, os chamados, rondas, PTs e APRs (...) construa a visão dos responsáveis da usina!". A Visão do
responsável do Nexus (Campo · App) tira a meta do mês daqui: o worker publica o Gerencial no livro
`nexus_performance · fato_meta_usina_mes` (registrado no catálogo do Nexus antes de existir).

- **Os mesmos números da Visão gerencial**: `gerencial_publicar.linhas` copia o `_ger_cache` (o `_gerencial_payload` do
  mês, refeito a cada 5 min) em linhas `mes_id × usina`, sem refazer conta. Energia em kWh (`prod` e `p50` do Gerencial,
  que são MWh com 1 casa, × 1000): a regra 3 do catálogo do Nexus só aceita `_kwh` no nome da coluna. "—" vira vazio;
  `full_oem` vira 1/0; o `pr_motivo` (texto livre) não vai (a API do banco tem leitura aberta).
- **Quando**: `_ger_publicar_loop` espera 10 min o Gerencial aquecer e tenta a cada 10 min; publica no máximo de hora em
  hora (`GER_PUB_TTL`) e só quando o conteúdo muda (sha1 das linhas novas). Refaz o mês corrente e, até o dia 5, o
  anterior (`_gerencial_payload(ano, mes)`: OS e BD fecham com atraso); os outros meses ficam como estão
  (`gerencial_publicar.mesclar` sobre o livro relido do banco, porque o `replace` troca a aba inteira).
- **Travas**: Gerencial com `erro` ou sem usinas não publica (não apaga o mês que o banco tem); leitura do livro que
  falha não grava nada; depois de gravar, relê e confere a contagem (diferença = tenta na próxima volta). Só o servidor
  (Linux) grava: PC e servidor juntos alternariam os números de cada um. `GER_PUBLICAR=1/0` força numa máquina.
  A última leitura boa do livro fica em `ger_publicado.json` (estado, fora do git).
- **A série diária do Painel NOC** (12/10/2026, para as janelas de Meta e de PR da Visão do responsável: "essa mesma
  visão do PAINEL NOC > HISTÓRICO > PR > PR DIÁRIO EXPANDIDO"): a aba `fato_desempenho_usina_dia` do mesmo livro, com o
  próprio `/api/g/diario` chamado por dentro (`_ger_diario`, como o `_relatorio_build` faz) para cada usina do Gerencial
  (`_ger_series_diarias`): o cliente é o do seletor do Histórico (Thopen para as do banco da Thopen, o cliente para as do
  BD_Performance); o nome que não acha a aba do BD_Thopen tenta o de mesma chave solta (`_usina_chave_solta`). 1 linha =
  usina × dia: geração e meta do dia em kWh, POA e meta de POA, PR e meta de PR em %.
  **A geração e os dias são os do Gerencial** (13/10/2026): os três motores do Gerencial guardam o dia a dia que entra no
  atingimento (`ger_dia` = {dia: kWh}, os MESMOS dias do `dias_cob`, cada um com a régua da sua fonte: PG = dia que a
  fonte reportou; BD_Thopen = `_thopen_dia_coberto`; BD_Performance = linha com número de inversor e sem lixo) e a meta
  do dia sem arredondar (`meta_dia_kwh` = meta do mês ÷ dias do mês); a série usa os dois, e o POA e o PR continuam os do
  PR diário. Por quê: com a geração do PR diário a tabela da Meta do Nexus não fechava em 78 de 131 usinas (a Thopen pula
  o dia com POA até 0,3: Indaiatuba 5 dias e 87% contra 12 e 66%; o BD_Performance escreve 0 no dia em branco: Castelo
  do Piauí 31 dias e 54,9% contra 9 e 189,1%; e a meta arredondada a 0,01 MWh errava 0,2 ponto nas pequenas). Dia que só
  o PR diário tem entra só se tiver PR, com a geração vazia. Prova de 13/10 (o Gerencial de outubro montado com o código
  novo): `ger_dia` fecha no `prod` e no `dias_cob` das 135 usinas que o têm, a tabela fecha no % das 135, e o Gerencial
  segue IGUAL ao do servidor nas 161 (prod, meta, atingimento, dias, PR). Os dois campos não vão na resposta do
  `/api/gerencial` (`api_gerencial` tira). Payload de antes do `ger_dia` (snapshot do disco ao subir): nenhuma série, e o
  mês do banco fica como está. Vai no
  mesmo xlsx da meta (`gerencial_publicar.xlsx_bytes`: as duas abas juntas, porque o `replace` troca o livro), com a
  mesma mescla por mês e a conferência das duas contagens; mês sem série nenhuma não apaga a do banco. A última leitura
  boa da aba fica em `ger_publicado_dia.json`.
- Testes: `tests/test_gerencial_publicar.py` (as linhas sem texto livre, a série diária, o xlsx de duas abas, a mescla
  dos meses, o dia 5, publica e só quando muda, Gerencial que falhou e banco fora não gravam, mês sem série não apaga a
  do banco, desligado não publica; e, de 13/10, a série pela geração do Gerencial, o `ger_dia` do BD_Thopen e do
  BD_Performance, a meta exata, o payload antigo sem série e a resposta sem o dia a dia).

## Valor estourado da Ibirapuã II fora do Gerencial (18/10/2026)

O Gerencial de outubro deu 7.209% na Ibirapuã II (e a meta do mês do Nexus e a Visão do responsável junto): a linha de
13/10 da aba dela no BD_Performance (digitada à mão; nenhuma etapa do coletor grava essa aba) veio com os CONTADORES
ACUMULADOS dos medidores no lugar da geração do dia (multimedidor do SKID 1 = 4.351.190 kWh; 3.127 kWh por kWp num dia),
e estava VALIDADA, então a trava de 14/09 (`_INV_DIA_MAX_KWH`, só dia não validado) deixou passar. Levi: "faça um filtro
que filtre apenas esse valor estourado em Ibirapuã, faça especificamente para essa usina".
- `_ger_dia_estourado` (motor do BD_Performance, `_bdperf_prod_build`): **só nas usinas de `GER_DIA_ESTOURADO_USINAS`
  (hoje só a Ibirapuã II)**, o dia com geração acima da potência × 12 h (`GER_DIA_ESTOURADO_KWH_KWP`, o impossível) vira
  "sem leitura": sai da geração, dos dias da meta, do PR e do `ger_dia`, e vai para `dias_sem_leitura` (dia, kWh, kWh/kWp).
  Quando a linha for corrigida, o valor certo volta a contar sozinho. A tela marca "N dia(s) sem leitura" na célula da
  geração; a série diária (`fato_desempenho_usina_dia`) sai sem geração e sem PR nesse dia.
- **Régua geral não serve** (medido em 18/10 com o outubro real): o PR do dia acima de 150% tirava 13 de 15 dias das
  Aparecida do Taboado 1 e 2 (a irradiação do banco da OEM é errada) e dias de Junco, Fernandópolis, Córrego do Sapucaia,
  Sete Lagoas e Alto Paraná 2, com geração verdadeira. A potência × 12 h em todas as usinas só pegaria a Ibirapuã II, mas
  o Levi pediu o filtro só dela.
- Prova (18/10, o código novo × o servidor): só a Ibirapuã II muda (10.761,6 → 140,7 MWh, 10 → 9 dias); as outras 161
  usinas, produção e dias iguais. O conserto da fonte é da equipe que digita a aba (trocar a linha de 13/10 pela geração
  do dia e preencher 10–12/10).
- Santo Anastácio (217,7%) e Álvares Machado (331,1%), no mesmo dia: a produção está normal; a META de outubro na aba
  "Dados Mensais 2026" do BD_Thopen é que está baixa (~1,3 e ~0,9 kWh/kWp/dia). Não é da plataforma.
- Teste: `tests/test_gerencial_valor_estourado.py`.

## Número anômalo sinalizado no Gerencial (18/10/2026)

Levi: "sobre as demais quero que apenas sinalize que o número está anômalo e o dado pode estar errado, temos que
sinalizar pela plataforma e não ficar travando a construção!". **Só sinaliza: o número fica como está.**
- `_ger_anomalia` (no fim do `_gerencial_payload`, em toda usina) → `anomalia` = CÓDIGOS de uma lista fechada,
  separados por vírgula, e `anomalia_txt` = a frase de cada um (só para a tela daqui):
  - `meta_baixa` / `meta_alta`: a meta do mês por kWp por dia (`meta_dia_kwh` ÷ kWp; sem ela, a meta prorrateada ÷ os
    dias da meta) fora de `GER_META_KWH_KWP_DIA` = 2 a 8. Régua escolhida pelo Levi entre quatro medidas no outubro real
    (PR do mês acima de 130%, geração do mês acima de 8 kWh/kWp/dia e atingimento acima de 200% ficaram de fora). Em
    outubro pega Álvares Machado (0,9) e Santo Anastácio (1,3); o portfólio fica de 4 a 6.
  - `geracao_impossivel`: a usina tem dia "sem leitura" (o filtro da Ibirapuã II, seção acima); sem limiar novo.
  - É o domínio `dominios.ANOMALIA_META` do catálogo do Nexus (os três, registrado lá em 18/10, 2b489cb); código novo =
    domínio novo lá antes da 1ª gravação.
  - Código e não frase porque a regra 8 do catálogo do Nexus não aceita texto livre no fato (o mesmo motivo de o
    `pr_motivo` ficar de fora); quem mostra traduz. Código novo só com régua aprovada pelo Levi, e avisando o Nexus.
- A tela marca "dado anômalo" (âmbar) ao lado do atingimento, com a frase no título. O `fato_meta_usina_mes` leva a
  coluna `anomalia` no FIM (depois de `meta_fonte`), vazia quando normal; a Visão do responsável do Nexus a lê pelo nome.
  Coluna nova = registro no catálogo do Nexus antes da 1ª gravação (regra 10).
- Teste: `tests/test_gerencial_anomalia.py`.

## Disponibilidade por OS (`/api/gerencial/disponibilidade`)

A tela (`/gerencial/disponibilidade`, `disponibilidade.html`) saiu em 02/12/2026: a Análise das usinas e a Sala leem a API,
que fica. A conta mora em `disponibilidade.py` (puro; réguas e decisões em `docs/disponibilidade-por-os.md`, o caminho de runtime
em `docs/calculo-disponibilidade-gerencial.md`): o worker varre o Fracttal e publica `frac_disp_index.json` a cada 30 min,
e o web só serve (`/api/gerencial/disponibilidade`).

**A regra desde 15/10/2026: só o Fracttal de outubro em diante.**
Levi, 15/10/2026, a partir da OS 16338 (Corretiva Emergencial do Inversor 2.2 de Ipixuna 2, aberta desde 16/09, que valia
0 h em setembro e sumia de outubro): "A disponibilidade será calculada somente pelo Fracttal a partir de outubro;
setembro para trás vamos considerar o que está no BD_Thopen. Será considerado OSs fechadas e abertas; OSs com diferenças
negativas (evento depois do fim) — a data de criação como data do evento"; fora da Thopen, "só a partir de outubro!"; e
"não quero que olhe a geração (...) pode até apontar possíveis erros em criação de OS". Regras em
`docs/disponibilidade-por-os.md` (§4, 4.1, 4.2) e o runtime em `docs/calculo-disponibilidade-gerencial.md`.

- **De `DISP_SO_FRACTTAL_DESDE` ("2026-10") em diante** (`_frac_disp_recalcular` → `disponibilidade.calcular`): OS aberta
  conta até o fim do período em todo mês em que seguir aberta; evento depois do fim usa a criação (fim antes até da
  criação = 0 h); **o juiz da geração saiu** e a disponibilidade é **isolada da geração** (Levi: "a geração não deve
  afetar a disponibilidade (...) disponibilidade é full Fracttal, isolada da geração"): o laço não lê geração nenhuma
  (até 15/10 ele a buscava para a aba Falhas antes de publicar, e o banco lento atrasava o índice; a aba Falhas busca a
  dela, `_falhas_geracao`). Geração e disponibilidade lado a lado numa tela (Gerencial, Relatório Semanal) tudo bem; uma
  mexer na outra, não. Teste: `test_o_laco_da_disponibilidade_publica_sem_nunca_ler_a_geracao`.
- **A "Disponibilidade UFV" da cascata do Gerencial (`_cascata_usina`) e do Criador de Relatório (`_relatorio_build`)**
  divide as horas de OS pelos dias FECHADOS do período, não pelos dias com geração na série (até 15/10/2026 um dia sem a
  geração no BD tirava 12 h do divisor e derrubava a disponibilidade; achado da auditoria de 15/10). Sem dia fechado,
  "—". As perdas em energia das duas seguem pelos dias da série (são da geração). As duas ainda usam a régua do BI antigo
  (só OS de usina inteira, evento no período), não o índice da tela Disponibilidade: o número pode diferir dele.
  Teste: `tests/test_disp_cascata_relatorio_sem_geracao.py`.
- **Antes** (`calcular_pelo_bd` + `_disp_dias_bd_thopen`): só as usinas da Thopen, pela "Disponibilidade Usina (%)" do
  BD_Thopen (o leitor do 5080), sem OS e sem queda × equipamento; de-paras em `_DISP_BD_ABAS` (os do Gerencial).
- **O período solar da Thopen: 07:30 às 17:30 (05/11/2026**, Levi: "para o cliente Thopen, a disponibilidade será
  calculada com o período solar de 7 as 17 para melhor confiabilidade"; logo depois: "na verdade será das 07:30 as
  17:30"). `disponibilidade.JANELA_POR_CLIENTE` (pelo começo do nome do cliente, em horas decimais) dá a janela de cada
  usina (`janela`, `horas_dia`): 10 h na Thopen, 12 h (06–18 h) nos outros. Vale na varredura (`_varrer`, os trechos
  publicados), por inversor, nas horas da OS, por usina (horas do mês = horas do dia × dias), por cliente (Σ kWp × horas)
  e no dia publicado; a usina leva `janela_h`, e a tela pondera e mostra o dia por ela. O 5080 divide pelas mesmas 10 h
  (`operacao_mes.HORAS_SOL`, `disp_comentarios.SOL_INI_H/FIM`); o teste `tests/test_janela_thopen.py` confere que batem.
  Setembro para trás (o BD_Thopen) fica como era. Os testes das outras regras fixam a janela antiga (`_janela_de_antes`).
- **A gravação nova das normalizações chega na hora (03/11/2026**, o Atualizar do Dashboard Thopen; Levi: "fiz umas
  alterações nas normalizações e precisava trazer"). A correção feita no Andamento passava por quatro esperas, até 2 h 30:
  o Nexus de hora em hora, este índice de 30 em 30 min, o workbook de hora em hora e a leitura do 5080. Entre as voltas
  inteiras, o `_frac_disp_loop` confere de minuto em minuto a versão do livro do Nexus (`_disp_cos_versao`, uma leitura da
  listagem); a versão nova refaz o índice com a ÚLTIMA varredura do Fracttal, guardada no worker (`_FRAC_DISP_VOLTA`,
  `_frac_disp_pelas_normalizacoes`: segundos, sem as ~175 páginas; dia novo faz a volta inteira; o "Última varredura" da
  tela segue a hora da varredura). O índice leva a hora da gravação usada (`cos.atualizado_em`), que vai ao
  pacote e à coluna `normalizacoes_em` da `atualizacao` do workbook; um laço só dele (`_falhas_cos_loop`, de 20 em 20 s
  desde o boot) vê a hora nova e publica sem a hora de espera (`_falhas_disp_pelas_normalizacoes`, no máximo uma por
  minuto). **Fora da volta da aba Falhas (04/12/2026)**: até ali a conferência rodava dentro do `_falhas_loop`, entre uma
  volta e outra, e a volta passou a levar 49 min; com os pushes de 11:23 a 15:20 nenhuma acabou, e a disponibilidade
  ficou na publicação das 12:24 com o índice já refeito às 15:37 (as retroativas do COS, a Nova Iguaçu a 0,8% em 03/11).
  A volta e o laço gravam os pacotes e o workbook um de cada vez (`_falhas_pacote_lock`), e a volta lê a disponibilidade
  do mês na hora de publicar, não antes de montar. A hora
  entra na marca do workbook: a correção que não muda número ainda avisa o 5080. Quem pede é o ícone de atualizar da
  conta do Dashboard Thopen (de toda conta desde 12/11/2026; o pedido no `thopen_pedidos`, que o Nexus lê;
  `thopen/CLAUDE.md`). **O reinício não trava (12/11/2026**: o servidor reiniciou às 13:13, 13:37, 13:44 e 14:19 com os
  pushes, e a disponibilidade ficou parada desde 12:38 com o Nexus gravando às 13:57 e às 14:24): a varredura vai também
  para o disco (`_FRAC_DISP_VOLTA_FILE`, pickle; `_frac_disp_guardar_volta` a cada volta inteira) e o boot, com a de hoje
  e dos mesmos meses, começa pela conta rápida e só varre quando ela completar os 30 min (`_frac_disp_carregar_volta`);
  o 1º índice depois de subir compara com a marca que os pacotes do disco levam (`_falhas_cos_em_publicado`): mais novo,
  sobe na hora. Prova:
  `tests/test_atualizar_normalizacoes.py`.
- **A Thopen pelas normalizações do COS (29/10/2026)**, Levi: "calcule a disponibilidade por lá [Nexus > COS >
  Normalizações] usando o de-para como referência [...] o que for falha de comunicação tem a coluna Geração Parou, se sim
  então deve contar na disponibilidade e entrar nos comentários. Nos comentários tem que vir as proteções atuadas";
  decisões dele: **só a Thopen** e **só o que está na Ronda COS** (as normalizações e, desde 30/10/2026, as ocorrências
  ainda abertas, abaixo). O Nexus grava o fato (`nexus_cos_normalizacoes · fato_normalizacao`, de hora em hora); o worker o lê
  (`_disp_normalizacoes`, conferido com a contagem da `atualizacao`, sempre relido do banco na conta) e o `disponibilidade.calcular(..., normalizacoes,
  usinas_por_id)` põe as usinas da Thopen (cliente da aba Equipamentos) pela normalização: **início = a falha, fim = a
  volta registrada pelo COS**, não o fechamento da OS no Fracttal; a OS do Fracttal só da Thopen sai da lista. Conta:
  todo `DESLIGAMENTO_*` (usina, cabine, SKID, QGBT, inversor), a `FALHA_COMUNICACAO` com `geracao_parou` = 1 e, pela
  decisão do mesmo dia, a atuação de proteção, o inversor offline e a falha da concessionária (`COS_TIPOS_PARADA`; a
  concessionária é a usina inteira); a de comunicação sem resposta vai ao "alinhar" ("COS sem resposta"); desfeita, sem
  hora real e os outros tipos (falha de string, manutenção programada, ventilador, tracker) ficam fora, "COS: ...".
  Exceções do Levi pelo registro ou pela OS (`COS_EXCECOES`, à vista no "alinhar"): na Brodowski a OS 12693 sai ("a
  geração não parou") e a normalização sem OS de 02/07 a 28/10 vale só a cabine 1. A usina: o usina_id do Nexus → as usinas da aba pelo de-para (`depara_fracttal.usinas_por_id`: a chave
  externa casa com o nome da usina OU com o site do Fracttal dela; o cadastro "Ipixuna 1 e 2" é as duas da aba). O
  escopo: desligamento de usina = a usina inteira (o relé citado não muda); com código, a cabine e o inversor lidos NA
  usina da normalização (o relé, RELE, é a usina inteira e o QGBT N é a cabine N, Levi 30/10/2026;
  `_escopo_na_usina`: o site dividido não manda a cabine para a vizinha; até 30/10/2026 as
  cabines da Rodrigues 2 iam para a Rodrigues 1 e caíam na potência média), o `escopo_os` só no cadastro de duas usinas;
  código que não é de geração vale pelo tipo, com a potência média, e vai ao "alinhar"; normalização de mais de 24 h
  também vai ("conferir a falha e a volta na Ronda COS"). As proteções vão na OS (`protecoes`) e na aba
  `disponibilidade_os_dia` (`fonte` cos). **A única fonte da Thopen é a normalização + as adaptações** (30/10/2026,
  Levi: "garanta que a única fonte seja a de normalizações + adaptações sem puxar OS de fractall"): a OS do Fracttal só
  da Thopen sai, a de site misto perde a parte da Thopen, e sem o livro, com a leitura pela metade ou sem o de-para o
  worker NÃO publica (fica o índice anterior; nunca cai para o Fracttal; teste
  `test_sem_as_normalizacoes_o_worker_nao_publica_e_a_thopen_nao_cai_no_fracttal`). A conta de antes, só para o
  cliente (`meses_fracttal` e as abas `_fracttal`), existiu de 29 a 30/10/2026 e saiu com a liberação. Fora do
  índice, a cascata do Gerencial, o Criador de Relatório e o % disp do Diagnóstico ainda usam as OS do Fracttal
  (`_frac_os_filtradas`, a régua do BI antigo). Ensaio de 29/10/2026 (outubro até o dia 28, 555
  normalizações da Thopen, 444 contando): Thopen ponderada 88,85% (Fracttal) → 94,16% (COS); Brodowski 95,49% → 46,75%
  (a cabine 1 o mês todo), Colorado 2 78,43% → 61,60%.
  **Conferência com as barras do Diário (30/10/2026**, Levi: "se o COS marcou como desligamento então tudo ok, você pode
  checar com o gráfico de barras do dashboard thopen para bater e me retornar o que não faz sentido, mas o que fizer manda
  para frente!"): cada OS do COS de outubro contra a geração do dia (a esperada = a geração por irradiação dos dias sem
  perda da usina × a irradiação do dia; a parada pesada pela energia do horário, seno de 06 a 18 h). Das 432: 314
  pequenas (menos de 20% da energia de um dia), 68 batem, 16 em parte (seguem contando), 3 sem geração e 31 em que a
  barra não caiu, que foram a ele; ele respondeu na planilha, e as respostas viraram exceções (`COS_EXCECOES`: "fora",
  "volta" por usina com `fim_por_usina`, "periodo"). No mesmo dia o COS corrigiu os registros na Ronda COS (SCADA, PV
  Operation e relato dos técnicos) e, onde discordou da planilha (Boa Esperança do Sul 2, Canarana 1, Fazenda Limão,
  Ipixuna 2, o inversor 1.4 da Ipixuna 1, Matão 2 e Nova Londrina em 29/10), o Levi decidiu "Vale o COS": **as exceções
  da planilha saíram, e a fonte é a Ronda COS corrigida**. Ficam a OS 15632 (São Bento 5, falha de comunicação sem
  resposta: "considera desligamento", `desligamento`) e o `ESCOPO_COS` da 16498 (só a AP2) e da 17447 (só a BES2: o
  registro é do cadastro "Boa Esperança do Sul 1 e 2", sem a cabine; sai quando o COS acertar lá). Os mecanismos das
  exceções ficam no código para a próxima conferência. **O expurgo de uma parada da Thopen** é a mesma exceção, "fora", pelo
  registro da ocorrência (25/12/2026, Levi: "É expurgo", o inversor 1.1 da Paranaíba, parado a pedido da distribuidora):
  sai do Gerencial e do Dashboard Thopen, aberta ou já normalizada, e o dia volta a 100% sem o relato do COS (o card só traz
  o relato do dia em que a parada tirou hora). Não há expurgo automático: a falha da concessionária conta como perda aqui. A conta não lê geração: exceção é decisão escrita do Levi, nunca
  um juiz automático; o certo é o COS corrigir na Ronda COS.
  **A usina da Thopen que a Ronda COS monitora entra na conta** mesmo com "Full O&M: Não" ou sem a Usina Fractall na aba
  (30/10/2026: Aruanã, Sapopema e Segredo, com desligamentos registrados pelo COS, e a Coração 2 ficavam fora do parque;
  Levi: "Passam para o COS"): a que tem normalização ligada pelo de-para e potência no catálogo. Thopen de outubro (01 a
  29): 95,22%, 91 usinas.
  A linha agregada fica fora (`PARQUE_EXCLUI`, {usina: o site do Fracttal das filhas}) só enquanto a aba lhe der o site
  das filhas: a "AP. do Taboado" tem na aba o site da Aparecida do Taboado 1 e 2 e, assim, duplicaria o kWp delas. Ela é a
  Aparecida do Taboado 3 (usina 263, THPN-ADT300, site próprio no Fracttal): com "Thopen - Aparecida do Taboado 3 - MS" na
  Usina Fractall da aba, entra pela Ronda COS como as outras assistidas (01/12/2026: o inversor 1.3 parado desde 19/10
  não contava, e o Dashboard Thopen dava 100% em todo dia de novembro).
  **A parada que segue aberta conta** (30/10/2026, Levi: "para as em aberto contar na disponibilidade precisamos puxar
  os dados dessa fonte"; até ali só contava quando o COS normalizava, e a OS 16958 de Santarém, inversor parado desde
  12/07 aguardando peça, não contava nada): o Nexus grava na mesma volta o retrato das abertas da Thopen
  (`fato_ocorrencia_aberta`, da fotografia do Andamento, `GET /api/nexus/Thopen`); o worker o lê junto, confere com o
  `abertas_qtd` da `atualizacao` (pela metade = nada publicado; a gravação de antes, sem a coluna, só tem as
  normalizações) e o `abertas_como_normalizacao` as põe na régua sem a volta, tirando a que já está normalizada (a
  mesma chave, o registro: conta uma vez, pela volta do COS). O `consolidar_normalizacao` conta a aberta **do início até
  agora** (o período corta em D-1), como a OS aberta do Fracttal contava (Levi, 15/10/2026), com o mesmo escopo e os
  mesmos tipos; sai "em aberto" no comentário do Dashboard (`aberta`, `fim` vazio), e a de mais de um dia vai ao
  "alinhar" com a etapa ("aguardando peça"). **O escopo da aberta sem a tag** (30/10/2026, a 1ª leitura: a OS 16958 de
  Santarém, "desligamento de inversor" só com o nome "Inversor 2.7", zerava as duas usinas o mês todo e a Thopen ia de
  95,22% a 86,99%): o equipamento que o COS cita pelo nome (`equipamentos_citados` do Nexus, INV2.7 e CAB2) é lido na
  usina da aba Equipamentos que o tem (`_escopo_citado`: o 2.7 é da Santarém 2, 361 kWp); sem isso, o tipo diz a parte
  (um inversor ou uma cabine de potência média, no "alinhar"); a aberta que não diz o que parou ("Desligamento", a OS
  16956 de Ribeirão Cascalheiras, aguardando o cliente desde 09/09) fica fora e vai ao "alinhar". A normalizada sem
  código segue a usina inteira. A falha de comunicação aberta fica fora até o COS normalizar: a resposta
  "a geração parou?" vem na normalização, e aí o trecho inteiro conta; não vai ao "alinhar". A OS com uma parte
  normalizada e outra aberta segue aberta.
  Prova: `tests/test_disp_normalizacoes_cos.py`.
- **Falta de comunicação NÃO é parada** (Levi, 19/10/2026: "a falta de comunicação não deve entrar no cálculo de
  disponibilidade"). A OS cuja descrição (ou o ativo) diz "comunicação" (`disponibilidade.eh_falta_de_comunicacao`; no
  Fracttal ela vem como "Verificação de comunicação do ...", tipo Religamento ou Corretiva Emergencial) fica fora da
  conta (`EXCL_COMUNICACAO`), com a usina, e aparece no "alinhar" como "fora da conta: falta de comunicação". Vale também
  no % disp do Diagnóstico (`_dispDia`), na cascata do Gerencial e no Criador de Relatório, e o Relatório Semanal não a
  conta como desligamento. Em outubro (até 18/10) eram 113 OS e 27,8% da energia perdida: Thopen 81,47% → ~86,2%,
  Athon 85,06% → ~92,5%, Renogrid 82,18% → ~90,5%; Brodowski 0% → 100% (OS 12693). O Tempo real não muda: a OS aberta
  de Religamento na usina inteira segue marcando "usina desligada" (`_religamentos_abertos_usina`).
- **A de comunicação que foi parada conta** (Levi, 26/10/2026: "agora sabemos tudo o que estava sem subtarefa porém foi
  religamento em outubro, bote na conta e a partir de agora veja as últimas OSs criadas sobre comunicação que foi
  confirmado na subtarefa que foi religamento"). O worker lê as subtarefas de toda OS de comunicação da varredura
  (`_frac_com_vereditos`, guardadas em `frac_com_subtarefas.json`: a concluída uma vez, a aberta a cada volta; o Fracttal
  fora não segura o índice) e o `disponibilidade.veredito_subtarefas` decide pelo **Diagnóstico**: "Desligado" = parada,
  conta; "Só sem comunicação (segue gerando)" = fora; o formulário do religamento ("Foi necessário religamento?" = Sim)
  também conta; em branco ou sem subtarefa, fora. A Ação não decide: das 162 OS de comunicação de outubro, as 18 com "Só
  sem comunicação" e "Religamento local" eram roteador, smartlogger e internet. O **retorno do COS** de outubro
  (`RETORNO_COS`, planilha de 26/10/2026) vence a subtarefa: põe na conta três sem subtarefa que foram parada (16640,
  15678, 16515) e tira quatro que eram só comunicação (16653, com a subtarefa "Desligado" e a usina gerando; 14997, 15025
  e 15314, abertas como Religamento ou inspeção). Os vereditos vão no índice (`comunicacao`), e a cascata, o Criador de
  Relatório e o % disp do Diagnóstico (`comunicacao_fora` em cada OS do `_frac_os_filtradas`) decidem igual
  (`_disp_comunicacao_fora`). Em outubro: 52 OS entram (689 h solares) e 3 saem. As datas são as do Fracttal (o fim da
  ATIVIDADE, `final_date`; o fim da OS só sem nenhum); data errada se corrige lá, e o religamento de mais de um dia vai
  para o "alinhar". **Fim corrigido à mão** só onde a OS não pode mais ser editada (`disponibilidade.CORRECOES_FIM`; Levi,
  26/10/2026: "15192 infelizmente não temos mais como editar então faça essa peculiaridade manual"): São Bento do Una, OS
  15192, termina às 10:40 de 02/10 (o COS) e não em 05/10 22:30 (a atividade). Vale na conta e no drill
  (`_frac_os_filtradas`) e fica no "alinhar" com o fim do Fracttal. A Metodologia da tela da disponibilidade (a mesma de
  Performance → Disponibilidade no Nexus) explica a regra da comunicação e a correção.
  **Escopo pelo COS** (`ESCOPO_COS`, Levi, 26/10/2026: OS 16498 "Só na AP2"): a OS no site de duas usinas que o COS
  diz ser de uma só conta só nela — na conta, na cascata, no relatório e no drill (`escopo_cos_exclui`). **O que a
  subtarefa diz e a geração desmente fica como o Fracttal diz** (Levi, 26/10/2026, "Deixar como o Fracttal diz"): Pharma
  II 15066 e Pharma IV 15777 ("Desligado" com a usina gerando como a Pharma III), São Bento do Una 15855 (09/10) e Inhapi
  16059 (11 e 12/10); quem corrige é o COS, no Fracttal. Medido na 1ª publicação (15:48 de 26/10): 52 OS entraram, 44
  usinas mudaram; Ceilândia 1 76,88% → 94,54% e Sítio dos Nogueiras 76,66% → 94,02% (as que o COS tirou).
- **As Pharma II, III e IV** (Levi, 22/10/2026: "Pharmas mudou o nome no fracttal, esse mês vai pegar as OSs no nome
  antigo e no novo. No novo se diferencia por cabine, nos antigo é nome mesmo"). Até 22/10 as três ficavam fora da conta e
  "—" no Dashboard Thopen, por dois motivos:
  - **Sem potência na aba Equipamentos** (as 24 linhas delas vazias): toda OS saía com "nenhuma usina do site ... tem
    potência no BD". Agora a usina SEM potência nenhuma na aba usa o kWp do Registro mestre do Nexus (`pot_reserva` do
    `calcular`, montado por `_disp_pot_reserva` com `depara_fracttal.kwp_por_nome`: o nome da aba casa com UMA usina do
    Registro pelo de-para do Nexus ou pelo nome; a real × 1.000, sem ela a contratual — a regra do kWp de 20/10/2026). As
    Pharma: 990 kWp cada; o inversor, 990 ÷ 6 = 165. O que a aba tiver vence, e a reserva vira lacuna. Em 22/10 mais três
    usinas estavam sem potência e sem reserva única (Sol Maior 2 - TO, Taguaí 1 e 2): seguem fora.
  - **O site novo:** o Fracttal refez as Pharmas depois de 22/09 em UM site, "Thopen - Pharmas - PR" (THPN-PHS100), com a
    CABN2/3/4 e os inversores INVR2.x/3.x/4.x. `disponibilidade.SITES_POR_CABINE`: a cabine N é a Pharma N inteira, o
    inversor N.M é o 1.M da Pharma N no BD, a raiz vale para as três e o resto (estação, infraestrutura) fica fora como
    não-geração. O nome antigo ("Thopen - Pharmas N - PR") segue pela "Usina Fractall" da aba.
  - Prova (22/10): as 12 OS válidas das Pharma de outubro (todas fora da conta antes) entram, cada uma na usina certa (10
    na usina inteira, 990 kWp; a THPN-PHS300-INVR1.1 e a THPN-PHS400-INVR1.6 no inversor, 165 kWp);
    `tests/test_disp_pharmas.py`.
  - **Numeração própria do Fracttal (Barretos, 27/10/2026, Levi: "arrume o de-para de barretos"):** lá os inversores
    são INVR1.1 a INVR1.40 numa fila só; no cadastro, 1.1–1.20 (UG 1) e 2.1–2.20 (UG 2). Conferido ativo por ativo no
    Fracttal: 1.1–1.20 no SKID 1 / QGBT 1, 1.21–1.40 no SKID 2 / QGBT 2, INVR2.x inexistente. `disponibilidade.
    INV_RENUMERADO` ({code-base: {nº Fracttal: nº cadastro}}) vale nos DOIS sentidos e em todo lugar que traduz um no
    outro: o índice (`escopo_os`, com flag), os chamados do Diagnóstico (`diag_tratamento.ativo_do_codigo`), o código
    derivado do ativo (`_frac_inv_code` e o Investigar ativo: o 2.5 vira BRS100-INVR1.25) e as OS de strings
    (`_falhas_os_*`, que guardam o nº do cadastro). O código GRAVADO pelo Modo de-para continua vencendo. Antes, a OS
    17428 (religamento do INVR1.21) caía num "Inversor 1.21" que não existe, com a potência média. Usina nova com o
    mesmo defeito entra na tabela depois de conferida no Fracttal. Prova: `tests/test_barretos_renumerado.py`.
- **`alinhar`** no lugar do `cenario_abertas` (que saiu do payload): as OS que pedem um olho no Fracttal, só pelo dado
  dele (aberta contando, evento depois do fim, `wo_final_date`, site agrupado sem a usina, Religamento com descrição de
  inspeção, religamento de mais de um dia, OS fora da conta — a de falta de comunicação inclusive). A tela
  Disponibilidade mostra a lista no balão do ícone de atenção e, no mês do BD, o aviso da fonte.
- **Prova (15/10, varredura real × índice publicado com a regra antiga):** outubro Thopen 88,47% → 80,43% (~4,8 GWh dos
  dias que o juiz exonerava, ~1,5 GWh de OS abertas desde setembro: Brodowski 12693 e Guatambu 13427); Ipixuna 2 91,1% →
  76,7% (a 16338 com 168 h); 175 OS de outubro em "alinhar"; setembro Thopen 95,51% → 95,40%.
- Testes: `tests/test_disp_fracttal.py`, `tests/test_disp_varredura_completa.py` (o corte por mês),
  `tests/test_painel_v2_disp_dia.py` e `tests/test_disponibilidade_tela_13_10.py` (o gabarito de 13/10 virou a régua do
  que a regra nova pode mudar: só a OS que a geração "desmentia" e a aberta sem data final).

A tela desde 13/10/2026 (pedidos 3 a 6 do Levi):

- **Atenção é ícone, não faixa** ("deixe como um informação de atenção em um ícone de exclamação acima do filtro do mês,
  ao clicar no ícone aparece a mensagem!"): desde 15/10/2026 o ícone lista as OS para alinhar no Fracttal (o `alinhar`;
  até 15/10 eram as abertas sem data final, que valiam 0 h) e, no mês do BD_Thopen, diz a fonte; ícone âmbar ACIMA do
  seletor do mês, fora do corpo, só quando há o que avisar — o
  `ph-warning-circle` do Phosphor desenhado em SVG, porque a tela não carrega a fonte de ícones. O clique abre a MESMA
  mensagem de antes num balão (`aria-expanded`; Esc e clique fora fecham, o Esc devolve o foco ao ícone). Mês que sai do
  índice (`quente: false`) esconde o ícone junto.
- **KPI só com o valor principal** ("tire a informação de disponibilidade por queda e por equipamento"). A divisão segue
  no módulo e só aparece nas colunas da tabela "Detalhe por usina" e no card do dia: `origem` da OS = queda (Religamento,
  Religamento Remoto: origem externa, rede/concessionária) ou equipamento (Corretiva Emergencial: falha física nossa), a
  OS com os dois tipos conta como queda; cada família é a mesma varredura só com as OS dela, por isso as duas não somam o
  total (metodologia da Ana Patrícia, 29/08).
- **"O que derrubou o mês" em duas linhas** ("muita informação (...) Tem que deixar mais enxuto"): em cima `Usina –
  Equipamento`, embaixo `OS · tipo · evento → fim · N h solares`, a perda ao lado (as 6 maiores, como antes). O equipamento
  é o nome que o cadastro do Fracttal dá ao sufixo do código do ativo (`equipamento()` na tela; os nomes vêm do
  `items_log_description` de 39 mil tarefas): CABN → Cabine, SKID → Skid, QGBT, PECN → Ponto de Entrega, DTRF → Disjuntor
  do Transformador, INVR → Inversor, DINV → Disjuntor do Inversor; sem sufixo = Usina. As horas são o `h_solar` da OS
  no mês ("no mês" quando ela passa da borda); OS ainda aberta no Fracttal diz "em aberto". (De 13 a 15/10 a linha dizia
  também os dias que a geração desmentia; saiu com o juiz.)
- **Disponibilidade por cliente** no lugar das barras por usina ("ao clicar na linha vai expandir as usinas daquele
  cliente! ao clicar na usina aparecerá as OSs"): cliente → usinas → OS, cada linha um `<button>` com `aria-expanded`. O
  cliente é o `cliente` da usina no payload (coluna Cliente da aba Equipamentos, o mesmo do filtro) e pondera as usinas
  dele pela MESMA conta do total (`dispPonderada`: 1 − Σ(kWp × horas perdidas) ÷ (Σ kWp × 12 h × dias)): os clientes fecham
  com o total e batem com o `clientes[].disp` do módulo. O que está aberto continua aberto na releitura de 5 min
  (`ABERTOS`). O drill-down lista as OS da conta da usina (as com evento nela, o "OSs" da tabela; desde 15/10 a aberta
  sem fim também, porque conta), da maior perda para a menor, com a perda da OS NAQUELA usina.
- **`kwh_usina`** (novo no índice, por OS: {usina: kWh}) é a mesma parcela do `det_os` separada por usina na varredura
  (`_varrer`): soma a perda da OS e a da usina, e as chaves são as usinas onde a OS tem evento. Repartir pela potência
  erra quando o teto de 100% pega uma usina e não a outra (e, até 15/10, quando a geração desmentia o dia numa só): no índice de 13/10 a
  Rodrigues 1 e 2 trocavam ~47,9 MWh de setembro, e a Boa Esperança do Sul 1 e 2 ~2,5 MWh de outubro. O
  `disponibilidade_os` do workbook de falhas (Nexus) usa o mesmo campo desde 13/10 (seção "Falhas de strings e
  trackers" › `disponibilidade_os`).
  Índice de antes do deploy (sem o campo, até a 1ª varredura do worker): a OS de 2+ usinas mostra a perda somada e diz
  isso.
- **Prova (13/10/2026)**: o módulo de antes × o de agora sobre 39 mil tarefas reais (`frac_mtta_linhas.json`) e a aba
  Equipamentos real, setembro e outubro, sem geração e com geração plena forçando o juiz: saída idêntica, e o `kwh_usina`
  fecha com cada OS, cada usina e o `n_os`. A tela de antes × a de agora no node, sobre o índice real (2 meses × parque e
  11 clientes, 520 linhas de usina): mesmo total (outubro 92,02%, setembro 94,51%) e mesmas usinas; os clientes fecham com
  o total (diferença 0).
- Testes: `tests/test_disponibilidade_tela_13_10.py` (a página inteira no node sobre a rota de verdade; o gabarito
  `tests/fixtures/disp_antes_13_10.json` é a saída do módulo de antes), `tests/test_disp_fracttal.py` (o `kwh_usina`) e
  `tests/test_disponibilidade_mapa_8.py` (o mapa diário e a rolagem da lista por cliente).

## Padrão por inversor (usinas sem visão por string)

Ceilândia 1, Céu Azul e Ouro Branco (String Box com combiner não exposta) e Barretos (sem esperado no
cadastro) não têm régua de strings — ficavam "ok" para sempre. Desde 10/09/2026 vale a régua de **padrão
de proporcionalidade**: `inv_padrao.py` (puro, com teste) aprende nos 30 dias válidos anteriores quanto
cada inversor gera em relação à mediana da usina e alerta a −10 pp (atenção) / −20 pp ou 3 dias seguidos
(crítico). O dado é o `custom_query energy` da API PV (kWh por inversor de qualquer dia), guardado em
`inv_padrao.json`; o worker (`_inv_padrao_loop`, 1×/h) julga o D-1, faz a prévia de hoje após as 14h e
publica via snapshot. Só as plantas de `INV_PADRAO_PLANTAS` — para incluir outra, basta o `plant_id`.
**O veredito vale por 2 dias (21/12/2026):** de 12 a 21/12 o ciclo falhou em todas, calado, e Barretos e Céu Azul ficaram
"críticas" pelo dia 11/12: o Início tinha importado outro módulo com o apelido da régua (`_ip`), 16 mil linhas abaixo.
Agora o veredito mais velho que o D-2 não pinta a usina, o erro do ciclo sai em `erro` de `/api/pv/inv-padrao`, e o
`tests/test_nome_de_modulo_pisado_21_12.py` recusa apelido, função ou classe com duas origens no mesmo arquivo.
Armadilhas: o dia julgado **não** ensina o próprio baseline; dia com a usina a <25 % do típico não conta
(chuva forte vira ruído); Barretos lista 31/40 "INVERTER" para 20 reais no `plant_devices` — a régua
trabalha por id que reportou energia e traduz pelo cadastro.


## Curva das strings da RenoGrid (SolarEdge, 25/09/2026)

Até 25/09 a RenoGrid não tinha curva: o drill nem pedia ("solaredge: sem curva") e dizia "a usina pode não ter
reportado"; a aba "Curva das strings" dava a fonte por indisponível. O caminho que o Levi mostrou (Análise > gráfico
personalizado do portal) é o `generate-chart` — o MESMO que a tabela já chamava em `se_string_power`, com o login
automático daqui (Cognito, `se_credentials.txt`); nenhum token colado. A tabela fica com o último ponto de cada string;
`se_string_series` guarda o dia. `GET /api/solaredge/curva/<site>?data=&inv=<serial>` devolve o formato da Athon
(`_se_strings_curva`: inversor com o nome do cadastro, string com o nome do chip do drill), em **W**: a SolarEdge dá
potência por string, não corrente (corrente só por otimizador). Um inversor = 1 pedido (~1,3 s medido); a usina
inteira, 1 a cada 50 strings. Dia passado vale (o intervalo é o dia NO FUSO DA USINA — Cuiabá é UTC−4). Conferido em
25/09: o último ponto de cada curva bate com o valor da tabela nas 39 strings testadas, em 6 usinas. **O quarto de
hora em andamento chega parcial** (o das 12:00, recém-aberto, com 0,6–2,7 kW em strings de 13,6 kW; 20 min depois o
das 11:45 subiu de 10,5–13,5 para 13,3–14,9 kW) e sai da curva de hoje. **A tabela também** (`se_string_power`, desde
a tarde de 25/09): o parcial não zerava string nenhuma (0 inativas falsas em 1.017), mas a régua de inversor desligado
(potência < 5% da mediana) caía nele — às 14:48, 3 min depois de abrir o quarto, 21 inversores "desligados" na Colíder
1 e 8 na Colíder 2, contra 0 e 0 com o quarto fechado. A última leitura da RenoGrid fica ~15 min atrás, e é de propósito.
Na tela, `curvaSVG(..., unit)` recebe 'W' na RenoGrid e 'A' nas outras.

## Athon pelo scadaGridco, com a SunOp de reserva (25/11/2026)

Levi: "no SCADA da Grid agora tem as usinas da ATHON. Eu gostaria que todos os gráficos de string fossem puxados desses
dados da API do SCADA da Grid. E caso caia, aí vai ter de backup a API ali do SunOp"; "vai ter que ter o de para do SCADA
da Grid, para tá batendo a informação de string esperada e tudo mais"; "tem que abrir rápido, carregar rápido e ser fácil
de utilizar".

- **Não é aba nova.** O scadaGridco entra POR BAIXO da Athon, no lugar do `/v2/last_values` e do histórico analógico da
  SunOp, nos pathnames dela (`CPP100.INV_3.MEDIDAS.STR.I_PV7`): `_sunop_last_values_multi` (a linha da usina, só quando o
  pedido é o da tabela de strings — a ETM e o resto seguem pela SunOp), `_sunop_plant_build` (o drill) e
  `_sunop_strings_curva` (a curva, com a referência da usina na chave própria da `str_med_cache`: a amostra de 1 min do
  supervisório não se compara com a da SunOp). As esperadas (`ESPERADO_INV`), as strings trancadas, os tickets e o
  acompanhamento seguem pela chave da Athon (INV_N, I_PVn). A linha, o drill e a curva levam `fonte_strings`
  ("scadaGridco" ou "SunOp"); o log diz quando uma usina troca de fonte (`[Athon] CPP100: strings pelo ...`).
- **As ocorrências de string e o backfill da Falhas também (09/12/2026).** Até ali só a tela lia o scadaGridco: a régua
  das ocorrências (`_sunop_strings_eventos`) e o backfill (`_falhas_backfill_sunop`) seguiam baixando da SunOp a corrente
  de todas as strings dessas usinas, a cada volta (cota gasta com o que o supervisório já tem). Agora a usina do
  `_athon_sg_cfg` fica fora da baixa única da SunOp e o `_sunop_strings_curva`, sem `hist`, lê o scadaGridco; caiu ou veio
  vazio, a SunOp, usina por usina (Levi: "SIM"). A régua trabalha numa grade de 10 min: a amostra de 1 min não muda a
  conta. O registro segue na chave `sunop`. **Ainda pela SunOp nessas usinas:** ETM, PR e a potência ativa da Sala
  (`_pa_ler_sunop`); nenhuma da Athon tem estação no supervisório (sem ETM nem PR por lá). MRO100 e TIM100 seguem
  esperando a Automação (ver o comentário da lista fixa). Prova: `tests/test_athon_ocorrencias_pelo_scada_09_12.py`.
- **Os trackers da CPP100, da SMP100 e da TIM200 também (09 e 10/12/2026).** A curva de tracker é o maior gasto da cota
  da SunOp. A usina com `"trackers"` na lista fixa lê a curva do dia no scadaGridco (`_athon_sg_trk_hist`, pelo
  `_sg_trk_curvas_dia`) e a põe no MESMO cache da SunOp (`trk_hist`), nos pathnames dela, na grade de 15 min mais o ponto
  de agora: a régua, os tickets, o "parado desde" e as ocorrências não mudam de chave nem de código. O ponto de troca é
  um só, `_sunop_trk_curvas`; a baixa única (`_sunop_trk_curvas_varias_`) deixa a usina de fora. `ATHON_SCADA_TRK=0`
  desliga. Os nomes e os pathnames dos trackers seguem vindo da metadata da SunOp. Prova:
  `tests/test_athon_trackers_pelo_scada_09_12.py`.
  - **O de-para.** `"ordem"` = o tracker N de lá é o TRK_N da SunOp (CPP100 e SMP100, conferido nos travados de 09/12
    às 17:45: CPP100 28, 39 e 41; SMP100 18, 49, 78 e 83, ao centésimo de grau). Um dicionário `{equipamento: N}` = o
    de-para escrito (`_athon_sg_trk_equip`). **A TIM200 é RODADA (10/12/2026):** o supervisório começa pelo tracker 46
    da SunOp (o equipamento 1 é o TRK_46, o 66 o TRK_111, o 67 o TRK_1 e o 111 o TRK_45). Conferido sem gastar a SunOp,
    pelas paradas que ela já tinha dado (`trk_eventos.json` do PC) contra a curva do supervisório em 24, 26 e 28/11 e em
    01 e 02/12: das 18 paradas com janela, 15 estão paradas no mesmo tracker pela rotação (as outras 3 mexeram 5 a 6°
    com a usina mexendo 20 a 111°) e 4 pela ordem; dos "parado" do dia inteiro, 19 de 21 contra 2 de 21. **Ficam na
    SunOp:** a JCD100 (60 trackers no supervisório para 119 na SunOp, espera a Automação) e a MAB200 (nenhum lá).
  - **O 0,0 EXATO é buraco de leitura, não ângulo (10/12/2026).** O supervisório grava 0,0 para o tracker de que não tem
    ângulo: o 5 da SMP100 (288 de 288 pontos em 09/12, o dia inteiro em 10/12) saía "parado" em produção sem estar, e a
    CPP100 teve em 10/12 às 08h um 0,0 isolado em 55 dos 63 trackers e no alvo. Ângulo lido tem decimal (0,31°, -0,3°).
    O 0,0 sai da curva e do alvo (`serie`): o tracker sem ângulo nenhum fica sem curva e a régua o dá "sem comunicação".
    Medido na curva real da SMP100 de 09/12: 7 parados com o 0,0 contando, 6 sem ele (só o 5 mudou); CPP100 de 10/12 e
    TIM200 de 08/12, a mesma contagem. O preço: o tracker que cruza o 0,00 exato perde aquele ponto (1 ponto de 1
    tracker na TIM200 de 09/12).
  - **A reserva (vai pela SunOp):** o supervisório caiu; o histórico de hoje não respondeu (`_sg_trk_sem_hist`); ele
    trouxe a curva de menos de 90% dos trackers; o dia está fora dos 45 que ele guarda; **hoje, nenhum tracker leu nos
    últimos 30 min** (`ATHON_SG_VELHA_S`, o prazo das strings); **o dia tem buraco**: o tracker do meio tem menos de 90%
    dos quartos de hora (hoje até o último ponto, dia fechado até as 23:45). As duas últimas são de 10/12/2026: a TIM200
    parou de mandar tracker ao supervisório em 09/12 às 17:50, com a CPP100 e a SMP100 lendo, e só voltou às 08:20 de
    10/12; os 111 seguiam na lista com a curva parada (a cobertura conta trackers, não horas) e a usina ficaria muda em
    vez de ir pela SunOp. O dia com buraco fica INTEIRO na SunOp: a curva curta do supervisório perderia para a dela na
    guarda anti-encolhimento (`_sunop_trk_funde`) e a tela ficaria com a leitura velha. O motivo de cada volta à SunOp
    fica em `_athon_sg_estado[(usina, "trackers")]`.
- **O de-para** (`scadagridco.FONTES["athonscada"]`): equipamento do supervisório → inversor do cadastro, fechado PELO
  VALOR (a energia do dia de cada equipamento contra o kWh do inversor na aba do BD_Performance, 23 e 24/11/2026, ao
  centavo); o inversor do cadastro → INV_N da SunOp pelo `EQUIP_NAMES`. O decidido na tela De-para vence
  (`_sg.nome_inversor`). Entraram CPP100 (14), SMP100 (20), TIM200 (20; o 5 é o 2.4 e o 8 é o 2.1, fora da ordem da SunOp)
  e MAB200 (50; 11, 19 e 26 desligados, pela ordem). **JCD100 entrou em 07/12/2026** (Levi: "No SCADA gridco já temos 6
  usinas no tempo real, o que falta para adicionarmos na sala de controle?"): 18 de 20 ao centavo em 04, 05 e 06/12, o 19
  = Inversor 9.2 e o 20 = Inversor 9.1 (fora da ordem da SunOp); o 13 e o 14 pela ordem (6.3 e 6.4), porque **o
  BD_Performance da JCD100 repete no 6.3 o kWh do 6.1 e no 6.4 o do 6.2, ao centavo, desde junho/2026** (no supervisório
  os dois geram com valor próprio; os dois leem 17 strings, como os outros da UG 06). Ao vivo às 14:3x de 07/12: 20 de 20
  inversores e as 356 strings esperadas com corrente, a usina em 1,3 s. Ficam na SunOp: MRO100 (o supervisório tem 22
  equipamentos para os 25 do cadastro; o 1 a 12 nunca tiveram leitura boa, `communication_fault` 28, e os 10 que leem são
  o 1.1 a 1.10; faltam o 1.11 a 1.13 e a UG 02: pedido à Automação em 07/12), TIM100 (19 para 50, sem dado), MAB100, MTS100 e MTS200 (fora do supervisório). Entram quando
  fecharem pelo valor: **`python plataforma/athon_depara_valor.py <USINA> --bd <BD_Performance.xlsx>`** (07/12/2026) faz a
  conta (o supervisório contra a aba da usina no BD, 3 dias, ao centavo, o mesmo par em todos), diz o que falta (sem
  leitura, sem par, ambíguo, coluna do BD que repete outra) e devolve o bloco para colar na lista; sai 0 só quando a
  usina cobre todos os inversores. A API do BD (`/db_performace`) agora só responde na rede interna: o script lê o
  .xlsx, copiado para uma pasta temporária antes de abrir.
- **A reserva:** a usina vai pela SunOp, no mesmo pedido, quando o de-para não cobre TODOS os inversores da metadata, o
  scadaGridco não respondeu (o 502 de 25/11/2026 à tarde), ou não há leitura boa de nenhum inversor nos últimos 30 min.
  `ATHON_SCADA=0` no ambiente desliga tudo (volta a SunOp inteira).
- **Sem a metadata da SunOp** (`_athon_sg_meta`, 25/11/2026 à noite): a SunOp parou no teto às 14:50 e o servidor
  reiniciou às 17:58 (o push); sem a metadata na memória nem o caminho do scadaGridco rodava e a tabela inteira segurou as
  14:50. Agora a usina do scadaGridco monta a dela (os INV_N do EQUIP_NAMES, as strings que o supervisório manda e as
  esperadas, nos mesmos nomes de path), guardada 6 h FORA do `meta` da SunOp (quando ela volta, vale a dela), e entra na
  tabela mesmo sem a lista de usinas da SunOp (`_athon_sg_usinas`). Medido às 22:11 nesse estado: as quatro pelo
  scadaGridco em 2,5 s, o drill em 0,1 s.
- **A pausa da SunOp não para a tabela da Athon** (`_prewarm_filtra_noturno`): na pausa (domingo, teto do dia) o worker
  pula as tarefas da SunOp; a tabela da Athon ("SunOp") segue quando há usina pelo scadaGridco (25/11/2026: a SunOp no
  teto às 14:50 e a tabela parada até o dia seguinte com o supervisório respondendo). Não toca a SunOp: o `_sunop_req` não
  vai à rede na pausa, e as usinas dela seguram a última linha boa. ETM, trackers e Axis seguem pulados.
- **A SunOp parada** (domingo, teto do dia, borda): com parte da tabela pelo scadaGridco, ela tem leitura e o
  `_sunop_guarda_vazio` (que segurava a tabela INTEIRA quando nenhuma linha lia) não dispara. `_athon_retem_linhas` faz o
  mesmo usina a usina: a da SunOp sem leitura fica com a última linha boa dela (`retido`) se a SunOp está pausada ou se a
  linha tem menos de `SUNOP_RETENCAO_MAX_S`; senão, "sem dados", como antes. As do scadaGridco seguem ao vivo.
- **Velocidade e cota:** um pedido ao supervisório por usina (`/api/mqtt/<usina>`, 0,1 a 0,4 s medido em 25/11/2026)
  no lugar dos lotes do last_values; a usina do scadaGridco não gasta cota da SunOp. A curva de hoje vem aos pedaços
  (`_sg_curvas`, um pedido por inversor só na 1ª vez do dia, depois só o que chegou).
- **Medido em 25/11/2026 17:37** (dado real, a SunOp proibida no teste): as quatro pelo scadaGridco, 14/14, 20/20, 20/20 e
  50/50 inversores, leitura de 2 min antes; a SunOp do servidor estava parada desde as 14:50.
- Prova: `tests/test_athon_scadagridco_25_11.py` (a linha e o drill sem pedir a SunOp, o de-para fora da ordem, a curva
  sem a trancada, e a reserva quando o supervisório cai, fica sem leitura boa, o de-para não cobre ou o `ATHON_SCADA=0`).

## O gêmeo digital pelo SCADA da Grid (30/11/2026)

Levi, 30/11/2026: "ok, começa com Irecê 2 e CPP100, com o aviso". O gêmeo (`gemeo/`, serviço à parte) **não fala com o
supervisório**: a regra da Automação é uma chamada por vez, no servidor que também opera as usinas. A plataforma GUARDA o
que o worker JÁ lê e o gêmeo lê dela, como os trackers da 2C (`/api/gemeo/trackers`).
- **O que grava** (só o worker: `_gemeo_sg_grava` recusa com `_MODO_WEB`): `_p_dado("gemeo_sg")/<pid>/<AAAA-MM-DD>.json`
  (no PC e no servidor sem `GRIDCO_DADOS_DIR`, `plataforma/gemeo_sg/`, fora do git), só das usinas de `GEMEO_SG`
  (`{"irece_2": "greenyellow", "cpp_100": "athonscada"}`), 60 dias (`GEMEO_SG_DIAS`, poda a cada gravação). Os
  inversores saem da varredura das falhas (`_falhas_sg_varre`, 30 em 30 min, 07h a 18:30 e uma depois), pela curva que ela
  ACABOU de ler (`CurvasDoDia.guardada`: sem pedido, nem com a cópia vencida); a estação, da ETM (`_sg_etm_build`, 15 em
  15 min; a de mais leituras). `p_ac` em kW e POA/GHI em W/m², média de 5 min carimbada no começo do balde; cada inversor
  leva o nome no supervisório (`scada`, hoje "inversor-NN" na Irecê 2) e, na Athon, o INV_N da SunOp pelo EQUIP_NAMES
  (`sunop`). Os inversores entram um a um (o que falhou numa volta fica com a curva da anterior). **Na Athon, as strings
  também** (`strings`: {"n": [[HH:MM, A]]}, desde 07/12/2026, Levi: "Não tem string do CPP100 no SCADA?"): a curva do
  inversor traz as correntes no MESMO pedido; string n = I_PVn da SunOp (o par da tabela de strings da Athon).
- **A CPP100 (Athon)**: não está no `_SG_CACHE`, e a varredura pede a curva dos 14 inversores aos pedaços
  (`_gemeo_sg_athon`: 14 pedidos incrementais por volta, a 1ª do dia traz o dia inteiro), só porque está no `GEMEO_SG`.
  `ATHON_SCADA=0` ou o supervisório sem token: nada. As outras da Athon não são perguntadas. No gêmeo ela é HÍBRIDA: os
  inversores e as strings vêm daqui; a estação e os trackers seguem pela SunOp, que deixou de pedir os inversores e as
  strings dela.
- **Temperatura**: o `weather` do supervisório pode mandar `module_temperature` e `air_temperature` (a etm-01 da
  Araputanga manda; `ambient_temperature` também é lido); `scadagridco.serie_estacao` as leva e o arquivo as guarda quando
  vierem. A GreenYellow, pela doc de 11/11, manda POA, GHI, POA traseira e chuva.
- `GET /api/gemeo/scada/<pid>?ini=&fim=` (AAAA-MM-DD, até 60 dias; padrão hoje): fora do portão da sessão (`/api/gemeo/`)
  e com o portão do gêmeo (`X-Gemeo-Senha` = `GEMEO_SENHA`, 401 sem ele; 404 fora do `GEMEO_SG`). Lê SÓ o disco.
  `{"inversores": {"Inversor 1.1": [[ts, kW]]}, "codigos": {nome: {"scada", "sunop"}}, "strings": {nome: {"n": [[ts,
  A]]}} (só a Athon), "estacao": {"poa", "ghi",
  "temp_modulo", "temp_ar"}, "dias", "atualizado", "fuso"}`; carimbo com o fuso escrito (`GEMEO_SG_FUSO`, "-03:00", o de
  `scadagridco.TZ`) — a rota dos trackers manda um "Z" falso (`gemeo/gemeo/ingest/plat.py`), aqui não.
- **Usina nova no gêmeo pelo SCADA**: entra no `GEMEO_SG` (aqui) E no `gemeo/config.toml` (piloto, `[usinas.detalhe]`
  com `fonte = "scada"` e o de-para, ou `scada_ref` na usina de outra fonte). A Análise avisa sem temperatura (`sem_temperatura`).
- Prova: `tests/test_gemeo_scada_30_11.py` (a varredura sem pedido a mais, a Athon só pela CPP100 e aos pedaços, a estação
  com as temperaturas, o web que não grava, a poda, a rota com o segredo e o fuso); o lado do gêmeo em
  `gemeo/tests/test_ingest_scada.py`.

## GreenYellow, Sal Energia e Apolo pelo scadaGridco (06/10/2026; Apolo 29/10/2026)

Levi: "OS para tempo real e histórico das UFVs da Green Yellow", "separe green yellow e sal energia", tempo real "igual
às outras fontes", histórico "só até 45 dias" (é o que a API guarda). A fonte é o supervisório da Automação Grid Co.
(`https://app.gridco.com.br/supervisorio`, documento "API do scadaGridco — como puxar os dados"): só GET, cabeçalho
`X-API-Key`, token em `SCADAGRIDCO_URL`/`SCADAGRIDCO_TOKEN` no tokens.txt (nunca no código nem em print; vazou, pedir
troca à Automação). Sem token ou com token errado a API responde **302 para o login**. Tudo da API mora em
`scadagridco.py` (puro, menos o `get()`); o `app.py` tem a linha, o drill e a curva no bloco "scadaGridco".

- **ETM pelo scadaGridco, 11/11/2026** (Levi: "GreenYellow e Apolo não estão mostrando ETM, tá certo isso??"): a estação
  vem como o equipamento `weather` do gateway MQTT, e a plataforma não lia. Agora `scadagridco.etm_do_dia` busca a série
  do dia no `/api/telemetria` com `tipo=weather` (o "-" do ponto sem sensor é sem leitura, a leitura com
  `communication_fault` ruim é lacuna) e `_sg_etm_build` aplica o MESMO `_diagnostico_etm` das outras fontes; rota
  `/api/<greenyellow|salenergia|apolo>/etm/analise`, cache de 15 min montado pelo worker. Têm estação: Castelo do Piauí,
  Cedro (4 estações; vale a de leitura mais recente para a Cedro 1 e a 2), Demerval Lobão, Irecê 2 e Macaíba. A Apolo
  não tem estação na API (aba vazia, certo assim) e a Sal Energia é Modbus sem leitura. `pluviometro` diz se o
  pluviômetro mandou número no dia (na Macaíba vem "-").
- **Marialva no Axis, 11/11/2026** (Levi: "Foi incluída Marialva no ScadaGridCo, pode inserir em Axis do tempo real"):
  fonte `axisscada` (rótulo "Axis") no `scadagridco.py`, equipamento N = Inversor 1.N, provisório. Não tem aba nem card
  próprios: `/api/axis/data` junta as linhas dela (`_axis_com_scadagridco`), o drill e a curva da Axis (`/api/axis/plant`
  e `/api/axis/curva`) vão ao scadaGridco quando a usina é dele, e o rollup a soma no card da Axis. Usina nova do cliente
  Axis no supervisório entra pela descoberta (`_SG_FONTE_DO_CLIENTE["axis"]`). **PE II e PE III, 12/11/2026** (Levi: "Igor
  adicionou PEII de Axis. Veja se subiu"): o supervisório escreve "PE II"/"PE III" e o cadastro "PEII"/"PEIII"; pela chave
  solta "PE II" vira "pe2" e "PEII" fica "peii", e não casavam. A descoberta compara também o nome SEM ESPAÇOS, só quando
  ele é de uma usina só (`_sg_classifica`, `do_cadastro`). Inversor pelo nome do equipamento (N = Inversor 1.N),
  PROVISÓRIO: o histórico delas no supervisório começa em 12/11; fechar pelo valor quando houver dia em comum com o BD. A
  PE II manda o `serial_number` de cada inversor (25 de 25; a PE III, 0 de 10); o cadastro não tem número de série, então
  ele ainda não serve ao de-para. O drill do Monitoramento mostra o SN ao lado do nome do inversor (`serial` do drill do
  scadaGridco; Levi, 12/11/2026: "mostre o SN do inversor no drill da Axis"), em toda fonte que o mandar.
  **Linhares 1, 08/12/2026** (Levi: "Inclua Linhares da Axis na sala de controle!"): o supervisório escreve "Linhares"
  e o cadastro "Linhares 1", e a descoberta não casa (nem pela chave solta nem sem espaços): entrou na lista fixa da
  `axisscada`, como a Macaíba na GreenYellow. Equipamento N = Inversor 1.N, PROVISÓRIO: o BD_Performance da Linhares 1
  parou em 24/11 e o histórico do supervisório começa em ~25/11, sem dia em comum para fechar pelo valor (quando houver,
  `athon_depara_valor.casar` faz a conta). O que confere: as strings por grupo, o 1 a 4 com 17 e o 5 a 10 com 16, como o
  cadastro. Ao vivo às 10:12 de 08/12: 10 de 10 inversores e as 164 strings esperadas com corrente, a leitura em 0,06 s. A
  fonte Axis não é governada na tela Fontes do tempo real: entra sem o "incluir".
- **Gravatá II, Iramaia II (Apolo) e Macaíba (GreenYellow), 10/11/2026** (Levi: "Usinas da Apolo no tempo real, na nossa
  API já temos Iramaia e Gravata, por gentileza inserir"; "Em greenyellow também temos macaíba"). A descoberta casa pelo
  NOME e o supervisório escreve "Gravata II Apolo", "Iramaia II apolo" e "Macaíba", contra "Gravatá II", "Iramaia II" e
  "Macaiba 1" no cadastro: nunca entravam. Agora estão na lista fixa do `scadagridco.py`, com o de-para: na Apolo,
  equipamento N = Inversor 1.N (a numeração do SmartLogger, conferida contra o BD em outubro; o padrão das strings bate);
  na Macaíba, PROVISÓRIO pela ordem (1 a 8 = UG 01, 9 a 15 = UG 02; todos com 14 strings). A Apolo não é controlada pela
  tela Fontes do tempo real e entra sozinha; a GreenYellow é, e a Macaíba precisa do "incluir" lá. Os trackers delas
  (Gravatá 48, Iramaia 45, Macaíba 90 tracker_ncu) vêm pela mesma rota dos trackers, sem código novo.

- **Duas fontes, dois cards na Entrada** (`greenyellow`, `salenergia`; cliente da Info Geral "Greenyellow" e "Sal
  Energia"). A Sala de controle não mostra a Sal Energia desde 10/12/2026 (`FORA_DA_SALA`, na seção da Sala). Tabela, drill, Curva das strings (hoje e até 45 dias), CSV, rollup do macro e a aba de Falhas. Trackers da
  Castelo do Piauí e da Cedro desde 03/11/2026 (abaixo). Sem ETM (a Castelo do Piauí manda 1 `weather` e a Cedro 4, que
  ainda não entram), sem sino e sem Ocorrências (como a RenoGrid). A Apolo (abaixo) é a 3ª.
- **GreenYellow = gateway MQTT**: tabela/drill por `/api/mqtt/<usina>` (1 pedido, 0,1 s); curva por `/api/telemetria`
  **um inversor por pedido** (`indice=N`: 2,5 MB e 0,5 s; a usina inteira de uma vez são 19 MB e 22 s), 1 ponto por
  minuto. A de hoje vem aos pedaços (`apos_ts`, `CurvasDoDia`), a de dia passado fica 6 h. O histórico é pedido pelo
  NOME do equipamento (`equipamento=`): o `indice` só filtra quem tem nome numérico ("1"), e a Cedro ("inversor-01")
  voltava vazia; na Demerval e na Irecê os dois dão o mesmo.
- **As usinas são descobertas na API** (11/10/2026, Levi: "Na API que está puxando as UFVs da GreenYellow não está
  aparecendo todas as UFVs"): a lista fixa tinha só a Demerval Lobão e a Irecê 2, e o supervisório já lia a Castelo do
  Piauí (16 inversores) e a "Cedro 1 e 2" (20). O worker lê `/api/usinas` e `/api/mqtt` de hora em hora
  (`_sg_descobre_se_preciso`), classifica pelo CLIENTE do Info Geral (outro cliente fica de fora: Santo Inácio XII é
  Thopen, Crateús é RenoGrid, Boa Esperança do Sul é de outro) e grava `sg_usinas_descobertas.json` (o web relê pelo
  mtime, `_sg.ATUALIZAR`). "X 1 e 2" que o cadastro tem como duas usinas vira duas, cada uma com o seu grupo de
  equipamentos: a Cedro 1 e a 2 são `cedro_1`/`cedro_2`, com `scada: "cedro"` (o id da URL). O nome dos inversores vem do
  NOME do equipamento (`inversor-03-12` = 2º grupo, nº 3 → Inversor 2.3; nas Cedro, Inversor 1.3 de cada uma),
  PROVISÓRIO (o histórico delas no supervisório começa em 11/10 e o BD vai até 06/10: sem dia em comum para fechar pelo
  valor) — a tela De-para mostra o aviso e decide. A usina descoberta entra na fonte e espera a liberação nas Fontes do
  tempo real. Balsas 1, Icó 2 e Macaíba 1 ainda não estão no supervisório.
- **Sal Energia = Modbus**: `/api/inversores/<usina>` e `/api/dados/string` (5 min). Em 06/10/2026 as cinco estavam com
  `read_error: TimeoutError` e 0 kW desde pelo menos 17/09 (o supervisório não lê os inversores; o BD_Performance tem
  geração delas): na tela, **sem comunicação**, que é o que elas estão para a fonte. Campos Modbus conferidos na Boa
  Esperança do Sul (`string_NN_i`, `active_power_w`, `daily_energy_kwh`).
- **De-para dos inversores POR VALOR** (`scadagridco.FONTES`): energia do dia do scadaGridco × kWh diário da aba do
  BD_Performance, 27 a 30/09. **Irecê 2: ordem natural desde 01/10** (1 a 10 = 1.1 a 1.10, 10/10 em 01, 05 e 09/10; o de-para de 27 a 30/09, 4 = 1.8 e 7 = 1.4, só batia em setembro). A
  Demerval Lobão tinha só a UG 01 (12 de 20, 1 a 12 = 1.1 a 1.12). **O supervisório renomeou os inversores da
  Demerval (04/11) e da Irecê 2 (05/11) de "N" para "inversor-NN"** e as duas ficaram com ZERO inversor no tempo real
  até 17/11 (Levi: "As strings de demerval e irece 2 não estão aparecendo?"). O conserto é o `apelidos` do
  `scadagridco.FONTES` ({nome no supervisório: chave aqui}): a chave do equipamento continua "N" (é por ela que estão
  guardadas as trancadas, o acompanhamento e o de-para decidido na tela), a pergunta à API vai com o nome novo
  (`equip_no_supervisorio`) a partir da data da troca (`apelidos_desde`); o dia de antes é pedido pelo nome
  antigo e o dia da troca pelos dois. Na mesma troca a UG 02 da
  Demerval passou a vir ("inversor-NN-12" = Inversor 2.N, pela ordem, provisório): a linha conta os inversores que a
  fonte lê, agora os 20. Renomeou de novo? Uma leitura de `/api/mqtt/<usina>` mostra os nomes de hoje. **Sal
  Energia vai pela ORDEM do cadastro, provisório** — fechar por valor quando o supervisório voltar a ler.
- **Esperadas pelo nome de exibição** (`ESPERADO_INV_DISP`, no `load_equipamentos`): essas usinas não têm "Equipamento
  Supervisório" no cadastro, e o `ESPERADO_INV` é por ele. 14 strings por inversor nas duas da GreenYellow; o Huawei manda
  28 entradas, e string acima das esperadas só entra se tiver corrente.
- Regras da Automação que o código segura: **uma chamada por vez** (`scadagridco._LOCK`: o mesmo servidor opera as
  usinas), busca incremental, `communication_fault` 192 = leitura boa (lacuna é sem comunicação, nulo não é zero).
  `data_hora` é hora local (UTC−3), `ts` é epoch. O contador `total_daily_energy` pode amanhecer com o valor da véspera.
- **Aba de Falhas**: `_falhas_sg_varre` (dentro do `_falhas_loop`, de 07h a 18:30 e uma depois) registra a régua nova
  sobre a curva de hoje de cada inversor; usina sem leitura não é perguntada. Tem prazo (`FALHAS_SG_PRAZO_S`, 5 min,
  21/12/2026): a 1ª busca do dia baixa o dia inteiro de uns 100 inversores, um por vez, volta a ser a 1ª a cada reinício, e
  o pacote de todas as usinas esperava por ela (mais de 25 min depois do reinício das 18:55). A usina que ficou sem a vez
  segue com o último registro e vai na frente na volta seguinte; o dia só fecha quando todas passaram.
- Inversor lendo e sem string ativa (noite) é "desligado" no drill, sem diferença — como na RenoGrid e na Athon. De dia,
  com os outros gerando, ele sai da conta (`inv_desligados`) e deixa a usina vermelha na Sala (`inv_off`, desde
  28/12/2026; ver "Quem pinta a usina é o `inv_off`").
- **Apolo = 3ª fonte (`apolo`, card "Apolo", 29/10/2026)**. Levi: "As API que tem as mesmas UFVs da GreenYellow também
  soltou Rio do Peixe 1 e 2 que é da Apolo, traga para o tempo real". O mesmo gateway MQTT da GreenYellow; igual a ela em
  tudo (card, tabela, drill, Curva das strings, CSV, rollup, aba de Falhas, relatório Potência ativa, De-para de
  equipamentos, Fontes do tempo real, ponte do Nexus). Cliente "Apolo" na Info Geral → `apolo` (`_SG_FONTE_DO_CLIENTE`):
  usina nova da Apolo que aparecer no supervisório (Ibipeba, Gravatá II e Iramaia II estão no cadastro e ainda não no
  supervisório) entra pela descoberta. Fonte nova nas Fontes do tempo real nasce **não governada** (sem a foto de
  migração): a Rio do Peixe entra direto; para controlar pela tela, tirar a "foto de hoje" da fonte.
- **Rio do Peixe I e II (`rio_do_peixe_1_2`)**: 20 equipamentos `inverter` ("1" a "20", 28 entradas `string_N_current`,
  `active_power` em kW, `daily_active_energy`, temperatura em `temperature_internal`), 3 `relay` (proteção/disjuntor) e
  96 `tracker_ncu` (desde 03/11/2026; em 29/10 era 1, a NCU). **Sem estação** (sem POA/GHI). O cadastro (sem "Equipamento
  Supervisório", liga pelo nome de exibição) tem **20** inversores em quatro grupos de cinco, 1.1 a 4.5: 384 strings, 18 em
  1.4, 1.5, 2.1, 2.2, 3.4, 3.5, 4.1 e 4.2 e 20 nos outros. **O equipamento N é o N-ésimo do cadastro**, o mesmo de-para da
  recoleta e do coletor, que bate ao centavo com o export do supervisório da Apolo (12, 14, 17 e 24/11/2026).
  - **Do 15 ao 20, a chave daqui não é o número do supervisório** (28/12/2026). Até novembro eram 21 equipamentos, com o 15
    cópia do 14 e de fora do de-para. O supervisório tirou a cópia e renumerou tudo, o histórico junto; em 26/11 isso foi
    corrigido no coletor e na recoleta, e o tempo real ficou para trás. Até 28/12 a Sala dizia 19 inversores e 364 strings: o
    3.5 não aparecia (nem curva nem ocorrência: parado, ninguém veria) e o 4.1 a 4.5 saíam com o nome do vizinho, que é o que
    iria na OS. O conserto é o `apelidos` (o 15 de lá é o "16" daqui, até o 20, que é o "21"), como na Demerval: a chave
    segue a velha porque é nela que estão as 176 strings trancadas e as decisões da tela (17/11/2026), e assim nada precisou
    ser gravado. **Não troque a chave para 1 a 20 sem mover as trancadas**: com a leitura de 28/12, o 4.3 fica com −2 falso
    (as entradas 6 e 25 trancadas) e o 3.5 com dez entradas sem placa acusadas. Sem `apelidos_desde`: em 14/11 o nº de série
    e as strings de cada um já respondem pelo número novo.
  - As telas do De-para mostram o número do supervisório ao lado da chave (`scadagridco.rotulo_na_fonte`: "INV 15" na linha
    "id 16"; no editor, "a API: equipamento 15"). Sem isso, quem conferisse contra o supervisório "corrigiria" seis certos.
  - **A fonte renumerou ou renomeou? Muda nas DUAS listas, a daqui e a da recoleta**: o
    `test_o_tempo_real_e_a_recoleta_dao_o_mesmo_nome_a_cada_equipamento` (`tests/test_scadagridco.py`) compara as usinas que
    estão nas duas. **A tela não acusa sozinha**: nas fontes do scadaGridco os inversores e as strings esperados da linha são
    os dos equipamentos que chegaram, e a Rio do Peixe passou o mês dizendo 19 de 19 e 364 de 364, diferença 0.
  - As entradas vivas ficam espalhadas pelas 28 (no 1.1: 2–4, 6–12, 16–18, 21–23, 25–28); as sem placa estão trancadas. O
    gateway fica **fora de madrugada** (29/10 01:10: `online` false, todos `stale` desde 21:48): a linha sai "sem
    comunicação" à noite.
- **Trackers pela API de rastreadores** (03/11/2026, Levi colou a doc nova da Automação: "já adapta para a plataforma").
  Substitui a NCU única de 29/10 ("traga a NCU como tracker e nomeie como NCU", `trackers: {"1": "NCU"}`): a Rio do Peixe
  passou a mandar os **96 trackers do campo** (`tracker_ncu` "1" a "96"), sem NCU agregada — o "1" agora é o tracker 1, e a
  NCU saiu da configuração. Duas leituras por usina (`scadagridco.py`, seção "Trackers"):
  - `/api/trackers/<usina>` = o **agora** (posicao_atual/alvo, `sem_comunicacao`, `stale`, `alarmes`, `ts`): 0,01–0,2 s,
    pedido a cada montagem. Usina sem tracker dá `total` 0 e não pede o histórico (Demerval Lobão, Irecê 2; a Sal Energia
    é Modbus e nem é perguntada).
  - `/api/trackers/<usina>/historico?dia=&passo=5` = a **curva** (`instantes`, UM `alvo` da usina, `posicao` por
    tracker): uma chamada por usina do supervisório e dia (`HistoricoTrackers`: hoje por 15 min, dia passado por 6 h).
    **Passo 5, não os 15 da SunOp** (`TRK_CURVA_PERIODO`): em 03/11 às 09:50, a mesma régua sobre o passo 1, 5 e 15 deu
    os MESMOS parados com 1 e 5 (Castelo 84, Cedro 0, Rio do Peixe 1) e 96 na Castelo com 15 — o balde guarda a ÚLTIMA
    leitura, não a média da SunOp, e 12 trackers que mexem pouco viravam "zero o dia todo". Custo igual (Castelo 26 s nos
    dois, Cedro 17–20 s, Rio do Peixe 13–17 s, Ipixuna 11 s). O ponto vai no FIM do balde [instante, instante + passo)
    (o último do dia em 23:59 do mesmo dia; o em curso no agora). Prova: Araputanga 02/11 (passo 15), os 59 trackers
    contra a API PV, diferença média 3,56° no rótulo da API e 0,57° no fim do balde.
  - Régua = a da 2C (`_trk_analise_curvas`), **sem limite novo**; do agora vêm o ponto mais novo (`junta_agora`), o
    `sem_comunicacao` (o da fonte OU `stale` = sem comunicação, não verde; sem curva no dia também) e os `alarmes`, que vão
    no tracker como estão (título do chip "alarmes do supervisório"; a régua não tem regra para eles). Em 03/11 nenhum
    tracker tinha alarme; o `flh_com` está em 1 em todos os que leem, nas cinco usinas, girando ou não (no `/api/mqtt`).
  - Nome = o do supervisório ("tracker-ncu1-001" na GreenYellow, "1" a "96" na Rio do Peixe), na ordem dos números
    (`_trk_num_tracker`: ncu1-001, ncu1-002… antes da ncu2-001; a API manda intercalado).
  - **Castelo do Piauí**: 128 (`tracker-ncu1-` 66 e `-ncu2-` 62). **Cedro**: 68, todos `tracker-ncu1-001` a `-068`, numa
    linha só, **"Cedro 1 e Cedro 2"** pela chave da Cedro 1 (`_sg_trk_grupos`): o supervisório não separa, o cadastro não
    tem a quantidade de trackers delas (Info Geral sem "Qnt. Trackers", sem aba de trackers) — sem prova, não se divide
    (34+34 seria chute). Quem trouxer a separação (quais NNN são da Cedro 2) liga aqui. A linha entra se uma das duas está
    no tempo real. Entrada: os parados contam pela chave, no card da Cedro 1.
  - Abas: `/api/greenyellow/trackers` e `/api/apolo/trackers` (+ drill `/<pid>` e gráfico `/<pid>/chart`), montadas pelo
    worker (`_gy_trk_cache`, `_apo_trk_cache`, no snapshot `gy_trk`/`apo_trk`); a Entrada conta os parados SÓ do pacote
    (`_sg_parados_rows`), e só onde há o token. Fora da subaba Parados/Ocorrências (`_TRK_SUB_FONTES`). No registro de
    ocorrências (`trk_eventos`, `FONTES_TRK`) desde 14/12/2026, gravado pelo worker na montagem da aba (ver "Trackers
    da GreenYellow e da Apolo no registro de ocorrências"). **Relés e ETM não entram.**
  - Custo no `_LOCK` (uma chamada por vez): a cada 15 min ~55 s de histórico (Castelo + Cedro + Rio do Peixe) na fila do
    supervisório, junto das strings; entre um e outro, só o agora (0,01–0,2 s por usina).
  - **O que o dado real deu (03/11, 10:03, passo 5)**: Castelo 128, **102 parados, todos "sem comunicação"**: 103 dos 128
    leem 0,00° o dia inteiro no supervisório (e o `alvo` da usina vem 0,0 o dia todo), que a régua chama de sensor morto
    (o caso TIM100: > 90% das leituras em 0,00 na janela 06–18 h) e conta como parado. O `/api/trackers` diz
    `sem_comunicacao` 0 para eles: é a régua da plataforma, não a fonte, que os marca. Cedro 68, 0 parados, 46 "leve"
    (desvio leve da régua freeze-based; 44 com o passo 1). Rio do Peixe 96, 1 parado (o 76, "sem comunicação" pela
    fonte).
- **2C fica pela API PV** (03/11/2026), embora o supervisório tenha os trackers dela: **Ipixuna do Pará** (122
  `tracker_ncu`) e **Araputanga** (59 `tracker_ncu` + 10 inversores). Comparado com a curva da API PV (a mesma da aba da
  2C, `_2C_TRK_FAIXAS`): na Araputanga são os mesmos 59 na mesma ordem (1–59 = Tracker 1.1–1.59, 0,57° de diferença média),
  mas o gateway dela está **fora desde 01/11 03:19** e a última leitura é de **02/11 15:42** (inversores 15:53, `stale`),
  e a API PV leu às 08:45 de 03/11. Na Ipixuna os 49 primeiros batem com a API PV, e os **73 da UG 2 (50 a 122) vêm em 0,0°
  com alvo 0,0 e `auto_on` 0** o dia todo no supervisório, enquanto a API PV mostra os 2.1–2.73 girando (48,8°). Fonte
  única = a API PV, a mais completa e a mais fresca; o supervisório não duplica nenhuma das duas. Rever quando o gateway da
  Araputanga voltar e a UG 2 da Ipixuna ler.
- O **Modo de-para do Tempo real** (`_DP_FONTES`, `depara_tabela.js`) não cobre nenhuma fonte do scadaGridco (lê o
  `inv_resumo` das linhas da API PV); o de-para dos inversores delas é o da Base · De-para de equipamentos
  (`/admin/de-para`, `_DP_SG`), onde a Apolo está.
- Testes: `tests/test_scadagridco.py`, `tests/test_fonte_greenyellow_sal.py`, `tests/test_scadagridco_descoberta.py`,
  `tests/test_inversor_parado_todas_as_fontes_28_12.py`.

## Visão Geração no drill-down do Monitoramento

Desde 13/09/2026 a usina expandida na aba Strings tem o seletor **Strings | Geração** (`state.invView`, vale de
usina em usina). Geração = barras de kWh por inversor no período (fichas Ontem / 7 dias / Mês ou de/até, só dias
**fechados**, até 62 dias), desvio contra a **mediana da usina** (por kWh/kWp quando a base traz `pot_kwp`; kWh
puro quando não), participação × esperado e o padrão 30d onde existe. A fonte é `/api/<fonte>/inversores/
historico/<pid>?usina=&mes=` (BD_Thopen p/ cliente Thopen, BD_Performance p/ o resto) — nunca a API ao vivo. A
conta (`_gerAgrega`, `_gerFaixa`) roda no node em `tests/test_monitoramento_geracao_logica.py` com o código
extraído do HTML: mudou a régua, mude o teste. Régua: até −5 % normal, −10 observar, −20 crítico.

## Strings: inversor desligado e OS atribuída — o padrão Athon em todas as abas (24/09/2026)

Inversor **desligado de dia** sai da conta **inteiro — ativas e esperadas** — em toda fonte que tem potência por
inversor: Athon/Axis (desde 22/09), API PV (`build_summary`: Thopen, SEMP, Alves Lima, 2C-API) e Banco
(`_pg_build_snapshot`), desde 24/09 ("quero todos no padrão Athon"). Régua única: `_inv_desligados_por_potencia`
(potência < max(piso, 5 % da mediana dos pares), com sol, com a usina gerando, com leitura). O piso (2 kW) fica limitado a
25 % da mediana (`_pot_piso`, 29/09/2026): com céu fechado, o inversor a 1,98 kW com os vizinhos a 3,5–4 kW contava como
desligado (Guatambu 4); com sol normal nada muda. **Com a mediana abaixo dos 2 kW, a referência é a mediana de quem passa
deles (28/12/2026):** no temporal das 15:50 de 27/12 a Piracicaba I tinha dez inversores a ~1,7 kW, um a 2,05 e um a zero,
e o piso inteiro a deixou vermelha com "11 inversor(es) desligado(s)" (era 1), com 12 de 12 online no COS. Sem ninguém acima
dos 2 kW (a noite, o amanhecer, a usina parada) ele fica inteiro. A linha leva o piso dela (`pot_piso`) e
`inv_desligados` / `strings_fora` / `inv_desligados_nomes` (a tela mostra "N inv. desligado · M strings fora da
conta" na célula das esperadas e o status "Inversor desligado"; os tickets leem os nomes), mais o `inv_off`, os parados,
que é quem pinta a usina na Sala (ver "Quem pinta a usina é o `inv_off`", abaixo). No drill, o inversor
continua listado, marcado `desligado` e `fora_da_conta`, com `diferenca` None. Usina inteira parada NÃO tira
ninguém (é "Usina desligada"). De 11/09 a 24/09 a API PV e o Banco faziam o contrário (todas as strings do
desligado contavam como faltantes). **OS atribuída** (`os_atribuidas`, chave `plant_id|idefinversor`) e OS aberta
no Fracttal em inversor desligado continuam tirando o inversor da conta pela OS (`inv_com_os`/`strings_com_os`),
sem virar o aviso de desligado (11/09: "se está desligado e tem OS então está tudo OK"). **Só o desligado, desde
29/09/2026** (Levi: "String PV10 em vermelho ... diferença -1 no inversor e mesmo assim não acusou na linha principal da
usina! É INADMISSÍVEL"): a OS 12093, de recomposição, atribuída ao INVERSOR02 da Rodrigues 2.1 em 25/08, tirava da
linha o inversor INTEIRO, gerando, e a Ipv10 parada nele sumia (43/43, "Normal"; o drill dizia −1). A OS não diz quais
strings cobre: o inversor que gera fica na conta, e a OS vai na linha (`os_na_conta`, no título da diferença). E a
**diferença da usina é a soma das FALTAS de cada inversor** (`_dif_por_inversor`, nas cinco fontes com esperadas por
inversor no cadastro): a sobra de um inversor (cadastro que conta a menos) não paga a falta de outro; esperada que
nenhum inversor na conta explica segue como falta; sem as esperadas de cada um, vale a conta pelo total. A sobra vai
em `strings_acima_cadastro`. Teste: `tests/test_diferenca_por_inversor.py`. **O macro e a Entrada usam o mesmo número**
(29/09 à tarde): `_macro_dif` lê a `diferenca` da linha (ativas − esperadas só sem ela) — a Poconé 1 tinha −6 na tabela e
"ok" no macro —, e a Entrada lê o `strings_faltando` já silenciado do macro, não a diferença crua, que contava a usina em
pouca luz ou sem sol (medido no PC às 12:38: 580 strings "faltando" no card da API PV contra 177). As duas fontes SEM
potência por inversor usam a medida das strings dele, somada: RenoGrid/SolarEdge (`_se_fora_da_conta`: potência DC
= soma dos W das strings). A 2C do e-mail fazia o mesmo pela soma das correntes até 03/10/2026; hoje a 2C é API PV.

**Inversor SEM LEITURA HOJE também é desligado (25/09/2026)**, com os outros da usina gerando e com sol — Levi: "o
inversor 1.3 de Colorado 2 está desligado, a plataforma não conta como desligado". O 3º portão da régua ("sem leitura
não é desligado") tem uma exceção, o `sem_leitura` de `_inv_desligados_por_potencia`, e cada fonte diz o que é "nada
hoje": API PV = inversor do cadastro fora do `day_inverter`, só se a conta fecha pelo nome (`build_summary`); SunOp =
nenhuma corrente numérica, ou só de outro dia, e a potência de outro dia não vale (`_sunop_regua_hoje`, a mesma na linha
e no drill); Banco = última leitura de outro dia (a tabela guarda 30 dias); SCADA da Grid
= última leitura do gateway de outro dia (`_sg_leu_hoje`); SolarEdge = todas as strings dele
**devolvidas sem potência** — string AUSENTE da resposta é throttling (200 vazio) ou lote falho e não vale; a 2C do e-mail
(até 03/10/2026) usava o inversor do cadastro fora do e-mail do dia. Usina inteira sem leitura continua
sendo "sem comunicação" da usina (TIM100 em 25/09: os 50 com a última leitura de 24/09 06:23 — ninguém vira desligado).
Medido em 25/09 com os mesmos dados, antiga × nova: RenoGrid mudou 3 de 7 (Crateus 75/362 −287 → 75/75, 40 desligados
das cabines 1 a 4; Xavantina 2 −13 → +3, porque o cadastro diz 6 e 7 esperadas nos inversores 3.4 e 3.5, que têm 8
strings ativas; Elias Fausto −6 → 0), Banco 0 de 22, 2C do e-mail 0 de 4, Athon 0 de 10. O drill do Banco
recalculava a diferença de todo inversor e devolvia "−4" ao que estava fora da conta — agora fica None.

**Quem pinta a usina é o `inv_off`, os inversores PARADOS (28/12/2026).** O `inv_desligados` tira o inversor da conta das
strings; o vermelho "N inversor(es) parado(s)" da Sala, da Entrada e do quadro de Comunicação sai do `inv_off`
(`_macro_status`, `_comm_status_ufv`). A GreenYellow, a Sal Energia, a Apolo, a Axis (`_sg_avalia`) e a RenoGrid só
mandavam o primeiro: em 27/12 a Castelo do Piauí passou o dia "ok · Normal" com 3 de 16 inversores a zero, e a Demerval
Lobão a manhã com 1 de 20. **Fonte nova manda os dois** (um teste recusa a linha que só manda o primeiro). O que conta:
- **API PV, Banco e SCADA da Grid**: quem tem potência lida e não gera pela régua (`_macro_prod`), também com a usina
  inteira parada. Quem não leu nada hoje sai das strings, mas não conta como parado;
- **RenoGrid**: a SolarEdge não dá a potência do inversor, só a das strings dele. Conta quem saiu da conta (o que pede um
  vizinho gerando: no céu fechado, com todos abaixo de 2 kW, a conta crua diria "25 parados") e cuja soma **prova** a
  parada (`_se_parou`): todas as strings lidas, nenhuma com valor no dia (em 27/12, os 35 assim deram 0 kWh), ou gerou por
  elas mais cedo e caiu. Leitura parcial que nunca passou de 2 kW não prova: do 2.6 da Xavantina 2 só chegam, desde 17/11,
  2 das 6 strings, as duas sem corrente, e ele gerou 385 kWh em 27/12. A tabela ainda o chama de desligado;
- **a decidir**: inversor com 0 kWh no BD há dias que segue sem o vermelho (28/12). A Athon pela SunOp usa o
  contador do supervisório (`InvsParados`), que diz 0: MAB200 e MTS100 com 3 e MTS200 com 1, "ok · Normal", e MAB100 com
  2, laranja só pelas strings. Na API PV, quem não leu nada hoje (Paranaíba, 1.1), e a usina sem visão de strings, que o
  `_macro_status` dá "ok" antes de olhar o `inv_off` (Fernandópolis 3, 3.4).
A lista da Sala é montada de 30 em 30 min e a cor, refeita a cada leitura: o `inv_off` anda com a cor
(`_entrada_tr_strings_ao_vivo`), senão a dica diz um número de parados e a causa, outro. Prova:
`tests/test_inversor_parado_todas_as_fontes_28_12.py`.

**Colunas da tabela de strings (25/09/2026, pedidos do Levi).** Abre pelo **Status**, antes da Usina ("quero a coluna
de STATUS antes do nome da USINA"), e **não tem mais a Disponib.** ("pode tirar a coluna de disponibilidade das strings
em tempo real"): era ativas ÷ esperadas em %, a Diferença dita de outro jeito, e passava de 100% com o cadastro errado.
É um componente só para as 11 fontes; as linhas de largura toda têm 9 colunas. Teste:
`tests/test_strings_sem_coluna_disponibilidade.py`. A Disponibilidade da tabela de TRACKERS é outra (por tempo) e fica.

**Colunas de strings são sempre strings.** As 13 usinas da régua de padrão (`inv_padrao`) punham "18/20 inv.",
"padrão 30d", "no padrão" e "2 crônicos" nas colunas; desde 24/09 ativas/esperadas/diferença
saem em '—' sem visão por string, e a proporcionalidade vai para o aviso da célula das esperadas
(`_strNotaPadrao`, roda no node). Com visão (Ouro Branco), valem as strings, e o padrão de ontem só vira status
quando as strings de agora não têm nada a dizer. O `gerencial.html` é tema escuro por padrão só por tokens
(`:root[data-theme="dark"]`); é Jinja — mudança nele exige restart do web.

## Usina calada: desligada ou sem comunicação, e o relógio do registrador (28/09/2026)

**A API não diz se a usina está desligada**, e calada é calada: a Ceilândia 1.1 gerava 1,4 MW às 08:10 de 28/09 e o
dado parou ali. A usina calada (sem dado, `falha_comunicacao` ou leitura com mais de 2 h) só vira **"Usina
desligada"** com MOTIVO, nesta ordem (`_usina_desligada_de`):

1. a **marcação do analista**, com a observação (drill da usina → "Marcar como desligada"; estado
   `usinas_desligadas`, chave = plant_id, rotas `/api/state/usina-desligada` e `/usina-religada`). Some sozinha quando
   a usina volta a gerar (`_usina_gerando`) — marca velha faria a próxima queda de comunicação parecer desligamento;
2. **OS de Religamento aberta na usina inteira** no índice de disponibilidade (`_religamentos_abertos_usina`, casa pelo
   `_macro_usina_nome`). De cabine ou inversor não desliga a usina; e só vale para quem está calado — a Ceilândia 2
   tinha a #14710 aberta e gerava;
3. **estação comunicando com os inversores calados há mais de 2 h** (`_etm_leitura_por_pid`, das análises de ETM em
   cache). Menos que isso pode ser o barramento dos inversores.

Sem motivo, segue "sem comunicação". Aplicado na saída das 11 tabelas de strings (`_com_usina_desligada`, dentro do
`_servir_tabela_strings`) e no rollup (`_portfolio_rollup` → status `desligada`), então a Entrada conta
`usinas_desligadas` à parte e tira as strings delas da conta. A tela mostra a observação embaixo do nome, como o aviso
do inversor desligado.

**Relógio do registrador em outro fuso.** A API devolve o carimbo do REGISTRADOR (`dataleitura` é só a data). O da
Diamantino 1 e 2 está no horário de Cuiabá: dado minuto a minuto sempre 62–63 min "atrás", e a régua dos 30 min dizia
"sem comunicação" o dia inteiro — as únicas 2 das 153 (medido em 28/09). O fuso é do registrador, não do estado (a
Canarana, também no MT, manda em horário de Brasília), então `_pv_relogio_corrige` **aprende** por usina: defasagem de
horas cheias (± 12 min) repetida com o carimbo ANDANDO = relógio; usina parada não anda e não confirma; até 15 min de
defasagem zera. O confirmado persiste em `pv_relogio.json` (estado, `_p_dado`). Vale para a linha (`build_summary`) e
para a série da estação (`_analisa_etm_plant`). As curvas do drill ainda saem no horário do registrador.

Testes: `tests/test_usina_desligada_e_relogio.py`.

**Pouca luz não é usina desligada (29/09/2026**, Levi: "0 strings ativas, usina desligada!"). A régua de dado fresco
("nenhuma string com corrente" = desligada, de 23/09) chamava de desligada a usina que gera pouco: às 08:42, Diamantino 1 e
2 com a estação a 3,5–16 W/m² e os inversores a 0,4–0,9 kW; Guatambu 2, 3 e 4 a 2–4,4 kW por inversor, strings a
0,2–0,49 A. A régua de string põe o inversor com mediana abaixo de 0,5 A como "inativo" ("noite/nublado"), e a rampa (corrente
real, baixa) só existia para String Box. Agora `_pouca_luz_de`: nenhuma string ativa **e** uma prova de que a usina gera —
a mediana dos inversores no piso ou acima dele (`potencia`, o `pot_piso` da linha) ou a estação da usina, fresca (90 min,
carimbo cru), abaixo de 100 W/m² (`estacao`, de `_poa_atual_por_pid`, das tabelas de ETM em cache) — marca `rampa` e
`pouca_luz` ({por, texto}) na saída (`_com_pouca_luz`, dentro do `_servir_tabela_strings`, tirando a linha do card "Sem geração") e no rollup, antes da
macro. Sem prova continua "Usina desligada": inversor desligado pode mostrar 0,3 kW com 0,9 A de ruído, então potência
baixa sozinha não prova. Na tela: "Baixa irradiância" com a prova embaixo do nome, colunas neutras, sem pulsar; com um
inversor desligado de verdade, "Inversor desligado" com o aviso (a macro diz crítico). A macro não chama a linha de
`sem_producao`. No drill da API PV, com a usina em pouca luz, o inversor só é desligado pela régua da linha e os outros
ficam neutros (antes os 10 da Diamantino saíam desligados). A SunOp leva `pot_inv_med` (o `pot_med` dela é o total).
SolarEdge não tem potência na linha e fica como estava (a 2C do e-mail também não tinha; saiu em 03/10/2026). Teste: `tests/test_pouca_luz_nao_e_desligada.py`.

**O inversor que gera com pouca luz não deve string (28/12/2026**, Levi: "Pode corrigir"). A regra acima só valia com NENHUMA
string ativa na usina. A Ribeirão Cascalheiras ficou vermelha das 08:54 às 09:03 com "114 strings abaixo", sem defeito: às 08:49
os nove inversores davam de 11 a 15 kW com as strings a ~0,49 A; quem passou de 0,5 A contou, os outros cinco deviam as strings
inteiras, e às 09:04 eram 200 de 200. Em 27/12 foi assim em 13 das 21 usinas do banco (amanhecer, temporal da tarde, pôr do
sol). `_inv_em_pouca_luz`, uma régua só para a linha e a usina aberta de toda fonte com potência por inversor (API PV, com
SEMP, Alves Lima, CGC e 2C; SunOp; SCADA da Grid; banco):

- **Pouca luz** = a maioria dos inversores LIDOS gerando, com a corrente típica da usina (a mediana das `_corrente_tipica`)
  abaixo de 1 A **e** a potência abaixo de 1 kW por string esperada. Com sol são 5 kW ou mais por string. Dos lidos: com os
  outros mudos ou sem potência, um inversor fraco sozinho não diz que falta luz.
- **Sai da conta só quem gera como os vizinhos**: abaixo de 0,5 A, com pelo menos metade da mediana e um terço do melhor deles,
  em kW por string. Saem as ativas e as esperadas DELE. O inversor travado a 2,5 kW com os vizinhos a 10 segue devendo as
  strings, no temporal também.
- **A usina inteira** (corrente típica abaixo de 0,5 A, todos gerando parecido): ninguém conta, e a linha segue o caminho de cima,
  "Baixa irradiância". Vale também para quem já passou de 0,5 A: na Santarém 2, às 07:10, quatro inversores mandavam uma
  entrada só com corrente e 27 a zero. E um inversor sem visão por string não pinta mais essa usina de verde com outro parado:
  a linha diz o desligado, como a usina aberta já dizia.
- **A comparação é pela potência, e não pela corrente**: no amanhecer a corrente de um inversor bom caiu a 0,23 da do melhor, e a
  potência não desceu de 0,39 (a Caxambu às 17:20 de 27/12). A 1ª versão comparava a corrente e escondia inversor travado.
- As esperadas são as que a usina aberta lê (`_pv_esperadas_por_id`: o de-para por id da conta oem@, depois o nome), e não a
  média: na Morada Nova, de inversores com 19 e com 6 strings, a média sobrava 20, e dez strings paradas saíam "Normal".
- **A String Box do cadastro fica de fora** (`STRING_BOX`): a régua dela (22/07/2026) já tira da conta quem não chegou a 0,5 A. Se ela
  entrasse na "usina inteira", sumiria o inversor parado que a combiner não mostra (a Sarandi 1 tem 10 dos 20 assim), porque a
  `rampa` só olha os desligados da conta. Quem viu foi a revisão: a repetição dos dias dessas usinas rodou sem a combiner.
- Leitura mais de 30 min atrás da mais nova da usina não diz da luz de agora (`_leitura_atrasada`): o inversor mudo desde as
  07:20 tem a corrente do amanhecer, e segue na conta como antes.
- `None` na corrente típica = não diz nada da luz: sem corrente por string, sem visão, ou só a leitura impossível. A Sol Maior GD V
  manda a soma das strings num canal só, que passa dos 32,76 A às 7h.

**O que a tela diz.** A causa da linha termina em "1 inversor(es) com pouca luz (14 strings fora da conta)", na usina verde e na
vermelha, e na agrupada soma as das plantas (`_causa_pouca_luz`). O número vai no rollup, na Entrada e nas partes como
`strings_pouca_luz` (e os nomes em `inv_pouca_luz`); a leitura que envelhece (telemetria parada) o leva junto. Na Sala, o cartão
"Strings fora" ganha "14 com pouca luz" (`lz`, recontado pela usina aberta como as strings fora), a coluna Ac. não manda zerar o
acompanhamento enquanto elas estão fora da conta, e o inversor diz "Gerando com pouca luz", só na leitura de agora. Na usina
aberta ele fica neutro como o da String Box em rampa (`_neutraliza_pouca_luz`: `rampa`, sem contagem nem diferença, strings
"inativa"); o banco o dava como "Desligado" a 5 kW. Ticket do inversor em `inv_pouca_luz`, e o da usina inteira enquanto houver
um, não sai como "para fechar": ninguém viu a string dele voltar.

Provado repetindo 3.338 leituras de 51 usinas no código de antes e no de agora (a manhã de 22/12, o dia 27/12 inteiro e a
Ribeirão em 28/12): 27 leituras vermelhas a menos em 10 usinas (3 viram atenção, pelas 1 a 4 strings que faltam mesmo); 7 seguem
vermelhas só pelo inversor parado ou pelas strings que faltam de verdade; nenhum vermelho novo; e a contagem de inversor parado é
a mesma em todas. Com defeito posto de propósito nas mesmas leituras (um inversor travado a 2,5 kW, das 7h às 17:50), o vermelho
some em 4 de 2.018.

O que continua: a usina na penumbra perde o vermelho das strings que faltam de verdade enquanto ninguém conta, e ele volta com a
luz, como já era no amanhecer; e uma string isolada que zera por UMA leitura no temporal segue acusando (São Bento V às 10:10 e
Goytacazes 1 às 17:50 de 27/12): pediria confirmar em duas leituras.

Teste: `tests/test_vermelho_falso_pouca_luz_28_12.py`.

**O sensor ruim não desculpa a usina parada (28/12/2026).** A luz da estação é a MAIOR leitura entre o POA e a GHI, só dos
sensores que valem; antes era o POA, qualquer que fosse. A Aparecida do Taboado 2, a zero nos 14 inversores desde 19/12,
saiu verde como "Baixa irradiância" em 4h20 do dia 27/12: o POA dela lê 1/10 do sol (98 W/m² às 15:30, com a GHI a 772).
Quem diz que o sensor não vale são as réguas que já existiam: valor de erro (`_sensor_status`; o POA das Guatambu manda
−131.075) e `zerado` na análise de hoje da mesma estação (`_etm_sensores`; os dois da Alto Paraná 1 leem 0,0 o dia inteiro,
e a queda dos 10 inversores às 14:20 ficou verde). Sem sensor que valha, a usina é julgada como a que não tem estação.
Medido com o dia 27/12 inteiro, de 5 em 5 min, 115 usinas, código de antes × de agora: 13 mudaram de status ou de causa.
Dois limites, que a leitura da estação vizinha fecharia (regra nova: decisão do Levi):
- o `zerado` só sai depois das 10h: das 7h às 10h a estação com os dois sensores a zero ainda desculpa (cinco usinas: Alto
  Paraná 1, Paranavaí, Sete Lagoas, Tupi Paulista e Aparecida 3);
- com todos os inversores abaixo de 2 kW e nenhum sensor que valha, a usina que gera pouco sai "Sem produção", como já saía a
  que não tem estação (as Guatambu no temporal, das 16:10 às 16:35, a 1,2–2,0 kW por inversor).
Teste, com os números do dia: `tests/test_status_sala_28_12.py`.

## Tickets de strings na tabela (23/09/2026)

A tabela de strings tem a coluna **Tickets**: strings com ticket ABERTO na aba **"Strings indisp"** (sheet 128) da
planilha de tickets, a mesma que a tela de Tickets do OS Creator lê e grava, contra as que faltam agora. No drill, o
inversor ganha a etiqueta azul "ticket", a vermelha "N sem ticket" ou a verde "voltou", e o chip da string ganha um
ícone. `load_tickets_strings` → `TICKETS_STR`, anexado na saída das 11 rotas por `_com_tickets_str`, dentro de
`_servir_tabela_strings`. A aba é diferente da de trackers, e cada regra vem disso:
- **uma linha por ticket de INVERSOR, com a quantidade**. QUAL string só aparece nos comentários ("Ipv11 e Ipv12 com
  corrente nula", texto do ticket que nasce de OS). Em 23/09, 19 dos 82 abertos diziam quais. Ticket que não diz a
  string só marca as zeradas do inversor como cobertas quando a quantidade dele alcança todas.
- a coluna Usina mistura nome e **código** (ALT100). O de-para é a própria planilha, aba "Base de dados - Usinas".
- "X 1 e 2" vai para a parte certa pelo 1º número do inversor. Um ticket sem inversor ("Todos") é da usina inteira e,
  em cada parte, conta até as esperadas dela (Brodowski: um ticket de 209 em duas linhas).
- a posição da linha no espelho `bases/` **é** o `row_number` da API (o `bd_api` grava cada linha na posição
  original; conferido em 82 de 82). É esse número que o "Finalizar ticket" usa.

**Finalizar pela tela (23/09/2026).** Ao abrir o inversor, cada ticket dele vira um card (o da usina inteira e o de
inversor que a fonte não mostra ficam no alto da usina) com "Finalizar ticket", que grava o Fim na base de tickets.
Quem grava é a **plataforma**, pelo relay (`tickets_relay.encaminhar`: token daqui, abas liberadas, log), com as regras
do Salvar do OS Creator web em `tickets_str_fechar.py` (puro, com teste): relê a linha na API, confere usina + inversor
+ início, manda a LINHA INTEIRA no PUT e registra o retrato no **diário v3** (sheet 399) — é o diário que segura o
ticket fechado se alguém subir o Excel, e é onde moram a OS e o Status do ticket. O contrato do diário é do oem; o
teste `test_contrato_do_diario_bate_com_o_oem` compara os dois onde o clone existe. O leitor aplica o diário por cima
(mesma régua do OS Creator), e a coluna mostra **"N para fechar"** quando a linha tem todas as esperadas produzindo e
ainda há ticket aberto (`normalizado`, em `_com_tickets_str`). Duas armadilhas que só o dado real mostrou:
- a aba do diário chega ao espelho **sem cabeçalho** (a API devolve o 1º registro com row_number 1, a linha do
  cabeçalho, e o `bd_api` só escreve cabeçalho em linha livre): ler por posição com `_tkf.COLUNAS`;
- coluna de data do espelho é data de verdade, e a célula vazia chega como **NaT** — `str(NaT)` é "NaT", que o `_tk_s`
  não trata como vazio. Use `_tk_vazio`. Sem isso o leitor deu os 82 abertos por fechados.

**Causa, status e a OS de recomposição no card (23/09/2026, pedidos do Levi).** Causa raiz e Status do ticket são
escolhas de lista (`tickets_str_fechar.CAUSAS`/`STATUS`, as mesmas `TK_CAUSAS`/`TK_STATUS` da tela; o gravador recusa
outro valor, menos o que a linha já tem) e há **Salvar** sem fechar. **Nunca finaliza sem causa raiz** (tela trava,
servidor recusa). Finalizar grava o status "Concluído". Status do ticket não tem coluna: salvar só ele vai só ao
diário. O bloco **Observação** mostra a última OS de recomposição do inversor (`GET /api/strings/tickets/<linha>/os`
→ `_tk_str_ultima_recomposicao`: descrição com "recomposi"/"string", sem cancelada, conclusão = maior `final_date`
das tarefas em hora local, relato = `note` quando difere da `task_note`), e o Fim já vem sugerido por ela — só se a
OS não for anterior ao ticket. O inversor se acha no Fracttal pelo **código** da usina (`t["cod"]`): o que a planilha
escreveu (MTS200) ou, quando ela escreveu o nome ("Boa Esperança do Sul 1 e 2"), o da aba "Base de dados - Usinas".

**Quantidade e o card enxuto (23/09/2026, pedidos do Levi).** A quantidade de strings afetadas é um contador no card
(mínimo 1, teto 999, os mesmos do OS Creator). O nome real da coluna é **"Quantidade de strings no afetadas"**, com o
"no" que sobrou (`tickets_str_fechar.QTD`). Ela vai **só para a planilha**: o diário do OS Creator não tem esse campo,
então um sync do Excel pode desfazê-la. A coluna vale sobre o texto (`_tk_str_qtd`); as strings citadas só contam
com ela vazia. Até 23/09 valia o maior dos dois, e o card não conseguiria baixar a quantidade. O contador edita o
TOTAL do ticket (`qtd`), nunca a parte da usina (`qtd_na_linha`). O card não tem borda lateral colorida nem linha de
aviso: o porquê do Finalizar travado é dica no mouse, e o "como grava" fica no "?" do canto.

**Cadeado de string (23/09/2026).** Para a string trancada o servidor manda status "trancada" (`_classifica_strings`)
e o status real some do payload. Por isso **destrancar recalcula na tela** com a mesma régua (`_strReclassifica`:
mediana das que produzem, 0,1 A, 60%, inversor parado abaixo de 0,5 A, e "desligado" se a linha do inversor está
desligada) e busca a curva de novo (`_curvaRecarrega`), porque o servidor serve a curva sem as trancadas. Os limites
estão repetidos na página e travados contra o `app.py` em `tests/test_strings_destrancar_tela.py` (paridade Python ×
JS nas mesmas correntes). Trancar não precisa de conta: "trancada" vale qualquer que seja o status.

**Todas as fontes (24/09/2026, "implemente para os demais").** Coluna, card, OS de recomposição, quantidade e cadeado
já são o mesmo código nas 9 fontes: medido nas que tinham ticket (Thopen API PV, Thopen Banco, Athon, RenoGrid), todo
ticket de inversor casou com um inversor do drill e a OS se achou no Fracttal. O que faltava era casar a USINA: o
ticket que nenhuma linha acha pelo nome vai pelo **código** (`_tk_str_achados` + `TICKETS_STR_COD`), só para a linha
cujo código é **único** na tabela — Altair 1 a 5 dividem ALT100 e ali vale o nome + o 1º número do inversor. O código
da linha vem do de-para mestre, a aba "Info Geral" do BD_Performance (`USINA_COD`), que estava **vazio desde 30/07**:
uma linha inserida acima do cabeçalho, e o `load_usina_codigos` lia a 1ª linha e saía calado. Agora ele acha o
cabeçalho (142 códigos). Antiga × nova em 24/09: só Canarana 1 (+2, CNN100) e Araçoiaba da Serra 1 (+1, ADS100)
mudaram; as OS da planilha por usina não mudaram em nenhuma; a análise da ronda do WhatsApp volta a reconhecer usina
por código e descrição (142 → +332 nomes). Fora, e por quê: Castelo do Piauí (GreenYellow, sem fonte de strings),
Petrolina 2 (nome que não está no Info Geral nem na aba de usinas; a Axis chama de PEII/PEIII) e o TESTE100.

**Thopen API PV: Fracttal flexível e julgamento pela geração (24/09/2026, respostas do Levi à lista de dificuldades).**
- O code do inversor no Fracttal às vezes leva o prefixo do cliente e às vezes não: ALT100-INVR1.8, CTS100-INVR1.1 e
  MTS100-INVR6.2 existem sem; THPN-CNN100-INVR1.1, THPN-APR100-INVR1.10 e THPN-EBG100-INVR2.2 só com (conferido lá).
  `_frac_ativo` tenta o code como veio e, se não existir, com o prefixo da usina (`USINA_PREFIXO_FRAC`, da aba de
  usinas da planilha de tickets) e o da Thopen; o achado fica no cache do code sem prefixo. Vale para todo mundo que
  resolve ativo (card do ticket, OS no drill, ETM). A PV Operation divide por cabine usinas que no Fracttal são uma
  só (Embu Guaçu 1 e 2 = EBG100, "Inversor 2.2" = inversor 2 da cabine 2; Altair também).
- Inversor **sem visão por string** (a usina toda ou só ele) tem o ticket julgado pela **geração**: a linha da API PV
  (`build_summary`) leva `inv_sem_visao` e `ger_inv` = potência por string esperada ÷ mediana dos pares
  (`_pv_ger_relativa`), e `_tk_str_pela_geracao` decide: com N de S strings paradas ele geraria ~(S−N)/S; voltou é
  passar do meio. Perda < 6% (1 em 17+) não dá para ver, e a régua diz isso. O card mostra "Geração normal agora ·
  99% dos pares" / "abaixo dos pares · 84% (com 2 de 12 paradas seria ~83%)". Antes, o ticket de um inversor sem
  visão numa usina com as outras normais era dado por fechado pela conta das outras. Em 24/09 eram 10 linhas inteiras
  sem visão e nenhuma com ticket. A Altair é String Box e TEM visão de dia; o "sem visão" dela era da madrugada.
- Usina inteira **fecha por parte** (Levi: "Brodowski fecha por parte"): cada linha julga pelas strings dela, e o
  ticket leva `outras_partes` para o card avisar a parte que ainda não está — finalizar fecha a linha única da planilha.
- Código de **várias** linhas (as partes: Cipó-Guaçu 1/2/3 = CGU100 no Info Geral) manda o órfão para a parte do 1º
  número do inversor (`_tk_str_parte`; "Ceilandia 1.2" não diz a parte e não recebe nada). O ticket 315 (CGU100 ·
  Inversor 1.1) é da Cipó-Guaçu 1 — o Levi achou que era a Cidade Gaúcha (CGH100); o Info Geral e o ativo da OS diziam
  Cipó Guaçu, e ele confirmou. A Cipó-Guaçu não tem nome de inversor no cadastro (o drill mostra "INV-368336").
- **API PV lenta congela a tabela**: com a API a ~48 s por usina (24/09) a 1ª passada do `fetch_all` desistia em 45 s e
  tudo caía na 3ª, sequencial — ciclo de ~2 h. `PV_TIMEOUT_1A_PASSADA = 90`.

**Thopen Banco de Dados (24/09/2026, itens 2 e 3 do Levi).** A aba lê do banco e o drill responde na hora; os 9 tickets
acharam o inversor e 8 a OS. Duas regras novas no card, que valem em toda aba:
- **OS concluída com a string ainda morta não sugere o Fim** (estado 'morta'): na Santarém 1 a OS 9420 foi concluída
  em 14/07 e a string 1 segue sem corrente — o card punha 14/07 no Fim. Agora fica a hora atual, e o bloco da OS diz
  "mas a string não voltou" (ou "a geração", no inversor sem visão).
- **"usar N · zeradas agora"** ao lado do contador (`_tkQtdSug`): quantidade do ticket + as zeradas do inversor que
  nenhum ticket cobre (o `tkSemN` do drill). Só em ticket que não diz as strings. Armadilha de CSS que a foto pegou:
  a regra dos botões − e + tem de ser `.gc-tkc-qt .cx button` — sem o `.cx`, ela dava 30 px ao "usar N" e o texto
  centralizado ficava por cima de "string".
Os tickets repetidos da Santarém 1 (166/171, 213/214, 168/170) a equipe fecha na planilha.

## ETM: o que alarma

Régua do Levi (10/09/2026): **só IPOA (POA) e GHI medidos em zero com sol alarmam** — hoje (`_diagnostico_etm`,
janela 9–15h) ou no mês (`_etm_problemas_build`, BD_Performance). POA-RI é aviso (`info`), sensor que não
reportou nada é nota cinza (`nota`, não severidade — as AIML da Athon não têm GHI), sem comunicação é violeta.
Cada flag leva `sensor` (POA/GHI/POARI/COM) e o diagnóstico devolve `sensores` por estação. O item do mês tem
`alarme`/`alarmes`/`avisos` (+ `problemas` = tudo, compat); a Entrada conta só alarmes em `etm_problema` e os
avisos em `etm_atencao`. Na tela o card tem UMA cor (borda esquerda + ponto do veredito): nada de anel, sombra
ou brilho com outro significado — OS aberta é chip laranja no rodapé. Gotcha: a análise de ETM da SunOp é tarefa
de CURVA e fica pausada à noite; mudança de régua só aparece nos cards da Athon/Axis no ciclo da manhã (a tela
tem fallback para linhas do snapshot antigo sem `sensor`/`sensores`).

## Histórico por inversor: base por CLIENTE e drill-down do dia

Desde 11/09/2026 a base do histórico/energia por inversor (`/api/<fonte>/inversores/historico` e `energia-mes`)
é escolhida pelo **cliente**, não pela fonte: usina Thopen (fonte `pg`, carteira do 5080 ou cliente 'Thopen' na
Info Geral — `_inv_usina_thopen`) lê a aba diária do **BD_Thopen** primeiro, BD_Performance de reserva; as
demais só BD_Performance (`_inv_dias_por_base`). Colorado 2, Barretos, Ceilândia, Ouro Branco… são API PV e
caíam no BD_Performance, que não tem aba por inversor para elas. Sub-usina sem aba própria lê a da usina
**física**, nas duas bases, só com os inversores dela (os do cadastro; de reserva, os do bloco do nome); se nenhum
casa, fica vazia: ver "O PR do mês por inversor". No Diagnóstico v2 a linha
do dia do "Histórico do mês" abre um drill-down com a curva daquele dia (mesmos endpoints da aba Curvas; ETM da
fonte para POA/GHI/POA-RI; `temp`/`pac` do inversor só na API PV e só HOJE — `_spv_analise_inversor`), séries
ligáveis por chip; a coluna **% disp** refaz no front a régua do Gerencial (`disponibilidade.py`: só Religamento,
Religamento Remoto e Corretiva Emergencial, janela solar 06–18h, OS aberta conta até agora, evento depois do fim usa a
`criada_ts`; dia antes de outubro sai "—", porque setembro para trás é a disponibilidade da USINA no BD_Thopen; cabine fica
só no Gerencial) com as OS já carregadas do Fracttal (`OSALL`/`OSSITE`). Teste no node: `tests/test_painel_v2_disp_dia.py`. Gotcha: a API PV só
entrega ETM intradiária do dia atual (dia passado → `sem_historico`) — o drill-down diz isso em vez de esconder.
Na aba Curvas, de madrugada o card recua UMA vez para ontem quando hoje ainda não tem curva (`_icRecuou`).

## Seletor do Histórico PR (`/api/g/usinas`, 28/09/2026; a tela, o Painel NOC, saiu em 02/12/2026)

Ana: "córrego de sapucaia não aparece na parte do painel - histórico". O seletor do Thopen mostrava só Full O&M, casando o
nome da carteira do banco com o do cadastro pelo `_nrm` (não tira acento): 38 das 116 sumiam sem aviso, 6 delas Full O&M
por grafia (Córrego × Corrego, Marajoara 1 × Marajoara I, Piracicaba 1 × I, Santo Antonio da × do Platina, Primavera e
Nova Londrina = as partes 1 e 2). Agora `_usina_chave_solta` (sem acento, romano como número, sem da/do/de/e) e
`_g_th_usinas_grupos` devolvem (Full O&M, outras com o motivo); `/api/g/usinas?grupos=1` alimenta dois `<optgroup>` — "Full
O&M" e "Sem Full O&M no cadastro", o motivo no título —, e a lista simples, sem `grupos`, traz todas. Usina dividida no
cadastro só é Full O&M se todas as partes forem, e parte se acha pelo nome de EXIBIÇÃO (a chave do supervisório traz o
id: "Primavera 1 (115)"). Cliente de fora do banco: as da Info Geral sem aba no BD_Performance entram como "Sem aba no
BD_Performance". **Gráfico vazio diz o porquê** (`motivo` do `/api/g/mensal`, em âmbar no subtítulo): 16 das 116 não têm
PR — 15 sem um dia no BD_Thopen (Delmiro Gouvea 1 a 4…) e a Guatambu, com geração desde julho e IPOA 0,0 em todos os dias.
Lyon e Pharma II a IV têm meta de PR 0 em setembro (cadastro vazio gravado como zero). Teste:
`tests/test_hist_seletor_e_uniao.py`.

## Dois clientes na mesma fonte: a CGC Energia (22/12/2026)

A CGC Energia assumiu em 12/2026 as 9 usinas da Solar 39, que eram da Thopen (Alvares Machado, Cipó Guaçu, Pharma II, III
e IV, Santo Anastácio, Santo Antonio da Platina, Segredo e Sarandi). Levi: "queria que você separasse isso na sala de
controle também, se já estiver no registro mestre".

- **Quem diz o dono é o Registro mestre do Nexus**, nunca uma lista no código: `_dono_do_nome_thopen` (em
  `_trk_geo_annotate`) pega o nome do BD_Thopen, acha a usina pelo de-para publicado (`BD_Thopen · aba` e `Dados Gerais
  Usinas`, `depara_fracttal.cliente_por_nome_do_bd`) e lê o cliente dela. O nome segue no BD_Thopen para sempre, pelo
  histórico, e por isso `_carteira_de` sozinho dizia Thopen. A próxima usina que mudar de dono muda sozinha: basta trocar
  o cliente na ficha e publicar no banco (até 10 min; o cliente NOVO, até 1 h).
- **A usina nunca some por causa disso:** Registro não lido, usina sem cliente, nome que liga a clientes diferentes ou
  cliente **sem card** ficam na Thopen (o sem card sai no log, uma vez). Cliente novo com usinas na API PV precisa do card:
  o par em `_ENTRADA_GRUPOS`, a chave em `_ENTRADA_VKEY` e os mapas `NOME`, `SKEY`, `VKEY`, `CLI` (e `PA_FONTE` na Sala)
  de `sala_controle.html` e `strings_trackers.html`; o teste quebra se faltar um.
- O id do card é do **par (cliente, fonte)**: `cgc` e `thopen-pv` leem a mesma fonte (`pv`), com as mesmas rotas e o mesmo
  prefixo `pv:` de comentário e acompanhamento, então nada gravado se perdeu na separação.
- O nome é `CGC` (como a intranet e o Registro escrevem); a tela mostra "CGC Energia".
- **A troca nunca põe a usina em dois cards.** Na subida (12:13 de 22/12) a montagem saiu com o Registro velho do disco e a
  parte ao vivo já com o novo: as 9 apareceram na Thopen (73) E na CGC (9). Agora a usina que trocou de cliente depois da
  montagem fica só no card da montagem e os cards são refeitos na hora (`refazer` em `_ENTRADA_TR_CACHE`, uma vez por
  troca), porque só a montagem leva junto o ETM e os trackers.
- **O que NÃO mudou:** a Info Geral do BD_Performance ainda diz Thopen, e com ela o pacote de falhas do mês (o card sai de
  quem tem a usina, não do cliente escrito na linha), o teto de 15,5° do desvio médio e o Gerencial.

Prova: `tests/test_cgc_na_sala_22_12.py`.

## Alves Lima (Morada Nova) no tempo real (19/10/2026)

Levi: "inclua a usina morada nova cliente Alves Lima no tempo real!". A fonte `alveslima` (conta oem@, `PV_FONTES`
18766373) tinha a aba no Monitoramento desde 19/08, mas saiu dos cards da Entrada em 25/09 e **nunca esteve no
`_portfolio_rollup`** — por isso, mesmo com o card na lista, ele nasceria vazio, e o Painel NOC não a via. Agora, como a
SEMP: card ("Alves Lima", "Alves Lima", "alveslima") logo depois da SEMP em `_ENTRADA_GRUPOS`; `add("Alves Lima", r)` no
rollup lendo SÓ o `_alveslima_cache`; "Alves Lima" → "alveslima" no `_ROLLUP_COB_FONTE` (a decisão vigente nas Fontes do
tempo real é "incluir" desde a foto de 11/10); `'Alves Lima':'pv'` no `FMAP` do Painel NOC, para o drill. O cliente do
card sai da Info Geral (Morada Nova = "Alves Lima", Ceará). **Acoplamento:** o `FONTE_DO_DIAGNOSTICO` de
`nexus/static/porta.js` é cópia do `FMAP` — mudou um, muda o outro (sem a entrada, a Morada Nova some do seletor do
Diagnóstico do Nexus). O `KEYPFX` do Painel NOC ganhou "SEMP" → "semp" e "Alves Lima" → "al" (o prefixo da aba no
Monitoramento): sem ele o comentário publicado no drawer saía calado. **O Diagnóstico das usinas da oem@ pede o PR do dia
com o token da conta que as enxerga** (`_pv_token_for` em `/api/pv/pr/<id>` e na correlação `pv`): até aqui ia o da
principal e, no servidor às 23h de 19/10, Tucano e Araputanga voltavam "Invalid id" (502, "PR do dia não respondeu").
Sem tracker na usina, o quadro de Trackers do card diz "sem leitura", como na RenoGrid. Teste:
`tests/test_alveslima_tempo_real.py` e `tests/test_entrada_so_os_cards_escolhidos.py`.

## A conta oem@ não some com a API PV lenta (26/11/2026)

Com a API PV a 55 s por login, a lista de usinas da conta oem@ (o 2º `/plants` dentro do `get_plants`) não vinha, a lista
ficava 5 min só com a Thopen, a tabela da 2C, da SEMP e da Alves Lima saía **vazia por cima da última boa** e as três sumiam
da Sala de controle (Levi: "É sempre para mostrar. O que a gente já teve dado"). Agora: a lista da conta oem@ que vem é
guardada (`_plants_cache["oem"]`, e no disco, extra `pv_oem` do snapshot) e vale quando a de agora não vem; sem ela (processo
recém-subido), as usinas da última leitura (`_pv_oem_da_ultima_leitura`, pelo `_last_known`). E a tabela de uma fonte de
`PV_FONTES` nunca sai vazia por cima da última leitura: sem nenhuma usina na lista, ficam as do `_last_known` como linha
histórica, com o "sem comunicação". Teste: `tests/test_oem_nao_some_26_11.py`.

**A Ipixuna do Pará pelo SCADA da Grid, a API PV de reserva (26/11/2026, Levi: "boa"):** `pv_scada.py` (as usinas, o
de-para e a conversão, puro) + `_pv_scada_dia` / `_pv_dia_do_inversor` no app.py: as leituras do dia de cada inversor no
scadaGridco (`/api/telemetria`, um pedido por inversor em série, relidas só no que chegou depois, `apos_ts`, no máximo a
cada `PV_SG_RELER_S`) viram registros do `day_inverter` com o id do inversor da API PV e passam pela montagem de sempre:
a tabela (`process_plant`, a linha ganha `via`), o detalhe por inversor (`_pv_plant_inversores_busca`), as curvas de
string (`_pv_curvas_strings`) e o PR do dia (`_pv_pr_collect`). A API PV só entra quando o SCADA não responde ou não leu
nada hoje. Provado antes de ligar: o inversor pelo valor (abaixo); a numeração das strings contra o day_inverter do mesmo
dia (0,2 a 0,4 A de diferença média pela mesma numeração, e as entradas zeradas no SCADA são as que a API PV não lista);
as unidades (kW, kWh, °C) iguais no mesmo minuto; e a linha da tabela da Santa Cecilia 1 até 13:00 de 26/11 igual nas
duas (138 ativas de 138). **A Araputanga FICA na API PV**: o supervisório manda só `string_1` a `string_20` e ela tem 236
strings esperadas (~24 por inversor); pelo SCADA a linha dava 176 de 236, um déficit falso de 60 (`ARAPUTANGA_FORA`,
para quando a Automação trouxer as outras entradas). Teste: `tests/test_2c_pelo_scada_26_11.py`.

**A ETM da Araputanga pelo SCADA (27/11/2026, Levi: "liga a partir de hoje, os dados antes de hoje pegamos do API PV"):** `pv_scada.ETM` (a `etm-01` da `araputanga`) + `_pv_scada_meteo` / `_pv_meteo_do_dia`: as cinco chamadas do `day_meteo` (a ETM da tabela, o gráfico do dia, a exportação, a pré-análise e o PR do dia) leem a estação do supervisório no formato do day_meteo (IrPOA, IrGHI, IrPOA_RI em W/m², TempMod, TempAmb, chuTotal), com a API PV de reserva. O day_meteo só entrega HOJE: os dias antes seguem pelos caminhos de sempre. Os inversores da Araputanga seguem na API PV.

**A 2C no COS (27/11/2026):** o Monitoramento do COS tem as seis da 2C (Tupi Paulista 1 e 2, Sete Lagoas 2, Araputanga 1, "Ipixuna 2C", "União 1"), todas lendo; a Morada Nova (Alves Lima) e o Tucano (SEMP) NÃO estão lá. A Sala casa o COS pelo nome; a "Ipixuna 2C" e a "União 1" (os 12 inversores) casam pelo código do cadastro (`COS_APELIDO` no sala_controle.html: 2C-IPX100 → Ipixuna do Pará, 2C-UNI100 → União 1 e 2).

**A 2C no SCADA da Grid (o levantamento de 26/11/2026):** o scadaGridco tem a `araputanga` (10 inversores, 20
strings, a ETM `etm-01` desde 26/11 10:17 e 59 trackers) e a `ipixuna_do_para` ("Ipixuna do para 2C": 20 inversores, 28
strings, 122 trackers, sem ETM). De-para **fechado pelo valor** (a energia do dia de cada equipamento contra o kWh da aba
do BD_Performance, diferença 0,0 em todos os dias): Araputanga, de 21 a 24/11, equipamento N = Inversor 1.N; Ipixuna do
Pará, de 22 a 24/11, 1–8 = 1.1–1.8 (Santa Cecilia 1), 9–14 = 2.1–2.6 (Santa Cecilia 2), 15–20 = 3.1–3.6 (Santa Cecilia 3).
Sete Lagoas, Tupi Paulista, Tucano e Morada Nova não estão no supervisório.

## Fonte `2capi`: as três usinas da 2C pela API PV

Desde 11/09/2026 Araputanga (18771898), "Sete Lagoa" (18771901 — singular na API, "Sete Lagoas" no cadastro) e Tupi
Paulista (18750925) entram pela conta oem@ da API PV como fonte `2capi` ("2C · API PV"): strings ao vivo, ETM
completa, curva, Diagnóstico v2. É o padrão SEMP/Alves Lima (`PV_FONTES` + bloco da fonte), com três coisas próprias:
fonte explícita filtra por **id**, não pelo `FULL_OM` (`_pv_plantas_da_fonte` — o FULL_OM é por nome de supervisório
e "Sete Lagoa" não está lá); `PV_NOME_API_ALIAS` traduz o nome da API para o do cadastro em `nome_usina`; e
`PV_INV_NOMES` dá o nome do inversor (a conta oem@ não devolve nome e as abas da 2C não têm linha no Equipamentos) —
de-para fechado **por valor** contra o kWh diário do BD, nunca pela ordem dos ids. **A API renomeia planta** (a Tucano em
26/08; em 11/10/2026 "Santa Cecilia 1/2/3" viraram "Ipixuna do Pará 1/2/3" e "MORADA NOVA" virou "Morada Nova", e as
duas usinas ficaram SEM esperadas — string morta não acusava — e a Ipixuna deixou de juntar as três UGs): o
`get_plants` passa a lista por `_pv_nome_do_cadastro`, que põe o nome do cadastro pelo ID (`PV_NOME_POR_ID`) e guarda o
da API em `nome_api`. A Morada Nova ganhou o de-para por valor do coletor no `PV_INV_NOMES` (a ordem errava 6 de 8) e o
id novo do INVERSOR08 (388164 → 402513). A tela De-para de equipamentos (seção acima) mostra e decide cada ponte; a
decisão dela vence a constante.

**O e-mail saiu do Tempo Real (29/09/2026, à noite**, Levi: "Ipixuna do Pará passar a puxar da API PV matando de vez o
e-mail no tempo real!"). A Ipixuna do Pará entrou na conta oem@ como **três plantas, uma por UG** — Santa Cecilia 1
(18771915, UG 01, 8 inversores), 2 (18771929) e 3 (18771930), 6 cada, 6.918 kWp somadas, o total do cadastro. O
Equipamentos já as liga à "Ipixuna do Pará" pela Usina Supervisório (nomes "INVERSOR0 1.1"… na UG 01, "INVERSOR01"… nas
outras), e o `USINA_GRUPO` as junta no macro como fatias somadas. De-para dos 20 inversores **por valor**: Eday × coluna
do BD em 26, 27 e 28/09, ao centésimo de kWh; a UG 01 pula os ids 400841 e 400842 (o coletor, em outra sessão, fechou o
mesmo em 6 dias). A estação é UMA, repetida nas três plantas: POA em −1 (o piranômetro inclinado não mede, como no
e-mail) e GHI no `piraGHI1`. Tabela de strings, ETM, aba de trackers, macro e sino da 2C leem **só a API**
(`_2c_linhas_api`); sem o cache da API a aba fica vazia, sem reserva do e-mail. O sino lia as duas portas e avisava
ARA/STL/TUP em dobro. Teste: `tests/test_2c_tempo_real_unificado.py` (inclui um que confere o de-para contra a grafia
do cadastro — se o Equipamentos mudar "INVERSOR0 1.1", o inversor perde nome e esperada sem erro nenhum).

**Trackers da 2C pela API com o nome do e-mail (30/09/2026).** O e-mail, os tickets e o registro (`trk_eventos`,
chaveado por ARA/STL/TUP/IPX) chamam o tracker de "Tracker 2.10"; a API, de "TRK10" da planta da UG. O de-para foi
fechado **pela curva** em 28/09 (posição de cada tracker do e-mail × cada um da API, minuto a minuto): os 340 pares da
regra `_2C_TRK_FAIXAS` com diferença média ≤ 0,5° e os PARADOS no mesmo ângulo, a prova que falta a eles (curva reta casa
com qualquer reta — os cinco da Ipixuna caíam todos no TRK24). O prefixo não é a UG: na Ipixuna o grupo 2 atravessa a UG
02 e a UG 03. `_owen_trackers_build` passa a montar o dia pela API (`_2c_trk_build_api`, com o alvo da 2C, `com_alvo` do
`_pv_trk_parse_dia` — o alvo dela é o do e-mail; o da Thopen é furado e não é guardado), e tudo que lia o e-mail segue
com as mesmas chaves: aba (a Ipixuna é UMA usina, 122 trackers), parados da Entrada e da ronda, frota parada,
ocorrências, disponibilidade, App de Campo e a curva que o gêmeo lê. Dia anterior a `_2C_TRK_API_DESDE` (30/09) segue o
histórico do e-mail. A União não está no e-mail nem no de-para: segue pela API com os nomes dela. Equivalência com as
duas fontes na mesma análise, 28/09 cortado às 12:00: os mesmos parados nas quatro usinas; o dia inteiro dá 61 × 6 na
Ipixuna porque o e-mail repete o último valor de 17:19 a 17:59 e a API para às 17:17 — os 6 são os travados em 0° nas
duas. Os parados passaram a levar o `ticket_status` (antes a linha ia com `na_planilha=False`), e a API fora de dia vira
`errout` (a Entrada mostra "de tal hora"), não zero parados. **Desde 03/10/2026 o e-mail saiu do código** (Levi: "agora
está tudo via API do PV Operation"): a aba de falhas, a correlação e a curva por código leem a API PV
pelo `_2c_strings_dia_api`, com as chaves do antigo acervo (código, inversor "U.N", string k = Ipvk) — o que já foi
gravado com elas continua casando; API fora levanta erro (dia com buraco não é guardado). Saíram o `_owen_loop`, o
acumulador (`owen_accum.json`), o `_hist_build`, a página Histórico 2C e as rotas `/api/2c/*`; os trackers de dia
anterior a 30/09 também vêm da API. Em 04/10 saiu o resto: a tarefa do Gmail no PC ("2C - Baixar E-mails
GridCo") foi desligada e o coletor de geração (`coleta API PV`) não usa mais o e-mail nem de reserva.
**Conferido com o e-mail em 04/10**: em 02/10, as mesmas strings mortas e vivas nas 4 usinas (régua
da aba de falhas: 0 × 0 mortas, vivas por inversor 60 de 60); o valor do e-mail é a média dos 5 min anteriores da API
(erro mediano 0,7% Araputanga, 1,2% Tupi, 1,7% Sete Lagoa; Ipixuna 4,2%, o e-mail dela carimba 3 min depois, :03/:08).
As 208 séries "só no e-mail" eram trancadas (o leitor da API já as tira; as da Ipixuna estão só com a chave IPX| e a
régua tira depois). Em 22/09 o e-mail dava 17 strings do inversor 2.2 da Tupi mortas das 08:20 às 10:20 — 0,0 A cravado
no inversor inteiro, buraco do SCADA; a API tem 1–3 A subindo com a manhã. **A Tupi Paulista vai por inversor no dia
passado**: o `custom_query` da usina inteira (20 inversores) responde `400 "Resposta grande demais"`, e o
`_spv_day_records_por_inversor` pede um por vez (ids do `PV_INV_NOMES`, `idefinversor` carimbado: o registro por inversor
vem sem ele). Custa ~25 consultas da cota histórica por dia passado da 2C, por isso o achado de cada dia fechado da aba de
falhas fica em disco (`_FALHAS_2C_PATH`, `falhas_job._cache_2c_*`, marca das travas por sha1 — o `hash()` muda a cada
processo): antes vivia na memória do worker e cada deploy pediria o mês inteiro de novo. Teste:
`tests/test_2c_dia_passado_custo.py`. **O dia fica quente no worker** (`_2c_trk_loop`, de 6 h às 19 h): frio, os parados da 2C levam 51 s (o dia
inteiro de 6 plantas, 8 a 64 MB cada) e quente 5 s, e a Entrada dá 30 s por fonte — o dia vence de 30 em 30 min, no passo
dela, e logo depois do deploy o card saiu "de tal hora". O laço renova 2 min antes de vencer, sem apagar o dia
(`_2c_trk_vence`: se a busca falha, fica o de antes), e dia ainda vazio espera 5 min antes de pedir de novo. **A aba de
trackers da 2C é montada no worker** (`_build_2c_trk_payload` → `_2c_trk_cache`, no snapshot como `2c_trk`, com o drill de
cada usina em `por_codigo`): às 14:42 de 30/09 a Entrada abriu a aba e a tela desistiu aos 90 s — no web o dia estava frio
e a União montava as 7 plantas da `2capi` para usar uma (agora só ela, `_pv_trackers_analise`). A disponibilidade da aba
é recalculada no máximo a cada 30 min (`_2C_DISP_A_CADA_S`): recalcular refaz as ocorrências e grava o `trk_eventos.json`
inteiro (26 MB, no OneDrive). **No web a aba nunca é montada** (`api_owen_trackers`): sem pacote responde `carregando`
(a tela repete em 6 s) e o Atualizar serve o último pacote — às 15:07 de 30/09, antes do 1º pacote do worker, o web
montou sozinho em 104 s e publicou ARA, IPX, STL e TUP com 0 trackers; dia vazio da API também não entra mais no memo
do `_2c_trk_build_api`. **Os parados da 2C sem `force` saem do pacote** (`_2c_trk_analises_publicadas`: o `por_codigo`
de hoje, com até 30 min): a régua de parado sobre o dia inteiro da API leva de 25 a 45 s (39,5 s e 44,6 s seguidas no
servidor) e o card da 2C na Entrada ficou "de 14:48" a tarde inteira. Conferido valor a valor com dado real: os mesmos
9 parados, campo a campo, em 0,01 s contra 58,6 s. A ronda (`force`) refaz com a leitura de agora. **A Curva das
strings da 2C é a da API PV** quando o id é numérico (`_ehApiPv` no `loadCurvaView`, e o CSV em `_strings_curva_longo`):
a rota do e-mail só conhece ARA/STL/TUP/IPX e dava "Sem curva de strings" nas 7 usinas; a SEMP nem tinha ramo.
A tabela de strings da 2C diz a hora e a validade do **pacote da `2capi`** (`cache_ts`, `stale`), não a da
requisição: às 16:20 de 30/09 o servidor mostrava as leituras de 13:40 como se fossem de agora. A trava de ocorrência em dobro está em `PV_TRK_OUTRA_FONTE`, e desde 29/09 o `_pv_parados_rows` também
pula essas usinas (quando a aba de trackers da 2C tinha sido aberta no web, o mesmo tracker entrava duas vezes). A conta principal responde "Invalid id" para
as usinas da 2C: qualquer chamada delas tem de ir por `_pv_token_for`. Teste: `tests/test_fonte_2capi.py`.

**Gráfico de trackers da 2C: só a planta da usina, dias em paralelo (06/10/2026**, Levi: "As curvas de trackers na 2C
estão demorando muito — carrega carrega e no final dá erro", Sete Lagoas de 01 a 05/10). O gráfico pelo código (STL, o
que a aba usa) baixava, para cada dia, o dia inteiro das SEIS plantas da 2C pelo `_2c_trk_build_api` (8 a 64 MB cada),
e os dias iam em série — no servidor, UM dia passou de 600 s; pelo id da API PV, 41 s. Agora `codigos=` busca só as
plantas da usina (o pedaço não entra no memo do dia inteiro, que a aba, os parados e a ronda leem), e os dias do
intervalo vão em paralelo (`TRK_CHART_PARALELO`, também no gráfico da API PV). Medido: 5 dias da Sete Lagoas em 44,6 s
frio e 15,3 s quente. Fonte que não respondeu a tempo não é mais "Sem curva (...) não reportou ângulos": a tela diz que
a busca demorou e oferece "Tentar de novo" (`retryTrkChart`). Teste: `tests/test_2c_trk_grafico_rapido.py`.

**A União entrou em 25/09/2026** ("adicione a usina União em 2C!"): conta oem@, id 18772125, "União " na API (com
espaço), 2.162 kWp, instalada em 22/09 — 6 inversores com 28 Ipv (18 com corrente). No cadastro é "União 1 e 2" (Info
Geral: cliente 2C, Piauí, 12 inversores, 4,46 MWp — a API tem metade, por ora), e o `PV_NOME_API_ALIAS` faz a ponte;
sem ela o card da 2C da Entrada a descartava por falta de cliente. Os trackers dela seguem o caminho das outras três
(aba 2C, pela API). Teste: `tests/test_2c_uniao.py`.

**Cadastro da União (28/09/2026**, Levi: "já está na aba equipamentos porém não apareceu na plataforma"). O Equipamentos
a preencheu sob o supervisório **"UNI"** (UNI_Inv_1.1 a 2.6, 12 inversores de 18 strings), não sob "União 1 e 2" —
`PV_ALIAS_CODIGO` faz a cópia do alias procurar também o código. **Desde 11/10/2026 a API tem os 12** (401313–401318 e
401322–401327; até ali só 6, e o `PV_ALIAS_PARCIAL` copiava só esses): a ponte copia o cadastro inteiro (216
esperadas). **401313–401318 são o GRUPO 2** (`UNI_Inv_2.x`): o coletor fechou assim em 28/09 pela razão entre os trios
(1,17, a mesma do BD 2.1–2.3 × 2.4–2.6) e conferiu com o FusionSolar; a plataforma tinha posto "1.x" pela ordem e
rotulou o grupo 2 como grupo 1 até 11/10/2026. Os 6 novos (401322–401327) são o grupo 1 PELA ORDEM, provisório (as
colunas 1.x do BD estão vazias desde 05/10, sem valor para fechar). Na potência o filtro compara pelo `_nrm` do
supervisório e do nome de exibição, que é como o `POWER_INV` é chaveado.
Drill, curva do dia, curva de dia passado e CSV nomeiam pelo mesmo `_pv_nome_2c`, que vem **antes** da ordem do cadastro:
a ordem é de texto ("1.10" antes de "1.2") e rotularia errado a usina de 10+ inversores que ganhasse cadastro. Até 28/09
a curva de hoje das três da 2C saía "INV-400771" e o drill desenhava a do 1º inversor em todos.

## Sol por estado (macro)

**O pôr do sol não é falha.** Medido em 10/09/2026 às 17:52: 89 de 102 usinas "críticas" no `/api/macro` e
300 eventos "string zerou" numa leitura só do sino — era o anoitecer de setembro (~17:50 em SP) dentro de
janelas fixas ("dia" até 18h; sino até 18:20). Agora `sol.py` calcula a elevação do sol pela capital do
**estado** da usina (Info Geral; não há lat/lon no cadastro) e `_macro_sol_baixo(r)` descarta (o sino, que fazia o
mesmo com `_notif_filtra_novos`, saiu em 02/12/2026) o julgamento ao vivo com o sol abaixo de `SOL_BAIXO_GRAUS` (8°). O D-1 da régua de padrão por
inversor continua valendo à noite.

**A usina que calou com o sol não é "sem comunicação" (05/11/2026; o Levi disse "sim" à proposta).** Às 18:45 de 05/11
a Entrada e a Visão do cliente do Nexus diziam "Sem comunicação" em 44 das 81 usinas da Thopen, quase todas com a última
leitura entre 17h e 18h: no fim do dia o registrador da API PV atrasa e para, e a régua dos 30 min
(`COMM_ALERT_MINUTES`) dispara; às 19:05 eram 12. Agora, com o sol baixo, a usina calada (sem dado, `falha_comunicacao`
ou leitura velha) que mandou dado até `CALOU_COM_O_SOL_H` (2 h, a folga das outras réguas de usina calada) antes de o
sol baixar no estado dela (`_sol_baixou_em`: quando a régua do `_macro_sol_baixo` virou) é "Sem sol"
(`_calou_com_o_sol`): no `_macro_status`, no `_macro_item` (a severidade é a de quem está sem sol) e no guarda da
telemetria parada (`_guarda_telemetria_parada`, que à noite pegaria a que parou às 17:40 assim que passasse de 2 h; e
desde 21/12/2026 não culpa a usina pela tabela atrasada: com a tabela da fonte montada há mais de 1 h,
`_macro_atraso_tabelas`, a idade da leitura é a de quando a tabela saiu, e a linha leva `tabela_de` com a hora, que a
frase da cor diz. Naquele dia 64 usinas da API PV ficaram "Telemetria parada" com leitura fresca às 13:15. A regra da
"Usina desligada · a estação comunica e os inversores não" segue o mesmo princípio, `_tabela_lida_em`: às 19:21 a tabela
da estação renovou antes da de inversores e 55 usinas viraram "desligada"). A
que calou de dia, a sem leitura há dias e a que não manda nada seguem "Sem comunicação" (às 19:05: uma da GreenYellow
calada desde 11:05, uma da API PV sem leitura há 17 dias, as 5 da Sal Energia sem nenhuma). Vale para o macro (a
Entrada e o `/api/entrada/tempo-real`, que o Nexus lê) e, no mesmo dia (o Levi: "quando ficar pronto sobe"), para as
tabelas de strings de cada fonte (Monitoramento): o `_servir_com_sol` marca `calou_com_o_sol` em cada linha, junto da
`sol_baixo`, e desconta essas linhas do card "Usinas sem comunicação" (`alertas_comm`); a tela lê a marca no
`_strStatus`, no `semCom` e na `calada` da linha e no `semComU` do detalhe do inversor. Conferido em produção às 19:53:
10 usinas "sem comunicação", todas de verdade (o Junco pela parte Junco 1, sem leitura desde 01/11), e 110 "Sem sol".
Ficaram de fora, com a régua antiga: o selo "sem com." por inversor do Painel da usina (v2), o dado parado da tabela de
trackers e a comunicação da estação (ETM). Prova: `tests/test_calou_com_o_sol.py` e `test_calou_com_o_sol_tabelas.py`.
**Usina sem estado no cadastro cai na janela fixa antiga** — cadastrar o estado é o que liga a régua para ela. Teste que
usa `_macro_status` com usina real precisa de `freeze_now` em horário de sol, senão passa de dia
e falha à noite.

**A tabela de strings do Tempo Real também (22/09/2026).** Antes ela não tinha noção de noite: às 22h a Athon
inteira aparecia "Sem geração" em vermelho, cobrando todas as esperadas. Agora `_servir_com_sol` marca
`sol_baixo` em cada linha **na saída** das 11 rotas de strings, com a mesma `_macro_sol_baixo`, e tira do card
"Sem geração" quem está sem sol, pelo critério de cada fonte (`_sem_geracao_*`). Na tela (`_strStatus`), sem
sol a linha diz "Sem sol", com esperadas e diferença em "—". Comunicação e o D-1 do padrão por
inversor continuam valendo. A marca é feita na saída e não no build porque o ciclo do worker chega a 15 min, e o
payload em cache é do worker (só se mexe em cópia). **Rota de strings nova precisa passar por
`_servir_com_sol`**: o teste lê o mapa `strings:{...}` do HTML e falha se faltar uma.

## Trackers da API PV: a usina que não respondeu não some (12/11/2026)

Levi: "Acho que a API da PV tá estranha (não tá localizando os trackers de coração e tinha bugado tracker SEMP)". A API PV
respondia em 10 a 60 s por pedido (11-12/11/2026); a leitura de tracker da usina falhava e `_build_pv_trk_payload` (e o
`_pv_trk_payload_da_fonte`, da SEMP) a DESCARTAVA (`except: pass`): a aba ficou com 10 usinas, sem a Coração 1 e 2.
Agora a falha (`fonte_ok=False` da análise, ou exceção) mantém a linha anterior do payload (`_trk_mantem_anteriores`),
com a hora real e `api_fora`/`erro`; a tela já trata leitura velha (mais de 2 h: "Sem dado há Xh"). A usina que
RESPONDEU sem tracker segue fora, e a mantida não entra no livro de ocorrências (só leitura nova abre ou fecha). Teste:
`tests/test_trackers_api_pv_fora.py`.

## Trackers: o tracker mudo é sem comunicação e não some (30/11/2026)

Levi, com o print da Sala: "a usina tem 119 trackers porém só está mostrando 59". Jacundá 1 (JCD100, Athon pela
SunOp): desde 28/11/2026, 60 dos 119 trackers (1 a 36 e 61 a 84, cinco blocos de 12, cara de NCU) não mandam a
posição (POSAT) — nem o acervo do gêmeo nem a SunOp têm ponto; até 27/11 os 119 liam. O catálogo seguia com os 119, a
curva vinha com 59: o `/chart` pulava quem não tinha ponto (o gráfico dizia "59 de 59"), a lista do tempo real dava
"normal" para os 60 (o alvo deles é a mediana da usina, não leitura) e o registro do dia não os via. Regra nova, na
régua única: `_trk_mudos(g, ids)` = tracker da lista da fonte SEM ponto no dia enquanto a frota leu → sem comunicação
(não é parado nem normal; a regra do TRK44 do scadaGridco, 04/08, agora em todas as fontes). Entra em
`_trk_status_from_curva` (cards e gráfico das 4 fontes), no `sem_comunicacao` do registro (`_trk_eventos_do_dia`, com
`todos=` o catálogo na SunOp; nas fontes que devolvem a chave vazia, a própria curva basta) — sem isso o tracker que
emudecia PARADO fechava o episódio nas falhas como "voltou (hora não registrada)" — e o `/chart` da SunOp lista o mudo
sem pontos. A usina inteira muda (MTS100, 52 de 52 sem leitura) NÃO entra: é a usina sem comunicação, com o traço dela.
Na Sala, o chip do mudo é roxo ("sem leitura no dia") e o cabeçalho diz "N sem leitura no dia". O registro de 28 e
29/11 não foi reprocessado (sem episódio aberto no Jacundá; o REGUA_VER não mudou). Conferido nas 9 usinas da SunOp em
27 e 30/11: só o Jacundá tem mudos. Teste: `tests/test_trackers_mudos_30_11.py`.

**O ângulo que não é ângulo (27/12/2026).** O supervisório mandou −1,9e43 graus para 23 dos 128 trackers da Castelo do Piauí
(317 leituras no dia, todas de tracker sem comunicação) e a escala do gráfico ia inteira para esse número: as 128 curvas
viravam uma reta. Os 23 são dos 104 que leem zero o dia todo (103 já em 03/11): só respondem os endereços 1, 3, 12, 14, 23,
25, 34, 36, 45, 47, 56 e 58 de cada NCU, de 11 em 11, o que parece o mapa de registradores do gateway. Regra única,
`scadagridco.angulo(v)`: **fora de ±90° (ou NaN, infinito) a leitura não veio**, nunca zero nem o limite. O corte é o do
ângulo possível, não o do batente: há leitura de verdade além dos 60° (81,3° num tracker travado da Alto Paraná 2).
- **No scadaGridco vale na entrada**: o agora, o histórico, a curva própria já guardada e a lista "Trackers no SCADA da
  Grid" (`trackers_de_agora`). O tracker que só manda lixo segue na conta, como o mudo ("128 de 128 · N sem leitura no dia").
- **Nas outras fontes só o DESENHO perde o ponto** (`_trk_chart_aplica_status`, por onde passam as cinco rotas de gráfico: o
  valor sai nulo e a hora fica). A régua segue com a curva como veio, a mesma dos cartões: o tracker travado que salta para
  172° (Barretos 2, API PV) é "parado" justamente pelo salto (`travado_glitch`); sem ele o gráfico dizia "severo" ao lado do
  cartão "parado".
- O eixo é fixo na Sala e no Strings e trackers, como no Nexus Pocket: ±60°, ou ±90° quando um ponto passa dos 60. Os dias
  que o registro guardou antes (o do scadaGridco começa em 14/12/2026) não se refazem sozinhos.
- O CSV do gráfico também não leva esse ponto no scadaGridco, na 2C e nas contas da API PV. O da SunOp e o do banco da
  Thopen seguem com o que a fonte mandar.
- Teste: `tests/test_trk_angulo_fora_da_faixa_27_12.py`.

**O "Baixar CSV" do gráfico (27/12/2026).** O botão monta `<rota da fonte>/<usina>/chart.csv`: fonte com gráfico de trackers
precisa das três rotas, o drill, o `/chart` e o `/chart.csv`. A GreenYellow, a Apolo e a 2C não tinham a última e o clique dava
404. O arquivo é o período do De/Até em resolução cheia, no formato longo (tracker, hora, angulo), com o "Alvo (referência)" no
fim (`_trk_csv`), e sai da mesma leitura do gráfico (`_sg_trk_curvas_periodo`, `_owen_trk_curvas_periodo`). A 2C aberta pelo id
da API PV baixa o CSV da API PV. Supervisório que não responde ou recusa o acesso (503) é erro, nunca um arquivo vazio.
Teste: `tests/test_trk_csv_27_12.py`.

## Trackers: parado AGORA, no dia de hoje (02/12/2026)

Levi, Araputanga: "só temos 5 parados e vários severos, mas acho que ele está contando os severos como parados". Não
contava. Às 11:32 a aba (cartões, leitura de agora) dava 23 parados e o gráfico (a régua do DIA) dava 6 parados e 31
severos: TRK42-59 seguiram o alvo desde as 06h e DEITARAM (~0,8° com o alvo em -16°) entre 10:30 e 11:00; a média da
manhã boa os fazia "severo", e TRK52/54/56/57 saíam "normal" deitados havia mais de 1 h. (Histórico: 30/11 ~10h o bloco
1-36 deitou; 01/12 1-41 deitados o dia todo; 02/12 ~10:30 o 1-36 voltou e o 42-59 deitou — cara de serviço de campo.)
Regra nova na régua única, `_trk_parado_no_fim(lst, g)`, chamada no `_trk_status_from_curva` (cartões das outras fontes e
o gráfico de todas) e no `_pv_trk_refina_curva` (cartões da API PV): SÓ HOJE, o tracker que não gira (até
`TRK_PARADO_FIM_FAIXA` 3°) há `TRK_PARADO_FIM_MIN` (60 min) ou mais até a última leitura, com a frota girando
`TRK_PARADO_FIM_FROTA` (8°) ou mais nesse tempo e passando a mais de `TRK_ONALVO_MAX` dele, é parado. A distância é a de
TODO o tempo parado, não a de agora: perto do meio-dia a frota passa pelo 0° e o deitado fica a 10° dela (Araputanga às
12:01). A marca `_parado_fim` faz a exoneração "em cima do alvo" não soltá-lo (a prova dos 90 min lia o movimento PARA a
posição deitada como "voltou ao alvo") e sai no `_trk_alvo_mediana`. A conta vai das 08h às 17:30 (fora disso a frota
sai do stow ou volta para ele). Dia fechado não muda. Medido nos dados reais de 02/12: o gráfico passou a 24 parados,
os 23 dos cartões e o TRK46, parado havia 47 min às 11:32. Efeito no caso real fixado da Boa Esperança do Sul 1
(28/09, 12h, `test_trackers_cobertura_curva`): 17 → 18 parados, o Tracker 17 (foi para 0,5° às 10:45 e ficou, com a
frota girando de -21° a -1,5°). Teste: `tests/test_trk_parado_no_fim_02_12.py`.

## String Box: corrente congelada e o 32,77 A (02/12/2026)

Levi, Sala, Sto. Antônio da Platina 1: "6 strings em aberto" no Inversor 1.18 e todas gerando. Provado com 1 consulta
do custom_query: a combiner CMBA2353014755 mandou o MESMO retrato de corrente de 00:00 a 11:05 (430 leituras: Ipv1 6,14
A, Ipv2-4 e Ipv7-9 a zero, Ipv5/6/11 a 32,77 A) com a `tsleitura` nova e a tensão viva (142 V de madrugada, 1.152 V às
08h). A guarda de idade não pega (o carimbo é de agora), e a régua das falhas leu 6 strings "sem corrente" 07:40-10:56
com o inversor gerando igual aos vizinhos (as mesmas 6 em 7 dias de novembro). Das 20 combiners da usina só essa.
- **Congelada** (`_pv_comb_congeladas`, `PV_COMB_CONGELADA_MIN` = 30 min): o mesmo vetor de corrente em leituras
  seguidas por 30 min ou mais, com alguma string acima de `STRING_INV_MIN_MED_A` (a noite a zero não conta). Na curva da
  régua (`_pv_comb_curvas`) essas leituras saem inteiras (a régua não afirma nada); se a leitura de agora é a ponta de um
  trecho congelado, o `_pv_comb_parse` devolve `{"congelada": True, "strings": []}` e o `_combiner_strings` /
  `_combiner_guardada` devolvem None, SEM a reserva da PV Plataforma (lê o mesmo aparelho): o inversor fica "sem visão".
- **32,77 A** (`PV_CORRENTE_INVALIDA_A` = 32,76): 32767 mA, o teto do campo: o canal não mede. Sai da curva da régua e da
  mediana do inversor; na leitura de agora a string fica `sem_leitura` (nem gerando nem falha) e segue na conta de
  ativas como antes (`STR_STATUS_CONTA`: o cadastro a espera; tirar daria "-3 strings fora" sem medida). Na Sala o
  cartão mostra "—" pontilhado, a situação diz "N sem leitura" e a legenda explica.
Conferido nos dados reais: das 20 curvas da usina, 19 idênticas à função antiga; a do 1.18 deixa de acusar as 6. Teste:
`tests/test_combiner_congelada_02_12.py`.

**A curva por string da String Box vem da caixa de junção (28/12/2026)**, com o Inversor 2.2 da Santo Antônio da
Platina 2 aberto: "como tem dados de tempo real e não tem curva?". A lista tirava o número da combiner, e o gráfico lia só o
registro do inversor, que nessa usina tem 13 mil leituras no dia e nenhuma `Ipv`; quem não tinha corrente era jogado fora sem
motivo, e a tela dizia que a fonte não trouxe a curva. O dia inteiro da caixa já vinha na mesma consulta (só a régua das falhas
o usava). Agora, em `_spv_usina_monta`:
- **De quem é a curva da caixa**: o inversor com no máximo uma `Ipv` com corrente no dia inteiro (a Tanabi manda uma só, a soma
  dele), em usina String Box do cadastro ou com o inversor gerando: é a porta do drill (`_spv_sem_string_propria`). Quem manda a
  própria corrente fica com ela; sem caixa, fica o que era antes.
- **Hoje**: a `_pv_combiner_usina`, com a validade da tela (5 min), junto com o `day_inverter` na String Box do cadastro. A
  cópia guardada de outro dia não serve. Leitura que falhou não fica guardada, para o "Tentar de novo" ler de verdade. **A
  cópia de mais cedo não responde pela consulta que falhou agora** (a das 05:40 dizia, às 14h, que nenhuma string passou de
  1 A): quem não tem curva nela diz `fora` ou `cota`, e quem tem leva `caixa_velha`, que a tela escreve ("A curva vai só até
  as 09:28: a API PV não respondeu de novo agora").
- **Dia passado**: a caixa vai na frente, com 1 consulta da cota para a usina inteira; o caminho do inversor custava uma por
  inversor na usina de 20 para não achar nada. Só o inversor que ela não trouxe é perguntado um a um e, sem corrente, vai para
  a potência; se essa consulta falha, o dia não fica guardado e o `motivo_api` diz. Fica em `_spv_caixa_hist`, num bloco só.
  **A consulta da caixa de um dia passado não foi provada na API de verdade** (as 720 leituras medidas em 16/09 eram do dia;
  os testes não podem chamar a API PV).
- **A soma do dia só se compara dentro da mesma fonte**: ela depende de quantas leituras houve, a caixa lê a cada ~2 min e o
  inversor a cada 1. Juntas, a string boa de quem lê menos sairia laranja. Dentro da fonte, conta o sol que cada um leu
  ("A string de corrente baixa", logo abaixo).
- **Quem fica sem curva diz por quê** (`faltando[].caixa`, também hoje): `sem_leitura`, `congelada` (com a hora; também a que
  leu a madrugada em zero e travou depois), `sem_corrente` (nenhuma string passou de 1 A), `fora`, `cota`. A tela escreve em
  `CAIXA_PORQUE`. A falha que passa (`fora`, `cota` e o `motivo_api` de `SPV_PASSA`) tem "Tentar de novo", e as outras também
  enquanto o dia é hoje (às 7h a caixa ainda não passou de 1 A): na aba Strings, na linha aberta das Ocorrências e na Corrente
  das strings.
- **A curva é só de quem ela diz ser**: a resposta traz a usina inteira, e a única caixa que respondeu dava a curva dela a todos
  os outros. Item único só vale para outro nome na rota que responde um inversor por vez (`?inv=`) ou na usina de um só.
- A `unidade` que a API PV manda é o nome da medida (`corrente`, `potencia`): a Sala e a tela das Falhas escrevem A e W.
- Prova: `tests/test_curva_da_caixa_de_juncao_28_12.py` (a rota) e `tests/test_sala_curva_da_caixa_28_12.py` (a tela).

**A string de corrente baixa se mede pelo sol que o inversor leu (28/12/2026).** O laranja da Corrente das strings (aba
Potência) e o do PDF das strings é a soma do dia abaixo de 90% da mediana da usina (`SPV_SUB_FRAC`), e a soma tem uma parcela
por leitura: o inversor sem leitura das 9h às 13h saía com todas as strings laranja, sem defeito nenhum. (O laranja da aba
Strings e da página Strings e trackers é outro, o da leitura de agora: `_classifica_strings`.) `_spv_sol_lido` diz quanto sol
cada inversor leu contra o típico da usina, em toda fonte da curva (API PV, caixas de junção, SunOp, scadaGridco e banco), cada
uma com a dela:
- **Até 10% de diferença, para mais ou para menos, a soma se corrige; acima, o inversor só se compara consigo mesmo** (sem
  `inv_sub` nem mediana da usina), com a string do meio entre as que geram: com metade das entradas sem uso, a do meio de todas
  era a própria fraca, e ela passava por boa. A string com defeito segue laranja nos dois casos. O típico é a mediana: se a
  maioria calou no mesmo trecho, ela se compara entre si, e quem leu tudo é que fica de fora.
- **A medida**: cada leitura vale o sol da meia hora dela, que é a mediana, entre quem leu ali, da corrente média por string.
  Só contar leituras não serve: a caixa lê 24 h, e a que travou das 10h às 12h tem 92% delas e 72% da soma. Ver se a meia hora
  teve alguma também não: a comunicação ruim derruba leituras soltas, e nenhuma meia hora fica vazia.
- **Sem falha de leitura, nenhum número muda**: a meia hora que ainda se abre não é falta, a parte vai em % inteiro, e uma
  leitura a mais ou a menos é só o minuto de cada um. Uma no dia inteiro, e não por meia hora: na SunOp e no banco, de 5 em 5
  min, uma por meia hora já são 17% da soma. Antiga × nova, nenhum valor diferente: 1.104 usinas inventadas e três dias reais na
  API PV (no quarto, dois inversores que leem o dobro saem da comparação), dois na SunOp (`tests/fixtures/strings`) e 21 usinas
  do banco em 27/12.
- **Leitura a zero é parada, não falta**: o inversor parado que seguiu lendo segue laranja.
- **Um inversor por vez** (`?inv=`, como a Sala pede a SunOp e o scadaGridco): o pedido só traz a leitura dele, e o sol que os
  outros leram vem guardado junto da mediana da usina (`parte`, em `_sunop_str_med_cache` e `_pg_str_med_cache`), sem busca a
  mais. Quem guarda a mediana guarda a `parte`: sem ela, o inversor só se compara consigo. Nessas fontes o sol sai de uma string
  só de cada inversor (`_str_ref_da_usina`): as irmãs vêm nas mesmas leituras (212 inversores do banco em 26/12, em nenhum a
  contagem difere). **É a do meio entre as que geram**: no banco, 1 entrada em cada 3 não tem uso (a do meio de todas podia cair
  numa delas), e numa usina dez das 28 de cada inversor marcam 655,35 A dia e noite (a que mais gerou era uma dessas).
- **Limite**: no começo da manhã uma leitura vale de 4 a 14% da soma, e a string que já está a uns 95% das vizinhas pode ficar
  laranja por alguns minutos.
- **Fica sem isto** a potência por string de dia passado (`_spv_usina_historico`), que traz a soma pronta da fonte.
- Prova: `tests/test_sol_por_inversor_28_12.py` (API PV e caixas) e `tests/test_sol_por_inversor_sunop_banco_28_12.py`.

## Trackers: só se julga depois que a frota começa a rastrear (27/11/2026)

Levi, com a Sete Lagoas (2C) dizendo "43 trackers novos ... parou em 27/11": "provavelmente era início do dia, que estava
tudo parado, e aí vocês contaram como ocorrência. Tem que contar desde do período solar [...] quando começou a se
movimentar até o final"; "revisão em todas as fontes, para que na falha do mês o dado seja confiável". Medido: o pacote
das falhas das 13:05 tinha 28 episódios da Sete Lagoas abertos às 06:00 (o início inventado da classe "parado" sem
evento), "maioria da frota parada", e o gráfico das 14:30 mostrava 4. Duas causas, as duas corrigidas nos motores
comuns (valem para API PV, 2C, SunOp/Axis e Banco, no registro, nos cards, no gráfico e nas falhas):
- **A régua via o batente da 2C como "fora de faixa".** O "travado_glitch" da v2 contava |ângulo| > 55° como fora de faixa,
  e a 2C para em ±55,7°: com a frota no batente da manhã (06:33–07:40) e a curva em degraus, a frota inteira virava
  parado. O limite agora é 1° acima do batente da usina (`trk_regua_v2._lim_fora_de_faixa`: a mediana do p95 de |ângulo|
  dos trackers, entre 55° e 60°); o salto de verdade (90°, 180°) segue parado.
- **Nada esperava a frota começar.** `_trk_inicio_rastreio`: o fim do 1º platô da mediana da frota que começa antes das
  09:00 (30 min ou mais dentro de 2°; a última célula dele), quando ela se afasta 5° ou mais. Hoje, até 60 min depois
  dele (e até 11:00 sem ele), não se julga: o registro guarda a usina como não classificada (`classes` None) e as falhas
  atravessam o dia; só segue parado quem já estava parado ontem (a regra do dia anterior). O despertar do detector de
  eventos é ele (o "algum tracker variou 5°" pegava a ida ao batente às 06:00), e o episódio sem evento das falhas
  começa nele (`inicio_rastreio` no registro), não às 06:00. A régua em si segue na janela 06–18: cortá-la no início do
  rastreio mudava a amplitude robusta com poucos pontos (Boa Esperança do Sul, 28/09: um pico de −38° tirava do parado
  um tracker travado em 0°).
- **O mês refeito:** `REGUA_VER` ganhou "|rastreio1", e o backfill da hora refaz, devagar, os dias da régua anterior em
  todas as fontes (o dia de régua antiga conta como não classificado em `_trk_ev_dia_classes`).
- **Os parâmetros dos status (para conferir com o Levi):** parado = amplitude robusta (p02–p98) < 10° no dia, ou congelou
  90 min ou mais fora do batente e não retomou 25°, ou glitch (75% de leituras repetidas e 20% fora de faixa), ou sem
  comunicação promovido; severo = congelado numa faixa de 2° por 30 min ou mais, a 13° ou mais da frota (15° no batente);
  médio = 8° a 15° (Thopen 15,5°) de desvio por 30 min ou mais, só em 07:30–10:00 e 14:30–17:00 (`MEDIO_JANELAS`; os
  comentários antigos dizem 10:30 e 17:30); leve = congelado 15–29 min, ou desvio sustentado até 12°.
- **De madrugada também não se julga (28/12/2026).** À 01:17 a Sala contava 1.736 trackers parados, e a aba de uma usina
  dizia "150 de 150" (a véspera inteira teve 4). O dia da curva saía só das leituras das 06 às 18 h: antes disso ela não tinha
  dia, não era "hoje", e a espera acima não valia. Sem leitura na janela, o dia agora é o da última leitura (a curva que o
  fechamento das 01:30 relê segue sendo a de ontem). Até a frota rastrear, a lista, a aba, o Início e a ronda contam só quem já
  estava parado no último dia julgado, de madrugada como às 06:20.
  - A resposta leva `aguarda_rastreio` até 60 min depois de a frota começar (`_trk_aguarda`: os parados do último dia julgado).
    A aba da Sala diz que o dia ainda não foi julgado, escreve esses como "Parado no último dia classificado", sem o vermelho,
    e se relê depois das 7h até o dia ser julgado (a lida à 01:17 ficava o dia inteiro com o número da madrugada).
  - O Banco abre no dia da última leitura (`_pg_trk_default_date`): de 0h às 6h ele abria o dia anterior inteiro.
  - Prova, em todas as fontes e hora a hora: `tests/test_madrugada_28_12.py`.
Prova: `tests/test_trackers_inicio_rastreio_27_11.py`.

## Trackers: curva curta não é parado, e o dia anterior (28–29/09/2026)

**Piso de cobertura** (`_trk_curva_curta` + `_trk_piso_cobertura`, na SAÍDA dos dois dispatchers, curso e perdas, nas
duas réguas, antes do `_trk_promove_semcom`): o "parado" de quem tem curva curta vira "normal". Curta = tem leitura na
janela, cobre menos que `TRK_COBERTURA_MIN_H` (4 h), a frota não girou mais que `TRK_ALVO_MOVE_MIN` no intervalo DELE
e ele não emudeceu (última leitura contra a MEDIANA da frota). Caso real: a Guaratinguetá V às 15:44 de 28/09 tinha 48
"parados" com 40 min de curva — a v2 chama de parado quem tem amplitude < 10° sem perguntar quanto a curva cobre, e a
guarda de 4 h só existia na pré-classificação dos motores, que o `_trk_status_from_curva` sobrescreve.

**Regra do dia anterior** (`_trk_parados_antes`, argumento `manter` dos dispatchers): de manhã toda curva é curta, e o
piso sozinho adiava para ~10 h as paradas de frota travada havia dias — a ronda das 08:25 deixaria de citá-las. Quem
estava parado no último dia CLASSIFICADO do registro (até `TRK_MANTER_DIAS` atrás) não é rebaixado. Todos os pontos que
classificam passam a usina: motores da SunOp, Banco e 2C, refino da API PV, os 4 gráficos, o registro do dia e a
reserva das Ocorrências. O web carrega o `trk_eventos.json` (26 MB) só no boot, então o worker grava junto, no
`_trk_ev_save`, um índice pequeno do fim de cada dia (`trk_parados_fim_dia.json`) que o web relê pelo mtime.
**A gravação do registro (02/11/2026, auditoria do worker, achado 3).** Cada recálculo das ocorrências de hoje regravava
os 26 MB, 20 a 30 vezes por hora, e as threads e o web gravavam pelo MESMO `.tmp` (o lock só na montagem do texto): duas
gravações cruzadas publicavam um arquivo quebrado, que as Falhas leem como "sem trackers". Agora cada gravação tem o seu
`.tmp` (`_grava_texto_atomico`), e no worker a de hoje grava no máximo a cada `TRK_EV_GRAVA_S` (10 min); a que fica
pendente o `_persist_loop` leva ao disco (`_trk_ev_grava_pendente`), e o fim do backfill força. **O web não grava nem o
`trk_eventos.json` nem o `paradas_book.json` (25/12/2026):** ele carregava os dois só na subida e regravava essa cópia
velha por cima do que o worker tinha escrito; se o worker reiniciasse antes de regravar, os dias sumiam (a GreenYellow e a
Apolo não têm recoleta). Hoje o web relê o livro de paradas quando o arquivo muda (`_paradas_book_rele`), a fonte que o
arquivo não tem ele calcula só na memória (`do_web`), e as três rotas que refazem o registro
(`/api/pv/trackers/eventos/gerar`, `/api/trk/eventos/rebackfill` e `/api/perdas/fechamento?run=1`) respondem 409 no web
(`_so_no_worker`): o worker já faz isso de hora em hora e às 01:30. Prova:
`tests/test_web_nao_grava_registro_de_tracker_25_12.py`. (O
"todos os trackers parados desde", `_trk_parada_reconcilia` e a `/api/pv/trackers/parada`, saiu em 02/12/2026: não tinha
leitor.) Prova:
`tests/test_worker_trk_eventos_gravacao.py`.
Medido às 08:36 de 29/09, nas mesmas curvas (régua de produção sem piso / só o piso / piso + dia anterior): API PV 451 /
146 / 363 (Brodowski, Guatambu 4 e Primavera voltam inteiros; Córrego do Sapucaia 26 / 0 / 0 e São Bento do Una 52 / 0 /
11 — os falsos da manhã continuam fora); Banco 284 / 94 / 161 (Aparecida 3 66 / 17 / 64); Athon 72 nas três.
Testes: `tests/test_trackers_cobertura_curva.py` e `tests/test_trackers_piso_dia_anterior.py` (as duas réguas).

## API de campo: os trackers parados de todas as usinas (`/api/campo/parados`, 05/11/2026)

Para a ronda do App de Campo (Levi, pela sessão do App: "a ideia é o técnico ver todos os trackers parados das UFVs que
estão para eles"). `GET /api/campo/parados` com a `x-api-key` (`CAMPO_API_KEY`, a mesma do `/api/campo/ronda`), pelo
endereço público `https://app.gridco.com.br/api/campo/parados` (o Caddy já manda `/api/campo/` à plataforma).

- **De onde vem:** da montagem da Entrada do tempo real (`_entrada_tempo_real_build` → `_campo_parados_guardar`), a mesma
  lista que dá o número do card de trackers parados. Nenhuma chamada a mais às fontes (a SunOp é paga). A Entrada se
  refaz de 30 em 30 min (5 min quando uma fonte atrasou); `proxima_em_s` diz quando. Chamar mais vezes não traz dado novo.
- **Formato:** `{"atualizado", "proxima_em_s", "fontes": [{"fonte", "lida", "atualizado", "atrasado"}], "usinas": [{"usina",
  "cliente", "fonte", "falhou", "atualizado", "atrasado", "n_parados", "parados": [{"tracker" (nº), "nome", "status"
  ("parado" | "sem_comunicacao"), "desde", "atual", "alvo", "disparidade", "inversor", "com_os"}]}]}`. A usina é o nome da
  Entrada (o do Monitoramento), uma linha por usina das fontes de trackers, com ou sem parado.
- **Regra de dado:** fonte que não respondeu = a usina sai com `"falhou": true`, SEM `parados` e sem `n_parados`; nunca
  zero no lugar de "não li". Fonte que atrasou usa a lista da última montagem boa com a hora dela (`atrasado: true`), até
  3 h (`_ENTRADA_TRK_ULTIMO_MAX_S`, o mesmo teto da contagem do card). Processo recém-subido, antes da 1ª montagem: 503
  com `"aquecendo": true`.
- **Todo parado vai com o tracker dele** (08/12/2026, Levi: "quando tem tracker parado mostra o tracker 999, o que tá
  faltando?"). A Athon/Axis entra na Entrada pelo RESUMO do worker (`_entrada_trk_do_resumo`), e o resumo só trazia a
  contagem: cada parado ia sem `tracker`, o `_pv_trk_num(None)` dava 999 e o App juntava todos num item ("Tracker 999 · N
  registros", 119 parados em 7 usinas da Athon às 17:07 de 08/12). Agora o `_build_sunop_trk_payload` guarda em cada
  linha a `parados_lista` (os parados e os sem comunicação: id, ângulo, alvo, ticket; `_sunop_parados_compactos`) e a
  Entrada monta uma linha por tracker, com o `desde` da curva. A contagem e o "com OS" do card não mudam (a mesma régua do
  `parados_com`). Fonte nova de trackers na Entrada: a linha TEM de trazer o `tracker`; só contagem dá 999 no App.
  GreenYellow e Apolo (SCADA) já trazem (`tracker-ncu1-002`, `62`). Prova: `tests/test_campo_parados_athon_numero.py`.
- **Sem comunicação também vai ao App, mas não conta como parado** (08/12/2026, Levi: "sem comunicação pode aparecer
  também [...] não precisa ser só status 100% parado"). Um tracker mudo fica com status "normal" na régua
  (`_trk_status_from_curva` só liga o `sem_comunicacao`), então nenhuma lista o levava. Agora os montadores da Entrada
  (`_pv_parados_rows`, `_owen_parados_rows`, `_pg_parados_rows`, `_sg_parados_rows`, `_sunop_parados_rows` e o resumo da
  Athon/Axis) pedem `com_sem_com=True`: o mudo entra com `so_sem_com: true` e sem `desde` (a varredura de 70 dias do
  `_trk_parado_desde_hist` é de parado, não de mudo). A regra de quem entra é uma só, `_trk_vai_a_lista`. O card e o
  `trk_com_os` contam só parado (`conta = not so_sem_com`); a lista do App leva os dois, e o `n_parados` da usina no
  `/api/campo/parados` é o tamanho dela (parados + sem comunicação, cada um com o seu `status`). As telas da plataforma
  (`/api/pv/trackers/parados` e afins) chamam sem o parâmetro e não mudam.
- **Card cujo tracker chega por outra fonte** (09/12/2026). A SEMP (Tucano 1 e 2, 40 trackers cada) e a Alves Lima
  (Morada Nova, zero trackers hoje) são lidas na varredura da conta principal da API PV: o parado delas vem na lista "API
  PV" e casa com o card "SEMP"/"Alves Lima" pelo nome. O card contava, mas o `_campo_parados_guardar` só aceitava card
  de fonte de `fontes_trk` e pulava a SEMP inteira: nenhum tracker dela chegava ao App, nem a usina com zero. Agora
  `_ENTRADA_TRK_VIA` diz por qual fonte o card recebe tracker; a hora, o `atrasado` e o `falhou` são os dessa fonte, e a
  lista vai junto na memória da fonte (`por_fonte["API PV"]`). Fonte nova que chega por outra entra no mapa. Quem NÃO
  tem tracker na fonte: Sal Energia (Modbus) e RenoGrid (a plataforma não lê tracker da SolarEdge).
- **Sem refazer o que já foi feito** (08/12/2026, Levi: "informações que o Nexus já tem, sendo passadas pro app de campo
  [...] sem precisar de reprocessamento"). Medido no servidor às 17:55: a lista da API PV levava 46 s e a da Thopen 42 s,
  contra o prazo de 30 s da Entrada; as duas eram jogadas fora e a Entrada usava a da montagem anterior (14:15 e 16:53,
  "atrasado"). Duas mudanças: (1) a Thopen (`_pg_parados_rows`) usa a análise que a volta do PG já guardou
  (`_pg_trk_det_da_copia`, vale 15 min) e só calcula a usina que não tem cópia; (2) a lista que termina DEPOIS do prazo
  fica em `_ENTRADA_TRK_TARDIO` e a montagem seguinte a usa, com a hora dela (`atrasado`, até 40 min,
  `_ENTRADA_TRK_TARDIO_MAX_S`), só para a fonte cujo fio ainda corria no prazo (a que falhou não ganha lista velha). A
  API PV continua lenta por natureza (o `desde` e o BD_Trackers por tracker); levar isso para o worker é o próximo passo
  se a lista tardia não bastar.
- **`cabine`** (17/11/2026, Levi: na ronda do App, os trackers da API PV "venha com qual a cabine antes"): em cada
  tracker, "Cabine N" pelo N do "Inversor N.M" a que o BD_Trackers o liga; sem inversor ou com nome fora do padrão,
  vazio. O App só precisa mostrar o campo.
- **`usina_fracttal`** (05/11/2026, pedido do App: ele guarda a usina pelo nome do Fracttal e, pelo nome do tempo real,
  só 29 de 95 casavam): na usina e em cada tracker, o nome da coluna "Usina Fractall" da aba Equipamentos (com as chaves
  do Nexus), pelo nome EXATO ("Usina" ou "Usina Supervisório", com ou sem o "(577)"), nunca pelo trecho. O tracker usa o
  nome que a fonte dá à usina dele (a de verdade, antes da macro). A usina do tempo real que cobre mais de uma do Fracttal
  (Altair = Altair 1 a 5) sai com `usina_fracttal` vazio na linha e o de cada tracker preenchido; nome que aponta para duas
  usinas do Fracttal não resolve (vazio). Medido em 05/11: 93 das 95 usinas pelo nome da linha (sem par: Coração 2;
  ambígua: Rodrigues 2). Mapa em `_campo_fracttal_mapa`, guardado 10 min.
- **`cod_fracttal`, `cod_a_confirmar`, `cod_motivo`** (21/11/2026, Levi pelo chat do App: "eu queria que a gente
  linkasse tudo que está com chamado aberto com os dados que vêm da API daquelas usinas"): em cada tracker, o código do
  ativo do Fracttal (Estrutura Trackers) pelo de-para de trackers (`trackers_depara.xlsx`), com a regra do Criar OS de
  tracker (`_falhas_os_trk_par`: o nome do cadastro pelo plant_id; o número repetido com ativos diferentes só pelo nome
  exato; nunca chute). O App confere o chamado aberto pelo código no quadro de chamados do Nexus, em vez de pedir a
  plaqueta. O par "a confirmar" do de-para vai com o código e `cod_a_confirmar: true` (Levi: "a confirmar vai marcado"):
  o App pede a conferência pela plaqueta. Sem par: `cod_fracttal` null e o motivo; o de-para quebrado nunca derruba a
  lista. Medido em 21/11 às 21:40 (830 parados, pela regra vista de fora, sem o cadastro): 254 casados, 98 a confirmar,
  66 com o número repetido (Brodowski e as que juntam usinas; no servidor o cadastro resolve parte), 96 fora do de-para
  da usina (os 66 da Athon), 316 em usina sem de-para (GreenYellow 176, Thopen 52, 2C 50, Assis 30). O de-para inteiro:
  4.745 trackers de 104 usinas, 2.883 casados, 1.430 a confirmar, 432 sem par, atualizado em 21/09/2026.
- **O código do tracker é sempre o de hoje** (25/12/2026): o PCM trocou o código de 11,5 mil ativos em 23/12, e 2.824 das
  4.843 linhas do `trackers_depara.xlsx` têm o antigo. A planilha não se reescreve: `_frac_cod_de_hoje` traduz na leitura,
  pela ligação da dimensão de equipamento do Nexus (`_nexus_codigos()["antigos"]`), e vale para o de-para
  (`_trk_depara_saida`), para o chamado aberto com o código antigo (`chamados_da_usina(hoje=...)`, o azul da Sala) e para a
  busca do ativo no Fracttal (`_frac_ativo`). Prova: `tests/test_trackers_codigo_de_hoje_25_12.py`.
- **`chamado` e `chamados`** (09/12/2026, Levi, depois do feed de Ocorrências: "se a performance linkou aquele chamado,
  aquele tracker do supervisório, quando chegar no app de campo, já vai aparecer que tem chamado aberto [...] não vai ter
  a opção dele ficar mexendo [...] bora fazer essa ponte aí, para não ser só uma visualização vazia"): em cada tracker, o
  chamado de tracker em aberto que a Sala pinta de azul, pela MESMA regra da aba Trackers (`_sala_ch_grupos`: o código do
  de-para e a ligação feita à mão na Sala, com a chave `semp|`/`alveslima|` valendo para a linha `pv`): `{os, codigo,
  situacao, status, desde, dias, fabricante, componente, ligado ("de-para" | "performance"), por, em, outros}` ou null; no
  topo, `chamados: {ok, lido_em, motivo}`. Sem o livro de chamados, os trackers saem SEM a chave `chamado` e `ok` false
  ("não li" nunca vira "sem chamado"). Calculado na leitura (não na montagem da Entrada), guardado 2 min por montagem e
  leitura do livro; a ligação nova na Sala limpa (`_CAMPO_CH`). Cada linha guarda `_ref` (fonte do de-para, plant_id,
  usina na fonte, id do gráfico), que não sai na resposta. O App (servidor, ramo `trk-chamado-perf` do `rb368`) põe esse
  chamado como o "chamado aberto" da v333: o aviso, sem os botões, fora das pendências, mesmo sem ler o livro no banco
  (403 do Azure desde 04/12). Prova: `tests/test_campo_parados_chamado_09_12.py`.
- **De-para das usinas que faltavam** (22/11/2026, Levi: "pode fazer as duas, sobe"): 482 trackers novos em
  `trackers_depara.xlsx` (4.745 → 5.227), todos "(CONFIRMAR)", só onde a contagem da fonte bate com a do Fracttal (foto
  `nexus_ativos_fracttal` do banco, de 04/11; cada código conferido lá): Araputanga 59, Sete Lagoas 59, Macaíba 1 90 e
  Santa Bárbara I 52 pelo mesmo número ("por número, mesma contagem"; na Sete Lagoas, os 4 chamados abertos
  ETKR38/49/51/58.200 eram os Tracker 1.38/1.49/1.51/1.58 parados na API em 21/11); Ipixuna do Pará (49 + 73 = 122, o
  Fracttal em série única .100) e Tupi Paulista (30 + 30 + 40 = 100, o Fracttal em blocos .101/.102 de 50) "por bloco na
  serie unica". Castelo do Piauí (128 na fonte x 66), Cedro 1 e 2 (68 x 67 + 67) e Demerval Lobão (126 x 100) NÃO
  fecham pela contagem: estão nas Pendências da planilha, sem chute. Depois (Levi: "faz a Rio do Peixe e sobe"): a Rio do
  Peixe I e II NÃO fecha (96 na fonte numa série só, 192 no Fracttal: APOL-RDP100 .101 e .102, e a fonte não diz o bloco)
  e a Iramaia II também não (45 x 48): Pendências; a Gravatá II fecha (48 = 48) e entrou. Prova:
  `tests/test_trackers_depara_planilha_real.py`.
  Os chamados abertos de tracker em 21/11 (140): 40 ligados; 58 abertos no ativo da usina inteira ("…-ETKR1", não é um
  tracker: Timon tem 12), que nenhum de-para liga; o resto, palpite a confirmar ou usina sem fonte de trackers.
- **`parte` e ângulo** (05/11/2026, o retorno do App com o dado do dia): na API PV, cada tracker leva `parte`, o nome da
  usina na fonte quando a linha junta várias (pelo `plant_id`, do `_pv_trk_cache`): a Assis vem "Assis" nos parados, mas
  são quatro skids, cada um com o seu TRK1, sem o inversor; o App juntava os TRK1 num item só. O `usina_fracttal` do
  tracker sai da parte primeiro (assim a Rodrigues 2, ambígua pelo nome da linha porque uma linha da aba "Rodrigues 2"
  aponta para a Rodrigues 1 no Fracttal, casa pelos skids "Rodrigues 2.1 (233)" a "2.3"). Sem comunicação, `atual`,
  `alvo` e `disparidade` vão null: o 0,0 da fonte não é leitura. A Coração 2 segue sem nome: a aba não tem a "Usina
  Fractall" dela (cadastro).
- **Usina sem tracker** aparece com 0: o "0" diz só que a fonte respondeu e não há parado; quem decide se a UFV tem
  tracker é o catálogo do App.
- Prova: `python -m pytest -q tests/test_campo_parados.py`.

## Comunicação: o book de status da UFV (`/api/entrada/tempo-real/comunicacao`, 11/11/2026)

Levi: "Ao clicar em comunicação quero os checks [...] strings, POA, GHI, POA RI, PLUVIÔMETRO, TRACKERS. Tem que mostrar uma
tabelinha mostrando o que tem e o que não tem!" e "criar um book de status da UFV, se está funcionando, problema de string,
inversor desligado, usina desligada, usina sem comunicação" (Performance > Tempo real, no Nexus).

- **Onde clica** (`docs/redesign/Entrada.html`, janela por cima da tela com o fundo desfocado, Esc fecha): o rodapé
  "N sem comunicação" / "comunicação ok" de cada card do nível 2 (aquele card), o botão **Comunicação** ao lado do
  Atualizar (nível 2: todas; nível 3: a fonte aberta) e o card "Sem comunicação" do nível 3. Dentro: seletor de card,
  filtro por status com a contagem, uma linha por UFV; o porquê de cada marca no título da célula.
- **Status** (`_comm_status_ufv`), a régua do macro sem nada novo: `sem_comm` → Usina sem comunicação; `desligada` e
  `sem_producao` → Usina desligada (sem_producao = potência ~0 com dado: **escolha a confirmar com o Levi**);
  crítico/atenção com `inv_off` > 0 → Inversor desligado; o resto do crítico/atenção (strings abaixo e o inversor fora do
  padrão D-1, que o macro põe no degrau da falha de string) → Problema de string; ok com o sol baixo → **Sem sol** (fora da
  lista do Levi: de noite nada se julga ao vivo); ok → Funcionando, com a causa ("Baixa irradiância", "Sem visão").
  O status vem da linha VIVA do rollup (`_ENTRADA_TR_VIVO["vivo"]`, guardada pelo `_entrada_tr_strings_ao_vivo`).
- **Colunas**: `tem` (a fonte manda e chegou leitura; `alerta` = POA/GHI zerado com sol ou valor de erro), `nao` (a fonte
  não manda: a estação responde SEM o sensor, a aba de trackers da fonte não tem a usina, sem visão por string, Sal Energia
  é Modbus sem tracker) e `sem` (sem leitura agora, tabela não montada, ou a plataforma não lê). Nunca `nao` chutado:
  day_meteo vazio é `sem` (a API PV responde igual para usina sem estação e estação calada); estação com mais de 2 h
  (`USINA_DESL_VELHA_MIN`) vira `sem`, mas o sensor que ela nunca mandou continua `nao`.
- **De onde** (só memória, nenhuma chamada às fontes, não dispara a montagem da Entrada): ETM = `_etm_cache`/`_*_etm_cache`
  (visão geral) + pré-análises (`_COMM_ETM`); trackers = as abas de trackers (`_COMM_TRK`). Pluviômetro só da API PV: o
  `fetch_etm_plant` passou a guardar `chuva`/`chuva_status` (`chuTotal` ou `Chu`) da MESMA resposta do day_meteo — o
  valor não é confiável, só a presença. Até o 1º ciclo da ETM depois do deploy a coluna sai `sem`. Não lidos (ficam
  `sem` com o motivo): POA-RI do banco da Thopen (a 3ª coluna de lá é a temperatura do módulo), pluviômetro da SunOp e do
  banco, ETM da SolarEdge e da Sal Energia (Modbus sem leitura), trackers da SolarEdge. A GreenYellow e a Apolo leem a
  estação `weather` do scadaGridco desde 11/11/2026 (`_gy_etm_cache`/`_apo_etm_cache`): POA, GHI e POA RI pela análise,
  o pluviômetro pelo `pluviometro` dela ("-" = ✗), e a usina que não está na análise montada = ✗ "o supervisório não
  tem estação desta usina" (a Apolo inteira). O `_etm_leitura_por_pid` (régua da usina desligada) passou a ler as
  análises certas da SunOp, da Axis e do banco (os nomes estavam errados e ela nunca as via) e as do scadaGridco.
- **Nexus**: a rota cai no prefixo `/api/entrada/tempo-real` da chave de leitura (`leitura_nexus._GET`); nada a mudar lá.
- Prova: `python -m pytest -q tests/test_entrada_comunicacao.py`.
## SunOp: a lista de usinas quando o catálogo não vem (05/11/2026)

Levi: "a API do SunOp não está comunicando??". O catálogo inteiro do serviço de dados (`/data/v2/metadata` sem usina, a
lista das usinas da Athon) passou a voltar **504 da própria SunOp depois de ~90 s**; a consulta por usina seguia 200 e o
token de API vale até 06/2027. A cópia de 24 h da lista (`sunop_plants_cache.json`) venceu às 00:44 e a Athon ficou com
ZERO usinas no tempo real até a correção; cada ciclo tentava o catálogo de novo (265 "metadata" no contador até as 10:47).
Agora `_sunop_plants_do_dados`: catálogo que falhou → a última lista boa do disco, de qualquer idade (a lista muda uma vez
por ano); sem o disco, o inventário das Fontes do tempo real (o que a SunOp devolveu da última vez); sem os dois, vazio
(nunca inventa usina). Depois de uma falha, 30 min sem pedir o catálogo (`SUNOP_CATALOGO_ESPERA_S`). Prova:
`tests/test_sunop_catalogo_504.py`.

## Análise das usinas (`/painel/analise-das-usinas`, `templates/analise_usinas.html`, `analise_usinas.py`, 25/11/2026)

**Para que serve.** A tela que substitui o **Painel NOC**, o **Histórico de PR** e a **Disponibilidade**, e traz os
expurgos (Levi, 24-25/11/2026, em 10 rodadas de mockup com dado real da Santarém 2). **O desenho, as regras, as decisões
dele e as entregas estão em `docs/analise-das-usinas.md`: leia antes de mexer.** As telas antigas seguem no ar em
paralelo até o OK dele. No Nexus: Performance › Análise das usinas (porta única; o mapa nos dois lados).

**Entrega 1 (no código): a visão inicial.** Cards por usina agrupados por cliente (ou "Mais urgentes"), filtros no molde
do Histórico de OS do OS Creator com o seletor no estilo do Nexus (nenhuma lista padrão do navegador), lista no botão,
ocultar usina PARA A EQUIPE e o PDF (uma página por cliente).
- `GET /api/analise/usinas?mes=AAAA-MM`: o Gerencial (`_gerencial_payload`, a régua dos números do topo nas duas
  visões, decisão de 25/11) + a disponibilidade e as ocorrências pela régua do COS (`_falhas_disp_mes`, o mesmo índice que
  vai para `falhas_performance · disponibilidade_dia`: só guarda os dias com perda, o dia que falta vale 100%; a usina que
  a régua não cobre fica SEM disponibilidade, nunca 100%) + a mobilização (a coluna "Data de mobilização" da Info Geral,
  `INFO_GERAL[..]["mobilizacao"]`) + as ocultas (`analise_ocultas` no estado). O mês corrente vai ao Gerencial sem ano e
  mês (o snapshot de agora). Gerencial fora = 503, nunca a lista vazia.
- `POST /api/analise/ocultas` `{usina, oculta}`: quem ocultou é o da sessão; log em `logs/analise_usinas.log`. O gestor só
  lê (`leitura_nexus`: `/api/analise` em `_GET_GESTOR`, as gravações em `GRAVACOES_GESTOR`).
- As regras (o semáforo, o pior dos três sinais, o agregado do grupo pela conta do Gerencial, a disponibilidade do mês)
  moram em `analise_usinas.py`, puro. Testes: `tests/test_analise_usinas.py` e `tests/test_analise_usinas_rotas.py`.
- O card abre o diagnóstico da usina na mesma tela (`?usina=<nome>&mes=AAAA-MM` é o link direto; Esc ou "← Análise
  das usinas" volta).
- **O mês do painel vale no Aplicar, e só a resposta do último pedido pinta (03/12/2026, Levi: "o filtro não tá
  filtrando de fato").** Antes, escolher o mês relia na hora e a visão geral não dizia que lia: o título mostrava o mês
  novo com os números do anterior até a resposta chegar (o mês frio leva minutos no servidor: outubro, 91,7 s em
  03/12; novembro, 156 s logo depois do reinício), e trocar de novo no meio deixava a resposta atrasada pintar por cima (título "dezembro", números de novembro).
  Agora `MES` = o mês dos números na tela, `LENDO_MES` = o que está sendo lido (a visão geral diz "Lendo <mês>…" no lugar
  dos cards e da lista), `LER_VEZ` descarta resposta e erro que chegam depois de outro pedido, voltar ao mês da tela no
  meio cancela a leitura, e a falha aparece no topo dizendo qual mês segue. Lista com todas as colunas e cabeçalhos ao
  centro; toda rolagem da tela é a do Nexus (`*{scrollbar-width:thin;scrollbar-color:var(--rolagem) transparent}`, os
  tons do `nexus.css` nos dois temas). Teste: `tests/test_analise_filtro_mes_03_12.py`.

**Entregas 2 e 3 (no código, 26/11/2026): o diagnóstico da usina.** Junta o que a plataforma já tem, sem gastar cota de
fonte nenhuma (SunOp, API PV) e sem Fracttal na hora (`_au_diagnostico` no `app.py`; as contas em `analise_usinas.py`, testadas em
`tests/test_analise_usina_diag.py`):
- `GET /api/analise/usina?usina=&mes=` (10 min de cópia por usina e mês; `?force=1` refaz): os números do topo do
  **Gerencial** (a mesma linha da visão inicial); o dia a dia do `/api/g/diario` (BD) com a disponibilidade da régua do
  COS; as **ocorrências do COS** da usina (o `diario[usina][dia]["os"]` do índice junto com a OS: tipo, origem, o rótulo do
  escopo NESTA usina, proteções) e a **perda de cada uma**: inversor = a mediana dos outros inversores no dia menos a dele
  (`_au_inv_dias` = `_inv_dias_por_base`, o BD_Thopen para a Thopen); queda = a razão potência ÷ POA da hora antes e da
  hora depois vezes a POA da janela (as curvas só dos dias de queda, em paralelo); sem curva = a geração do dia vezes a
  fatia da janela no sol de um dia típico ("estimativa"; sem POA nenhuma, o seno das 06 às 18 h);
  **os dias sem explicação** (o PR do dia + as perdas das ocorrências ÷ POA × potência abaixo de 85% da meta, Levi
  25/11/2026: "85% tá ok"); os **inversores** (o PR do `/api/g/inversores` no mês e no anterior, o dia a dia contra a
  mediana dos outros, a disponibilidade do índice, as OS das ocorrências, a observação); os **ofensores** com o que os
  cobre (inversor parado = a ocorrência do COS, e o inversor que zerou num dia SEM ocorrência entra descoberto; a queda
  da usina ou da cabine = a ocorrência do COS, ver "A queda nos Ofensores" abaixo; tracker
  parado = as paradas do pacote da Falhas do mês contra os chamados do `/api/g/tickets-trackers`; string sem corrente =
  os episódios da Falhas contra as `strings_os` do mês e do anterior; **vegetação** acima de 3 na última ronda contra a
  situação da supressão, Levi 26/11/2026: "incluir a vegetação também [...] a última ronda feita"); e as observações (a
  meta que mudou, a cascata que estourou, a última ronda, os dias sem explicação).
- **A queda nos Ofensores, pelo COS (15/12/2026).** Levi: "Em análise de usinas, está puxando as ocorrências do COS? Na
  parte de ofensores" → "Sim, baseado no COS". Até aqui só a ocorrência de INVERSOR virava ofensor: em dezembro a Inhapi
  tinha 18 desligamentos de QGBT (15 na Cabine 2), a Canarana 1 12 desligamentos de usina e a Marialva dezenas de
  religamentos, e nenhuma tinha cartão de queda (a queda só aparecia na lista de ocorrências e no PR expurgado).
  - **O cartão "Queda da usina ou da cabine"** (`analise_usinas._ofensor_queda`): um grupo por escopo (a usina inteira,
    cada cabine) com as vezes (uma por ocorrência, não por dia), os dias, as horas fora (os trechos do dia sem contar a
    mesma hora duas vezes), a perda (a da lista de ocorrências, com o teto), o tipo que o COS deu e as proteções. Entra
    na ordem dos outros, pela energia. Próximo passo: a ocorrência aberta no COS pede o religamento; o escopo que caiu
    mais de uma vez pede a causa (repetição = mais de uma vez; não há régua de quantidade); a OS sem ocorrência pede a
    conferência no COS.
  - **De onde vem o COS em cada cliente.** Na Thopen a ocorrência da régua JÁ é a da Ronda COS (`fonte` "cos"). Nos
    outros a régua é a OS do Fracttal, e o índice da Disponibilidade traz em cada OS a ocorrência do COS ligada (`cos`,
    `_disp_ligar_cos`, 10/12/2026; em dezembro, 201 de 205 quedas tinham, uma para uma). `ocorrencias_usina` leva
    `fonte` e `cos` (tipo, aberta, início e fim; o registro não vai para a página). `cos` None = índice de antes do
    campo: o cartão diz "na régua da Disponibilidade" e nada afirma sobre o COS; `cos` [] = OS sem ocorrência, dita.
  - **Só conta o que o COS registrou** (`janelas_no_cos`): da OS do Fracttal com ocorrência ligada vale o pedaço do dia
    dentro do intervalo da ocorrência; o dia em que a OS segue aberta com a ocorrência já normalizada fica fora (vezes,
    horas e perda) e a OS vai em "Fora da conta". Caso: a OS 20683 da Marialva, aberta no Fracttal de 26/11 a 07/12, com
    a ocorrência do COS de 26/11 20:00 a 27/11 07:28; a Colider 1 tinha 35 linhas assim. Fora da Thopen a régua somava
    803 h de queda em dezembro e o COS, 295 h. Com a regra, a Marialva foi de 131 h e 6,3 MWh para 23 h e 1,6 MWh.
    Aberta é a que o COS diz aberta (`aberta_no_cos`), não a OS esquecida.
    ⚠ **A Disponibilidade e o PR expurgado NÃO mudaram**: fora da Thopen seguem contando a janela da OS do Fracttal
    (a Marialva com 37,5% e a Colider 1 com 52,7% em dezembro). O cartão e esses dois números podem discordar até o
    Levi decidir levar o intervalo do COS para a régua.
  - **O rótulo do cartão do inversor**: "Ocorrência do COS" só para a OS que tem ocorrência; a outra sai "OS do
    Fracttal sem ocorrência no COS" (em dezembro, 5 usinas). A ocorrência do COS sem OS traz um nº negativo no índice
    (`_folio_cos`) e sai "sem OS" nos dois cartões, nunca "OS -1092232413" (a lista de ocorrências da tela ainda mostra
    o número cru).
  - Prova: `tests/test_analise_ofensor_queda_cos_15_12.py`; com o dado real, o índice de dezembro lido de
    `/api/gerencial/disponibilidade?mes=` passado por `ocorrencias_usina` e `ofensores` (15/12: 103 usinas com queda, 103
    cartões, 4 com ocorrência aberta, 67 com repetição).
- A **vegetação** sai do livro que o Nexus publica de hora em hora, `nexus_zeladoria · zeladoria_semana` (a semana mais
  recente da usina: nível de vegetação e sujidade da última ronda, a OS dela, a situação e o prazo da supressão, a última
  supressão e limpeza), lido em fundo (`_cob.Decisoes`, 10 min, cópia em `cache/analise_zeladoria.json`). O livro é por
  `usina_id` do Nexus, que é o SITE ("Santarem 1 e 2" = 122): `_au_uid` casa pelo Registro mestre e pelo de-para (qualquer
  sistema); casou com mais de um id, fica sem a ronda (nunca chutar).
- `GET /api/analise/usina/energia?usina=&mes=[&meses=1]`: a cascata do mês (e a de cada mês do ano, em paralelo) À PARTE,
  porque a do mês corrente leva uns 24 s na 1ª vez (medido no servidor em 26/11; os meses fechados, 0,3 s). Cada mês
  leva `pr_anom` (o PR da cascata pelas réguas do PR anômalo do topo, `analise_usinas.pr_anomalia`, em %; None = PR que
  vale): é por ele que a tela escolhe a referência (ver "Pelo PR, não pelo P50", abaixo).
- **A cascata não conta os dias que o BD ainda não fechou** (`_cascata_usina`, 17/12/2026): o BD_Performance traz o mês
  inteiro, com 0 nos dias por vir. A Iramaia II, no dia 17, contava 31 dias com 15 fechados: P50 de 558 MWh (18 × 31)
  contra a geração de 15 dias, um "sol abaixo" de 268,9 que era quase todo dia por vir, e a perda de equipamento diluída
  nos 31 dias (8,7 MWh; nos 15 dias, 18,0). Saem os dias do FIM do mês sem geração e sem POA (a regra do dia a dia); o
  dia do meio com a usina parada e a POA medida fica (é perda). Vale também para a cascata do Gerencial (`/api/cascata`).
  Teste: `test_a_cascata_nao_conta_os_dias_que_o_bd_ainda_nao_fechou`.
- **Fracttal ou trackers sem resposta = "sem leitura", nunca 0 guardado** (18/12/2026): a cascata já marcava
  `fracttal_ok`/`trk_ok` False com o degrau em 0, mas `_au_cascata` jogava o aviso fora e a energia guardava o 0 por 10
  min. Logo depois do reinício das 08:23 a Iramaia II veio com o equipamento 0 (o mês sozinho, minutos depois, 17,9). Agora
  os quatro campos vão à tela (selo vermelho "Equipamento sem leitura" / "Trackers sem leitura", "sem leitura" nos cartões
  e na tabela do mês a mês) e a resposta com algum mês sem leitura não entra no `_AU_ENERGIA`. Testes:
  `test_a_energia_diz_o_fracttal_fora_e_nao_guarda_o_mes_sem_leitura` e
  `test_a_cascata_diz_sem_leitura_quando_o_fracttal_ou_os_trackers_nao_responderam`.
- **Para onde foi a energia: só barras em cima, as informações embaixo, os avisos em selo (17/12/2026).** Levi, olhando a
  Alto Paraná 1: "essa cascata tá muito confusa [...] eu quero que tenha o esperado. Esperado, real, expurgo. Aí pode ter
  essa operação e não explicado, ele separado [...] Mês a mês também". A escada de sete colunas (P50, sol abaixo, queda
  de rede, equipamento, trackers, não explicado, gerado) saiu. A 1ª versão juntou os expurgos numa barra só e pôs a
  operação ao lado; ele, vendo a bancada: "sobre o expurgo, deixa como estava, um do lado do outro [...] seria
  interessante ver o esperado, real, os expurgos e como fica no final [...] você está tentando juntar os expurgos, não
  precisa. E aí, esse à parte aqui, bota para baixo, para ficar [...] um visual só de barras, aí embaixo as informações.
  E tem muito texto [...] coloca um card lá em cima". Ficou (`ponte`):
  - **Em cima, só barras**: `barrasConta`, as colunas em escada: **Esperado** (pelo PR; ver abaixo), a **Queda de rede**
    (o expurgo; zero não aparece), o **Esperado final** (o que sobra sem o expurgo), os degraus da operação
    (**Equipamento** parado, **Trackers** parados e o **Não explicado** positivo; cada um só quando passa de 0,05) e o
    **Real**, com a reta tracejada do esperado final atravessando a operação até o real e, embaixo dele, "110% do
    esperado final" (cor só em alerta ou crítico). Até 7 colunas: elas estreitam e o gráfico fica da mesma altura.
    Ao lado, a barra "Se não tivesse cada problema".
  - **Pelo PR, não pelo P50 (17/12/2026).** Levi, na Iramaia II: "Teve uma perda aqui de equipamento parado, mas não está
    na cascata. E outra, essa cascata aqui, é interessante que ela seja por PR, tá? Não por P50 [...] E aí, quando o PR
    estiver anômalo, aí vai ser P50". O **esperado é o PR meta × o sol que veio × a potência** (o `possivel` da cascata),
    então o sol abaixo do previsto deixou de ser coluna e expurgo (ele já está no esperado; o expurgo é só a queda de
    rede), e a operação, que ficava só no cartão, desce em degraus até o real. **No mês de PR anômalo** (`pr_anom`) **ou
    sem a POA** (o possível zero), o esperado é o **P50 do BD, sem o sol** (a irradiação medida não vale para o
    esperado), e o não explicado se refaz contra ele: P50 − rede − operação − real. Quem decide é `contaEnergia` (`pr`,
    `esp`, `ref`); o selo amarelo "Pelo P50 · PR anômalo (causa)" diz quando (`.tag.al`), e o "PR da cascata" só aparece
    pelo PR. No mês pelo PR, o não explicado é o do servidor (possível − trackers − rede − equipamento − real).
    **As cores** (Levi, 17/12, vendo a bancada: "um esperado em um verde grid mais escuro, esperado final em verde grid de
    fato, e o real [...] em cinza, que nem tá ali embaixo no dia a dia"): Esperado `--c-esp` (verde Grid escuro, token
    novo), Esperado final `--verde`, Real `--c-ger-dia`; o mês a mês e a barra "Se não tivesse" seguem as mesmas.
  - **Embaixo, as informações**: `cartoesConta`, os três cartões (Expurgo, com o que as ocorrências do COS dão de queda;
    Operação = equipamento + trackers; Não explicado), **em blocos iguais com fundo e o texto no centro** (Levi: "eu
    quero que ele fique separado em bloquinhos [...] Centralizado, até para dividir a hierarquia visual, separar o que é
    sem fundo, o que é com fundo"): `.resumo.linha .it`, sem a borda de cor de cada um, na superfície `--sup3`
    (#242e49, um degrau acima do bloco: "um pouquinho mais claro, pelo menos uns 20% mais claro"). `--sup3` é a
    superfície do que é informação À PARTE dentro de um bloco: estes cartões, o resumo e as Observações dos Ofensores e
    os incluídos pela equipe.
  - **Os avisos em selo ao lado do título** (`selosConta`, o porquê no mouse), no lugar das frases: "Conta não fecha" (não
    explicado negativo), "Pelo P50 · PR anômalo (causa)" (o mês que não vai pelo PR) e "PR da cascata" (a régua dela;
    os números do topo da tela são os do Gerencial).
  - **A conta que não fecha se diz com os números, nunca "passou do P50"** (`sobraConta`, `fraseSobra`). A tela dizia
    "passou 80,9 do P50" e "a conta estourou"; Levi, na Alto Paraná 1 de dezembro: "como é que aqui está dizendo [...]
    que passou 80,9 do P50, sendo que no P50 está 231 e no real está 163? Não chegou a passar não [...] Tem que ser um
    pouquinho mais explicativo". O real não passou de nada: são as perdas ESTIMADAS (queda de rede, equipamento,
    trackers) que somam mais do que faltou para a referência (o esperado pelo PR; no PR anômalo, o P50). A frase, no
    cartão Não explicado, no mouse do selo e no colchete da barra "Se não tivesse" ("perdas a mais: X MWh · o gerado +
    as perdas passaria do esperado"): "faltaram 33,4 MWh para o esperado e as perdas estimadas somam 50,9: 17,5 a mais".
  - A conta (`contaEnergia`): esperado − expurgo (rede) − operação (equipamento + trackers) − não explicado = real. A
    cascata do Gerencial segue com o P50 e o sol abaixo; só a Análise vai pelo PR.
  - O **Mês a mês** (`mesAMes`): em cima, de cada mês, o esperado (pelo PR; o mês de PR anômalo pelo P50, com a borda
    amarela tracejada e "P50" na coluna "Pelo" da tabela), a queda de rede e o real, cada um na sua barra, com o
    esperado final num traço verde Grid em cima do real; o "× esp." é o real ÷ esse esperado; embaixo, com a escala dele, a operação e o não
    explicado (o negativo desce do zero, com a borda vermelha); a tabela ganhou os totais do Expurgo e da Operação. Antes era uma
    pilha só das perdas, sem o esperado nem o real.
  - **O PDF da usina ainda leva a escada antiga** (`wfPdf`): não foi pedido e ficou como estava.
- **A barra "Se não tivesse cada problema"** (`barraSeNao`, ao lado das colunas): o gerado na base e, em cima, o não explicado (positivo), trackers, equipamento e queda de rede, até a referência da conta (o esperado pelo PR, ou o P50 no PR anômalo; o sol abaixo saiu com a cascata pelo PR, 17/12/2026), cada degrau com o rótulo; o não explicado com a sombra vermelha a 60% de transparência, também na cascata (Levi, 26/11/2026: "uma barra do gerado e as barras em cima [...] do que poderia ter sido feito"). Não explicado negativo = a pilha (o gerado + as perdas estimadas) passa da referência: o colchete vermelho tracejado, com o rótulo "perdas a mais: X MWh" (17/12/2026: dizia "passou X do P50", e o Levi leu como se o real tivesse passado; ver `sobraConta`).
- **Velocidade (26/11/2026, Levi: "está demorando muito para calcular os expurgos").** A cascata é a do Gerencial
  (`_cascata_usina`) e faz coisas ao vivo dentro da página: o Fracttal da usina (10 min de cópia), o livro de paradas de
  tracker quando a cópia do web passa de 1 h e a lista de strings ainda abertas, que pode baixar a curva de string do
  dia da SunOp ou da API PV (as duas com cota). A MRO100 fria levou **95,7 s**. A Análise pede a cascata com
  `com_abertos=False` (a tela nunca usou a lista; o `/api/cascata` do Gerencial segue com ela). A cascata e o
  diagnóstico devolvem `tempos` (segundos de cada etapa): é por ele que se mede qual peça pesa, antes de mexer em outra.
  Medido no ar (c682c7f, 26/11 14:29, servidor recém-reiniciado): a lista de strings caiu a 0,0 s; o que sobra na 1ª
  usina de cada cliente depois de um reinício é a **série do BD carregando na memória do web** (`serie`: 26 s a Athon
  pelo BD_Performance, `_g_get`; 66 s a Thopen pelo BD_Thopen inteiro, `fonte_api`), uma vez por cliente e por reinício
  (a segunda usina do mesmo cliente: 0,0 s). Cada deploy no meio do dia esfria isso de novo.
- **O PR expurgado** (26/11/2026, Levi: "Tem a geração com expurgos, mas e o PR com expurgos"): o 6º número do topo e o
  tile do PDF. `analise_usinas.pr_expurgado` = PR do Gerencial × (geração que casa com a POA + energia das quedas da rede)
  ÷ essa geração, a mesma conta da nota do contrato no Nexus (`nexus/comando/expurgos.py`, `aplicar`). A queda é a
  ocorrência do COS que não é de inversor, com a perda de cada uma (`ocorr[].perda`, a da curva ou a estimativa com teto),
  **só dos dias que o PR conta** (com POA): na Colider 1 (POA em 4 dias, 9 OS de religamento abertas o mês todo) a queda
  do mês inteiro sobre a geração de 4 dias dava 105%.
  O sol abaixo não entra (o PR já tira o sol); a limitação imposta (o cadastro de Performance › Limitações do Nexus) ainda
  não (a plataforma lê esse cadastro desde 01/01/2027, só para a linha do limite nas curvas: ver "A linha do limite de
  potência"). `ger.pr_exp` = {pr, delta, mwh, quedas}.
- **Uma usina, uma aba** (`_g_registry`, 17/12/2026, Levi: "os dias são duplicados [...] na IRAMAIA 2, tem 2 dias 1 para
  dezembro"): duas abas do BD_Performance do servidor casavam com a Iramaia II (o casamento aceita o começo do nome), a
  usina entrava duas vezes na Apolo e o `_g_build` lia a mesma aba duas vezes: o `/api/g/diario` vinha com 62 pontos
  para 31 dias, e o dia a dia da Análise com cada dia em dobro. Fica a aba de nome exato do cadastro (empate: a última);
  a sobra vai ao log e ao `/api/admin/bases` (`abas_repetidas`), para tirar da planilha. O `_au_diagnostico` também não
  repete o dia. Prova: `tests/test_g_registry_aba_repetida_17_12.py`.
- **O nome do BD** (`_au_nome_bd`): o Gerencial escreve 'Piracicaba I' e 'Marajoara I' (o PG) e a aba do BD_Thopen é
  'Piracicaba 1' e 'Marajoara 1'; por aquele nome o dia a dia, o PR por inversor e a cascata vinham vazios ("sem série
  diária no período"). A rota da energia pega o cliente e o nome da linha do Gerencial (`_au_cliente`), como o diagnóstico;
  antes ia pelo Info Geral, que não casa 'Piracicaba I'.
- **O dia sem irradiação (POA) da Thopen** (15/12/2026, Levi: "Se está conseguindo calcular PR, disponibilidade, com
  certeza vai ter a geração"): o leitor do BD_Thopen (`_g_th_daily`, base do `/api/g/diario`) tira o dia com POA ≤ 0,3,
  porque o PR do dia precisa dela, e a Aparecida 3 (sensor congelado em leitura negativa desde 17/11) e as Aparecida do
  Taboado (POA vazia desde 31/10) abriam sem dia a dia, sem as ocorrências no dia, sem a curva e sem a geração por inversor,
  com a geração de todos os dias no BD. O diagnóstico completa os pontos com os dias do BD que geraram
  (`_au_th_registros` = `_daily_records` sem o corte; `analise_usinas.pontos_com_a_geracao`): o dia volta com a geração,
  sem POA e sem PR. Só a Thopen (o BD_Performance já traz o mês inteiro) e só no diagnóstico: o `/api/g/diario` ficou
  como era, porque a cascata, o Painel NOC e o `gerencial_publicar` contam o PR dele. `sem_poa` = os dias assim (a tela
  dá o recado no dia a dia e na tabela dos inversores); sem o PR do BD, `invs[].ger` sai da matriz do dia a dia
  (`ger_inversor_mes`). A cascata sem POA diz "o BD tem a geração do mês, mas não a irradiação (POA)" no lugar de "sem
  série diária no período" (`_au_cascata`). Prova: `tests/test_analise_usinas_rotas.py`
  (`-k "sem_poa or thopen or cascata_sem or pr_anomalo"`) e, em produção, `/api/analise/usina?usina=Aparecida 3&force=1`
  com `dias` cheio e `sem_poa` igual aos dias.
- **O PR que não vale: o traço, o número e a causa** (15/12/2026, Levi: "Pode marcar esse traço e avisar por que o PR
  está anômalo [...] Se é por causa da potência [...] ou se é o valor do IPOA, que está muito baixo ou muito alto [...]
  E isso tem que conversar com a parte inicial também. Mas não é aceitável não aparecer geração, esconder valores").
  `analise_usinas.pr_anomalia` com as réguas que ele escolheu sobre o Gerencial de nov e dez (`PR_ANOM`, `POA_BAIXA`,
  `POA_ALTA` no topo): o PR abaixo de 0 ou acima de 130% não vale, e a causa é a POA negativa, a POA baixa (abaixo de 50%
  da prevista dos mesmos dias: as de nov e dez ficaram entre 0,3 e 14%) ou, com a POA acima disso, a potência do cadastro
  (os kWh por kWp por dia vão no texto); a POA acima de 1,5× a prevista (Caxambu 2,5× em dez, PR falso de 18,5%; a normal
  mais alta foi Tanabi, 1,34× em nov) também tira o PR. A visão (`visao`) e o diagnóstico trocam `pr` por None e levam
  `pr_calc` (o número) e `pr_anom` {causa, rotulo, curto, txt}: a tela mostra o traço com o rótulo e o texto inteiro no
  título, no resumo dos Ofensores e no bloco do PR; a geração, a POA e o resto ficam. A cor do card não sai do PR que não vale, o PR
  expurgado fica sem, e o PR do cliente (`agrega` e o `agg` da tela) não conta a usina, com "N fora (PR anômalo)" no
  cabeçalho. O Início da Performance põe a usina nos dados suspeitos com "PR anômalo: <causa>" (régua `anom`, 4ª barra)
  e fora do PR com expurgos do cliente. Prova: `tests/test_analise_pr_anomalo_15_12.py` (os casos reais) e, em produção,
  `/api/analise/usinas` com a Aparecida 3, as Aparecida do Taboado e a Caxambu de `pr` None e `pr_anom` preenchido.
- `GET /api/analise/curvas?usina=&dia=`: só no clique (o Comparar inversores e o dia sem explicação): a potência de cada
  inversor e a POA, e as strings (banco da Thopen e scadaGridco). **Só fonte sem cota** (`_AU_FONTES_CURVA`: o banco e
  o scadaGridco). **A Athon que já está no SCADA da Grid** (CPP100, SMP100, TIM200, MAB200 e, desde 07/12/2026, JCD100, `_athon_sg_cfg`, fonte
  `athonscada`) lê de lá (Levi, 26/11/2026: "fui nas da Athon e está dizendo que é uma fonte paga, sendo que é a própria
  [SCADA] da Grid"); a Athon que só está na SunOp (MRO100, TIM100, MAB100, MTS100, MTS200) diz que a SunOp tem cota
  e a tela não a gasta; a que só tem curva na API PV diz isso, e só isso (ver "A curva que só existe na API PV" abaixo).
  O scadaGridco não traz a POA: a tela diz. A queda pela curva só se
  calcula no banco (ela precisa da POA). A usina se acha pelo Tempo real da fonte e, sem ele, pelo catálogo do gêmeo
  (`fonte_ref` = o plant_id do banco).
- **A curva que só existe na API PV: um selo, e a API PV não é "fonte paga" (17/12/2026).** A tela escrevia "a curva desta
  usina só existe na API PV (fonte paga); a tela não a consulta" numa linha inteira, na faixa do dia e no Comparar
  inversores, e o Levi: "De onde que você tirou que a API-PV era uma fonte paga [...] Essa API não é para ter limite. Se
  tiver, me fale agora [...] tire essa observação feia aí, deixa só um disclaimer". De onde veio: a trava dos testes de
  10/10/2026 (`conftest.py`) pôs a SunOp e a PV Operation no mesmo saco de "fontes pagas", e a Análise herdou a palavra em
  25/11. **A API PV não é paga; ela tem COTA** de consultas históricas na conta: 800 por dia e 200 por hora (lida nos
  cabeçalhos `X-RateLimit-*` em 25/09/2026, `_pv_cota`; em 07/12 às 10:23 respondeu `cota_api`), a mesma que a coleta das
  22:30 e o fechamento usam. Por isso a tela segue sem pedir a curva dela (decisão em aberto com o Levi). O servidor diz
  ONDE a curva existe: `_au_curva_so(usina)` = a família da fonte em que a usina aparece no Tempo real ('API PV', 'SunOp',
  'SolarEdge'; a Athon fora do SCADA é da SunOp; sem achar, None e nada se afirma), em `curva_so` no diagnóstico e na
  rota das curvas, cujo motivo virou "a curva desta usina só existe na API PV". A tela põe **um selo ao lado do título do
  Dia a dia** ("Curva do dia: só na API PV"; sem o gêmeo, "Fora do gêmeo digital") e, sem a curva, o botão Comparar
  inversores não aparece (só mostraria o recado). Medido nesse dia: o gêmeo tem 25 usinas (18 do banco, 4 da SunOp, 3 da
  API PV) e, das 110 da Thopen, 93 estão fora dele; é por isso que "a curva do gêmeo não aparece" nelas.
- **O dia a dia num gráfico só, com a legenda em dois grupos que liga e desliga (17/12/2026).** Levi: "eu quero que as
  opções que aparecem no gráfico sejam clicáveis para ocultar o que eu desejo, como disponibilidade, queda, inversor
  parado [...] O que for parâmetro, aí eu quero que fique separado [...] Parâmetro de cor com as linhas misturados. Bora
  hierarquizar [...] O gráfico parece uma bagunça". A 1ª versão (no ar das 09:50 às 12h de 17/12) pôs cada parâmetro num
  quadro; ele, vendo: "no dia a dia, não deixa separado não [...] Como tava legal, que era aqui, barra, linha, linha [...]
  a linha do IPOA e a linha do PR. Tem que estar junto". O que separa é a LEGENDA (e as atenções em faixas), não o gráfico.
  - **Os parâmetros, juntos num gráfico** (`graficoDias`): Geração em barras (eixo MWh à esquerda; em cima, o que as
    ocorrências do COS tiraram), PR na linha branca cheia com o ponto na cor da meta (eixo % à direita, com a reta "meta
    de PR") e a irradiação na linha laranja TRACEJADA (eixo kWh/m² na ponta direita: "Deixa o PR como tá [...] Mesma cor,
    mas linha tracejada"). Sem P50 do dia nem POA prevista no gráfico.
  - **As atenções, em faixas embaixo, uma marca por dia**: Disponibilidade (verde 98% ou mais, amarelo, vermelho abaixo de
    95%, cinza sem dado), Queda, Inversor parado, Dia sem explicação. A faixa sem marca nenhuma no mês NÃO aparece, e o
    item dela na legenda fica apagado com "0" (não é botão).
  - **A legenda são dois grupos de botões**, Parâmetros e Atenções (`SER`, sete chaves; `data-ser`): cada um liga e desliga
    o quadro ou a faixa dele (a queda e o inversor parado levam junto o pedaço em cima da barra); a atenção mostra quantos
    dias marca.
  - **As cores que ele pediu vendo a bancada**: a geração num azul acinzentado (`--c-ger-dia`, só no dia a dia: "bota uma
    cor mais neutra [...] O azul dá contraste com o laranja, que o laranja tem a mesma cor do Ipoa"); a queda SÓ COM A
    BORDA laranja, na faixa e em cima da barra ("um quadrado laranja sem preenchimento [...] Que nem tá feito quando o
    dia tá sem explicação"); o inversor parado amarelo cheio. Ele ficou de mandar uma paleta: quando vier, troca aqui.
  - **O dia abre no clique e fecha no clique de novo; nenhum vem aberto** ("essa ocorrências do COS no dia, só deve
    aparecer quando a pessoa clicar no dia. Porque fica aparecendo vazio sem necessidade nenhuma [...] clicar no dia de
    novo, aí desmarca"). Antes a tela já abria o último dia sem explicação. Na faixa do dia (`faixaDia`), o que a usina não
    tem não vira bloco vazio: sem ocorrência no dia, sem a tabela (o cartão diz "Ocorrências: nenhuma"); sem curva e sem
    gêmeo, só os números. No dia sem explicação: a curva da usina e dos inversores quando a tela tem a curva; sem ela, a do
    gêmeo (antes ficava só o recado da curva).
  - Prova: `tests/test_analise_dia_a_dia_17_12.py` (roda as funções da tela no node com os números da Alto Paraná 1 de
    dezembro, e as rotas) e a bancada do scratchpad (`bancada_dia.py`: a página deste código com as rotas da produção, só
    leitura).
- **Simular PR, no Dia a dia (17/12/2026).** Levi: "Eu quero esse simular PR, esse botão no dia a dia [...] eu quero
  simular com GHI, aí vai mudar o PR. Eu quero simular com satélite SARA 3 [...] com INPE, aí vai mudar o gráfico. E aí
  ela pode até, talvez, ver em versão de tabela. O PR com o IPOA, né, o PR original, e os outros PRs. E também [...]
  tabela de valores [...] a diferença, tudo mais, a média". Serve para ver quanto do PR ruim (ou bom demais) é da
  estação: troca a irradiação do PR de cada dia por outra base e refaz a linha. **Não muda o PR oficial, os dias sem
  explicação nem a conta de energia**: é só para olhar.
  - **De onde vem o dado**: a tela lê, com a sessão do Nexus de quem está olhando (mesma origem, `app.gridco.com.br`), a
    consulta de satélite DO NEXUS, `GET /t/performance/etm/satelite/consulta.json?usina_id=&ini=&fim=` (o dono; devolve
    por dia `etm_ghi` = GHI da estação, `sarah` = SARAH-3, `inpe` = INPE, `goes` = GOES-19 e `lsa` = LSA SAF, em
    kWh/m²). **GOES-19 e LSA SAF desde 17/12/2026** (Levi: "na parte do dia a dia ali, não tá aparecendo a opção do
    GOES nem do LSA, não. Tem que aparecer"): os dois vêm do Open-Meteo, como o SARAH-3, e entram na lista e nas
    tabelas como as outras bases; a ordem é a de `BASES` (`SIM_KS`). O `usina_id` vem do diagnóstico
    (`nexus_id` = `_au_uid(usina)`, o mesmo id da vegetação; None quando a usina casa com mais de uma). A plataforma NÃO
    calcula satélite nem conhece coordenada (ela mora só no Nexus e nunca vai à página). Período: do 1º dia do mês até
    ontem (o Nexus recusa hoje e antes de 01/10/2026).
  - **A conta** (`prDe`, `potDia`): PR simulado = geração ÷ (irradiação da base × potência do dia). A potência do dia sai
    do próprio PR oficial (ger ÷ (pr × poa)), para levar a mesma potência que o BD usou; sem PR oficial no dia, a potência
    da usina (`U.pot`). Base abaixo de 0,3 kWh/m² (`SIM_PISO`) não dá PR; PR fora de 0 a 150% não se desenha. Sem a base
    no dia, o dia fica sem PR simulado (não se inventa). O PR do período é a soma dos dias que têm a base, e a diferença
    para o IPOA é sempre NOS MESMOS DIAS (`simResumo`).
  - **Na tela** (ajustado com ele na bancada: "não precisa da etiqueta ali em cima de PR simulado. Isso aí é óbvio [...]
    fica ocupando espaço [...] ao passar o mouse em cima de simular PR aparecesse IPOA, GHI, SARA 3, INPE e mais o que
    tiver para aparecer em lista [...] e esse Ver como aqui pode ficar embaixo das etiquetas e do botão"): o botão
    **Simular PR** ao lado dos selos (`botaoSim`); ligado, ele diz a base e o PR do período ("Simular PR · SARAH-3
    79,2%") e, com o mouse ou o foco em cima, abre a LISTA das bases (`.sim-l`: cada uma com o PR do período e os dias
    com dado; a sem dado no mês apagada; no pé, "pelo IPOA nos mesmos N dias" e a diferença em p.p.). Clicar no botão
    liga e desliga; clicar num item troca a base. O **ver como** (Gráfico, Tabela de PR, Tabela de valores: `vistaSim`)
    fica no fim da linha da legenda, no lugar do lembrete do clique: nenhuma linha a mais. SEM etiqueta de "PR
    simulado": quem diz é o botão e o item da legenda ("PR simulado · SARAH-3"). O que não deixou simular (sem sessão do
    Nexus, usina sem coordenada, mês fora do histórico, usina que não liga ao cadastro) é uma linha curta (`.sim-a`).
    Base nova = uma linha em `BASES`, um campo em `lerSim` e o item na lista de `botaoSim` e nas colunas de `tabelaSim`.
  - **As tabelas** (`tabelaSim`): a de PR (o dia, a geração, o PR oficial e o de cada base; no pé, o período, a média dos
    dias, a diferença para o IPOA nos mesmos dias e os dias com dado) e a de valores (a irradiação de cada base em
    kWh/m² e cada base × IPOA em %; a "média do dia" das colunas × fica vazia de propósito: um dia ruim da estação, +352%,
    levava a média a +43% com a soma em +10%).
  - Números da Alto Paraná 1 em dezembro (14 dias, 17/12): IPOA 87,5% (igual ao KPI); GHI da estação 94,2% (10 dias,
    +7,9 p.p. nos mesmos dias); SARAH-3 79,2% (−8,3 p.p.); INPE 85,8% (13 dias, −1,2 p.p.).
  - **Fora do Nexus** (a plataforma aberta direto, sem a sessão de lá) a consulta devolve a página de entrada e a tela
    diz "abra a Análise pelo Nexus". O contrato é do Nexus: mudou o nome de um campo lá, muda `lerSim` aqui.
- O dia a dia não inventa: POA zerada é falta de dado (a linha para, não despenca a zero; Levi, 26/11/2026), o PR de
  sensor ruim (fora de 0 a 150%) some, e os dias do fim do mês que o BD ainda não fechou (geração 0, sem POA) saem.
- `GET /api/analise/gemeo?usina=&dia=`: a curva do gêmeo (medido × o que o sol pedia) e as sugestões do dia, pelo serviço
  do gêmeo com a senha do servidor (o `/gemeo/` direto não está na lista do gestor; esta rota está, sob `/api/analise`).
  Desde 30/11/2026 leva também `paradas` (as janelas de inversor parado do gêmeo: quantos de quantos e quais, a faixa
  vermelha no alto da curva) e `sensor` (`analise_usinas.sensor_do_dia`: a ação `sensor_em_falha`, o sensor congelado ou
  o rendimento impossível, numa frase; vazio = sensor bom), e a ação `sensor_em_falha` sai das sugestões e vira essa linha.
- **O gêmeo DENTRO da Análise (30/11/2026)**, Levi: "o gêmeo digital, seria uma extensão da análise das usinas, e
  deixaria de ficar ter uma tela só para ele" e "enxugar [...] uma coisa mais direta e minimalista" (desenho aprovado na
  Santarém 2, `docs/mockups/analise-da-usina/analise-das-usinas-gemeo.html`, local, com dado de cliente):
  - `GET /api/analise/usina/gemeo?usina=&mes=`: o gêmeo no MÊS da Análise, a soma dos dias dele no mês
    (`analise_usinas.gemeo_do_mes`: esperado, medido, parado, trackers, strings, clipping, sem causa e, por inversor,
    parado/strings/trackers/sem causa, em MWh). Não usa o `periodo=mes` do gêmeo (janela de 30 dias que não bate com o
    mês): pede cada dia (`periodo=dia`, 4 de cada vez) por `_au_gemeo_dia`, com cópia (passado 6 h, hoje 10 min), a MESMA
    que a faixa do dia usa. O serviço do gêmeo não mudou (no servidor ele só reinicia à mão: `gemeo/deploy/linux`);
  - na tela: a linha "Pelo gêmeo digital" embaixo da cascata (`lenteGemeo`: o que faltou do que o sol pedia, por causa,
    com os dias que o gêmeo tem no mês), a coluna "Perda pelo gêmeo" na tabela dos inversores (parado + strings +
    trackers; o sem causa fica na linha de cima) e, na faixa do dia, o inversor parado na curva e o sensor quando falha.
    Usina sem gêmeo: nada aparece (nem a coluna), sem bloco vazio;
  - a tela do gêmeo saiu dos MENUS (o botão "Gêmeo digital" do Raio-X do NOC, o link da Entrada e o item do
    Monitoramento; no Nexus, a tela fica `dentro_de` a Análise). As APIs `/gemeo/api/*` e o proxy ficam: o NOC e o
    Diagnóstico v2 ainda as leem, e o endereço `/gemeo/` segue abrindo para quem tem o link;
  - **o aviso da temperatura** (30/11/2026, Levi: "começa com Irecê 2 e CPP100, com o aviso"): a rota do mês leva
    `sem_temperatura` quando o catálogo do gêmeo diz `tem_temperatura: false` (a estação não mandou temperatura do módulo
    nem do ar em 7 dias: o esperado usa 25 °C e sai alto ao meio-dia); a "Pelo gêmeo digital" ganha uma linha apagada
    ("Sem temperatura do módulo nesta usina: o que o sol pedia pode sair até uns 10% alto ao meio-dia."). Gêmeo sem a
    chave (antigo): nada se afirma. A Irecê 2 (SCADA da Grid, seção "O gêmeo digital pelo SCADA da Grid") é o 1º caso;
  - prova: `tests/test_analise_gemeo_30_11.py` (a soma, o sensor, as duas rotas com o gêmeo dublado, a tela, o aviso da
    temperatura e o `node --check` dos scripts dela).
- `POST /api/analise/observacao {usina, inversor, texto}`: a observação do inversor, para a equipe (`analise_obs` no
  estado; texto vazio apaga; log em `logs/analise_usinas.log`); o gestor só lê.
- **O resumo abre os Ofensores; o parecer do topo saiu (17/12/2026).** Levi: "Nesse abaixo do esperado lá em cima, está
  dizendo por onde começar, né? Eu acho que os ofensores já dizem muito sobre isso. Talvez tire esse abaixo do esperado e
  coloca um breve resumo ali na parte de ofensores, com um certo contraste do abaixo do esperado. Pode ser essa borda
  vermelha aí, explicando, o principal ofensor foi tal". O bloco `parecer` (em cima dos números: "Gerou X% do P50 com PR
  de Y%... Comece por...") saiu; `resumoOf` abre o bloco Ofensores, à vista também com ele recolhido: o selo (Abaixo do
  esperado / No esperado / Sem dado) e a borda na cor do pior dos três (geração × P50, PR × meta, disponibilidade), SÓ o
  que está abaixo ("Geração em 66% do P50 e disponibilidade de 86,9%"), "O principal ofensor foi X: ... Depois, Y" e o
  que as ocorrências do COS tiraram (calado quando o principal ofensor já diz o mesmo número). O PR anômalo segue dito
  ali. A ordem da tela: cabeçalho, números, Ofensores, energia, dia a dia.
  - **Incluídos pela equipe só aparece com item** ("não tem que ficar 'nenhum neste mês'. Só não deixa aparecendo"):
    sem nenhum no mês, fica só o botão **+ Incluir ofensor** (`.of-novo`), e só para quem grava (`gcEu.grava`: o gestor
    e a chave de leitura não veem nada). Era um link pequeno na ponta da linha ("Eu não estou vendo esse botão de
    incluir ofensor"); virou botão. Com item (ou incluindo), o bloco `.of-eq` com o título e o botão.
  - **As Observações e os incluídos pela equipe têm fundo próprio** (`--sup3`, o dos cartões da conta de energia: "uma
    cor diferente para mostrar que a gente está separando a informação").
  - Prova: `tests/test_analise_dia_a_dia_17_12.py::test_o_resumo_abre_os_ofensores_e_o_bloco_da_equipe_so_aparece_com_item`.
- **16/12/2026 (Levi com a Gabriela, detalhe em `docs/analise-das-usinas.md`, "O que a Performance pediu")**: a observação
  voltou a gravar (a tela chamava o `gcEu.grava`, que é sim/não, como função; e o redesenho apagava o texto: agora todo
  campo tem `data-rasc`); ofensores incluídos pela equipe (`POST /api/analise/ofensor`, estado `analise_ofensores`, fora
  da conta, no mês em que entraram); os comentários da Sala dentro da usina (`GET /api/analise/comentarios`); os filtros
  Supervisor de campo e Gestor de contrato (o `uid` na visão inicial e os nomes pela rota do Nexus
  `/t/performance/analise-das-usinas/responsaveis`). Prova: `tests/test_analise_equipe_16_12.py`.
- O PDF da usina é o molde do Criador de relatório (capa com o selo, ofensores, recurso solar, inversores em barras na
  horizontal, contabilidade de energia, ocorrências e o que tiraram, o dia a dia, o mês a mês se aberto, metodologia).
- **Como provar sem o servidor:** a bancada do scratchpad (`bancada_analise.py`) sobe ESTE código com as fontes que só o
  servidor tem lidas da produção (só leitura) e a trava das fontes pagas do conftest.

## Análise de inversores (`/painel/analise-de-inversores`, `analise_inversores.py`, 16/12/2026)

O painel de desvio de inversores da Gabriela (Performance), logo abaixo da Análise das usinas no Nexus; o Levi olha antes de
levar partes para a Análise. **Regras, fontes e o que mudou do painel dela: `docs/analise-de-inversores.md`.** O livro de
cada carteira (`_ai_livro`) fica em memória por versão do `bd_api` (~15 MB cada; a outra carteira parada 20 min sai) e
em disco (`cache_analise_inversores_<carteira>.pkl`, relido em 0,1 s): a 1ª leitura do BD_Thopen levou 133 s no web em
pleno período solar (16/12/2026); o worker (`_ai_prepara_loop`) lê de noite, fora das 06–18 h, quando o BD muda (no mesmo laço, depois dela, a tabela do PR do mês: `_pr_mes_passada`). Strings e kWp por inversor = `ESPERADO_INV_DISP`/`POWER_INV_DISP` (Equipamentos + estrutura do Nexus); o ✎
é a observação do inversor da Análise. Rotas só leitura em `/api/analise/inversores/*` (o gestor lê). Prova:
`tests/test_analise_inversores_16_12.py` (o exemplo do guia, TIM100 2.8 em 02/11/2026: −6,8%).

## Início do Nexus para a Performance (`/api/inicio/performance`, `inicio_performance.py`, 12/12/2026)

Levi, 12/12/2026: "o início [do Nexus] vai ser baseado no setor da pessoa [...] vamos começar pela performance"; "ser um
geralzão [...] KPIs com gráficos, e aí a pessoa clica e vai se direcionando"; aprovado o esboço
(`docs/mockups/inicio-performance`, local): "pode implementar para o time de performance, inclusive os administradores".
A tela mora no Nexus (`nexus/performance/inicio.py`, seção "Início do setor Performance" do `nexus/performance/CLAUDE.md`);
aqui mora a conta, e sai num pedido só.

**Para que serve.** `GET /api/inicio/performance` devolve o resumo do mês corrente que o Início do Nexus desenha. Nada é
conta nova: cada parte é o número da tela dona, lido de onde ela lê.

| Parte | De onde vem | O que traz |
|---|---|---|
| `resultado` | `_gerencial_payload()` + `_au.visao` (a Análise das usinas) + o expurgo do diagnóstico | por cliente: PR com expurgos x meta, usinas abaixo, expurgo em MWh, geração x P50, os quadrados das usinas e as 3 de maior impacto (energia abaixo do P50) com o maior ofensor |
| `suspeitos` | as mesmas linhas | usinas com PR acima de 90%, ou com o PR acima de 110% ou abaixo de 65% da meta de PR; primeiro as que o COS não explica, e essas vão TODAS na lista (14/12/2026: o painel dizia 11 e a gaveta entregava 10); as que o COS explica completam até 10. Os rótulos das réguas vão prontos (`barras`, `regua_txt`) e cada linha leva o `rel` (PR sobre a meta, em %) |
| `trackers`, `strings` | `_au_falhas(mes)` (o pacote de Ocorrências do mês) | o que parou e não voltou, a série por dia, as usinas com mais; nos trackers, os sem chamado ligado nem OS de acompanhamento |
| `comunicacao` | `_entrada_tr_payload()` (o tempo real já montado) | usinas `sem_comm` de quantas, por cliente, com a última leitura |
| `chamados_trk` | `/api/sala/chamados-trk/todas` | abertos, os de mais de 30 dias e o mais antigo |

Cada parte traz `ok`; a que não veio traz `ok: false` e `motivo`, e as outras seguem (o Gerencial fora não derruba os
trackers). A resposta ainda leva `frescor` (a hora de cada fonte) e `expurgo` (`montando`, `feitas`, `de`, `erros`,
`pendentes`, `calculado_em`).

**O PR com expurgos sem montar 166 diagnósticos.** O diagnóstico da usina (`_au_diagnostico`, 1 a 4 s) só é preciso em
duas situações: a usina tem queda da rede no COS no mês (ocorrência que não é de inversor: é ela que vira expurgo) ou está
entre as 3 do cliente com mais energia abaixo do P50 (para o maior ofensor). Para as outras, o PR com expurgos é o próprio
PR, pela mesma `analise_usinas.pr_expurgado` com expurgo zero. As que precisam (cerca de 80 de 166 em 12/12) são
calculadas por trás, numa thread só (`inicio-performance`), uma de cada vez com 0,3 s de pausa, disparada pelo primeiro
pedido; a conta vale 3 h e fica em `inicio_performance_expurgos.json` (ignorado pelo git) para sobreviver ao reinício.
Guarda-se só a energia do expurgo (`mwh`, `quedas`, o ofensor): o PR com expurgos é sempre refeito sobre o PR e a geração
de agora. Enquanto a conta roda, a usina sai `pend` (fora da conta do cliente) e o Nexus diz "em cálculo"; a usina cujo
diagnóstico falhou segue `pend` e não é tentada de novo a cada leitura, só quando a conta inteira vence.

**Regras e os casos que as criaram.**
- **Uma normalização de nome só para o expurgo**: a chave é a do `inicio_performance.nrm` (sem espaço). O
  `analise_usinas.nrm` mantém o espaço e é a chave do diagnóstico guardado (`_AU_DIAG`); com as duas trocadas, toda usina
  de nome composto saía sem expurgo, calada (o teste da rota pegou em 12/12/2026, antes de subir).
- **Planta sem usina no Registro mestre fica fora da conta e é dita**: as linhas do pacote com `cliente` vazio (em 12/12,
  Caroá 1.1 e 1.2 com 503 strings em aberto e uma planta "Aparecida do Taboado") saem do total e vão em `fora`
  (`plantas`, `n`, `usinas`). Filtrar pela lista da Análise foi descartado: derrubaria usina de verdade por diferença de
  nome ("Santo Antonio do Platina" x "da Platina").
- **A cópia da resposta (60 s) cai por contador, não zerando a hora**: a conta de poucas usinas termina antes de o
  pedido que a disparou guardar a resposta, e a cópia velha ficava valendo 60 s (`_INI_PERF["volta"]`).
- **A conta por trás roda marcada como pedido do Nexus** (`_ln._marcado`): nada dentro dela abre a API PV.
- **O tempo real é o que já está montado**: pelo Nexus a plataforma não reconstrói o tempo real
  (`_entrada_tr_disparar` recusa o pedido do Nexus); de madrugada o número é o da última leitura.
- **Dado suspeito: "meta acima de 110% / abaixo de 65%" é o PR sobre a META DE PR** (`LIM_REL_ALTO`, `LIM_REL_BAIXO`
  no topo do `inicio_performance.py`), com o PR medido, sem expurgo. No esboço tinha saído como a geração sobre o P50; o
  Levi corrigiu em 12/12/2026: "Esse PR é calculado com geração e IPOA real. Se tiver alguma divergência pode ser falha
  nos dados". A usina sem PR ou sem meta de PR não é julgada por esta régua (a geração sobre o P50 não entra). A de PR
  anômalo (15/12/2026, `analise_usinas.pr_anomalia`) entra pela régua `anom`, com a causa no motivo ("PR anômalo: POA
  baixa (12% da prevista)"), `pr` vazio e `pr_calc` com o número, e fica fora do PR com expurgos do cliente.

**Quem alcança.** A chave de leitura do Nexus, pela rota exata em `leitura_nexus._GET_EXATO` (só GET, sem subcaminho e
sem parâmetro); a sessão da plataforma também.

**Como provar.** `python -m pytest tests/test_inicio_performance.py -q` (as contas com dados de mentira e a rota com o
Gerencial, a régua do COS, o pacote, os chamados, o tempo real e o diagnóstico dublados; termina com fonte paga: 0
chamadas). No servidor: `GET /api/inicio/performance` e conferir `resultado.clientes` contra a Análise das usinas, os
totais de trackers e strings contra Ocorrências e `expurgo.pendentes` chegando a 0 alguns minutos depois do primeiro
pedido.

## Sala de controle da Performance (`/painel/sala-de-controle`, `templates/sala_controle.html`, 16/11/2026)

**Para que serve.** Uma tela só para a Performance: o que está em falha agora, o que ninguém acompanha e o que apareceu
de novo, por FONTE do tempo real. O Levi pediu a partir do "Control room" de um portal de fora e validou o desenho em 17
rodadas num mockup com dado real (`docs/mockups/sala-de-controle/index.html`). **Tudo o que a tela tem de ser, as regras
que ele deu e o que falta estão em `docs/sala-de-controle.md`: leia antes de mexer.** A regra dele: tudo o que o Tempo
real faz hoje tem de estar aqui, transformado.

**Entrega 1 (no código): só leitura.** A tela não tem rota de dado própria nem grava nada. Lê:
- a lateral e os números: `/api/entrada/tempo-real` (o pendente = `strings_nao_rec`, `trk_parados - trk_com_os`, `etm_alarmes`);
  **a cor da bolinha diz o porquê ao passar o mouse (16/12/2026, Levi: "explicasse exatamente por que está naquela
  cor")**: a Entrada leva `cor_porque` em cada usina e planta (`sala_controle.cor_porque`, a régua do `_macro_status` com
  os números da linha: "Vermelho (crítico): 5 strings abaixo do esperado agora (com 5 ou mais fica vermelho; de 1 a 4,
  laranja)"; `MACRO_STR_CRITICO` é o mesmo número nos dois). A usina SEM PRODUÇÃO não tinha cor na tela e saía verde
  (Ibaté 2 com 12 de 12 inversores parados): agora é vermelha, entra no "Crítico agora" e ordena com as críticas. A da
  SunOp pausada é lilás e fica fora dele (27/12/2026: "A leitura que a pausa segura não diz como a usina está agora");
- "há quanto tempo", Insights, perda e "quando parou": `/api/painel/falhas?mes=` do mês corrente (`montar()` no template
  refaz no navegador a conta que o mockup fazia em Python; quem já vinha parado no 1º dia do mês sai "desde antes deste mês");
- a usina, SÓ ao abrir (`lerUsina`): as rotas da fonte dela, com as mesmas chaves do Monitoramento (`SKEY`, `VKEY`,
  `PLANT` e trackers), mais `/api/state` (acompanhamento e comentários) e `/api/os-performance`;
- a curva por string e a dos trackers, por dia, quando se pede (`lerCurva`, `lerTrk`);
- a estação (ETM), uma vez por volta de 5 min (`lerEtms`): da usina aberta, só a dela (`EPE` com `?pid=`, que traz a curva de 5
  min); na aba ETM da visão geral, a lista das fontes do recorte.
**Entrega 2 (16/11/2026): as ações gravam, pelas rotas do Tempo real.** Nenhuma rota de gravação nova.
- **Quem grava:** o `window.gcEu.grava` das outras telas (`PODE`). O perfil de gestor e a chave de leitura só leem: a
  tela ganha a classe `soleitura` (somem a caixa de marcar, a barra de OS e o campo de comentário) e o portão do
  servidor recusa o POST de qualquer jeito. É assim que vale o "só pessoas da performance podem trancar e destrancar".
- **Trancar/destrancar string:** o clique só PERGUNTA (Levi: "para não ter perigo de alguém clicar sem querer"), com o
  aviso de OS/ticket aberto que cita a string (`/api/strings/trava-aviso`, ajuda e não porteiro); o botão da pergunta
  grava em `/api/state/string-trancada` e a usina é relida calada. A trava recém-gravada vale na tela até a leitura
  concordar com ela (há fonte que responde do cache). Quem fez fica em `logs/strings_trancadas.log` (`_tranca_log`,
  vale para toda tela que chama a rota).
- **Acompanhamento:** digitável, por usina, em `/api/state/tracking` (a chave `VKEY:pid` do Tempo real). A lateral e os
  números mudam na hora (sem acompanhamento = fora - acompanhadas, a conta da Entrada), sem esperar os 5 min.
  O teto do campo é o que está fora (ou com mais de 2 h sem corrente no dia). **O acompanhamento que SOBROU numa usina
  sem string fora também abre (14/12/2026; Levi, com o print da AXIS: "eu não consigo editar as strings de
  acompanhamento quando não tem nenhuma string aberta, que eu queria trocar por 0 [...] Libera aí pra eu editar"):** as
  strings da PEII voltaram, o 2 digitado ficou e a célula não aceitava o clique (só abria com string fora). Agora abre
  (`acEd`: com string fora, com +2 h no dia OU com acompanhamento); sem nenhuma fora o teto é zero, então o que se grava
  é zero (a chave sai do estado). Usina sem string fora e sem acompanhamento segue sem campo. A plataforma NÃO zera
  sozinha o acompanhamento quando as strings voltam: é número de quem acompanha. Prova:
  `tests/test_sala_acomp_sobrando_14_12.py`.
- **Comentários:** `/api/state/comment/add` e `/del`; o autor é o da sessão (pela senha compartilhada, o nome digitado e
  guardado em `gcAnalistaNick`, como no Tempo real); só aparece o "apagar" de quem pode.
- **Criar OS:** marcar um ou vários inversores e "Criar OS". SÓ nesse clique a tela consulta o Fracttal
  (`/api/painel/falhas/os`), só dos marcados, e para na 1ª falha (em 16/11, 22 consultas seguidas bateram o teto de 200
  por minuto da empresa). O aviso: OS de recomposição do inversor nos últimos 60 dias (`JANELA`), com as strings que ela
  citava. Depois a tela abre POR CIMA a criação do OS Creator (`/os/performance/criar?janela=1`) com TODOS os marcados
  no mesmo link (`ativo` e `obs` repetidos, `obs_os`, `evento` = a 1ª parada entre eles, tirada dos episódios do mês):
  mais de um ativo já agrupa em UMA OS lá. A tela não cria OS sozinha: a sessão do Fracttal, o responsável e o plano
  são do OS Creator; a ponte do Nexus avisa (`{gc: "os-criada"}`) e o comentário automático é ele quem grava
  (`?comentario=`). O contrato do link está no Nexus (`perf_web.sugestao_do_link`, `tests/test_oscreator_perf_link_varios.py`).
- **Estação:** "Abrir OS da estação" usa o mesmo link do Tempo real (modo `etm`); "OSs da estação" lê `/api/etm/os/historico`.
Prova de 16/11 numa cópia local que lê do servidor e segura os POST: na Ipixuna 2 o Inversor 2.13 avisou a OS 18739,
concluída em 09/11 para as strings 6, 8, 12, 16 e 18, as mesmas que estavam fora de novo.

**Entrega 3 (16/11/2026): o que é novo.** Nada mais fica escondido. O que cada pedaço lê, e a regra de cada um:
- **Abaixo dos demais** (a aba Geração da visão geral, o 4º número e a aba da usina): a conta é do NEXUS (a Baixa
  performance da Coletas, `servico.furos_mural`: os BDs do banco e as paradas do COS). A tela lê
  `/t/performance/sala-de-controle/abaixo?mes=` pela mesma origem, com a sessão do Nexus, e não refaz nada. Aberta direto
  pela senha (sem o Nexus) não há essa sessão: a tela diz e o resto funciona. Relê de 30 em 30 min (a conta muda com a
  subida dos BDs, não a cada 5 min).
- **A idade real da string** (`/api/sala/idade`, `sala_controle.idade_real`): quem já vinha parado no dia 1 ganha a
  data em que parou de verdade, seguindo os pacotes de falhas publicados para trás (só continua quando a mesma string
  vai até o último dia do mês anterior). Sem data segura, "desde antes de <1º dia olhado>". Guardado enquanto os
  arquivos dos meses não mudam. Na prova de 16/11: strings paradas desde 04/09 (73 dias), sem OS.
- **O novo, por pessoa** (`/api/sala/visto`, `sala_controle.Vistos`, arquivo `sala_visto.json`): novo = parou depois da
  1ª vez que ESTA pessoa abriu a tela, segue parado e ela ainda não abriu. Abrir o inversor (ou a aba Trackers) grava o
  visto; o cartão mostra a todos quem já viu. A senha compartilhada é "uma pessoa só". **O sino "Novas" da própria Sala
  saiu em 17/12/2026** (Levi, com o print "Novas 982": "uma porrada, assim, mais de 1000, pode tirar essa porcaria aí,
  não usa isso não"): o elemento, o `sino()`, os cliques dele e o estilo. O novo por pessoa segue (a marca "nova" no
  inversor, o número na árvore e o sino do Nexus, `sala_novas`, que pergunta `/api/sala/novas`).
  O gestor também marca (é o que a pessoa olhou, não dado da Performance: `POSTS_DE_CONSULTA_GESTOR`).
- **Geração e PR**: `/api/<fonte>/inversores/historico/<id>` (tabela pronta em disco, feita de noite pelo worker: ver "O PR
  do mês por inversor"). Desde 27/12/2026 o PR de hoje sai da leitura que a ficha já tem (antes a tela pedia a tabela de PR da frota
  inteira, `/api/<fonte>/pr/<id>`): ver "A ficha da usina". **Potência**:
  `/api/relatorio/potencia-ativa` de hoje (as fontes com histórico por inversor). **Exportar Excel**: `/api/sala/exportar`
  (`sala_controle.planilha`: .xlsx de verdade, datas na 1ª coluna, um inversor por coluna, a irradiação noutra aba).
- **O que aconteceu com o inversor** (clicar nele na Geração): a disponibilidade do inversor e a da usina são as do
  cálculo OFICIAL (`/api/gerencial/disponibilidade`, o da tela Disponibilidade: a parada da usina derruba todos, a da
  cabine os dela); as paradas e os trechos de cada dia saem do mesmo pacote. A tela não faz conta à parte. As OS de
  string são as do pacote de falhas do mês (sem ir ao Fracttal).
- **Conferir fontes** (`/api/sala/conferir`): a leitura de AGORA da usina no SCADA da Grid ao lado da fonte da tela,
  inversor a inversor, ligados pela ORDEM (o de-para a confirmar; a usina do SCADA que junta duas, a "1 e 2", é fatiada
  pela quantidade de inversores de cada uma). Quem já é lido do SCADA (GreenYellow, Sal, Apolo) não tem segunda fonte.
  Hoje o SCADA é segunda fonte de poucas usinas (Aparecida do Taboado 1 e 2, Araputanga, Crateús, Ipixuna do Pará).
  1 chamada ao SCADA por clique, em série com o resto da plataforma, mais 2 a cada 10 min para a lista.
- **De-para**: o MESMO editor do Modo de-para (`/admin/de-para?editar=<fonte>|<id>&janela=1`) dentro da usina, para quem
  o `/api/eu` diz que abre a administração. A releitura de 5 min não recarrega o editor aberto.

**Os retornos do Levi depois de usar (16/11/2026, fim da tarde).**
- **As strings não esperam mais nada.** "Por que as usinas da Thopen em banco de dados demoram tanto para carregar as
  strings?" Medido no servidor: `/api/pg/plant/<id>` responde em 0,1 a 1,5 s; quem levava de 9 a 30 s era
  `/api/pg/trackers/<id>` da mesma usina, e a tela esperava por ele (e pela estação) antes de desenhar. A consulta no
  banco da Thopen NÃO é o gargalo (62 ms no banco, 0,8 s ida e volta, com o índice certo: `idx_raw_tracker_plant`); o
  tempo é da análise da curva do dia no processo web, que fica bem pior na largada depois de um deploy. Agora `lerUsina` desenha quando a usina chega e cada aba diz "lendo" até a parte dela.
- **A linha da fonte** (cartão até 10/12/2026) só abre e recolhe a lista, sem sair da usina aberta; a fonte recorta a tela só no clique do
  NOME dela (`.gn`; 16/11, noite: "Só aparece a visão da fonte caso eu clique no nome da fonte").
- **Trancar várias strings de uma vez:** o clique na string só ESCOLHE (`SELS`); a barra tem Trancar N / Destrancar N,
  com UMA confirmação (e o aviso de OS/ticket por inversor) e um POST por inversor.
- **Prontuário da usina:** o botão, à direita do título desde 27/12/2026, abre `/t/comando/usinas/abrir?nome=` do Nexus em outra aba (o Nexus acha pelo nome).
  Desde 27/12/2026 ele e o Criar OS ficam ao lado do título (`#acoesU`), não na barra das abas.
- **O que o SCADA da Grid tem tem de aparecer** ("Não pode ter informação na API que a gente não tem aqui no tempo
  real"). `/api/sala/scada/raiox` (o que cada usina do supervisório tem; a tabela "Raio-x do SCADA da Grid" na visão
  geral, aba Trackers) e `/api/sala/scada?usina=&fonte=&id=` (os trackers, a estação e, desde 27/12/2026, o medidor de
  AGORA, 1 chamada para os trackers e 1 para os outros dois, só do que a usina tem). A tela pede quando a fonte não trouxe a
  leitura de hoje dos trackers ou da estação (a 2C pela Owen: a Araputanga tem 59 trackers no SCADA e a Ipixuna do Pará, 122).
  É a leitura da hora, sem a curva do dia.
  A usina que já é do supervisório se acha pela chave dela (o nome de lá é outro: "Dermeval Lobao", "PE II").
- **No Tempo real (vale para todas as telas):** a usina de tracker do scadaGridco aparece só com o agora quando o
  `/historico` do supervisório falha (`_sg_trk_curvas_dia`, `sem_historico`: a Castelo do Piauí, 128 trackers, devolvia
  502 depois de 57 s e sumia da aba; a Rio do Peixe, igual), e a ETM da Axis junta as estações do supervisório
  (`_axis_etm_com_scada`: a PE II tem estação lá e a aba só lia a SunOp).
- **CUIDADO com o SCADA:** em 16/11, uma leitura do `/historico` dos 128 trackers da Castelo, feita à mão para medir,
  levou 57 s, devolveu 502, e as duas chamadas seguintes também deram 502 por alguns segundos. Não medir o histórico
  pesado à mão; as leituras leves (`/api/usinas`, `/api/mqtt`, `/api/trackers/<id>`) respondem em 0,1 a 0,2 s.

**O que estava pendente (16/11/2026, noite).**
- **Aviso tipo `fonte` (15/12/2026)**: a usina que a fonte deixou de listar também sai no `/api/sala/avisos`, um por
  fonte (`Avisos.da_fonte`). A regra e o caso estão em "Fontes do tempo real", no item "A usina que a fonte DEIXOU DE
  LISTAR não some mais".
- **O sino do TOPO do Nexus agora mostra os avisos do TEMPO REAL** (08/12/2026, Levi: "Ficou muita notificação [...] a
  minha ideia é mais ter ali o tempo real [...] conforme fosse vendo [...] só ia aparecendo as novas" e um pop-up no canto
  inferior direito, "tal tracker parou"; escolhas: só **tracker parou** e **string sem corrente**, a volta só no sino).
  O novo por usina abaixo acumulava tudo desde o 1º acesso à Sala até a pessoa abrir cada usina: em 08/12 eram 84 usinas e
  724 ocorrências para uma pessoa só. Agora: `GET /api/sala/avisos?desde=<seq>` (na ponte de leitura, `leitura_nexus._GET`)
  devolve os avisos do dia, cada um com `seq`. Quem gera é `_sala_avisos_atualizar` (no `app.py`, perto do `/api/sala/exportar`)
  com `sala_controle.Avisos`, gravados em `sala_avisos.json` (pasta de dados): a cada pacote novo das falhas do mês (o worker
  publica de 30 em 30 min; a marca é `[mes, mtime]`), `ocorrencias_de_hoje` pega o tracker parado e a string sem corrente que
  COMEÇARAM hoje (tracker crônico, sem comunicação ou que já vinha parado de ontem fica de fora; no dia 1 o "ontem" vem do
  pacote do mês anterior) e `atualizar` compara com o que já tinha: **um aviso por usina a cada publicação** ("parou", com
  quais trackers e quais strings de cada inversor). **Desde 19/12/2026** (seção "Ocorrências confiáveis") a comparação é
  contra a MEMÓRIA DO DIA: a chave que some da publicação não sai dela e não avisa de novo; "voltou" só do que foi
  avisado, com a volta provada, fechado em 2 publicações seguidas; "parou" de novo só depois de um "voltou" dito. A 1ª rodada (e a troca de dia) só semeia, sem aviso: subir não despeja o dia inteiro. Espera a Entrada do tempo real
  estar carregada (o nome das plantas da usina agrupada muda a chave: Barretos 2). Guarda 3 dias / 1.500 avisos; devolve
  até 200 por pedido. Volume medido na bancada (pacote real de 02 a 08/12): 48 a 103 "parou" por dia em 27 a 34 usinas,
  no máximo 7 a 11 por publicação, e 5 a 47 "voltou". Atraso: até 30 min do pacote, mais a confirmação da régua (tracker
  ~60 min). O "visto" de cada pessoa mora no Nexus (`performance/sala_avisos.py`). Prova:
  `tests/test_sala_avisos_tempo_real_08_12.py`. **Desde 22/12/2026** a régua que confere a leitura do momento roda ao lado
  (seção "Aviso sem precipitação"). Não filtra a string trancada (o pacote traz o nome do inversor, não o
  `inv_id`); o sino de DENTRO da Sala segue na regra antiga do mês.
- **O novo no sino do TOPO do Nexus (até 08/12/2026; a rota segue, o Nexus não lê mais):** `/api/sala/novas` (`sala_controle.novas_por_usina`, a MESMA regra do `montar` da
  tela, agrupada por usina). O Nexus pergunta pela ponte de leitura dizendo a pessoa (`?pessoa=<e-mail>`); a sessão comum
  só vê o dela. Quem nunca abriu a Sala não tem "desde" e não recebe nada (`Vistos.consulta` não cria a pessoa). No
  Nexus: `nexus/performance/sala_novas.py` (cópia de 2 min por pessoa, lida por trás) e `casca._perf_do_sino`.
- **O aviso abre NO QUE CITA** (22/11/2026, Levi, com o print do sino "Segredo · 120 strings em 8 inversores · 1
  tracker": "quando eu abrir uma notificação da sala de controle tem que abrir exatamente na usina e nos equipamentos
  citados, se não, não serve"). Antes o link era a Sala em geral. Agora `novas_por_usina` devolve também `inv` e `trk`
  (QUAIS, na ordem natural), o Nexus põe no link (`/painel/sala-de-controle?usina=&aba=&inv=&trk=`, pelo `?p=` da moldura)
  e a Sala lê ao abrir (`PEDIDO` → `irParaNovo`, aplicado uma vez depois da 1ª leitura): abre a usina, as strings de
  CADA inversor citado (o 1º com a curva), que pulsam até o clique (`FOCO`); aponta EXATAMENTE os trackers citados
  (`NOVT`), e a aba Trackers pulsa até o clique quando a usina abriu nas strings. Abrir pelo aviso marca o citado como
  visto (sai do sino). O sino de dentro da Sala usa a mesma entrada (antes abria só o 1º inversor). Link sem lista (a
  lista não coube nas 2048 letras da porta): a Sala aponta o novo da usina pela mesma regra. Usina que não está na
  leitura: aviso na tela. Prova: `test_a_notificacao_do_nexus_abre_na_usina_e_nos_equipamentos` e, com dado real em
  `tmp_sc\prova.py` (22/11), Santarém 1 (4 inversores + Tracker 17) e Aparecida 3 (3 trackers de 51 novos).
- **As plantas da usina agrupada, cada uma na sua linha, SÓ na Sala e no aviso** (22/11/2026, Levi: "é a Barretos 2,
  separa e sobe", e na escolha "Só na Sala e no aviso"). O cadastro junta plantas da API PV numa usina física (30 em
  22/11: Barretos 1 e 2, Indaiatuba 1 a 4, Segredo 1.1 a 1.5…) e a Sala lia só a planta que representa a soma (as
  strings e os trackers das outras nunca apareciam), e o aviso contava os trackers das duas Barretos juntos (81, TRK42
  nas duas). Agora: a Entrada manda `partes` em cada usina agrupada (`_entrada_partes`: nome por
  `sala_controle.plantas_da_usina`, números do rollup, acompanhamento e trackers parados do plant_id de cada uma; o
  ao vivo atualiza as strings e a situação); a Sala faz de cada planta uma usina (`umaU`, com o pid dela; a estação só
  na planta que representa a usina) e dá o nome da planta às linhas das falhas pelo plant_id; o `novas_por_usina`
  troca igual (`plantas_da_entrada`). O nome FÍSICO (`fisU`) segue nas consultas pelo nome: OS, Fracttal, prontuário,
  falhas por inversor, de-para, aviso de trava, comentário. A idade real e as OS do mês vêm da física (`fis`, `subDe`
  pelo inversor). O logger do COS casa pelo nome da planta e, sem ele, pelo da física (sem comparar a conta de
  inversores). Fora da Sala nada mudou: Tempo real, metas, disponibilidade, Fracttal e App seguem com a usina física.
  Efeito: o card da Thopen · API PV passa a contar plantas (128 linhas em vez de 67). Os vistos antigos da usina
  física não valem para a planta: o que já tinha sido visto pode voltar uma vez como novo. Prova:
  `test_a_entrada_manda_as_plantas_da_usina_agrupada`, `test_o_novo_separa_as_plantas_da_usina_agrupada`,
  `test_a_sala_separa_as_plantas_da_usina_agrupada` e a `tmp_sc\prova.py` com `prova_partes.py` (Barretos 2 com os
  trackers dela; Segredo 1.1 a 1.5).
  **Quem representa a usina muda com a hora (28/12/2026):** é a planta PIOR dela. O ao vivo procurava a linha de agora só
  pela planta da montagem de 30 min; quando a pior passava a ser outra, a usina ficava com a linha velha e entrava de novo
  na lista, como se tivesse aparecido agora, sem as partes. Foi a "Lyon" (a Sol Maior GD V de dia, a GD I à noite) e, no
  mesmo dia, Guatambu, Fazenda Limão, Junco e Ouro Branco. A linha de agora se acha também pelas plantas (`partes`), e o
  `plant_id` da linha segue o da montagem, a âncora do acompanhamento e dos comentários. Teste:
  `tests/test_status_sala_28_12.py`.
  **A fatia calada (23/11/2026, a Cipó-Guaçu: "não está aparecendo as strings"):** o retrato das fatias é tirado antes
  do `_guarda_telemetria_parada`; as plantas da usina calada saíam "ok" na Sala. Agora o guarda vale para cada fatia,
  pela leitura dela, e a aba Strings da planta sem comunicação avisa "Sem leitura nova da fonte"; a linha sem contagem de
  strings (`strings_ativas` nulo) não diz mais "Todas gerando". Naquele dia a tabela da Thopen · API PV estava parada
  desde as 11:09 (61 de 70 usinas em "Telemetria parada"), sem reinício: a Cipó-Guaçu era uma delas.
  **O inversor sem visão por string (10/12/2026, a Segredo 1.2 com "— / —" e "Todas gerando"):** o de-para estava
  certo; as 8 combiners da 1.2 (as strings da Segredo vêm delas) pararam de mandar à API PV em 16/11/2026 às 16:45, e o
  drill marca o inversor `sem_visao` (esperadas fora da conta), que a Sala não lia: caía em "Todas gerando". Agora o
  `invDoDrill` leva `sv`, a Situação diz "Sem corrente por string na fonte" e a aba Strings abre com o aviso amarelo
  (quantos inversores e quais; conferir a comunicação das caixas de junção com a fonte). A causa da 1.2 é de campo / PV
  Operation, não da plataforma.
- **A trava vale na hora, na tela e na leitura** (23/11/2026, Levi, na Nova Iguaçu 2.2: "na diferença tem tudo zerado.
  Porém, esse mais de 2 horas hoje tem 3 [...] parece que tem string fora e não tem" e "quando eu tranquei ainda
  continua aparecendo [...] já é para sumir do gráfico"). Três furos: (1) o detalhe da API PV do ciclo (`?tabela=1`)
  só via a trava na volta seguinte (o Inversor 2.1 com 13 travas no estado e nenhuma no detalhe das 15:35):
  `_pv_det_com_travas` reaplica as travas de agora na leitura (só a trava; a destrava espera a volta); (2) o "+2 h hoje"
  e a coluna Str. da lateral (`u.sf || u.sd`) vêm do pacote de falhas, que só tira a trava no ciclo seguinte: a tela
  guarda QUAIS strings contam (`sdS`) e `recontaSd` tira, a cada desenho, as que ela sabe trancadas (a leitura da usina
  e a `TRANCA` recém-gravada); (3) a curva desenhava a trancada em cinza: agora ela sai do gráfico.
- **"Todas as fontes" não é uma fonte** (24/11/2026, Levi: "um pouquinho mais alto, uns 20%, e ele fosse quadrado e preto,
  ou arredondado e preto [...] para mostrar que não é igual"; e "o nome dos clientes fosse todos em caps lock"). O cartão
  (`.lado .f.todas`) é preto nos dois temas, arredondado como os outros, e ~20% mais alto pelo respiro (medido na prévia:
  75 px contra 63 das fontes); ele leva a paleta do tema escuro nas variáveis dele, para ler sobre o preto no tema claro.
  O nome do cliente na lateral vem num `<span class="cli">` em maiúsculas por CSS (`NOME` não muda: busca e títulos
  seguem iguais); a fonte depois do " · " fica como está.
- **A pausa do histórico de trackers do supervisório:** depois de uma falha, o `/historico` daquela usina só é pedido de
  novo 30 min depois (`SG_TRK_HIST_PAUSA_S`); até lá vale o agora. O pedido pesado que não responde ocupa o SCADA por
  quase um minuto e as chamadas seguintes também falham: no pacote das 17:25 de 16/11 a Irecê 2, a Macaíba e a Cedro
  caíram junto com a Castelo.
- **Retornos de 16/11 (noite), depois de usar à noite:**
  - **Lateral:** o cartão da fonte numa altura menor ("para ficar em um formato que caiba mais coisas"; desde
    10/12/2026 a fonte é uma linha de 34 px da tabela, com os valores à direita); a **engrenagem** ao lado do título abre por cima a tela
    Fontes do tempo real da administração (`/admin/tempo-real?janela=1`: o que cada fonte tem, o que entra, o que fica de
    fora), só para quem o `/api/eu` diz que administra; fechar relê a lateral.
  - **Nomes e grupos das UFVs, SÓ na Sala** (a 1ª aba da engrenagem; Levi, perguntado: "Só sala!", "cada usina
    diferente!"): `/api/sala/arranjo` (`sala_controle.Arranjo`, arquivo `sala_arranjo.json` da máquina, fora do git como o
    `sala_visto.json`: num servidor refeito do zero, some). A chave é `<fonte da tela>|<id da usina na fonte>`. O nome é
    RÓTULO (`u.rot`, `rotN`): lateral, cabeçalho e tabelas mostram o nome novo, e a usina continua sendo a da fonte em
    tudo o que liga dado (`u.u` nos `data-*`, falhas, OS, comentários, de-para); a dica do mouse diz o nome da fonte. O
    grupo (`u.gr`) só JUNTA as usinas na lateral, dentro da fonte delas, com um cabeçalho; nada se soma. Lê todo mundo
    que abre a Sala; grava quem administra e grava (`_eu_abre_grava`, a conta do `/api/eu`): o gestor vê e não grava, e a
    ponte de leitura do Nexus não tem a rota. Não muda o Tempo real, o Monitoramento, o Painel NOC, a ronda nem o sino.
  - **Strings com mais de 2 h sem corrente hoje** (`u.sd`, `D.sdI` por inversor): "para quando não tiver sol mesmo assim
    conseguirmos ver". Sai do pacote de falhas (o `gerado_em` dele é o frescor: o que parou depois da última geração do
    pacote só entra na seguinte): o episódio que começou hoje conta pelas horas de sol dele (`h_sol >= 2`); o que já
    vinha, quando a linha de hoje do inversor tem `dur_h >= 2` com a string. Sem string fora agora, é o número da
    lateral e do alto ("+2 h"); com string fora, vai no texto de apoio.
    **Só a string que ficou ZERADA conta; a de corrente baixa, não (14/12/2026; Levi, com o print da Brodowski - Skid 2:
    "está mostrando uma referência de strings de 4 [...] e é só porque essas strings estão [com] corrente [baixa]. Eu não
    acho que seria caso de ficar falando não").** No Inversor 2.4, Ipv6 a Ipv9 liam 1,6 a 1,8 A ao lado de vizinhas com
    11 A e a coluna Str. dava "4" com a marca 2h: a régua das falhas dá como "sem corrente" também a string abaixo de 10%
    das vizinhas (o ruído da string morta, 24/09), e o episódio de hoje (07:00 → 09:10) entrava na conta. A régua já
    separava os minutos zerados dos só abaixo das vizinhas (`criterio`, em `falhas.avaliar_dia`); o pacote
    (`falhas_job`) leva isso à linha do dia no campo **`nulas`**: as strings da linha com 2 h ou mais a ZERO (<= 0,1 A, o
    corte do chip vermelho); na queda gravada (que já é esse corte) e no dia inferido vale a duração do dia da string. A
    Sala conta pela `nulaHoje(e, r, hoje)`: a regra de antes E a string em `nulas` (pacote sem o campo = regra de antes).
    A ocorrência, a perda, o `strings` da linha e o que vai ao banco (`falhas_publicar`, colunas fixas) não mudam.
    O que eram essas quatro: SOMBRA da manhã. Em 13/12 a régua deu Ipv6, Ipv8 e Ipv9 como `sombras` (07:00 → 10:20, rampa
    de saída de 80 a 90 min); em 14/12, no pacote das 10:02, a rampa ainda estava pela metade (16% das vizinhas às
    10:30) e a régua as tinha como paradas que "voltaram" às 09:10. O dia de hoje é sempre avaliado pela metade: a
    sombra em andamento parece parada até a rampa fechar. Das 134 strings do "+2 h hoje" desse pacote (16 usinas), só
    as 4 da Brodowski já tinham voltado. Consequência a saber: a string morta que lê ruído (0,2 a 0,3 A) deixa de contar
    no "2h", como já não contava no "fora agora" (o chip dela é laranja): os dois números passam a ter o mesmo corte.
    Prova: `tests/test_sala_strings_nulas_e_logger_contradito_14_12.py`; no ar, a linha de hoje do
    `/api/painel/falhas` traz `nulas` e a Brodowski sai da coluna Str. depois da primeira geração do pacote.
  - **Dentro da usina não há os números do alto** ("Ao clicar na UFV não precisa de KPI").
  - **Inversores em LISTA** (não mais cartões): potência, energia de hoje, **ativas / esperadas e a diferença** (os
    campos `strings_ativas`, `str_esp` e `diferenca` da leitura da usina, os do Tempo real), as com +2 h hoje e a
    situação; o `+` da linha abre as strings (ou "Abrir as strings de todos"). De noite a diferença aparece sem o
    vermelho (o inversor sem potência tem zero ativas).
  - **Servidor aquecendo:** logo depois de uma subida a Entrada responde `aquecendo` sem fonte nenhuma (medido: 2,5 min
    às 22:07 e 7 min às 22:31) e a Sala abria vazia até a volta de 5 min; agora avisa e tenta de novo a cada 15 s, sem
    trocar a tela cheia de quem já estava nela.
  - **A curva abre EMBAIXO do inversor** ("O gráfico abrisse em Drill [...] clicando no inversor. E aí dá para clicar em
    vários inversores de uma vez e carregar o gráfico"): o clique na linha abre ou fecha a curva dela (`GRAF`), e várias
    ficam abertas juntas, com as strings embaixo; o painel fixo do alto virou a barra do dia e do período solar, que
    valem para todas. O 1º inversor (o novo, ou o com string fora) já abre com a curva. Abrir vários da mesma usina não
    repete a leitura da usina inteira (`CURVAP`, um pedido no ar por endereço). O destaque do mouse fica no gráfico do
    inversor da string (`data-hlbox`).
  - **Curva das strings:** todas em cinza, a sem corrente em vermelho e a de corrente baixa em laranja (o estado é o da
    leitura de agora); o mouse na string (lista ou legenda) destaca a linha em azul, e no cartão do tracker, em branco
    (`data-hl` → `path[data-sn]`). Sem o percentual na legenda. **O dia inteiro por padrão**; "Período solar (06–18h)" é
    o botão.
  - **ETM:** a aba mostra os "Sinais da estação no mês" (a lista `etm` da Entrada, os de `etm_alarmes` em vermelho). O
    alarme da lateral vem da irradiação GRAVADA no mês, não da leitura de agora: a Gravatá II tinha 1 na lateral e "Sem
    análise de estação" na aba.
  - **A curva lenta, e o que se aprendeu com o Monitoramento do COS** ("a leitura das strings e inversores na API COS >
    MONITORAMENTO é super rápida, veja como é feito e se dá para aplicar"). O COS é rápido por três coisas: a Ronda COS
    GRAVA as entradas de cada inversor de 5 em 5 min (não pergunta ao portal na hora), o servidor guarda a resposta (60 s
    hoje, 1 h o dia que passou) e há um pedido só no ar por inversor e dia. Medido em 16/11, 22h: a curva do banco da
    Thopen levava 7 a 18 s e 600 KB (a usina inteira a cada clique, SEM cópia); por inversor, 2 s e 45 KB. A da API PV
    (Guatambu, 26 inversores), 13 s a frio e 0,3 s nos 5 min seguintes; o dia que passou, 9 s na primeira vez e depois
    guardado para sempre. O que foi aplicado:
    1. **banco da Thopen:** `_pg_curva_com_copia` guarda a resposta (5 min hoje, 1 h o dia que passou, um pedido no ar
       por chave; as trancadas da usina entram na chave). A tela segue pedindo a USINA INTEIRA de uma vez: por inversor são
       2 a 8 s a CADA clique, e a usina inteira são 13 s uma vez, com todo inversor na hora depois (testado e desfeito na
       mesma noite). A 1ª leitura continua no tempo do banco; o que falta medir é a consulta (32 extrações do JSON por
       linha da `raw_inverter`). **O pedido que passou do tempo vai de novo UMA vez (30/11/2026)**: na Aparecida 3
       (plant_id 8), às 16:47, a tela mostrou "Não consegui ler a curva: signal is aborted without reason" (o texto do
       navegador para os 90 s do `pega`). A consulta medida daqui de fora leva 1,3 s (planejamento até 4 s a frio: são
       356 chunks na hypertable), no servidor 3 a 5 s no normal e 39,9 s às 17:27 (`tempos.consulta_s`); naquela hora
       passou dos 90 s. O servidor terminava e guardava a cópia, mas a tela guardava o erro e não pedia mais. Agora o
       `pega` diz "a fonte não respondeu em N s" (com `demorou`), e o `pedirCurva` repete o pedido do banco uma vez (120 s):
       o 2º pega a cópia ou espera a leitura no ar. Prova: `tests/test_sala_curva_demorada_30_11.py` (roda o JS no node).
       **A API PV também vai de novo uma vez (16/12/2026)**: a Matão 2 em 14/12 (Herbert) deu "a fonte não respondeu em
       90 s", e o portal da PV Operation mostrava a curva. O dia passado sai do histórico da API PV (`custom_query`, até
       120 s por consulta, uma por inversor na usina grande demais) e a tela desiste aos 90 s. Agora o `api_spv_usina`
       monta UMA vez por chave (`_spv_em_voo`; quem chega no meio espera e leva a cópia, ou a mesma resposta de falha em
       `_spv_feito`, sem 2ª busca paga), a resposta diz onde foi o tempo (`tempos`: `api_pv_s`, `potencia_s`,
       `total_s`; acima de 60 s vai ao log `[spv] curva`), e a tela pede de novo uma vez dizendo que continua esperando
       (`ESPERA_CURVA`). O recado final é para quem não é da Performance (`curvaErro`: o dia, a fonte, quanto se esperou,
       que não é falta de dado, que o servidor guarda o dia, "Tentar de novo"; o COS numa frase). Não medi o tempo da
       Matão 2: a API PV é paga. Prova: `tests/test_sala_curva_e_cor_16_12.py`. A lentidão do servidor em si é intermitente e não
       tem causa achada: o banco estava ocioso nas amostras das 17:29;
    2. **API PV com logger no COS:** a curva vem do histórico gravado no COS (`curvaCos`, rota do Nexus
       `/t/performance/sala-de-controle/cos/entradas?inv=<logger>:<modbus>&dia=`). A ligação do inversor é a do Conferir
       fontes (`paresCos`: pelo nome; senão pela ordem, e aí só quando o inversor tem a mesma quantidade de strings dos
       dois lados). O gráfico diz de onde veio e tem "Ver pela API PV". Qualquer falha (sem sessão do Nexus, sem logger,
       sem par, sem ponto) cai na fonte da usina, e o "sem curva" diz o porquê dos DOIS lados (`semCurvaPorque`: a cota
       histórica da API PV, o token da reserva em potência, o que faltou no COS). A usina do SCADA da Grid nunca passa
       pelo COS (a regra).
    3. **Uma usina = vários loggers no COS** (`trDoCos`): a Guatambu da API PV são a "Guatambú 1" a "Guatambú 4" no
       Monitoramento, e a Sala dizia "o COS também não tem esta usina". Sem usina do Tempo real com o nome inteiro do COS,
       vale o nome sem o número do fim; com o nome inteiro (a Ipixuna 1), nunca.
    A API PV sem logger continua nos 13 s da primeira leitura: é o tempo do portal, e pré-carregar gastaria a fonte paga.
  - **Geração e PR** (pergunta do Levi): a geração por inversor do mês vem dos BDs do banco (`_inv_dias_por_base`: a
    usina da Thopen lê a aba diária do BD_Thopen e, de reserva, o BD_Performance; as demais, só o BD_Performance); o
    IPOA e as metas, da base diária da cascata. A parte de uma usina lê a da usina física, só com os inversores dela
    (27/12/2026: a Santo Antônio da Platina 1 não tinha PR porque era pedida pelo nome da parte). O "Hoje" sai da
    leitura da ficha, sem pedido à fonte.
  - Prova: os sete últimos testes de `tests/test_sala_de_controle.py`; a tela na cópia local (lista, curva, destaque,
    ETM da Gravatá II, engrenagem) com dado real lido do servidor e o COS de mentira.
- **Retornos de 16/11 (23h30), a visão limpa e as abas novas** (`tests/test_sala_de_controle.py`, os nove últimos):
  - **A coluna Str. da lateral (17/11):** TODAS as strings sem corrente (era a diferença, as sem acompanhamento), na
    regra EXATA do Tempo real (`bate = dif === -acomp` no Monitoramento): BATE só quando o acompanhamento é IGUAL às
    zeradas (a mais ou a menos, não bate); a fonte bate quando todas as usinas dela batem. A lateral ficou 10% maior.
    A cor mudou em 10/12/2026 (a lateral em tabela, abaixo): o que bate saía em azul e hoje fica SEM cor; o laranja
    segue no que não bate. As linhas da tabela levam o tamanho do mockup aprovado (12,5 e 12 px), não o × 1,1.
  - **O detalhe da API PV pelo ciclo: DESLIGADO de 17/11 (11:36) a 19/11, RELIGADO em 19/11 sem ir à API.** Em 17/11
    foi ao ar às 11:15 com a API PV lenta (28 a 60 s, 504) e a tabela parada nas 10:57: o detalhe pedia o
    `plant_devices` da usina com o cache frio, dentro da volta da tabela, e isso somava falhas no disjuntor. Em 19/11
    (Levi: "Guardar o detalhe por inversor da API PV e salvar esse cache em disco, recarregando na inicialização, para
    que um reinício não deixe a tabela vazia por 19 a 65 min") voltou, ligado por padrão (`PV_DET_CICLO=0` desliga):
    - **nunca vai à API** (`so_cache=True`, `_PvSemCopia`): leituras da volta; lista de usinas e dispositivos do que
      está em memória; a combiner é a que a linha acabou de ler (`_combiner_guardada`). Sem os dispositivos, a usina
      fica sem detalhe nesta volta (rota ao vivo, como antes) e entra na fila `_pv_det_faltam`. O resultado é o MESMO
      da rota com as mesmas leituras (`tests/test_pv_det_so_com_copia.py`);
    - **os dispositivos vão para o disco** (`pv_devs` nos extras da cópia) e voltam na subida, nos dois processos; os
      que faltam são lidos DEPOIS de a tabela sair (`_pv_devs_completa`: 4 por volta, só com a volta abaixo de 180 s
      e o disjuntor fechado). Numa instalação nova são umas 3 h até todas as usinas terem detalhe; depois, nenhum
      reinício pede de novo;
    - **orçamento de 25 s de processador por volta** (`PV_DET_ORCAMENTO_S`); quem fica para trás passa na frente na
      volta seguinte;
    - **a validade é a da tabela** (`_pv_det_da_tabela`): vale o detalhe da volta da tabela que está na tela (o
      `_cache["volta_ini"]`) ou da anterior (`PV_DET_FOLGA_S`), com teto de 2 h. Depois de um reinício o web serve a
      tabela e o detalhe de antes; a Sala diz "leitura das HH:MM, há N min" em cor de alerta quando passa de 15 min;
    - **o que isto NÃO resolve:** a tabela em si continua a de antes até o worker publicar a 1ª volta nova (19, 51 e
      65 min em 18/11, com a API PV respondendo em 20 a 60 s), e nesse tempo as usinas aparecem "sem comunicação" pela
      idade da leitura. A cópia em disco da tabela já existia (`cache_snapshot.json`); o que demora é a 1ª volta. Para
      saber onde esse tempo vai, o worker escreve o **diário da largada** (`_largada_marca`, `_largada_volta`;
      `/api/sala/largada`): os marcos da subida e as últimas 12 voltas da tabela (duração, usinas sem dado, o que o
      detalhe custou). Ler isso depois de cada reinício antes de mexer na ordem da largada. A volta que começa com a
      leitura da anterior ainda rodando anota `saiu: false, ja_rodava: true` (19/11/2026, reinício das 16:20: a leitura
      da volta 1 levou 29 min e as voltas 2 e 3 diziam "saiu em 0 s" sem a tabela ter saído; o `_prewarm_aba_principal`
      agora devolve None nesse caso, e os dispositivos que faltam esperam a tabela sair de verdade).
    - **O pulso do laço (10/12/2026)** (`_largada_pulso`, `_pulso_rodando`, `_pulso_pilha`; o mesmo
      `/api/sala/largada`, chave `pulsos`, as últimas 12 voltas): em 09/12 a tabela parou às 13:49 no servidor e só
      voltou às 23:08, depois do reinício das 22:07 (a válvula de memória do worker, 6,5 GB), com a 1ª volta em 3.593 s;
      à 00:07 do dia 10 a mesma montagem pedida no web (`/api/data?force=1`) saiu em 92 s e a da SEMP em 3 s, enquanto a
      do worker seguia rodando havia mais de 50 min. O diário só via as 3 primeiras voltas. Agora cada volta do laço
      anota quanto cada etapa levou, o que do laço segue rodando e há quanto tempo (`tarefas`, `tabela_s`), o que o
      teto da ETAPA 3 deixou sem começar (`ficaram`), a memória do worker (`rss_mb`, `swap_mb`, só no Linux) e, para o
      que roda há mais de `PULSO_PILHA_APOS_S` (10 min), ONDE a thread está (`pilhas`: os quadros mais fundos e os da
      plataforma, `arquivo:linha função`; as threads da montagem da tabela se chamam `tabela-apipv`). A volta da tabela
      ganhou `medida`: o tempo de cada passada do `fetch_all` (`passadas`), a soma do tempo das usinas (`usinas_s`), a de
      rede da API PV (`rede_s`, contada no `_PvDisjuntor` só na thread que mede, até o cabeçalho da resposta) e a de
      processador (`cpu_s`), e as 5 usinas mais lentas. Leitura: `usinas_s` muito maior que `rede_s + cpu_s` = a thread
      esperou o GIL, o disco (swap) ou uma trava, e a `pilhas` diz qual. O diário leva também o último relatório de
      memória do faxineiro (`memoria`: as variáveis que mais ocupam, o mesmo do Raio-X do Nexus), para quem não tem o
      Raio-X: em 09-10/12 o worker bateu os 6,5 GB da válvula duas vezes seguidas (reciclou às 22:07 e às 00:16, sem
      deploy), e o novo montou a tabela em 55-62 s. Só leitura: não muda dado nem o ritmo do laço.
      Teste: `tests/test_pulso_do_laco_10_12.py`.
  - **Os inversores da API PV sem esperar o portal (17/11):** cada abertura baixava de novo o `day_inverter` (o dia
    inteiro, fonte paga): Altair 504 aos 61,7 s e depois 38,9 s, Céu Azul 12,3 s. O ciclo do worker, que já baixa isso
    de 5 em 5 min para a tabela, passou a guardar o detalhe por inversor das MESMAS leituras (`_pv_det_guarda`, cache
    `pv_det` publicado com as tabelas; nenhuma chamada nova à API PV). A Sala pede `/api/plant/<id>?tabela=1` (vale 15
    min), mostra "leitura das HH:MM" e tem o "Ler agora" (`force=1`). Sem `?tabela=1` a rota segue ao vivo (o Tempo
    real e o Diagnóstico não mudaram). Nos 10 min depois de uma subida o ciclo não calcula o detalhe, para a 1ª tabela
    sair no tempo de sempre. O grupo passou a se chamar **2C · API PV** (a Owen acabou).
  - **⚠ A curva pelo logger do COS está DESLIGADA (17/11, 15:50; `COS_CURVA_LIGADA = false`).** O Roger Lélis mostrou
    na Rodrigues 1, Inversor 1.3: a entrada 14 com 0 A e a curva dela com corrente; a entrada 20 com 8,72 A e a curva em
    zero. A ligação era "pela ordem" (o 1.3 com o SKID 1 · INV02) e a numeração das strings do logger não é a da API PV.
    Só religa com o de-para de inversor E de string entre as duas fontes conferido. As strings passaram a sair em ordem
    numérica (vinham 1, 10, 11, ..., 2, 20).
  - **A hora do ponto em qualquer formato (18/11).** A Tucano 2 dizia "Sem leitura neste dia" com 111 pontos por tracker
    (Levi: "como não tem leitura de trackers e diz que tem um tracker parado?"): a API PV manda "2026-11-18 06:10", com
    espaço, e a conta só entendia "...T06:10" e "06:10". O `mm` passa a valer o primeiro HH:MM do texto, e é ele que os
    gráficos de tracker usam (`min = mm`). O TRK60 estava mesmo parado desde 17/11 10:30 (−37,0° o dia todo).
  - **Histórico da ETM de até 4 dias (18/11).** Levi: "Nas ETMs tem que ser possível puxar histórico de dias de até 4
    dias de uma vez!". A aba ETM tem De/Até (`ETMH`, `ETM_DIAS_MAX`); hoje sai da leitura que a aba já tem, também dentro
    de um período, e os outros dias saem de `etmUrl` (um pedido por dia; SCADA da Grid e SunOp em fila), num gráfico
    contínuo. A API PV só entrega a estação do dia de hoje (`sem_historico`) e a tela diz. Rota nova para o scadaGridco:
    `/api/greenyellow/etm/chart` e `/api/apolo/etm/chart` (`?plant=&date=`; a série do `_sg.etm_do_dia` de 5 em 5 min,
    guardada 10 min hoje e 6 h dia passado). Usina sem leitura de agora da estação ganha o bloco "Histórico da estação".
  - **A usina de duas estações mostra as duas, cada uma com o nome dela (28/12/2026).** A MAB100 e a TIM100 têm a ESTM_1 e a
    ESTM_2, e a única da JCD100 se chama ESTM_1. A Sala pedia a curva sem dizer de qual, a rota lia a "ESTM", que nelas não
    existe, e o dia passado saía sempre "Sem leitura da estação neste dia", com o dado na fonte. Sem `estacao`, o
    `/api/sunop/etm/chart` responde a da usina; com duas ou mais, cada uma em `por_estacao` e o topo vazio (nem média, nem uma
    só, escolhida sem dizer). Essas saem direto da SunOp, num pedido só: o acervo do gêmeo guarda uma estação por usina e
    entregava o número de uma com o nome da outra. A AIML é a previsão da SunOp, e não uma estação. Com a SunOp pausada, 503
    com o motivo, nunca "sem leitura". Na aba (`etmEstacoes`), os picos, os sinais e o gráfico de cada uma, e de qual é a
    irradiação da usina. A que falha sozinha numa volta fica com a leitura que tinha, com a hora dela. Prova:
    `tests/test_curva_de_cada_estacao_28_12.py`.
  - **A estação acompanha a volta da tela (27/12/2026).** A lista das estações era lida uma vez por página: com a Sala aberta
    o dia inteiro, a aba ETM seguia com a análise da hora em que a página abriu e, no dia seguinte, com o pico da véspera como
    "pico de hoje". Agora cada volta de 5 min (`VOLTA`) pede de novo, uma vez, só o que está na tela
    (`lerEtms`): a lista da fonte, na visão geral, ou a estação da usina aberta (`ETMS["fonte|planta"]`, com a curva de 5 min; a
    lista inteira pesa perto de 180 KB). Enquanto a da usina não chega a ficha desenha com a linha da lista, se houver, e segura o PR
    de hoje: essa linha não traz a curva, e o sensor travado passaria (`daLista`). O servidor responde do que já montou, sem ir à fonte. Enquanto a nova não chega fica a que havia, e lista vazia,
    usina faltando ou "sem dados" não apagam a leitura boa: o título diz a hora dela ("lido às 14:05"). A estação se monta ao
    desenhar, com o dia de agora (`etmU`, `etmDe`): **leitura de outro dia nunca tem pico, curva nem temperatura de hoje**. Vira
    "sem leitura hoje", com a data da última, e do sinal dela só fica o "sem comunicação". Na virada do dia (`viraDia`) isso vale
    antes de qualquer fonte responder, e o De/Até que estava em "hoje" segue o dia novo; a aba que ficou escondida mais de 5 min
    faz a volta ao aparecer. A OS da estação e o Excel da potência usam a mesma leitura. Teste, com a página inteira no node e o
    relógio de mentira: `tests/test_sala_estacao_acompanha_a_volta_27_12.py`.
  - **O pulso segue até o problema (17/11, noite).** Levi: "se for inversor então já carrega as strings e fica
    pulsando o inversor, se for tracker ou ETM pulsa a parte de trackers ou ETM até eu clicar e ser levado para o
    problema". O inversor com ocorrência nova vem com as strings abertas e a linha pulsando (`.il.pulsa`); o clique abre
    a curva e o dá como visto. A aba que guarda a novidade pulsa enquanto não é a aberta (`novoNaAba`): Strings e
    Trackers pelas ocorrências novas, a ETM pelo alarme sem OS (para no clique, só nesta sessão: a ETM NÃO faz a fonte
    nem a usina pulsarem, que seguem só com string e tracker novos). O clique na aba que pulsava leva ao alto dela
    (`irAoNovo`), e abrir a usina que pulsava por string desce a tela até o inversor (`IR_NOVO`).
  - **A lista de fontes não pulsa mais (10/12/2026).** Levi, vendo a lateral com 6 das 10 fontes piscando: "tira esse
    pulsar escroto". Saiu o movimento da lateral: a fonte (a borda do cartão, `pulsoF`), a linha da usina e a etiqueta
    com a contagem (que só piscava dentro de quem pulsava). A contagem das novas segue na fonte e na usina, parada
    (`pill(nNovas(...))`). O pulso de dentro da usina (o inversor e a aba, o item acima) fica: não foi pedido para sair.
    As marcas `CLICADAS` "g|" e "u|" eram só desse pulso e saíram no mesmo dia (fica a "e|" da aba ETM). Teste:
    `tests/test_sala_fontes_sem_pulsar_10_12.py`.
  - **A lateral em tabela (10/12/2026).** Levi: "faz em formato de tabela essa parte de fontes do tempo real. Veja se
    tem como melhorar o design, algo está me incomodando, acho que é esses número em laranja maiores". Do mockup
    `docs/mockups/sala-fontes-tabela/` (local, com o dado de produção das 16:15) ele escolheu "B, número neutro". Antes
    cada fonte era um cartão com três números grandes em laranja (33 na tela, todos do mesmo peso, nenhum se
    destacava). Hoje:
    - **Uma tabela só.** O cabeçalho (`.lado .cab`, preso no alto) vale para a fonte e para a usina: Fonte · usina, Str.
      (sem corrente), Ac. (em acompanhamento), Trk. (sem OS / parados) e ETM (em alarme). A fonte (`.f > .g`, 34 px) é
      a SOMA das usinas dela (`somaL`); a usina (`.us > .u`, 27 px) usa as mesmas células (`cStr`, `cTrk`, `cEtm`). Um
      nível de superfície: a fonte não é mais cartão, é linha com fio embaixo. O DOM e as classes dos cliques seguem os
      de antes (`.g`, `.gn`, `.seta`, `.u`, `.ac.ed[data-ac]`), então nenhum tratador mudou.
    - **A cor.** O número é dado, em letra clara. Laranja (`b.nb`) só nas strings em que o acompanhamento NÃO é igual
      às sem corrente, que é o que pede alguém. O azul de "bate" (17/11) saiu; tracker e ETM não levam cor.
    - **Sem string fora agora** (de noite), o número é o do dia (as com mais de 2 h sem corrente) com a marca "2h" ao
      lado, na fonte e na usina (antes a fonte dizia "+2 h" e a usina não dizia nada).
    - **Trk.** mostra "sem OS/parados" também na usina (antes a usina só tinha o sem OS); com todos em OS sai "0/10".
    - **A novidade** (ocorrências novas) é um ponto vermelho com a contagem, parado e sem fundo (`.lado .nv`).
    - **"Todas as fontes"** segue preta e mais alta (42 px), na 1ª linha, com "N fontes · M usinas" embaixo do nome.
      A contagem de usinas de cada fonte saiu da linha e ficou na dica dela.
    - **O que não mudou:** a busca, a engrenagem, a seta (abre) e o nome (filtra a tela), o clique no Ac. da usina, a
      ordem das usinas (as que não batem em cima) e os grupos da engrenagem.
    - **Prova:** `tests/test_sala_fontes_em_tabela_10_12.py` roda a função REAL (`arvore`) no node com usinas de exemplo
      e confere célula a célula. Conferência visual SEM janela: uma página com o `<style>` e a `arvore` do template mais
      a Entrada de produção, fotografada pelo Edge `--headless` (com `timeout`, senão o processo não sai) a 1280 px:
      na lateral de 430 px nenhuma das 10 fontes teve nome cortado nem célula estourada, nos dois temas.
  - **Trackers do scadaGridco sem o histórico do supervisório: a curva própria (17/11, noite).** O
    `/api/trackers/<usina>/historico` não responde para a Castelo do Piauí (128 trackers, 90 s sem resposta em 17/11
    22:40) nem para a Demerval Lobão (126 trackers desde a troca de 04/11), e cada tracker ficava com UM ponto: aba sem
    curva e os 128 e 126 "parados" herdados do último dia classificado (Levi: "Castelo do piaui e demerval ficaram sem
    leitura de trackers?"). Quando o histórico falha, o worker guarda o agora de cada ciclo (05h às 19h) em
    `_sg_trk_acum_cache` (snapshot `sg_trk_acum`, atravessa o reinício do dia) e essa é a curva do dia
    (`_sg_trk_curvas_dia`); o web lê o que o worker publicou e não pede o histórico que já falhou. A análise leva
    `sem_historico` e `curva_propria_desde`, e a Sala diz desde que hora a curva existe. A Irecê 2 não tem tracker no
    supervisório (nenhum equipamento `tracker`).
  - **A ligação com UM logger só e o COS em toda fonte (09/12/2026).** Levi, com o print da Guatambu 2, Inversor 2.5,
    dia 08/12 ("COS: o logger não tem um inversor com o nome deste"): "tudo relacionado a string que dá para puxar do
    COS tem que puxar do COS". Duas causas. (1) A Guatambu virou quatro usinas no Tempo real (Guatambu 1 a 4, uma por
    logger); cada uma passou a ter UM logger, e o "INVERSOR05" (sem a cabine no nome) virava 1.5 pela regra de um logger
    só, que não existe na Guatambu 2 (os inversores dela são os 2.x). Agora, com um logger só e todos os nossos
    inversores numa cabine só, o inversor sem a cabine no nome é dessa cabine (`invsCos(u, nomes)`); a tela manda `n`
    (o número) ao `/api/sala/cos/strings`, e `sala_cos.registros` faz a mesma conta com os nomes da API PV. Com duas
    cabines num logger, não se adivinha. (2) O `lerCurva` só tentava o logger na usina da API PV: agora toda usina que
    não vem do SCADA da Grid (banco da Thopen, SolarEdge, Owen, SunOp com logger) tenta o logger primeiro, com a mesma
    prova; sem logger ou sem par, vale a fonte. A conferência guardada e a varredura seguem só na API PV (o servidor
    liga pelos dispositivos dela). Prova: `tests/test_sala_cos_cabine_unica_09_12.py` (o JS no node e o servidor).
  - **O logger de VÁRIAS plantas (15/12/2026).** Levi, das 17 plantas que a API PV deixou de listar: "essas usinas aí
    não tem no monitoramento do COS, para a gente estar olhando pelo menos os inversores, as strings". Três coisas.
    (1) `nomesDoCos` entende a lista no fim do nome com ponto e com três nomes ("Segredo 1.1 e 1.2", "Segredo 1.3, 1.4 e
    1.5" → cada planta); antes só "X 1 e 2" com número inteiro, e os dois loggers da Segredo não casavam com nenhuma das
    cinco plantas. (2) O logger que serve mais de uma planta do tempo real não acusa a quantidade de inversores
    (`calcDvg`: os 16 do logger contra os 8 da planta não são divergência; vale também para a Tucano 1 e 2). (3) Se o
    nome do inversor no logger não diz a cabine (a Segredo: INV01 a INV16 para duas plantas), ele **não liga por nome**
    (`invsCos`: `ch` e `numInv` nulos, e o `cosParaDrill` nem pergunta ao servidor; quantas plantas o logger serve é
    o `nTr` que o `calcDvg` põe em cada usina do COS): pelo número o INV01 cairia no
    "Inversor 1.1" das DUAS plantas, e ligação errada é pior que faltando. Fica o quadro do logger, com os nomes dele, em
    cada planta. Quem diz a cabine (o "SKID 1 · INV01" da Tucano) segue ligando. Em 15/12 são três loggers assim: os
    dois da Segredo e o Tucano 1 e 2. Para a Segredo ligar inversor a inversor falta o de-para de qual INV é de qual
    planta (Automação). Prova: `tests/test_sala_cos_logger_de_varias_plantas_15_12.py` (as funções reais no node).
  - **O outro nome ENTRE PARÊNTESES (16/12/2026).** Levi, com o cartão "Topázio (Matão 2)" do Monitoramento do COS (10/10
    inversores, SCADA Grid, ao vivo): "é esse daí que você busca". O `nomesDoCos` fazia dele só "topazio matao 2" (e
    "topazio matao"), e a Matão 2 da API PV (plant 18746667) ficava sem logger na Sala: a curva do dia passado ia à API PV
    (a de 14/12 do Herbert parou nos 90 s com "COS: não há logger desta usina"), sem o selo COS e sem as strings pelo
    logger. Agora o nome de dentro e o de fora dos parênteses valem cada um (a regra do cadastro do Nexus,
    `casamento.variantes`). **Antes de dizer que a usina não tem logger, procurar no Monitoramento do COS pelos dois
    nomes**: a lista do scadaGridco (`/api/usinas`, 27 usinas) NÃO é a do Monitoramento do COS (a Ronda COS, que a Sala lê
    pelo Nexus). Prova: `tests/test_sala_cos_nome_entre_parenteses_16_12.py` (as funções reais no node).
  - **PELO CÓDIGO DO CADASTRO quando o nome não casa (17/12/2026).** Levi: "tem usinas que não estão ligadas por erros bobos
    de nome". O cruzamento de 17/12 (as 166 usinas do Monitoramento do COS × as 201 da Sala, com as funções reais da tela)
    deixou 33 do COS sem par, TODAS por escrita ou cadastro ("Guaratingueta 5" × "Guaratinguetá V", "Assis Chateaubriand
    3" × "Assis Chateaubriand Skid 3", "Senador Elói 1" × "Senador", "Capitão Poço 100" × "CPP100"). O COS manda o código
    do cadastro (`codigo`), e a rota `/api/sala/cos/plantas` dá as plantas de cada código pelo Registro mestre e pelo
    de-para do Nexus (sistema "Plataforma · plant_id"; `sala_cos.plantas_por_codigo`). O `trDoCos` usa o código DEPOIS
    do nome e da física (`porCodigo`): o nome inteiro presente manda (a "Ipixuna 2" não vira a Ipixuna 1 porque o cadastro
    guardou uma planta só para a "Ipixuna 1 e 2"); com várias plantas no código, o número da usina do COS (sub-usina ou o
    do fim do nome; romano vale o mesmo, `numDe`) escolhe a planta de mesmo número; planta sem número serve a qualquer
    uma; uma planta só e o COS sem sub-usina, vale o cadastro (a "Irecê 1" do COS é a "Irece 2"). Isso também CORRIGIU 6
    ligações: o corte do número do fim ligava um logger a todas as plantas ("Céu Azul 1", 8 inversores, às Céu Azul I, II
    e III, 24); agora cada logger pega a sua, e a Brodowski Skid 1 ficou sem logger (o COS só tem a Brodowski 2). Sem a
    rota (cadastro fora), a Sala liga só pelo nome, como antes. O que o cadastro não cobre vai pela tabela fixa
    `COS_APELIDO`, agora também pelo id do logger: Pacaembu 1.1 e 1.2 (o COS sem código; o cadastro sem plant_id), Pharmas
    3 e 4 (o COS manda THPN-PHS100; no cadastro são PHS300 e PHS400) e Rio do Peixe I e II (APOL-RDP100 não está no
    cadastro); corrigido o cadastro, a linha sai. Resultado: 166 de 166 ligadas. Relatório e planilha:
    `docs/ligacao-cos-x-sala-17-12.xlsx` da cópia do OneDrive (fora do git). Prova: `tests/test_sala_cos_pelo_codigo_17_12.py` (as funções
    reais no node e o puro) e `tests/test_sala_cos_plantas_rota_17_12.py` (a rota).
  - **A SÉRIE DA 2C: o inversor do logger pela posição na série (17/12/2026).** Levi: "Muitas vezes o COS faz a
    nomenclatura em série, né? E aí é só seguir a ordem". As usinas da 2C casavam com o logger e nenhum inversor ligava:
    nos loggers da 2C a numeração começa no 11 (Tupi Paulista 1 e 2 e Sete Lagoas 2: INV11 a INV20; cada SKID da Ipixuna
    2C e da União 1: INV11 a INV16/18), e o INV11 virava a chave 1.11. `serieCos` (dentro do `invsCos`): SÓ para logger da
    2C (`cliente` "2C" ou código "2C-"), o número vira a posição na série, pela dezena em que cai o MENOR número do logger
    ou do SKID (11 → 1; o INV13 fora do ar não empurra o INV14). Fora da 2C não vale: há loggers da Thopen que começam no
    12 ou no 21 sem série (Canarana 1: INV11 a INV19 com 8, um buraco), e a regra de 17/11 (nunca pela ordem) segue. E a
    União 1 e 2 chega da API PV como "UG1 INVERSOR01": `chaveInv` e `sala_cos.chave_inv` (os dois juntos, a conferência
    guardada é por essa chave) leem "UGn ... m" como n.m. Com os dados reais (cartões dos loggers de 11/12 e a tabela da
    Sala de 17/12): 0 → 56 dos 66 inversores da 2C ligados; a Araputanga fica sem par (o logger dela chega do COS sem
    inversor). A ligação continua valendo só depois de conferida pelas strings (`confereCos`). Prova:
    `tests/test_sala_cos_serie_2c_17_12.py`.
  - **A curva pelo logger do COS RELIGADA do jeito certo (17/11, 17h; `COS_CURVA_LIGADA = true`; "ponto 7, pode
    sim"):** o inversor liga pelo NOME (`chaveInv`/`chaveCos`: "SKID 1 - INV03" = "Inversor 1.3"; "INVERSOR03" do logger
    "Guatambú 2" = "Inversor 2.3"), nunca pela ordem. **A PROVA É UMA VEZ SÓ (08/12/2026; Levi: "Precisa comparar de hora
    em hora? tem que ser só uma vez e já era").** `confereCos` (as strings com e sem corrente iguais nas duas leituras;
    menos de 4 comparáveis ou de noite = não conclui) prova o inversor UMA vez; o servidor guarda (`sala_cos.Conferencias`)
    e a prova não cai mais (uma discordância depois não conta: a tabela da API PV tem até 30 min e o logger é de agora).
    Provado, a curva vem do logger em QUALQUER dia, hoje também, sem conferir de novo. **A PROVA "INVERSOR" NÃO SEGURA A
    DISCORDÂNCIA; "UMA VEZ SÓ" É DA PROVA DE VERDADE (14/12/2026; Levi, na Nova Londrina 2: "eu passo o mouse ali na
    string 18 e destaca que está com corrente, não está zerado não").** A string 18 do Inversor 2.6 estava parada de
    verdade: a API PV a 0 A desde 13/12 07:10 e, no logger, a entrada 18 do **INV07** zerando no mesmo minuto. A curva da
    tela era a do INV06, o par pelo nome, que é outro inversor (na Nova Londrina 2 o logger não numera como a API PV:
    pelo desenho das entradas vazias, 2.2 = INV08, 2.5 = INV04, 2.6 = INV07, 2.8 = INV01). O par estava "provado" desde
    09/12 como `inversor`: as duas leituras com todas as strings com corrente, o que quaisquer dois inversores sãos
    passam. Lidos nesse dia (só leitura; a comparação da tela, a de antes e a nova, sobre 104 pares de 12 usinas): dos
    93 pares `inversor`, 7 discordam agora (Poconé 1 1.1, 1.3 e 1.9, Bernardino de Campos 1.2, Nova Londrina 2 2.4, 2.6
    e 2.7), 3 deles só à vista da trancada; 65 seguem batendo. Regra: (1) a discordância de AGORA barra a curva do logger
    (`curvaCos`: `cf.discorda && eg !== "numeracao"`), e a fonte desenha a que bate com os chips; (2) a **trancada**
    entra no `confereCos` pela corrente que a fonte lê (0 A = parada; com corrente no logger = discorda), mas parada nas
    duas não conta como prova da numeração (`zer`): o desenho das entradas vazias é o mesmo em todo inversor da usina;
    (3) a discordância só vale **clara**, um lado parado e o outro com `COS_VIVA_A` (1 A) ou mais: no amanhecer quatro
    pares deram "não batem" e bateram 16 min depois (10 e 11/12, 09:10 a 09:39); a fraca deixa a string fora da conta;
    (4) a discordância do par `inversor` vai ao servidor (`paresConclusivos`) e ele a guarda (`Conferencias.gravar`: só o
    `numeracao` é imune), para valer de noite e no dia que passou; a comparação conclusiva seguinte que bater desfaz. O
    que NÃO mudou: nenhuma comparação de hora em hora (a varredura segue uma vez por carga, só nas usinas com inversor
    sem prova) e o `numeracao` segue "uma vez só". **O que isso não resolve:** o par errado em usina de desenho uniforme,
    com as duas leituras sãs, não tem como ser visto pelas strings; o par certo só com uma chave das duas fontes (o nº de
    série) ou um de-para do logger. Prova: `tests/test_sala_strings_nulas_e_logger_contradito_14_12.py`. **SEM PROVA TAMBÉM VEM DO LOGGER,
    HOJE E NO DIA QUE PASSOU (11/12/2026; Levi: "A curva das strings, se tem no COS, tem que aparecer aí na sala de
    controle").** A prova deixou de ser portão e virou etiqueta (o rodapé do gráfico diz "não conferida agora"); só fica
    na fonte o inversor em que as leituras DISCORDARAM (agora, `discorda`, ou guardado como contradita: a Rodrigues 1).
    Caso: "para o histórico demora uns 15, 10, 20 segundos, e no monitoramento do COS é muito rápido". Medido em produção
    nesse dia, só leitura: das 147 usinas da API PV na Sala, 106 têm logger no COS; dos 846 inversores delas, 686 casam
    pelo nome e só 374 tinham a prova (23 contraditos); o resto ia à API PV, que baixa o dia da usina inteira (Cambé, 20
    inversores: 14,4 s na 1ª vez, 0,4 s guardada). **O ganho real foi de 374 para 377, não para 663** (medido em 12/12
    com o histórico de 10/12 dos dois lados): dos 289 casados pelo nome e nunca comparados, 286 estão em 27 usinas cujo
    logger NÃO lê string (só um MPPT, a corrente total do inversor: Altair, Barretos, Brodowski, Cambé, Ceilândia II, Cidade
    Gaúcha, Céu Azul, Mandaguaçu, Sapopema, Tanabi); o `cosCurvaDe` devolve nulo e a curva segue da API PV. **Sem prova e
    sem corrente em entrada nenhuma no dia, fica a fonte** (12/12: o Inversor 2.9 da Nova Londrina 2, 21 entradas do logger
    em 0 A o dia inteiro com 20 strings a ~8,5 A na API PV; o provado segue no logger). Como comparar de novo os dois
    históricos: `/api/spv/usina/<pid>?full=1&data=` de um dia FECHADO HÁ MAIS DE UM DIA (o do dia que acabou vem de
    madrugada sem as horas de sol: 11/12 pedido às 00:20 de 12/12, vazio das 07:30 às ~16:00 em 28 usinas; 1 consulta da
    cota histórica por usina) contra `/cos/entradas?inv=&dia=` do Nexus; pico de 11:00 a 13:00, string de mesmo número.
    Achado: onde os dois têm string a diferença é de 2 a 8% e o logger só lê até a entrada 24 (4 a 5 strings a menos por
    inversor na Vertentes e na Nova Londrina 2); nas usinas de um MPPT a série única da API PV ("ST 01") vale ~1/10 da
    corrente CC que o logger lê, e a do logger fecha com a potência do inversor. **O inversor do logger SEM PAR
    não some mais** (`cosSemPar`, `cosSobra`): 215 inversores do logger em 45 usinas não casam pelo nome, porque o logger
    numera pelo ENDEREÇO do equipamento (a Tupi Paulista: "INV11" a "INV20" em cada um dos dois loggers, e a API PV
    "Inversor 1.1" a "2.10"; a Canarana 1 pula o 16; a Altair 1 tem o INV09 e o INV11 onde a API PV tem o 1.1 e o 1.3).
    Eles ficam num quadro próprio no fim da aba Strings ("Pelo logger do COS · N inversores sem par na <fonte>"), com os
    nomes e a numeração do logger e a curva no clique, no dia da barra da aba; a curva aberta no quadro não fecha quando a
    fonte responde (`levaCurvasCos`). Ligar pela ordem ou pelo deslocamento do número segue PROIBIDO (17/11): o par certo
    desses só com uma chave que as duas fontes tenham (o nº de série, que o COS tem; falta ver na API PV). Prova:
    `tests/test_sala_curva_logger_sempre_11_12.py` (roda o JS no node, com os nomes reais). Como medir de novo (só leitura):
    a lista do COS (a `/api/sala/cos/retrato` da plataforma desde 18/12/2026, ou a `/t/performance/sala-de-controle/cos/usinas`
    do Nexus sem ela) e a `/cos/inversores` do Nexus + `/api/sala/depara?usina=` +
    `/api/sala/cos/conferencia?todas=1`, e a `paresCos` de verdade no node. **A varredura** (`conferirPendentes`): a Sala aberta das 9h às 16h, com o
    COS lido, passa UMA vez por carga pelas usinas da API PV com logger que ainda têm inversor sem prova, uma por vez,
    lendo o detalhe que a tabela já montou (`/api/plant/<id>?tabela=1&so_tabela=1`: sem ele, nada ao vivo) com até 20 min,
    e manda só o conclusivo do que falta (`?todas=1` diz o que já está provado). Caso: a
    Morada Nova de 07/12 com "Sem curva" em todo inversor (Levi: "Os dados de strings do COS ficam guardados por até 90
    dias!"). Medido às 10:23: a API PV respondeu `motivo_api` "cota_api" (800 consultas históricas por dia na conta, e a
    curva para na reserva de 300) e a reserva em potência com token vencido em 30/11; das 141 usinas da API PV só 15
    tinham conferência guardada, então o logger quase nunca entrava no dia passado. A curva do dia passado sem conferência
    diz "numeração das entradas do logger, não conferida agora". Prova: `tests/test_sala_curva_dia_passado_cos_08_12.py`
    (roda o JS no node). Quanto o logger guarda é da Ronda COS (o Nexus fala em 45 dias; o Levi, em até 90): desde
    11/12/2026 a tela não escreve mais um prazo, mostra o primeiro dia que o próprio logger informa (`primeiro_dia`). A rota do
    Nexus `/cos/inversores` passou a mandar `ss` (índice e corrente de agora de cada string). A lateral marca **COS** na
    usina da API PV com logger, e a linha de botões diz "COS: N de M inversores conferidos" (o mouse diz por que os
    outros não). Os cartões das strings seguem com a leitura da fonte: do COS vem a curva. **A conferência tem
    duas forças** (`zer`): com string parada igual nas duas leituras a numeração das strings está provada; com todas
    ligadas dos dois lados o inversor está certo pelo nome, mas a numeração não tem como ser conferida naquele momento
    (a nota da curva diz qual das duas). "Sem corrente" no logger é até 0,1 A.
  - **As strings pelo logger do COS enquanto a API PV não responde (18/11, a Taguaí; `cosProv`, `invsCos`).** Levi: "ali
    na lateral tá dizendo que está lendo do COS; esperei 1 min e nada de carrega, fui lá em monitoramento no COS e
    carregou quase que instantaneamente, onde está o gargalo?". Medido às 12:14: `/api/plant/18749261?tabela=1` deu 504
    aos 60 s e, de novo, 200 aos 59 s. O gargalo é a API PV: com o `PV_DET_CICLO` desligado, o `?tabela=1` cai na
    leitura ao vivo (o `day_inverter`, o dia inteiro de leituras) a cada abertura, e o COS só era consultado DEPOIS
    dela. Agora o `lerUsina` pede o `/cos/inversores` JUNTO com a fonte e a aba Strings mostra o quadro do logger
    enquanto a fonte não responde (ou embaixo do erro, se ela falhar): nomes e numeração DO LOGGER (não se liga a
    inversor da fonte sem a leitura dela), entrada sem corrente em cinza (o logger não sabe o que está sem cabo), sem
    esperadas, trancadas, OS nem a conta de strings fora, que são da leitura da fonte. Chegou a fonte, o quadro some e
    entra a aba de sempre. **O clique no inversor do quadro abre a curva das entradas dele pelo logger** (`GRAFC`,
    `CURVC`, `lerCurvaCos`, a `/cos/entradas`; "mas gera gráfico? só vi cards e strings"), em cinza e com a numeração
    do logger; ao chegar a lista da fonte, a curva passa para a linha do inversor de mesmo nome (`levaCurvasCos`): na
    hora se a ligação conferir, e, sem como conferir agora, se a última comparação guardada não discordou; a que discorda
    fecha (a tela não pede sozinha a curva à fonte paga) e a do inversor sem par segue aberta no quadro dos sem par. A conversão da resposta do logger
    é uma só (`cosCurvaDe`), a do `curvaCos`. **Desde 26/11 este quadro cru é só a reserva da reserva** (o item abaixo).
  - **As strings pelo logger do COS NO FORMATO DE SEMPRE (26/11/2026; `sala_cos.py`, `/api/sala/cos/strings`,
    `cosParaDrill`).** Levi, na Santo Anastácio com a API PV fora: o quadro cru estava "completamente fora do padrão
    criado, sendo que os dados que a gente puxa do COS tem dado histórico"; e "sim" à proposta de fazer do COS a reserva
    por dentro da Sala. A leitura de agora do logger (o `/cos/inversores` que a tela já pedia) vai ao servidor, que monta
    o drill pela MESMA `_pv_plant_inversores_busca` (registros no formato do `day_inverter`, `so_cache`, `memo=False`,
    `combiner=False`): nomes, esperadas, trancadas, régua das strings e OS são os da API PV, e a aba Strings é a de
    sempre, com o aviso "Strings pelo logger do COS · lido às HH:MM" e o motivo (a API PV ainda lendo, ou o erro dela,
    com "Ler a API PV de novo"). A curva do inversor sai do histórico do logger (`curvaCos`). Chegou a API PV, ela entra
    no lugar. Regras:
    - **Ligação pelo NOME** (`chave_inv` = `chaveInv`/`chaveCos`: "SKID 1 - INV03" = "Inversor 1.3"); chave de dois
      dispositivos não liga nenhum. A corrente do logger vai na string de MESMO número ("Ipv7" = a entrada 7).
    - **O que o logger não trouxe fica "Sem leitura do logger agora", NUNCA desligado**; o que não casou vai em `fora`,
      com o motivo, no aviso.
    - **A prova fica guardada** (`sala_cos_conferencia.json`, `/api/sala/cos/conferencia`): com as duas leituras na
      tela, o `confereCos` conclusivo (4 strings ou mais; igual, ou "não batem") vai ao servidor a cada 10 min por
      usina (`enviaConfCos`). `numeracao` = string parada igual nas duas (prova a numeração), `inversor` = bateu com tudo
      ligado, `sem_prova` = nunca comparadas com sol: os dois últimos ganham a marca "numeração do logger" na linha. **O
      inversor em que as duas DISCORDARAM fica fora até nova prova** (a Rodrigues 1 de 17/11, entrada 14); a prova de
      numeração de antes de uma discordância não vale mais. Desde 14/12/2026 a discordância também tira o `inversor`
      (bater com tudo ligado não prova qual inversor é: a Nova Londrina 2); só o `numeracao` não se perde.
    - **A aba "COS × fonte" da visão geral (14/12/2026; `cosPainelHtml`, `cosPainelModelo`, `VG === "cos"`).** Levi, com
      o inversor 4.2 da Guatambu 4 dando timeout na API PV: "Faz uma tela só para acompanhar o que tá batendo, o que não
      tá batendo. E aí direcionar melhor [...] se for por aí, é tudo às escuras. Todo dia eu vou achar uns 10 que não
      estão batendo, até ficar tudo certo". É a frota das usinas da API PV com logger numa tabela (por usina: não batem,
      sem par, sem conferir, logger sem strings, batem, numeração provada, conferida em), com filtro digitável, as
      situações em chips, a usina abrindo no detalhe por inversor e "Baixar a lista" (CSV com `;`). Serve para dizer à
      Automação QUAL de-para do logger corrigir; não liga nada sozinha (ligar pela ordem ou pela pista segue proibido).
      - **De onde vem.** Do que o servidor guarda (`/api/sala/cos/conferencia?painel=1` → `Conferencias.painel()`): o
        estado de cada par (o de sempre) mais o **retrato** da última comparação, que a tela manda junto do conclusivo
        (`vistoCos` → `visto` e `resumo` no POST; a regra da prova não mudou). Do par: o inversor do logger (`log`), as
        strings que não batem (`dif`: string, A na fonte, A no logger), a **pista** (`cand`: o inversor do logger em que
        as strings com e sem corrente são as mesmas, com uma parada igual nas duas; a régua do `numeracao`), a idade da
        leitura da fonte e `falha_desde` (desde quando não bate; registro antigo herda o `falhou_em`). Da usina: quem
        ficou sem par na fonte (`sem_par`) e os inversores do logger que sobram (`sobra`). A comparação inconclusiva (de
        noite, leitura velha) guarda só o motivo (`inc`) e NÃO apaga a última que valeu (`ult`).
      - **"Conferir a frota agora"** = `conferirPendentes(true)`: passa por TODAS as usinas da API PV com logger, uma por
        vez, com a tabela guardada (`so_tabela=1`: nada ao vivo, nenhuma fonte paga). A varredura automática segue como
        era (uma vez por carga, 9h às 16h, só quem tem inversor sem prova). Retrato só existe depois da primeira
        varredura ou de alguém abrir a usina de dia: antes disso a coluna "Conferida em" diz "nunca".
      - **Quando a comparação vira veredito guardado** (`cosSemVeredito`, `cosVelho`, `semRetrato`): só das 9h às 16h,
        com a fonte lida há até 20 min e o logger em dia (nem `fresca: false` no logger, nem `velha` na lista do COS).
        Fora disso sai sem veredito, com o motivo, e não grava prova nem discordância; vale igual para a varredura, o
        botão da aba e a usina aberta (`enviaConfCos`). Casos de 14/12: às 15:32 quatro inversores da Guatambu 4 "não
        bateram" por UMA string contra a fonte de uma hora antes; às 16:41 a API da Ronda COS parou de responder ao
        Andamento, e mesmo de pé 10 dos 156 loggers estavam sem leitura nova (um há 90 min); às 17:32 a São Bento do
        Una (PE, sol se pondo) "não bateu" em 9 de 10 inversores, com a fonte de 17 min antes a 1,0 a 1,4 A e o logger
        a 0,0 a 0,1 A. ⚠ A curva no clique (`curvaCos`) ainda compara com a leitura que houver na hora: mudar isso
        espera o Levi.
      - **Com pouca corrente a régua não diz "bate"** (`confereCos`, `COS_VIVA_A` = 1 A): a string com corrente num dos
        lados só entra na conta com 1 A ou mais em pelo menos um deles, concordando ou discordando (parada nas duas
        segue valendo). Antes só a discordância fraca saía; às 17:22 de 14/12, com a Guatambu 4 a 0,6 A por string, os
        oito inversores que tinham discordado com sol "bateram" em 4 a 14 strings, o que apagaria a discordância
        guardada e devolveria a curva do inversor errado. Motivo novo: "pouca corrente para conferir".
      - **A lista do logger que não veio não é "sem inversor com este nome"** (`curvaCos`): com o COS fora, o Nexus
        responde 503 na `/cos/inversores` e a tela dizia "COS: o logger não tem um inversor com o nome deste" (o print
        do inversor 4.2, com o INV02 existindo). Agora diz "COS: a lista de inversores do logger não respondeu agora".
      - Prova: `tests/test_sala_conferencia_cos_painel_14_12.py` (o servidor, e no node o `confereCos`, o `vistoCos`, o
        `cosPainelModelo` e o `curvaCos`). Ver com dado real sem subir: uma bancada local que serve a página do
        worktree, repassa só GET à produção (a `/api/plant/<id>` só com `so_tabela=1`) e grava a conferência num arquivo
        local, com o `sala_cos.py` do worktree.
    - Sem os dispositivos da API PV em memória (o servidor nunca leu a usina) ou sem nenhum inversor casado: 409, e fica o
      quadro cru, dizendo por quê. Usina de String Box sai "sem visão" (a combiner guardada é da API PV: não se mistura).
    - Nenhuma ida à API PV (paga) nem ao memo dela; o gestor (só leitura) alcança as duas rotas
      (`POSTS_DE_CONSULTA_GESTOR`). Prova: `tests/test_sala_cos_reserva_26_11.py`.
  - **O selo do COS não some calado (18/11, 13:50; `atualizaCos`, `cosAviso`, `#cosfora`).** Levi: "não está aparecendo
    nenhum selo do COS nessas que são API PV; parece que tapa um buraco e abre outro". O selo, o **!** das fontes que
    não batem e o quadro do logger saem de UM pedido ao Nexus (`/cos/usinas`) por volta de 5 min; falhando uma vez (o
    Nexus reiniciando numa subida, a Ronda COS sem responder, a tela aberta fora do Nexus), a lateral ficava sem selo
    até a volta seguinte, sem dizer nada. Agora: nova tentativa em 20, 40 e 80 s (três por volta), a lateral diz que o
    COS não respondeu e por quê, a lista boa que já estava na tela fica, e na volta a tela se redesenha. A causa do
    caso de 18/11 NÃO ficou provada (sem a sessão do Nexus não dá para pedir a rota daqui): o código do selo não tinha
    mudado, e o Nexus teve uma subida às 13:38.
  - **Auditoria de desempenho da Sala (18/11, 23h, com a skill `performance`; `C:\GridcoAuto\tmp_sc\audita_sala.py`).**
    A página e o desenho estão rápidos (293 KB, 91 KB na rede; `desenhar` 31 ms; volta de 5 min 236 ms); o lento é
    dado. O que mudou:
    - **Trackers do banco da Thopen (`/api/pg/trackers/<id>`: 4,7 s; três aberturas seguidas 6,8 / 5,0 / 4,9 s).** O
      Levi mandou medir antes ("consulta lenta ou falta de índice"): o banco responde em 0,17 s, com o índice
      `(power_plant_id, timestamp)` em uso (a `raw_tracker` é hypertable do Timescale); o tempo era do cálculo em
      Python, refeito a cada abertura, e 69% dele era a `_trk_mins` (a hora de cada ponto por expressão regular, 383
      mil chamadas para 24 mil pontos). Duas correções: (a) **a hora sai por posição** no formato de sempre
      ("AAAA-MM-DDTHH:MM..."), no `app.py` (`_trk_mins`) e no `trk_regua_v2.py` (`min_do_dia`), com o MESMO resultado
      (o `tests/test_trk_desempenho.py` compara com a expressão regular em 65 mil textos) e sem tocar na régua: vale
      para os trackers de TODAS as fontes e alivia o worker; (b) **a rota serve o detalhe que a volta já calcula**
      (`_pg_trk_det_cache`, chave `pg_trk_det` da cópia do worker): o `_pg_trackers_overview` classificava tracker a
      tracker e jogava a lista fora. A resposta leva `da_copia`, `idade_s` e `copia_das`; vale 15 min
      (`PG_TRK_DET_VALE_S`); outro dia (`?date=`), usina fora da volta, usina que falhou e `?vivo=1` calculam na hora,
      como antes. O detalhe passa a ser IGUAL ao resumo por construção.
    - **Curva de strings do banco (`/api/pg/curva/<id>`: 33,5 s e 10,3 s a frio; 0,1 s com a cópia).** NÃO é "só a 1ª
      pessoa do dia": a cópia de hoje vale 5 min, então paga quem abre a usina depois de 5 min sem ninguém abrir, e o
      custo cresce com o dia (82 mil linhas às 23h). Daqui de fora as duas consultas somam 2,2 s; o resto não se vê
      sem medir no servidor. Por isso a resposta ganhou `tempos` (consulta, mediana, montagem, total, linhas, hora):
      mede-se primeiro. Aquecer "antes do nascer do sol" não resolve sozinho (de madrugada a curva está vazia e a
      cópia vence em 5 min); o desenho que resolve é a cópia que só busca o que chegou depois (incremental), aí sim
      aquecida de madrugada. Espera a decisão do Levi.
    - **Pacote de falhas (5,4 MB; 321 KB na rede).** Já vai comprimido (gzip para quem pede gzip; zstd no navegador,
      pelo Caddy). A duplicada acabou: a Sala deixa a última leitura dela à vista do quadro (`window.gcSalaBruto`,
      `salaBruto`) e a tela embutida a usa (`daSala`: mesmo mês, menos de 6 min) em vez de baixar de novo; a Sala
      avisa (`st-dados`) e a tela embutida só redesenha se o pacote do mês for outro.
    - **O que a subida de 19/11 (01:52, `d6db5c6`) mediu em produção.** Usina da API PV: de 22 a 60 s para 0,2 s (de
      dia, 123 usinas com leitura: mediana 0,19 s, a mais lenta 0,42 s; a leitura mostrada tem de 5 a 10 min). Trackers
      do banco: de 4,7 s para 0,06 a 0,17 s; o gráfico, de 2,8 s para 1,1 a 1,4 s. Aba Falhas do mês, no navegador
      logado pelo Nexus: 1 pedido de 502 bytes no lugar de 330 KB + 7 KB na rede. A usina SEM leitura no dia (linha
      histórica) não tem detalhe a guardar e segue ao vivo (~1 s). **A tabela depois do reinício:** saiu aos 126 s, de
      madrugada; isso não prova o caso de dia (o caminho da tabela não mudou; os 19 a 65 min de 18/11 foram com a API
      PV a 20-60 s por usina). O diário diz o resto: de dia a volta da tabela leva de 112 a 556 s (mediana 270 s), e o
      detalhe custa de 0,5 a 2,5 s de processador por volta.
    - **A curva de strings, medida no servidor (os `tempos` da rota):** na abertura fria a consulta principal leva de 12
      a 14 s (33 a 83 mil linhas) e o Python de 0,1 a 1,0 s; daqui de fora a mesma consulta leva de 1,1 a 4,2 s. O
      tempo é do banco visto do servidor, não do cálculo. A renovação incremental (o ciclo buscar só o que chegou)
      ficou para depois de um dia de medição (`C:\GridcoAuto\tmp_sc\amostra_dia.py` guarda uma amostra a cada 30 min).
    - **Três correções de 19/11 (a varredura do ponto 5; Levi: "Corrigir, com teste primeiro"):** (1) **a hora do ponto
      não é convertida de novo** (`_TRK_MINS_MEMO`, limitado a 100 mil textos): a `_trk_mins` ainda era chamada 383 a
      431 mil vezes por usina, 16 a 18 por ponto; (2) **o "sem comunicação" é calculado uma vez por análise** (`semcom=`
      no `_trk_classifica_curso` e no `_trk_promove_semcom`; o `_trk_status_from_curva` e o `_pv_trk_refina_curva`
      passam o conjunto que já calcularam); (3) **a mediana da usina sai das linhas da 1ª consulta da curva** quando a
      usina inteira é pedida (a 2ª consulta, `_pg_str_med_usina`, levava de 0,65 a 4,7 s em produção; igual em 19
      usinas e 2 dias, soma a soma, `compara_mediana.py`). Com `?inv=`, a consulta de sempre, desde 28/12/2026 por meia
      hora (medida do PC, de 0,5 para 1,3 s; nenhuma tela pede assim ao banco). Em todas, a resposta é a
      mesma de antes (provado com a curva real, nas duas réguas). O resto da varredura (155 funções com chamada cara
      em laço) NÃO se mexe sem medição no servidor.
- **Os pedidos de 19/11 à tarde (Sala de controle), com o lado do Nexus feito à parte:**
  - **Cabeçalho fixo:** as abas (da usina e da visão geral) moram no `#abasFix`, fora do `#corpo` e acima do quadro das
    Falhas do mês, `position:sticky` no alto da coluna (`fixaAbas`, chamada no fim do `desenhar`, move o `.abas` que o
    desenho acabou de pôr no `#corpo`); a barra do dia das strings gruda logo abaixo (`top: var(--abasH)`).
  - **Criar OS no alto, ao lado do Prontuário** (desde 27/12/2026 os dois à direita do título, no `#acoesU`; `botaoCriarOS`,
    `criarOSTopo`, `acaoCriarOS`), no mesmo estilo
    (`btnl`); desde 27/12/2026 os dois ficam à direita do título da usina (`cabecalho`), fora da barra das abas. Age pela aba aberta: Strings → a OS de recomposição dos inversores marcados (a caixa ou o botão direito na
    linha; a linha fica verde, `.il.marc`); Trackers → a de tracker parado dos trackers separados com o botão direito
    (no cartão abaixo do gráfico ou nas tabelas "Agora" e "Quando parou", `MARCT`, `data-trkm`), com a observação da
    leitura de agora (`obsTracker`); ETM → direto a OS da estação (`osDaEstacao`); Abaixo dos demais → a OS de
    inspeção ("Inspeção Geral do Inversor") dos inversores separados com o botão direito (`MARCB`, `data-bxm`,
    `obsInspecao`). O botão da barra do dia das strings saiu. Trocar de usina limpa o que estava separado.
  - **A janela do OS Creator tinha 760 px desde sempre:** a regra `.modal>div` (mais específica) vencia o `.jan`. Agora
    `.modal>div.jan` com 96vw × 94vh (medido: 1536 × 846 numa tela de 1600 × 900). O Nexus aumenta a letra dentro.
  - **O login sem sair da Sala:** o `abreJanela` confere `/os/_nexus/sessao` antes de abrir o OS Creator (`sessaoDe`);
    caída, o cartão "Entrar no Fracttal" (`cartaoEntrar`) abre o login do Nexus numa janela pequena
    (`/entrar?next=/t/_janela/entrou`); a janela avisa `{gc: "nexus-entrou"}` e a OS abre de onde parou. Com o OS
    Creator já aberto, a tela de entrar do Nexus chama `window.gcSalaEntrar` em vez de tomar a janela. Sem resposta da
    conferência (a Sala fora do Nexus), segue. **Dois casos (achados no lado do Nexus, commit 405e0b16 de lá):** (a) quem
    entrou no Nexus pela Microsoft tem o `/os/_nexus/sessao` em `ok` mesmo sem o login do Fracttal no OS Creator; aí quem
    pede login é o `/os/login` do OS Creator, que agora fica DENTRO da janela (maior), quando o `next` traz `janela=1` e
    `origem=sala-de-controle`, e volta à criação; (b) o aviso `nexus-entrou` pode não chegar (o login pela Microsoft passa
    por outro domínio na janela à parte e o navegador pode cortar o `window.opener`): a Sala confere a sessão de novo quando
    a janela fecha (de segundo em segundo) ou quando volta ao foco com ela fechada (`conferirVolta`).
  - **A usina vai ao OS Creator como o Fracttal a chama (`usinaNoFracttal`, no `abreJanela`):** conferido em produção pelo
    chat do Nexus, a Sala mandava `usina=PEII` e o Fracttal tem "Axis - Petrolina 2 - PE"; o OS Creator só casa por igual
    ou contém e não escolhia cliente, usina nem ativo (também a SMP100, a Rio do Peixe I e II). Agora a Sala usa o mesmo
    de-para do Criar OS do Tempo real (`/api/os-creator/fractall-usinas`, a "Usina Fractall" do cadastro; conferido em
    produção para PEII, PEIII, SMP100, Taguaí, Rio do Peixe I e II, Marialva). Sem de-para, vai o nome da Sala, e o OS
    Creator diz no aviso do topo que não achou a usina (Nexus c3ce30e8).
  - **O de-para editável (`linhasDp`, `pedidoDp`, `salvarDp`):** o "Editar o de-para" põe a própria tabela em edição, só a da
    parte aberta (27/12/2026): o inversor do Fracttal (INVR), a cabine (CABN) e as strings esperadas. A base é o cadastro do Nexus
    (`/t/base/equipamentos/depara/estado`); grava pelo remendo do Modo de-para (`/salvar`, só administrador, o selo da
    usina), só o que mudou; campo vazio não apaga; o inversor sem o nome na fonte e a chave sem usina no Registro viram
    aviso (vão a Base › Equipamentos). O nome na fonte e o da plataforma não mudam por aqui (regra do Nexus). O editor
    de antes (a ligação da usina com a fonte) ficou no botão "Ligação com a fonte". Só nas usinas com a marca COS (API PV com logger); as outras da API PV continuam esperando
    a fonte até o detalhe do ciclo voltar (`PV_DET_CICLO`, montado só com cache). Prova: abrir uma usina da API PV com
    a marca COS e ver o quadro antes de a lista de inversores chegar. Trocar de usina sai da edição, e o que se digita vai
    para a memória na hora (o redesenho de 5 min apagava).
  - **17/11, 16h40:** vários dias de trackers são UM gráfico contínuo (`grafJunto`, `o.dias` no `linhas`: a data no
    eixo e na dica; o "lado a lado" da tarde virou uma coluna Y por dia e foi desfeito); a curva das fontes do SCADA
    da Grid e da SunOp vai **em fila** (`EM_FILA`, `FILA_CURVA`: a Corrente das strings pedia todos os inversores juntos
    e voltava 502), com uma nova tentativa; a Corrente das strings pinta também pelo que a curva do dia diz (sem
    corrente no dia = vermelho, abaixo da referência = laranja); as usinas da lateral saem **pela ordem das strings**
    (as que o acompanhamento não bate em cima, da maior para a menor; as que batem embaixo).
  - **17/11, tarde:** a observação da OS sai com o texto do Tempo real (`_osObs` do Monitoramento: "Strings 4, 7 e 9
    com corrente nula, verificar e normalizar", só as SEM CORRENTE de agora, sem as trancadas); a **Ocorrências não
    mostra string trancada** (a da leitura e a que acabou de ser trancada na tela, na hora); a Potência ganhou
    **Corrente das strings** (`correnteStrings`: um gráfico por inversor, um embaixo do outro, com a curva da aba
    Strings); e os **trackers de vários dias ficam lado a lado**, cada gráfico com o dia.
  - **Ocorrências em todas as fontes e o aviso da OS de string (30/11/2026; Levi: "eu quero essa parte de ocorrências
    em todas as fontes de dados [...] Tanto de tracker quanto de string"; "citou 5 [strings] e só uma segue parada. Aí
    tem que ter algum disclaimer").** A aba Ocorrências era só SCADA da Grid e Banco (`temOc`); agora vale para toda
    usina (a lista sai do pacote de falhas, de todas as fontes; o gráfico lê a curva só no clique). Embaixo de cada
    ocorrência de string, `avisoOs`: as OS de recomposição do mês do inversor (`D.osMes`, o `strings_os` do pacote, com
    as strings que a TAREFA daquele inversor cita) contra as strings dele paradas agora: cobre; cita string que já
    voltou; string parada fora de toda OS; concluída com a string ainda parada (vermelho); sem OS no mês. O inversor de
    dois níveis do Fracttal casa com o de um nível pelo último número (Aparecida 3: "1.3" = "3"). "Em verificação" no
    Fracttal já chega como concluída (`FRAC_WO_STATUS` 2 e 3). Prova: `tests/test_ocorrencias_todas_fontes_30_11.py`.
  - **No dia 1 a parada que vem do mês anterior segue em aberto (01/12/2026; Levi, na Jucurutu 1.2, Inversor 2.1, string
    23 a 0 A na aba Strings e "encerrada" nas Ocorrências: "Por qual motivo a ocorrência está encerrada?").** "Em aberto"
    = a parada seguia no último dia FECHADO do pacote do mês (`e.d1 >= ult`). No dia 1 o pacote só tem hoje, não havia
    dia fechado e tudo saía "encerrada" (887 de 887 às 10:45 de 01/12): a contagem de abertas zerava e a idade, as
    novidades e o sino do Nexus sumiam até o dia 2. Agora `ultimoFechado` (tela) e `sala_controle.ultimo_fechado` (sino),
    a mesma regra: o último dia do pacote antes de hoje; sem nenhum, ONTEM (que mora no pacote do mês anterior). O
    "encerrada" sem data é a parada que não seguia no último dia fechado e não tem `fim`. Prova:
    `tests/test_sala_ocorrencia_dia1_01_12.py`.
  - **Nova tentativa sozinha (17/11):** a leitura da usina que falha tenta mais uma vez, 1,5 s depois, antes de
    mostrar o erro (a Athon "recusa e depois carrega"; não reproduzido em quatro usinas medidas: 1,7 s e 0,3 s). Na
    API PV não há nova tentativa (a falha lá é o teto de espera da fonte).
  - **Trackers novos apontados (17/11):** abrir a aba marcava os novos como vistos e o aviso vermelho sumia sem dizer
    de quem falava; agora eles ficam guardados (`NOVT`) e a aba os lista no alto, marca na tabela e contorna no cartão.
    A dica do gráfico com mais de 60 séries sai em 4 colunas.
  - **A usina lê tudo ao mesmo tempo (17/11), e cada leitura mora no lugar dela (27/12/2026).** As strings (`D.drill`), os
    trackers (`TRKS`, por fonte e usina) e a estação (`ETMS`, por fonte) saem juntas, e cada aba desenha só com a dela. Os
    trackers já foram pedidos só depois das strings (medido na Santa Bárbara I: 2,1 s + 5,1 s em fila viraram 5,1 s no total) e,
    até 27/12, moravam dentro da leitura delas e caíam com ela: no domingo, com a SunOp pausada, a MAB100 tinha os 150 trackers
    lidos até as 17:45 e as abas Trackers e ETM diziam só "Sem leitura nova da fonte".
    - Cada aba diz só o que ela não leu (`naoLeu`: a pausa, ou o erro com o "Tentar de novo", que pede tudo o que falhou; com as
      strings pelo logger do COS, a API PV entra na conta, como no "Ler a API PV de novo").
    - **Só a Strings e a Conferir fontes esperam as strings (28/12/2026).** A tela tinha a lista das abas que NÃO precisavam
      delas, e cada aba nova nascia presa: as Ocorrências sumiam até 27/12, a Potência e o Abaixo dos demais até 28/12, com
      leitura própria e o aviso "Não consegui ler esta usina". Agora a lista é a das que precisam. Dentro da Potência, a
      Corrente das strings diz o que faltou a ela (`correnteStrings`), e o Excel leva o dia que está na tela: levava a última
      potência que chegou, da usina aberta antes ou de outro dia. Prova: `tests/test_abas_sem_as_strings_28_12.py`.
    - Os trackers são pedidos **sempre que a usina é lida** (abrir, "Tentar de novo", "Ler agora", a virada do dia, depois da OS).
      Com a usina aberta, são pedidos também uma vez por volta de 5 min, quando falharam ou quando, depois das 7h, ainda não há
      leitura de hoje (também na pausa). A lista vazia de antes das 7h é pedida mais uma vez com sol: na API PV a madrugada
      responde igual à usina sem tracker.
    - A releitura nunca troca a melhor pela pior (`trkVale`: de hoje, de outro dia, nenhuma), e a de outro dia sai com a data
      ("lido em 26/12 às 23:55"), nunca como se fosse de agora, na aba e no texto da OS. A hora que vem sem data vale o dia em
      que a tela leu. A lista vazia de antes das 7h diz "ainda não trouxe", e não que a usina não tem trackers.
    - A curva do gráfico (`lerTrk`) fica com a usina que a pediu: a que chegava atrasada entrava no gráfico da usina aberta agora.
      A primeira leitura de hoje pede a curva de novo, e a nova só troca a que havia se trouxer leitura. A que falhou diz o dia,
      e o "Tentar de novo", ou abrir a usina de novo, a pede; num período, os trackers desenhados são os do último dia que tem
      trackers (o que falhou não some com os dos outros), e sem curva nenhuma a conta "0 parado" não aparece.
    - Na virada do dia (`viraDia`), o gráfico em "hoje" segue o dia novo e a curva de ontem, lida pela metade, é lida de novo.
    - Sem leitura de hoje na fonte, o que o SCADA da Grid tem aparece embaixo, nas duas abas.
    - Fora da aba (a OS, o "Ligar" do chamado, a Potência), os trackers da usina saem de `trkU`.
    - Teste, com a página inteira no node: `tests/test_sala_trackers_sem_as_strings_27_12.py`.
  - **A linha de botões das Strings fica fixa (17/11):** presa no topo ao rolar (`.barrafix`), com o **Criar OS**
    dos inversores marcados (sem nenhum marcado, a tela diz como marcar; não escolhe por ninguém).
  - **"Strings fora" é a conta do Tempo real (17/11):** esperadas − ativas do inversor NA CONTA (`faltaDe`, a régua do
    `_resumoDrill` do Monitoramento), e não o estado de cada string: a SMP100 dizia "Cabine 6 · 12 strings fora" com os
    dois inversores em 18/18 e 17/17 (eram strings de corrente baixa, agora contadas à parte). **A usina aberta reconta
    a linha dela** (`recontaStrings`): a lateral e a aba passam a valer a soma das faltas dos inversores lidos agora
    (a SMP100 dizia 3 no resumo e 2 ao abrir); o resumo mais novo que a leitura da usina volta a valer. **Sem luz ela não
    reconta (28/12/2026):** o servidor marca `sem_luz` na linha (sol baixo no estado, ou a pouca luz da `rampa`), no rollup,
    na Entrada e nas partes, e a tela não soma na lista nem escreve strings fora na aba. À noite toda string lida está a
    zero: às 20:50 de 27/12, com muitas usinas abertas na mesma página, a lista dizia 1.492 strings fora, e 129 na volta
    seguinte. A aba Usina segue a mesma regra: de noite, cada inversor dizia "21 de 21" fora.
    Teste: `tests/test_status_sala_28_12.py`.
  - **Strings em cartão (17/11):** o número em cima e a corrente embaixo, SEMPRE, até na trancada (azul, borda
    tracejada, sem cadeado: "caso o técnico ligue a string numa trancada saberemos"). **A curva só abre no clique**:
    nenhum inversor abre o gráfico sozinho ao entrar na usina (a regra de 16/11 de abrir o 1º foi desfeita a pedido).
  - **Strings:** o acompanhamento saiu da usina e virou a coluna **Ac.** da lateral (o clique no número abre o campo;
    grava na mesma chave do Tempo real, `/api/state/tracking`; vale também para as strings com +2 h sem corrente no
    dia). Uma linha só de botões (dia, período solar, OS de performance, fechar as curvas, abrir as strings). O gráfico
    não tem mais a legenda das strings (elas estão embaixo, **com a corrente** quando o inversor está aberto); a legenda
    das cores fica dentro do gráfico.
  - **Potência** (`lerPotDia`, `POT`): um pedido por dia, até **5 dias** (De/Até), o dia inteiro por padrão, o POA/GHI
    do dia (hoje, o da estação; no banco, qualquer dia pelo `/api/pg/etm/chart`) e o botão **Correlação com trackers**,
    que abre embaixo de cada dia o ângulo dos trackers no mesmo eixo (`lerTrk`). **A Athon foi LIGADA em 17/11/2026**
    (Levi: "pode ligar a Athon na potência"; estava fora desde 13/10): `_pa_ler_sunop` lê a medida P de cada inversor
    no histórico da SunOp, 1 pedido da cota por usina e dia, com a pausa e o teto de sempre (a SunOp pausada vira "não
    respondeu" com o motivo, não "sem dado"); vale na Sala, no ··· do Tempo real e no relatório (um teste amarra os
    três). O gestor pelo Nexus não abre a SunOp, como a API PV. A Axis continua FORA, e a tela diz isso.
  - **A troca de dia no fim das curvas (05/12/2026, sugestão sc645fcf0d60 do Levi):** "uma seta para passar a data e
    um botão para selecionar o dia" no fim das páginas de curva dos inversores (vieram do Tempo real em 03/12). No fim
    da **Potência** e da **Corrente das strings** (`navDia`, `moverDia`): `‹ Dia anterior`, **Escolher o dia** (o campo
    de data, digitável; o botão abre o calendário e, dentro do Nexus, onde a moldura de outra origem recusa o
    `showPicker`, põe o cursor no campo) e `Próximo dia ›`. Com 2 a 5 dias na Potência, as setas andam o período inteiro
    ("5 dias antes"); a Potência não passa dos 45 dias, nada passa de hoje, e a seta do limite desliga. A Corrente das
    strings anda o dia final e segura a janela em até 5 dias. Depois da troca a tela volta ao topo do painel (debaixo das
    abas fixas), para não deixar a pessoa no meio do gráfico novo. Na aba Strings a barra fixa do dia ganhou `‹` e `›`
    em volta do campo. No celular (até 560 px) o campo fica em cima e as setas embaixo, lado a lado. Prova:
    `tests/test_sala_dia_e_periodo_05_12.py` (as setas rodam no node).
  - **Cores** (tokens `--c-ger`, `--c-poa`, `--c-ghi`, com par no tema claro): geração azul, **POA amarelo, GHI
    azul-violeta** (Levi, 26/11/2026: "POA eu quero amarelo, GHI eu quero azul"; o GHI fora do azul da geração para não
    se confundirem na Potência), na Potência e na ETM; por inversor as linhas são todas azuis e o mouse no nome destaca.
    A ETM ganhou o dia inteiro e o botão do período solar.
  - **Linhas finas** (26/11/2026, "mais finas para conseguir ver [...] bota ponto 1"): nos gráficos de strings, trackers
    e ETM toda linha tem 1 de espessura (`LARG_FINA` em `linhas()`), a destacada só pela cor; o mouse no nome engrossa a
    dele (3). A Potência passa `fino: false` e segue com as larguras de antes.
  - **Conferir fontes deixou de ser aba** ("Não faz sentido esse botão [...] O mínimo seria ter algum símbolo de aviso
    ao lado da UFV"). A tela confere sozinha (`calcDvg`, com a lista do COS relida a cada 5 min, um pedido) e põe o
    **!** ao lado da usina quando a fonte e o logger do COS discordam na QUANTIDADE de inversores ou na COMUNICAÇÃO
    (igual ou não é: sem limiar). O clique abre o lado a lado (o conteúdo da aba antiga). Só para a usina lida de outra
    API (a regra do COS). Não compara potência nem inversores ligados: as duas fontes não dizem isso do mesmo jeito.
    **A fonte sem comunicação com o logger do COS lendo não ganha o !** (10/12/2026, as Guatambu da API PV: "já está
    pintado em lilás; seria uma redundância"). Desde 18/12/2026 essa usina nem fica lilás: a cor é a do logger (`via_cos`,
    ver "O COS pelo servidor"), e o lilás sobra para quando o logger também não lê. O ! fica para a quantidade e para a
    fonte lendo com o logger mudo; o "a fonte está sem comunicação e o logger do COS está lendo" vai para o lado a lado
    (`DVGI`, faixa "Comunicação:"), também na usina pintada pelo COS (`euSem` conta o `u.vc`). No mesmo dia o selo
    "COS" ao lado do nome virou um **traço fino** azul (`.cosm`, 2 px, a dica e o `aria-label` seguem): "esse selo causa
    muita poluição visual". Prova: `tests/test_sala_sem_redundancia_cos_10_12.py` (roda o `calcDvg` no node).
  - **De-para real, por parte** (`/api/sala/depara?usina=<usina física>`, da mesma carga do
    `/api/admin/de-para/cadastro`: só leitura, tudo da memória do servidor). Serve para responder "esta usina está ligada à
    fonte?" e mostrar o que o cadastro diz de cada inversor dela (na fonte, na plataforma, no Fracttal, cabine, strings
    esperadas, kWp) ao lado do estado dele na leitura aberta. O caso (Levi, 27/12/2026, na Santo Antônio da Platina 1):
    "mostrou que está sendo uma parte sem leitura, uma parte que está lendo [...] O 1 parece que não tem ligação, é isso?".
    As duas estavam ligadas e gerando: a rota responde pela usina FÍSICA (duas chaves, com os mesmos INVERSOR01 a
    INVERSOR20 na fonte) e a leitura é a da planta aberta, então metade da tabela dizia "sem leitura agora" sempre (1.705
    inversores em 101 das 208 telas daquele dia, mesmo com todos lendo).
    - **A ligação tem uma regra só**, `_dp_plantas_das_chaves` (a do editor da administração, `_dp_ligacoes`): a rota a
      devolve em cada chave (`plantas: [{fonte, id, usina}]`) e a tela não a refaz. A Sala lê também a Axis do
      scadaGridco (`_axs_cache`), que o editor não lê: sem ela a PEIII e a Ponto Belo sairiam como "falta ligar".
    - **Cada chave é uma de cinco** (`partesDp`): `esta` (a planta aberta: a tabela é só dela), `outra` (tem linha na Sala:
      botão "Abrir o de-para dela"), `junto` (a parte somada na linha de outra, sem linha dela), `sem_ligacao` e
      `nao_conferida`. "Falta ligar" só se afirma com a tabela da fonte na memória (`fontes_lidas`; a da Thopen pede a
      API PV E o banco); sem ela a tela diz que não deu para conferir. A planta sem ligação sai pela parte de mesmo nome,
      dita assim: antes o "INVERSOR01" cru casava nas duas partes e as 40 linhas diziam "lendo", justo quando faltava ligar.
    - **A marca é o estado do inversor** (`estadoDp`, com as palavras da aba Strings), nunca um "lendo" só porque ele veio
      na resposta: a API PV manda também o que não leu hoje.
    - **A hora é a da leitura, não a da resposta** (`lidaEm`, `marcaCalados`, `quandoLeu`): o banco e a SolarEdge respondem na
      hora com o valor de horas atrás, e "20 de 20 com leitura às 18:20" escondia o inversor calado desde as 10:26. Passou do
      que a fonte costuma levar (`LEITURA_VALE_MIN`), a tela diz "sem leitura desde 10:26" e ele sai da conta. A releitura
      que falha é dita, com a hora da que vale.
    - **Editar usa o MESMO recorte da tela**: o campo casa com a linha pelo índice (`data-k`), e cortar só o desenho
      gravaria no inversor errado (o 3º da Platina 2 era o 23º da lista das duas).
    - **Frescor**: o de-para vale 2 min (`DP_VALE_MS`). Depois de salvar, a plataforma só vê o valor novo quando relê o
      cadastro (a cópia dela vale 60 s e o vigia passa de minuto em minuto): a tela relê na hora, aos 70 e aos 130 s, e diz
      se a tabela ainda é a de antes (`valeuDp`; a cabine volta da rota com outro nome, e o sinal dela é o `carregado_em`
      ter mudado). `conferido_em` é a última conferência com o Nexus; `carregado_em`, a última vez que algo mudou. A leitura
      dos inversores com mais de 15 min é pedida de novo ao ABRIR a aba; com ela aberta, só nas fontes que o servidor
      responde da memória (API PV e banco da Thopen), porque a SolarEdge e a SunOp têm cota.
    - Prova: `tests/test_sala_depara_por_parte_27_12.py` (a rota com o app e a tela no node, com a Platina de 27/12).
  - **PR do mês e geração contra a meta ao lado do nome** (`prDoMes`): os números da aba Geração e PR; a usina é a soma
    dos inversores pela mesma conta, feita no servidor (`_inv_historico` → `da_usina`). A geração do mês é lida quando
    a usina abre. **Geração e PR leem dos BDs do banco** (BD_Thopen, com o BD_Performance de reserva), pela
    tabela pronta do mês.
  - **Ocorrências** (aba nova, só nas usinas do SCADA da Grid e do banco): cada string sem corrente e cada tracker
    parado do pacote de falhas do mês, em lista (quando, equipamento, o que foi, até quando, perda); o que começou até
    **10 min** depois do PRIMEIRO do grupo fica na mesma linha (`OC_TOL_MIN`, não em cadeia). O clique abre o gráfico (a
    curva das strings do inversor no dia, as da ocorrência em vermelho; o ângulo dos trackers com o alvo). **Criar OS**
    direto: strings pelo fluxo de sempre (marca os inversores e consulta o Fracttal); trackers abrem o OS Creator com a
    frase "verificacao de tracker parado" e um ativo por tracker (não provado com o Fracttal de verdade).
  - **Comentários:** data, nome em negrito, texto. O comentário automático da OS é o OS Creator quem grava (o link leva
    a chave da conversa, `comentario`); a Sala relê a conversa quando a OS sai (e de novo em 5 s).
  - **Tema claro:** a grade e as linhas neutras do gráfico, a janela, os botões, as marcas de string e as caixas
    flutuantes ganharam o par claro (antes só os tokens trocavam, e o que era cor fixa do navy ficava ilegível).
  - A análise das requisições (o que o COS faz, o que medimos, o que falta): `docs/sala-de-controle-requisicoes.md`.
- **"Em tratamento" da estação:** não existe no Tempo real (o `/api/etm/ticket` de antes não é usado pela tela nova);
  o botão do mockup não foi feito.

**Strings em furto (10/12/2026).** Levi: "ao clicar com o botão direito em cima da string, ficasse com uma borda
tracejada em laranja. E aí vai ser para contar as strings em furto, tá certo? Que aí eu vou ter uma noção desse
acompanhamento desses furtos." É uma MARCA de quem acompanha: não tranca, não tira a string da conta de strings fora e
não mexe em alarme (por isso a rota não invalida cache nenhum).

- **Onde mora:** `strings_furto` no estado da plataforma (`ufv_state.json`), com a chave da trava
  (`plant_id|inv_id|string`) e `{usina, fonte, inversor, string, por, em}`. A regra é `sala_controle.furto_marcar`: a 1ª
  marca fica (quem e quando; marcar de novo não a troca) e o pedido sem planta, inversor ou string, ou com `|`, é
  recusado antes de mexer em qualquer coisa.
- **Rota:** `/api/state/string-furto`. O POST marca ou desmarca (`furto` true/false) e devolve o total marcado; o GET
  devolve só as marcas, e é ele que a Sala lê a cada volta de 5 min (o `/api/state` inteiro tinha 516 KB em produção em
  10/12). Quem marcou fica no estado e no log `logs/strings_furto.log`; **a tela não recebe quem marcou**
  (`furto_para_tela`, a regra dos comentários de 03/11), nem pelo `/api/state`. Gestor e chave de leitura veem e não marcam.
- **Na tela:** o botão direito NA STRING (aba Strings da usina) marca e desmarca, sem confirmação (o mesmo clique
  desfaz); a marca aparece na hora e volta atrás se o servidor recusar. No resto da linha o botão direito segue
  separando o inversor para a OS. O chip ganha `.st.furto` (borda tracejada laranja por fora, `outline`, para a cor do
  estado continuar à vista), a linha do inversor diz "N em furto", a legenda diz quantas na usina, e a visão geral (aba
  Strings) ganha a seção fechada **Strings em furto** com o total, por usina, o inversor, as strings e desde quando
  (`furtoResumo`, respeita a fonte escolhida). Sem marca nenhuma a seção não aparece.
- **Prova:** `tests/test_sala_furto_e_sal_energia_10_12.py` (a regra, a rota, o botão direito rodando no `node` com o
  servidor recusando, e a sintaxe do script inteiro da tela no `node --check`). **Não visto na tela de verdade.**

**Sal Energia fora da Sala (10/12/2026).** Levi: "Pode remover as usinas da Sal Energia da sala de controle". As cinco
(Aquiraz 1 e 2, Cascavel, Quixadá 1 e 2) são Modbus sem leitura no scadaGridco: em 10/12 estavam as cinco em "Sem
comunicação", sem inversor e sem linha no pacote de falhas. `FORA_DA_SALA` (no `sala_controle.html`) tira a fonte da
lista (`naSala`) e as linhas do cliente no pacote de falhas. **Só a Sala esconde**: a fonte, as rotas `/api/salenergia/*`,
a Entrada e o Tempo real seguem como estão; a volta é tirar a fonte da lista.

**Chamados de tracker na aba Trackers (08/12/2026).** Levi: "ao abrir o gráfico de trackers abaixo dos gráficos ter a
lista de chamados de trackers abertos para aquela usina de forma que seja possível relacionar um chamado a um tracker e a
linha do tracker ficar em azul" ("é a linha no gráfico"). Regra pura em `sala_chamados.py`, rota `/api/sala/chamados-trk`.
- **De onde vem:** o livro `nexus_chamados · fato_chamado` (o Acompanhamento de chamados do Nexus), o MESMO leitor do
  Diagnóstico (`_dtr_chamados_livro`, cópia de 10 min); nenhuma chamada ao Fracttal. Aberto = `aberto` ou `verificacao`;
  de tracker = componente com Tracker/TCU/NCU/RSU OU código com ETKR/TCU/NCU/RSU (a OS 17307 veio com o componente "Sem
  OS de abertura"). O `CAB_CHAMADO` do `diag_tratamento` ganhou `status` e `status_por` (o Nexus já publicava; a lista
  mostra de quem o chamado espera). Em 08/12: 169 abertos em 50 usinas.
- **De que usina:** o código exato de um tracker da usina no de-para; senão o site do Fracttal (`_frac_fractall_map` pelo
  nome físico e pelo nome do cadastro, e a "UFV Fracttal" do de-para) ou o code-base ("ALT100" de "ALT100-ETKR5.101")
  igual ao dos códigos da usina. O código exato de OUTRA usina do de-para fica fora mesmo com o site igual: Altair 1 a 5
  dividem o site e o code-base.
- **Ligação automática:** a tela manda os ids dos trackers (`ids`, os do gráfico e os da leitura de agora); o servidor acha
  o código de cada um pela régua do Criar OS de tracker (`_falhas_os_trk_par`, sem chute) e liga o chamado do mesmo
  código. O código que o de-para conhece mas a fonte não lista hoje sai como "TRKn no de-para, fora do gráfico".
- **Ligação manual:** o resto (o ETKR1 da estrutura, RSU, NCU, código fora do de-para) se liga no campo digitável (nome
  ou só o número, vários por vírgula); grava em `sala_chamados_trk.json` (`_p_dado`) por `fonte|plant_id` e OS, com
  quem e quando. POST só com o `grava` do `gcEu` (gestor e chave de leitura só leem).
- **O nº da OS abre o Raio X da OS de Garantias noutra aba (17/12/2026)**, não o card do OS Creator (Levi: "clicar na OS,
  vai abrir uma aba do raio-x da OS da parte de garantia de chamados [...] Não inicie o card da OS"). O `link` do
  `sala_chamados.py` é `/t/engenharia/equipe/os/<nº>?de=garantias`, a mesma regra do Prontuário do Nexus (a parada do COS
  abre o card; o chamado, o Raio X); o `?de=garantias` dá a volta para Garantias e os blocos do chamado na página.
- **Na tela:** a linha do tracker ligado fica AZUL (`COR_CH`), desenhada por cima das outras (fina como toda linha, a
  regra de 26/11; o mouse engrossa), a borda do cartão azul (a cor
  do texto segue a situação), a legenda "Com chamado" filtra, a contagem soma "N com chamado", a dica da linha diz a
  situação e a OS, o "Agora" troca o "sem OS nem ticket" pela etiqueta do chamado; passar o mouse no tracker da lista
  acende a linha. A resposta chega pelo `redesenhar` (quem digita no Ligar não perde o texto).
- **A lista = uma tabela no estilo da "Parados agora"** (09/12/2026, Levi: "Quero no mesmo estilo da planilha trackers
  parados agora, mesma fonte [...] Ao invés de colocar informações com menos contraste abaixo coloque uma coluna de
  Fabricante e outra de quando"): `<table class="cht">` com OS, Ativo (o componente na dica), Fabricante, Local da falha
  (10/12, abaixo), Situação, Aberto há, Aberto em e Tracker; nada de texto miúdo embaixo da linha. Borda da esquerda AZUL com tracker e AMARELA sem (esses
  primeiro); só Situação e Tracker quebram linha. O resumo "N com tracker · N sem tracker" segue no título.
- **O seletor do padrão Grid** (Levi: "a lista aparece em um padrão todo feio"): o `<datalist>` nativo saiu. O campo de
  ligar abre a lista própria `#esclista` (fixa, acima ou abaixo do campo, navy, setas e Enter): na linha do chamado
  lista os trackers da usina (o número exato primeiro, depois os PARADOS, depois a ordem natural, com a etiqueta da
  situação e da OS); na linha do tracker parado lista os chamados abertos (filtra por OS, código, fabricante e status).
  Digitável sempre (a regra de ouro): o que não está na lista se liga digitando.
- **Coluna "Local da falha" (10/12/2026)**, Levi: "abaixo fica os trackers em chamados. E aí eu queria que criasse uma
  nova coluna com os motivos. Então, que é o local da falha". O dado é do Nexus, e a plataforma só lê e mostra: as
  colunas `local_falha` e `local_falha_por` do mesmo livro (no FIM do `CAB_CHAMADO`, cópia do dono em
  `diag_tratamento.py`; a leitura é por nome, e a cópia em disco de antes, com 16 valores, só fica sem o local até a
  próxima leitura). `local_falha` = o que alguém escolheu na tela de Garantias do Nexus (um ou mais de uma lista
  fechada, juntos por " + ") ou a carga do levantamento de 10/12 (a sugestão pela nota, gravada em lote);
  `local_falha_por` diz qual (`tela` ou `levantamento`) e vai na dica da célula. **Sem escolha é traço**: o componente
  da marca não entra no lugar (153 dos 173 dizem só "Tracker" ou "Estrutura Trackers"). Medido no livro em 10/12: 129
  dos 173 chamados de tracker em aberto com o local (TCU 91, Motor / atuador 20, RSU 5, NCU 4, TCU + Motor 3,
  Estrutura 3, Bateria, Placa de comunicação e Fonte 1 cada); os 44 vazios se preenchem na tela de Garantias do Nexus.
  O local também entra na dica do chamado na coluna Chamado dos "Parados agora". Prova:
  `tests/test_sala_chamados_local_falha_10_12.py` (a regra, a rota, a cópia antiga e a tabela no `node`).
- **"Parados agora" ganhou duas colunas** (Levi: "quero duas colunas, quando parou e uma coluna para linkar com um
  tracker de chamado"): **Parou em** (`lerParou` → `/api/trackers/parado-desde`, o mesmo motor da data da OS e do
  `desde` do App; sem ele, a parada aberta do mês em `D.trkRows`, e a que começa no dia 01 diz "antes de dd/mm", que é o
  corte do mês e não a hora em que parou) e **Chamado** (a OS ligada, ou o campo que liga um chamado aberto a este
  tracker, gravando na mesma ligação manual).
- **Prova:** `tests/test_sala_chamados_trk_08_12.py` (regra pura, ligações, rota com o livro e o de-para dublados, 403 de
  quem só lê).

**Feed de Ocorrências na visão geral (08/12/2026).** Levi, em Todas as fontes: "quero um consolidado das ocorrências /
Necessário pode filtrar usina, período, quando volta tá com data mas sem horário de retorno, demorando para fazer leitura
da curva [...] sinalizar quando teve OS ou não [...] ver o card da OS. Precisa ser mais responsivo e direto"; e, vendo a
proposta: "Tava agrupando por usina e isso estava atrapalhando [...] Deixa por notificação mesmo e por data [...] as
próprias ocorrências já vão ser esse histórico". A aba **Ocorrências** é a PRIMEIRA da visão geral (o número é o das que
começaram hoje no recorte); a de cada usina continua dentro da usina.
- **A linha:** uma por ocorrência, a régua das Ocorrências da usina (`ocorrenciasDe`: o que caiu até 10 min depois do
  primeiro), de todas as usinas do recorte da lateral, a mais nova em cima, separada por dia ("Hoje · seg 08/12"). A
  usina em duas fontes entra uma vez, pela fonte dona das linhas do pacote (`donoDe`). Sai do pacote de falhas que a tela
  já tem: nada é lido para montar. `ocorrenciasDe(u, dd)` usa um índice por pacote (`ocIx`): varrer todas as chaves do
  `D.eps` para cada usina custava usinas × chaves. 50 por vez, "Mostrar mais".
- **Filtros** (os do Levi, 09/12/2026: "de período, de quando parou, filtro de usina, quando foi em todas as fontes,
  filtro se é tracker, se é string, filtro do tamanho das perdas, filtro do que tem OS do que não tem"): usina e fonte
  digitáveis (parte do nome, sem acento; a regra de ouro de 25/11) com a lista da casa (`#esclista`, as escolhas `fu` e
  `ff` do `escOpcoes`, com o número de ocorrências do mês ao lado; a fonte só aparece em Todas as fontes); "Parou de …
  até …" (o dia em que a ocorrência começou); "Perda a partir de N kWh" (a perda da linha); e, em botões lado a lado
  (`.fseg`, um clique, sem `<select>`), tipo, situação, com/sem OS e o mês (os meses anteriores leem o pacote daquele
  mês e montam pela mesma `montar`; "em aberto" vira "seguia no fim do mês"). Os digitados (`FF_VIVO`: usina, fonte,
  perda) refazem a lista a cada letra e devolvem o cursor (o `redesenhar` não desenha com a pessoa digitando).
- **A hora da volta:** o registro de trackers guarda os DIAS parados; quando o tracker sai da classe "parado" o
  `falhas_job` fecha com `fim_txt=dia` (2.113 das 2.909 paradas de tracker fechadas em dezembro, até 08/12: 905 "saiu",
  831 "voltou e parou de novo", 377 "hora não registrada"; as strings sempre têm hora). A tela tira a hora da curva do
  dia da volta (`horaGiro`: a 1ª leitura das 05h às 19h que se afasta 3° ou mais da primeira do dia), lida só quando a
  pessoa passa o mouse ou abre a linha; mostra "~HH:MM" com a faixa na dica, ou "sem hora na curva". Vale também na aba
  Ocorrências da usina, que passou a usar o mesmo gráfico (`grafOcorr`, com a curva do dia da volta quando é outro dia).
  Não se mexeu no `falhas_job`: para a hora ir ao pacote ele teria de ler a curva de cada parada (API PV com cota).
- **Mais rápido:** o mouse parado 300 ms na linha (do feed ou da aba da usina) já pede a curva (`ocPrepara`); a curva dos
  trackers de qualquer usina fica em `TRKF` (16 dias de usina; a da aba Trackers guarda uma usina só); a curva por string
  precisa da leitura da usina (`quandoUsina`, sem abri-la).
- **A usina que não respondeu é pedida uma vez por volta de 5 min, ou no "Tentar de novo" (28/12/2026, `podeLer`).** Até 27/12 a
  linha aberta via que a leitura faltava e pedia outra vez a cada desenho: 61 pedidos por minuto, sem parar. Sem isso, sobrou o
  mouse: 20 linhas da mesma usina num minuto eram 60 pedidos à fonte que não respondia, e a linha aberta nunca mais tentava.
  Onde há cota (`RELE_COM_COTA`) só o botão pede; na pausa e na usina que a fonte deixou de listar, nem ele aparece: a resposta
  seria a mesma. A curva do dia que falhou só volta no botão (dia passado gasta cota). O que o feed lê sozinho e falhou
  (`DESC`, `FEEDVIN`, as provas do `_sala_prova.html`) também espera a volta; era de minuto em minuto. **Leitura nova numa
  tela que se redesenha segue a regra: a falha fica anotada, e quem pede de novo é a volta ou a pessoa, nunca o desenho.**
  Prova: `tests/test_sala_pedidos_sem_fim_28_12.py`.
- **OS sem Fracttal** (`osDaOc`, a regra 1.7 da aba Strings e trackers): strings, as OS de recomposição do inversor no mês
  (`strings_os` do pacote) que não citam só outras strings e não foram concluídas antes da parada, mais o vínculo gravado
  (`/api/painel/falhas/vinculos`, o da tela e o automático; os eps guardam `f` e `pid` para casar); trackers, o chamado em
  aberto ligado ao tracker e o vínculo gravado. A rota `/api/sala/chamados-trk/todas?mes=` roda a regra da aba Trackers
  de uma vez para todas as usinas com tracker no pacote (os nomes do pacote são os do Criar OS de tracker); guarda 2 min
  por mês, pacote e leitura do livro, e a ligação manual nova limpa. A ligação manual gravada como `semp|pid` ou
  `alveslima|pid` vale para a linha `pv` do pacote (`_SALA_CH_DA_FONTE`). O que é igual para todas as usinas (os códigos
  do de-para inteiro e o mapa de sites do Fracttal) sai do laço: medido na bancada, 87 usinas em 0,74 s (o primeiro
  rascunho, com os dois dentro do laço, passava de minutos); a resposta traz `usinas` e `calculado_em_s`. Enquanto as
  fontes chegam a etiqueta é "…", nunca "sem OS"; sem o livro de chamados (`chamados_ok: false`) o tracker sem vínculo
  mostra "OS ?", não "sem OS". A volta de 5 min relê as duas fontes sem apagar o que a tela tem (a etiqueta não pisca).
- **O cartão da OS:** o clique na etiqueta abre embaixo da linha o que se sabe (OS, situação, evento, strings citadas,
  origem; do chamado, código, de quem espera e há quantos dias) e o botão "Ler no Fracttal"/"Procurar no Fracttal", que
  chama `/api/painel/falhas/os` só para os inversores (até 3) ou trackers (até 4) daquela ocorrência.
- **Lista | Cards (09/12/2026).** Levi: "a planilha que a gente tem hoje de ocorrências, ela já é muito boa. Eu só
  incluiria filtros [...] Eu só incluiria agora a visão dos cards". Em Cards, um card por dia do mês (o mais novo à
  esquerda, com parados, em desvio, strings, inversores e a perda; sem KPI grande: "se tá pensando em colocar esses KPIs
  gigantes, aí já pode esquecer") e, clicando no dia, o **Kanban do dia** em 4 colunas: trackers parados, trackers em
  desvio (com o tempo somado, a barra 06–18 h e a marca do pulo), strings fora (um card por inversor, a hora da 1ª) e
  inversores desligados (as OS de inversor da Disponibilidade por OS do pacote, `D.dispOss`; a perda da OS fica fora do
  total do dia, que é a soma de parados, desvios e strings). Os filtros da lista valem nos cards, menos o de OS (o
  aviso diz). Monta tudo no navegador (`kbModelo`, guardado por filtro e pacote): o pacote que a tela já tem e os desvios
  do worker (`/api/painel/falhas/desvios`, lidos só ao abrir os cards e relidos quando o pacote muda).
  A **régua dos trackers** é a do gráfico (o esboço 2, `docs/mockups/ocorrencias-kanban/`): congelou e RETOMOU no dia =
  desvio; não retomou = parado. A "volta" seguida de nova parada em até 20 min (`KB_PULO`, `falhas_job.PULO_MAX_MIN`) é
  **pulo de ângulo**, a mesma parada (Levi: "ele inverte o ângulo e continua parado. E aí você diz que ele voltou e depois
  que ele parou de novo"; na curva do banco próprio, 01 a 08/12/2026, 283 de 291 dessas voltas eram o tracker parado em
  outro ângulo). **Desde 19/12/2026 os cards não reclassificam** (seção "Ocorrências confiáveis"): toda linha de parada do
  pacote é PARADO em cada dia dela, e o desvio de um tracker-dia parado (coluna `classe` dos desvios) não entra no atraso
  severo. O que segue neste parágrafo vale só para o pacote de antes da régua (sem `regua_ocorr`): a parada do pacote que
  voltou no mesmo dia, ou que parou MENOS de 4 h até o fim do dia e amanheceu
  girando, vira desvio; a de vários dias, a em aberto e a crônica seguem parado. **O desvio longo é parado (10/12/2026,
  Levi: "Se ele continuou como parado muda para parado"):** parou 4 h ou mais (`KB_LONGO`, o mesmo número do
  `falhas_job.DESVIO_LONGO_MIN`), foi até o fim do dia e amanheceu girando = parado, com o motivo escrito no card. A volta que virou o dia ("voltou em DD e parou de novo
  às HH") fica com a etiqueta "Volta a conferir" (sem a curva não se sabe se andou de manhã: das 149 conferidas no banco
  próprio, 101 não tinham andado). "Recorrente" = desvio em 3 dias ou mais do período (limitação física, batente,
  calibração). O card de desvio é por usina, **planta** e tracker (o "TRK2" das plantas da Mandaguaçu somava 37 h num card
  só, na bancada).
  **A coluna de inversores liga com a ocorrência do COS (10/12/2026**, Levi: "na coluna de desligados, liga com a
  ocorrência do COS. Então, procurar a usina do Fracttal junto com o ativo. Se tiver ocorrência, a gente linka [...] De
  desligamento. Religamento."; sobre o inversor desligado sem OS: "Não tem problema, é só para saber se está desligado
  mesmo"). Não há detecção de inversor sem OS: cada OS de inversor leva a ocorrência da Ronda COS dela. Quem liga é o
  worker ao montar o índice da Disponibilidade (`_disp_ligar_cos` → `disponibilidade.ligar_cos`, com as linhas do livro
  `nexus_cos_normalizacoes` que a conta acabou de ler, normalizadas e abertas, sem leitura nova): primeiro pelo nº da OS
  escrito na ocorrência (ou nas relacionadas; a da Thopen É a ocorrência); a OS que não achou procura pelo ativo do
  Fracttal (o código leva a usina; o cliente na frente não separa, `_mesmo_ativo`) em ocorrência SEM nº de OS, de parada
  (`DESLIGAMENTO_*` e `COS_TIPOS_PARADA`) e com o período cruzando o da OS. A normalização desfeita fica fora. O campo
  `cos` vai em cada OS do índice e do pacote (`_falhas_disp_mes`): lista = o livro foi lido (vazia = "Sem ocorrência no
  COS" no card); `None` = índice de antes do campo, e o card não diz nada. O link (`kbCos`) abre o Console do COS no
  Nexus com a ocorrência (`/t/cos/console?registro=`, pela base do `nexusBaseDp`); fora do Nexus fica só o texto. A
  ocorrência da Thopen sem OS (folio negativo) não mostra "OS". Prova com o livro real e o índice guardado no PC:
  novembro, 146 das 152 OS de inversor ligadas pelo nº (6 sem: Marabá 2, Elias Fausto 1); dezembro (dias 1 e 2), 25 de
  28; pelo ativo, 1 OS em novembro. `tests/test_cos_ligado_as_os_10_12.py` e os `test_card_de_inversor_*`.
  **Os desvios no worker** (`falhas_job.desvios_do_dia`, chamado no laço dos trackers): nos dias que o gráfico NÃO deu como
  parado (nem sem comunicação, que atravessa antes), as ocorrências da régua do registro, com o pulo juntado, só as de 30
  min ou mais na janela de sol ("a gente só vai para desvio severo"), com a perda pela conta das paradas (kWp do tracker ×
  geração do dia × horas ÷ horas de sol × (1 − cos desvio)) e o grau do gráfico (médio abaixo de 15°, 15,5° na Thopen,
  dentro das transições; sem ângulo = sem referência). Congelou 90 min ou mais, pulou de ângulo e não voltou até as 18:00
  = `parado` (Aparecida 3, trackers 21, 24 e 25 em 08/12/2026: o gráfico os dava como severo por causa do pulo). Sem pulo,
  congelou 4 h ou mais e não voltou até as 18:00 (hoje, até agora) = `parado` também (`DESVIO_LONGO_MIN`, 10/12/2026); o
  card separa os dois pelo pulo. Com menos de 4 h, ou tendo retomado no dia, segue desvio. Uma linha
  por ocorrência (`DESVIOS_COLS`); o `_falhas_publicar` tira a lista do pacote e grava `falhas_desvios_AAAA-MM.json` à
  parte (a Sala lê o pacote a cada volta; ~1.100 linhas por dia, ~140 KB por dia sem gzip). Prova: o registro do PC de
  01 e 02/12, 2.192 linhas em 0,7 s (com o desvio longo, de 10/12: 1.645 severos, 390 médios, 88 sem referência e 69 parados,
  27 de pulo e 42 de desvio longo, que levam 2.522 kWh do desvio para o parado; 14 dos 42 sem referência de ângulo, a
  frota parada junto; antes eram 1.673, 390, 102 e 27); no Banco em
  01/12, 122 de 127 trackers com a mesma contagem do esboço (a diferença é sem comunicação, que a regra tira). Testes:
  `tests/test_falhas_desvios_trk_09_12.py` e `tests/test_sala_ocorrencias_cards_09_12.py`.
- **Criar OS:** trackers abrem o OS Creator direto (`osDosTrackers`); strings abrem a usina na aba Ocorrências com a linha
  aberta e o Criar OS dos inversores dela (o modal precisa da usina selecionada).
- **O sino** passou a listar por notificação (a ocorrência que tem algo novo, a mais nova em cima, até 15), com o fim
  "Ver todas as ocorrências" que leva ao feed em Todas as fontes; o clique abre exatamente os inversores e trackers
  daquela notificação (`data-nl`).
- **Nome do tracker:** `trkRot` põe "Tracker" na frente só do número; o nome que a fonte já manda ("TRK69", "Tracker 5")
  fica como veio (antes saía "Tracker TRK69").
- **Prova:** `tests/test_sala_ocorrencias_feed_08_12.py` (a rota em lote com o livro e o de-para dublados, a ligação
  manual pela chave da Sala, a memória e a limpeza; `horaGiro` e `osDaOc` rodados no node; a aba na frente e o sino).
  Na bancada (09/12, pacote de dez de produção): a rota em lote bateu com a rota por usina nas 87 usinas com tracker
  (mesma máquina, 0 diferença); contra a produção, 78 iguais e 9 sub-usinas da API PV (Brodowski, Mandaguaçu, Diamantino
  ...) sem vínculo só na bancada, que não tem o registro de trackers (`_trk_eventos`, o nome de cadastro do plant_id).
  Santo Inácio XII, Tracker 24: parou 07/12 14:30, o pacote fechou em "08/12" e a curva deu "~05:20"; Tracker 21 voltou
  06/12 "~15:46". O sino abre exatamente os inversores da notificação (Elias Fausto, 1.9 e 3.1).

**Cadastro incompleto não é ocorrência (12/12/2026).** Levi, pedindo a revisão das Ocorrências: "Se os dados são
confiáveis, se não tem nenhum dado que fica se repetindo ali diariamente"; e, vendo o resultado, "Sim, começa". O caso: a
Monte Aprazível (API PV 18746473) entrou na régua em 10/12 sem o número de strings dos inversores no cadastro. A fonte
manda 32 entradas por inversor, só 6 ou 7 têm string, e sem o número a régua não separa entrada vazia de string parada
(regra de 24/09): 255 "strings sem corrente" em 10 inversores e 18.734 kWh de perda que não existe (o tempo real dizia 0).
No pacote de dezembro, 774 das 972 strings em aberto eram disso (as outras: Caroá e Aparecida do Taboado, "sem kWp").
- **A regra:** o episódio e a linha de string que o `falhas_job.perda_seg` marca com `sem kWp` (usina e inversor fora do
  cadastro) ou `strings esperadas ausentes (20)` (sem o número de strings) saem da Sala inteira e vão para uma lista
  própria, por inversor. A marca é do inversor: no pacote de 12/12 eram 37 inversores, nenhum com episódio dos dois tipos.
- **Onde:** na tela, `separaCadastro` tira do pacote dentro da `montar`, depois do nome da planta e do `FORA_DA_SALA` e
  ANTES de qualquer conta; por isso feed, cards, aba Ocorrências da usina, "O que olhar primeiro", "Há quanto tempo as
  strings estão paradas", o total de strings fora do dia e a perda já não as veem. O que saiu fica em `D.cad` e aparece
  numa linha do cabeçalho do feed (`cadNota`: um botão; a tabela por inversor, com o que falta e desde quando, só abre no
  clique; a linha abre o De-para da usina). Só as usinas do recorte da lateral. No servidor, a gêmea é
  `sala_controle.cadastro_incompleto`, usada no sino (`novas_por_usina`) e no aviso do tempo real
  (`ocorrencias_de_hoje`). Mudou o texto da marca no `falhas_job`, mudam as duas (o teste prende as três).
- **O que NÃO muda:** o pacote de falhas, a aba Strings e trackers, o BD e a régua seguem iguais (lá a linha continua, com
  a marca); o "sem corrente agora" da usina vem da leitura da fonte, não do pacote. Tracker não entra (a marca `sem kWp`
  do tracker é outra conta). Usina fora da Sala (Caroá, sem cliente) não aparece na lista, como já não aparecia no feed.
- **O conserto do dado é o cadastro:** preenchido o número de strings (ou o inversor) no Nexus, a régua deixa de pôr a
  marca e o inversor volta às ocorrências sozinho. Em quanto tempo o cadastro novo chega à régua não foi medido.
- **Medido no pacote real de 12/12 14:08 (a `montar` antiga e a nova, no node):** linhas do feed 1.492 → 1.489 (as 255
  da Monte Aprazível caíam juntas em 3 linhas); strings em aberto nas usinas da Sala 688 → 417; "há quanto tempo paradas"
  1.191 strings em 142 inversores → 417 em 105; perda de strings no mês 165.466 → 146.732 kWh; strings fora no último dia
  1.102 → 328. A lista: Monte Aprazível 10 inversores (255) e Aparecida do Taboado 2 (16).
- **Prova:** `tests/test_sala_cadastro_incompleto_12_12.py` (a regra no servidor, o sino, o aviso, a `separaCadastro` e a
  `montar` inteira no node, a nota no cabeçalho).

**Reincidência num caso só: o bloco Recorrentes das Ocorrências (13/12/2026).** Levi, pedindo a revisão das
Ocorrências (12/12): "se não tem nenhum dado que fica se repetindo ali diariamente. E aí a gente poderia unificar"; e,
visto o esboço com o dado real (`docs/mockups/ocorrencias-reincidencia`, duas variantes e três cortes): "A, corte de 5
dias". O caso: no pacote de 13/12 14:07, das 1.593 linhas do feed 710 só tinham equipamento que para e volta quase todo
dia (Aparecida 3: 38 trackers nos 13 dias do mês; Xavantina 1: 11 strings em 11 dias), cada dia uma linha nova.
- **A regra:** o equipamento (a string do inversor, o tracker) que aparece em **5 ou mais DIAS do mês** (`REC_DIAS`) numa
  linha do feed é recorrente; o dia é o do INÍCIO da parada, e 5 paradas em 4 dias não contam. A linha sai da lista só
  quando TODO o equipamento dela é recorrente; a mista fica inteira e diz quantos são ("· 8 recorrentes"). Os recorrentes
  viram **um caso por usina**, no bloco acima da lista: trackers, strings, a régua dos dias do mês (cinza = parou; vermelho
  só no último, quando segue parado), parados agora, última parada, perda no mês e a OS. O caso abre os equipamentos; o
  equipamento leva à aba da usina (Trackers, ou Strings no inversor dele), que é onde ficam a curva e a OS.
- **A OS do caso** é a do equipamento recorrente (o `eq` que a `osDaOc` devolve: o tracker, ou o inversor com a string
  citada), mesmo quando ela está numa linha mista (Aparecida 3: a OS 17610 numa linha de 34 trackers, 24 recorrentes). A
  do tracker novo que só caiu junto e a de string que cita outra string do inversor não são do caso.
- **Onde:** só na tela, `recModelo` (da lista da `feedTodas`: `fica`, `dob`, `casos`; guardado por lista, refeito quando
  ela muda), `recCasos` (os filtros do feed valem: usina, fonte, tipo, período em que parou, situação, OS e perda, esta a
  do mês) e `recBloco`. A lista é `feedFiltra(rm.fica)` e o número da aba Ocorrências é o das linhas de hoje que ficaram.
- **O que NÃO muda:** os cards, o sino e o aviso do tempo real (`novas_por_usina`, `ocorrencias_de_hoje`), a aba
  Ocorrências da usina, as Falhas do mês, o pacote e a régua. Lá a parada do recorrente segue uma por dia.
- **Medido (13/12 14:07, usinas da Sala):** 1.593 linhas → 883 na lista (ontem 119 → 61; hoje 48 → 28) e 46 casos com
  367 equipamentos (329 trackers e 38 strings), 192 parados agora, 94.910 kWh no mês, 4 usinas com OS; 263 das 883 linhas
  são mistas. Os mesmos números do esboço (feitos à parte). A conta leva 8 ms.
- **Prova:** `tests/test_sala_recorrentes_13_12.py` (as regras no node e a ligação na tela).

**Frota parada = uma linha da usina, com a perda marcada como estimada (14/12/2026).** Item 4 da revisão das
Ocorrências (Levi, 14/12: "Sim, item 4"). O caso: no pacote de 14/12 00:21, 2.151 das 5.740 paradas de tracker (158 MWh
de 434) eram de dia em que a frota parou junta (SMP100 em 01/12: 88 trackers às 06:36), e cada tracker era uma linha
ou um pedaço de linha; 2.130 tinham a perda pelo fator fixo de 25%, sem ângulo, misturada às medidas.
- **A régua diz o dia** (`falhas_job.montar`): o pacote ganhou `trackers.frota_parada` = `[{dia, fonte, plant_id, usina,
  cliente, parados, frota}]`, uma entrada por planta e dia em que os parados (sem contar o sem comunicação) chegam a
  `FRAC_FROTA_PARADA` (metade) da frota do cadastro ou vista no registro: o MESMO conjunto `coletiva` que já tirava os
  desvios do dia da perda. A marca da linha ("maioria da frota parada") diz só que o episódio passou por ALGUM dia
  assim, não diz qual: por isso a lista. Pacote de mês antigo, sem a chave, fica como era.
- **A tela junta** (`ocorrenciasDe`): o tracker cuja parada COMEÇA num dia de frota parada da planta dele vai para a
  linha da frota daquela usina e dia ("Frota parada: 15 de 23 trackers no dia · 13 seguem parados"), fora da regra dos
  10 min (a frota para em horas diferentes: Sarandi 08/12 às 06:20, 08:10 e 10:40). Quem só ATRAVESSOU o dia (parou
  antes) fica na linha dele; string nunca entra. Usina de duas plantas soma parados e frota das plantas.
- **Perda estimada:** `≈` antes do kWh quando há parte pelo fator fixo (marca "sem ângulo (fator 25%)"), na linha da
  frota e em qualquer outra, com a dica dizendo quanto ("toda ela" ou "X kWh dela"). O total não muda.
- **Recorrentes:** a frota parada é UM equipamento do caso (`tp: "f"`, chave `usina|f|frota`): entra com 5 dias de
  frota parada no mês, a coluna Trackers diz "frota" ou "frota + N", e a OS do caso vale pelas linhas dela.
- **O que NÃO muda:** a régua, a perda, o workbook, os cards, o sino e as Falhas do mês; `ocEquip`, `ocOque` e `ocPerda`
  passaram a servir também a aba Ocorrências da usina (as cópias locais saíram).
- **O rótulo conta TRACKER, não parada:** no dia da frota o mesmo tracker para, volta e para de novo (Barretos em
  13/12: 46 paradas de 39 trackers), e a linha dizia "46 trackers" ao lado de "39 de 63". `ocEquip` e o sino contam os
  trackers distintos; as paradas e a perda seguem todas na linha.
- **Planta que a Sala divide em duas usinas** (Barretos, 297415): a linha de cada usina traz os trackers dela, e os
  números da frota ("39 de 63") são os da planta inteira, que é como a régua conta.
- **Medido no ar (1º pacote da régua nova, 14/12 02:26, usinas da Sala; a tela de antes e a de depois sobre o mesmo
  pacote):** `frota_parada` com 128 plantas-dia em 18 usinas, nenhuma fora da regra; linhas 1.690 → 1.559, eventos de
  tracker 5.324 = 5.324 e de string 1.126 = 1.126, perda 568.016 = 568.016 kWh; 84 linhas de frota em 23 usinas (95.843
  kWh); 109.156 kWh marcados como estimados em 127 linhas; na lista 876 → 859; equipamentos recorrentes 390 → 232
  (trackers 348 → 182, strings 42 = 42); casos 47 = 47 (8 com a frota), com OS 4 → 6; ontem 145 → 126 linhas. Em
  nenhuma planta-dia os trackers distintos da linha passam dos parados da régua.
- **Prova:** `tests/test_sala_frota_parada_14_12.py` (no node e a ligação na tela) e `tests/test_falhas_job.py`
  (`test_o_pacote_diz_em_que_dia_a_frota_parou_junta`).

**Trackers da GreenYellow e da Apolo no registro de ocorrências (14/12/2026).** Item 5 da mesma revisão: a lateral
mostrava tracker parado delas no tempo real e nenhum chegava às Ocorrências. Causa: as duas fontes do scadaGridco
montavam a aba e nunca gravavam no registro (`trk_eventos.json`), e a régua nem as tinha em `FONTES_TRK`.
- **Quem grava:** o WORKER, na montagem da aba (`_build_sg_trk_payload` → `_sg_trackers_analise(registra=True)` →
  `_sg_trk_registra`), com a MESMA curva que a aba acabou de ler: nenhum pedido a mais ao supervisório. O dia que a
  tela pede e o processo web não gravam. Usina sem curva não registra (a entrada vazia fecharia as paradas abertas).
- **Sem recoleta dos dias de antes:** o registro delas começa em 14/12/2026. Encher os 45 dias do `/historico` seriam
  centenas de pedidos pesados na fila de uma chamada por vez do servidor que opera as usinas; fica de fora de propósito.
- **Nome e chave:** o `id` do `scadagridco.FONTES` e o nome da usina na Sala (o das strings). A Cedro 1 e a Cedro 2
  (uma usina e uma NCU no supervisório, 68 trackers) ficam na chave e no nome da **Cedro 1**, como na aba.
- **O que o dado real mostrou (curvas de 11 a 13/12, simuladas no motor e na régua):** os "parados" da lateral são
  tracker SEM COMUNICAÇÃO (Castelo do Piauí 94 a 98 dos 128, Demerval Lobão 25, Gravatá II os 48): a régua não faz
  deles parada nem perda nem dia de frota parada (regra de 01/10/2026); vão para `trackers.sem_comunicacao` (172). Em
  3 dias não saiu NENHUMA parada dessas 7 usinas; Cedro e Macaíba têm só desvio (40 a 85 por dia). Parada só de quem
  fala e não gira. Potência do tracker: a típica da carteira (não há quantidade de trackers no cadastro delas).
- **Efeito colateral aceito:** com o registro, a regra do "parado do dia anterior" (`_trk_parados_antes`) passa a valer
  para essas usinas na aba, como nas outras fontes.
- **Prova:** `tests/test_sg_trk_registro_14_12.py`.

**Sem comunicação, Desconsiderar e OS nas Ocorrências (14/12/2026).** Levi, 14/12: "os trackers sem comunicação tem
que estar ali [...] tem que ter a opção da pessoa desconsiderar ocorrência, que aí a gente vai usar para os cálculos de
relatório, e também a opção da pessoa ligar a um OS [...] ter essas ligações de OS também automático. Então, tá tendo
uma ocorrência, eu criei um OS de recomposição de string, de tracker parado, já vai ligar direto".
- **Tracker sem comunicação é ocorrência** (`ocorrenciasDe`): uma linha por usina e DIA em que os trackers ficaram mudos
  (`trackers.sem_comunicacao` do pacote; chave `dia|semcom`, `sc: [{id, de, ate, dias, segue}]`), sem perda ("—": a régua
  não calcula perda de quem não fala), fora dos Recorrentes e sem Desconsiderar (não há chave nem conta de onde tirar).
  A linha aberta mostra a tabela dos trackers; filtro próprio "Sem comunicação" (`tipo: "c"`). O registro guarda o DIA,
  não a hora: a linha diz "desde hoje / há N dias", nunca horas. A lista do pacote é a dos mudos que a régua contaria
  como parados; quem também tem parada em aberto aparece nas duas linhas (113 dos 320 no pacote de 14/12 10:02).
- **`segue`** (`falhas_job`): o item do `sem_comunicacao` diz se o tracker ainda estava mudo no ÚLTIMO dia que o registro
  CLASSIFICOU a planta dele (`ult_cls`). Comparar com hoje daria "voltou" para todos toda manhã, antes da 1ª leitura do
  dia. Pacote de antes, sem a marca: a tela usa `ate >=` o último dia do período (`scSegue`).
- **Desconsiderar na linha:** botão ao lado do Criar OS, pela rota de sempre (`/api/painel/falhas/desconsiderar`, lotes
  de 60 = `FALHAS_DESC_LOTE_MAX`); a linha some na hora (`DESC`, lido de `/desconsideradas`) e a conta do mês se refaz
  na volta seguinte do pacote. "Desconsideradas: N" acima da lista abre a tabela com Devolver. **Só no mês corrente**: o
  worker não remonta mês fechado (`_falhas_meses_a_montar`), então o botão não aparece nele. Sem campo de motivo.
- **OS de tracker sozinha:** a varredura da Disponibilidade publica `os_tracker` (`_falhas_os_tracker`: OS não cancelada
  em ativo com ETKR) e o pacote ganha `trackers_os` (`_falhas_trk_os_pacote`: a OS ligada ao tracker pelo "Code Fracttal"
  do de-para, a régua do Criar OS, sem chute; `None` = a varredura ainda não publicou). A tela mostra a OS no cartão
  (`osDaOc`), sem gravar nada, quando: o evento é de até 7 dias antes do início DE VERDADE da parada (`desde`, quando vem
  do mês anterior) até a volta; **ou a OS segue aberta e o tracker segue parado** (a OS de tracker vive semanas:
  verificação, inspeção, acompanhamento de chamado. Sete Lagoas Tracker 1.58: parado desde 07/11 com a OS 17480 em
  andamento desde 25/10; só pela janela, 2 das 5 paradas da amostra real ganhavam OS). Vale também para a linha de sem
  comunicação. `OS_TRK_DIAS_ANTES` (tela) = `DIAS_ANTES_OS` (servidor): o teste cobra os dois iguais.
- **O automático do tracker GRAVA no livro** (`falhas_vinculos.automaticos_trk`, mesma regra da tela; origem "auto"):
  nasceu a seco às 11:36 de 14/12 e o Levi mandou ligar às 14:16, depois de ver o número ("ligue agora").
  `FALHAS_VINCULO_AUTO_TRK=0` volta ao seco numa máquina (o worker só diz no log quantas ligaria). Vínculo errado se
  desliga na tela ("Desligar" grava `desvincular` e o automático não o refaz); o livro nunca se apaga. As strings seguem
  como eram (automático de 30/11, ligado).
- **Ligar e desligar à mão, no cartão da OS:** o número digitado liga a OS a TODOS os equipamentos da linha (origem
  "forcado"); "Ligar" na OS achada no Fracttal (origem "tela"); "Desligar" grava `desvincular` e a OS do índice não
  volta (a leitura dos vínculos devolve `desligados`). O POST aceita `itens` (até `FALHAS_VINC_LOTE_MAX` = 200).
- **Atraso do automático:** até ~1 h entre criar a OS e ela aparecer (varredura de 30 min + pacote de 30 min). Ligar na
  hora pelo aviso de OS criada ficou de fora (formato do aviso não confirmado).
- **O que NÃO muda:** a régua, a perda, o workbook e as Falhas do mês. Os cards (kanban) leem o pacote direto: a
  desconsiderada só some deles na volta seguinte do pacote. A aba Ocorrências da usina ganhou só a linha dos mudos.
- **Medido na bancada** (tela real, pacote de produção de 14/12 10:02, OS reais de 4 trackers lidas no Fracttal): 320
  trackers mudos em 45 usinas viram 72 linhas; com o filtro "Sem comunicação", 85 ocorrências de 1.662, 44 em aberto.
- **Medido no ar** (fa2f4a6, no ar 14/12 11:36; 1º pacote do worker novo, 12:08): `trackers_os` com 259 linhas, 237 OS
  de 132 trackers em 42 usinas (176 concluídas, 83 em andamento). O automático A SECO ligaria 109 vínculos (88 OS, 86
  paradas, 31 plantas; 65 de OS em andamento e 44 de concluída dentro da janela; 33 dos 109 só pela regra da OS aberta);
  47 das 775 paradas em aberto ganham OS. Brodowski sozinha leva 28. Sem comunicação: 461 trackers em 47 usinas, 73
  linhas, 353 seguem mudos (Castelo do Piauí 86 e Gravatá II 48 entraram com o 1º dia classificado delas). Era a
  medida antes de ligar a gravação.
- **Medido depois de ligar** (c931766; a produção rodava o 44655e6, que o contém, desde 15:05; 1º pacote, 15:53): o
  worker gravou às 15:58 os mesmos 109 vínculos do seco (origem "auto"; 88 OS, 86 paradas, 31 plantas). O livro foi de
  56 para 165 vigentes, 0 desligados, nenhuma chave repetida.
- **Prova:** `tests/test_sala_oc_semcom_desc_os_14_12.py` (no node e a ligação na tela), `tests/test_oc_os_de_tracker_14_12.py`
  (índice, pacote, automático, `desligados`) e `tests/test_falhas_trk_semcom.py` (`segue`).

**O que o Monitoramento do COS lê (16/11/2026, noite).** Levi: "A lista de usinas do Monitoramento do COS [...] puxe a
lista". O Monitoramento do COS NÃO lê a API do scadaGridco (a da Automação, 21 usinas): lê a Ronda COS (as usinas com
logger e as do SunOP), pelo Andamento, com uma chave de máquina que só o servidor do Nexus tem. A LISTA, desde 18/12/2026,
a Sala lê da plataforma (`/api/sala/cos/retrato`, o retrato que o Nexus empurra e que o servidor usa na cor; ver "O COS
pelo servidor") e, sem retrato de até 10 min, do Nexus pela mesma origem (`/t/performance/sala-de-controle/cos/usinas`, no
"Raio-x" da visão geral); os inversores de agora do logger seguem só do Nexus (`/cos/inversores`, 30 s de cópia). No
Conferir fontes, quando a API do SCADA
não tem a usina (ou não deu para ligar), entra o logger do COS: ligado pelo nome do inversor quando é o mesmo dos dois
lados, senão pela ordem com a mesma quantidade, senão sem par. **Não vi a resposta de verdade** (a chave não está neste
PC): a tela foi provada com uma resposta de mentira no formato que o código do Nexus mostra (`cos/monitoramento._linha`
e `static/cos/inversores.js`); conferir no 1º uso real.

**A ordem das fontes (regra do Levi, 16/11/2026, noite):** "a API do COS só substitui o que não temos ou o que é por
uma API diferente da API do SCADA Grid". A API do SCADA da Grid (scadaGridco) vem primeiro. O COS (a Ronda COS) só entra
(1) para a usina que ela não tem e (2) como segunda leitura da usina que o Tempo real lê de OUTRA API (API PV, banco da
Thopen, SolarEdge, Owen). A usina que o Tempo real já lê da API do SCADA da Grid (GreenYellow, Sal Energia, Apolo e a
Axis pelo supervisório, `axisscada`) não é conferida: nem com o COS, nem com o próprio SCADA (`ja_e_scada`; até esta
correção a Marialva, a PE II, a PE III e a Ponto Belo saíam "conferidas" contra a própria leitura). Na lista do COS do
raio-x só aparece o que ele acrescenta ("única leitura" ou "segunda leitura"); o resto fica numa linha embaixo. SunOP dos
dois lados sai como "mesma fonte".

**O deploy no meio do dia (lição de 16/11/2026).** Cada push reinicia a plataforma e a coleta recomeça a frio: a 1ª
tabela da API PV depois da largada leva de 13 a 23 min com o servidor livre (medido em 22/09) e, enquanto isso, tudo
responde devagar (a Geração do mês levou 212 s 17 min depois de um reinício; assentado, 0,4 s). Em 16/11 foram SEIS
reinícios entre 13:59 e 17:14 (cinco desta frente) e a tabela da Thopen · API PV ficou parada em 14:40 a tarde toda,
com 58 de 64 usinas "sem comunicação". Regra: juntar as mudanças e subir UMA vez, de preferência fora do período
solar; documentação e teste sozinhos não sobem no meio do dia.

**Armadilhas.** (1) Toda leitura tem espera limitada (`pega`, AbortController) e a falha é dita na tela com "Tentar de
novo". (2) Rota que falha NÃO pode ser pedida de novo dentro do desenho: na prova de 16/11 a aba ETM da visão geral
redesenhava, pedia outra vez e travou o navegador; cada fonte é pedida uma vez por volta, e só a releitura de 5 min tenta de novo.
(3) A classe `acao` é a COR do número do cartão; a barra de Criar OS é `div.acao` (esconder `.acao` sumia com os números).
(4) O template foi GERADO do mockup por um script na 1ª entrega; daqui em diante se edita no template.
(5) O que NÃO é o coração da usina não pode segurar a abertura dela: as OS de performance dependem do Fracttal e chegam
depois (na prova de 16/11 cada abertura esperava 30 s por elas); a Geração e o De-para abrem com a usina ainda sendo lida.
(6) A releitura de 5 min usa `redesenhar()`, que não atropela quem está digitando (o comentário) nem o editor do de-para.
(7) Cada leitura sob demanda (geração, potência, disponibilidade, SCADA, abaixo) marca a própria falha e só o clique em
"Tentar de novo" pede outra vez: a lição da armadilha (2).
(8) **O inversor da OS de performance** (`invDaOs`, 25/11/2026): vale o "[Inversor N.M]" da descrição (o que o OS Creator
escreve) e, sem ele, o ATIVO da linha (`sub`, o `items_log_description`), só se for um inversor da usina. Caso: a OS 19786
da PEIII é UMA OS com os Inversores 1.1, 1.5 e 1.7 e a descrição só "Recomposição de String"; a ferramenta não aparecia em
nenhum dos três (88 das 186 linhas abertas no Fracttal naquele dia traziam o inversor só no ativo). O ativo fora do
cadastro (a Barretos numera 1.21-1.40 no Fracttal) fica sem inversor, nunca no errado. O cabeçalho conta e mostra cada
OS uma vez, com os inversores juntos (`osAgrupadas`: "19786 (1.1, 1.5, 1.7)"); antes contava linhas. Prova:
`tests/test_sala_os_do_inversor.py` (as duas funções no node).

**Como provar.** `tests/test_sala_de_controle.py` (a rota, as rotas lidas, nada embutido, quem grava, a confirmação da
trava e o log, as rotas do acompanhamento e do comentário, a OS só no clique e num link só, o escondido, a espera
limitada, a falha sem laço, e da entrega 3: nada escondido, o abaixo lido do Nexus, a idade e o visto na montagem, o
sino por usina, as rotas `/api/sala/*` e o que o gestor alcança) e `tests/test_sala_controle_regras.py` (a regra pura:
a idade real, o visto, a usina do SCADA, o Excel). A prova local que lê do servidor e segura os POST: 16/11. Na tela: `/painel/sala-de-controle`; os números do alto são os dos cartões da Entrada
do Tempo real. Prova de 16/11 com as respostas reais das rotas (fonte Thopen · Banco de dados): 144 strings sem
acompanhamento de 183, 667 trackers sem OS de 876; a Ipixuna 1 abre com 9 inversores, a curva de 12 strings do Inversor
1.6 e a curva de 41 trackers. **No ar desde 16/11 15:02** e no menu do Nexus (Performance > Sala de controle, 17ª tela do
mapa da porta única, Nexus `d3f5813e`); quem a vê se marca em Base > Acessos. Conferido no servidor: a Entrada dava 190
strings sem acompanhamento de 223 e 608 trackers sem OS de 779, e uma usina de cada fonte gratuita abriu pela rota da tela
(banco 0,2 s; Axis 0,5 s; SolarEdge 16,7 s; GreenYellow, Sal e Apolo em até 1,6 s). As cinco usinas da 2C estavam sem
comunicação e as rotas `/api/owen/*` delas passaram de 60 s (504): a tela diz "Não consegui ler esta usina", como manda a
armadilha (1). API PV e SunOp não foram abertas na conferência (fonte paga).

## Mural da Sala de controle: todas as perdas, em energia (22/12/2026)

**Para que serve.** Levi: "quero um mural de ocorrências na parte de Sala de controle para eu poder analisar todas as
perdas. Começa com gráficos e vai aprofundando"; com o esboço na mão (`docs/mockups/mural-de-perdas-22-12/`, só local):
"gostei do esboço, pega os desligamentos das ocorrências mesmo" e "quero poder filtrar os tipos de perda". É a 2ª aba da
visão geral da Sala, depois do Resumo do dia (25/12/2026).

**Onde mora.** `mural_perdas.py` (a conta, pura), `_mural_*` no `app.py` (quem lê e grava, tudo no worker), a rota
`GET /api/painel/falhas/mural?mes=` e `templates/_sala_mural.html` (a tela, incluída no fim da `sala_controle.html`: usa
as funções da Sala, CSS com `m-`, atributos `data-m...`; não vai para `/static`, que sob o Nexus é o do Nexus). Com
`&usina=<nome>` (repetível, 27/12/2026) a rota devolve só as quedas daquela usina, para o mural da ficha.

**De onde vem** (nada novo nas fontes): trackers parados, desvios e strings = o pacote do mês da aba Falhas; desligamentos
= as ocorrências do COS (`fato_normalizacao` + abertas), as mesmas linhas da Disponibilidade; rendimento = a geração
diária que o pacote já lê. Arquivos do worker: `mural_cos_{mes}` (sai com a Disponibilidade), `mural_rend_{mes}` (sai com
o pacote) e `mural_{mes}` (o que a tela lê). `_mural_em_dia` refaz o mês quando uma das fontes muda, no máximo a cada
10 min (~2 s por mês). Começa em 10/2026 (`MURAL_COS_DESDE`): antes disso o livro do COS não existe.

**As regras da conta, e o porquê:**
- **Desligamento em ENERGIA**, não em potência x horas: kWp x rendimento x parte da usina x parte do sol coberta. A
  Disponibilidade mede kWp x horas (1 MWp o dia todo = 12 MWh); somar isso à perda de tracker e string, que já é energia,
  dava 8,2 GWh onde eram 2,7. **Os dois números não se comparam, e nenhum está errado.**
- **Nada conta duas vezes:** com a usina desligada, o tracker, o desvio e a string perdem na proporção do que sobrou
  ligado (`tirado` guarda quanto saiu); e a usina não perde num dia mais do que geraria nele.
- **Rendimento da própria usina** (mediana dos dias com menos de 0,5 h de parada, com 5 dias ou mais); sem isso, a mediana
  da frota no dia e a linha ganha "≈". O dia da parada não serve: rendeu menos por causa dela.
- **Toda usina pelo COS** (`calcular(..., cos_todos=True)`): só o Mural usa; a Disponibilidade segue só com a Thopen pelo
  COS. A OS de desligamento sem ocorrência **não conta** (Araputanga, quase toda a Ibirapuã II) e fica em "Fora da
  conta", com a ocorrência de usina que não está na aba Equipamentos. A ocorrência sem `usina_id` entra pelo código do
  cadastro (`usinas_por_codigo`: a Gravatá II vinha "APOL-GVT200" sem ligação e sumia com 156 MWh).
- Só dia fechado: hoje entra amanhã. Fora: cadastro incompleto e Sal Energia, como na Sala. Desvio: só severo e médio.

**A tela.** Todo número é uma soma de `f` (ocorrência x dia x kWh) no recorte. Tipo de perda, Usina e Cliente são
digitáveis (lista própria, nunca `<datalist>`); o de Tipo marca vários e segue aberto, e o cartão marca o tipo inteiro.
Aprofunda: frota > usina > equipamento > ocorrência (as horas fora em cada dia, a curva do dia pelo `grafOcorr` da aba
Ocorrências, abrir a usina naquele dia, Criar OS, a ocorrência do COS). A usina de várias plantas repete o nome do
tracker (a Barretos, em 55): o rótulo diz a planta. O nome do inversor na fonte pode vir minúsculo ("inversor 4.3"):
`nomeInv` acha o da fonte. A releitura de 5 min não redesenha o Mural, só a ocorrência aberta.

**Como provar.** `tests/test_mural_perdas_22_12.py`. Com dado real (01/10 a 21/12): trackers, strings e desvios do Mural +
`tirado` = a soma do pacote nos três meses; dezembro = 3,46 GWh (desligamentos 2,39, trackers 0,72, strings 0,28, desvio
0,07). Contra a geração medida, só 85 dos 1.717 MWh de desligamento com medição caem em dia em que a usina gerou bem mais
do que a parada permitiria (a maior: Canarana 1, 15 e 17/12): é registro do COS a conferir, o Mural não corrige sozinho.

## O PR do mês por inversor: a tabela pronta e a parte da usina física (27/12/2026)

**Para que serve.** Levi: "Esse PR está demorando muito para calcular. Ele está calculando em tempo real, é isso?
Poderia ter uma tabela que reiniciasse todo dia, já calculando esse PR, os dados que chegam. [...] Eu tentei no caso de
Santo Antônio da Platina e não carregou PR, é porque não tem ETM. Se não tiver, aí já avisa logo. Não deixa a pessoa
esperando." `/api/<fonte>/inversores/historico/<pid>?usina=&mes=` levava de 3 a 30 s (212 s depois de um reinício);
agora a resposta já está calculada em disco.

**De onde vem o dado.** Só dos BDs do banco (BD_Thopen para a Thopen, com o BD_Performance de reserva; as demais,
BD_Performance) e do cadastro em memória. Nenhum pedido a fonte: até 27/12 abrir uma usina montava o PR de hoje da frota
inteira (na Athon, pela SunOp, paga) só para saber nome e kWp. O dia em curso fica fora; a tela junta o de hoje à parte.
Não é base nova (decisão de 08/09/2026): apagada a pasta, tudo se refaz dos BDs.

**A tabela** (`pr_do_mes.py`; em `app.py`, "A tabela pronta do PR do mês"). Um arquivo por usina e mês,
`cache_pr_dia/AAAA-MM/<fonte>_<pid>_<nome>.json.gz`: a 1ª linha é a ficha (versão dos BDs, dia, cadastro, regra da
conta), a 2ª é a resposta. A rota lê a memória, depois o disco, e só então calcula. A que ficou para trás responde na
hora com o `montado_em` dela e `refazendo: true`, e se refaz por trás, uma vez só. O web pergunta a versão dos BDs ao
banco de 10 em 10 min, sem baixar nada. `force=1` recalcula. **Mudou a conta do `_inv_historico`? Some 1 em
`_PR_MES_REGRA`**, senão os meses fechados ficam com o número antigo. Ficam 13 meses em disco.

**Quem prepara.** O worker, no `_ai_prepara_loop`, logo depois da Análise de inversores (`_pr_mes_passada`): todas as
usinas da Sala e as partes (240), mês corrente e o anterior se faltar, só fora das 06 às 18 h, com uma leitura de cada
BD. De dia há uma exceção: o dia anterior ainda não entrou na tabela e o BD já o tem (o fechamento das 23:30 leva até 6
h); vale também para a pasta vazia. Num PC: 480 tabelas em 37 s, 240 na noite seguinte em 19 s, memória igual antes e
depois. Para saber se rodou: `logs/pr_do_mes.log` e `cache_pr_dia/passada.json`.

**As regras, e o caso que criou cada uma:**
- **A parte é o NOME, não o id.** A Sala abre "Santo Antônio da Platina 2" e as bases são da física "Santo Antonio do
  Platina": pela parte vinham 10 dias sem PR, e a física tinha 26 dias e PR 69,2%. A física usa o id da pior parte dela,
  por isso o id não decide (só quando a Sala põe " · <id>" no nome).
- **A parte leva os inversores dela ou nada, nunca a usina inteira.** Primeiro os do cadastro da planta; sem nenhum
  igual, os do bloco do nome. A Pacaembu 1.2 (2.1 a 2.4 no cadastro, 1.1 a 1.6 na aba) fica vazia, com o motivo escrito.
- **Potência e metas da parte são a fração dela no kWp da física.** Com a meta toda, metade dos inversores pareceria ir
  a metade da meta. A soma das partes fecha com a física.
- **O kWp de cada inversor da usina em partes é o do cadastro** (`_inv_kwp_da_fisica`), na escala da potência da usina, para o PR
  da usina inteira não mudar. O denominador é o cadastro TODO, com a irmã que não leu dentro: antes a potência era dividida em
  partes iguais entre quem apareceu na aba, e a parte muda dava o kWp dela às outras (Areia Branca 1.1, 621,7 em vez de 532,2 kWp,
  PR 68,6 em vez de 80,1%; Embu Guaçu 3, 80,4 em vez de 92,8%). Nas 210 tabelas de dezembro, 117 ficaram iguais e nenhuma perdeu
  número. Sem o kWp de todos no cadastro, vale a conta de antes.
- **`pot_inversores` = {inversor: kWp} vai sempre**, com ou sem dia fechado: no dia 1 do mês a ficha não tinha a potência de
  ninguém, e o PR e o kWh/kWp de hoje sumiam.
- **A passada da manhã é por BD.** Atrasado só o BD_Thopen, refazem-se só as tabelas que saem dele: a comparação era uma só, e as
  240 se refaziam por causa de uma base.
- **Mês fora de 2020-01 até 31 dias à frente é recusado** (400): a data digitada pela metade pedia os meses de 1903 para cá.
- **O nome entra na chave da memória e do arquivo.** Só com o id, quem pedia a Altair recebia a Altair 2, e a Lyon, a
  Sol Maior GD V (5 de 126 respostas colhidas da produção em 27/12).
- **Parada o mês todo com sol medido é PR 0, não "sem PR"** (Segredo 1.3, 1.4 e 1.5).
- **Leitura que falhou não vira tabela**, nem a conta feita com o cadastro vazio (25 e 26/08/2026). Processo que subiu
  sem as metas (02/09/2026) não cobre a tabela de quem as tem.
- **A aba é achada também pela grafia tolerante** (Demerval Lobao = "Demerval Lobão"; Areia Branca = Pacaembu no
  BD_Thopen).

No PC a pasta fica no TEMP, fora do OneDrive (`_p_cache_do_dia`).

**Para a tela.** `n_dias` 0: mostrar o `motivo`. `sem_ipoa`: há geração e não há PR. `usina_base` diz de que usina
física saiu a base. `fechado_ate` é o último dia com geração, ou com zero e sol medido.

**Como provar.** `tests/test_pr_do_mes_27_12.py`. Mudou a conta? Guarde antes as respostas da rota e compare número a
número depois, por inversor e dia: em 27/12 foram 126 de produção (157.870 números iguais) e 240 da conta antiga, e
nenhuma usina inteira perdeu número.

## A ficha da usina: aba Usina, Geração e PR do mês, mural da usina (27/12/2026)

**Para que serve.** Levi: "O que eu sinto falta também é ter uma aba escrito usina. Que aí vai dar um resumo da usina em si
[...] quantas strings esperadas, quantas estão fora, os trackers, ter a curva da usina [...] em comparação com a
irradiância [...] em vez de alarmes a gente pode colocar as ocorrências. Pela última ocorrência. E aí ser tipo o mural da
usina"; "geração e PR mostrar sempre o mês acumulado. E tem um botão de hoje e escolher período"; "Se não tiver [estação],
aí já avisa logo. Não deixa a pessoa esperando". **Usina** é a 1ª aba e a que abre no clique (quem aponta um inversor, um
tracker ou a estação segue abrindo a aba do problema). Criar OS e Prontuário ficam ao lado do título; a "Falhas do mês" saiu
da ficha (era a Ocorrências mais velha) e segue na visão geral, com o período livre e o Excel.

**Onde mora.** `templates/_sala_usina.html`, incluída no fim da `sala_controle.html`: `USINA` (a aba, e o "Mapa por inversor"
da Potência) e `GERPR` (Geração e PR). As contas são funções puras entre `// ── as contas ──` e `// ── a tela ──`: o teste as
roda no node. A curva é a de `/api/sala/curva-dia` (ver "A curva de hoje"), as quedas do COS são as do Mural
(`/api/painel/falhas/mural?mes=&usina=<nome>`, que devolve só as da usina; o nome da parte e o da usina física).

**As regras, e o caso que criou cada uma:**
- **A aba não espera a fonte.** Cada bloco enche quando o dado dele chega; nenhum deles faz a fonte ler. A Athon nunca gasta
  a SunOp por causa desta aba: sem curva guardada, o botão leva à Potência, e é a pessoa quem clica.
- **A curva da usina soma só o que dá para somar.** Buraco de até 15 min do inversor é a reta entre as leituras DELE (a
  Aparecida do Taboado 2 lê em minutos alternados: 99% dos blocos tinham alguém sem ler); mais que isso, ele sai da soma e a
  tela diz quem e desde quando. Somar quem já leu desenhava um dente a cada atraso.
- **As duas escalas são casadas:** 1.000 W/m² ficam na altura da potência que a usina dá na meta de PR. A azul abaixo da
  amarela é usina rendendo abaixo da meta. Sem kWp, sem meta ou com o POA ruim, cada uma na sua escala.
- **Vermelho é só 0 kW com sol:** metade dos outros gerando 10% ou mais, ou a estação lendo 100 W/m² ou mais (POA ou GHI, o
  maior). Sem estação, usina inteira em zero só acusa das 08 às 16 h. Quem acorda até 1 h depois dos outros não é parada
  (11 dos 20 inversores da Santo Antônio da Platina 1 às 06:45).
- **As paradas de hoje saem desse vermelho** (`paradasDeHoje`), porque o pacote do Mural só tem o COS até ontem: 15 min ou
  mais, ou qualquer tamanho com 80% da usina em zero (a São Bento V caiu 5 min três vezes antes da maior); juntas quando
  param e voltam juntas; três ou mais dos mesmos inversores viram uma linha. "Voltou" é potência de novo, nunca o anoitecer.
  Conferido com as 168 curvas reais de 27/12: 35 usinas com parada, e as que eu já tinha provado à mão estão todas lá.
- **A parada que já vem de antes é a queda em aberto do COS** (`foraDoCos`), com a OS dela e "0 kW hoje": a Piracicaba I trazia
  o inversor 1.5 "sem OS" hoje e, embaixo, em aberto desde 24/12 com a OS 23340, e quem lesse a primeira abria outra. O nome
  casa pelo número quando a usina é a do COS (o "1.9" dele é o 2.9 da Nova Londrina 2); na parte de uma usina, só o nome igual.
  Cabine e grupo não dizem quais inversores são: a linha fica, com "ver Cabine 2 em aberto" (Tanabi 2). Queda em aberto no COS
  com o inversor gerando leva "mas gerou hoje" (Araçoiaba da Serra 2, 1.4: 2.302 kWh em 27/12).
- **A linha da curva nunca diz "sem OS"**: ninguém procurou a OS dela. O "sem OS" é só das fontes que têm a OS.
- **Estação que lê sol antes do amanhecer não serve** (`defeito`: acima de 40 W/m² às 05:00, 60 às 05:05, 80 às 05:10, 100 às
  05:15). Às 05:00 de 27/12 a Nova Londrina lia 469 W/m², as cinco Altair, 509, e o Junco, 51; a maior das 179 boas lia 6, e 42 às
  05:15. Com elas dizendo que havia sol, o amanhecer e o pôr do sol viravam queda (7 usinas, 17 linhas falsas). O sensor com
  defeito sai do gráfico, do PR de hoje e da conta do "há sol"; se os dois da estação são ruins, vale o horário, como sem estação.
- **Há PR de hoje só se a estação serve** (`solServe`; a tela diz o motivo): sensor parado (Castelo do Piauí, 1.018,3 W/m²
  desde 00:00 = 17,1 kWh/m²), o de cima, estação que começou tarde ou parou (União 1 e 2, a partir das 16:34), POA em 0 com a usina
  gerando (Marajoara I, até as 08:00: o PR saía 89,8%) ou abaixo da metade do GHI (Aparecida do Taboado 2, 13%). De madrugada, antes da
  curva começar (05:00), estação que já somou irradiação também não serve: a Altair 1 lê 510 W/m² no escuro e saía "PR hoje 0%"
  (28/12/2026, 01:28).
  PR de hoje = energia do dia dos inversores / (kWp x irradiação até agora). Os dias fechados vêm do BD.
- **Quem rende bem abaixo dos outros leva cor** (kWh/kWp de hoje contra a mediana da usina: −5% amarelo, −10% laranja, −20%
  vermelho; só com três inversores ou mais e mediana de 0,5 para cima). O inversor 2.3 da Barretos 2 rendia 8% dos outros
  desde 07/12 e, por não zerar, não aparecia em lugar nenhum.
- **A mesma parada sai uma vez só no mural:** a do inversor (pela curva) e a ocorrência "20 strings sem corrente" dele, com até
  30 min entre os inícios, são uma linha (Paranaíba, inversor 1.4).
- **A energia de hoje é a do contador do inversor**; enquanto a fonte não responde, a soma da curva, dita como "pela curva"
  (Tupi Paulista: 33.890 kWh pela curva, 33.863 no contador). Curva que já começa alta ou com 1 h de buraco não soma.
- **A aba ETM também mostra a irradiação acumulada do mês** (a dos dias fechados, a que o PR usa) e a de hoje, e a estação
  pedida pela metade sem leitura cai na linha da irmã (`linhaDaEstacao`; Santo Antônio da Platina 1 e 2 dividem uma).
- **A usina que ninguém leu hoje não mostra o dia de ontem** (`semHoje`: a SunOp pausada, ou a leitura que o servidor segurou
  desde ontem). Energia, potência, strings fora, trackers parados e irradiância viram "—" com o motivo, e não o 0 que ninguém
  leu: no domingo, 27/12, a energia de sábado saía em "Geração hoje" na Athon. O mês segue, que vem do BD. A pausa do teto do dia
  é outra coisa: a usina foi lida hoje, e a leitura fica com a hora dela.
- **"De N esperadas" é o total do cadastro**, com todos os inversores: `str_cad`, que o detalhe da API PV manda também para o
  inversor fora da conta. O `str_esp` some na rampa e na String Box à noite (as 20 da Barretos 2), e o da linha da usina desconta
  desligado e OS. Um inversor fora do cadastro e o total não é dito.
- **A usina calada não diz "0 strings fora" nem "0 trackers parados"**: sem leitura agora é "—", com o motivo.
- **Na usina dividida, o mural diz primeiro o que caiu:** "Usina inteira · Desligamento nas 2 partes", "Cabine 2 · Desligamento de SKID,
  em Altair". A queda do COS é da usina física; com o nome dela na frente saía "Santo Antonio do Pla…" cortado, sem o equipamento.
- **Sem o pacote de falhas, o mural diz que não leu**, e não "nenhuma ocorrência neste mês". No "Hoje", a base do mês fora do
  ar não faz a tela pedir de novo a cada desenho: a falha redesenha, e o desenho pedia outra vez, sem fim.
- **O mural é do mês corrente:** quem abre uma ocorrência por ele põe `OC.mes = ""`, senão a lista abre no mês que ficou
  escolhido na aba Ocorrências, sem a linha clicada.
- **A usina aberta se relê sozinha a cada ciclo de 5 min** (`releAberta`, nas abas Usina e De-para), só nas fontes de graça e
  rápidas (`RELE_DE_GRACA`: API PV, banco da Thopen, GreenYellow, Sal Energia e Apolo). A 2C (13 s) se relê ao abrir a aba. **A
  SunOp e a SolarEdge, ao abrir a aba com a leitura de mais de 30 min** (`RELE_COM_COTA`): com 5, cada troca de aba pagava. No Hoje
  da Geração e PR a SunOp nem isso: a curva e a estação guardadas trazem a energia e o PR até agora (o passeio pelas abas, em 2 h 30
  com uma Athon aberta, custava 4 leituras; custa 1). Quem
  respondeu "sem trackers" depois das 8 h não é perguntado de novo. Aba de tempo real parada na hora do clique enganava.
- **Nas que não se releem (Athon, 2C), a energia de hoje é o contador da leitura mais a curva dali em diante** (`kwhDesde`, "pela
  curva"). Na RenoGrid, cuja curva é CC, a geração leva "até as HH:MM".
- **A irradiação do PR de hoje para na hora da energia** (`ipoaAte`, `etmDoPr`), em todas as fontes. A estação anda com a volta de 5
  min e os inversores podem ficar para trás: a energia das 12:00 sobre o sol das 14:55 dava 58% do PR de verdade. A hora da energia
  é o fim da curva, quando ela sai de lá; senão a última leitura dos inversores (`inv.hora`), e a tela a escreve ("até 12:00").
- **A lista pode somar mais inversores do que a planta aberta traz** (a linha "Mandaguaçu": 40 e 8): a ficha diz.
- **O "agora" do inversor é a leitura, enquanto ela é a mais nova.** Com a curva mais de 10 min à frente do detalhe, vale a
  curva; o inversor que calou não empresta o último valor para a coluna.
- **"Agora" tem prazo** (`potVale`, `solVale`): a potência vale o prazo de leitura da fonte (30 min; 60 na SolarEdge) e a estação, 1 h.
  Passou disso, "última leitura às HH:MM". A Saturnino 1, calada desde as 08:14, ainda dizia "chovendo agora" às 18:45. A curva acaba às
  19:00 e dali em diante só o zero segue valendo: 58 das 142 estações acabavam o dia lendo sol.
- **PR acima de 130% sai "sem PR", com o motivo e a conta à vista** (`PR_MAX`, `semPrAlto`; no mês, no dia, no período e no
  cabeçalho): é a irradiação medida abaixo da real, a régua do sensor que a casa já usa. A Paranavaí de dezembro saía "288,2% · meta
  84,4%" em verde, com 8,6 kWh/m² em 5 dias.
- **O Hoje da Geração e PR segue as regras da aba Usina:** se relê, diz até que hora vai (inversores no título, estação no número
  dela), usa a curva quando a fonte não responde e só compara os inversores com 0,5 kWh/kWp de mediana (ao amanhecer, 9 dos 19 do Rio
  do Peixe saíam em vermelho).
- **O contador de outro dia não é a geração de hoje**: a SunOp manda o último valor, de qualquer dia (a regra das strings, que
  faltava na energia).
- **Quem calou mais de 1 h antes dos outros segue na geração e sai do PR e da comparação**, com "sem leitura desde HH:MM": um de
  quatro iguais, mudo desde as 11:00, levava o PR da usina de 80 a 68%. Só conta quem calou antes das 17:00: no fim do dia cada
  inversor desliga na sua hora (Sol Maior GD III, seis às 18:50 e um às 19:55). E só quem gerou hoje: o que está em 0 kWh e se cala é
  parado, e é ele que derruba a usina (Junco 1, 27/12: cinco dos dez em zero, calados das 10:50 às 12:30, e a usina ia de 1,23 para 2,45).
- **O período com dias faltando no meio diz quais** (`diasSem`): a Corrego Sapucaia 1, sem 12 a 15/12, dizia "dezembro · 01 a 26/12".
  A geração e a meta desses dias ficam as duas fora da soma. O dia a dia do inversor só existe no mês atual.
- **A leitura que falhou ao abrir se repete de 5 em 5 min**, menos na SunOp e na SolarEdge: "a fonte não respondeu agora" ficava
  até o clique. Também com o quadro do logger do COS no lugar dela (118 das 149 usinas da API PV têm logger): ele só cobre a falha, se
  renova junto e sai quando a fonte volta. A que a API PV deixou de listar (`fora`) é do logger, e ninguém pergunta por ela.
- **A geração do mês é relida** na virada do dia e a cada 30 min da usina aberta (`lerGer(u, 1)`), e a curva de ontem sai da tela
  quando o dia vira: a página fica aberta a noite toda na sala.
- **A data do período se digita.** Vale ao sair do campo, no Enter ou depois de 1,5 s parado, e só dentro dos 11 meses que há: o
  campo avisa a cada dígito, e com o ano em "0002" a tela pedia 1.488 meses.
- **Sem as quedas do COS o mural diz** ("Não consegui ler", "ainda não estão prontas"), e o fim de cada linha usa as palavras da
  aba Ocorrências (`voltaHtml`): a mesma parada saía "em aberto" numa e "sem leitura para confirmar" na outra.
- **A Ipixuna do Pará (2C) é uma linha com três plantas da API PV.** A ficha lia a primeira: 8 dos 20 inversores, 1.790 dos 4.826 kW.
  `?inteira=1` no detalhe e na potência de outros dias traz as três, a curva junta os três arquivos e cada inversor leva a planta
  dele (`pidInv`), que é a chave da trava, do furto e da curva da string. Faltou uma, a leitura inteira falha. O Monitoramento abre
  planta por planta e segue sem isso.
- **À noite, inversor sem leitura não é "sem comunicação"**: com todos calados e a usina fora de `sem_comm`, a tela não acusa.
- **A estação que a API PV não respondeu sai com `falhou`** (27/12/2026: depois do reinício das 21:25, 124 das 136 viraram "sem
  dados" e a ficha dizia "sem leitura hoje" da Canarana 2, que leu o dia todo). A análise guarda no lugar dela a última boa DO DIA
  (`_etm_segura_falhou`); sem ela, o `?pid=` da usina aberta lê a estação na hora, no máximo uma vez a cada 5 min
  (`_etm_da_aberta`; o Nexus não dispara leitura).
- **Falhar não é não ter.** A leitura da estação que não respondeu diz "Não consegui ler a estação agora", com o motivo e o
  "Tentar de novo" (`etmS(u).erro`); "sem estação nesta fonte" é só de quem respondeu sem ela. Na Canarana 2 a leitura passou de 60 s
  e a ficha dizia que a usina não tinha estação.
- **Sem a potência instalada no cadastro não há PR nem kWh/kWp, e a tela diz isso** (`semPotencia`): a Aparecida do Taboado tinha
  7,42 kWh/m² e 2.208 kWh, com o PR em "—" e nenhuma palavra. Com só alguns inversores sem potência, o PR e o kWh/kWp da usina
  contam a energia de quem tem (somar a energia de todos sobre a potência de alguns inflava o número).
- **O mês lido só entra se a usina ainda é a aberta** (`lerGer`): quem trocava de usina com a leitura em curso via o mês da
  anterior tomar o lugar do da nova, que ficava em "Lendo…" (Xavantina 2, na varredura das 201). Só há lugar para o mês de uma: quem
  volta a uma usina já lida pede o mês dela de novo (`detalhe`), senão a ficha ficava sem PR do mês nem kWh/kWp (Barretos 1, 2, 1).
- **O eixo da potência sai em números redondos** (`teto`), com ou sem irradiância: a Tupi Paulista mostrava 5.005,1 kW.
- **"Desligado" só se conta das 08 às 16 h**: com o sol posto todo inversor desliga (Castelo do Piauí, "16 desligados" às 20:00).
- **O Excel leva até cinco abas** (resumo, geração, PR, kWh por kWp e irradiação): o limite do servidor era quatro e recusava o
  do mês inteiro. O teste passa o corpo da tela pela conta do servidor.
- **O medidor** existe em quatro usinas do SCADA da Grid (Castelo do Piauí, Cedro, Demerval Lobão e Iramaia II). O raio-x diz
  quem tem, e só essas leem `/api/sala/scada`: o supervisório atende um pedido por vez. Relê de 5 em 5 min com a usina aberta. A
  leitura que falha diz isso, com "Tentar de novo", e se repete sozinha na volta de 5 min (o bloco sumia calado até recarregar a
  página); a Cedro 1 e a 2 são uma usina lá, e a lista é das duas.

**Como provar.** `tests/test_sala_aba_usina_27_12.py` (as contas no node, com os casos acima) e
`tests/test_mural_da_usina_27_12.py`. Na tela, com dado real: a Canarana 2 de 27/12 (0 kW desde as 09:10 com 1.000 W/m²).

### A Ocorrências da ficha completa, sem a Falhas do mês, e os botões no título (27/12/2026)

Levi, 27/12/2026: "Eu acho que as abas Falhas do mês é basicamente a mesma coisa de ocorrências. Eu acho que essa
falhas do mês está até defasado em relação a ocorrências"; "Os botões criar OS e prontuário da usina tem que ficar em
cima, em paralelo com o título, não ocupando espaço das abas".

- **A Falhas do mês saiu só da ficha da usina.** Em Todas as fontes, numa fonte e numa carteira ela continua (o quadro
  `#falmes`, a rota `/painel/falhas?embed=1` e o pacote emprestado pelo `salaBruto`). Só lá ficaram: o período livre
  que cruza meses, a marca e o filtro de crônico, a OS de várias paradas de uma vez, trocar o dia da curva, a
  qualidade do dado e o aviso do recálculo do pacote.
- **A Ocorrências da ficha é o feed da visão geral recortado na usina.** Mesmo pacote (`/api/painel/falhas?mes=`),
  mesma `feedTodas` e as mesmas peças: os meses (`feedMeses`, até 4), a etiqueta e o cartão da OS (`osTag`,
  `cartaoOs`), Desconsiderar e Devolver (`descBotao`, `descNota` com a usina), a linha do cadastro incompleto
  (`cadNota` com a usina) e o "Mostrar mais" de 50 em 50 (antes cortava em 80). Os cliques são do `cliqueFeed`. Peça
  nova que sirva às duas entra como função usada nos dois ramos, nunca como cópia.
- **No mês fechado saem o Criar OS, o Desconsiderar e o aviso da OS de string** (o `avisoOs` compara com as paradas do mês
  corrente). Ligar e Desligar OS continuam, e a situação da OS de string é a do dia do pacote, não a de agora. O número da
  aba é sempre o de agora.
- **O mês da ficha é `OC.mes`, o do feed é `FEED.mes`** (`mesOc()` diz qual vale). Com um só, abrir uma usina apagava o mês e
  os filtros de quem estava no feed, e a ficha abria no mês do feed. Quem abrir uma ocorrência na ficha sem passar por
  `abrirUsina` tem de pôr `OC.mes = ""`, senão a linha não aparece.
- **"Sem OS" só depois de ler as OS.** Com uma das fontes delas fora (o livro de vínculos, o de chamados, ou o pacote sem as OS
  de tracker ou de string), `osFalta` diz qual faltou: a etiqueta vira "OS ?" e o Excel, "não lida".
- **A volta que ninguém viu não ganha hora.** O pacote de outubro e de novembro gravava o nascer do sol no fim dela, e a tela
  dizia "voltou às 06:00" em 276 das 509 linhas de string de novembro: `montar` corta para o dia (`SEM_HORA`).
- **A memória da `feedTodas` leva a usina**, as trancadas pelo valor e, na ficha, a leitura da usina. Sem a usina na
  chave, uma ficha herdava a lista da outra enquanto as duas eram lidas.
- **A lista não espera a fonte:** sai do pacote, então aparece com a usina ainda sendo lida ou com a fonte fora. O
  texto da OS de string sai da leitura, e o Criar OS da linha espera por ela. Com a fonte fora, a linha aberta e o mouse
  seguem a regra do feed (`podeLer`): uma vez por volta de 5 min, ou no "Tentar de novo" da própria linha (28/12/2026). Uma
  linha aberta fazia 11 pedidos em 5 s, e depois disso ninguém mais tentava, só o botão da aba Strings.
- **Sem dado não se diz "nenhuma":** pacote do mês não lido = "Não consegui ler as falhas do mês agora", sem contagem.
  O mês que falhou se tenta de novo clicando nele (vale no feed). O cadastro incompleto fica à vista na ficha por
  causa de Aparecida do Taboado: 16 entradas sem corrente em 2 inversores fora do cadastro e zero ocorrências.
- **As quedas de inversor e de usina entram na aba, em qualquer mês** (`USINA.quedasDe`): as do COS (o pacote do Mural) e as que só
  a curva de potência viu ("O gráfico pronto de cada ocorrência", abaixo). A lista e a conta são as do mural da aba Usina
  (`muralLinhas`). Nelas não há Criar OS nem Desconsiderar, e "sem OS" só sai na do COS: a da curva ninguém procurou.
- **Excel (`exportar("oc")`, `planilhaOc`):** a lista inteira do mês e do filtro, não só as linhas à vista; uma aba
  com as ocorrências e outra com cada string e cada tracker (sol parado, desvio de pico e avisos da conta, que eram da
  Falhas do mês). Hora que ninguém leu e perda de tracker mudo saem em branco; OS que não deu para ler sai "não lida",
  nunca "sem OS".
- **Criar OS e Prontuário moram no `#acoesU`**, à direita do título, postos por `cabecalho()` só com a usina aberta. O
  título some ao rolar: em Trackers e em Abaixo dos demais, com item separado, o Criar OS se repete ao lado do Limpar,
  na faixa que gruda embaixo das abas (nas Strings, a faixa do rodapé já tinha).
- **Estilo só por nome próprio (`#acoesU`, `.ocu`):** a folha da Sala vai inteira para a Strings e trackers e para o
  mural da ronda (`_sala_css`), e regra nova em `.topo` ou `.oc` mudaria as três. As colunas se ajustam pela largura
  da LISTA (`@container`), não da janela, porque a lateral leva 430 px.
- **Como provar:** `tests/test_sala_ficha_ocorrencias_27_12.py`. Ele roda a tela INTEIRA no node
  (`tests/ferramentas/sala_no_node.js`, um navegador de mentira com as respostas dubladas) e clica no que a tela
  desenhou; a ferramenta serve para qualquer aba da Sala. Com o pacote real de 27/12 14:57: nas 203 usinas, as 2.300
  linhas que a aba mostrava ficaram iguais, mais 25 que o corte de 80 escondia; o feed de dezembro (1.400 linhas) e o
  de novembro (1.204) saíram com o HTML idêntico.

### A curva de hoje

**A curva de potência de HOJE sai das voltas, sem pedido à fonte (27/12/2026, `curva_dia.py`, `/api/sala/curva-dia`).** Levi:
"Poderia ter uma tabela que reiniciasse todo dia, já calculando [...], os dados que chegam". Pela fonte
(`/api/relatorio/potencia-ativa`) a 1ª leitura levava de 9,5 a 22,8 s na API PV, de 19 a 25 s na GreenYellow e na Apolo, e
gastava cota na SunOp. Cada volta da tabela já lê a potência de cada inversor: os ganchos (`_curva_dia_soma`) guardam esse
ponto em `cache_curva_dia/<fonte>_<id>.json` (168 blocos de 5 min por inversor, das 05h às 19h) e a rota só lê o arquivo.
- Vale a hora da LEITURA, não a da volta. Bloco preenchido não muda; sem leitura é nulo, nunca 0; leitura de outro dia não
  entra. O arquivo recomeça no dia seguinte: não é histórico (decisão de 08/09/2026). O dia de quem teve queda se guarda
  antes disso, na seção seguinte.
- Só o worker (ou o processo único) grava; o "Atualizar" do web refaz a tabela e não grava. A falha da curva não derruba a
  linha da usina: sai `[curva-dia]` no log, uma vez por volta e fonte.
- O id e o nome são os do drill, que é por onde a tela casa: o inversor que ele não lista fica fora, e o desconsiderado no
  de-para sai na hora, mesmo já estando no arquivo do dia.
- **O arquivo que existe e não abre não é "não há arquivo".** O antivírus e o OneDrive seguram o arquivo por um instante, e
  tomar isso por ausência fazia a volta recomeçar do zero e gravar por cima: a manhã da Athon, da Axis, do banco e do SCADA
  não voltava mais, porque elas só trazem a leitura de agora. Tenta 4 vezes em 0,4 s; se não abrir, a volta pula a usina.
- Na API PV os pontos saem de TODOS os registros que a leitura traz (`pv_trecho.le(..., ve=)`), não dos dois da tabela: o
  trecho cobre as voltas perdidas, e a leitura do dia inteiro, de hora em hora, completa a curva depois de um reinício. A 2C
  pelo SCADA e a RenoGrid também trazem o dia inteiro. Nas outras é a foto da volta: o que se perdeu com o worker parado
  fica nulo.
- **RenoGrid: potência CC, a soma das strings de 15 em 15 min.** Nela o valor novo troca o do bloco (`refaz`): o quarto
  recém-fechado chega parcial e sobe na volta seguinte (Xavantina 2, 25/09/2026: 10,5 kW, e 13,3 vinte minutos depois). O
  quarto com menos strings que o último que valeu espera até 45 min, e o inversor com string AUSENTE da resposta fica para a
  outra volta: o limite de pedidos da SolarEdge responde 200 vazio a um lote de 50 strings, sem contar como falha. Ela só diz
  "HH:MM": a volta que atravessa a meia-noite trazia o dia de ontem inteiro, e hora que ainda não chegou não entra.
- Leitura sem potência por inversor (a Sal Energia pode vir assim) e o PC em modo ronda não têm curva: a rota responde
  `vazia` com o motivo.
- **`relogio_h` = horas a somar para pôr a curva no horário de Brasília**, e a tela soma (`noFuso`): a Diamantino 1 e 2, cujo
  registrador anda 1 h atrás, e as RenoGrid do Mato Grosso (Colíder 1 e 2, Xavantina 2), porque a SolarEdge fala na hora da
  usina. O detalhe por inversor da API PV soma a mesma hora: sem isso os inversores da Diamantino saíam todos "sem
  comunicação" com a usina gerando.
**Fonte nova: um gancho na volta dela com `[(id do drill, nome, hora da leitura, kW)]` e a chave em `_CURVA_DIA_FONTES`.
Nunca um pedido a mais por causa da curva.** Quem soma a usina usa o último valor recente de cada inversor: bloco a bloco dá
zigue-zague, porque a mesma volta cai em blocos vizinhos. Custo medido no PC (143 usinas de 16 inversores, 17h às 18h): 1,3 s
de processador por volta de 5 min, 2,3 MB na pasta, e a rota responde em 4 ms. `CURVA_DIA=0` no ambiente desliga. A pasta: no
servidor, a de cache; no Windows, o TEMP (`_p_cache_do_dia`), porque no PC a da plataforma está no OneDrive, que subiria 143
arquivos a cada volta. Prova: `tests/test_curva_do_dia_27_12.py` (fonte por fonte, a volta com e sem o gancho dá a mesma
tabela).

### O gráfico pronto de cada ocorrência (27/12/2026, `prova_ocorrencia.py`, `/api/sala/provas`)

Levi: "quando a ocorrência fosse registrada, tivesse um motor ali processando esses dados, para que quando a pessoa fosse
averiguar, já carregasse como é que ficou o gráfico". Abrir a linha ia à fonte (de 5 a 48 s, com cota na SunOp e na SolarEdge);
agora a linha já traz a miniatura e abre na hora, com quem caiu contra a referência dele.

**O que se guarda.** `provas_ocorrencias/AAAA-MM/<planta>.jsonl.gz` (é DADO, `_p_dado`: dia que passou ninguém refaz), uma linha por dia,
parte e fonte, em blocos de 5 min das 05h às 19h:
- `s`, as strings sem corrente, contra a mediana das outras do inversor; com menos de 3 vivas ou de 1/4 delas, a das strings dos outros
  inversores. Usina inteira sem corrente não tem referência.
- `t`, os trackers parados, contra o alvo da fonte (SunOp, 2C, banco, SCADA Grid); sem alvo, a mediana dos que giraram, se forem 25% da
  usina ou mais. Na Tanabi 1 (27/12/2026) eram 5 de 65, que saltaram a 31° e lá travaram: melhor sem referência.
- `q`, a potência de todos os inversores no dia em que algum caiu, com a irradiância (`c5`) da estação. A leitura vai CRUA, sem os buracos
  preenchidos e com 1 casa abaixo de 10 kW: com o inteiro, 2,1 kW virava 2, abaixo do zero da tela, e a Aparecida 3 ganhava no dia
  seguinte duas quedas que não existiram. A estação da Axis pelo SCADA da Grid (`_axs_etm_cache`) entra só na `_prova_sol`: na
  `_ETM_ANALISES` ela também mudaria a Entrada ("estação no ar e inversores mudos").

`s` e `t`: só o dia em que caiu; nos seguintes vai só `fim`, quem terminou o dia parado. No dia 1 guarda-se de novo quem vem parado do mês
passado, e a string que voltou e caiu outra vez no dia (`trechos`) é parada nova. `q`: também o dia inteiro em zero, porque é por ele que a
tela sabe que a parada de vários dias é uma só. Quem decide guardar (`_caiu`) erra para mais; o que é queda quem diz é a tela.
13 meses, como o PR do mês (`poda`): é a exceção que o Levi aceitou à decisão de 08/09/2026 de não ter histórico próprio, e guarda
ocorrência, nunca o dia normal. Medido com dezembro real: menos de 5 MB por mês, a frota toda.

**Quando.** Nenhum pedido a mais e nenhuma thread nova: `s` e `t` saem de quem acabou de julgar a parada, com a curva que ele já tem na
mão (`_falhas_registra`, `_trk_eventos_do_dia`, as retroativas e a 2C no `falhas_job`); a mesma parada só se regrava de 15 em 15 min.
`q` sai da curva de hoje no laço do COS, às 19:10 e de novo às 04:00, quando o Mural já tem os desligamentos do dia
(`_prova_quedas_em_dia`, a marca em `fechado.json`). O Mural se pergunta pelos dois nomes: a tabela diz "Guatambu 1 (127)" e o COS,
"Guatambu"; só com o da tabela, 83 das 143 usinas da API PV não casavam. Só o worker grava. A falha daqui nunca derruba o registro: sai `[prova]` no log.
`PROVA_OCORRENCIA=0` no ambiente desliga.

**Na tela** (`_sala_prova.html`, `PROVA`). A ficha pede o mês da usina (`doMes`); a lista de todas pede só os dias das linhas à vista
(`dasLinhas`). O de hoje e o de ontem se releem de 5 em 5 min.
- Casa pelo nome inteiro da string: na RenoGrid a "1.12" e a "11.2" têm os mesmos algarismos. O do inversor tolera "INVERSOR 1.4" e "1.4".
- A ocorrência de antes do motor usa o 1º dia guardado enquanto ela dura, e o gráfico diz de que dia é (a tela pede
  `?desde=<usina>|<dia>`; é também como a parada que atravessou o mês acha o gráfico do mês em que começou). A que amanheceu parada
  desde a véspera usa o da véspera. Sem nada guardado: "sem curva guardada" na lista, e a linha abre pela fonte, como antes.
- **O que não deu para ler não vira "não há".** Rota ou Mural fora: a coluna diz "não consegui ler agora", o recado da aba e a 1ª linha
  do Excel dizem o que faltou (`USINA.faltou`). Antes as linhas sumiam caladas.
- **Quem também estava parado não é referência.** A mediana é dos outros ENQUANTO geravam; com menos de dois, a irradiância na altura da
  potência instalada. Na Ipixuna 2 dois dos três "outros" estavam mortos havia dias, e a referência era zero.
- **A linha desenha quem ela nomeia.** Com vários inversores, sai o que segue parado, com a hora e a volta DELE; os demais se contam.
- **O texto do tracker sai da curva dele** (`cadaUm`), das 07:00 às 17:00: ficou parado, voltou a andar, andou e travou de novo, ou
  andou o dia todo. A hora do registro pode ser de outra parada: nos 148 gráficos de 27/12/2026, 15 diziam "parado" de quem girou
  com os outros. Sair da posição da noite não é voltar a andar.
- **As quedas (`quedasDaCurva`, em `_sala_usina.html`) seguem cada inversor de um dia para o outro**, e só depois se juntam em linha os que
  pararam e voltaram na mesma hora. É a mesma conta para hoje e para os dias que passaram: das 25 linhas de 27/12/2026, as 25 saem iguais
  em 28/12 (antes, 7 sumiam à meia-noite). Quem já amanheceu parado sai "ou antes", sem hora: a do 1º sol não é a da falha.
- **O COS só cobre a parada que ele registrou** (`doCos`): começou até 1 h depois dela e acabou no máximo 1 h antes. O inversor que
  não voltou com a usina tem linha própria. O desligamento esquecido em aberto só cobre quem amanheceu parado. A queda do COS
  que começa de noite mostra o dia seguinte. Com 5 ou mais strings do inversor em ocorrência, fica a das strings (`mesmaParada`).
- A cabine do COS não diz quais inversores são os dela: o gráfico usa os que pararam na hora dela (até 20 min; vários juntos, até 1 h).
- A Ipixuna do Pará são três plantas: a rota devolve as irmãs junto, e a tela soma as quedas.
- **O número da aba Ocorrências soma as quedas em aberto** (`ocAbertas`), então a ficha pede o Mural, os guardados do mês e a curva de hoje em
  qualquer aba, uma vez.

**Como provar.** `tests/test_prova_ocorrencia_27_12.py` (o que se guarda), `tests/test_prova_ganchos_27_12.py` (os ganchos e a rota) e
`tests/test_sala_prova_27_12.py` (a Sala inteira no node, lendo o que o motor escreve). Mudou régua de queda: rodar com as curvas reais de
um dia e comparar a lista "hoje" com a de "amanhã"; têm de ser iguais. Fonte nova: chamar `_prova_strings` ou
`_prova_trackers` onde ela julga a parada, com o mesmo nome de inversor e de string que vai para o registro.

### Os dados da aba "Usina" da ficha da Sala (27/12/2026)

Levi: "quantas strings esperadas, quantas estão fora, os trackers, ter a curva da usina [...] em comparação com a
irradiância. Também tem sensor de chuva, sensor de temperatura. [...] Tem a opção de medidor [...] mostra a bateria
dos trackers." Nenhum pedido novo às fontes: tudo já chegava nas respostas e era descartado.

- **Uma usina por pedido**: as rotas `/api/<fonte>/etm/analise` aceitam `?pid=<plant_id>` e devolvem só a linha dela,
  com a curva de 5 em 5 min (`c5`: 168 blocos das 05:00 às 19:00, null onde não houve leitura). A lista inteira custa
  perto de 200 KB com 140 usinas; uma usina, 3 KB. Sem `pid`, a lista de sempre mais `ipoa_dia`, `ipoa_ate` e `clima`:
  a curva e as plantas irmãs ficam só no cache. Um ajudante só (`_etm_resposta`) serve todas as fontes; fonte nova
  passa por ele. A Platina 1 e a 2 são "(641)" e viram um card: o `?pid=` acha a que o card escondeu, e sem leitura
  dela sai a do card, com o `plant_id` da irmã.
- **A IPOA é a da conta do PR do dia de cada fonte** (`IPOA_REGUA`), senão a ficha e o PR diriam dois números da mesma
  estação: buraco de até 30 min na API PV e no SCADA, 60 min no banco da Thopen e na SunOp. Caso: Platina 1, 27/12 às
  16:04, 7,829 kWh/m² nos dois. Diferença conhecida: a leitura de erro do sensor (-666, 6393 W/m²) fica fora da ficha,
  e o `_ipoa_from_meteo` do PR ainda a aceita.
- **Clima**: a última leitura plausível de cada medida, a no máximo 30 min da mais nova da usina. **O sensor que mente
  no dia sai nulo, mesmo com o último número na faixa** (`_clima_mente`; o banco da Thopen em 27/12, 18:05): três
  leituras fora do possível (Ibaté 2, ar de -1,8 a 158 °C, "7,6" na hora; Piracicaba I, vento de -27 a 59 m/s), o
  mesmo número por 6 h (Aparecida 3, 23,6 °C o dia inteiro; a umidade fica de fora, que passa o dia de chuva em 100%)
  ou o código de erro do gateway (6553,5) em mais de uma leitura em cada dez. A Santo Inácio XII manda duas séries no
  mesmo equipamento, uma com o módulo em 10 °C ao meio-dia: sai sem número. **O contador de chuva zera no máximo uma vez
  no dia** (`_chuva_do_dia`): a Ibaté 1 alternava 0 e 1,13 mm e a conta dava 60 mm num dia sem chuva; a leitura solta em 0
  da Ipixuna 1 dava "29,6 mm hoje". **"Não choveu" pede estação viva** (`_estacao_parada`: a Aparecida 3 repetia as mesmas
  medidas nas 208 leituras do dia) e um contador que já tenha marcado algo: só zeros não provam pluviômetro. A POA só
  negativa o dia todo (Ipixuna do Pará, -1) é sensor que não mede, e sai vazia em vez de 0. O que a estação
  não tem não vem vazio: a GreenYellow manda 0 ou "0" em texto (vento 0 em 1.440 leituras num dia) e o banco da Thopen
  manda "-". Por isso as colunas novas da consulta não levam `::float`: um "-" derrubaria a consulta inteira e a aba
  da Thopen junto. O acumulado de chuva é contador da vida toda (2.230 mm na usina 16): `chuva_mm` é o quanto cresceu
  hoje. Na API PV a chuva em mm não vale (`Chu` constante, `chuTotal` com saltos): só se diz que há pluviômetro.
- **Cedro**: tem uma estação por sensor, e cada uma manda 0 no que não mede. A IPOA e a curva vêm da estação que mede
  cada sensor (`_sg_etm_por_sensor`); o clima junta todas.
- **Bateria do tracker** (`crgBat`, só API PV): é porcentagem, porque o mesmo registro traz a tensão (`tBat`) e a
  corrente (`cBat`) à parte. Na Tupi Paulista o registrador vem sem escala (581 = 58,1%). Zero em todos os trackers é
  usina que não informa, não frota descarregada.
- **Medidor do SCADA** (`medidores_de_agora`): vem na mesma chamada `/api/mqtt/<id>` da estação. Em 27/12, no raio-x:
  Castelo do Piauí, Cedro e Demerval Lobão com 4, Iramaia II com 2. Nenhum pacote real tinha sido visto quando foi
  escrito: medida desconhecida aparece com a própria chave e sem unidade, para completar `MEDIDAS_MEDIDOR`.
- **O web só tem a análise que o worker publica**: no servidor o `_swr` não refaz cache vencido, e a análise que falta
  em `_persist_registry` fica parada na hora do 1º pedido até o reinício. Era assim com a Alves Lima, que o worker
  montava e não publicava (`alveslima_analise`, 27/12). E com a Axis pelo SCADA (`_axs_etm_cache`: Marialva, PE II,
  Linhares 1), que desde 16/11 só o 1º pedido do web montava. Fonte nova com estação: ponha no ciclo do worker
  (`_prewarm_loop`) e no registro; o teste `test_o_web_recebe_do_worker_a_analise_de_toda_fonte_que_o_worker_monta`
  cobra os dois.
- **Prova**: `tests/test_dados_da_aba_usina_27_12.py` (a IPOA contra a conta do PR das três fontes, a curva real da
  Platina 1, a contagem de pedidos a cada fonte e a resposta sem `pid` contra o retrato
  `tests/fixtures/etm_analise_antes_27_12.json`). Mudou a análise da estação de propósito? Regrave o retrato com
  `ETM_GRAVA_RETRATO=1`.

## A linha do limite de potência na Sala e na Análise (01/01/2027, `limite_potencia.py`)

**Para que serve.** A equipe de Performance, no Nexus (16/12/2026): "Adicionar uma linha tracejada por exemplo com a potência
de clipping, tivemos alguns casos de ultrapassagem de limitação e é um pouco difícil de monitorar como está agora [...] só com
o de maior potência já ia ajudar bastante!". Levi, 01/01/2027: "faça essa parte tanto na parte de usinas quanto análise das
usinas". Uma linha tracejada e **neutra** nos gráficos de potência: na Sala, a curva da aba **Usina** e a **Potência** (por
usina e por inversor); na Análise, a curva do dia, a curva do gêmeo e o **Comparar inversores** em potência. Não é alarme: nada
muda de cor nem entra em ocorrência quando a curva passa dela.

**De onde vem: do cadastro das usinas do Nexus** (`cadastro_nexus · usinas`, pelos leitores em fundo do `depara_fracttal`),
nunca do que a usina mede. O patamar medido subiria junto com quem passa do limite, e a linha nunca mostraria a ultrapassagem.
- **Inversor** = `potencia_inversores` (kW CA, texto livre). Com mais de uma ("75 e 100kW"), a maior, e o nome diz "do maior
  inversor".
- **Usina** = a menor entre `capacidade_instalada` (MW) e a soma dos inversores. A Araçoiaba tem 8 de 330 kW e 2,4 MW: para em
  2.400. A Colorado 1 tem no campo os 3,37 MWp dos módulos, que 10 de 250 kW não alcançam: vale a soma. Potências diferentes
  e sem a capacidade = sem a linha da usina (o cadastro não diz quantos de cada). A capacidade é a da usina inteira: a planta com
  **irmã** no Tempo real (outra linha da mesma usina do cadastro) usa sempre a soma dos inversores dela (Rodrigues 2.1). A curva
  que já junta as plantas (a Ipixuna do Pará, na 2C: três em uma linha) é a da usina inteira, e as três não são irmãs entre si.
- **A linha da usina é a dos inversores que a curva soma**, e não a dos que a usina tem: a SolarEdge mandou 16 dos 50 da Crateús
  (1.493 kW somados), e uma linha em 5.000 dizia que sobrava limite. Curva incompleta = o nome diz "limite dos 16 inversores da
  curva" e a dica, quantos a usina tem. A curva do gêmeo é a da usina inteira (a quantidade da linha do Tempo real ou do cadastro).
  Quantos ela tem = o maior entre `inv_esp` e `qtd_inversores`: na API PV o segundo só conta quem mandou leitura, e a Colorado 2
  sem um dos 4 inversores apareceria como uma usina de 3.
- **A limitação registrada no Nexus** (Performance › Limitações de potência, `nexus_limitacao_inversor ·
  fato_versao_limitacao`, só as colunas em claro) baixa a linha nos dias dela: todos os inversores = a linha desce; alguns = uma
  segunda linha com quem está limitado. `limite_pct` é de 0 a 100, sobre a nominal do registro. Livro que ainda não existe =
  nenhuma limitação (em 01/01/2027 ninguém tinha registrado). Duas limitações no mesmo inversor = vale a menor, uma vez só. A
  que começa ou termina no meio do dia (`inicio`, `fim`) só baixa a linha no trecho dela: descer o dia inteiro faria da manhã
  uma ultrapassagem que não houve.
- **De quem é a limitação de alguns: pelo CÓDIGO do Fracttal** (`lim.daqui`). O registro grava `THPN-STR100-INVR2.3`, e a curva
  só tem o nome da fonte. O código gravado no cadastro (`_frac_cod_gravado`) manda, e sem ele vale o número do nome: a Barretos
  chama de 2.1 o INVR1.21. Só se filtra quando a usina do cadastro tem **planta irmã** (outra linha do Tempo real com a mesma
  usina, ou a quantidade do cadastro maior que a da planta): a limitação da Santarém 2 não entra na Santarém 1. Planta única nunca
  esconde limitação por numeração (a Nova Londrina 2 tem 2.1 a 2.10 na fonte e INVR1.1 a 1.10 no Fracttal). Prova de 02/01/2027:
  cada um dos 2.862 inversores limitado, um por vez, contra as 187 curvas: nenhum em planta de outro número, e os 96 que não
  aparecem são inversores que nenhuma curva daquele dia trouxe. **A exceção é a Coração 2:** a fonte a numera de 1.1 a 1.4, que no
  Fracttal são da Coração 1 (os dela devem ser os INVR2.1 a 2.4). Até o código ser gravado no de-para dos inversores, a limitação
  de alguns das duas sai trocada.
- **Os livros se renovam quando alguém abre a lista** (`_lim_aquece`, na Sala e na Análise): lidos só pela curva, a limitação
  registrada de noite não estaria na primeira usina aberta de manhã.
- **Sem a potência no cadastro não há linha, e a tela diz por quê** ("Sem a linha do limite: falta a potência dos inversores
  desta usina no cadastro do Nexus"); planta sem ligação com o cadastro, o mesmo. Nada de potência deduzida: quem corrige o
  número é o cadastro do Nexus, e a linha vai atrás em até 10 min.
- **A planta casa primeiro pelo `plant_id`** (o de-para `Plataforma · plant_id`) e só depois pelo nome. Há duas "Linhares 1", a
  da Thopen e a da Axis: nome que serve a duas usinas fica sem linha, nunca se chuta. A planta que é **parte** de uma usina
  ("Inhapi 1 (576)", "Rodrigues 2.1 (233)", "Sol Maior GD I (184)") e não casou por nada disso vai pelo nome da usina inteira
  (`_macro_usina_nome`, a coluna Usina do BD_Performance); a parte com cadastro próprio fica sempre com o dela.
- **Curva CC** (RenoGrid, `solaredge`): o rótulo diz "limite CA", porque a linha é da saída do inversor e a curva é da entrada.

**Como chega à tela.** `limite` = `{inv: [{kw, rotulo, dica}], usina: {...} | null, motivo, motivo_usina}`
(mais `usina_mais`, as linhas da usina que só valem num trecho, e `de`/`ate` em minutos na linha que não vale o dia todo) em
`/api/sala/curva-dia`, em cada dia de `/api/relatorio/potencia-ativa` (fora da cópia do dia: o cadastro muda depois dela),
`/api/analise/curvas` e `/api/analise/gemeo`. `null` = ainda não há o que dizer (o cadastro não foi lido): o gráfico é o de
antes, sem recado. `_limite_potencia` lê só o que já está em memória, não espera o banco e nunca derruba a curva; nenhum pedido
novo à API PV, à SunOp ou à PV Operation. Na Sala quem desenha é a opção `lim` do `linhas()` (a dica mostra o limite na ordem
dos valores: quem está acima dele passou); na Análise, `linhasLimite()`. O nome da linha fica **atrás** das curvas e curto
("limite: 1.000 kW"): por cima, esconderia parte da ultrapassagem (dois picos da Santa Bárbara I no Comparar de 3 dias). As
linhas vêm da mais alta para a mais baixa, porque o nome de cada uma é empurrado para baixo do anterior. Na aba Usina, o recado
da estação muda e o "Tentar de novo" dela vêm antes do recado do limite. No Comparar inversores de um dia as escalas dos inversores e da
usina se casam no limite, para uma linha só valer para as duas.

**Coluna nova em `CAB_USINAS` entra no fim:** a cópia do disco guarda a linha pela posição. Enquanto só houver a cópia de antes
destas colunas, `indice` devolve None e a tela não afirma nada.

**Onde não entra:** o Mapa por inversor (não há eixo de potência), o Relatório de potência ativa (`/painel/potencia-ativa`), os
gráficos prontos das ocorrências e a conta do PR expurgado.

**Como provar.** `tests/test_limite_potencia_01_01.py` (a regra e as rotas) e `tests/test_limite_potencia_telas_01_01.py` (as
telas inteiras no node, 7 s com `--noconftest`). Com a curva real de 01/01/2027: em cerca de 90 das 112 usinas com potência no
cadastro, o patamar em que os inversores param é o da linha; das 182 linhas do Tempo real (API PV, PG, SEMP, 2C, Alves Lima e
RenoGrid) só 3 não têm ligação com o cadastro: Caroá 1.1, Caroá 1.2 e Sol Maior 2 - TO.

## Resumo do dia, carteiras da Thopen e a OS criada na linha (25/12/2026)

**Para que serve.** Levi: "a pessoa abre Thopen API PV, aí vai ter as carteiras ali, o resumo das carteiras"; "ter uma visão
para o que aconteceu no dia, o que aconteceu antes, mas que continua acontecendo"; "a pessoa chega, aperta um botão, já cria
o OS direto". Com o esboço na mão: "Pode, com o cartão". O Resumo é a 1ª aba da visão geral e a que abre sozinha.

**Onde mora.** `templates/_sala_dia.html` (`DIAR`; incluída no fim da `sala_controle.html`, usa as funções dela, CSS com
`d-`), `carteiras_sala.py`, `sala_os.py` e, no `app.py`, `_carteira_nas_usinas` e `POST /api/sala/os/preparo`.

**O Resumo.** Nada novo nas fontes: sai do mesmo pacote do mês e do mesmo feed da aba Ocorrências. "Começou" = a parada
nasceu naquele dia; "Vinha de antes e continua" = começou em outro dia, ou é recorrente. Os números do alto contam
EQUIPAMENTO (a mesma string em duas linhas é uma), as linhas são por usina. "Parado sem OS" só vale depois de ler as OS: até
lá a tela diz "lendo as OS…". Sem comunicação não entra na conta de parado; aparece ao lado do título e numa linha própria.

**As carteiras.** Exceção à regra "Cliente = dono da fonte" (04/07/2026): só na Sala, só na fonte Thopen · API PV.
- A lista é a `CARTEIRAS` do `dashboard_thopen.py`; `carteiras_sala.py` só casa o nome. Quem não casa é "Sem carteira"
  (25/12: Areia Branca 1 e 2): não se adivinha o dono. 122 usinas = Thopen 108 + Matrix 12 + 2.
- **Polaris não aparece aqui de propósito:** as usinas dela vivem na fonte Thopen · Banco de dados.
- `SEL.c` recorta TODAS as abas, com `noRec(fonte, usina)` para as listas que só sabem o nome. Lista nova na Sala tem de
  passar por ele, senão mostra a fonte inteira com a carteira marcada. "Falhas do mês" é um iframe: recebe `c` e `ps`.
- A usina que não está no tempo real acha a carteira por `cartN` (`carteiras` do grupo, no `/api/entrada/tempo-real`). A
  Vargem Grande IB (Polaris) entrava no Mural como API PV: 21 MWh em dezembro, agora no Banco de dados.

**Criar a OS na linha.** O 1º clique abre o cartão preenchido; só o 2º cria, no nome de quem está no Fracttal.
- Preparar: `POST /api/sala/os/preparo` dá o código do ativo e as OS dos últimos 60 dias pelo índice que o servidor já tem,
  **sem perguntar ao Fracttal** (teto de 200/min da empresa). Até 4 equipamentos, a tela confere ao vivo; acima disso vale
  o índice, e o cartão diz de quando é. `os: null` é "não sei", nunca "nenhuma".
- Criar: `POST /os/api/performance/criar`, a mesma rota do OS Creator. Uma OS por linha (`agrupar` com 2 ou mais), evento =
  a hora em que parou, responsável = o Supervisor de Campo da usina, `qtd_ticket` = número de strings.
- **O ativo só casa quando é um só**, pelo fim do código; o que não achou fica de fora e a tela diz qual.
- **Criação sem resposta (502, prazo) ou "SEM número de OS" TRANCA o botão** e o aviso fica na linha mesmo fechando o
  cartão: repetir criaria a OS duas vezes. A recusa com motivo deixa corrigir e tentar de novo.
- Acima de 40 equipamentos a criação passa do prazo do servidor: vai pelo OS Creator, que abre preenchido.
- Depois de criar: grava o vínculo e o comentário nas rotas de sempre, e a linha mostra a OS sem esperar o próximo pacote.

**Como provar.** `tests/test_sala_resumo_do_dia_25_12.py` (as carteiras, o preparo e o cartão no node; nenhuma OS sai). À
mão: em cada aba, a soma das carteiras tem de dar a fonte inteira (25/12: 562.559 kWh = 538.389 + 24.170 + 0; 3.744 trackers
= 3.726 + 18 + 0). **Nunca criar OS real em teste:** a bancada dubla o OS Creator.

## O COS pelo servidor: a usina que o logger lê não fica "sem comunicação" (18/12/2026)

**O caso.** Levi, 18/12/2026: "Por que tantas usinas estão como sem comunicação, sendo que a gente tem elas na porra do
COS também?". Naquela tarde 94 das 142 usinas da Thopen · API PV estavam lilás e 89 delas tinham leitura da API PV no
dia: a API PV ficou lenta desde ~09:30 (o disjuntor abrindo), o `process_plant` engolia o erro, a linha virava a última
leitura guardada (`falha_comunicacao`) e o macro dava `sem_comm`. O Monitoramento do COS lia as mesmas usinas ao vivo pelo
logger, mas só a TELA da Sala lia o COS (pelo Nexus); o servidor, que decide a cor, nunca.

**A regra (um ponto só: `cos_retrato.sobre_sem_comm`, chamada pelo `_macro_item`).** Só a usina que saiu `sem_comm` pela
fonte dela, de dia (`_macro_sol_baixo` falso; a que calou com o sol e a desligada vencem), fora do SCADA da Grid (`via` ou
`fonte_strings` "scadaGridco", GreenYellow, Sal Energia, Apolo e a Marialva: é a mesma leitura do logger), ligada a um
logger lido há até 15 min, com o retrato de até 10 min e a cópia do Andamento do COS (`copia_lida_em`) de até 15 min
(`cos_retrato.velho`):
- GERANDO sem alarme de parada → **ok** (sev 5). O inversor fora sem alarme NÃO é parado (o Nexus só sobe "inversor
  desligado" pelo alarme PAROU, decisão de 15/12/2026), mas também não é zero: `inv_off` None (desconhecido), e a causa diz
  a conta, "o COS lê 8/10 inversores";
- GERANDO com alarme PAROU → **crítico** (sev 1, `inv_off` = os `inversores_fora` do alarme);
- PAROU COM o alarme PAROU da Ronda COS → **sem produção** (sev 0; aprovado pelo Levi em 19/12/2026). PAROU SEM o alarme →
  segue `sem_comm`, "· o COS diz que a usina não está gerando (0 kW às HH:MM), sem alarme de parada": o dia escuro às 10h,
  com 0 kW, é PAROU no Monitoramento, e o alarme é o que tem a persistência e a guarda da noite (revisão de 19/12/2026).
  Com o alarme, mas a estação da usina fresca (até 90 min) abaixo de 100 W/m² (o `_poa` que o rollup já leu, sem leitura
  nova; `info["pouca_luz"]`) → segue `sem_comm`, "pouca luz, nada se julga";
- outra situação (o COS também sem comunicação, standby, sem inversor) → segue `sem_comm`, e a causa cita o COS;
- logger velho: segue `sem_comm`, "· o logger do COS sem leitura nova desde HH:MM"; retrato ou cópia velha: "· COS sem
  leitura nova desde HH:MM" (a hora da cópia: quem parou foi ela, não o logger). A hora de OUTRO dia leva a data
  ("desde 15/12 14:15", `_quando`): no 1º dia no ar a Aparecida 3 dizia "desde 14:15" às 12:48, de um logger calado
  havia quase 4 dias;
- na usina AGRUPADA (várias plantas, "pior vence" no `add()` do rollup): o crítico e o atenção nunca ficam mais leves que
  o degrau deles (crítico 1, atenção 2: o da falha de string), no `_macro_item`. Até 19/12/2026 o "crítico · inversor
  parado" com as strings em dia tinha a severidade 5 do normal (a `severidade` não olha o `inv_off`): na simulação de
  19/12 (tabela de 18/12 10:56 + COS ao vivo) a Embu Guaçu 1 verde escondia a Embu Guaçu 2 "crítico · 1 inversor parado",
  e em produção, sem COS nenhum, às 15:53 a Embu Guaçu saía "ok" com a 2 crítica e 5 usinas críticas (Ibaté 2, MAB200,
  Nova Londrina 2, Santarém 2, Vertentes) iam para o fim da lista do `/api/macro`, junto das normais, sem peso na
  tendência (`test_sem_o_cos_a_fatia_com_inversor_parado_vence_a_normal`). No empate que sobra, a planta lida pela própria
  fonte vence a que o COS pintou (`test_na_usina_agrupada_a_fatia_verde_do_cos_nao_esconde_a_critica`). Nessa simulação
  as usinas em "sem comunicação" foram de 52 para 18 (de 76), e as 18 são as sem logger no COS ou com o COS também mudo;
- o logger de VÁRIAS plantas (mais de uma ligada, ou a lista no nome: "Segredo 1.1 e 1.2", "Tucano 1 e 2") só troca com
  tudo gerando, e a planta fica com a quantidade de inversores dela (o logger soma as outras);
- conta de inversores que o COS não mandou (None) fica desconhecida: sem "0/0", sem "10/10 parados", `inv_off` None (quem
  lê o `inv_off` já confere `isinstance`: `_comm_status`, `cor_porque`, a soma das plantas, o `+x.inv_off || 0` da tela);
- na troca: `strings_faltando` 0, `strings_ativas` e `diferenca` vazias (a corrente por string não se soma pelo logger,
  decisão de 15/12/2026), `qtd_inversores` = a do COS, a temperatura vazia (a da última leitura da fonte, horas atrás,
  acendia o alarme de 50 °C) e `via_cos` = {lido, kw, inv_on, inv_tot, loggers, antes: "sem_comm"}. A causa diz as duas
  coisas: "API PV sem resposta agora (última leitura 13:40) · o COS lê 10/10 inversores, 850 kW às 14:05".
O `via_cos` vai às plantas (`_somar_partes_da_usina`), à Entrada (`_entrada_tempo_real_build`, `_entrada_partes`), ao
ao vivo (`_entrada_tr_strings_de` / `_entrada_tr_strings_ao_vivo`, que tira o do build quando o de agora não tem) e à frase
da cor (`sala_controle.cor_porque`). O guarda de telemetria não desfaz a usina pintada pelo COS e passa pela mesma régua a
que ele põe em `sem_comm` (só a não agrupada; a agrupada vai planta a planta). A `/api/data` segue dizendo a verdade da
API PV: o COS não entra na tabela.

**O erro da API PV (`fonte_sem_resposta`).** O `process_plant` marca a linha quando a API PV dá ERRO (exceção, tempo
esgotado, o disjuntor aberto); a resposta vazia não marca. As passadas 2 e 3 trocam a linha marcada pela vazia (a marca é
a da última tentativa, `_pv_so_a_marca_mudou`); a linha histórica leva a marca só desta volta (como o `fora_da_fonte`). A
causa vira "A API PV não respondeu agora · última leitura HH:MM", e a frase da cor, "a API PV não respondeu agora".

**De onde vem o retrato (o contrato, idêntico no Nexus).** `POST /api/cos/retrato`, servidor a servidor: fora do portão da
sessão (`_rota_publica`, só o caminho exato), chave `X-Cos-Chave` = HMAC-SHA256 da `NEXUS_SSO_CHAVE` com o rótulo
`nexus/cos/retrato/v1` (sem a chave, ou com menos de 32 caracteres, 404). Corpo `{versao: 1, gerado_em, copia_lida_em,
velha, erro, usinas: [linha]}`, horários de Brasília sem fuso. 401 chave; 400 só o que é do retrato INTEIRO (forma,
versão, `gerado_em` mais de 5 min no futuro); 413 corpo > 1 MB ou > 600 usinas. Uma linha ruim não recusa as outras
(revisão de 19/12/2026): a de campo inválido (`kw` em texto, `id` vazio, NaN) ou de id repetido é DESCARTADA, e a de
`lido_em` mais de 5 min no futuro fica sem a hora (`lido_em` None, `fresca` falsa); o 200 traz sempre `{"ok": true,
"usinas": as aceitas, "descartadas", "descartada_motivo": o da primeira ou null, "sem_hora"}` (o Nexus lê os cinco), e o
erro, `{"ok": false, "motivo"}`. Grava `cos_retrato.json` no `_CACHE_DIR`
(temporário + troca atômica; o worker e o web leem o mesmo arquivo, `cos_retrato.ler` relê só quando muda). Retrato de
outro dia não vale. Sem retrato, a saída é a de antes, e o rollup nem abre o cadastro.

**A ligação (`cos_retrato.ligacao`), só os loggers (`fonte` SCADA Grid; o SunOP do COS é a mesma API da Athon).** Em
ordem: a tabela fixa `APELIDO` (a mesma `COS_APELIDO` da Sala, pelo id do logger ou pelo código; o teste confere as
duas); o código do cadastro (`_cos_por_codigo` = o `sala_cos.plantas_por_codigo` da `/api/sala/cos/plantas`), o exato
ou, sem ele, o SEM o prefixo do cliente quando esse existe no cadastro e é o único com esse final (`codigo_do_cadastro`:
o COS manda "THPN-SGD100", "THPN-ARA100", "THOPEN-ITA100" e o cadastro tem "SGD100", "ARA100", "ITA100"), e, com várias
plantas no código, o número (`numeros_do_cos`: o do fim do nome, inteiro, com o ponto e o romano: "Junco 2.1" é a Junco
2.1, não a sub-usina 2 do COS; sem número no nome, a sub-usina); depois, o nome INTEIRO igual (sem acento e sem caixa;
`COS_LIGA_PELO_NOME`, ligado em 19/12/2026), só quando ele dá UMA planta na Sala. Sem escolha certa, NÃO liga: vai para
`sem_par` com o motivo. Diferente da tela: o servidor não casa por nome PARECIDO (variantes, número cortado: foi o que
ligou a Céu Azul 1 às três) e não liga uma planta só do código a uma usina do COS de OUTRO número (a tela liga a "Irecê 1"
à Irece 2; o servidor não).

**A cobertura (COS de 15/12, cadastro e Entrada de 18/12; `tests/fixtures/cos_ligacao_18_12.json`).** Das 166 usinas do
COS, 156 são loggers. Pela tabela e pelo código ligam **119** (tabela 8, código 45, código + número 66; o prefixo trouxe
as Segredo, a Aruanã 1, as Itajá, as Diamantino, as Caicó, a Bernardino, a Canarana 1 e a Ribeirão Cascalheiras). Com o
nome inteiro igual (ligado), **150**. Não ligam **6**: Topázio (Matão 2), Sorocaba 1, Vertentes 2, Belo Jardim 1 e
Paranavaí 1 (o código sem planta no cadastro e o nome do COS diferente do da Sala) e a Irecê 1 (o código dá só a Irece 2).
Dos 31 que só o nome liga, 28 são o cadastro sem a ligação "Plataforma · plant_id" (Aparecida do Taboado, Inhapi, Rodrigues
2.x, Alto Paraná, Nova Londrina, Colorado, Cipó Guaçu, Sapopema, Santo Anastácio, Alvares Machado, Canarana 2, Iramaia
II, Gravatá II), 4 a Ceilândia II (o código tem as 4 plantas sem o número do COS), 2 a Nova Iguaçu 2.x (sem código no
COS), e a Ipixuna 2 e a Coração 1 (a única planta do código é a de outro número). O caminho que não depende de nome é
completar o de-para do cadastro. Na conta do caso: das 98 linhas sem dado ou sem comunicação da `/api/data` de 18/12 às
11:12, **76** têm logger ligado (56 só pela tabela e pelo código); o resto é a usina sem logger no COS (Sol Maior,
Sarandi, Santo Antônio da Platina, Fernandópolis...) ou dos 6 acima.

**A tela e o diário.** A Sala lê `GET /api/sala/cos/retrato` primeiro (`pegaCos`: o formato da `/cos/usinas` do Nexus,
com `ligadas` e `sem_par`; sem retrato de até 10 min, os mesmos do servidor (`COS_RETRATO_TELA_MIN` =
`RETRATO_VELHO_MIN`; eram 30 e a tela mostrava por 20 min um COS que a cor já não usava), `{"ok": false, "sem_retrato":
true}` e ela pede ao Nexus como antes); a linha leva `vc` (o `via_cos`), o lado a lado conta a usina pintada pelo COS como
a fonte sem comunicação, e a aba Strings diz "A cor é a do logger do COS" (as strings são as da última leitura da fonte e
não entram na conta). A rota está na ponte (`leitura_nexus._GET`). O diário (`/api/sala/largada`) ganha, por volta,
`sem_resposta` e `lidas_pelo_cos` (este só com retrato) e, com retrato, o bloco `cos` (`cos_retrato.resumo`, com as
`descartadas`).

**Prova.** `tests/test_cos_retrato_18_12.py` (o vetor da chave, 401/400/413/404, a linha ruim descartada e a hora no
futuro, a gravação atômica, a ligação, o prefixo, o nome único e a cobertura acima, a régua com o PAROU com e sem alarme,
a pouca luz, as contas desconhecidas e a cópia velha, a frase da cor, o rollup com e sem retrato, o guarda, a Entrada e o
ao vivo, a marca e o diário, e o `pegaCos` no node). A saída sem retrato foi comparada valor a valor com a de 02d6f6e
(rollup, plantas da Entrada, strings e ao vivo) com a `/api/data` real de 18/12 às 11:12, 14:08 e 19:30. No ar:
`/api/sala/largada` → `cos` (quantos loggers ligaram, de quando é o retrato) e a `/api/sala/cos/retrato`.

## Banco da Thopen: o kWh do dia conta do começo da produção (16/11/2026)

**Para que serve.** O "Hoje kWh" do drill, o PR do dia e a geração por dia da fonte Thopen · Banco de dados saem do
contador `daily_active_energy` do `public.raw_inverter`, em duas consultas do `app.py` com a MESMA régua:
`_pg_geracao_periodo` (usina × dia) e `_pg_pr_build` (inversor, hoje). A terceira, a geração por inversor por dia (a
geração pivô), saiu em 02/12/2026 com a aba Geração do Monitoramento.

**O caso.** O contador não zera à meia-noite. Até 16/11 a conta era o MAX depois da 1ª queda do dia. Na Aparecida do
Taboado 1 cada inversor tem duas séries de leitura intercaladas (:00/:05 e :03:45/:08:45): das 00:00 às 05:30 uma delas
repete o total de ONTEM depois de a outra já ter zerado, e o MAX ficava com o de ontem até hoje passar dele (Inversor 1.1:
350,9 kWh na tela com o contador em 174,9; 13 inversores em 16/11, e 14/11 e 15/11 gravados a mais). Apareceu ao conferir o
banco com o SCADA da Grid para a Sala de controle.

**A régua.** A conta começa na 1ª leitura do dia COM potência (`t_prod`): resto de ontem só existe antes de o inversor
gerar. Duas ressalvas: (a) quem só zera DEPOIS de começar a gerar (Guaratinguetá V, 11/11) começa na queda que parte do
valor que o contador trazia na 1ª leitura do dia (`t_acorda`); (b) dia sem nenhuma leitura com potência segue a régua da
1ª queda. Sem parâmetro (nenhum limite de hora ou de minutos).

**Reprovadas na mesma prova** (não voltar a elas): contar da ÚLTIMA queda (uma das séries zera perto das 23:55 e o dia
fechado virava 0: quebrava 18 casos certos); contar só leitura com potência (na São Bento V a potência vem zerada com o
contador andando: 1.755 virava 1.113, 23 casos); tirar as leituras iguais ao total de ontem (zerava o 13/11 da Taboado 1).

**Como provar.** A verdade independente é a 1ª leitura do dia SEGUINTE, que ainda carrega o total do dia. Em 01-15/11 e
12-31/10 (5.983 inversor-dias): a régua nova muda 41 (39 da Taboado 1), acerta os que a antiga errava ali e não quebra
NENHUM caso que estava certo; em outubro não muda nada. Os valores novos da Taboado 1 batem com o BD_Thopen (14/11,
Inversor 1.1: 513,9; a antiga dava 559,3). Antes × depois das três consultas reais em 13-16/11: só a Taboado 1 muda (13
inversores hoje, 39 inversor-dias, 3 dias da usina). Fora da Taboado 1 a prova do dia seguinte ainda acusa ~100
inversor-dias iguais nas duas réguas (Santa Bárbara I, Guaratinguetá V, Ibaté 1 e 2, Piracicaba I): não investigado.
Teste: `tests/test_pg_kwh_dia_inicio_producao.py` (as duas consultas com a régua e a régua em Python nas séries reais).

## Tokens

**Dois arquivos, dois donos.** O `tokens.txt` (raiz) é **semente**, formato `CHAVE=VALOR`, editado
por gente e carregado no ambiente no boot. O `plataforma/tokens_runtime.json` é **estado**: o app
escreve nele (chaves `plat`, `sunop`, `axis`, `se_cookie`) toda vez que renova um token. Não junte
os dois — o app reescrevendo o `tokens.txt` apagaria comentários e arriscaria as outras ~20 chaves
numa corrida com quem estivesse editando à mão. Gravação é atômica (`.tmp` + `os.replace`) sob lock,
porque várias threads renovam tokens diferentes ao mesmo tempo e agora todos moram no mesmo arquivo.
Os antigos `*_token.txt`/`se_cookie.txt` foram migrados sozinhos e renomeados para `.migrado` — não
adianta colar token neles.

O token da Plataforma é **manual**: tem CAPTCHA e MFA, não auto-renova. Vale **7 dias** (medido no
`exp` do próprio JWT). **Hoje ele é só reserva de tudo:** trackers e combiner vêm da API PV desde
22/09/2026, e a curva de strings dos DIAS ANTERIORES vem em **corrente pela API PV** desde 28/09
(`_spv_day_records_hist` → `custom_query` v2 com `period`+`day`: a usina inteira, um registro por minuto,
~5 s — 1 consulta da cota histórica, com a mesma reserva da combiner). Ele só entra, em **potência**
(`/v2/relatorios/trygenerate`), no inversor ou na usina que a API PV não tiver em corrente (Levi: "se
tiver histórico de corrente, deixa corrente, se não tiver pega potência"). O histórico de corrente foi
dado por impossível em 15/06 por um teste feito na Matão 1, que parara de reportar em 12/06 — não
provava nada. No mesmo 28/09 a tela deixou de culpar a fonte: a rota diz o `motivo` do vazio (e
`faltando`, por inversor; `motivo_api` quando a API PV não trouxe a corrente) e a unidade de cada
inversor (`unidade`: A ou W — antes a potência saía com eixo de corrente). Só `sem_curva_na_fonte`
diz que a fonte não tem. `/api/tokens` mostra este token como reserva, alarmando só nesta tela.
Quando ele vence, o combiner de reserva recebe `HTTP 401`; um disjuntor abre no primeiro 401.

**Como renovar:** colar em `/tokens`, ou o userscript do Tampermonkey (`plat_token_autocapture.user.js`), que posta
em `POST /api/pv/trackers/token` com `{"token": "..."}` **e a chave no cabeçalho `X-Gridco-Chave`**. A rota passa pelo
portão (o userscript roda na origem da PV, sem a sessão daqui) e, até 10/10/2026, gravava qualquer coisa com cara de
JWT: a revisão adversarial da "porta única" mostrou que qualquer um na internet trocava o token (um forjado com `exp`
em 2099 vence o verdadeiro pela regra da validade maior e a tela /tokens passa a dizer "ok") e zerava o cache de
trackers a cada pedido. Agora, com `DASH_PASSWORD` (servidor), sem a chave é 401 e nada muda. A chave é gerada por
`_plat_chave()` na 1ª visita logada a /tokens ("Mostrar chave"), mora no `tokens_runtime.json` (`plat_chave`) e não muda
sozinha; vazou, apague essa entrada e a próxima visita gera outra. Pedido de fora nunca gera chave, e chave não gerada
recusa tudo. Sem `DASH_PASSWORD` (dev local) a rota segue aberta, como o resto do app. Não dá para validar o JWT na fonte
em vez disso: a Plataforma é frágil (502 por 15 min a ~3,4 req/s em 26/06) e cada POST de fora viraria um pedido nela.
Teste: `tests/test_plat_token_chave.py`. O `tokens_runtime.json` é relido a cada uso, então vale na hora, sem reiniciar. `_plat_token()` escolhe
entre o `PLAT_TOKEN` do ambiente e o arquivo **pela validade maior** — o ambiente é só semente de
boot. Não inverta essa ordem: com "ambiente primeiro", uma semente velha no `tokens.txt` sequestra
a renovação e colar token novo não muda nada (aconteceu em 25/07).

Os demais (SunOp, Axis, SolarEdge, API PV) se renovam sozinhos.

**O `GRIDCO_SQL_TOKEN` também grava em nome do OS Creator** (desde 07/09/2026). O app de desktop
não carrega o token: manda a alteração para `/api/tickets/...` com o JWT do login do Fracttal, a
plataforma confere quem é (`tickets_relay.identificar`) e grava com o token daqui — só nas abas
de `tickets_relay.ABAS`, carimbando o nome verificado no diário e deixando rastro em
`logs/tickets_relay.log`. Essas rotas passam pelo `_auth_gate` por isenção explícita (gate
próprio no handler, como `/api/campo/`). E como o túnel troca de endereço a cada subida, o
`_tunnel_url_loop` publica a URL atual no banco (`os_creator/plataforma`) — é de lá que o app a
lê. Sem essa publicação o app fica só-leitura, então **restart da plataforma = URL republicada**. Ele só sobe no PC
Windows (02/11/2026): no servidor não há túnel.

## Recoleta pela API PV para o Conversor Grid Co. (13/11/2026)

Levi: "deve ter algum campo para fazer uma recoleta pela API... a pessoa seleciona a usina, o período, se quer recoletar
geração, ETM... o que não está batendo fica em amarelo". O Conversor (`coleta API PV/ferramentas/conversor`) roda no PC
de cada um e NÃO leva a senha da API PV (o coletor já distribuiu a senha dentro de um .exe uma vez). Ele pede aqui, que
já entra na API sozinho, recebe o dado CRU e faz o de-para (aba Equipamentos) e a comparação com o BD do lado dele.
Nada é gravado: nem BD, nem cache.

- **Rotas** (`_rota_publica` as deixa passar; gate no handler): `GET /api/recoleta/apipv/plantas` (id, nome cru da API,
  nome do cadastro; só a conta principal, a da coleta do BD_Thopen) e `POST /api/recoleta/apipv` `{ids, ini, fim,
  geracao, etm}` → `{plantas: {id: {nome, inversores, dias: {iso: {ger: {nome do supervisório: kWh}, ipoa, ghi, erro}}}},
  chamadas, restam}`. Lógica pura em `recoleta_apipv.py`; a rota dá a `_recoleta_post` (conta principal, 401 renova o
  token uma vez, lê a cota nos cabeçalhos) e a lista de plantas.
- **Mesmas chamadas e mesma régua do coletor** (`coletar_pvoperation.py`): `plant_devices` para o nome do inversor,
  `custom_query` energy (Eday) e meteo (dia fechado, trapézio, os mesmos campos de POA e GHI). Eday nulo não vira 0; GHI
  todo zero é nulo (estação sem piranômetro horizontal). Só dia fechado no fuso de Brasília (`hoje_br`: o servidor é UTC).
- **Custo**: o `custom_query` gasta a cota histórica da conta (800/dia, 200/h, a mesma da combiner e do coletor da noite).
  Três travas: `_pv_cota_permite` (a reserva de 300/dia e 20/h da coleta da noite, antes do pedido e a cada dia),
  `TETO_DIA` próprio (150 por dia, `RECOLETA_TETO_DIA`, em memória: o restart zera) e o tamanho do pedido
  (`MAX_PLANTAS` 8 × `MAX_DIAS` 7; o Conversor fatia). Disjuntor da API PV aberto = 503.
- **Chave** (`X-Recoleta-Chave`): `RECOLETA_CHAVE` do ambiente ou, sem ela, HMAC-SHA256 da senha da API PV
  (`PV_PASSWORD`) com o rótulo fixo de `recoleta_apipv.ROTULO` — o servidor e o PC do Levi chegam à mesma chave sem
  configuração nova, e ela não revela a senha. O Conversor a lê do arquivo "Conversor Grid Co - recoleta.txt" na pasta
  "1. Performance" (a das versões). Trocou a senha da API PV: gerar o arquivo de novo (o CLAUDE.md do Conversor diz como).
- Testes: `tests/test_recoleta_apipv.py` (chave, fuso, limites, nulo não vira zero, ETM em kWh/m², cota, teto, dia que
  falha, a rota sem chave, com chave e com o disjuntor aberto). A API PV é dublada.

## Recoleta por fonte para a Coletas do Nexus (17/11/2026)

Levi: "quero formas de coletar os dados novamente pelas nossas fontes de dados e gerar uma planilha para colar nos BDs";
"Sim, todas"; acesso "só quem é do setor Performance" (a trava é do Nexus: tela "Recoleta pelas fontes" em Base >
Acessos; a chave daqui é uma só). Uma rota por fonte, o MESMO contrato, nada gravado em BD nenhum.

- **Rotas** (`_recoleta_por_fonte` no app.py): `GET /api/recoleta/<fonte>/plantas` -> `{plantas: [{id, usina (aba do
  BD), destino}], max_dias, max_plantas, paga, teto, cota_restante}` e `POST /api/recoleta/<fonte>` `{ids, ini, fim,
  geracao, etm, chuva, simular}` -> `{geracao: [{usina, inversor, data, kwh}], escalares: [{usina, data, coluna,
  valor}], avisos, dias_fora, consultas, cota_restante, teto}`. `simular` não busca: só o custo, antes de a pessoa
  confirmar. Fontes: `pg`, `scada`, `apipv`, `solaredge`, `oem`, `sunop`, `chuva` (`recoleta_fontes/<fonte>.py`; a
  interface em `recoleta_fontes/__init__.py`). A `/api/recoleta/apipv` do Conversor 1.0.14 (formato cru) fica; o formato
  do contrato sai nela com `?formato=bd`.
- **Chave** (`X-Recoleta-Chave`): a do Conversor (RECOLETA_CHAVE ou HMAC da PV_PASSWORD) OU a da Coletas
  (`recoleta_apipv.chave_do_nexus`: HMAC da NEXUS_SSO_CHAVE com `nexus/coletas/recoleta/v1`; sem a NEXUS_SSO_CHAVE ela
  não existe). A conta do outro lado: `nexus/performance/coletas/servico.py`.
- **Regras comuns** (`recoleta_fontes/comum.py`): de-para pela aba Equipamentos (`Mapa`, a chave de nome do coletor,
  duas grafias para destinos diferentes não casam) e a aba do BD_Thopen pelo `rotear`/RENOMES do coletor (cópia: mudou
  lá, muda aqui); só dia fechado em Brasília, no máximo 7 dias; **nulo não vai na resposta** (conta no aviso); **dia em
  que menos da metade dos inversores DEVOLVIDOS veio > 0 = fonte fora** (`dias_fora`, a régua da trava do coletor,
  pelas linhas e não pelo cadastro: pedir uma UG da Ipixuna não pode virar "fora"; a Crateus, com 40 de 50 parados de
  verdade, cai aqui todo dia, e a Coletas mostra o aviso). Cada fonte devolve o inversor sem leitura como nulo para essa
  régua enxergar. Coluna dos escalares: o cabeçalho do BD quando a fonte sabe ("IPOA (kWh/m²) ETM" da Athon) ou o
  apelido "IPOA"/"GHI"/"Chuva" (o `AbaBD.col` do Conversor casa os dois).
- **Custo**: teto do dia por conta (`comum.gastar`, em memória: o restart zera; `CONTA_DE` junta a chuva com a apipv e o
  Conversor divide o mesmo contador). apipv/chuva 150 (`RECOLETA_TETO_DIA`) + a reserva da coleta da noite
  (`_pv_cota_permite`); oem 100 (`RECOLETA_OEM_TETO_DIA`) com a cota lida dos cabeçalhos da própria oem@ (o `_pv_cota` é
  um só e mistura as contas; a oem não escreve nele); sunop 150 (`RECOLETA_SUNOP_TETO_DIA`) + `_sunop_pausa` e o
  `SUNOP_TETO_DIA` da máquina, tudo pela `_sunop_req` (conta no extrato como `analog_values:outro`). pg, scada e
  solaredge não gastam cota (solaredge: uma recoleta por vez e em série, contra o throttling).
- **Por fonte, o que difere do coletor de propósito**: nulo em vez do `or 0` (solaredge, oem, sunop: "0 nunca cobre
  dado"); pg recusa dois dispositivos no mesmo destino (o coletor gravava o último); scada pega o MAIOR contador desde a
  1ª leitura com potência (é o que o código do coletor faz desde 12/10, a Cedro zera à noite) e usa a configuração
  `USINAS` dele (essas usinas não têm "Usina Supervisório"); solaredge corta o dia no fuso da usina (Cuiabá) e espelha a
  irradiância da 1 na 2 (Colíder, Xavantina).
- **scada: ETM e multimedidor iguais ao coletor desde 25/11/2026** (Levi: "só tá puxando ETM de Cedro 1 e 2";
  "atualize as coletas"): `ETM` e `MEDIDOR` são cópia do `coletar_greenyellow.py` (o `test_igual_ao_coletor_da_noite`
  compara tabelas e funções). Cedro pelo maior acumulado; Irecê 2 pelo contador que não zera à meia-noite
  (`irradiacao_pelo_contador`); PE II só GHI, em kWh/m², a mediana do fim do dia (`irradiacao_fim_do_dia_kwh`, a coluna
  GHI da PEII nasceu em 25/11); Multimedidor da Rio do Peixe pelo relé 3, potência exportada integrada
  (`energia_exportada_do_dia`), junto com a geração. O "só vazio" do coletor não se aplica aqui (a Coletas compara com
  o BD ao montar a planilha): sai em aviso nas abas `so_vazio`.
- **scada: Rio do Peixe 1-20 em sequência desde 26/11/2026**: o scadaGridco renumerou a usina (era 21 equipamentos, o
  15 cópia do 14) e o de-para velho do coletor (11-14 e 16 = 3.x, 17-21 = 4.x) gravava 4.1-4.4 com o valor do 4.2-4.5
  desde 13/11 e o 3.5 com o do 4.1 desde 16/11. Agora 11-15 = 3.1-3.5 e 16-20 = 4.1-4.5, igual ao coletor, e o
  `FORA_DE_PROPOSITO` ficou vazio. Conferido ao centavo contra o export do supervisório da Apolo (12, 14, 17 e 24/11).
  O de-para do TEMPO REAL (`scadagridco.FONTES["apolo"]`) só acompanhou em 28/12/2026, com a chave velha e `apelidos` (ver
  "Rio do Peixe I e II", na seção do scadaGridco); desde então um teste compara os dois.
- **scada: Ponto Belo e Macaíba 1 desde 14/12/2026** (13 plantas): o coletor as ganhou em 08 e 09/12 (`28ebd58`,
  `1eb2f87`) e a cópia daqui não acompanhou; o `test_igual_ao_coletor_da_noite` ficou vermelho até alguém olhar.
  Vieram o de-para (Ponto Belo 1-10 = 1.1-1.10; Macaíba 1-8 = 1.1-1.8 e 9-15 = 2.1-2.7, as duas "só vazio ou maior"),
  a ETM das duas e a regra `irradiancia` (`irradiacao_pela_irradiancia`: a estação só manda W/m², o dia é a integral;
  dia com buraco fica nulo), agora também comparada com o coletor no teste. **Teste vermelho desse arquivo = o coletor
  mudou: portar no mesmo dia.**
- **scada: Linhares 1 da AXIS desde 22/12/2026** (14 plantas; no coletor desde 16/12, `4c925f4`; o teste acima ficou
  vermelho seis dias). Equipamento N = Inversor 1.N, "só vazio ou maior", sem ETM. **Há duas Linhares 1 no cadastro**
  (Levi: "saiba diferenciar!"): a da Axis é a aba "Linhares 1" do BD_Performance, 10 inversores, id `linhares` do
  scadaGridco; a da Thopen é a aba "Linhares" do BD_Thopen, 4 inversores, pela API PV. Como a tela mostra só o nome da
  aba, toda recoleta dela sai com o aviso de qual é (`HOMONIMAS`). Outra usina de nome repetido nesta fonte entra lá.
- **Riscos conhecidos (17/11)**: o IPOA da SolarEdge pela régua do coletor veio 0,26-0,71 kWh/m² no 05/11 (dia de sol) e
  o coletor não gravou de 06 a 16/11: conferir com chamada real antes de confiar; a Tupi Paulista por inversor no
  `energy` só entra no 400 "grande demais" e nunca foi testada na API de verdade; a comparação valor a valor do porte do
  pg com o SQL do coletor ficou para o servidor.
- **A lista de usinas sai na hora** (Levi, 18/11/2026: "está demorando muito para aparecer a lista de usinas, lamentável";
  medido: apipv/chuva 37,6 s quando os 5 min do `get_plants` venciam, SolarEdge 44 s na 1ª): apipv e chuva servem a
  última lista boa (`_RECOLETA_PLANTAS`) e renovam em fundo; a SolarEdge guarda os sites 6 h e, sem eles, monta a
  lista da tabela do tempo real (`_se_cache`, "planta" vem null nesse caminho). O POST continua indo à fonte.
  A lista boa da apipv/chuva também fica em `recoleta_plantas.json` (`_p_cache`, fora do git) e o processo web a
  aquece no boot: medido às 18:11 de 18/11, logo depois do deploy d6b7f2c, a 1ª lista da apipv esperou a API PV 40 s e
  a da chuva, pedida junto, deu 502 (o `/plants` passou dos 30 s). Com o arquivo, o processo novo responde na hora com a
  de antes do reinício; sem ele, pedidos juntos esperam uma ida só à fonte (`_RECOLETA_PLANTAS_LOCK`). Prova: as 7
  `/plantas` em paralelo logo depois de um deploy, todas 200 e abaixo de 2 s.
- Testes: `tests/test_recoleta_fontes.py` (comum, apipv, chuva, rota, chave do Nexus) e um por fonte
  (`test_recoleta_pg/scada/solaredge/oem/sunop.py`), todos com a fonte dublada.

## OS Creator na web — proxy `/os/*` (12/09/2026)

O card "Criar OS" da Entrada abre o OS Creator dentro da plataforma. O serviço NÃO mora aqui: é `os_creator/os_web`
no repositório Grid-Co-CODE/oem (clone em `C:\GridcoBuild\oem`), waitress em 127.0.0.1:5090, lançado por
`deploy/os_web.cmd|.vbs`. O `app.py` só faz o proxy (`os_web_proxy`, `OS_WEB_URL` no tokens.txt), no molde do
`/gemeo/*`, com uma diferença: repassa o cookie `os_sessao` (Path=/os) nos dois sentidos — a sessão do Fracttal é de
cada pessoa, não há senha compartilhada. O `_auth_gate` cobre `/os/*`: primeiro o login da plataforma, depois o do
Fracttal. Serviço fora do ar → 503 com texto. Testes: `tests/test_os_web_proxy.py`. Detalhes: `docs/os-creator-web.md`
no repositório oem.

### Última OS no drill do inversor (25/09/2026; recolhida e com a observação desde 28/09)

Bloco "Última OS" no inversor aberto, com três abas pelas marcas que o Fracttal já dá: **Performance** (etiqueta
PERFORMANCE), **Religamento** (tipo Religamento/Religamento Remoto, a mais nova entre a do inversor e a da usina) e
**Chamado** (etiqueta CHAMADOS); cancelada nunca conta (`_frac_ultimas_os`, rota `GET /api/fracttal/ultima-os`). A
linha **"Observação da OS"** é o `note` do REST — o mesmo campo que o card do ticket de strings lê. O bloco nasce
**recolhido** (Levi: "vir recolhida como padrão e abre caso eu clique") e só pergunta ao Fracttal quando abre
(`toggleUltOs`): antes todo inversor aberto fazia a pergunta, e a cota é de 200/min para a empresa inteira. Testes:
`tests/test_ultima_os_inversor.py`.

### OS de tracker criada direto da plataforma (25/09/2026)

Botão **Criar OS** no cabeçalho da aba Trackers (toda fonte com drill de trackers). No modo OS o clique no chip
**marca** o tracker (fora dele, segue ocultando no gráfico); o drill oferece "Marcar os N parados sem ticket". A janela
pede responsável, programada (padrão: **agora + 1 dia**, como a Tradicional do OS Creator), observação e "Gerar
ticket", e cria **pela API do OS Creator** via proxy (`POST /os/api/performance/criar`, o mesmo corpo do `perf.js`),
com a sessão do Fracttal de quem clicou — a OS sai no nome dessa pessoa. Plano "Verificação de Tracker Parado" (o da
Estrutura Trackers, `linkar=false`), uma OS por tracker. Regras que o código segura:

- **Incidente = "parado desde"** da plataforma: `GET /api/trackers/parado-desde?fonte=&plant_id=&trackers=`, a mesma
  varredura da curva da lista de parados (`_trk_parado_desde_hist`), com o livro do tracker_watch como reserva só na
  API PV. A rota devolve a **origem** de cada hora: "livro" é a hora da DETECÇÃO e a janela avisa "confira" — numa
  máquina sem a curva, a Embu Guaçu 2 deu "desde 23:28" de hoje para trackers parados havia dias.
- **Ativo do Fracttal pelo de-para** (`Code Fracttal` de `trackers_depara.xlsx`) casado contra
  `/os/api/performance/alvos`; a usina, contra `/os/api/performance/usinas` (o OS Creator exige o nome EXATO). Sem par,
  a pessoa escolhe na lista. De-para não "casado" (ou trocado à mão) põe "(supervisório: TRKnn)" na observação.
- **Tracker com ticket aberto** (ou ticket da usina inteira) recebe a OS **sem** ticket novo — senão a planilha teria a
  mesma parada duas vezes. Como a caixa do OS Creator é uma por pedido, os pedidos saem por usina × hora da parada ×
  ticket, com no máximo 5 OS cada (o proxy desiste em 180 s).
- Resposta ilegível (tempo esgotado, proxy fora) = **pode ter criado**: os trackers saem da seleção e a janela manda
  conferir no Histórico antes de tentar de novo. Sem sessão do Fracttal (401) a janela oferece o login e segue sozinha.

Testes: `tests/test_trackers_os_plataforma.py` (rota + regras puras no node).

### Investigar ativo: botão direito no inversor do drill (26/10/2026)

Levi: "Gostaria de poder clicar com botão direito do mouse em cima do inversor e ter a opção 'Investigar ativo'. Vai
aproveitar o pré carregamento de histórico de OS do OS Creator filtrando esse ativo, deve mostrar o período filtrado e eu
devo conseguir fazer novos filtros e pesquisas pela visão. Vai abrir uma sub janela sobrepondo a tela dando um blur de
fundo que nem quando vamos criar OS."

- **O menu** (Monitoramento, `gcMenuAtivo`): o botão direito na linha do inversor do drill (o `.gc-chip` com
  `data-inv-usina`, posto só no inversor de verdade com a usina da linha) abre "Investigar ativo", no tema da tela, sem
  emoji, em **toda fonte** com drill de inversor, não só nas do Criar OS. A marca do chip é o único portão: fora do
  inversor (e no protótipo, que não tem a marca) o botão direito é o do navegador; no inversor, o nosso cancela o nativo.
  O nome da usina vem da **linha que abriu o drill** (`buildInversores(pid, r.usina)`); o `RD.pv` achado pelo `plant_id`
  ficou só de reserva. Caso que corrigiu a regra (26/10/2026): o portão era o `_OS_FONTES`, e a Colider 2 é da RenoGrid
  (SolarEdge, sem Criar OS); o Levi clicou no "Inversor 1.6" e veio o menu do navegador, embora o chip estivesse marcado
  e a rota achasse `CLD200-INVR1.6` pelo nome. Onde o ativo não for achado (o inversor desligado chega com o serial,
  `7E05ABED`), o menu aparece igual e a janela abre com a usina inteira e o aviso do OS Creator. Quem não abre o OS
  Creator para no portão do Nexus dentro da janela, como no Criar OS. Fecha com Esc, clique fora, rolagem ou outra janela.
- **O ativo** (`GET /api/fracttal/ativo-do-inversor?usina=<nome da linha>&inv=<nome da fonte>` → `{codigo, origem,
  usina_fracttal}`): o código GRAVADO no cadastro (`_frac_cod_gravado`, Modo de-para) e, sem ele, o derivado do nome
  (`{CODE-BASE}-INVR{N.M}`, a régua do `_frac_inv_code`) com o code-base do índice que JÁ existe em memória ou no disco
  (`_frac_codebase_sem_varrer`: um clique não dispara a varredura de ~150 páginas do `_frac_codebase_index` frio). A
  usina vai com o nome do Fracttal (`_fractall_da_usina`, a régua do `/api/os-creator/fractall-usinas`, que passou a
  usá-la). Nada vai ao Fracttal nem à API PV; está no `_GET` do `leitura_nexus` (ponte e gestor leem). Sem código (índice
  frio, usina sem de-para, a leitura que falhou), a janela abre igual: o OS Creator acha pelo número do inversor na usina.
- **A janela:** `/os/historico/ativo?codigo=&usina=&nome=&rotulo=` + `janela=1`, a do OS Creator no Nexus
  (`nexus/torres/oscreator/README.md`, "Investigar ativo"), no MESMO `gcDeparaJanela` do Criar OS e do de-para. No
  embutido quem abre é a Entrada (`{gc:'investigar', href}`, aceito só da mesma origem e só para `/os/historico/ativo?`).
  O histórico é a lista da Visão COS (30 dias, "Todos"), sem busca a mais no Fracttal; o código é conferido lá, no
  catálogo de ativos do disco (o derivado errado, a Pharma II, vira aviso e a procura pelo nome).
- **No PC aberto direto** (sem o Nexus), o `/os/*` da plataforma vai ao 5090 do oem, que só ganha a tela quando o Levi
  mandar sincronizar: até lá, 404 na janela.

Testes: `tests/test_investigar_ativo.py` (a rota com o gravado, o derivado pela memória e pelo disco, sem índice, sem
parâmetro, sem ir ao Fracttal; a classificação; o menu e a Entrada; o clique rodado no node, com e sem o código, solto e
embutido; o caso da Colider 2 com a linha e o drill que o servidor serviu: o drill da RenoGrid marca o inversor com a
usina da linha, e o botão direito no node abre o nosso menu, barra o nativo, deixa o nativo fora do chip e abre a janela).
Prova no navegador: uma bancada que serve o Monitoramento e responde as rotas com os JSON gravados do servidor (sem rede
para fora), clique direito de verdade no chip, solto e dentro de uma moldura.

## Qualidade de dado: clipping e valor travado (pvanalytics, 17/09/2026)

`qualidade.py` (módulo PURO, com teste) embrulha duas réguas do **pvanalytics**. **A coleta saiu do app em 02/12/2026**
(o `_qualidade_loop`, que baixava da API PV, paga, de hora em hora o dia dos inversores da 2C, a `/api/qualidade`, sem
leitor, e a entrada no snapshot); o módulo e os testes dele ficam para quando uma tela pedir. É pandas — nunca chamar no
caminho de uma requisição.

- **Clipping** (`features.clipping.geometric`, sobre o Pac do `day_inverter`). **Tem PISO
  obrigatório** (`FRACAO_MINIMA = 0.10`): o detector marca o topo da curva de sino como platô mesmo
  SEM teto nenhum. Medido: sino liso sem teto = 0,053; com ruído de 2% já cai a 0,000; clipping real
  vai de 0,193 a 0,649. Sem o piso, usina de céu limpo acusaria clipping todo meio-dia.
- **Valor travado** (`quality.gaps.stale_values_diff`), só em valor **NÃO-ZERO** — zero é assunto da
  régua de inversor desligado, e zero repetido de madrugada é a noite de todo mundo.

**DUAS ARMADILHAS que só o teste de campo pegou:**
1. O `stale_values_diff` marca VÁRIAS sequências no mesmo dia (a madrugada em zero E o platô de
   clipping). Tratar `marcados[0]`/`marcados[-1]` como uma sequência só produziu *"250 kW travado
   desde 23:58 por 9,8 h"* na Sorocaba — 10 falsos positivos. A régua agrupa em blocos **contíguos**
   e reporta o mais longo; não desfaça isso.
2. O `day_inverter` traz leituras a partir de ~23:58 do dia ANTERIOR, então a série de "hoje" começa
   no dia -1. O parâmetro `date` dele é **ignorado** (só existe o dia corrente).

Achados reais na 1ª varredura: Coração 1 (9 inversores em clipping, o pior a 60% do dia),
Coração 2 (3), Altair 1 (1), Tupi Paulista (8 de 20, cravados em 250,24 kW desde 08:15).

**Decisões de 17/09 (tarde):** **clipping NÃO conta como perda** (é de projeto, não de operação —
`QUALIDADE_CLIPPING_E_PERDA=False` e `regua.clipping_e_perda` no payload; não somar às perdas
evitáveis nem valorar em R$) e o recorte é **só a 2C** (`QUALIDADE_PLANTAS = PV_FONTES["2capi"]`;
desde 29/09/2026 inclui a Ipixuna, pelas Santa Cecilia). Ciclo caiu de 80 s para ~11 s. O nome do inversor vem do
`PV_INV_NOMES` porque a conta oem@ não pode chamar `/plant_devices`.

## Ronda de trackers: o mural da ronda do App de Campo (`/ronda/monitor`, `templates/ronda_mural.html`, 18/11/2026)

Levi, 17/11/2026: "Refaça a página Ronda de trackers da performance como um mural de acompanhamento da ronda de trackers
do app de campo"; visto o mockup (`docs/mockups/ronda-trackers-mural/`, só local: tem nome de técnico), "isso tem que ser
clicável e filtrável; de resto sobe".

- **Para que serve:** ver, por usina, se a ronda do técnico está chegando onde há tracker parado: parados agora × a
  última ronda com trackers × a devolutiva (apontados → respondidos). Situações, da pior para a melhor: parado e sem
  ronda de trackers no mês; devolutiva incompleta; última ronda há mais de 7 dias; em dia.
- **De onde vem (nada novo nas fontes):** `/api/ronda/mural?mes=` junta o livro `rondas_app_campo` (o App regrava de
  hora em hora; lido pelo `_rel_sem_rondas_linhas`, o mesmo do relatório semanal, a cada 30 min) com as paradas de
  tracker EM ABERTO do pacote de falhas do mês. A usina casa pelo nome do Fracttal (`disponibilidade.usinas` do
  pacote), que é como o livro a chama; a que não tem esse nome no cadastro sai em `semPar` e a tela diz. **A usina
  que o Fracttal junta com a vizinha** (`nome_no_livro`, Levi, 18/11: "se existir Coração no Fracttal com duas cabines
  pode contar como Coração 2"): o livro tem "Thopen - Coração 1 e 2 - SC", o cadastro tem a 1 como "... Coração 1 ..." e
  a 2 sem nome; as duas caem na linha do livro (mesmo cliente, mesma usina-base, o número dentro do "1 e 2"; com dois
  candidatos não adivinha). A conta mora
  em `ronda_mural.py` (pura, com teste); a rota só lê e guarda o resultado até o livro ou o pacote mudarem.
- **As respostas SEM RONDA contam** (22/11/2026, Levi: "pode fazer as duas e subir"): desde a v368 do App o técnico
  responde os trackers parados pela Ronda › "Ver trackers", sem começar ronda, e essas respostas só existem no livro
  `rondas_trackers_app_campo` (aba Trackers, lido pelo `_ronda_trackers_linhas`, também a cada 30 min): "Origem" =
  avulsa, "ID da linha" começando por "av|", OS e "Início da ronda" vazios. Sem elas, a usina respondida assim seguia
  como "parado e sem ronda". `ronda_mural.avulsas` conta, por usina e mês, os trackers com veredito (ok, nao, na; o
  pulado não conta), um dia de um técnico por linha (o nome sai do livro de rondas pelo mesmo HMAC). A usina com parado,
  sem ronda e com resposta avulsa fica "Respondido sem ronda" (grupo Em dia), e a data que vale para os 7 dias é a mais
  nova entre a ronda e a resposta; o detalhe lista "Respondidos sem ronda, pelo Ver trackers". O livro de trackers fora
  do ar não derruba o mural (`erro_trackers`, dito no rodapé). Em 22/11 o livro ainda não tinha linha avulsa (329 de
  ronda): o mural de novembro ficou igual ao de antes, usina por usina. **Como provar:**
  `tests/test_ronda_mural_avulsas_22_11.py`.
- **O que NÃO chega:** o veredito por tracker DAS RONDAS (normalizado ou não, motivo, ação, observação) não entra no
  mural: ele mostra a ronda (os totais do livro de rondas), não o tracker, e diz isso. O livro por tracker existe desde a
  v360 (`rondas_trackers_app_campo`, contrato em `C:\GridcoBuild\app-campo-docs\_propostas\rondas-trackers-livro`, com o
  motivo e a observação cifrados); ler dele o veredito das rondas é o próximo passo.
- **A tela de antes** (a ronda automática do WhatsApp, em `/ronda/monitor?antiga=1` e na aba "Envio pelo WhatsApp" do
  mural) saiu em 02/12/2026 com o WhatsApp; o `?antiga=1` abre o mural.
- **Cartões clicáveis e filtros:** cada cartão leva à lista já filtrada (Parado e sem ronda → o mural filtrado;
  Devolutiva incompleta → as rondas incompletas); as listas filtram por situação, cliente, região e "só devolutiva
  incompleta". **Como provar:** `tests/test_ronda_mural.py`.

## Strings e trackers no desenho da Sala de controle (`/painel/falhas`, `templates/strings_trackers.html`, 17/11/2026)

**A tela ANTERIOR (`templates/falhas.html`, `/painel/falhas?antiga=1`) saiu em 09/12/2026** (Levi: "esse negócio de
Falhas já foi extinto"). As seções abaixo que falam dela ficam como histórico da régua; o pacote, a régua, os vínculos de
OS e as rotas de gravação seguem: são o motor da Sala de controle e das Ocorrências.

Levi, 17/11/2026: "A parte de string e trackers vai passar por um rework indo para todas as fontes da sala de controle,
quero que avalie como está e deixe ao estilo sala de controle"; aprovado pelo mockup com dado real
(`docs/mockups/strings-trackers-sala/index.html`) com "Sobe o strings e trackers". **O endereço não mudou** (é o da
tela `performance/strings-trackers` no mapa do Nexus); a tela de 20/10 (`?antiga=1`, o link "Tela anterior") saiu em 09/12/2026.

**Abre com o mês inteiro (23/11/2026).** A Performance, na Rodrigues 2: "strings e tracker não mostra o histórico, só o
que está em aberto no momento. É necessário que haja essa visualização". O histórico do mês já estava lá, mas a tela
abria com o "Só parados agora" ligado. O Levi escolheu abrir com todas as ocorrências do mês, as que voltaram e as
abertas (`SO_AB = false`); o botão segue para filtrar. Prova: `tests/test_strings_trackers_abre_no_mes_23_11.py`.

**Período livre (05/12/2026, sugestão se9df9f07d64 do Levi):** "filtro de período livre (ex. 15/10 a 31/10 mostra todas
as ocorrências que cruzaram o período)", alcançando os meses passados. Ao lado do mês: `Período [de] a [até]` e **Ver o
período** (Enter também); **Voltar ao mês** ou escolher qualquer mês no seletor sai dele. Nada novo no servidor: a tela
pede o pacote de cada mês do período (`/api/painel/falhas?mes=`, o fechado fica guardado na página, o corrente se relê)
e junta (`falPeriodo`, `juntar`), ficando com a ocorrência que **cruzou** o período (começou até o fim e voltou no
início ou depois, ou segue sem volta). A OS segue cruzando: `strings_os` dos meses juntos, sem repetir.
- **A parada que atravessa a virada do mês vira uma linha só, pela marca do worker**, "vem do mês anterior (desde
  dd/mm hh:mm)" no pedaço do mês seguinte: soma perda e horas, junta os dias, guarda as chaves dos dois meses (Tirar da
  conta leva todas) e diz "atravessou a virada de outubro para novembro". **Não junte por "começou no dia 1º"**: no
  primeiro desenho juntou 71 trackers da 2C que paravam de novo no dia 1º sem a marca (para o worker, parada nova).
  Conferido com os pacotes de produção de outubro a dezembro: 177 + 366 trackers e 28 strings juntados, exatamente os
  marcados, e a perda dos meses inteiros fecha com a soma dos pacotes (outubro 887.824,2 kWh; out a dez 2.158.314,2).
- **"Em aberto" no período:** a ocorrência cujo último pedaço é do mês corrente diz "Parada agora"; a de mês passado diz
  "Em aberto em 31/10" (o dia em que o pacote dela terminou). Os números do alto dizem "no período"; a perda é a da
  ocorrência inteira, também fora do período (está escrito embaixo do número).
- **O que muda junto:** dentro da Sala a releitura do mês (`st-dados`) não troca o período aberto; a leitura atrasada
  não pinta por cima da nova (`CARGA`); o Excel sai com `ini_a_fim` no nome. Prova: `tests/test_sala_dia_e_periodo_05_12.py`
  (o `juntar` roda no node com pacotes pequenos: junta o marcado, não junta o dia 1º sem marca, corta pelo período).

**O caso que trouxe isso, para lembrar da trava** (23/11/2026): na Rodrigues 2 (API PV, planta 18749548), a Ipv22 dos
inversores 2.1 e 2.2 caiu de 15,8 A de pico em 11/11 para 0,05 A em 12/11, o dia da recomposição de string, e assim
ficou. Ao mesmo tempo as entradas Ipv5, Ipv10, Ipv12 e Ipv15 dos dois, trancadas como "sem string", geravam 5 a 6 A: a
recomposição mudou as strings de entrada e as travas não acompanharam. O detector viu a Ipv22 zerada todo dia (2,2 MWh
de perda que não houve). Com o OK do Levi: a Ipv22 dos dois foi trancada e os dois episódios de 12/11 saíram da conta;
as quatro entradas trancadas que geram ficam para o analista conferir com o campo. **Depois de recomposição, conferir as
travas do inversor.**

- **Para que serve:** o mês de falhas de string e de tracker com a navegação da Sala: fontes e usinas na lateral
  (strings paradas agora, trackers parados agora, perda do mês), a ocorrência numa linha e a curva dela abrindo ali.
- **De onde vem o dado (nada novo no servidor):** `/api/entrada/tempo-real` (as fontes e as usinas, como a Sala) e
  `/api/painel/falhas?mes=` (o pacote que o worker publica de 30 em 30 min). O `montar()` do template pendura as falhas
  em cada usina pela mesma conta de grupo da Sala (a Thopen se divide em banco e API PV), casando pelo id da usina e,
  sem ele, pelo nome. **Fecha com o pacote:** em 17/11 a tela somou 1.318 episódios, 4.204 paradas de tracker e a mesma
  perda (206,0 e 724,8 MWh) do pacote. Usina que está nas falhas e saiu do tempo real aparece, marcada.
- **A folha de estilo é a da Sala**, tirada do `sala_controle.html` pela rota (`_sala_css()`): mudou a Sala, mudou
  aqui. O template só acrescenta o que é dele.
- **"Fora da conta"** = o que o tempo real lê e as falhas do mês não registram. Achado de 17/11: nas strings, as 5 da
  Sal Energia e 8 da Thopen · API PV (Segredo, as duas; Cambé; Aruanã; Nova Iguaçu; Pharma II, III e IV), que não estão
  na `cobertura` do pacote; nos trackers, GreenYellow, Apolo e Axis (`TRK_SO_NA_SALA`: a Sala lê e o
  `_TRK_FONTE_LABEL` não tem). A tela diz; registrar é trabalho do `falhas_job`, ainda não feito.
- **A curva e o ângulo, só no clique**, pelas rotas da Sala: `/api/spv/usina/<id>?full=1` (API PV, fonte paga),
  `/api/pg/curva/<id>` (a usina inteira), `/api/<fonte>/curva/<id>?inv=` (as outras; o id do inversor sai do detalhe da
  usina) e `/api/<fonte>/trackers/<id>/chart`. O dia é hoje para o que segue parado e o dia em que parou para o que
  voltou; o campo Dia troca.
- **Gravações (as rotas de antes):** Tirar da conta e devolver (`/api/painel/falhas/desconsiderar`; a ocorrência de
  string leva todas as chaves dela em `chaves`), o Excel do que está na lista (`/api/painel/falhas/exportar`) e Criar
  OS (o `/os/performance/criar` numa janela, como a Sala: a frase, o ativo e o texto "Strings 5, 6 e 8 com corrente
  nula, verificar e normalizar"; uma usina por vez). Quem só lê (gestor) não vê os botões (`window.gcEu.grava`).
- **O pacote parado de 17/11 (14:32 até a madrugada de 18/11): a causa.** O ciclo não falhava, ficava HORAS no 2C. O
  achado de cada dia fechado da 2C é guardado com a marca das travas, e a marca era a de TODAS as strings trancadas da
  plataforma: trancar uma string em qualquer usina (a Sala fez isso a tarde toda) mandava pedir de novo o mês inteiro da
  2C ao histórico da API PV (umas 25 consultas por dia do mês), e o que já vinha só ia para o disco no fim, então cada
  reinício jogava fora. Conserto no `falhas_job.montar`: a marca é só das travas da 2C (chaves que começam pelo código
  da usina); o achado vai para o disco dia a dia; e a volta refaz `DIAS_2C_REFEITOS_POR_VOLTA` dias, usando o achado de
  antes nos outros (e quando a API não responde), para o pacote sair em toda volta.
- **O ciclo diz o próprio estado (18/11):** o pacote parou em 17/11 14:32 e seguiu parado por três reinícios sem ninguém
  ver o motivo. `_falhas_ciclo()` grava `falhas_ciclo.json` (início, fim, ok, erro, rastro, último ok, duração),
  `/api/painel/falhas/ciclo` devolve e a tela avisa em vermelho quando o último recálculo falhou. Pacote velho? Abrir
  essa rota antes de qualquer coisa.
- **Dentro da Sala de controle (18/11):** era o pedido original ("indo para todas as fontes da sala de controle") e eu
  tinha feito só a tela separada. A Sala tem a aba **"Falhas do mês"** em "Todas as fontes" e numa fonte (na usina ela saiu
  em 27/12/2026: era a Ocorrências mais velha):
  é esta tela com `?embed=1` num quadro (`#falmes`, fora do `#corpo` da Sala, que é refeito a cada desenho), sem a
  lateral e o título. O recorte vem da lateral da Sala (na URL e depois por mensagem `st-recorte`, sem recarregar); a
  altura (`st-altura`), o aviso (`st-toast`) e o Criar OS (`st-criar-os`, a janela é a da Sala) vão por mensagem.
- **Como provar:** `tests/test_strings_trackers_tela.py` (a rota, a folha da Sala e o `montar()` rodando no node com
  um pacote pequeno). Na mão: a soma da lateral contra `strings.episodios` e `trackers.rows` do pacote.

## Ocorrências confiáveis: uma decisão por ocorrência, tomada no worker (régua de 19/12/2026)

Levi, 18/12/2026: as ocorrências da Sala têm de ser confiáveis e validáveis, no geral e no direcionado; **tracker parado e
atraso severo são dois KPIs que não se misturam**; a string que caiu e a que voltou têm de fechar na conta. A auditoria de
19/12 (`docs/auditoria-ocorrencias-sala-19-12.md`) achou 91 defeitos, quase todos da mesma raiz: **cada leitor decidia de
novo** o que era "em aberto", "voltou" e "parado" (a tela pelo dia, o sino pelo fim, os cards pela conta deles). A régua
nova (`falhas_job.REGUA_OCORR`) decide UMA vez, no `falhas_job.montar`, e publica no pacote; a Sala, o sino, a aba Strings
e trackers, o Início, a Análise, o relatório semanal e a planilha só LEEM. O pacote leva `regua_ocorr`, e o `estado` só
sai com a régua nova: o pacote de antes (meses antigos) e o da régua antiga (a volta atrás) não o têm, e os leitores caem
na regra velha por isso (`estStr`, `trkAb`, `abO`, `estado_string`, `estado_tracker`, `analise_usinas.em_aberto`).
**Leitor novo do pacote usa um desses; nunca `not fim`** (a revisão de 19/12 achou seis lugares ainda decidindo pelo fim).

**String: o campo `estado` de cada episódio** (e `strings.estados`, a contagem):
- `em_aberto`: sem corrente no último registro que a viu. É o ÚNICO que conta como "em aberto agora".
- `voltou`: o fim existe. `voltou_tipo` diz como se soube: `leitura` (a régua leu a hora; o fim leva a hora),
  `sem_hora` (amanheceu viva; o fim é só o DIA) e `entre_leituras` (o inversor ficou fora do registro e reapareceu vivo;
  `voltou_entre` = [último dia morta, dia em que apareceu viva]). Até aqui as duas últimas gravavam o NASCER DO SOL como
  hora, e a Sala o mostrava em negrito: 813 das 1.752 voltas de dezembro.
- `a_confirmar`: o registro que a mostra viva é o de HOJE, que ainda não fechou. Não tem fim e não é em aberto (em 19/12
  às 10:14, 191 "voltou de madrugada" eram isto; das 164 que "reabriram" em 18/12, 146 estavam assim).
- `sem_noticia`: o inversor não apareceu mais no registro (`sem_noticia_desde`). Não tem fim e não é em aberto. A volta só
  se decide pelo registro DO INVERSOR (`registro_inv`): o inversor inteiro ausente fechava todas as strings dele como
  "voltou" (Caroá 1.2, 123 strings). Só vira `sem_noticia` depois da hora em que a leitura do dia já devia ter chegado
  (nascer do sol + 2 h de geração + `FOLGA_LEITURA_MIN`), para não piscar toda manhã.
- O `fim_motivo` segue com o vocabulário de antes ("em aberto" para o sem notícia, "a confirmar" novo): a planilha
  `falhas_performance` e o Dashboard Thopen leem essa coluna.
- **Dia do meio com o inversor fora do registro não tem perda estimada.** A queda não fecha quando o inversor some do
  registro, mas inversor sem leitura também não prova string sem corrente (inversor desligado é perda do inversor, na
  Disponibilidade). O dia entra no episódio sem horas e sem perda, com a marca "inversor fora do registro no dia: perda
  não estimada". Sem isto a perda saía pelo rendimento da USINA: em novembro remontado, 8.808 dias e 316 MWh a mais que
  na régua de antes (Guaratinguetá V, Inversor 1.4: 18 dos 26 dias). O dia sem varredura NENHUMA da usina segue estimado,
  como era ("dias sem varredura estimados").
- A chave do registro por inversor é o nome DO EPISÓDIO (`inv_do_episodio`): o `add_seg` só troca o id pelo nome do
  de-para na fonte "pv", e o `inv_canon` troca também na String Box; com nomes diferentes a queda nunca achava os dias
  do inversor dela e ficava "sem notícia" para sempre.

**Tracker: a classe única do tracker-dia** (`trackers.classes_dia` no pacote, a coluna `classe` dos desvios, e a lista
inteira em `falhas_classes_{mes}.json`, que sai do pacote na publicação: `GET /api/painel/falhas/desvios?mes=&classes=1`),
pela ordem `CLASSE_ORDEM`: sem comunicação > parado > severo > médio > sem referência. Um tracker-dia tem UMA classe:
- cada dia de uma linha de parada é **parado**; o desvio desse mesmo dia ganha `classe = "parado"` e a tela não o conta no
  atraso severo (em 18/12 eram 720 tracker-dias nas duas colunas dos cards);
- **a parada não se parte sem a volta lida**: no dia de classe parado, o trecho que começa depois das 09:00
  (`VOLTA_DE_MANHA_ATE`) continua a mesma parada, com a marca "volta não comprovada" (eram 2.466 linhas partidas por
  "voltou em DD e parou de novo"); o pulo de ângulo (<= 20 min) junta os trechos no worker (`trechos_do_dia`), não mais
  só nos cards (Tupi Paulista, Tracker 3.40, 18/12: a Lista dava 4, os cards 2, o sino 1; agora 2 nos três); o evento
  seguinte de um trecho que ainda não tinha retorno é o MESMO trecho (senão o dia entrava duas vezes na parada, com as
  horas e a perda em dobro); na virada do mês vale o mesmo: a parada lida depois das 09:00 do dia 1 leva o "desde";
- **a perda é pelo desvio de CADA DIA** (`fator_por_dia` na linha; o `fator` publicado é o do pico e não reproduz a
  perda): com a parada inteira numa linha, o desvio do pior dia valia para todos (CPP100, Tracker 41: 100 → 401 kWh);
- **dia de outra classe com a parada aberta**: se o primeiro trecho começa até as 09:00, é a mesma parada e o dia é
  parado; fecha na hora LIDA do retorno (ou segue aberta se não voltou até as 17:00, `VOLTA_LIDA_ATE`). Se começa depois,
  a parada fecha "saiu: <classe>" só com o dia, e o dia é da outra classe;
- `estado` da linha: `em_aberto`, `voltou`, `sem_comunicacao` (a parada seguia aberta e o tracker ficou mudo: 51 trackers
  com as duas abertas em 18/12, Tanabi 1) e `sem_noticia` (a usina não foi mais lida). "Parado agora" = só `em_aberto`;
- "leitura incompleta da usina" e "sem dado da usina" medem a leitura DA PRÓPRIA PLANTA. Antes o último dia classificado
  era um só para as quatro fontes, e às 11:12 de 18/12 marcou Salto Pirapora 3, Ipixuna 1 e Araçoiaba, que estavam lendo.

**Sino** (`sala_controle.Avisos.atualizar`): memória do dia por chave, que não se apaga; "parou" na 1ª vez em aberto;
"voltou" só com a volta provada (`ocorrencias_de_hoje` leva `voltou`) em `VOLTA_PUBLICACOES` = 2 publicações seguidas;
"parou" de novo só depois de um "voltou" dito. O que vem de antes = qualquer parada que cruza a meia-noite
(`parados_no_fim_do_dia`), não só a que começou ontem; na régua nova, a que cruzou e fechou hoje COM HORA voltou de
verdade e não cala a parada seguinte do mesmo tracker. De 16 a 18/12, 71 de 960 "parou" eram repetição (Ibaté 2: os mesmos
42 trackers às 12:08 e às 14:28) e 13 dos 29 "voltou" eram falsos.

**Sala** (`templates/sala_controle.html`): `estStr`/`trkAb` leem o estado; a coluna da volta (`voltaStr`) mostra hora em
negrito só quando foi lida, "antes do sol"/"sem hora" nas outras, "volta a confirmar" e "sem notícia desde DD"; os cards
(`kbModelo`) não reclassificam; o **HOJE anda com o relógio** (`let HOJE`, acertado a cada `ligar`: com a página aberta
desde a véspera a aba contava 54 ocorrências "de hoje" onde eram 15). A aba Strings e trackers lê pelo `abO`, e a linha
costurada entre dois meses fica com o estado do mês que a continua. O filtro "Voltaram" mostra só quem voltou: sem
notícia, a confirmar e sem comunicação aparecem em "Todas" (não há opção própria; criar uma é decisão do Levi).

**Relatório semanal** (`relatorio_semanal._kwh_no_periodo`): a linha de tracker leva o dia a dia em `dias` (lista) desde
21/10/2026 e a conta fazia `max(1, lista)`: TypeError com qualquer linha real. A perda do período é a soma dos dias dele.

**Como provar e como voltar atrás:**
- **Modo sombra** (`falhas_job.sombra`, `_falhas_sombra`): a cada 6 h, ou a pedido (`POST /api/painel/falhas/sombra`), o
  worker monta o mês corrente com as DUAS réguas sobre o mesmo registro e grava o diff (`GET /api/painel/falhas/sombra`):
  para onde foi cada queda, tracker-dias em duas classes antes e depois, linhas partidas, perda. Roda DEPOIS de o pacote
  sair (a segunda montagem leva minutos), só com a 2C que a montagem já leu (nunca pede de novo à API PV, cota de 800 por
  dia, nem regrava o achado dos dias fechados), e a falha fica escrita no arquivo (`erro`) sem se repetir a cada volta.
- **Insumos** (`_falhas_insumos_guardar`, `GET /api/painel/falhas/insumos`): o que o worker entregou à montagem (registros,
  geração, cadastro, 2C), em gz, a cada 6 h. `tests/ferramentas/remonta_pacote.py` remonta fora do servidor, com a rede
  desligada, e confere as invariantes (nenhum tracker-dia em duas classes; fim só no estado "voltou"). A ferramenta não
  grava na pasta de entrada: o dia da 2C que falta LEVANTA (devolver vazio fazia a montagem gravar "nenhuma string caída"
  por cima do achado: em 19/12 cada rodada esvaziava 5 dias da Ipixuna e da Santa Luzia na cópia de teste).
- **Volta atrás sem deploy:** `POST /api/painel/falhas/regua {"regua": "antiga"}` (arquivo `falhas_regua_ocorr.txt`), ou a
  variável `FALHAS_REGUA_OCORR=antiga`. A troca antecipa a volta do worker (`_falhas_gatilho`, como o desconsiderar), que
  publica pela régua de antes SEM o `estado`: os leitores voltam juntos à regra velha. `"nova"` desfaz. Quem trocou fica
  em `falhas_regua.log`.
- **Quem alcança:** insumos, sombra e régua são só de admin pelo Nexus (`porta_nexus.ROTAS_SO_ADMIN`); o prefixo
  `/api/painel/falhas` é leitura do gestor, e os insumos (os registros inteiros e o cadastro) ficariam abertos por ele.
- **Mês anterior:** remontado até o dia 2, e até o dia 5 enquanto tiver queda "a confirmar" (`_falhas_meses_a_montar`,
  `pendente`): a volta que dependia do registro do dia seguinte ficaria "a confirmar" para sempre no mês fechado.
- Testes: `tests/test_ocorr_*_19_12.py` (estado da string, classe do tracker, sino, sombra e régua, relatório semanal, e
  `test_ocorr_revisao_19_12.py`: um teste por defeito da revisão independente).

**O que NÃO entrou e por quê** (decisão em aberto ou sem como validar fora do servidor): a classe "intervenção/comando" (modo manual, alvo fixo de 15,0°); tirar o sem
comunicação do "Parados agora" do topo (reverte uma decisão de 08/09); a Ipixuna do Pará contada nas duas fontes (2C e
API PV: as linhas por inversor-dia somam a perda em dobro, e deduplicar exige refazer essa soma); a usina parada como um
evento só; a leitura do banco com `flh_com`/`manu_on`; o dia fechado e o livro de correções. Só o processo web escreve o
`sala_avisos.json` (o laço de 1 min e o `GET /api/sala/avisos`); a comparação é idempotente por publicação.

**Pacote atrasado aparece na tela (21/12/2026):** a linha de frescor da Sala diz de quando são as falhas e, com mais de
`FALHAS_VELHA_H` (2 h), fica em alerta com "(atrasadas)". O ciclo que começou e não acabou não é erro para o
`/api/painel/falhas/ciclo` (`ok: true`, `fim: null`): naquele dia ele passou de 2 h em "montando" e nada avisava.

## Aviso sem precipitação: a leitura do momento, e uma ocorrência por problema (22/12/2026)

**O caso.** Levi: "como podemos melhorar a identificação de strings sem corrente e trackers parados sem gerar informações
precipitadas?"; "faz tudo". O sino só olhava o pacote das falhas, que sai de 30 em 30 min e às vezes atrasa: em 5 dias
reais, 92 trackers avisados como parados já andavam e o sino nunca disse, e outros 341 foram avisados e corrigidos.

**O sino confere antes e corrige depois** (`sala_controle.Avisos.atualizar(..., vivo=)` e `.conferir`):
- **A leitura do momento** é a classe de cada tracker no registro do dia. O worker grava um resumo dela em `trk_hoje.json`
  (`_trk_hoje_save`, no máximo 1 por minuto, sem esperar os 10 min do `trk_eventos.json`) e a rota dos avisos lê
  (`_sala_vivo`). `registro_de_agora` devolve quem está parado e quem anda, com a hora em que voltou; o tracker mudo não
  entra em nenhum dos dois, e a usina sem leitura fica de fora (`_anda` = None): **sem leitura, vale o pacote**.
- **Antes de avisar:** quem já anda não vira "parou" (`segura`; conta em `resumo()["seguradas"]`). Se parar de novo, avisa.
  Não há tempo mínimo a mais: quem segue parado sai na mesma hora de antes.
- **Depois de avisar:** andando em `VOLTA_LEITURAS` (2) leituras diferentes DA USINA, o sino diz "voltou" com a hora
  (`volta`: [a 1ª, a última]). Das 16:30 em diante (`_ANOITECEU`) não: o tracker vai para a posição da noite.
- **A frota parada** (`frota_parada` do pacote) é UM aviso por usina e dia (`frota`: [parados, trackers]), e o recorrente
  leva a marca (`rec`: {n, dias}; `REC_DIAS` = 5, o corte da lista da Sala).
- **As duas réguas rodam juntas.** `SALA_AVISOS_REGUA` de fábrica é "nova" desde 25/12/2026 (Levi: "bota para torar"; trocada
  no ar às 02:15, por `POST`): a antiga é que roda na sombra (`sala_avisos_sombra.json`). `GET /api/painel/falhas/regua/avisos` (só admin) mostra as duas
  contagens por dia, os avisos da sombra e a idade da leitura; `POST {"regua": "antiga"}` volta sem deploy (arquivo
  `sala_avisos_regua.txt`) e `"nova"` troca de novo.
  O dia da decisão, 23/12 inteiro, contra o registro do dia: avisados 413 (antiga) e 403 (nova); certos, 207 e 207;
  precipitados, 206 e 196, dos quais a antiga não corrigiu nenhum e a nova disse "voltou" em 116.
- **O sino anda sozinho (25/12/2026).** Até ali só era calculado quando alguém pedia `/api/sala/avisos` (o Nexus aberto):
  em 24/12 pararam 66 equipamentos e nenhum aviso saiu. O laço `_sala_avisos_laco_web` roda no processo WEB do servidor (no
  PC não: `_sala_avisos_sozinho`, `SALA_AVISOS_SOZINHO=1/0` força), uma volta por minuto (`_sala_avisos_volta`), cada conta por
  si. Ele também manda montar a Entrada, das 05h às 19h, quando ela falta ou passou de 1 h: sem ela o pacote espera. O
  pedido do Nexus segue fazendo as mesmas contas, sem repetir aviso. Prova de fora: `laco.ultima` e `laco.erros` no
  `GET /api/painel/falhas/regua/avisos`, que não calcula nada. Testes: `tests/test_sino_anda_sozinho_25_12.py`.
- **O sino lê um RECORTE do pacote** (`_sala_pacote_do_mes`). Campo novo que a régua do sino use tem de entrar nele: a
  `frota_parada`, a `regua_ocorr` e o `estado` do tracker ficaram de fora de 19 e 22/12 até 25/12, os testes davam o pacote
  inteiro na mão, e no ar o aviso único da frota nunca valeu (`test_o_recorte_diz_o_mesmo_que_o_pacote_inteiro` prende).
- O texto mora no Nexus (`performance/sala_avisos.py`, `partes`), que sobe antes; o campo que não veio não muda a frase.

**Uma ocorrência por problema** (a soma em kWh não muda):
- **Lista da Sala** (`ocorrenciasDe`): as strings do mesmo inversor que caem no mesmo dia são uma linha, com a hora da
  última (`ult`: "13 strings sem corrente, a última às 07:00"). A linha com outro inversor ou com tracker não se desfaz: o
  que caiu junto em 10 min continua junto (16/11/2026). A frota (14/12) e os Recorrentes (13/12) já eram assim.
- **Mural**: a frota parada é uma ocorrência da usina no dia ("Frota da usina", tipo "Frota parada"), e o tracker, ou o
  inversor cuja string vai e volta, em 5 ou mais dias do mês é uma só. "Parou em 7 dias" conta os dias em que uma parada
  COMEÇOU; a coluna de dias conta os dias com perda (o TRK136 da Tanabi 2: 7 e 18). O 14º campo de `occ` leva `rec` e
  `trk` (os trackers da frota, para a curva e o Criar OS). Outubro e novembro não têm `frota_parada` no pacote.

**Como provar.** `tests/test_sino_leitura_do_momento_22_12.py` e `tests/test_juntar_ocorrencias_22_12.py`. Com o registro
real de 16, 17, 18, 19 e 21/12 (pacote de 60 min, leitura de 10): 624 avisos viram 419; "parado" falso nunca corrigido, 92
vira 0; avisado e corrigido, 341 vira 157; 29 trackers que fecharam o dia parados não foram avisados (24 deles pararam de
novo depois das 16h). No Mural, a soma por usina, dia e tipo é igual nos três meses, e as ocorrências caem de 9.554 para
6.590 em dezembro.

## O atraso do sino: a parada em curso, a queda em bloco e as strings de hoje antes do pacote (26/12/2026)

**O caso.** Levi, 26/12/2026: "Investigar o atraso"; "Corrigir os três". A Paranaíba perdeu 20 strings do Inversor 1.4 às
11:50 e o aviso saiu às 18:24. O sino não atrasava: as duas réguas avisaram na mesma hora em 374 de 376 equipamentos, até
1 min depois do pacote. O tempo se perde ANTES dele, em fila: a régua espera de propósito (string 2 h, tracker 90 min), a
curva de strings era relida de hora em hora (mais a duração da passada), o Banco a cada 2 h, e o pacote tem o relógio dele
(30 min mais o ciclo). Medido naquele dia: tracker, da parada em curso ao aviso, mediana 168 min (p90 264); string da API
PV, da queda ao 1º pacote, mediana 384 min.

- **O início do aviso é o da parada EM CURSO** (`sala_controle.inicio_da_parada_em_curso`, usado por `ocorrencias_de_hoje`).
  Era a 1ª parada do dia: o TRK102 da Altair 5 parou 09:00, voltou 09:40, parou de novo 14:50 e o sino das 19:14 dizia
  "desde 09:00" (30 dos 75 trackers avisados tinham 2 ou mais paradas). Linha colada na anterior, ou depois de uma em
  aberto, é a mesma parada (Aparecida 3, 08/12: 06:50-10:30 e 10:30-aberto segue 06:50). A chave e a contagem não mudam.
- **A queda em bloco conta desde a hora em que acontece** (`falhas.avaliar_dia`, `BLOCO_VIZINHOS_MIN`). Com quase todas as
  strings do inversor a 0 A, a mediana das que sobram (ali, ~0,8 A contra 9,1 A antes) fica abaixo de 12% do pico do dia, a
  régua lia "o inversor não está gerando" e parava de contar. Agora a célula conta quando: o inversor já gerou no dia, tem
  2 ou mais strings vivas com mediana >= `piso_inv` (0,5 A) e 2 ou mais dos OUTROS inversores da usina, e pelo menos metade
  deles, estão em sol forte (>= 30% do pico deles). Não muda: inversor sem string viva (parou de vez) é problema dele;
  sobra abaixo do piso é fuga; usina inteira sem sol não prova nada; usina sem dois vizinhos em sol forte fica como era. O
  `vivas` do inversor segue pela produção própria.
  Prova em dado real: na curva da Paranaíba de 26/12, cortada de 10 em 10 min, a régua de antes só via as 20 às 15:50
  (22 mortas), perdia às 16:00 (4) e firmava às 16:10 (24); a nova vê 11 às 14:10, 18 às 14:30, 22 às 14:40 e 26 às 15:20.
  Em 70 curvas reais de um dia (7 usinas da API PV de 26/12 e 22 do Banco em 23, 25 e 26/12: 702 inversores, 11.749
  strings), 147 mortas viram 149 e nenhuma sai; mudam 3 arquivos, conferidos na curva: a Paranaíba (2 strings a mais, a 0 A
  das 12:00 às 15:20), um inversor do Banco cuja queda das 12:00 às 15:00 não fechava as 2 h (100 min contados, 240 agora)
  e um início 10 min antes. A regra entra em 11 de 590 inversores-dia, e com 2 h ou mais só na Paranaíba.
  **O que a curva da Paranaíba mostra e a régua não diz:** as 28 entradas caíram juntas e as "vivas" leem ~1 A contra 13 A
  nos vizinhos, com corrente negativa nas outras. É quase certo o inversor parado, e sai como strings sem corrente.
- **As strings de hoje antes de cada pacote: DESLIGADO desde 27/12/2026** (`FALHAS_STR_HOJE_PADRAO = "0"`;
  `FALHAS_STR_HOJE=1` no ambiente liga). Subiu ligado às 10:36 de 27/12 e a medida no ar derrubou a conta abaixo: em três
  voltas (10:43, 11:34 e 12:29, a terceira sem reinício antes) a passada estourou os 300 s nas três, com 82, 127 e 67
  leituras e 354 a 610 MB baixados dentro do prazo. O dia inteiro de ~125 usinas pesa ~5 MB por usina ao meio-dia (cresce
  até a noite) e a baixa anda a 1,2 a 2 MB/s. O pacote saiu 5 min mais tarde nas três SEM a curva nova, com o dobro das
  baixas do dia inteiro e o worker a 4,9 GB (válvula em 6,5). A volta passou de 257 s (10:04, antes) para 1.065 a 1.498 s:
  306 s são do passo; o resto não foi separado (duas voltas a frio e outro commit no meio, o `7b2e22c`). **Não religar sem
  prova de que a passada cabe no prazo.** O desenho que tira a fila sem baixar mais: o pacote sair logo depois da passada
  de hora em hora (não feito). O que segue descrito é o passo como foi escrito, para quem for religar:
  as strings de hoje da API PV e da 2C relidas antes de cada pacote (`_falhas_str_hoje`, 1º passo do
  `_falhas_recalcular`, antes da cópia do registro), das 06h às 19h. A passada de hora em hora (`_perdas_str_backfill`)
  pula a fonte relida há menos de 45 min e segue com SunOp e Axis (cota), os buracos e os trackers. Com prazo de 300 s
  (`FALHAS_STR_HOJE_PRAZO_S`): passou, o pacote sai com o que tem e a passada termina por trás, sem abrir outra por cima.
  Custo: o `day_inverter` devolve o dia inteiro, uma leitura por usina; a conta de antes de subir (umas 18 passadas no
  lugar de 11, perto de 1.000 leituras a mais por dia e "alguns GB") subestimou o peso: a medida é a de cima. Ela sai em
  `/api/painel/falhas/ciclo` (`str_hoje`: `s`, `no_prazo`, `leituras`, `mb`; e o passo "strings de hoje" em `passos`).
  `_pv_dia_inteiro` conta toda leitura do dia inteiro do processo.
- **O que segue como era:** as 2 h da string e os 90 min do tracker (decisão da régua), a SunOp e a Axis de hora em hora, o
  Banco a cada 2 h, o pacote a cada 30 min.

**Como provar.** `tests/test_sino_atraso_26_12.py` (24 testes: o início, a régua com a usina de mentira da Paranaíba e as
travas, a passada antes do pacote com o prazo e o padrão desligado). No ar: `GET /api/painel/falhas/ciclo` mostra
`str_hoje` a cada volta (desligado: `{"motivo": "desligada (FALHAS_STR_HOJE=0)"}`). O início do aviso foi conferido no ar
em 27/12: os 10 avisos de tracker saídos depois do reinício batem com a parada em curso (Mandaguaçu 2 TRK25 saiu "desde
09:50"; a 1ª parada do dia era 08:50).
Nos testes o passo vem desligado (`conftest.py`, `FALHAS_STR_HOJE=0`): o teste que roda o `_falhas_recalcular` inteiro de
dia pediria a curva à API PV (7 chamadas recusadas pela trava na 1ª rodada da suíte).

## Falhas de strings e trackers (aba do Diagnóstico, 24/09/2026)

**A tela redesenhada do zero (20/10/2026**, Levi: "mantenha os pilares mas quero que fique mais fácil de entender e o
design mais cara do Nexus"; o foco é o `/t/performance/strings-trackers` do Nexus, que é esta mesma página na moldura).
Mockup com o dado real de outubro aprovado no mesmo dia. O que mudou em
`templates/falhas.html`, sem mudar o pacote nem a régua:
- **Ordem = a pergunta do plantão primeiro.** Cabeçalho do Nexus ("Performance" / "Strings e trackers" / a pergunta),
  com o Mês e o frescor à direita (o Mês vale também na Qualidade, onde antes sumia). Abas com a pílula "N parados
  agora" (o recorte de cliente, busca e confiáveis, sem a usina da outra aba). Faixa de números: **Parados agora** (clicável:
  liga "Só parados agora"; num mês fechado vira "no fim do mês"), Perda no mês (com quanto dela tem estimativa), Pararam
  no mês (não depende do "Só parados agora"), Usinas afetadas — com "Só parados agora" ligado, perda e usinas passam a
  dizer "dos parados". A faixa soma as PARADAS de string (com o filtro, só as que seguem paradas) e a lista soma as
  OCORRÊNCIAS inteiras, com as strings delas que já voltaram: no pacote de 20/10 13:45, 79,4 MWh na faixa × 88,5 MWh nas 66
  ocorrências. Com o filtro de String (ou a busca que acha uma string) é igual: a faixa fica com a string, a lista com a
  ocorrência que a contém. A regra é do Levi e fica; o total da lista leva a dica (title) do que soma (`dicaConta`); sem
  nenhum dos dois, as somas são a mesma (partição). Depois os **cartões por usina** do que segue parado (inclui os crônicos,
  como o card "Parados em aberto" de antes, agora também nas strings), cada um com quantas linhas da lista a usina tem no
  mês — "N ocorrências no mês" nas strings, "N paradas no mês" nos trackers, o recorte da lista sem o "Só parados agora" e
  sem a usina escolhida —, e a lista com os filtros em cima. **Saíram "Onde mais se perdeu no mês" e "Por cliente"** (21/10/2026,
  Levi: "nos cards de strings já mostra também a quantidade de ocorrências nessas usinas e mata os gráficos de Onde mais se
  perdeu no mês e Por cliente"; nos trackers, "mata de uma vez"). A lista fica no **cartão do Nexus** (`.cartao-tab`, o
  `.cn-tab` do campo.css: a superfície com borda e canto de 10 px, o cabeçalho no 2º tom; Levi: "quero a tabela de
  strings e trackers no estilo Nexus, está transparente"); o drill aberto segue na mesma superfície. A perda com
  estimativa leva o ≈ e a dica, sem o sublinhado tracejado (21/10: "tira esse underline traçado de perda").
- **Avisos**: estimativa vai para o ≈ da perda (a dica diz qual), contexto vai para a coluna dele ("vinha parado desde",
  "voltou e parou de novo", "voltou a girar com desvio severo"), o resto vira etiqueta cinza. Antes eram etiquetas âmbar
  iguais em quase toda linha. A Qualidade traduz os contadores (`DIZ`, o nome de dentro fica no title) e junta os avisos
  sem a data (eram 410 caixas em outubro, viram 26).
- **Tirar da conta** = o desconsiderar de antes (mesma rota, mesma caixa: marcar tira, desmarcar devolve), com as tiradas
  numa gaveta lateral (a mensagem sai dentro dela, o foco vai e volta; a perda é a do pacote do mês, o resumo da hora fica
  de reserva); o 403 do gestor diz o motivo (`j.error`) e põe a tela em só leitura (ver Vincular OS). **Nas strings a coluna
  saiu em 21/10/2026** (Levi: "tire a coluna tirar da conta em strings"): fica só nos trackers; as tiradas de string de antes
  seguem fora dos totais e na gaveta, onde dá para voltar. O que vem abaixo sobre a caixa das strings vale para quando ela
  voltar (o código e os testes do lote ficaram). Nas strings a caixa da
  linha tirava TODAS as paradas de string da ocorrência num pedido só (`chaves` + `resumos`; a Inhapi 3.3 são 4, em outubro
  uma chegou a 33) e a linha fica riscada na hora (as tiradas nesta visita formam uma ocorrência à parte, `fora`, que volta
  a juntar ao desmarcar). A chave é por DIA (`fonte|cadastro|inversor|string|dia`; a do tracker, `fonte|cadastro|tracker|
  dia`): duas ocorrências do mesmo equipamento que começam no mesmo dia dividem as chaves e a caixa de uma tira a outra
  (Xavantina 2 · 2.3, 18/10: a das 08:45 leva a das 13:45; nos trackers, 442 chaves repetidas no pacote das 13:45). A regra
  é a de sempre (o worker tira pela chave); a mensagem diz quem saiu ou voltou junto (`juntasTxt`), e a caixa de tracker
  acha a linha pelo id (chave + hora do início), não pela chave (pegava a primeira, com a hora da outra). O recado de erro
  não repete o prefixo: as rotas mandam "não gravou — ..." e a tela dizia "Não gravou: não gravou — ..." (`naoGravou`).
- **Strings = uma tabela só, por OCORRÊNCIA DO INVERSOR (20/10/2026, tarde**; Levi: "Por inversor e dia como tabela
  principal e única", com quantidade de strings, parada, retorno, download, Vincular OS e drill de mais de um dia; saiu o
  segmentado "Por string / Por inversor e dia"). Montada na TELA (`ocorrencias()`), dos episódios que ela já baixa — o
  pacote e o workbook não mudam: as paradas de string do mesmo `fonte|plant_id|usina|inversor`, em ordem de início; a que
  começa ATÉ o fim da ocorrência aberta entra nela (junção inclusiva: o fim é o maior fim, e uma parada em aberto a deixa
  aberta). Sem tolerância. Pacote de 20/10 13:45: 1.456 paradas → **344 ocorrências** (66 paradas agora, 116 com 2+ dias);
  no das 11:03, 337. A estrita ("antes do fim") dava 349/342 — os 5 a mais são Castelo do Piauí: uma string volta às 11:20
  e outra cai às 11:20, na mesma leitura. "Só linhas confiáveis" tira a PARADA com aviso da régua antes de juntar.
  - Colunas: Usina | Inversor | Strings (as distintas; embaixo a lista INTEIRA, "máx. N juntas" quando difere — Guaratinguetá
    V 1.3, 07 a 14/10: 10 distintas, 6 juntas — e "N paradas agora" quando parte já voltou; 21/10/2026, Levi: "aumenta o
    tamanho da coluna de strings prioriza mais isso que avisos": `col-str` com 260 px no mínimo e a lista sem o "+N",
    `col-av` encolhida com as etiquetas quebrando em linhas) | Parou | Voltou | Duração
    (relógio; "N dias" embaixo) | Perda | OS | Avisos | Tirar da conta. Parado agora = alguma string `em aberto` (a régua
    de sempre das strings; a do `dcf725a` é só dos trackers).
  - **Volta sem hora inventada:** "voltou de madrugada" (43% das ocorrências de outubro) mostra só o dia + "de madrugada"
    (o `fim` é o nascer do dia seguinte, não uma leitura) e a duração leva ≈ (conta a noite); "entre duas leituras" = "até
    dd/mm". Trackers seguem com "hora não registrada".
  - **≈ pelo DIA:** a perda estimada da ocorrência é a soma das linhas do dia (`strings.rows`) dela que têm estimativa —
    Inhapi 3.3: 1.114,8 de 8.024,8 kWh (4 dias); em outubro, 84 MWh pelos dias contra 161 MWh marcando a parada inteira.
    Sem as linhas do dia (pacote antigo), a flag das paradas, como antes.
  - **Drill (`cn-linha`/`cn-detalhe` do Nexus) só com 2+ dias:** o acompanhamento diário pelas linhas do dia do inversor
    — Dia | Strings paradas | Das–às | Duração no dia | Perda —, casadas por fonte + `plant_id` + inversor (`indexaDias`).
    A linha que soma dois cadastros com o mesmo nome de inversor no dia (`plant_id` null + `cadastros`, o formato do
    `falhas_job`) entra ITEM A ITEM, pelo plant_id de cada cadastro, e a soma não entra em ocorrência nenhuma; a reserva por
    fonte + usina + inversor é só da linha SEM o campo `plant_id` (o pacote de antes, setembro) e vale dia a dia. Até a
    revisão de 20/10 a tela escolhia um mapa inteiro (o do plant_id OU o da usina) e ignorava o `cadastros`: na Itajá
    (18749574 × 18749576, pacote do worker novo) o drill de um cadastro levava a perda do outro — 14 ocorrências com o drill
    longe da perda em mais de 1 kWh, agora 2 (Santana do Ipanema, 1 kWh de arredondamento). O ≈ pelo dia e as colunas "Dia
    a dia" e "Perda estimada" do Excel saem do mesmo casamento. O dia dividido entre duas ocorrências (Xavantina 2 · 2.3 e
    Xavantina 1 · 1.4, 18/10) leva a dica, e a perda dele é a da ocorrência menos a dos outros dias. O detalhe NÃO ganha
    outro tom de fundo (16/10, um nível de superfície): recuo, fio à esquerda e letra menor. O aberto mora em `S.abre` (o
    `desenha()` refaz a tabela); trocar de aba ou mês zera.
  - Números do topo, cartões e pílulas seguem nas PARADAS de string (os episódios do mesmo recorte); a contagem "no mês"
    do cartão é de ocorrências.
- **Trackers:** 1 linha = 1 parada. Desde 19/12/2026 a parada NÃO se parte mais em "voltou em DD e parou de novo" sem a
  volta lida (seção "Ocorrências confiáveis"; até ali o print da Sete Lagoas tinha 56 paradas), + coluna OS e o drill da parada de 2+ dias (do dia do início ao `visto_ate`: 1.460 em outubro)
  pelo `dias` da linha (dia, das, às, horas, perda, comunicação). O drill lista TODOS os dias do cabeçalho "N dias com
  parada" (`diasDaParada`): o dia em que o tracker não mandou leitura não vem no `dias` (a parada atravessa, sem perda) e
  aparece como "sem leitura do tracker no dia", sem horas nem perda — Aparecida 3 · Tracker 24, 13 a 18/10: 6 dias, 3 com
  leitura; no pacote do worker novo eram 272 das 1.612 paradas de 2+ dias com menos linhas que o cabeçalho, agora 0. A aba
  "Dia a dia" do Excel segue os mesmos dias (fecha com a coluna Dias). Pacote sem `dias` (setembro): os dias do
  `trackers_dia` ("parado neste dia", os outros "sem leitura") e a frase "Detalhe por hora a partir de outubro".
- **O vínculo automático (30/11/2026; Levi: "faz o vínculo automático OS × ocorrência").** Depois de cada publicação do
  mês corrente, o worker grava no livro `nexus_falhas` os vínculos que faltam com `origem: "auto"` (`_fv_auto` →
  `falhas_vinculos.automaticos`): a OS de recomposição de string do `strings_os` (as strings que a TAREFA do inversor
  cita) liga à ocorrência de string do mesmo inversor (o de um nível da fonte casa com o "1.N" do Fracttal: Aparecida 3)
  quando cita a string, o evento não é de mais de 7 dias antes do início (a OS de antes não resolve esta: Mandaguaçu
  9915), a ocorrência que já voltou só liga a OS com evento até o dia da volta (Tanabi 1.14) e a OS não está cancelada.
  A decisão da pessoa vence: ocorrência × OS com qualquer decisão, ou ocorrência já vinculada à mão, não ganha o
  automático; desvincular na tela grava a decisão e ele não volta. Sem leitura boa do livro, não grava.
  `FALHAS_VINCULO_AUTO=0` desliga. O chip diz "auto" e o Excel "20180 (auto)". Medido a seco em novembro: 38 vínculos,
  18 usinas, 23 OS. Prova: `tests/test_vinculo_automatico_30_11.py`.
- **A busca do inversor de um nível (30/11/2026; Levi: "faz a busca de OS do Fracttal casar o inversor 1.x").** A
  Aparecida 3 é "Inversor 2/3/8" na plataforma e APR300-INVR1.2/1.3/1.8 no Fracttal; a busca pedia APR300-INVR2, que não
  existe. Agora, sem o ativo direto, ela tenta o "1.N" (`_falhas_os_um_nivel`, também no código de dois clientes, depois
  das tentativas diretas) e a reserva do índice casa o mesmo "1.N"; sem nenhum, o motivo diz as duas tentativas. Prova:
  `tests/test_busca_os_inversor_um_nivel_30_11.py`.
- **As ligações usina ↔ código ↔ Fracttal ↔ plant_id (30/11/2026; Levi: "arruma os códigos que não chegam à usina
  [...] deixe essas ligações o mais clara possíveis").** Três quebras, medidas em novembro:
  (1) As OS de string do mês (`falhas_job`, `strings_os`) casavam a usina pelo código CRU da Info Geral, que escreve a
  parte ("ADT100-1") enquanto a OS traz a base ("ADT100-INVR1.10"): agora a base entra depois do código cru (o
  "2CIPX100" da 2C segue separado) e o número do inversor escolhe a parte; a linha que junta as plantas ("Boa Esperança
  do Sul 1 e 2") perde para as partes, que têm o plant_id. (2) O plant_id exigia o nome exato do inversor: o "1.N" do
  Fracttal também procura o "Inversor N" da fonte (Aparecida 3), e a usina com UM plant_id em todas as fontes lidas
  usa ele (Cambé, TIM100); o rótulo do inversor da linha segue o da OS (a chave publicada não muda). Medido nas 51 OS de
  novembro (`r182`): usina 49 → 51, plant_id 32 → 41, nenhuma trocada por engano. (3) O prefixo do cliente do ativo no
  Fracttal (APOL-GVT200-INVR1.5, RNGD-CLD200, ULTG-IBI200) vinha só da planilha de Tickets ou era THPN: agora também
  do Registro mestre do Nexus (`codigo` com o prefixo) e da foto dos ativos (`_nexus_codigos`, guardado 60 s), só
  quando a base é de UM cliente (`_prefixo_unico_nexus`; COR100, IPX100 e PCN100 são de dois e ficam de fora); a usina
  sem código na Info Geral usa o do Registro (Nova Iguaçu → NVI100); e a busca de OS usa primeiro o código GRAVADO no
  Nexus para o inversor (o Modo de-para), pelo nome da usina. Prova: `tests/test_ligacoes_codigo_usina_30_11.py`.
  Falta no DADO do Nexus (para o Levi): o código das Apolo no Registro (APOL-GVT200, APOL-IRM200, APOL-RDP100 e a
  Ibipeba), as ligações "Plataforma · plant_id" da Colíder 1 e 2 (SolarEdge 4425864 e 4486122), da Gravatá II, da
  Ibirapuã 2 e da Nova Iguaçu; a Caroá fora do Registro; a numeração dos inversores da Fernandópolis no Fracttal
  (FRN100-INVR2.7 não existe); as OS 17531/17532 da Colíder 2 com o evento em abril e agosto não entram em mês nenhum.
- **Vincular OS na tela (1.5 e 1.7):** o vínculo gravado aparece SEM clique (chips "OS n" → `/os/os/folio/n`, lidos no
  `carrega()` de `GET /api/painel/falhas/vinculos` — o livro do Nexus, não o Fracttal). A leitura NÃO segura a 1ª pintura:
  a tela desenha com as tiradas (o arquivo local, como antes) e os vínculos entram num 2º desenho quando chegam, com teto
  de 10 s (`leVinculos`, AbortController); até lá o cabeçalho da coluna OS diz "lendo…" e, com erro ou teto, "incompleta"
  com o motivo na dica (`thOS`). Antes era um `Promise.all` com as tiradas: o banco do Nexus lento deixava a tela em branco.
  A leitura mais nova vale (`VINC_SEQ`: outro mês, ou a lista que volta de uma gravação). A busca `GET /api/painel/falhas/os`
  mora SÓ no `ouvinteOS` (o clique em "Vincular OS"): abrir, filtrar, ordenar, abrir o drill e baixar o Excel fazem zero
  pedido de OS. O painel abre logo abaixo da linha (ou no topo do drill); 502 = erro dito como erro, com "Tentar de novo",
  nunca "nenhuma OS"; a reserva da varredura (`fonte_ok: false` + `reserva`) diz "O Fracttal não respondeu; estas são as
  OS da varredura das HH:MM (pode faltar a mais nova)" e vincula igual. **Forçar vínculo** (22/10/2026, Levi: "ao vincular
  OS e não achar nada, pode ter um 'forçar vínculo' eu digito a OS e fica registrado uma OS, mesmo que não seja daquele
  ativo específico"): no fim do painel (com a lista, sem nada achado ou com o Fracttal fora), um campo para o número da
  OS (só dígitos, até 9; Enter vale o botão) grava o vínculo com `origem: "forcado"` — o livro aceita `tela` e `forcado`
  (`falhas_vinculos.ORIGENS`), os vigentes devolvem a origem, o chip mostra "à mão" (com a dica "pode não ser deste
  ativo") e o Excel escreve "12097 (à mão)". Não pergunta nada ao Fracttal. O vínculo cola na linha do mesmo equipamento cujo
  intervalo de dias contém o `dia_inicio` (no dia de duas linhas, a que começou nele). Desvincular confirma na própria
  linha, sem `confirm()`. O link da OS (chip e painel) sai do número conferido (só dígitos → `/os/os/folio/<n>`), nunca do
  `link` que veio na resposta; fora do formato, sem link e sem "Vincular". Depois de cada ação (abrir e fechar a busca,
  vincular, desvincular, confirmar, a caixa "Tirar da conta") o `desenha()` refaz a tabela e o foco volta ao controle
  equivalente da mesma linha (`devolveFoco`; o "Cancelar" ao pedir para desvincular, o "×" ao cancelar), sem roubar o de
  quem já está em outro lugar. **Só leitura (gestor):** a tela só descobre o perfil pela recusa — o gestor vê os controles
  até o 1º 403 (de qualquer gravação: tirar da conta ou vincular); depois dele somem o "Vincular OS", o "×", a coluna
  "Tirar da conta" inteira e o "voltar para a conta" da gaveta (`ficaSoLeitura`; escondidos, não desabilitados).
- **Baixar Excel (1.4):** a tela monta as abas com TODAS as linhas filtradas da aba (o filtro e a ordem da tabela, sem o
  corte de 60; as tiradas da conta ficam fora) e manda à `POST /api/painel/falhas/exportar`, que só formata; por fetch →
  blob → `<a download>` (com `location.href`, um erro em JSON navegaria a moldura do Nexus); erro na própria tela
  (`baixa-msg`). Strings: "Ocorrências" + "Dia a dia" (ocorrência × dia); trackers: "Paradas" + "Dia a dia" (só com
  `dias`). A volta sem hora vai como DATA em "Voltou" e o "de madrugada"/"não registrada" em "Hora da volta".
- **Sem o filtro de Fonte** (Levi, 20/10/2026: "Tire o filtro de fonte"): nenhuma usina aparece em duas fontes (49 nas
  strings, 63 nos trackers, em setembro e em outubro). Ficam o `id="fonte"` (é o FRESCOR do cabeçalho, que o teste de
  sessão vencida lê), o mapa `FONTE` e a fonte na chave e no rótulo "cliente · fonte".
- **Tracker parado agora** (Levi, 20/10/2026: "Se a usina inteira ficou sem dado então sai da conta, se for só aquele
  tracker é bem possível que esteja parado então segue"): `trkAberto` = sem fim, menos quando o episódio tem o aviso "sem
  dado da usina desde dd/mm" (o Voltou diz "usina sem dado desde", e o tempo parado vai até esse dia, com ≈). O tracker
  que perdeu a comunicação sozinho (`sem_com_desde`) passou a contar: "parado agora" com "sem comunicação desde" embaixo,
  tempo até agora. Leitura incompleta da usina segue contando. No pacote de 20/10 11:03: 925 → 898 (saem 63 — Mandaguaçu
  40, Salto Pirapora 3 16, Boa Esperança do Sul 1 5, Marajoara I 2; entram 36 — Barretos 9, Mandaguaçu 9, Aparecida 3 8,
  TIM100 8). Só a tela: a perda e o pacote não mudam. Teste: `tests/test_falhas_parado_agora.py`.
- **Tema**: tokens do `nexus.css`; aberta direto e no Nexus claro, o claro do Nexus; no Nexus escuro, o navy. `--paper`,
  `--mist` e `--green` guardam os nomes de antes porque o `test_porta_nexus` os confere. Sem `zoom` (era 1.2): a escala é
  a do Nexus, como o Painel NOC. Sem o `#prop` vazio no hash.
- **Prova**: os números do print do Levi (Trackers · 2C · Sete Lagoas, crônicos escondidos: 13,6 MWh, 56 paradas, 27
  trackers, 4 parados agora) saem iguais; a 390 px a página não rola de lado. Os testes de tela (`test_falhas_*`,
  `test_porta_nexus`, `test_sessao_vencida_sem_numero_falso`, `test_telas_sem_funcao_fantasma`) prendem os ids `f-mes`,
  `f-inv`, `f-str`, `frio`, `fonte` (o frescor), `t-vaz`, `t-trv` e `t-sc` pelo texto, e o `filtra()` (que serve à
  ocorrência e aos episódios dos números do topo). Os testes de node NÃO prendiam id nenhum: o DOM de mentira cria
  qualquer id que se peça, e o mutante sem `b-xls`, `baixa-msg` e `lista-msg` passava em tudo (revisão de 20/10). Quem
  prende é `test_todo_id_que_o_script_pede_existe_na_pagina`: todo `$('x')`, `getElementById('x')` e `querySelector('#x')`
  do script tem `id="x"` na página (o varredor acha os três do mutante). `tests/test_falhas_ocorrencias.py` roda a página
  INTEIRA no node (DOM de mentira, fetch dublado) com os casos reais (Inhapi 3.3, Guatambu 2.5, Guaratinguetá V 1.3, Itajá,
  Xavantina 2, Aparecida 3): a junção, a perda = soma das paradas, o ≈ pelo dia, o parado agora parcial, a dica do total,
  o drill que segue aberto depois de redesenhar, o casamento por cadastro (o formato exato do `cadastros`), os dias sem
  leitura do tracker, a busca de OS só no ouvinte (estático e pelos pedidos), os vínculos que não seguram a tela (e o teto),
  o vínculo, o 502, a reserva, o link pelo número, o foco, o só leitura, a chave do dia, o "Não gravou" e o Excel.

`/painel/falhas` (debaixo do `/painel` por causa do Caddy): cada string sem corrente e cada tracker parado do mês,
de quando saiu a quando voltou, com a perda em kWh. Link no card "Diagnóstico de performance" da Entrada.
`falhas.py` (régua, pura, `tests/test_falhas_strings.py`) + `falhas_job.py` (montagem do mês, a mesma do estudo de
24/09, `tests/test_falhas_job.py`); o worker (`_falhas_loop`, 30 min) publica `falhas_AAAA-MM.json` já no formato da
resposta e a rota `/api/painel/falhas?mes=` só devolve os bytes. De `FALHAS_INI` (01/09) para frente.
- **Régua de strings (Levi):** 06–18h, **2 h seguidas** sem corrente com o inversor gerando (mediana das strings
  VIVAS >= 0,5 A e >= 12% do pico do dia). Sem corrente = <= 0,1 A, sem leitura, ou < 10% da mediana das outras
  vivas (string morta que lê ruído — Athon, 24/09: 43 a mais que a régua antiga). Somar o dia não serve (sombra do
  amanhecer + do fim da tarde); mediana de todas não serve (metade das strings mortas zera a mediana).
  **Queda em bloco (26/12/2026):** abaixo dos 12% do próprio pico a célula ainda conta quando o inversor já gerou no dia,
  segue com 2 ou mais strings vivas a >= 0,5 A e a usina está em sol forte (ver "O atraso do sino", acima).
- Roda sobre a MESMA curva que as ocorrências baixam (`_falhas_registra` em `_pv_strings_eventos` e
  `_sunop_strings_eventos`), sem chamada nova à API; o worker persiste em `falhas_strings.json`. Curva do passado
  da 2C vem da API PV (`_2c_hist_api`; até 03/10/2026, o 2C_historico do e-mail); API PV e Athon usam as quedas
  gravadas (`perdas_strings.json`) antes de 24/09.
- Sem notícia depois, o episódio segue **em aberto** (pedido do Levi). Trava de string vale para o mês todo; a da
  API PV precisa do de-para nome → idefinversor (`falhas_pv_dev.json`, `plant_devices`, 7 dias).
- Trackers: régua de parado da plataforma; parado que vira severo/médio/leve sai; desvio < 2° o episódio todo não é
  falha; kWp do tracker = inversor ÷ trackers dele, ou o típico medido no cadastro (dividir a UFV pelos trackers
  "vistos no store" inflava ~10×: o store só lista tracker com anomalia).
- Geração (`_falhas_geracao`): a do mês com o banco da Thopen, que uma thread da própria aba busca de 30 em 30 min,
  um mês por vez (`_falhas_ger_buscar` → `_ger_diaria_mes`; vale até 3 h), ou, sem ela, BD_Thopen + BD_Performance na
  hora (`com_pg=False`). A volta não espera o banco. Até 15/10/2026 quem buscava era o laço da Disponibilidade (antes
  de publicar o índice dela); saiu de lá porque a disponibilidade é só do Fracttal e isolada da geração.
- **Workbook `falhas_performance` (Gridco API, id 39, criado em 25/09):** oito abas, nesta ordem —
  `strings_inversor_dia`, `strings_episodios`, `trackers_episodios`, `cobertura`, `strings_os`, `trackers_dia`,
  `disponibilidade_dia` e `atualizacao` (`falhas_publicar.py`, o caminho do gêmeo: xlsx + `sync-xlsx?replace=true`; as
  quatro do meio desde 11/10/2026, ver "11/10/2026 — as quatro abas do catálogo do Nexus", no fim desta seção). O worker
  sobe de hora em hora e só quando o dado muda (`_falhas_publicar_workbook`) — a
  API guarda histórico por linha, por isso as linhas vão pela data de início e o "gerado em" mora na `atualizacao`.
  De 25 a 27/09 só gravava com `FALHAS_WORKBOOK=1` (em nenhuma): o registro do SERVIDOR só tinha 22/09 em diante e,
  ligado, ele trocou a carga completa pela parcial em 25/09 00:45. Desde 27/09 o servidor grava sozinho, com a trava de
  cobertura (ver abaixo). A API não apaga workbook nem aba.
- **Fim de episódio de tracker sem hora (Levi, 25/09):** o registro de trackers só guarda a CLASSE do dia. Tracker que
  some das classes num dia em que a usina leu, ou que vira severo/médio/leve, voltou NESSE dia — `fim` = só a data
  ("hora não registrada" na tela), nunca o fim do último dia parado. MAB200 Tracker 103: a tela dizia "voltou 08/09
  17:38"; na curva, voltou em 09/09 entre 16:45 e 17:00. Usina sem leitura depois = segue em aberto.
- **Nome de inversor sempre pelo `_nrm`** ao casar trava: Indaiatuba 21480|378276|Ipv18 escapava porque o
  plant_devices diz "INVERSOR 1.10" e a queda "Inversor 1.10". Episódio aberto HOJE termina em "agora", não às 18:00.

**27/09/2026 — o cruzamento com as OS do Fracttal e as correções que saíram dele** (`docs/mockups/falhas-strings-x-os-2026-09-27.html`):
- **Entrada vazia não é falha.** Ipv29–Ipv32 eram 41% dos episódios e 55% do kWh de setembro: entradas sem string ligada
  (0 A cravado o dia inteiro), nunca citadas em OS. `falhas.avaliar_dia` devolve, além das mortas, `vivas` por inversor
  (gerando ≥ 50% das vizinhas com o inversor a 30% do pico) e `sempre_zero` em cada morta; `_falhas_registra` guarda os
  dois. Na montagem, entrada vazia = nenhuma volta de verdade no histórico gravado (retorno em massa não conta; "queda no
  meio do dia" também não: aparece em 172 entradas vazias por buraco de captura) + zero em toda curva + o inversor já
  com as vivas do cadastro. Sai do mês inteiro e vai para `strings.entradas_vazias`. **Não corte pelo número de strings
  do cadastro**: SMP100 5.2 tem 17 no cadastro e ST19–25 são reais (OS 13297).
- **Inversor com o mesmo nome em todo lugar**: id (`INV-367159`, quando o plant_devices falha — Santana do Ipanema, 27/09
  23:41), nome do plant_devices ("INVERSOR 3.3") e o da queda ("Inversor 3.3") viram o do cadastro (`inv_canon` +
  `inv_cadastro` no falhas_job). Sem isso a entrada vazia não casava com o cadastro.
- **Fontes novas**: String Box pela curva da combiner (`_pv_comb_curvas`, a MESMA resposta do custom_query, que já traz o
  dia inteiro; chave "pvsb", porque a API PV registra a mesma usina pelo Ipv≈0 e um apagaria o outro); RenoGrid pela
  série que o generate-chart da tabela já devolve (`_se_serie_ultima`, em W, grade de 15 min — a assinatura de
  `se_string_power` não mudou porque os testes da tabela a trocam por uma função de 3 argumentos); Banco da Thopen por
  `_falhas_pg_varre` (1 consulta por usina, de 2 em 2 h e uma depois das 18:30, sem o 2º passe da mediana; consulta vazia
  não registra). A trava vale pelo `ids` que a curva registra (pvsb e pg).
- **Volta falsa da manhã**: volta que morre de novo antes do meio-dia é o mesmo episódio — antes das 9h com até 2h30 viva
  (pouca luz) ou a qualquer hora com até 1 h viva (pisca: a ST15 voltou 08:20–09:10 e 09:40–10:00). Só junta episódio que
  JÁ tem 2 h seguidas: somar pedaços curtos é a régua recusada. SMP100 5.2 ST15 (um defeito, OS 13297) ia de 11 episódios
  para 3; os que sobram são volta de 2h40 ou dia sem dado. Na régua nova usa `ini_producao` da morta.
- **Trava com OS aberta**: `_falhas_os_abertas` (4 consultas por status ao Fracttal — a API não aceita lista —, a cada 6 h,
  só "recomposi"), `/api/strings/trava-aviso` (o Monitoramento pergunta antes de trancar, `_travaOk`) e
  `strings.travas_com_os` na aba. Casa pela chave da trava com o nome de inversor de HOJE: a Guatambu tem a Ipv18 trancada
  na Guatambu 1 INVERSOR03 e a OS 11016 aberta no INVR3.2 (Guatambu 3), mas em julho/agosto a Guatambu 1 gravava quedas
  no "Inversor 3.2" — o nome mudou no caminho e a ligação não está provada.
- **Histórico do PC no servidor**: `POST /api/painel/falhas/historico` (login) guarda a carga; o worker junta só o
  dia-fonte vazio ou ausente, antes de hoje (`_falhas_importa_historico`). Não há acesso ao disco do servidor. O backup
  `plataforma_series` não é mais publicado desde 09/12/2026 (~206 mil linhas trocadas inteiras a cada 6 h, e a API guarda
  uma versão de cada linha que muda: o banco encheu em 05/12); a última cópia segue no banco para o `restaurar_series`.
- **Workbook**: grava sozinho só no Linux (o servidor); `FALHAS_WORKBOOK=1/0` força. E só sobe mês cujo registro de strings
  começa até o 4º dia e que já tem um dia de curva avaliada com as vivas (`_falhas_cobertura_ok`; `strings.dias_registrados`,
  `strings.dias_com_vivas`) — logo depois do deploy o servidor ainda não separou as entradas vazias.
- **Virada de mês**: `_falhas_meses_a_montar` (o anterior é refeito até o dia 2); quem estava em aberto no fim do mês e
  amanhece igual no dia 1 leva `desde` e o aviso "vem do mês anterior" (`abertos_antes`).

**28/09/2026 — volta só com prova, filtros e os trackers em aberto contra o tempo real:**
- **String "voltou de madrugada" sem ter voltado** (MAB100 3.9 ST03/ST04, sem corrente desde 04/09, partida em 25/09
  06:38): a queda do dia seguinte que começa depois das 07:30 continua o episódio se a string está morta desde que o
  inversor começou a gerar (`ini_producao` + 20 min) ou, sem essa hora, se caiu até as 10:30; e registro de madrugada sem
  nada gerando não conta como "a usina apareceu" (Assis 5.1). 262 voltas falsas no mesmo dia em setembro → 28.
  E a volta de até 1 h que morre de novo no mesmo dia junta a QUALQUER hora (antes, só até o meio-dia): MTS100 3.7 ST11
  passou o 23/09 sem uma leitura acima de 0,5 A na curva, e as quedas "voltavam" 30 min às 12:40 e às 14:30. O que
  sobra desse tipo em setembro é 1 caso (MTS100 4.2 ST13, 23/09): a régua das quedas só marcou a queda às 12:30 —
  sem a curva daquele dia gravada, não há como provar; a curva da SunOp de dia passado existe e resolveria.
- **Filtro por inversor e por string/tracker** na aba (`f-inv`, `f-str`; ordem natural, 3.1 ≠ 3.10; na ocorrência do
  inversor vale a string da lista: a ocorrência entra se a contém). Rótulo e seletor ficam no mesmo `.fpar` para quebrarem
  de linha juntos.
- **Trackers em aberto × tempo real** (Levi: "batem com o tempo real?"): às 15:44 batiam 359 dos 738 parados. Três causas,
  todas no `falhas_job`: (1) o descarte "no alvo (desvio < 2°)" usa o desvio do registro, medido contra a MEDIANA DA
  FROTA — com metade ou mais da frota parada (`FRAC_FROTA_PARADA`, frota = cadastro ou a vista no mês) ele dá ~0 e sumia
  justo com a usina inteira parada: 1.671 dos 1.692 descartes de setembro (Brodowski 52/52 a 0,6° desde 24/09,
  Santa Bárbara I 52/52 em 0,0° desde pelo menos 19/09 — a mesma que motivou a regra em 24/09, lida errado). Dia assim não
  descarta e o desvio dele não entra na perda (sem outro, fator 25%), com o aviso "maioria da frota parada"; (2) dia que o
  registro leu mas não classificou (`classes` None: cobertura < 0,5 — MAB100 0,43, CPP100 0,34) fechava tudo "voltou
  (hora não registrada)": agora atravessa, e o em aberto leva "leitura incompleta da usina desde"; (3) dia de classe
  "parado" com o último evento "voltando" (leitura que teleporta, Barretos 2: 172° e 8·10¹¹°) fechava "voltou a girar":
  a classe do dia vence. Medido na mesma foto: 334 → 619 dos 622 do tempo real. O que sobra na aba e não no tempo real é
  usina sem dado ou sem classificação hoje (com aviso) e o atraso do registro (30 min) + pacote (30 min).
- **Backfill da curva da SunOp** (`_falhas_backfill_sunop_loop`, no worker, 15 min depois da largada e de 6 em 6 h):
  cada usina-dia da Athon e da Axis, do mês que o pacote ainda remonta (`_falhas_bf_inicio`: o corrente e, até o dia 2, o
  anterior; até 09/12/2026 era de `FALHAS_INI` a ontem, e cada régua nova refazia todos os meses fechados) a ontem, sem registro da régua nova, com registro pela metade
  (avaliado antes das 18h: a plataforma caiu, deploy) ou de antes das vivas ganha a curva de strings direto na API da
  SunOp, na hora da usina — um lote por vez, um dia por minuto (rajada derruba a conta na borda). Dia baixado fica em
  `falhas_backfill_sunop.json`; lote que falha para a passada sem gravar o dia pela metade; usina sem leitura no dia
  não ganha registro (vazio apagaria as quedas gravadas dela). Equivalência em 27/09: 14 de 14 strings mortas iguais,
  mesma hora, mesmas vivas nas 10 usinas da Athon. ~13 POSTs por dia, US$ 0,0005 cada acima da cota. **Não pelo acervo
  do gêmeo**: até 28/09 ele vinha em UTC lido como hora da usina (corrigido, ver "Curva da SunOp pelo acervo do gêmeo"),
  e continua direto na API porque o acervo tem strings pela metade — o backfill precisa do dia inteiro.
- **O tempo real também erra**: Guaratinguetá V às 15:44 tinha 48 "parados" com 40 min de curva (15:10–15:50, os trackers
  indo de 46° a 55°) — a v2 não tem piso de cobertura e o `dia_coberto` (4 h) só vale na pré-classificação. A aba não o
  pegou porque o registro não classifica dia com cobertura < 0,5.

**29/09/2026 — sombra não é falha** (Levi, com print da aba: MAB100 4.2 ST07 em 02/09 e 5.1 ST07 em 12/09, "funcionando
normalmente" no Fusion):
- A string sai de 50% das vizinhas e desce em **rampa** — uns 4 pontos a cada 10 min, com o inversor a 95–100% do pico —
  até ficar abaixo de 10%: sombra crescendo. String que abre cai num degrau. `falhas.avaliar_dia` põe o trecho que entra
  ou sai por uma rampa de `QUEDA_GRADUAL_MIN` (40 min) ou mais em `sombras`, fora das `mortas`. Rampa: em toda célula
  entre a última leitura a ≥ 50% das vizinhas (com qualquer luz: no nublado a sombra some) e o trecho, o inversor forte
  (≥ 30% do pico) e a razão num sentido só (`RAMPA_FOLGA`, 0,05).
- **Não meça só o relógio** desde a última leitura boa (a 1ª versão, que não subiu): chamava de sombra 23 trechos em 9
  inversor-dias sem rampa nenhuma — buraco de dado no meio (MTS100 3.7 ST11–13 em 22/09, SMP100 6.1 em 18/09:
  amanheceram mortas), dia no patamar de 20% do pico (CPP100 4.1, 14/09) e string piscando (SMP100 3.1 ST03). Dos 28
  episódios de entrada lenta na varredura de setembro (curva do 1º dia de 632 episódios de curva), só 3 são rampa: os
  dois da MAB100 e a MTS200 2.15 ST04 (19/09).
- Na montagem, `strings.sombras` lista o que saiu, para conferir. Sombra que termina o dia morta e amanhece morta volta a
  ser falha, com o aviso "começou devagar" (`sombra_amanheceu`).
- O registro guarda a versão da régua (`regua` = `FALHAS_REGUA_VER`) e o backfill da SunOp refaz o dia avaliado com a
  anterior (~13 POSTs por dia do mês). Banco e RenoGrid não têm backfill: dia passado fica como foi avaliado (a API PV
  tem, ver abaixo, mas não refaz a régua anterior).

**29/09/2026 — a queda gravada da API PV de dia passado não vale** (Levi, com print da Rodrigues 2.1 Inversor 1.1: "As
strings citadas estão trancadas"). Não eram trava — as trancadas eram as Ipv4/5/9/10/14/15/19/20/24:
- O motor de ocorrências grava o dia que passou pela POTÊNCIA por string da PV Plataforma (trygenerate;
  `_perdas_str_backfill`, depois da meia-noite). Na corrente da API PV do mesmo dia (custom_query v2) ela errava a
  string: Rodrigues 2.1, 10/09, Ipv13/16/17/18/21/22/23 "zeradas" nos 8 inversores e gerando 9–14 A ao meio-dia; Ouro
  Branco, 15/09, 432 acusadas e nenhuma morta; Ipv29–32 num inversor de 28 entradas (Sorocaba, Guatambu 4). Das 1.151
  quedas gravadas da API PV na aba em 29/09 (107 MWh), ~95% eram string gerando.
- `falhas_job.FONTE_POTENCIA_DEPOIS_DO_DIA`: a queda da API PV gravada depois do fim do dia (ts ≥ meia-noite de
  Brasília) sai do store antes de tudo — nem episódio, nem dia visto, nem "voltou"; `strings.pv_potencia_fora` conta as
  usinas-dia. A gravada no próprio dia (corrente de hoje) segue valendo onde a usina-dia não tem a régua sobre a curva.
- A corrente de hoje também inventa string no detector antigo: a Tanabi 2 só reporta uma corrente por inversor (Ipv1) e
  ele acusava Ipv2 a Ipv24 (460 episódios em 24/09). A régua sobre a curva exige duas strings vivas e não acusa.
- **Backfill da curva da API PV** (`_falhas_backfill_pv_loop`, só no servidor; `FALHAS_BF_PV=1/0` força): a usina-dia
  do mês que o pacote ainda remonta (`_falhas_bf_inicio`, desde 09/12/2026) sem a régua sobre a curva ganha a corrente do dia pela API PV — primeiro a que tinha queda gravada, do dia mais recente
  para trás. 1 consulta histórica por usina-dia, da cota da CONTA (800/dia e 200/h, a mesma da combiner e da coleta da
  noite): para com a cota do dia abaixo de `FALHAS_BF_PV_RESERVA_DIA` (450) ou da hora abaixo de 60, 30 s entre pedidos,
  120 por passada (de hora em hora). Não refaz a régua anterior. `falhas_backfill_pv.json` guarda a usina-dia pedida:
  sem leitura na API, não volta a pedir.

**30/09–01/10/2026 — desconsiderar, volta com prova e a entrada que o inversor não manda** (pedidos do Levi com print):
- **Desconsiderar ocorrência** (MAB200, 22/09 07:10–09:40: strings abaixo de 1 A com os trackers parados): checkbox na
  linha do episódio e do tracker; `POST /api/painel/falhas/desconsiderar` grava em `falhas_desconsideradas.json` (estado,
  com quem e quando), o worker lê na montagem (`desconsideradas=`) e a chave é `falhas_job.chave_str`/`chave_trk`. Sai dos
  episódios, da visão por inversor × dia e dos totais; o laço do worker acorda ~1 min depois da gravação (mtime do
  arquivo). **O checkbox marca E desmarca** (05/10, "o CheckBox só marca e não desmarca"): marcada na visita, a linha
  fica na tabela apagada (`DESC_VIS`, `tr.desc-on`) e fora das contas, e desmarcar devolve; a tela muda na hora e volta
  atrás se o servidor não gravar — a caixa não trava esperando a resposta (Inhapi TRK13/TRK52 gravaram às 12:15 e as
  caixas ficaram marcadas e cinzas). Na visita seguinte a desconsiderada some da tabela e fica em "desconsideradas
  (N)", de onde volta. Teste: `tests/test_falhas_desconsiderar.py`.
- **Duração no dia** (05/10, na visão por inversor e dia; desde 20/10/2026 no acompanhamento diário da ocorrência, que
  substituiu essa visão): o `h_sol` da linha SOMA as strings (20 strings × 10,9 h = 218 h na
  Guaratinguetá V 1.4); `dur_h`/`dur_min_h` são a maior e a menor duração de uma string no dia e `janela` o
  "HH:MM–HH:MM" (no título). É de RELÓGIO entre 06 e 18 h (`dur_relogio`): string fora o dia todo = **12 h**, o
  período solar (Levi: "pode colocar duração 12 hrs, que é o período solar (6 as 18)"); amanheceu morta (desde a
  partida do inversor, ou caiu até 07:30 sem essa hora) conta das 06:00, sem volta vai até as 18:00 (hoje, até agora).
  A perda segue pesada pelo sol. Outubro no PC: 390 de 539 linhas com 12 h. Pacote montado antes da coluna (setembro,
  que não remonta mais) mostra "—" (a média por string em horas de sol, o "≈" de antes, não é duração de relógio).
- **A volta do fim da tarde precisa de prova** (MTS100 6.3 ST06, 13/09 16:50): a string morta lê 0,1–0,35 A de fuga, passa
  dos 10% das vizinhas que também caíram e "voltava" — o episódio de 11 a 15/09 virou dois. A volta do ÚLTIMO trecho do
  dia só vale com sol forte ou a string a ≥ 50% das vizinhas (`falhas.avaliar_dia`); régua `2026-09-30-volta-com-prova`.
- **Entrada que o inversor não manda** (Fazenda Limão: "pra mim fazenda limão não aparece essas strings 29 a 32"). Em
  30/09 o INVERSOR06 mandou 1.437 registros com Ipv1 a Ipv28 e UM, às 09:00, com 92 campos (Ipv29 a Ipv32 = 0, Upv29,
  Pac1–3, Ri). A régua lê célula sem leitura como sem corrente: a fantasma "morria" o dia inteiro. No servidor, em 30/09,
  Ipv29+ eram 328 dos 433 episódios da API PV e 43 dos 82 MWh (Fazenda Limão, Guatambu, Nova Londrina 2, Poconé 1,
  Colorado 1, Belo Jardim, Canarana 1, São Bento do Una — todos inversores de 28 entradas). A prova da entrada vazia não
  pegava porque pede zero em TODO dia de curva, e no dia sem o registro solto a fantasma nem está na curva (conta como
  dia em que ela gerou). Duas travas: (1) `_pv_curvas_strings_de` tira a entrada que vem em menos de
  `PV_ENTRADA_MIN_FRAC` (25%) dos registros do inversor — vale para ocorrências, régua, drill e CSV; (2) o registro do dia
  AO VIVO guarda `entradas` (maior IpvN regular, contando a trancada, só do inversor que gerou) e o `falhas_job` tira do
  mês inteiro a string acima do maior número visto (`entradas_inexistentes`, "entrada que o inversor não manda: fora").
  Backfill não ensina (a curva do custom_query não é o pacote do inversor). Antiga × nova no dia real: só as 4 séries
  fantasmas mudam (1 ponto cada), 232.398 pontos iguais. Testes: `tests/test_falhas_entrada_fantasma.py` e os de
  `test_falhas_job.py`. **Só limpa o mês depois que a usina tem um dia ao vivo registrado com o código novo** — e o mês
  anterior só é remontado até o dia 2.
- **A fantasma que vem em MAIS de 25% dos registros** (08/10, Levi: "está puxando strings que não existem no PV
  Operation"). De 02 a 05/10 cinco inversores da Fazenda Limão 1 mandaram Ipv29–32 = 0 em boa parte dos registros (o
  registro do dia diz 32) e nos outros dias não mandaram (28). O "maior número visto" (32) desfazia a inexistente, e a
  vazia não fechava porque o dia sem a entrada no pacote — e os de antes do `entradas`, 28–30/09 — contavam como dias
  em que ela gerou. Prova pelo dia (`INEXIST_DIA` no `falhas_job`): num dia ao vivo em que o inversor gerou, a entrada
  veio em menos de 25% dos registros (o número do dia fica abaixo dela), e em TODO dia ao vivo em que ela veio ficou
  zerada; sem volta no histórico, número acima das strings do cadastro e o inversor com as vivas do cadastro **nos dias
  com o número** — dia sem o número (antes de 01/10, backfill) não decide nem conta nas vivas: a revisão adversarial
  mostrou a string real que gerou num dia desses, morreu de madrugada e sumiria com um dia de pacote degenerado (a
  Ceilândia 2 grava 1 e 24). Vai para `entradas_inexistentes` com o número que mais se repete ("o inversor manda 28
  entradas"). Antiga × nova no dado do PC: outubro 44 linhas a menos (Fazenda Limão 21; São Bento do Una, Primavera 1 e
  2, Córrego do Sapucaia 23; ~8,5 MWh), só Ipv29–32, nada entra, trackers iguais. **Setembro ficou com as fantasmas da
  Fazenda Limão no pacote fechado em 02/10** (444 strings-dia, ~18 MWh no PC): ele só remonta se o arquivo sumir, e
  remontar hoje traria também a deriva do dado desde 02/10 — decisão à parte.
- **Tracker sem comunicação não entra** ("alguns trackers estão como 'parados' porém ficaram sem comunicação, não quero
  esses trackers no relatório"). Desde 08/09 o tempo real conta como parado o sem comunicação travado num ângulo
  (`_trk_promove_semcom`) e o registro só guardava "parado". O registro do dia passa a guardar `sem_comunicacao` (lista,
  `_trk_semcom_set` — a etiqueta roxa) nos 4 pontos que gravam o `_trk_eventos`; no `falhas_job` o dia sem comunicação
  atravessa (não é parado nem volta), não entra na conta da frota parada e vai para `trackers.sem_comunicacao`. O parado
  de verdade que perde a comunicação fica sem fim e com `sem_com_desde` + `visto_ate` (o último dia em que o viram
  parado): a perda é só dos dias em que comunicava, e ele sai de toda conta de "em aberto" (`trkAberto` na aba, `_fim_ef`
  no semanal) — não se sabe se voltou; na coluna Voltou, "sem comunicação desde dd/mm". **Antes de 01/10 a marca vem das
  fotos da ronda** (`trackers_parados_hist.jsonl`, `_falhas_trk_semcom_hist`): vale a última foto do dia que listou o
  tracker; rótulo repetido (a ronda junta Guatambu 1 a 4 como "Guatambu", com um TRK1 em cada) só vale com todos sem
  comunicação; e o dia SEM FOTO nenhuma (ronda que não rodou), até `TRK_SEMCOM_LACUNA_MAX_DIAS` (4) seguidos, é sem
  comunicação se o tracker estava assim na foto de antes e na de depois (Santa Bárbara I Tracker 48: sem comunicação em
  toda foto de 15 a 30/09 e "parado" em 20 e 26/09, sem ronda). O servidor não faz a ronda: a do PC vai por
  `POST /api/painel/falhas/trk-semcom` (login; `scratchpad/envia_trk_semcom_servidor.py`). Setembro no PC: 5.597
  tracker-dias de 559 trackers saíram, 1.065 → 738 MWh. Teste: `tests/test_falhas_trk_semcom.py`.
- **"Trackers que pararam"** (card da aba de trackers): os trackers diferentes do recorte, quantos começaram no período,
  quantos já vinham parados (`cronico` ou `desde`) e quantos seguem parados agora; com "Esconder crônicos" ligado, o card
  diz que os de antes estão escondidos. **No relatório semanal** (bloco 04, `relatorio_semanal.trackers_pararam`): os
  DISTINTOS (id da usina na fonte + tracker; sem o id, fonte + nome + tracker — desde 11/10 sem a fonte quando há id, ver
  "Fonte do tracker pelo cadastro") parados em algum momento da semana, por quantidade — total, quantos
  começaram na semana, quantos seguiam parados no fim e as usinas com mais trackers (Levi: "distintos viu, por
  quantidade"). 21–27/09 no PC: 770 (301 começaram, 500 seguiam parados; Barretos 106, Brodowski 102).

**11/10/2026 — as quatro abas do catálogo do Nexus** (Levi: "Dê seguimento a todas essas que não foram criadas, faça
funcionar"). O catálogo do Nexus (`nexus/dados/catalogo.py`, fatos `falha_tracker_dia`, `cobertura_falhas`, `os_string`
e `disponibilidade_dia`; seção "Falhas da plataforma com `plant_id`" do `nexus/dados/CLAUDE.md`) registrou em 08 e
09/10 abas que a plataforma nunca publicou: o desenho delas nasceu da Operação no Mês do Dashboard Thopen (5080; o
leitor do 5080, `thopen/fonte_operacao.py`, e o spec, `docs/superpowers/specs/2026-10-08-thopen-operacao-no-mes-design.md`,
ainda não estavam na main em 11/10). Aqui só a publicação. **Colunas novas só no FIM e abas novas antes da `atualizacao`**: nada que existia mudou de nome ou de lugar
(o BI e o Nexus leem por posição). Tudo sai do que o worker JÁ monta — nenhuma chamada nova a fonte paga nem ao Fracttal.
- **`plant_id`** no fim de `strings_episodios` e `trackers_episodios` (sempre texto: "297378" e 297378 viram células
  diferentes). É a chave dos episódios no catálogo: pelo nome, a Brodowski junta os dois cadastros dela na API PV (52
  trackers em vez de 103). O pacote do mês já o trazia nos episódios; desde 20/10/2026 as linhas inversor × dia do
  pacote (`strings.rows`) também o levam (ver "Strings e trackers: tabela única, Vincular OS e download"), mas a
  `strings_inversor_dia` segue agregando usina × inversor × dia e sem a coluna (colunas explícitas no `falhas_publicar`).
- **`dias_comunicou` e `dias_sem_prova`** no fim de `trackers_episodios` (Levi, 08/10: "quando fica parado sem
  comunicação essa ocorrência é ignorada; se a usina comunicou inversor ou string então aí conta"). Comunicou no dia = a
  régua de strings leu PRODUÇÃO da USINA (nome canônico, qualquer fonte e cadastro — a Brodowski 297381 não tem
  registro de strings e a 297378 tem todo dia; `vivas` ou `mortas` no registro, ou a curva da 2C) ou a geração do dia
  passa de 0. Registro de madrugada sem nada gerando não prova; a geração sozinha não serve (é D-1: o dia corrente sairia
  sempre "sem comunicação"). `dias_sem_prova` = dia que a GERAÇÃO ainda não cobre, sem prova nenhuma: Barretos, Céu
  Azul, Ceilândia 1 e Cidade Gaúcha não têm string lida e só provam pela geração, que o BD_Thopen grava 0 até o
  fechamento das 23:30 (às 15:00 de 08/10, 72 episódios do dia saíam com 0 dia de comunicação). **Fechado é pela geração,
  não pelo relógio** (revisão adversarial de 11/10): o dia fecha quando a geração do mês chega até ele (`GER_ATE` no
  `falhas_job`, o maior dia em que alguma usina gerou; sem geração nenhuma no pacote, vale o relógio). Pelo relógio, às
  00:05 a geração em uso era a que a Disponibilidade buscou às 23:50 (cortada no D-1 dela: até anteontem) e o dia de
  ontem saía "não comunicou" — o tracker parado só nele sumia do card do 5080. Nos stores reais de 11/10, às 00:05 com a
  geração até 09/10: o `trackers_dia` de 10/10 ia de 58 linhas ("sim") para 64 (+6 "sem prova": Barretos, Ceilândia 1,
  Céu Azul e Sete Lagoas, 23 trackers), os outros dias iguais. Volta a 0 quando a geração do dia chega. Limite: a
  `GER_ATE` é da frota — com o banco da Thopen já fresco e o fechamento do BD_Thopen atrasado, a usina do BD_Thopen sem
  string lida ainda sai "não comunicou" no dia que o banco já cobre (o kWh do pacote não diz de qual base veio).
- **`cobertura`** (1 linha = mês × SISTEMA × `plant_id`; `dias_strings`, `dias_trackers`, `dias_comunicou`): quem a
  plataforma MEDIU no mês, com ou sem falha — sem ela, a usina sem linha nos episódios sairia "0 falhas" no cliente, e
  pode ser usina que a plataforma nem monitora. Dia de strings = registro com `vivas`/`mortas`, queda gravada no store
  (fora a 2C) ou curva da 2C; dia de trackers = registro classificado com cobertura > 0. **`0` = a régua registrou o
  cadastro e não houve leitura** (Céu Azul e Ceilândia 1 nas strings: registradas sem produção; MTS100 nos trackers: a
  SunOp devolve curva vazia); **vazio = a régua nem registrou o cadastro no mês** (não medido: a de trackers na usina sem
  tracker monitorado, a de strings na que só tem tracker — Brodowski 297381, Tucano 1 e 2). A **String Box sai na linha
  da API PV** (`falhas_job.FONTE_SISTEMA`: é a mesma usina, o mesmo `plant_id`, guardada em "pvsb" só para um registro
  não apagar o outro) e o tracker vai pela fonte do cadastro (abaixo). Até a revisão adversarial de 11/10, outubro tinha
  32 `plant_id` em duas linhas, cada uma com um 0 falso (21480: Banco com 0 dia de strings e 3 de trackers, API PV com
  10 e 0; Brodowski 297378: String Box 11 e 0, API PV 0 e 11). O `dias_comunicou` é da USINA, repetido em cada
  `plant_id` dela: não somar entre linhas. Vai pelo 1º dia medido, para o cadastro que aparece no meio do mês entrar no
  fim.
- **Fonte do tracker pelo cadastro, não pelo tamanho do id** (revisão adversarial de 11/10; `falhas_job.fonte_de`). O
  registro de trackers (`trk_eventos.json`) é um store só das quatro fontes, chaveado pelo `plant_id`, e não dizia de qual
  fonte cada usina era: a montagem chutava pelo tamanho do id (até 5 dígitos = Banco, `fonte_pelo_id`). A API PV tem 29
  cadastros de 5 dígitos (Indaiatuba 1 a 4 = 21480–21483, Embu Guaçu, Nova Londrina, Altair, Ceilândia II e 1, Céu Azul,
  Tanabi, Mandaguaçu, Canarana), que saíam "Thopen · Banco" (o Banco vai de 1 a 34) — e o Nexus, que liga o `plant_id`
  pelo de-para do sistema, procuraria o 21480 no Banco. Vale, nesta ordem: a `fonte` que o registro grava (os quatro
  gravadores do app, `_sunop_eventos_calc`, `_trk_ev_backfill`, `_owen_eventos_calc` e `_pg_eventos_calc`, desde
  11/10; ver o comentário do `_TRK_EV_PATH`); o de-para da API PV (`falhas_pv_dev.json`) e o registro de strings (o mesmo
  `plant_id` em pv/pvsb é da API PV, em pg é do Banco), quando dizem uma fonte só; e, sem nada disso, o tamanho do id.
  - **A chave da ocorrência (`chave_trk`) continua pelo tamanho do id**: é o que o analista desconsidera e a tela devolve
    ("pg|21480|..."); mudar a chave junto com a fonte devolveria à aba as ocorrências que ele já tirou. É identificador,
    não fonte.
  - O **"desde"** do mês anterior (`abertos_antes`) casa pelo `plant_id` e o tracker, sem a fonte, e o relatório semanal
    conta os trackers distintos do mesmo jeito (`relatorio_semanal.trackers_pararam`): setembro, montado em 02/10 e não
    mais remontado, tem o 21480 como Banco, e na semana da virada o mesmo tracker viria com as duas fontes.
  - Nos stores reais de 11/10 (cópia de 22:35), o `falhas_job` de `1d0cae7` × o corrigido: strings iguais (841
    episódios, 1.198 linhas); `trackers_episodios` as mesmas 3.010 linhas (mesma chave) e só a fonte muda, Banco → API
    PV, em 741, todas dos 29; `trackers_dia` as mesmas 583 linhas e a fonte muda em 126; `cobertura` 192 → 159 linhas,
    159 `plant_id`, 0 em duas linhas, e cada régua de cada `plant_id` dá o maior valor que as linhas de antes davam (158
    de 159; a 22841, Ceilândia II, juntou 1 dia da API PV e 10 da String Box: 11).
- **`trackers_dia`** (1 linha = fonte × `plant_id` × dia com tracker parado; `trackers` em lista, `qtd`, `comunicou` =
  "sim" ou "sem prova"): só os episódios que ficam na aba (nem descartados nem desconsiderados), só no dia em que a usina
  comunicou ou no que a geração ainda não cobre, sem outra prova. Trackers distintos no mês saem da LISTA, nunca da soma
  da `qtd`. A fonte é a do cadastro (acima).
- **`strings_os`** ("Strings é OS", Levi, 08/10: o cliente vê as strings das OS do Fracttal, não a régua de 2 h). **1
  linha = OS de recomposição de string × INVERSOR** com a **data do evento** no mês (`mes, data_evento, cliente, usina,
  plant_id, inversor, os, status, strings, qtd, origem`): a OS 13585 da Altair tem seis tarefas, uma por inversor, e
  sai em seis linhas, cada uma com as strings da sua `task_note`. **A chave é (`mes`, `os`, `inversor`)** e não repete
  (`test_strings_os_e_uma_linha_por_os_e_inversor_e_essa_e_a_chave`). O catálogo do Nexus (só na pasta principal, sem
  commit em 11/10) diz (`mes`, `os`) e "1 linha = 1 OS": a frente do Nexus corrige o fato `os_string` para chave (`mes`,
  `os`, `inversor`) e grão "1 linha = 1 OS de recomposição de string × inversor, com a data do evento no mês" — **antes
  do push e do deploy deste trabalho** (regra 10: aba que o catálogo do servidor não conhece cai no radar como nova).
  - Da varredura que a Disponibilidade já faz (`_frac_disp_recalcular`, 30 min): ela guarda `note`, `task_note` e
    `creation_date` da MESMA resposta (`_DISP_CAMPOS_TASK`), o `_falhas_os_string(wos)` grava o índice **`os_string` no
    `frac_disp_index.json`** e o worker das falhas o lê (`_falhas_os_string_indice` → `falhas_job.montar(os_string=)`).
    Erro nesse índice não segura a Disponibilidade: sem a chave, o mês sai sem a aba (vazio, "não publicado").
  - Entra a OS viva cuja descrição tem "recomposi" E "string" (só "recomposi" pegava a OS 15308, alimentação da ETM da
    Inhapi); cancelada fora. Evento = `event_date`, ou a criação, no dia de Brasília — **até 11/10 a varredura não
    guardava a criação** e a OS sem `event_date` ficava fora de todo mês. A nota da OS só vale para OS de um inversor.
    Texto livre não vai ao índice (a nota tem nome de técnico): só o que foi lido dele.
  - Usina pelo código do ativo + prefixo do cliente (`PREFIXO_CLIENTE`: a Ipixuna é IPX100 na Thopen e 2C-IPX100 na 2C);
    na dúvida, sem usina — nunca a de outro cliente.
  - `origem`: `texto` (a linha `Strings sem corrente: N (Ipv3, Ipv7)` que o OS Creator escreve, `_RX_OS_STR_QTD`; o N é a
    quantidade), `citadas` (`_falhas_os_citadas`), `estimado` (evento até `OS_STRING_ESTIMA_ATE` = 31/10/2026, sem linha
    nem citação: as strings que a régua viu sem corrente naquele inversor no dia do evento — Levi, "adapte todas desse
    mês, do nosso lado, sem tocar no Fracttal") e `sem_quantidade` (`qtd` vazio, **nunca 0**: a OS existe, a quantidade
    é que não se sabe). O 0 escrito na OS fica 0.
- **`disponibilidade_dia`** (Levi, 09/10: a Disp (%) "calculada pelo Fracttal, da mesma forma que calculamos pelo
  gerencial da plataforma"). 1 linha = usina do catálogo do Gerencial × dia FECHADO do mês (`mes, dia, cliente, usina,
  usina_fracttal, pot_kwp, disp, h_perdidas`), do mesmo `frac_disp_index.json` da aba Gerencial › Disponibilidade
  (`_falhas_disp_mes`): TODA usina × todo dia, inclusive o 100,0 com 0 h do dia sem OS — sem a linha, ninguém separa
  "100%" de "não medido". `h_perdidas` vai junto porque o `disp` de 1 casa, arredondado, desvia a média do mês. Liga
  pelo nome do Gerencial antes do Fracttal: um site do Fracttal pode ser de duas usinas (Aparecida do Taboado 1 e 2).
  - **Setembro para trás é o BD_Thopen** (15/10/2026, a regra da seção "Disponibilidade do Gerencial: só o Fracttal de
    outubro em diante"): o índice traz o mês anterior a `DISP_SO_FRACTTAL_DESDE` com `fonte: "BD_Thopen"`, só as usinas
    da Thopen e a "Disponibilidade Usina (%)" de cada dia. A `disponibilidade_dia` desse mês sai dela (as outras usinas
    saem do mês); `disponibilidade_os` e `disponibilidade_os_dia` saem VAZIAS (não publicadas: o `_falhas_disp_mes` manda
    `oss: None` e o dia vai sem a chave `os`), nunca "nenhuma OS". No 1º deploy, setembro (que segue o índice do dia 3
    em diante) troca as linhas do Fracttal pelas do BD.
  - O índice tem o mês corrente e o anterior. O mês remontado ganha a dele na volta; **o mês que a volta não remonta e o
    índice ainda tem (o anterior, do dia 3 em diante) segue o índice** (`_falhas_disp_fora_da_volta`, só quando muda):
    setembro foi montado em 02/10, antes da aba, e ficaria sem linha nenhuma, e o Gerencial segue recalculando o mês
    anterior o mês todo (OS fechada com atraso). O mês que sai do índice fica com a última que recebeu.
  - **Janeiro** (revisão adversarial de 11/10): o fim da OS só valia no ano de agora (`disponibilidade.consolidar_os`),
    e o índice é refeito com o relógio de agora — de 01/01 em diante o dezembro perdia toda OS concluída nele e,
    seguindo o índice, saía 100% em todos os dias. Agora vale também o fim no ano do evento (o fim num ano antes do
    evento segue fora). Com as OS reais (`frac_mtta_linhas.json`): setembro e outubro de 2026 iguais, valor a valor, na
    antiga e na nova; dezembro/2025 visto em 05/01/2026 ia de 99,907% (9 usinas abaixo de 100, 9 OS) para 100,0% (0 OS)
    na antiga, e a nova dá o mesmo de 31/12.
- **`disponibilidade_os`** (12/10/2026, Levi, para a janela de Disponibilidade da Visão do responsável do Nexus: "Quero
  também que apareça todas as OSs listadas que formaram aquele valor (...) a OS, que tipo de religamento foi, quanto
  tempo demorou, qual foi o total de perda de energia"). 1 linha = OS da conta × usina do escopo dela (`mes, os, usina,
  usina_fracttal, tipo, origem, codigo_ativo, escopo, kwp, inicio, fim, aberta, duracao_sol_min, perda_kwh`), das `oss`
  do mesmo índice (`_falhas_disp_mes` leva a lista enxuta, sem as excluídas): `tipo` = o tipo da tarefa, `origem` = queda
  ou equipamento, `escopo` = usina inteira, cabine N ou inversor N.M, `duracao_sol_min` = as horas de sol (06–18 h) da OS
  no mês, `perda_kwh` = a perda da OS NAQUELA usina pela régua do Gerencial (kWp afetado × horas, sem irradiação): o
  `kwh_usina` do índice (ver "Disponibilidade por OS"), que o `_falhas_disp_mes` leva e o `_disp_os_linhas` usa — as
  linhas de uma usina somam a perda dela. Sem a descrição nem quem criou (o banco tem leitura aberta). Pela data de início
  (a nova no fim).
  - **A OS de duas usinas leva a perda de cada uma, não a repartição pela potência** (13/10/2026): repartir erra quando o
    teto de 100% pega uma usina e não a outra (e, até 15/10/2026, quando a geração desmentia o dia numa só). A usina do
    escopo fora do `kwh_usina` (nenhuma hora de sol nela) fica com a linha, em 0 — a linha não some (a API guarda
    histórico por linha). O índice de antes
    do campo (`kwh_usina` ausente, até a 1ª varredura do worker com o código de 13/10; o worker do PC ainda o publicava
    às 21:29 de 13/10) segue a repartição pela potência — a única conta possível sem ele. A observação do fato
    `disponibilidade_os` no catálogo do Nexus (`nexus/dados/catalogo.py`) ainda dizia "repartida pela potência" em 13/10.
  - **Prova (13/10/2026)**, sobre a cópia do `frac_disp_index.json` do PC de 21:29 (sem o campo): o código de antes × o
    novo dão `disponibilidade_dia`, `disponibilidade_os` e `atualizacao` iguais célula a célula (setembro e outubro; 910
    e 495 linhas de OS). Com o `kwh_usina` reconstruído pela varredura do módulo (`_varrer`) sobre os eventos do mesmo
    índice — a de uma usina leva o `kwh` dela, como no módulo; a de 2+ usinas reproduz o `kwh` da OS em 35 de 38 (±1 kWh
    nas outras: o índice guarda o kWp com 1 casa) —, mudam só 8 células, todas `perda_kwh` de OS de duas usinas:
    setembro, OS 14351 Rodrigues 1 66.065 → 113.958 e Rodrigues 2 54.627 → 6.734 kWh (47.893 kWh na usina errada);
    outubro, Boa Esperança do Sul OS 16109 (2.093) e 16117 (372) e Rodrigues OS 16114 (5.166: a Rodrigues 2 teve o dia 12
    desmentido e vai a 0). A soma das linhas de cada usina fecha com a perda dela em ±5 kWh (o arredondamento por OS,
    igual antes); antes errava 47.895 kWh na Rodrigues 2 em setembro e 5.166 em outubro.
- **`disponibilidade_os_dia`** (14/10/2026, Dashboard Thopen, Levi: "A partir de outubro quero os comentários 100% OS
  Fracttal. Comentários e disponibilidade! Antes deixe como estava!"). 1 linha = OS × usina × DIA em que ela tirou
  disponibilidade (`mes, dia, usina, usina_fracttal, os, tipo, origem, escopo, kwp, inicio, fim, aberta, trechos,
  h_perdidas`): `h_perdidas` = as horas equivalentes que a OS tirou da usina no dia e `trechos` = os horários das 06–18 h em
  que ela foi dona da perda (`"06:00-08:06; 10:55-12:05"`). Sai da MESMA varredura da `disponibilidade_dia`: o `_varrer`
  ganhou o `det_os_dia` (a parcela de cada dono em cada segmento, `frac_af × kWp ÷ ΣkWp dos donos × horas`) e o
  `calcular` põe a lista em `diario[u][dia]["os"]` (`_os_do_dia`); o `_falhas_disp_mes` leva e o `_disp_os_dia_linhas`
  publica. **As linhas de uma usina num dia somam o `h_perdidas` dela** (por construção); a OS de cabine coberta por uma
  de usina inteira só tem os trechos fora dela (até 15/10/2026 o dia que a geração desmentia também não tinha linha).
  - **Por que existe:** o 5080 escrevia o comentário do dia refazendo a conta com as OS do mês (`disponibilidade_os`,
    início e fim) e errava: a Canarana 1 de 08 a 12/10 aparecia com "usina parada o dia todo" ao lado de 87,5% (a geração
    desmentiu a OS de usina inteira e só o inversor 1.8 contou). Refeita fora daqui, a conta não pega a exclusão nem a
    hierarquia (nem, até 15/10/2026, a geração); a parcela tem de vir da varredura.
  - **Prova (14/10/2026)**, sobre a cópia do `frac_disp_index.json` do PC de 14:14 (sem a parcela): os eventos refeitos
    das `oss` do índice (escopo, `dias_exonerados`, sem as excluídas) e o `_varrer` novo reproduzem o `h_eq` de TODOS os
    1.203 dias-usina com perda (810 de setembro, 393 de outubro) e a soma das parcelas fecha com ele em todos; nenhum dia
    com perda sem OS. No 5080 de ensaio com as duas abas desse índice: 250 dias abaixo de 100% em outubro, todos com OS
    (315 linhas), nenhum dia de 100% com OS.
  - Índice de antes do código (sem a chave `os` nos dias, até a 1ª varredura do worker depois do deploy): a aba sai vazia
    e a `atualizacao` conta VAZIO — o 5080 diz "ainda não publicado", nunca "sem OS". Testes:
    `tests/test_disp_os_do_dia.py` (a parcela e a hierarquia), `tests/test_falhas_publicar.py` (a aba e a contagem) e o
    gabarito de `tests/test_disponibilidade_tela_13_10.py` (a saída de antes + a parcela somando o dia).
- **`atualizacao`** ganha no fim `cobertura`, `strings_os`, `trackers_dia`, `disponibilidade_dia`, `disponibilidade_os`
  e `disponibilidade_os_dia` (as linhas de cada aba no mês; a das OS conta vazio no pacote de antes de 12/10/2026, e a
  parcela do dia no índice de antes de 14/10/2026). **Aba que o pacote não montou conta VAZIO, não 0** (0 diria "nenhuma OS" / "nenhuma usina medida" onde só não
  houve publicação); a montada e vazia conta 0.
- **Janela (é condição, não data):** o worker remonta só o mês corrente (e o anterior até o dia 2). Mês montado antes do
  deploy fica sem `dias_comunicou`/`dias_sem_prova` e sem linhas em `cobertura`, `strings_os` e `trackers_dia`
  (contagens vazias) até ser remontado — setembro para sempre; outubro na 1ª volta depois do deploy. A `strings_os` só
  ganha linhas depois da 1ª varredura da Disponibilidade com este código (até 30 min).
- Exceções ao "nada muda a cada volta": os `dias_*` da `cobertura` sobem a cada dia (e o vazio de uma régua vira número
  no dia em que ela registra o cadastro), o `dias_sem_prova` volta a 0, o status da OS muda quando ela fecha, a
  estimativa de outubro cresce durante o dia do evento, o "sem prova" vira "sim" (ou sai) quando a geração do dia chega
  e a disponibilidade do mês anterior acompanha o Gerencial. Uma vez, no deploy: a fonte dos 29 cadastros da API PV de
  5 dígitos passa de Banco a API PV no mês corrente (setembro fica como foi montado). Outra, no deploy de 13/10/2026: a
  `perda_kwh` das OS de duas usinas passa da repartição pela potência à perda de cada usina — também em setembro, que o
  `_falhas_disp_fora_da_volta` regrava porque a disponibilidade do índice mudou (no índice de 13/10, 8 linhas: Rodrigues
  e Boa Esperança do Sul).
- **Ensaio com o dado real do PC (11/10, 21:26; rede cortada, nada gravado; geração vazia, então `dias_comunicou` só
  pela leitura de strings):** o `falhas_job` de antes e o novo sobre os MESMOS stores dão o MESMO pacote em tudo o que
  já existia (só entram `cobertura` e `trackers_dia`); o workbook de setembro + outubro tem 1,19 MB — `trackers_dia` 589
  (575 "sim", 14 "sem prova"), `disponibilidade_dia` 5.200 (130 usinas × 30 + 10 dias), `strings_os` 0 (o índice do PC
  ainda não tem `os_string`); 0 chave repetida (as do catálogo; na `strings_os`, mês + OS + inversor) e 0 `plant_id`
  vazio; a soma das horas do dia dá o mês do Gerencial nas 130 usinas dos dois meses. A `cobertura` desse ensaio (192
  linhas) ainda tinha as linhas partidas; com a revisão adversarial são 159 (ver "Fonte do tracker pelo cadastro").
- Governança (regra 10 do Nexus): aba ou coluna nova aqui = registro no catálogo do Nexus no mesmo trabalho. **Em 11/10
  os quatro fatos (`falha_tracker_dia`, `cobertura_falhas`, `os_string`, `disponibilidade_dia`) só existem SEM commit na
  pasta principal do Nexus** — nem no origin/main nem no worktree `nexus-acessos`: o push/deploy deste trabalho espera a
  frente do Nexus commitá-los, com a chave da `os_string` em (`mes`, `os`, `inversor`), a observação da
  `cobertura_falhas` dizendo que a fonte é o sistema (a String Box na linha da API PV) e que vazio é "a régua não
  registrou o cadastro", e a do `falha_tracker` com "volta a 0 quando a geração do dia chega".
- Testes: `tests/test_falhas_workbook_abas.py` (o caminho do worker de ponta a ponta com o Fracttal e a API do banco
  dublados: varredura → índice → volta das falhas → um POST com as 8 abas; zero medido × vazio; o "gerado em" não sobe
  o workbook; o mês não remontado segue o índice; o erro do índice das OS não segura a Disponibilidade),
  `tests/test_falhas_operacao_cliente.py` (a montagem: comunicou, sem prova — também o dia que a geração ainda não
  cobre —, cobertura por sistema com o vazio da régua que não registrou, a fonte do tracker pelo cadastro com a chave e o
  "desde" de antes, os quatro gravadores com a `fonte`, OS de string e a origem da quantidade, trackers por dia, colunas
  só no fim, contagem vazia × 0; e, de 13/10, o índice de verdade → `_falhas_disp_mes` → aba: a soma das OS de cada
  usina fecha com a perda dela, e o índice sem `kwh_usina` volta a repartir pela potência), `tests/test_falhas_publicar.py`
  (a perda de cada usina pelo `kwh_usina`, a usina sem perda em 0), `tests/test_disp_fracttal.py` (o dezembro em
  janeiro; o fim digitado num ano antes do evento) e `tests/test_relatorio_semanal.py` (a semana da virada).

### Strings e trackers: tabela única, Vincular OS e download (20/10/2026) — o backend

Pedido do Levi (20/10): nas strings, uma tabela só, por inversor (a OCORRÊNCIA: as paradas de string do inversor que se
encostam no tempo), com quantidade de strings, parada, retorno, drill diário para mais de um dia, download e "1.5 Opção de
vincular OS, eu clico no botão e buscas as OSs de recomposição de string desse inversor (...) 1.7 A OS só carrega se eu
clicar em vincular, caso eu não clique não deve carregar nem fazer requisição alguma do fractal"; "1.8 faça algo parecido
com os trackers!"; sem o filtro de fonte. A ocorrência é montada na TELA a partir do pacote; aqui fica o que a tela pede
ao servidor. Nenhuma régua, filtro ou limiar novo: tudo reaproveita a régua que existia.

- **Pacote** (`falhas_job.montar`; o workbook não muda — o `falhas_publicar` escreve colunas explícitas):
  - `trackers.rows[].dias` = `[[dia, de "HH:MM", até "HH:MM", horas, kWh, comunicou], ...]`: o que a conta da perda JÁ
    fazia por dia e jogava fora, para o drill da parada de mais de um dia. Horas e kWh repartidos pelas somas acumuladas
    arredondadas (`_reparte`): os dias somam o `h_sol` e o `perda_kwh` da linha, sem sobra. O dia em que o TRACKER
    ficou sem comunicação não entra (atravessa, como na perda); `comunicou` é da USINA no dia, a régua do
    `dias_comunicou`: "sim", "sem comunicação" (dia fechado sem prova) ou "sem prova" (a geração ainda não cobre).
    Pacote de antes (setembro) não tem `dias`. Medido sobre o registro de trackers do PC de 20/10 (outubro, 4.826
    paradas, 9.354 tracker-dias = 1,94 por parada): +0,55 a 0,68 MB no JSON cru, +51 a 54 KB no gzip que o Flask-Compress
    manda (a parte dos trackers: 119 → 170–173 KB); 0 das 4.826 paradas com a soma dos dias diferente da linha.
  - `strings.rows[].plant_id`: o cadastro da linha inversor × dia. O drill casa o dia com a ocorrência por fonte +
    `plant_id` + inversor, e cinco usinas têm mais de um cadastro (Altair 4, Guatambu 3, Indaiatuba 2, Mandaguaçu 2,
    Santo Antonio do Platina 2). A linha segue no grão de sempre (usina × inversor × dia: é a chave da
    `falha_string_inversor_dia` no catálogo do Nexus e o `n` do `por_cliente`); quando dois cadastros têm o MESMO nome de
    inversor no dia, ela leva `plant_id` None e a linha de cada um em `cadastros` (mesmos campos, com o `plant_id`). A tela
    casa cada item de `cadastros` pelo plant_id DELE (a linha somada não entra em ocorrência nenhuma) e só usa a reserva por
    fonte + usina + inversor na linha SEM o campo `plant_id` (pacote de antes), dia a dia — até a revisão de 20/10 ela
    ignorava o `cadastros` (ver "Drill" acima; teste com o formato exato em `tests/test_falhas_ocorrencias.py`). Nos
    stores do PC de 20/10 é a Itajá (18749574 e 18749576, INVERSOR01 a 04, 24 linhas; no pacote do servidor, nenhuma) — e
    ela parece o MESMO inversor cadastrado duas vezes: as mesmas 11 strings e a mesma perda nos dois, e a linha de sempre
    soma os dois (1.570,9 kWh no dia, `dur_h` 24 h). Antiga × nova sobre os stores do PC (outubro, mesmo "agora", sem
    geração): 8.744 linhas iguais sem o `plant_id`/`cadastros`, 4.826 paradas de tracker iguais sem os `dias`, o resto
    do pacote igual e o workbook igual célula a célula.
- **Busca de OS** — `GET /api/painel/falhas/os?tipo=strings|trackers&fonte=&plant_id=&usina=&inversor=&tracker=&desde=`,
  a ÚNICA chamada da tela ao Fracttal, só no clique: 2 a 4 pedidos com o cache frio (code → ativo, guardado 12 h;
  ativo → OS, 10 min), 0 no mesmo ativo dentro do cache. Resposta `{ok: true, ativo: {code, nome} | null, motivo?, os: [{folio,
  status, tipo, criada, evento, concluida, descricao (≤160), strings (só nas strings), anterior, link "/os/os/folio/<n>"}],
  buscado_em}`, a mais nova primeiro; datas "AAAA-MM-DD HH:MM" no relógio daqui (`_frac_dt_local`); `concluida` = a
  MAIOR `final_date` das tarefas (como o card do ticket), só com a OS concluída; `anterior` = evento antes de `desde`.
  - **Strings**: ativo `{código}-INVR{N.M}` com o código da Info Geral (`_tk_str_cod_bruto_da_linha`), **nunca o
    `_frac_codebase`**: com o índice de ativos vencido (o do PC era de 13/10) ele varre ~150 páginas de `items/` dentro do
    clique. Código de dois clientes (IPX100: "IPX100" é a Ipixuna da Thopen, "2CIPX100" a do Pará da 2C): só o ativo do
    cliente da usina (2C-IPX100-INVR1.1 para a 2C; o sem prefixo e o THPN para a Thopen) — nunca o do outro cliente.
    Filtro = a régua do `strings_os` ("recomposi" E "string", sem acento, cancelada fora), agora numa função só
    (`_falhas_os_vivas_de_string`), que o `_falhas_os_string` também usa. Casos: Guatambu 1.2 (01 a 20/10) → OS 16561, em
    andamento, evento 01/10 (no índice: THPN-GTB100-INVR1.2, Ipv18); Mandaguaçu 4.4 (01 a 15/10) → só a 9915, de 23/07,
    que vem `anterior`. As strings citadas leem descrição, instrução e nota de cada tarefa do ativo (`_falhas_os_citadas`;
    na OS de vários inversores a nota pode citar string de outro — a 16561 tem seis).
  - **Trackers**: o "Code Fracttal" do de-para dos trackers (`trackers_depara.xlsx`, o mesmo do "Criar OS" de tracker),
    casado pelo nome do CADASTRO do `plant_id` (`_falhas_trk_nome_cadastro`, do registro `_trk_eventos`: é o nome do drill
    do Monitoramento, "Altair 3 (75)") e pelo número do tracker. A linha da aba traz a usina canônica ("Altair" = 1 a 5) e
    o número se repete entre as sub-usinas: em outubro, pelo canônico, 365 dos 1.335 trackers ficavam ambíguos; pelo
    `plant_id`, 1.061 com code e nenhum ambíguo (133 em usina fora do de-para, 141 sem Code Fracttal). Número repetido com
    codes diferentes só vale pelo nome exato; sem o cadastro do `plant_id`, a canônica de várias sub-usinas não chuta.
    OS = todas as não canceladas do ativo (a OS de tracker é uma por tracker). Sem code (usina fora do de-para ou o tracker
    "sem par") → `ativo: null` com o motivo, sem pedido ao Fracttal. A 2C entrou no de-para em 22/11/2026 (ver "De-para
    das usinas que faltavam").
  - **Fracttal sem resposta** (429 da cota, rede, 5xx, token): **502** `{ok: false, fonte_ok: false, motivo: "o Fracttal
    não respondeu (...)"}` — nunca "sem OS" (o card do ticket chama sem `falhas=` e mostra o 429 como "inversor não
    achado"). Nas STRINGS, com OS do mesmo inversor (código + N.M, o cliente pelo prefixo) no índice `os_string` da
    varredura de 30 min da Disponibilidade, a reserva responde 200 `{ok: true, fonte_ok: false, reserva: "varredura",
    varrido_em, motivo, ativo, os}` (sem tipo, criação, conclusão e descrição: o índice não guarda texto livre). Sem
    credencial do Fracttal: 503.
- **O vínculo gravado** (`falhas_vinculos.py`, a regra pura; a leitura e a gravação são a `cobertura.Decisoes` do
  `_FV_DECISOES`, no molde do `_DP_DECISOES`: cache de 60 s, a última leitura boa em `falhas_vinculos.json` do cache,
  `GRIDCO_SQL_TOKEN` para gravar; PC e servidor leem o MESMO livro). Livro `nexus_falhas · fato_decisao_vinculo_os`,
  REGISTRADO no catálogo do Nexus pela frente do Nexus antes da 1ª gravação (regra 10); aqui só se grava. CAB
  `decidida_em, data_id, tipo, fonte, plant_id, equipamento, data_id_inicio, os, decisao, origem`: o dia do início vai
  como PAPEL em AAAAMMDD (regra 7) e a API da tela segue com `dia_inicio` "AAAA-MM-DD" (a conversão mora no módulo).
  Só acrescenta; vigente = a última decisão de cada (tipo, fonte, `plant_id`, equipamento, `data_id_inicio`, os).
  Sem pessoa nem texto (regra 8): quem vinculou vai a `logs/falhas_vinculos.log` (`_quem_na_sessao`). Só a FORMA de
  id e de equipamento passa (revisão de 20/10: o livro é de leitura aberta, nunca se apaga, e aceitava "Fulano da
  Silva" no `plant_id` e telefone com quebra de linha no equipamento, que ainda forjava linha no log): `plant_id`
  `[A-Za-z0-9_.:-]{1,40}`, equipamento `[\w .,#/()+-]{1,40}` com um número (medido nos pacotes de set. e out.: todos
  passam, o maior tem 13 caracteres), OS de 1 a 10⁹.
  - `GET /api/painel/falhas/vinculos` → `{ok, vinculos: [{tipo, fonte, plant_id, equipamento, dia_inicio, os,
    decidida_em}], desligados: [...], lido_em, erro?}` (`vinculos` = só os `vincular`; `desligados`, desde 14/12/2026 =
    a chave cuja ÚLTIMA decisão é `desvincular`, para a Sala não mostrar de novo a OS que a pessoa tirou); banco fora =
    a última leitura boa + `erro`; nenhuma = `ok: false`.
  - `POST` `{tipo, fonte, plant_id, equipamento, dia_inicio, os, decisao: vincular|desvincular}` → confere tudo (400 com
    o motivo), acrescenta (relê, grava, confere; e a trava contra apagar o histórico, em "Fontes do tempo real") →
    `{ok, vinculos, desligados}`; não gravou → 500 com o motivo. Em lote (14/12/2026): `{itens: [os mesmos campos], origem}`
    até `FALHAS_VINC_LOTE_MAX` (200), tudo conferido antes, uma gravação só. **Fonte = as do pacote da aba** (`pv, pvsb, pg, sunop, axis, owen,
    solaredge, greenyellow, salenergia, apolo`, o `FONTE_ROT` do workbook), não as da `cobertura.FONTES`, onde a 2C é `2capi`:
    a 2C dos trackers (owen) e a String Box (pvsb) seriam recusadas. Em `GRAVACOES_GESTOR`: o gestor leva 403.
- **Tirar da conta em lote**: o `POST /api/painel/falhas/desconsiderar` aceita `chaves: [...]` (até 60, cada uma
  conferida como a `chave`, numa gravação só, tudo ou nada) e `resumos: {chave: resumo}` (sem ele, o `resumo` vale para
  todas). A caixa da ocorrência tira as chaves de todos os episódios dela (a Inhapi 3.3 são 4; uma linha de outubro
  chegou a 33). `chave` sozinha segue valendo (trackers).
- **Exportar Excel** — `POST /api/painel/falhas/exportar`, corpo `{nome, abas: [{nome, colunas: [{titulo, tipo:
  texto|inteiro|numero|data|datahora}], linhas: [[...]]}]}`: a TELA manda as linhas que mostra e o servidor só formata
  (não refaz o filtro nem abre o pacote no web). Número e data viram célula de número e de data de verdade (`#,##0.0`,
  `0`, `dd/mm/yyyy`, `dd/mm/yyyy hh:mm`); a datahora só com o dia (o tracker que voltou em hora não registrada) vira data,
  sem 00:00 inventado; texto que começa com "=" fica texto, inclusive no título da coluna (revisão de 20/10: o título
  "=HYPERLINK(...)" saía como fórmula), e caractere de controle (\x01, \x0b) dá 400 com o motivo, não 500. Até 600 mil
  células somando as abas (o mês de trackers do PC tem ~190 mil e leva ~9 s; 30 mil × 40 levavam ~62 s com uma thread
  do waitress presa, pelo escritor XML do openpyxl sem lxml). Cabeçalho navy das exportações, painel congelado, autofiltro e
  largura; write-only (30 mil linhas não montam célula a célula na memória do web). Limites, 400 com o motivo: até 4
  abas, nome de aba de 1 a 31 caracteres sem `[ ] : * ? / \` (e sem repetir), até 40 colunas, até 30.000 linhas somando
  as abas, texto até 500 caracteres; corpo acima de 16 MB, ou sem tamanho declarado, 413 (o Flask desta plataforma não tem
  `MAX_CONTENT_LENGTH`). Nome do arquivo sem acento + `.xlsx`. Consulta, não gravação: em `POSTS_DE_CONSULTA_GESTOR`
  (o gestor também baixa). Prova (20/10): amostra com as linhas reais de outubro (Inhapi 3.3, Guaratinguetá V 1.3,
  Guatambu 1.2, Mandaguaçu 4.4; Sete Lagoas e Altair nos trackers) aberta no Excel pelo COM, só leitura: as três abas, a
  data como data ("01/10/2026 06:30", série 46296,27), o número como número ("8.024,8", a soma da coluna igual à do JSON),
  a volta sem hora como data ("17/10/2026").
- **O gestor** (porta única): a busca e a leitura dos vínculos passam pelo prefixo `/api/painel/falhas` do
  `_GET_GESTOR` (um clique dele chama o Fracttal, como já chama na `/api/fracttal/os`); o POST dos vínculos é gravação.
  A ponte (`X-Nexus-Leitura`) segue sem a aba.
- Testes: `tests/test_falhas_vincular_os.py` (a busca com o `_frac_get` dublado e o `_frac_ativo`/`_frac_wos_raw` de
  verdade por cima, o índice de ativos proibido; o código de dois clientes; o 502, a reserva e o 503; trackers com e sem
  code; os vínculos com o banco de mentira; o gestor), `tests/test_falhas_exportar.py`, `tests/test_falhas_dias_e_plant_id.py`
  (os dias somam a linha, o dia sem comunicação do tracker, o `plant_id` por cadastro, o workbook igual),
  `tests/test_decisoes_trava_historico.py` e os de lote em `tests/test_falhas_desconsiderar.py`. O `conftest.py` aponta o
  `_FV_DECISOES` para um endereço que recusa na hora e o log para o `tmp_path` (`_vinculos_das_falhas_sem_banco_por_padrao`).

## Relatório Semanal Thopen (`/relatorio/semanal`, 29/09/2026)

Relatório para o CLIENTE Thopen, toda segunda até as 12h (Ana Patrícia e Levi, reunião de 28/09; spec em
`docs/superpowers/specs/2026-09-29-relatorio-semanal-thopen-design.md`). As contas moram em `relatorio_semanal.py`
(puro, sem rede: `tests/test_relatorio_semanal*.py`); o `app.py` só junta os leitores (`_RelSemLeitores`: BD_Thopen,
índice de disponibilidade, OS do worker, aba de falhas, rondas). Os campos do analista (leitura, responsável, causa,
ação, previsão) gravam em `relatorio_semanal.json`; "Emitir PDF" registra a versão (R00, R01…) com o que foi ao cliente.

**Considerações do Levi em 05/10/2026** (`tests/test_relatorio_semanal_verificacao.py`):
- **Usina sem IPOA medido entra no PR, com asterisco, em tudo** (resumo, bloco 05, curva de evolução): no dia com
  geração e IPOA vazio ou zero, o PR usa a irradiação de referência do cliente (meta de IPOA do mês ÷ dias do mês)
  **corrigida pelo sol do dia** (`fator_sol`: a MEDIANA de IPOA medida ÷ referência das usinas que mediram — mediana
  porque uma ETM ruim puxaria o dia de todos). IPOA medido abaixo de 0,3 kWh/m² segue fora, como no Histórico PR.
  28/09–04/10: 18 usinas; PR do portfólio 78,1% só medido → 72,9% com a referência pura (semana a 81% da referência)
  → **75,5% com a correção** (decisão do Levi).
- **Bloco 06 "Pontos em verificação pela Grid"** no fim, em texto para o cliente (sem nome de planilha): geração ×
  disponibilidade incoerente, ETM medindo alto ou baixo e as usinas pela referência (numa linha só). O dia que a coleta
  ainda não gravou para a maioria das usinas fica fora (`COLETA_MIN_FRAC`): a coleta das 22:30 grava o dia ANTERIOR, e na
  segunda de manhã o domingo não está no BD_Thopen — em 28/09–04/10 eram 51 dos 65 avisos.
- **Card de geração, 2ª linha**: "Atingimento de geração pela meta do IPOA" = geração dos dias com IPOA medido ÷ (meta
  de geração desses dias × IPOA real ÷ IPOA de referência).
- **Causa principal pega a ETM**: em 30 dias, geração ≥ 100% da meta e IPOA medida 10 pontos ou mais acima da geração →
  "Irradiância acima do esperado (sensor)". A Vertentes gerou 107% da meta com a IPOA a 132% e o bloco 05 dizia
  "Trackers parados". PR acima de 130% em 3+ dias dos últimos 30 = ETM medindo baixo, só no bloco 06.
- **Campos editáveis** com `contenteditable="true"` (não "plaintext-only", que navegador antigo não conhece) e colar
  como texto puro. A edição é na página, antes de emitir: o PDF não é editável.

## Relatório Potência Ativa dos Inversores (`/relatorio/potencia-ativa`, 13/10/2026)

Levi: "Teria como ter um novo relatório de performance pegando a potência ativa de cada inversor e sobrepondo por dia.
Cada inversor terá uma cor diferente. Se chamará relatório Potência Ativa dos Inversores!". Fonte e usina (as da tabela
do Tempo real, lidas da memória: nada é montado), período de 1 a 7 dias → um gráfico por dia, uma linha por inversor
(kW, média de 5 min; mais de 15 min sem leitura quebra a linha), legenda com o nome do cadastro, tabela por dia,
Imprimir/PDF (A4 deitado, sempre claro). Contas em `potencia_ativa.py` (puro); leitores e rotas no bloco "RELATÓRIO
POTÊNCIA ATIVA" do `app.py` (`/api/relatorio/potencia-ativa?fonte&usina&ini&fim` e `/usinas`); tela
`templates/potencia_ativa.html`, que pede UM dia por vez.
- **De onde vem a potência** (nenhuma leitura nova a fonte paga; cada leitor é a leitura que outra tela já fazia):
  API PV (Thopen API PV, 2C, SEMP, Alves Lima) = o `Pac` das MESMAS leituras da Curva das strings (`_spv_day_records`:
  hoje o day_inverter; dia passado o `_spv_day_records_hist`, 1 consulta da cota histórica por usina e dia, 20 na Tupi
  Paulista), nome do inversor pelo caminho do drill; Banco da Thopen = o `active_power` do `raw_inverter`, a consulta da
  correlação do drill (`_pg_series_inversores`) para qualquer dia, com 45 s de teto; GreenYellow = o `pot` que a telemetria
  MQTT já traz na curva da aba Curva (`_sg_curvas`, 45 dias); RenoGrid = **potência CC**, a soma das strings de cada
  inversor de 15 em 15 min, pela curva das strings do drill (`_se_strings_curva`; site e dispositivos guardados 30 min em
  `_PA_SE_ESTRUTURA`). A SolarEdge não entrega a potência ativa (CA) do inversor: a fonte tem `grandeza` "Potência CC", o
  rótulo diz "(potência CC)" e a página escreve a grandeza no cabeçalho (Levi, 13/10/2026: "Quero sim"). Lote de strings
  que falhou e resposta sem nenhuma string (a SolarEdge sob limite responde 200 vazio) são falha, não "sem dado".
  **Sem histórico, e a tela diz o porquê**: Sal Energia (Modbus: histórico só por string). **Athon e Axis saíram** (Levi,
  13/10/2026: "Não, por hora pode tirar Axis e Athon"): o histórico de `P` seria pedido novo à SunOp, fonte paga de cota
  estourada, ~1 por usina e dia; voltam se ele pedir.
- **Teto de 7 dias** (`MAX_DIAS`): a cota histórica da API PV é da conta (800/dia, 200/h, dividida com a combiner e a
  coleta da noite), o scadaGridco atende um pedido por vez (um por inversor e dia) e 7 gráficos são uma semana. O relatório
  não gasta a cota abaixo de 450 no dia ou 40 na hora (`PA_COTA_RESERVA_*`, a régua do backfill das falhas); o dia que o
  drill já baixou cru (`_spv_hist_recs`) não gasta nada; id de usina que a plataforma não conhece é 400 antes da API PV.
- **Cache no web** (`_PA_CACHE`, 40 dias): dia que já acabou e veio com leitura fica até reiniciar; dia sem leitura na
  fonte, 6 h; hoje, 5 min; **falha não fica guardada** e aparece como "a fonte não respondeu (motivo) — não é usina
  parada", com "Tentar de novo"; "sem dado" é a fonte respondendo vazio. Inversor que a fonte listou sem potência, ou que
  faltou num dia, é dito embaixo do gráfico, nunca uma linha em zero.
- **Cores** (skill dataviz): as 8 da paleta categórica em ordem fixa, degraus próprios no claro e no navy, validadas pelo
  validador da skill contra `#ffffff` e `#161d30` (no claro, aqua, amarelo e magenta abaixo de 3:1: o alívio é a tabela
  do dia). Mais de 8 inversores = cor × traço (6 traços, até 48 por gráfico; passou, o dia vira dois gráficos), nunca uma
  9ª cor; a cor segue o inversor pela ordem natural da união dos dias. Sem rótulo na ponta da linha: as curvas convergem
  no amanhecer e no pôr do sol; a legenda (passar o mouse destaca, clicar esconde) e a dica com todos os inversores fazem
  esse papel. A régua de ordem natural é a mesma no Python e no JS (há teste).
- **Nexus**: a página já sai pronta para a moldura (`data-casca` na marca, na navegação e no botão de tema; no modo Nexus
  segue o tema do Nexus pelo `window.gcModoNexus`, como o Painel NOC). No mapa desde 13/10/2026 como
  `relatorios|potencia-ativa|/relatorio/potencia-ativa||`: no Nexus abre por Relatórios → Central de emissão, com os
  outros relatórios, filtrada pelo setor. As APIs já estão no `_GET_GESTOR`
  (`/api/relatorio`); para o gestor a API PV fica de fora e só o dia que um analista já leu aparece.
- Prova: `tests/test_relatorio_potencia_ativa.py` (a rota com 2 inversores × 2 dias, o teto, sem dado × falhou, a cota,
  o gestor, os três leitores com a fonte dublada, a lista de usinas e o JS da página no node). A tela foi conferida num
  Chrome sem janela abrindo o template como arquivo, com o `fetch` dublado e a rede cortada (proxy morto): escuro, claro,
  390 px dentro de iframe (o Chrome sem janela não desce de ~500 px de largura) e o PDF.

### No Tempo real: ··· → Potência + POA e GHI (27/10/2026)

Levi: "Em relatórios > performance temos a Potência Ativa dos Inversores. Quero que vá para os três pontos no tempo real
e seja Potência Ativa dos Inversores + POA e GHI / E POTÊNCIA ATIVA DA USINA + POA E GHI!". São duas abas do Monitoramento
embutido (`potinv` e `potusina`), abertas pelo ··· da Entrada (`/tempo-real/<fonte>?view=potinv`): uma usina (a lista da
aba Strings, em ordem alfabética) e um dia (hoje por padrão) por vez.
- **Só onde há histórico**: o ··· mostra as duas só nas fontes do relatório (`POT_FONTES` da Entrada; Athon, Axis e Sal
  Energia não têm, e um teste amarra a lista ao `potencia_ativa.FONTES`). Na 2C só entram as usinas da API PV (id
  numérico, fonte `2capi`); as da Owen não têm potência por inversor. RenoGrid é "Potência CC"; RenoGrid e GreenYellow
  não expõem a estação por usina, então o rótulo delas não promete o POA/GHI. O "Perdas" saiu do ··· no mesmo dia (Levi:
  "Pode tirar perdas"): a aba acabou no 03fa176 e o item não abria nada.
- **De onde vem**: a potência é a rota do relatório (`/api/relatorio/potencia-ativa`, ini = fim = o dia: o mesmo cache,
  a mesma reserva da cota histórica da API PV); o POA/GHI é a rota do gráfico do ETM (`_etmChartUrl`). A API PV só
  entrega a curva da estação do dia de HOJE (`day_meteo`): dia passado mostra a potência e diz que não há POA/GHI. Nada é
  lido antes de escolher a usina; hoje fica 5 min na tela (o "Atualizar" relê na hora), dia passado lido não é relido,
  falha nunca fica guardada.
- **Um gráfico, dois eixos** (Levi, 27/10/2026, no print da Araputanga: "quero que o IPOA e GHI fique junto do gráfico
  da geração/potência ativa"; antes eram dois gráficos empilhados): kW à esquerda, W/m² à direita (`_potSvg(..., dir)`).
  `_potTicksPar` dá à direita o MESMO número de intervalos e o zero na mesma linha, com o passo 1-2-2,5-5 × 10ⁿ que cobre
  o maior POA/GHI: cada linha de grade é marca dos dois eixos. O POA/GHI é desenhado por baixo da potência; a legenda diz
  "POA (W/m²)". Sem a potência, o POA/GHI ocupa o gráfico sozinho. O balão segue com a potência do passo de 5 min e o
  POA/GHI mais perto dele. Inversores com a paleta do relatório (8 cores × traço); POA e GHI em tinta neutra.
- **A usina = a soma dos inversores, só nos passos em que todos os que leram no dia leram**: no passo em que um ficou sem
  leitura a linha falha (somar só os que leram desenharia uma queda que não houve), e a tela conta esses passos.
  Inversor sem leitura o dia inteiro fica fora da soma e é dito; inversor que não veio da fonte também, com o aviso de
  que a usina gerou mais que a linha.
- **Pelo Nexus**: a rota da potência entrou na lista da ponte (`leitura_nexus._GET`; o gestor já a tinha em
  `/api/relatorio`). Pedido do Nexus não abre a API PV: o dia vem "falhou" com o motivo do perfil (só o que um analista já
  leu aparece) e o `/api/etm/chart` segue negado, então pelo Nexus a API PV fica sem POA/GHI; o banco mostra os dois.
- **Banco da Thopen lento (27/10/2026)**: na produção a consulta da potência estourou o teto de 45 s para a Aparecida do
  Taboado 1 (hoje e 26/10); daqui do PC a mesma consulta levou 119 s para 14 linhas, com o plano no índice
  (power_plant_id, timestamp) de cada chunk. A aba (e o relatório) diz "o banco da Thopen não respondeu"; o POA/GHI do
  banco veio.
- Prova: `tests/test_tempo_real_potencia.py` (a lista do ··· × relatório, nada lido sem usina, as rotas por fonte, a
  Owen fora, cache e falha, a soma que só fecha com todos, as mensagens e o nome escapado, rodando o bloco da tela no
  node). Tela conferida numa bancada (Entrada e Monitoramento do worktree; linhas e POA/GHI reais do banco pela produção,
  potência sintética porque o banco estourava) em 1280 px: mira alinhada nos dois gráficos, balão, modo usina e as falhas.
