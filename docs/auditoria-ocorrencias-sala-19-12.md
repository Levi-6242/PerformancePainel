# Ocorrências da Sala: relatório final da auditoria (19/12/2026)

Para: o chat que implementa até segunda 21/12 e o Levi (decisões na seção 7).
Código auditado: worktree só leitura `C:\GridcoAuto\wt\plat-ocorr-auditoria`, origin/main **e0f5a75** (o mesmo da produção).
Dados: pacotes de produção de 18/12 11:12 e 11:52, de 19/12 10:14 e 10:59, novembro, Entrada, desvios de 18/12, cru do banco da Thopen (só leitura).

Abreviação usada abaixo: `OCORR` = `C:\GridcoAuto\auditoria-ocorrencias-19-12`.
Os scripts de prova estão nas subpastas de `OCORR` (trackers-verif, strings-verif, telas-verif, cetico-verif, auditoria-verif, trk-prova-verif, estabilidade-verif, incidentes-verif, testes-verif, lacuna-L1 a lacuna-L6, critico, revisao, redteam-aplica). **Cópia durável desde 19/12 13:32 (a pasta original no scratchpad pode sumir).**

Só entram aqui achados confirmados por um verificador ou provados no cru. O que ficou incerto está na seção 8.

Revisado em 19/12 com as 12 correções do red team, cada uma conferida no código ou nos dados (scripts em `OCORR\redteam-aplica`); o que não foi aplicado, ou foi aplicado de outro jeito, está na seção 9.

---

## 1. Veredito

- **Confiável hoje:** a montagem do pacote. As linhas por dia somam os episódios (1.897 linhas, 0 diferença). Nada some entre o pacote e a tela (2.421 episódios = 1.901 no feed + 520 fora com motivo; 8.017 trackers = 8.017). O geral é igual à soma dos recortes (2.368 = 2.368). A volta de string com hora LIDA confere na curva (±10 min). A régua de trackers do registro se reproduz no banco (306 de 306 usina-dias). Novembro fechado não muda entre downloads. Os incidentes de 17/12 (banco fora 10:58-11:07, deploys) não geraram pico de ocorrência, e as 17 plantas da CGC fora da API PV não geraram string falsa.
- **Não confiável: o estado da string.** A Sala decide "em aberto" pelo dia (d1 >= último dia fechado), não pelo fim: em 19/12, 284 episódios que voltaram aparecem "em aberto", e em 18/12 148 sem notícia apareciam "encerrada". 813 das 1.752 voltas (46%; 34% de todos os 2.421 episódios) têm a hora inventada (o nascer do sol) mostrada em negrito.
- **Não confiável: parado x severo.** 720 tracker-dias estão ao mesmo tempo em "parados" e "em desvio" nos Cards. 2.466 das 8.017 paradas (31%) foram partidas por um "voltou e parou de novo" sem prova; no banco, o tracker não se mexeu em ~90% dos casos verificáveis. 25% dos severos discordam da régua do gráfico, e no banco só 400 de 1.466 severos estão em dado de comunicação válido.
- **Não confiável: os números da visão geral.** O "Parados agora" (901 em 18/12) inclui até 267 trackers sem comunicação. O sino de 16 a 18/12 deu 960 avisos "parou" de equipamento, dos quais só 151 (16%) eram parada nova avisada em até 3 h; 13 dos 29 "voltou" eram falsos. O "Parou em" e a data da OS batem com as Ocorrências em 36 de 302 paradas (12%).
- **Não confiável: o número da semana.** 82% da perda de tracker é estimada, e só a parte do fator 25% (35% do total) leva "≈" na tela; os outros 47% (kWp típico, sem geração, frota sem referência) não têm marca. Na de string, 56% é estimada e nenhuma leva "≈" (o "≈" da tela só existe para tracker: `sala_controle.html:845`, `:1133`, `:1325`). O passado muda sem dado novo: de 18/12 11:12 para 19/12 10:14 (mesmo commit), 429 tracker-dias de 01 a 15/12 (em 186 linhas) mudaram de perda, 42.470 → 39.340 kWh, e 22 string-dias (inversor-dia) também, mais 3 que só aparecem no de 19/12 (`OCORR\redteam-aplica\a12_passado_por_dia.py`). O relatório semanal quebra (TypeError) com linha real de tracker.
- **Para segunda:** o que mora na tela, no sino e no falhas_job dá para corrigir e provar sobre pacotes congelados. O que exige prova nova no cru (volta comprovada, flh_com, aComm) vale para frente; no banco da Thopen dá para refazer dezembro, nas outras fontes dezembro sai com marca.

---

## 2. Regras finais

Princípio comum: **uma decisão por ocorrência, tomada uma vez no worker (falhas_job) e publicada no pacote.** Lista, Cards, aba da usina, sino, "Parou em", data da OS, App de Campo e relatório só LEEM. Hoje há seis decisões diferentes de parado (v2 do tempo real, eventos TRK_EV, encadeamento do falhas_job, kbModelo, `_trk_parado_desde_hist`, livro do tracker_watch).

### 2a. Tracker: PARADO x ATRASO SEVERO

**Unidade:** tracker-dia `(fonte, plant_id, tracker, dia)`. Nunca nome sozinho: há 239 nomes de tracker repetidos entre plant_ids (Barretos 55, Brodowski 45). A ocorrência (o que a Lista mostra) é o episódio, com início e fim em hh:mm ou em intervalo.

**Passo 0: validade da leitura (antes de classificar).**
- Banco da Thopen (pg):
  - leitura com `flh_com = 0` é lacuna, não posição. Prova: em 17/12 na Guaratinguetá V, 87,2% dessas leituras repetem posat e posal da anterior (contra 1,2% com flh_com=1), e na primeira leitura válida depois de cada lacuna o tracker está a 0,2° da frota (mediana);
  - leitura `posat = posal = 0` com `flh_com = 0` se descarta sempre;
  - usina-dia com mediana, por tracker, de valores distintos de posat **sem arredondar**, só com as leituras válidas, entre 06 e 18 h, abaixo de 20 = **telemetria sem resolução**: nenhum tracker dela entra em parado nem severo. Três cuidados:
    - **contar sem arredondar.** A 0,1° a regra pegava frota parada com o posat vivo, que é usina parada ou comando fixo (A8, 2d), não telemetria. Valores a 0,1° / sem arredondar: Ibaté 2 em 16/12 2 / 138 e em 18/12 6 / 77 (alvo com 1-2 valores); Aparecida do Taboado 1 em 09/12 6 / 26 e em 10/12 5 / 24. Do outro lado: Aparecida 3 2-17 / igual; Salto Pirapora 3 1-3 / igual.
    - **só julgar o tracker que tem 50% ou mais das leituras válidas.** Com menos, ele vai às classes 2 e 4. Caso: Aparecida do Taboado 1 em 17/12 tem 146 de 151 leituras com flh_com=0 e posat = alvo = 0,0; em 18/12, 56 de 56. Com 5 leituras válidas, a contagem cairia em telemetria.
    - **frota parada no próprio alvo fixo vai à classe 5 (comando fixo), não à 3.** Critério: 90% ou mais dos trackers com |posat − alvo| ≤ 1°, e o alvo da frota fixo e diferente de 0 (|alvo| ≥ 5°). Caso: Caxambu de 12 a 14/12 tem 1 valor exato de posat e de alvo no dia. A frota está em 15,8° com o alvo em 15,0°, e 97% dos trackers estão a 2° ou menos. A usina gerava 9,4-11,4 MWh, com 6 de 6 inversores (`OCORR\lacuna-L5\pg_todas.json`). Se o 15° era real ou dado congelado está na seção 8. Alvo e posat fixos em 0,0 não bastam: Aparecida 3 e Salto Pirapora 3 têm dias assim e ficam na classe 3.
    - Resultado no pacote de 19/12: ficam em telemetria só Aparecida 3 (01-16/12) e Salto Pirapora 3 (01-18/12). São 34 usina-dias e 858 tracker-dias parados. Pela regra a 0,1° eram 1.127, porque somavam Ibaté 2 (98), Caxambu (93) e Aparecida do Taboado 1 (78).
    - **O corte não é folgado.** Dos 319 usina-dias pg de 01-18/12, contados sem arredondar: 269 têm 80 valores ou mais, 9 entre 40 e 79, 2 entre 20 e 39 (Aparecida do Taboado 1 em 09-10/12, com 26 e 24 e o posat vivo), 2 entre 10 e 19 (Aparecida 3 em 01/12 e 09/12, com 17 e 13) e 37 abaixo de 10. Entre o maior degrau (17) e o menor vivo (24) a folga é pequena. Os casos negativos do G16 travam o corte. Prova: `OCORR\redteam-aplica\a04_parados_degrau.py`, `a05_dispersao.py`, `a13_regra_comando.py` e `OCORR\revisao\r01_degrau_dia.py`.
- API PV, 2C, SunOp, scadaGridco: hoje não há bandeira guardada. Dezembro sai com a marca "sem prova no cru". Para frente, gravar o `aComm` da API PV (seção 4, passo 13).

**Classe exclusiva do tracker-dia, nesta ordem (a primeira que vale encerra):**
1. **USINA PARADA**: todos os inversores lidos com P ≤ 1% do nominal por 2 h ou mais de sol. Vira UMA ocorrência da usina; os trackers dela não geram ocorrência própria naquele trecho. A decisão sai da potência dos inversores, nunca da geração do dia nem da OS.
2. **SEM LEITURA DA USINA**: usina sem leitura de tracker no dia, ou com a última leitura há mais de 45 min (TRK_STALE_MIN) no "agora". O episódio que vinha fica "sem notícia desde DD", fora do "parado agora". Medir pela leitura real, **nunca** pela falta de classificação do registro: hoje a marca "sem dado da usina desde" nasce porque o `ult_trk` é global entre fontes (falhas_job.py:1371-1372 e 1767-1779) e às 11:12 de 18/12 marcou falsamente Salto Pirapora 3 (20), Ipixuna 1 (15) e Araçoiaba 1/2 (10), que estavam lendo.
3. **TELEMETRIA SEM RESOLUÇÃO** (pg, passo 0): uma linha da usina, fora dos KPIs.
4. **SEM COMUNICAÇÃO**: tracker mudo; ou 98% ou mais das leituras em ±0,1°; ou (pg) 80% ou mais das leituras de 06-18 h com flh_com=0; ou posat e posal idênticos o dia todo com a frota viva. Contador próprio, sem perda, fora do parado. O corte fica em 80%. Não há degrau natural entre 70% e 80%: são 237 tracker-dias pg de 01-18/12 com 80% ou mais, 262 com 75% ou mais e 291 com 70% ou mais (`OCORR\redteam-aplica\a06_flh_dist.py`). Os três números incluem os 78 da Aparecida do Taboado 1 em 17-18/12; sem eles, são 159, 184 e 213, perto dos 163 da A8. Baixar o corte seria ajustá-lo a um caso. Abaixo do corte, a leitura com flh_com=0 é lacuna e o tracker é julgado só pelas leituras válidas (G5).
5. **INTERVENÇÃO/COMANDO** (se o Levi aprovar, decisão 7.6): `manu_on` ou `bot_emerg` em mais da metade do dia, ou alvo do próprio tracker fixo 30 min ou mais com o sol andando (ex.: alvo 15,0°). Inclui a frota parada no próprio alvo fixo que o passo 0 separa (Caxambu 12-14/12). Classe à parte, com perda, fora do KPI de defeito.
6. **PARADO**: comunicando, vale qualquer um:
   - congelou (faixa de 2°) e não retomou até 18:00 (até agora, no dia de hoje) por 90 min ou mais fora do batente (a regra `congelou_nao_retomou` da v2);
   - amplitude robusta p02-p98 abaixo de 10° no dia; glitch;
   - congelou 4 h ou mais até o fim do dia, mesmo no batente;
   - é continuação de um episódio de parado do dia anterior sem volta provada. **O dia em que ele volta conta como PARADO**, com as horas até a volta (decisão 7.2; evidência: em 648 das 1.818 paradas fechadas por "saiu:", o "desvio" do dia da volta começa até 09:00, mediana 08:10: é a manhã da mesma parada).
   - Prova física preferida (pg, onde há alvo): posat varia 1° ou menos por 2 h ou mais enquanto o ALVO DO PRÓPRIO TRACKER anda 15° ou mais. A frota passar pelo ângulo travado não é volta (Santo Inácio XII Tracker 04 em 19/12: posat -44,7° com o alvo de -15 a -65; hoje vira "saiu: severo").
7. **ATRASO SEVERO**: não é nenhum dos anteriores, e congelou 30 min seguidos ou mais na janela solar com pico de desvio igual ou acima do piso (proposta: 13°, 15° no batente; decisão 7.4) contra a referência (alvo próprio quando existe e está a 3° ou menos do alvo da frota; senão, mediana da frota). Inclui o congelamento que chegou ao fim do dia sem volta com menos de 90 min. O desvio é medido SEM a célula do retorno (hoje `_dev_pico`, app.py:16101, inclui a célula de retorno e infla: Santa Bárbara I T48 em 02/12 sai 8,8° com máximo real de 6,5°). Nunca sobre trecho com flh_com=0. O mesmo piso vale na v2 (gráfico e tempo real) e no worker, senão tela e relatório voltam a divergir.
8. **Médio, leve, sem referência**: fora dos dois KPIs. "Sem referência" (frota parada junto, sem ângulo de comparação) é classe própria visível, igual nas duas pontas.

**Exclusividade:** um tracker-dia tem UMA classe. Severo de manhã e parado à tarde no mesmo dia = PARADO, e o trecho severo vira sub-evento no card do parado ("antes de parar, congelou 08:00-11:50, 52°"). P(d) ∩ S(d) = ∅.

**Volta provada (vale para fechar qualquer parado):** só com leituras válidas, o posat sai 3° ou mais do patamar e fica a 5° ou menos do próprio alvo (ou da frota) por 30 min ou mais. Se faltam menos de 30 min para as 18:00, basta estar perto até o fim. **Sem prova é a MESMA parada**, com a marca "volta não comprovada":
- "parada nova depois das 09:00" (a regra de falhas_job.py:1745-1751) deixa de fechar;
- pulo de ângulo (nova parada até 20 min depois do fim) é a mesma, no mesmo dia e na virada do dia;
- nova parada que nasce até 10 min depois do fim de um buraco de leitura de 60 min ou mais é a mesma (Santa Bárbara I, 18/12, buraco 08:35-11:45);
- dia sem leitura ou sem classificação atravessa;
- frota parada sem referência de ângulo não parte o episódio;
- virada do mês não fecha.
- "saiu: <classe>" com o trecho da classe do dia começando até 09:00 e terminando antes das 17:00: a volta é o `fim_min` já gravado (hora lida). Com o trecho depois das 09:00: "andou de manhã (sem hora)". Até o fim da janela: segue parado.

**Início e fim dentro de lacuna** (buraco, flh_com=0, usina sem leitura) se dão como intervalo: "entre 16/12 18:30 e 17/12 10:00", nunca a hora da primeira leitura depois.

**Frota parada:** marca da planta-dia (50% ou mais da frota do cadastro com classe parado, sem contar mudos). Os trackers contam no KPI 1 com "dos quais N em frota parada" (decisão 7.8). Na Lista e no sino, UMA linha / UM aviso da usina. A linha junta só inícios reais daquele dia dentro da janela mediana ± 90 min; a hora da linha é a mediana; continuação, quem vem do mês anterior e quem parou fora da janela ficam na linha própria. O título tem de ser contável na linha.

**Sem comunicação:** uma ocorrência por trecho contínuo mudo (hoje é uma entrada por tracker no mês). A parada aberta que fica muda fecha com "ficou sem comunicação em DD" ou passa a "sem notícia desde DD"; nunca as duas abertas.

**KPIs (fórmulas):**
- **Parados agora** = #{(fonte, plant_id, tracker) | classe_hoje = PARADO}. Por construção exclui sem comunicação, usina sem leitura, telemetria sem resolução e usina parada.
- **Atraso severo hoje** = #{… | classe_hoje = SEVERO}.
- Por dia d: P(d), S(d) disjuntos; ao lado SC(d) (sem comunicação) e F(d) ⊂ P(d) (em frota parada).
- Período: tracker-dias ΣP(d) e ΣS(d); e trackers distintos com prioridade (quem teve 1 dia parado ou mais conta só em Parados; S = os demais com 1 dia severo ou mais).
- Conta trackers distintos, nunca entradas (hoje em 17/12 o Kanban soma 736 entradas para 708 trackers).
- Perda: soma dos intervalos de cada classe; a mesma janela nunca em duas classes.

**Onde aparecem:** visão geral (os dois KPIs lado a lado e o contador de sem comunicação), lateral por usina, aba Trackers e aba Ocorrências da usina, Cards (duas colunas), Lista (o tipo vai no nome da linha: "parado", "atraso severo", "sem comunicação", "telemetria sem resolução", "usina parada"), sino e relatório.

**Fonte:** o worker gera `trackers_dia_classe` (uma linha por tracker-dia não normal: classe, motivo, trechos, horas, ângulo travado, pico, frota s/n, OS, perda, versão da régua) e a lista de episódios. O kbModelo deixa de reclassificar (saem KB_LONGO e grau()).

### 2b. Strings: o registro auditável de cada queda

**Registro (um por queda), publicado no pacote:**

| Campo | Conteúdo |
|---|---|
| `id` | `S|fonte|plant_id|inversor|string|AAAA-MM-DD HH:MM` (hora entra no fechamento do dia; enquanto aberto, o id por dia vale como apelido) |
| `chave_fisica` | usina física + inversor do cadastro + número da string sem prefixo ("Ipv4" = "4"). É a chave do relatório e do sino |
| `fonte`, `plant_id`, `usina`, `cliente`, `inversor`, `string` | |
| `caiu_em` + `caiu_tipo` | `leitura` (viva → morta lidas), `amanheceu_morta`, `depois_de_buraco`, `desde_religamento` (já sem corrente quando o inversor voltou) |
| `caiu_evidencia` | `{antes: [hh:mm, A string, A mediana vizinhas] | null, depois: [...]}` |
| `voltou_tipo` | `leitura` (com `voltou_em` e evidência) · `entre_leituras` (`de` = última leitura morta com vizinhas acima do piso, `ate` = 1ª viva) · `sem_hora` ("voltou antes do sol de DD") · `a_confirmar` · `em_aberto` · `sem_noticia` (com `desde`) |
| `classe` | `sem_corrente` (≤ 0,1 A por 2 h ou mais) · `fraca` (< 10% das vizinhas sem zerar) · `leitura_invalida` |
| `criterio` | `{min_zerada, min_abaixo_vizinhas}` (já está no registro, falhas.py:215-218; hoje não chega ao episódio) |
| `dur_solar_min`, `dias`, `dias_sem_leitura`, `dur_relogio_h` | |
| `perda_kwh`, `perda_estimada`, `perda_base` | `{kwp, origem_kwp, yield, fonte_yield, estado_geracao}` |
| `regua`, `registrado_em` | versão da régua e do código |
| `marcas` | `trancada_em`, `desconsiderada {quem, quando, motivo}`, `os`, `recorrente`, `evento_inversor` |
| `revisoes` | `[{em, campo, antes, depois, motivo}]` |

**Detecção:**
1. "Inversor gerando" pela potência do inversor quando a fonte manda (o banco manda); senão pela soma ou mediana de TODAS as strings (zeros e negativos incluídos) acima de um piso absoluto e de X% do pico típico dos 7 dias anteriores, nunca do pico do próprio dia. Prova: Ibaté 2 em 16/12 tinha 11 de 12 inversores a 0 kW e ruído que soma ~0 (Inv 1.10: +0,07 A com 6 strings positivas e 6 negativas); a régua atual dá 79 mortas, com o piso pelo pico de 15/12 dá 0.
2. Corrente negativa: marca do canal ("leitura inválida") e célula sem leitura. Não usar |I| (cria 14 mortas novas no Inv 1.11 da Ibaté 2).
3. Canal que nunca conduziu no histórico lido = entrada vazia, mesmo com número ≤ esperadas (Linhares 1).
4. Queda simultânea (até 10 min) de 50% ou mais das strings do inversor, de 30% ou mais da planta, ou do mesmo conjunto de números em todos os inversores = UM evento do inversor/usina com as strings dentro, "a confirmar", em qualquer método (hoje só o método store tem a marca, falhas_job.py:889-892).

**Volta:**
1. Volta lida = 1ª leitura com a string a 50% ou mais da mediana das vizinhas, com 2 ou mais vizinhas acima do piso absoluto (0,5 A; na SolarEdge em W), em qualquer luz. Hoje a régua exige o inversor a 12% do pico do dia e rejeita volta real no fim da tarde (Aparecida 3 Inv 4 ST06/08: 0,76/0,77 A com vizinhas a 0,77 às 16:00 de 04/12; piso 1,13 A; o pacote diz 05/12 06:00).
2. A volta só fecha o episódio se durar 1 h ou mais, ou até o inversor parar de gerar (Goytacazes 1 ST22 voltou ~30 min em 15/12, 16:30-17:00, morreu de novo às 17:05 com as vizinhas vivas e fechou um episódio de 15 dias).
3. Fechar pela AUSÊNCIA da string no registro do dia seguinte só vale se: o registro daquele dia está completo (ts ≥ 18:00, backfill ou dia fechado) E o inversor da string está nas vivas do registro daquele dia. Resultado: `sem_hora` ou `entre_leituras`. Com o dia corrente, registro incompleto ou inversor ausente: `a_confirmar`. **É proibido gravar o nascer do sol como hora de volta.**
4. "Volta" só com luz baixa seguida de nova morte no mesmo dia não fecha.
5. Virada do mês: a continuidade do último dia olha o 1º dia registrado do mês seguinte, com o mesmo critério do `continua_morta` (saiu até 07:30, ou até 20 min depois do início da produção). O `desde` passa adiante.
6. Duas fontes da mesma usina física: dedupe por `chave_fisica` + início ao minuto (os 129 pares da Ipixuna do Pará têm o mesmo início); quando divergem, fica a de volta lida.

**Contagem:**
- "Strings paradas agora" = chaves físicas distintas com `voltou_tipo = em_aberto` e classe `sem_corrente`. `a_confirmar`, `sem_noticia` e `fraca` são contadas à parte.
- "Caíram no período" = registros com `caiu_em` no período. "Voltaram" separado por tipo: lida / sem hora / entre leituras.
- String com quedas em 5 dias ou mais do período: UMA linha "recorrente" com os dias (decisão 7.13).

### 2c. Geral x recorte x aba da usina x sino: o mesmo número para o mesmo recorte

- **Geral** = todas as usinas da Sala ("Todas as fontes", SEL.g nulo) e o sino do Nexus. **Recorte** = a seleção da lateral. **Aba da usina** = a fatia dela. O `feedTodas(dd, true)` não tem chamador desde 14f392e (17/12): ou sai o parâmetro, ou se documenta que o geral é SEL.g nulo.
- Uma definição para cada número, por EQUIPAMENTO (chave física), nunca por linha agrupada:
  - "Novas hoje" = equipamentos cuja ocorrência começou hoje e não vem de antes (qualquer episódio aberto que cruza a meia-noite, não só o que começou ontem; hoje `parados_no_fim_do_dia`, sala_controle.py:552-563, só olha a linha que começou ontem), e com origem = equipamento.
  - "Em aberto agora" = equipamentos com estado em aberto (strings) ou classe atual parado (trackers).
- Recorrente é marca e bloco, mas a ocorrência de hoje e a em aberto continuam no número (ou o número da aba passa a ser "feed + Recorrentes"; hoje, somando os Recorrentes, 0 de 123 usinas diferem).
- **Sino:** a comparação roda no worker logo depois de cada publicação; GET `/api/sala/avisos` só lê (hoje GRAVA o sala_avisos.json, app.py:35437-35452 → sala_controle.py:730). Memória do dia por chave física com estado `aberta | fechada_provisoria | fechada | retirada`; a chave que some não é apagada e não gera novo "parou". "Parou" só na 1ª vez do dia e se não vem de antes; de tracker, só com a parada confirmada (frota se mexendo, fora da janela de stow). Frota parada = 1 aviso da usina. "Voltou" só com a chave fechada em 2 publicações seguidas e, para string, viva 30 min ou mais. Aviso retirado = correção ou "não confirmado" (decisão 7.17). Cada aviso leva `inicio`, `confirmado_em` (gerado_em do pacote) e `avisado_em`; acima do tempo do desenho sai "tardio" com o motivo.
- **"Parou em", data da OS e "desde" do App:** = `desde || inicio` do episódio em aberto no pacote. Sem episódio: "—" na Sala, campo vazio e obrigatório na OS (sai o `||agora`), nada no App.
- **HOJE** recalculado a cada volta da `ligar()`.
- **Invariantes testáveis:** geral = Σ recortes; aba = fatia do geral (+ Recorrentes); pacote = feed + fora com motivo; sino(D) = feed(D) em "novas hoje"; Lista = Cards = sino na classe por tracker-dia; nenhum id repetido.

### 2d. Falha de fonte ou plataforma nunca vira ocorrência de equipamento

Cada evento ganha `origem ∈ {equipamento, fonte, usina}`. Só `equipamento` conta nas ocorrências, KPIs e sino.
- **usina**: usina parada pela potência (Ibaté 2 em 16/12); comando fixo da usina com o posat obedecendo (Ibaté 2 em 18/12: alvo 15,0° com a usina gerando 1,2-2,0 MW, perda real); stow da usina que desligou (Caxambu 09/12 09:30, inversores a 0 kW desde ~09:00).
  - **Usina parada e comando fixo que se sobrepõem são DUAS ocorrências da usina**, cada uma com início, fim e causa próprios. No trecho comum, a perda é só da usina parada: a mesma janela nunca entra em duas classes. O dia sem leitura nenhuma (nem de inversor, nem de tracker) não abre nem fecha nenhuma das duas: fica "sem notícia".
  - Caso Ibaté 2 (`OCORR\redteam-aplica\a10_ibate2.py`, `OCORR\lacuna-L5\pg_todas.json`). A frota foi ao alvo de 15,0° em 15/12 ~14:00 e ficou lá: 14,4-15,6° em 16/12 e em 18/12. Os inversores pararam em 15/12 ~11h (5.677 kWh no dia) e deram 0 kWh em 16/12. Em 17/12 não há leitura de inversor nem de tracker depois das 00:30. A usina volta a gerar em 18/12 (11.427 kWh, primeira leitura às 11:25) e em 19/12.
  - Resultado: (1) usina parada de 15/12 ~11h até o intervalo "entre 16/12 18:00 e 18/12 11:25"; (2) comando fixo desde 15/12 ~14:00, com perda própria só de 18/12 11:25 em diante, ainda em vigor às 10:14 de 19/12 (fim não observado).
- **fonte**: buraco de leitura de 60 min ou mais colado ao início ou ao fim (até 20 min); início tardio; telemetria sem resolução; flh_com=0; evento em massa; fonte ou de-para novo/provisório; 3 ou mais plantas da mesma fonte com sem dado ou massa no mesmo intervalo de 30 min; duas fontes da mesma usina.
- **Não usar a OS nem a disponibilidade por OS como juiz**: a OS 17810 da Xavantina 2 ficou aberta de 28/10 a 30/11 com a usina gerando 1,55-4,98 kWh/kWp e 149 episódios reais.
- **Dia "sem comunicação" (`dias[i][5]`)** quer dizer "sem prova de geração" (falhas_job.py:473-474), não tracker mudo: os trackers da Sarandi foram lidos de 12 a 16/12. A mesma coluna já usa "sem prova" para o dia corrente sem a geração fechada (falhas_job.py:1647-1650). Renomear os dois para rótulos que não se confundem: "dia fechado sem prova de geração" (hoje "sem comunicação") e "dia aberto" (hoje "sem prova"). NÃO zerar a perda: marcar com ≈. O `comunicou` da aba trackers_dia e o `COMUNICOU_CONTA` do 5080 (`thopen/operacao_mes.py:100`) são outro campo e ficam como estão.
- **Geração do dia: um estado por usina-dia**, publicado no pacote (`geracao_dia`):
  - `medida`: kWh > 0 de base que fechou o dia (PG válido pelos inversores);
  - `zero_medido`: PG com leitura de inversor em 80% ou mais da janela de sol e pmax = 0;
  - `sem_leitura`: PG sem leitura diurna de inversor, mesmo que o SQL dê 0,0 (Ibaté 2 17/12: leituras só 00:00-00:30);
  - `pendente`: dia posterior ao `fechado_ate` DA BASE DA USINA (o 0 pré-criado do BD_Thopen cai aqui);
  - `descartada` (com motivo); `sem_base`.
  - A validade do PG para GERAÇÃO vem dos inversores, não da estação meteorológica (hoje app.py:23096-23100 descarta 276,1 MWh medidos em 30 usina-dias por ETM < 80% ou gap > 30 min). Fallback por DIA (PG → BD_Thopen → BD_Performance), não por usina (app.py:30363).
  - `GER_ATE` por base, nunca da frota (falhas_job.py:458-459).
- **Os incidentes conhecidos, como devem sair** (teste de regressão para cada um):
  - 11/12 a 17/12 15:51, 17 plantas fora da API PV: 0 string (já certo). Os trackers lidos seguem classificados; a perda dos dias sem geração sai com ≈, não zerada.
  - 17/12 10:58-11:07, servidor sem rota ao banco: nenhum artefato (já certo).
  - 17/12 16:36 em diante, API PV instável: nenhum caso de Sarandi/Tanabi/Barretos/Fazenda Limão desse trecho vira gabarito; as mudanças de estado do 1º dia de leitura depois de troca de conta ganham `hora_incerta` e não tocam o sino.
  - Deploys (17/12 12:53, 13:51, 15:51, 18:03; 18/12 08:23): nenhum pico (já certo), mas o 1º pacote depois do boot remonta sem a geração do banco (seção 3, A16).
  - Fechamento parado de 18/12 ~02:00 a 19/12 10:42: 17 e 18/12 ficam `pendente`, nunca "sem comunicação" nem "usina parada".

### 2e. "Incerto / a conferir" no lugar de contar

Estados e marcas que ficam visíveis, em cinza, contados à parte, **fora dos KPIs principais e do total medido**:
- `a_confirmar` (volta inferida do dia corrente ou de registro incompleto);
- `sem notícia desde DD` (string ou tracker sem leitura; `sem_com_desde`; `visto_ate` anterior ao último dia classificado da planta; "sem registro desde");
- `volta não comprovada`; `hora inferida` (nunca em negrito);
- `perda estimada (≈)` com o motivo (sem geração medida, kWp típico, fator 25% sem ângulo, frota sem referência), também nos desvios (hoje falhas_job.py:1523 usa o padrão sem marca);
- `perda não calculada (sem kWp)`;
- `telemetria sem resolução`; `evento em massa, a confirmar`; `padrão diário, a conferir` (mesma hora ±20 min em 5 dias ou mais; marcar também por usina física: a Assis Chateaubriand para às 10:30 em 4 skids ao mesmo tempo);
- `sem prova no cru` (fontes sem curva guardada).
O relatório tem uma aba "Incertos" com o motivo e o `desde`.

### 2f. Dia fechado e relatório semanal que não muda

Hoje não existe dia fechado: o worker remonta dezembro INTEIRO a cada volta (app.py:32239-32280) e continuará assim até 02/01 (app.py:32175-32184).
- **Fechamento de D:** registro de strings completo (ts ≥ 18:00 do dia ou backfill feito), registro de trackers classificado, geração da própria usina presente na base dela. Fecha em D+1 por volta das 08:00 se tudo chegou (o relatório sai segunda até 12h); teto D+2 12:00, fechando com as faltas explícitas ("sem leitura", "pendente").
- **Ao fechar:** retrato imutável do dia (`falhas_dias/AAAA-MM-DD.json` + hash), com a trava, a geração, o id do inversor e a versão da régua usados. O pacote do mês monta os dias fechados a partir do retrato, sem recalcular.
- **Depois de fechado, só muda pelo livro de correções** (append-only: dia, chave, campo, antes, depois, motivo ∈ {captura tardia, geração chegou, analista, régua nova}, quando, quem). Se o worker recalcular e achar diferença sem motivo, não grava e publica o alerta "dia fechado divergiu".
- **Trava, entrada vazia e entrada inexistente** valem a partir da data da decisão; trancar depois não apaga a queda antiga (marca `trancada_em`); destravar não ressuscita.
- **Fator e descarte do tracker por dia** (hoje pelo pior desvio do episódio inteiro, falhas_job.py:1584-1592: um dia novo muda a perda dos anteriores).
- **Relatório semanal:** lê só dias fechados (a semana em curso sai "provisória"); kWh = soma das linhas por dia do período (não reparte o episódio); a emissão grava o hash dos dias e a lista de ids por equipamento; correção depois da emissão sai como R01 com o diff do livro.
- **Mês fechado vira dado** (`_p_dado`, backup, hash), nunca remontado em silêncio; a disponibilidade, que muda depois, vai à parte com o seu `atualizado_em`.
- **Até o livro existir:** o pacote leva `versao = {commit, FALHAS_REGUA_VER, REGUA_VER, gerado_em ISO -03:00}`, e a prova de cada mudança de régua sai do **modo sombra** (régua velha e nova sobre o mesmo registro, na mesma volta, com o diff por chave e motivo; precedente: `/api/trk/regua/diff`).

---

## 3. Problemas confirmados, por prioridade

Formato: onde · evidência · impacto · correção. Números do pacote de 19/12 10:14 salvo indicação.

### ALTA

**A1. O estado da string é decidido pelo dia, não pelo fim; tela, sino e servidor usam três regras**
- Onde: `sala_controle.html:1743` (`aberta: !!ult && e.d1 >= ult`), `:1713` (idade), `:1758` (novas), `voltaHtml :1072-1085` ("em aberto" vence o fim; sem fim = "encerrada"); `sala_controle.py:603` (sino: aberta = sem fim), `:455` (novas_por_usina), `:567`. O `fim_motivo` não chega à tela (grep = 0).
- Evidência:
  - 19/12, com hoje = 19/12: 284 episódios com fim aparecem "em aberto": 93 voltaram com hora lida (ex.: Nobres Inv 13, 13.1/13.4/13.5, 18/12 11:15 → 13:45; Colider 1 Inv 1.4, 11:45 → 15:15) e 191 são "voltou de madrugada" com fim em 19/12 (174 da Ipixuna do Pará).
  - 18/12: 148 episódios sem fim e com "sem registro desde 15-16/12" aparecem "encerrada", sem data (Ibaté 2 72, Ipixuna do Pará 51, Aparecida 3 13, Tanabi 7, Crateús 5).
  - Primavera 1 Inv 1.4 (12 strings), 17/12 06:50 → 09:20: o sino avisou "voltou", a Sala mostrava "em aberto há 29 h" em 18/12.
  - Sino x tela em 19/12: discordam em 47 de 88 strings de hoje (Marialva Inv 1.2/1.3/1.7, 06:00 → 09:50).
- Impacto: o "em aberto" do geral e do recorte conta string que voltou; a string sem notícia some como resolvida.
- Correção: função única de estado (regra 2b) publicada pelo falhas_job; tela e sino só leem. **Não trocar só a tela para "aberta = sem fim"**: a regra atual esconde por acaso a volta falsa de A2, e a troca isolada mostraria 191 "voltou" falsos (na foto de 18/12, 146 de 164 "voltou de madrugada" voltaram a "em aberto" no dia seguinte; 9 de 25 visíveis, entre eles Altair 5 Inv 5.6 Ipv7, Guatambu 4.5 Ipv1/Ipv5 e 4.11 Ipv4/Ipv7). A1 e A2 entram juntos.

**A2. A volta da string é decidida pela ausência dela num registro incompleto (inversor inteiro ausente = todas as strings "voltam")**
- Onde: `falhas_job.py:524-553` (registro por usina, nunca por inversor) e `:1009-1033` (encerra_str); `:662-690` (o cache da 2C congela o 1º cálculo de um dia passado, mesmo incompleto).
- Evidência: Caroá 1.2: 123 strings "voltaram de madrugada" em 18/12 porque os INVERSOR01, 04, 07, 10, 11 e 12 inteiros faltavam no registro de 18/12; em 19/12 os 12 inversores aparecem mortos 06:00-18:00. Em dias fechados, 55 de 65 episódios partidos ("voltou" em D e morta de novo ao amanhecer de D+1) têm o inversor ausente em D (52 da Ipixuna do Pará em 17/12). A IPX de 17/12 está congelada só com o Inv 2.5. MAB100 Inv 3.9 ST03/ST04: "voltou 19/12 06:44" às 10:14 e "em aberto" às 10:59.
- Impacto: "quando voltou" falso e quedas duplicadas (Guatambu 2.2 Ipv16: "voltou 14/12" + queda nova 15/12, depois fundido em um episódio de 18 dias).
- Correção: regra 2b, volta item 3; o cache da 2C só grava dia com todas as plantas do código e curva até o fim do dia.

**A3. "Voltou de madrugada" e "entre varreduras" gravam o nascer do sol como hora, e a Sala mostra em negrito**
- Onde: `falhas_job.py:1022-1033` (`nascer(prox)`); `sala_controle.html:1079` (`dm(d) <b>hh:mm</b>`); Excel `strings_trackers.html:411-412` corta a hora até da volta lida.
- Evidência: 726 "de madrugada" + 87 "entre varreduras" = 813 de 2.421 episódios (46% das 1.752 voltas; novembro: 51% dos visíveis). Aparecida 3 Inv 4 ST06/08: volta lida em 04/12 às 16:00 (a régua a rejeitou pelo piso de 12% do pico); o pacote diz 05/12 06:00.
- Goytacazes 1 Inv 1.8 ST22, 16/12:
  - morta (0,00 A) até as 15:05 com as vizinhas a 4-10 A; o inversor zera das 15:15 às 15:45;
  - às 15:55 e 16:05 lê 0,18 A, com as vizinhas ST21/ST20 a 0,16/0,14 A (mediana 0,28 A, 3 acima de 0,5 A);
  - das 16:35 às 17:35 lê 0,01-0,06 A, com a mediana das vizinhas a 0,03-0,08 A;
  - em 17/12, às 05:20, lê 0,30 A com a mediana a 0,29 A.
  - O pacote diz 17/12 06:00: 40 min depois da primeira leitura viva de 17/12 e 14 h depois da de 16/12. Prova: `OCORR\redteam-aplica\a11_goyta_piso.py`.
- Correção: `voltou_tipo` (regra 2b); nunca o nascer como hora; volta lida pelas vizinhas em qualquer luz com piso absoluto; Excel com data e hora e coluna "tipo da volta".

**A4. O mesmo tracker em "Parado" e "Desvio/Atraso" no mesmo dia; Lista, Cards, sino e trackers_dia dão números diferentes**
- Onde: `sala_controle.html kbModelo 1464-1545` (par/vinham e des sem precedência; KB_LONGO 240; grau() sem piso, :1481-1482); `ocorrenciasDe 835-868` (toda linha = "tracker parado", :1130); `falhas_job.py desvios_do_dia 1489-1539`.
- Evidência (pacote e `desvios.json` de 18/12 11:12, com hoje = 18/12; o Kanban lê o `desvios.json`, que só temos dessa foto): 720 tracker-dias de dezembro (até 18/12) nas duas colunas do Kanban (622 parado + desvio, 98 "vinham" + desvio), 0 com horário sobreposto. Sarandi (18750089) TRK29 01/12: severo 08:00-11:50 e parado 13:20-18:00. Barretos (297415) TRK62 01/12: severo 08:10-11:40 e parado 12:50-17:58. Em 17/12: Lista 506 paradas de 433 trackers; trackers_dia 688; Kanban 441 + 295 "vinham" (736 entradas para 708 trackers) e 743 em desvio (570 severos). Tupi Paulista Tracker 3.40 em 18/12: 4 linhas na Lista, 2 cards, 1 chave no sino. 1.272 paradas que retomaram no mesmo dia são "parado" na Lista e "desvio" nos Cards.
- Correção: tabela única `trackers_dia_classe` (regra 2a); todos leem.

**A5. "Voltou em DD e parou de novo" sem prova parte uma parada em várias**
- Onde: `falhas_job.py:1745-1751` ("parada nova depois das 09:00: ele se mexeu de manhã"); `app.py:16054` (o recuo do patamar para no 1º buraco ou ponto isolado); `app.py:25821-25852` (o pg guarda a leitura 0/0 com flh_com=0).
- Evidência: 2.466 de 8.017 linhas (31%). No banco (pg), das 63 verificáveis fora das usinas em degrau: 22 com o ângulo parado e o alvo andando (parada mecânica), 36 com ângulo e alvo parados juntos, 2 que mexeram pouco (3 a 10°: Ibaté 2 e Santa Bárbara I) e 3 com movimento real (`OCORR\lacuna-L1\d1_reparou_pg_saida.json`). Santo Inácio XII Tracker 21: parado desde 05/11 em -10,7° com o alvo andando de -66 a +66 e `manu_on` o mês todo; leituras 0/0 isoladas com flh_com=0 em 06/12 15:46, 10/12 10:37 e 17/12 17:19 o partem em episódios; a Sala diz "aberto desde 17/12 17:20". Santa Bárbara I 18/12: buraco 08:35-11:45 nos 52 trackers; T02, T33, T51, T52 (sem mexer o dia todo) viram "voltou e parou de novo às 11:40" + 4 avisos do sino.
- Efeitos: as horas da manhã somem da perda (~15.900 tracker-horas em dezembro); o tracker some do trackers_dia (Salto Pirapora 3 18/12: 9 → 1; Ipixuna 1 14/12: 15 → 12); os Recorrentes inflam (111 de 248 só passam de 5 dias pela continuação); o sino reavisa (604 segundas linhas seriam avisadas como "parou").
- Correção: regra 2a, volta provada; descartar 0/0 com flh_com=0.

**A6. Na transição parado → severo, a manhã da mesma parada vira severo novo e o parado fecha sem hora**
- Onde: `falhas_job.py:1699-1706` (dia de classe severo: abre desvios e fecha o parado com `fim_txt=dia`, "saiu: severo").
- Evidência: 1.818 "saiu:" no pacote de 18/12 (1.497 severo); em 648 o desvio do dia da volta começa até 09:00 (mediana 08:10). 4.679 de 6.757 paradas fechadas não têm hora; em 595 a hora existe no registro e é jogada fora. Santo Inácio XII Tracker 04: parado em -44,7° desde 17/12 com o próprio alvo andando; em 19/12 sai "saiu: severo" porque a frota cruzou o ângulo de manhã.
- Correção: regra 2a (dia de volta = parado; "saiu:" usa o `fim_min` quando existe; parado pela prova do próprio alvo).

**A7. Severo sem piso, sem dado válido e com desvio inflado**
- Onde: `falhas_job.py:1530-1537` (tudo que não é parado/sem_ref/médio vira severo); `sala_controle.html:1481-1482`; `app.py:16101` (`_dev_pico` inclui a célula do retorno); `app.py:25821-25852` (o leitor do pg não lê flh_com, manu_on nem bot_emerg); `trk_regua_v2.py:440-447` (a v2 dá severo à congelada "sem referência" sem teste de desvio).
- Evidência (`desvios.json` de 18/12 11:12): 2.217 dos 11.195 severos de dezembro com pico abaixo de 13° (517 abaixo de 8°); 2.781 (25%) em dia que a v2 deu normal, leve ou médio; e a própria v2 dá severo a 1.113 dos 2.217. No banco, dos 1.466 severos do worker: 400 em dado válido, 310 parcialmente congelados, 396 com 80% ou mais das leituras em flh_com=0, 360 em telemetria em degrau. Guaratinguetá V Tracker 07 em 17/12 "severo 12:00-13:10, 17,8°": flh_com=0 das 12:05 às 13:10 com posat 0,0 e posal 0,8 congelados; às 13:15, 18,1 contra a frota em 17,8. Araçoiaba da Serra 1 Tracker 50 em 10/12 "severo 15,9°": flh_com=0 das 15:05 às 17:05; às 17:10, 32,0 contra 31,5.
- Correção: piso igual na v2 e no worker (decisão 7.4); "sem referência" em classe própria; desvio sem a célula do retorno; nenhum severo em trecho com flh_com=0.

**A8. Leitura do pg: telemetria em degrau e falha de comunicação contadas como parado**
- Onde: `app.py:25821-25852` (só posat e posal); sem portão de resolução antes de `_trk_eventos_do_dia` (app.py:15946) e de `trk_regua_v2._trivial`.
- Evidência: 858 dos 2.127 tracker-dias "parados" do banco em dezembro (40%) estão em usina-dia sem resolução pela regra corrigida do passo 0 (Aparecida 3 541, Salto Pirapora 3 317). A contagem a 0,1° dava 1.127 porque somava Ibaté 2, Caxambu e Aparecida do Taboado 1 (`OCORR\redteam-aplica\a04_parados_degrau.py`). Aparecida 3 em 12/12: 93,7% das 7.062 leituras repetidas com flh_com=1 em 100% (a bandeira não acusa); o alvo pula -22,4, -36,4, -19,8, -8,8, 19,3, 46,4. Salto Pirapora 3 em 17/12: o Tracker 18 tem 1 valor no dia; a "volta" de 17/12 13:00 veio da frota, não dele. 163 tracker-dias com 80% ou mais em flh_com=0. Guaratinguetá V Tracker 20 em 17/12 (caso-ouro de três frentes): 115 de 146 leituras de 06-18 h com flh_com=0 (78,8%, abaixo do corte de 80% da classe 4); nas 31 válidas, desvio máximo entre posição e alvo de 1,0°; o pacote o conta parado das 14:20 + 3 severos. Santa Bárbara I Tracker 21 de 15 a 17/12: flh_com=0 com 9,25/10,0 congelados → "parado" + "voltou em 17/12" falso.
- Correção: passo 0 da regra 2a, depois backfill do pg de dezembro (o banco tem o cru desde 01/12).
- Ressalva: Ibaté 2 em 16 e 18/12 e Aparecida do Taboado 1 em 09-10/12 NÃO são telemetria (posat vivo, alvo fixo): são usina parada e comando fixo (A12). Por isso o passo 0 conta os valores sem arredondar. Caxambu 12-14/12 (posat e alvo fixos, usina gerando) vai a comando fixo pelo passo 0; a prova física está na seção 8.

**A9. "Parou em" da Sala, data do incidente da OS e "desde" do App não batem com as Ocorrências**
- Onde: `/api/trackers/parado-desde` (`app.py:36141-36172`) com a varredura própria `_trk_parado_desde_hist` (`app.py:15882-15950`, regras 09:00 e 16:30); o processo web lê o registro só no boot (`app.py:29123-29127`, 39278); reserva da API PV no livro do tracker_watch (`app.py:36158-36169`, data_deteccao = reabertura de cada manhã); OS: `docs/redesign/Monitoramento (novo design).html:3035` (`it.desde = x || agora`); App: `app.py:39067`.
- Evidência (19/12, 302 paradas em aberto em 16 plantas): só 36 (12%) iguais. 118 com trecho de 18/12 depois do deploy das 08:23: 0 achadas pela curva (Santa Bárbara I T51: Ocorrência 18/12 11:40, rota null). 113 de origem "livro", todas 19/12 07:18-11:09 (Barretos 297415 TRK28, parado desde 18/11 10:50 → "19/12 07:18"; Sarandi TRK3 desde 01/12). Na OS, o valor pré-preenchido está errado em 266 (88%): 137 viram "agora". Com o mesmo registro, os dois motores discordam do dia em 63% (simulação com a função real).
- Correção: ler o episódio do pacote (regra 2c), depois de A5 (senão a data vira a do último pedaço: Santo Inácio XII 17/12 em vez de 05/11). O livro sai do caminho da data. A rota leva 17-27 s nas plantas da API PV só por carregar o livro.

**A10. Sino do Nexus: repete, retira em silêncio, dobra, pica e atrasa**
- Onde: `sala_controle.py:704-733` (Avisos.atualizar: o estado só guarda as chaves presentes, :722), `:552-563`, `:613-618`, `:636-660`; `app.py:35437-35452` (GET grava); comparação puxada pelo Nexus (VALIDADE_S=60).
- Evidência, 16 a 18/12, 960 avisos "parou" de equipamento cruzados com o registro final:
  - 151 (15,7%) parada nova avisada em até 3 h; 356 nova com mais de 3 h;
  - 71 repetição (Ibaté 2 em 16/12: 42 trackers às 12:08 e de novo às 14:28); 80 duplicata Ipixuna ("4" e "Ipv4");
  - 260 retirados em silêncio (157 viraram atraso, 55 não deixaram nada; Guaratinguetá V Tracker 34: 7 avisos em 4 dias, o registro só tem desvio severo); 23 sem lastro; 19 fora de hora.
  - 13 dos 29 "voltou" falsos (Ipixuna do Pará Inv 2.5 string 10: parou 09:17, voltou 11:27, parou 12:08; final parado até 19/12).
  - 214 de 253 trackers novos estavam em frota parada (Ibaté 2 16/12: 153 equipamentos para um evento).
  - Atraso mediano de 269 min (tracker) e 210 min (string); em 17/12, 7 deploys em horário solar e nenhum aviso das 11:51 às 15:29.
  - Omissão: em 18/12, 260 de 358 ocorrências do registro nunca avisadas (Ibaté 2: 49 trackers desde 11:20).
  - 19/12: a 1ª leitura do dia, às 12:20, despejou 34 avisos com 172 equipamentos.
  - Reprodução com o código real de 18/12 11:12 → 11:52 bate 100% com o lote real das 11:54.
- **Atenção às próximas sessões: `GET /api/sala/avisos` grava estado em produção. Não chamar sem OK.**
- Correção: regra 2c (sino).

**A11. "Parados agora" conta tracker sem comunicação e número velho** (depende de decisão, 7.5)
- Onde: `app.py:14794` (`_trk_promove_semcom`: o sem comunicação travado vira parado; decisão do Levi de 08/09), `trk_regua_v2.py:171-177`, `app.py:6742-6752` e `:7054` (a Entrada conta todo `parado`), `app.py:14680-14683` (o "manter" do parado de ontem sem rastreio); `sala_controle.html:3483`.
- Evidência: Entrada de 18/12 11:38 com 901 "parados agora": até 267 (30%) são parado + sem comunicação no registro (Castelo do Piauí 97 e Demerval Lobão 25 = os 109 sem comunicação do pacote; Tanabi 53). Aparecida do Taboado 1: 39 parados com a usina sem leitura desde 02:51 (é o número de 10/12). Santa Bárbara I: 9 com a última leitura às 08:35. A aba da usina rotula o mesmo tracker "sem comunicação" (`sala_controle.html:2753`).
- Correção: KPI pela classe exclusiva (regra 2a); "manter" não vale com a usina sem leitura na janela. Reverte a decisão de 08/09: precisa do OK.

**A12. Usina parada vira dezenas de strings e trackers, com a perda pelo padrão**
- Onde: `falhas.py:122-131` (mediana só das vivas acima de 0,1 A; piso de 12% do pico do próprio dia); `falhas_job.py:447-452`, `586-592`, `1614-1620`.
- Evidência: Ibaté 2 em 16/12: 11 de 12 inversores a 0 kW de 15/12 11h até 16/12 18h; o pacote tem 81 strings (70 às 08:00, 4.957 kWh, todas com 4,5 kWh/kWp) e a frota de 42/49 trackers a 62,5 kWh cada (sino: 153 avisos). Em 18/12 a frota em stow com a usina gerando virou "voltou em 18/12 e parou de novo às 11:20" (48 avisos novos). Era o mesmo comando fixo (alvo 15,0°) desde 15/12 ~14h, ainda em vigor às 10:14 de 19/12 (pacote de 19/12; fim não observado). Como contar: regra 2d (duas ocorrências da usina, usina parada e comando fixo) e G7. Ipixuna do Pará 06/12: 174 strings caem 07:10-08:10 e 132 "voltam" às 16:00, a hora em que a OS 21473 de religamento fecha (16:15).
- Correção: portão pela potência; usina parada = 1 ocorrência (regras 2b e 2d).

**A13. Linhares 1: 60 "strings" sem prova (51,0 MWh, 17-19% da perda de strings de dezembro)**
- Onde: `app.py:18317-18321` (`_sg_curva_inversor` põe na curva o canal com `k <= esp`); regra de entrada vazia (`falhas_job.py` ~843-880) exige zero em todos os dias.
- Evidência: as mesmas posições mortas nos 10 inversores (4, 8, 9, 13, 14, 17 nos 1.1-1.4; 3, 4, 8, 9, 13, 14 nos 1.5-1.10), zeradas desde o 1º instante de 08/12; as 60 "voltam" no mesmo minuto em 17/12 06:00 (o nascer) por ausência, sem corrente lida; tempo real 164 de 164 ativas em 08/12 10:12, 18/12 e 19/12.
- Correção: canal que nunca conduziu = entrada vazia; volta por ausência = "sem leitura da fonte". O mecanismo exato da troca em 17/12 está na seção 8.

**A14. O passado muda a cada volta do worker, sem versão**
- Onde: `app.py:32239-32280` (remonta o mês corrente inteiro), `:32226-32237` (geração: cache da thread de 3 h ou fallback sem o banco), `falhas_job.py:594-597` (trava de HOJE vale para o mês), `:620-625` (id do inversor = o do último dia), `:458-459` (GER_ATE da frota), `:1584-1592` (fator pelo pior desvio do episódio).
- Evidência:
  - 18/12 11:12 → 11:52, sem dado novo: 47 episódios de string e 131 paradas de tracker já fechados mudaram de perda; perda de tracker de 09/12 de 32.318 para 30.316 kWh; o "strings que voltaram" da semana fechada 07-13/12 (relatório Thopen) foi de 66 para 68.
  - 18/12 11:12 → 19/12 10:14 (mesmo commit), contado por dia para não misturar os episódios que crescem com 16-19/12: 429 tracker-dias de 01 a 15/12 (em 186 linhas) mudaram de perda, 42.470 → 39.340 kWh; 22 string-dias (inversor-dia) de 01 a 15/12 mudaram de perda (3.750,7 → 5.624,7 kWh), e 3 apareceram só no de 19/12 (157,1 kWh). Por linha, a conta dá 416 linhas com início até 15/12, e 131 só entre as fechadas até 15/12 (`OCORR\redteam-aplica\a12_passado_por_dia.py`).
  - Geração: Ipixuna 1 08/12 com yield 7,32 num pacote e 3,66 no seguinte (dia em dobro no BD).
  - GER_ATE: Barretos 17/12 foi de "sem prova" para "sem comunicação"; trackers_dia da semana 11-17/12 de 4.167 para 4.057.
  - Fator: Tanabi TRK125 17/12 de 20,7 para 4,3 kWh; Salto Pirapora 3 T03/T23 de 13-14/12: 158,8 → 0 → 158,8 kWh.
  - Trava/id: Altair (pvsb 60061) Inv 2.4 Ipv13/Ipv14, 8 episódios e 880,2 kWh de 01 a 17/12 existem só no pacote das 11:52 ("trancada: fora" 3.468 → 3.454 → 2.958, com as travas no estado constantes em 11.808).
- Correção: regra 2f; até lá, `versao` no pacote, modo sombra e geração persistida.

**A15. Geração do dia: "sem geração" mistura zero medido, base não fechada e descarte, e a perda pelo padrão aparece como medida**
- Onde: `app.py:23096-23100` (confiável = régua da estação meteorológica), `:30340` (descarte), `:30363` (fallback só por usina), `falhas_job.py:447-452` (`> 0`), `:458-459`, `:491-495`; `sala_controle.html:1133` (≈ só para o fator 25%).
- Evidência:
  - 30 usina-dias do PG com geração medida descartada (276,1 MWh). Goytacazes 1 02/12: 20.595,5 kWh, ETM 78% → descartado; a ST22 do Inv 1.8 sai 70,6 kWh em vez de 103,3. Aparecida 3 10/12: yield real 1,81 → padrão 4,5; o Inv 1 sai 1.147,5 kWh em vez de 462,0.
  - 17/12 de 31 usinas virou "sem geração" ou "sem comunicação" por causa do fechamento parado.
  - 634 tracker-dias com `dias[i][5] = "sem comunicação"` somam 38.411 kWh (Sarandi 445), no pacote de 18/12 11:12. No de 19/12 10:14 são 843 tracker-dias e 52.911 kWh.
  - 82% da perda de tracker (531.588 de 650.247 kWh) e 56% da de string (168.962 de 301.354 kWh) são estimadas. Só os 227.273 kWh de tracker do fator 25% (35%) levam "≈" na tela. 1.748 linhas de tracker e 195 de string com "sem geração no dia".
- Correção: estado da geração por usina-dia e GER_ATE por base (regra 2d); ≈ em toda perda não medida.

**A16. A tela ignora as marcas de incerteza que o pacote já traz**
- Onde: `sala_controle.html:1743` (`d.eps` sem `fim_motivo`, `flags`, `criterio`), `:844` (tracker aberto = `!r.fim`; `sem_com_desde` e `visto_ate` não aparecem no template).
- Evidência, no pacote de 18/12 11:12:
  - 51 trackers com parada aberta e sem comunicação aberta ao mesmo tempo (52 pelo `sem_com_desde`; no de 19/12 10:14, 29 e 30). Exemplo: Tanabi, parada de 08/12 10:20 com `sem_com_desde` 09/12, "em aberto há 10 dias". O servidor já as tira do "em aberto" (`falhas_job.py:1760-1767`), e o sino também.
  - 152 paradas sem fim com `visto_ate` anterior a 17/12: Aparecida 3 53, Ibaté 2 49, Tanabi 34. No de 19/12: 74 (Aparecida 3 53, Tanabi 15).
- No pacote de 18/12 11:52: 448 de 1.665 episódios de string com incerteza não mostrada (319 "trava não conferida", 166 "sem registro desde"). No de 19/12 10:14 são 359 e 67 (`OCORR\redteam-aplica\a08_a16.py`, `a09_a16b.py`).
- Correção: estados e marcas da regra 2e.

**A17. Virada do mês fecha toda string em aberto e apaga o "desde"; a parada de tracker que vem de antes aparece como nova no dia 1**
- Onde: `falhas_job.py:526-550` (o `wake_depois` só olha o perdas_strings.json), `:1009-1027`; `app.py:32187-32196`; `sala_controle.py:49-66` (`idade_real` junta sem olhar o fim); `sala_controle.html:844-845` (`r.desde` só usado para OS).
- Evidência: novembro fecha 884 strings como "voltou de madrugada 01/12"; 615 delas reaparecem mortas em 01/12 até 07:30 e 540 seguem em aberto hoje sem `desde` (Xavantina 2 Inv 3.3 string 23.1). 55 cadeias falsas pela `idade_real` (Xavantina 2 Inv 1.7 st 7.6 voltou 30/11 14:45 e aparece como uma ocorrência até 01/12 15:45). 369 paradas de tracker vindas de novembro aparecem "parou 01/12" sem "antes"; 131 caem nas frotas de 01/12 (Araputanga 37 de 39). Dezembro fecha em ~02/01 com 669 em aberto.
- Correção: regra 2b item 5; usar `r.desde` como início; remontar novembro (decisão 7.21). **Prazo: antes de 31/12.**

**A18. O relatório semanal quebra com linha real de tracker**
- Onde: `relatorio_semanal.py:575-583` (`tot = e.get("dias")` é lista desde 21/10; `max(1, lista)`), chamada em `:617-618`.
- Evidência: TypeError com as 248 linhas de tracker da Barretos que cruzam 07-13/12; 57 usinas têm tracker na semana. O repositório principal tem `relatorio_semanal.py` alterado sem commit (+103 linhas, outra sessão), com hunk colado à função.
- Correção: kWh = soma de `d[4]` dos dias com `ini <= d[0] <= fim` (tracker) e das `strings.rows` do período (string). Combinar com a outra sessão antes de mexer.

### MÉDIA

**M1. Chave da parada de tracker por dia não é única; Desconsiderar leva outras e não atravessa o mês**
- `falhas_job.py:221-224`; `sala_controle.html:844`, `:1047`, `:1221`; `falhas_vinculos.py:161`. 1.113 chaves repetidas (2.727 linhas, até 6 por chave); 53 chaves com uma parada fechada e outra aberta. TIM200 Tracker 45: desconsiderada em 11/11 (chave `sunop|TIM200|Tracker 45|2026-11-02`, 886 kWh) volta em dezembro "em aberto há 17 dias", 1.226,9 kWh, e não aparece em "Desconsideradas".
- Correção: id com o início real; Desconsiderar, OS e visto por sobreposição (a ocorrência atual que contém o início gravado ou começa até 30 min dele), não por igualdade de texto; vale para a ocorrência contínua em outro mês.

**M2. Ipixuna do Pará contada duas vezes (2C "owen" e API PV "pv")**
- 129 pares com mesmo inversor, número e início (18/12); 169 chaves em 19/12, 14.444 kWh repetidos. Sala 16/12 06:40: "60 strings" = 30 + 30. O sino dobra (chave com o rótulo cru: "4" x "Ipv4", `sala_controle.py:604-612`). As fontes divergem em alguns dias (06/12 só pv; 03/12 só owen no Inv 2.3), então não descartar uma fonte inteira.
- Correção: regra 2b item 6.

**M3. Sem comunicação é uma entrada por tracker no mês**
- `falhas_job.py:1677-1680`; `sala_controle.html:1073`. 47 com buracos (34 "segue"); TIM100 Tracker 32: 6 dias mudos entre 01 e 18/12 e a linha de 01/12 diz "em aberto há 17 dias". O `de/até` engana até auditor (Salto Pirapora 3 Tracker 06 "de 01/12 até 18/12" com 2 dias).
- Correção: um item por trecho contínuo; publicar a lista de dias.

**M4. Frota parada: a linha mistura horários e causas, e o título não fecha com a linha**
- `sala_controle.html:849`, `:856-858`, `:1129`. 122 linhas, 41 com inícios espalhados por mais de 3 h; 36% das paradas dentro delas são continuação (907) ou do mês anterior (131). 58 de 122 títulos dizem mais trackers do que a linha lista (Paranavaí 18/12: "22 de 44", a linha tem 3; Aparecida 3 16/12: "48 de 66", 1).
- Correção: regra 2a, frota.

**M5. Evento em massa pelo método "curva" sem proteção**
- `falhas_job.py:889-892`; `strings.massa` vazio no mês. Marialva 19/12: 47 strings de 3 inversores caem às 06:00 e voltam 09:40/09:50 (usina "sem_producao" na Entrada). Assis Inv 1.2, Alto Paraná 1 e 2 em 19/12 06:00 (Entrada "Normal" às 10:57).
- Correção: regra 2b, detecção item 4.

**M6. SolarEdge: 84% das "quedas" são só "abaixo de 10% das vizinhas", e a mesma falha vira uma queda por dia**
- `falhas.py:184-194`. 720 de 861 string-dias da SolarEdge nunca zeraram 2 h; 487 episódios (29,1 MWh) nunca zerados; o tempo real conta as mesmas strings como ativas (Xavantina 1: 160 de 159). Xavantina 1 Inv 2.3 strings 13.1/13.2/13.3: 16 episódios em 19 dias, 14 "voltou de madrugada". 60 strings com início em 5 dias ou mais (547 episódios, 24,9 MWh).
- Correção: classe `fraca` (decisão 7.12) e linha recorrente (7.13). A causa (luz baixa x intermitência) não foi lida na curva: seção 8.

**M7. Recorrentes escondem o que começou hoje; três números chamados "Ocorrências"**
- `sala_controle.html recModelo 1271-1288`, `nHoje :3541`, aba `:3804`. 1.051 linhas em Recorrentes, 55 de hoje ou ontem, 38 abertas. É a regra escolhida pelo Levi (corte de 5 dias), mas impede validar um número contra o outro.
- Correção: regra 2c.

**M8. HOJE fixo no carregamento da página**
- `sala_controle.html:2889` (const) x `:1709` (montar lê o relógio). Página aberta de 17/12 para 18/12: a aba conta 54 em vez de 15, "Hoje" fica no 17/12; em 01/01 pediria o pacote de dezembro.
- Correção: recalcular a cada `ligar()`.

**M9. O workbook falhas_performance (lido pelo 5080, BI e Nexus) troca de ocorrência por posição**
- `falhas_publicar.py:13-14`, `37-39`, `164`. Em 40 min, 1.588 de 2.177 linhas de `strings_episodios` (73%) passaram a ter outra ocorrência no mesmo número de linha. Sem coluna id.
- Correção: coluna id e sincronizar por id, só acrescentando.

**M10. O mês fechado é arquivo de cache e o backup não leva o registro**
- `app.py:2914` (`_p_cache`), `:32368` (regrava a disponibilidade do mês anterior sem mudar `gerado_em`; novembro mostra `gerado_em` 02/12 15:40 com normalização de 18/12); `estado_backup.py:226-241` e `:325-341` (sem `falhas_strings.json`, `falhas_2c_dias.json`, e o trk_eventos vai sem classes, régua, fonte e sem_comunicacao).
- Correção: regra 2f.

**M11. A suíte é verde e não trava nenhuma das regras; um teste prende o defeito**
- 1.423 testes verdes. `tests/test_sala_ocorrencia_dia1_01_12.py:64` faz assert do TEXTO `aberta: !!ult && e.d1 >= ult`. `test_sala_controle_regras.py:204` e `test_sala_ocorrencia_dia1_01_12.py:67` testam `novas_por_usina`, que o sino não usa desde 08/12. No worktree (sem tokens.txt) os testes rodam a régua de trackers LEGADA; a produção usa a v2 (`app.py:82-107`, `:14351`). Os 12 casos de campo de trackers estão pulados desde 20/07 (na v2, o parado bate em 10 de 12). A suíte escreve no log real do de-para (`plataforma/logs/depara.log`) e no cache `falhas_desvios_2026-09.json`. `import app` leva 142-266 s.
- Correção: passo 0 do plano.

**M12. O processo web pode gravar a sua cópia velha do registro de trackers por cima do arquivo do worker**
- `app.py:26135-26183` (`_pg_eventos_calc` → `_trk_ev_save`), `:12085`, `:25672`; contraste com `_sg_trk_registra` (`if _MODO_WEB: return None`, `:18493`). Só código, não reproduzido em produção (o GET grava).
- Correção: `if _MODO_WEB` nos três calc.

**M13. Fuso misturado: SolarEdge no MT gravada na hora local**
- `app.py:17336` (`t.astimezone(tz_usina)`) x janela e sol em Brasília. 18 episódios SolarEdge do MT começam antes de 06:30, 8 às 06:00 com o sol a -1,8°.
- Correção: gravar em Brasília.

### BAIXA

- **B1.** Parada de tracker com fim antes do início: Belo Jardim TRK37/TRK42 09/12 17:20 → 16:50 e 14/12 17:00 → 16:52 (0 h, 0 kWh). Nascer no dia seguinte ou descartar.
- **B2.** Batente empírico corrompido quando muitos trackers param no mesmo ângulo (`trk_regua_v2.py:317-320`): Aparecida 3 02/12 bat_neg -27,2 transforma parado em severo. Batente do cadastro/físico, nunca abaixo de 45°.
- **B3.** Chave da string por dia: 1 repetida em dezembro (Guatambu 2 Inv 2.5 Ipv9 06/12), 13 em novembro; nenhuma desconsiderada ainda.
- **B4.** Início da string = 1ª leitura depois de buraco, sem aviso (Aparecida 3 Inv 4 03/12 10:20). `caiu_tipo = depois_de_buraco`.
- **B5.** Aviso do sino sem lastro: 23 "parou" de Macaíba 1, Matão 2, Poconé 1, Vertentes e Cedro 1 sem linha nos pacotes seguintes.
- **B6.** Chave natural pelo nome do inversor: a sombra da Assis em 17/12 era "INV-360431" às 11:12 e "Inversor 3.1" em 19/12; `cronico` muda sem trilha (9 episódios da Aparecida 3).

---

## 4. Plano de implementação para segunda (em ordem)

Regras de execução: **deploy em lote único fora do período solar** (domingo 20/12 depois das 18:30 ou segunda antes das 06:00; decisão 7.20). Cada mudança do falhas_job reconta dezembro inteiro no 1º pacote, então a prova sai do modo sombra, não da comparação domingo x segunda. Desenvolver com o harness node (rápido) e rodar o pytest completo no fim.

| # | Passo | Arquivos | Teste que prova | Risco |
|---|---|---|---|---|
| 0 | **Preparação, sem mudar comportamento.** (a) Copiar a foto zero para uma pasta durável fora do scratchpad: `OCORR\dados\` (falhas_2026-12.json, falhas_2026-12_1912.json, falhas_2026-11*.json, entrada*.json, desvios.json, vinculos.json), `OCORR\auditoria\falhas_2026-12_b.json`, `OCORR\estabilidade\falhas_2026-12_C.json`, `OCORR\telas-verif\baixado\falhas_2026-12_19dez.json`. (b) conftest: `app.TRK_REGUA_V2 = True`; monkeypatch de `_dp_log` e `_falhas_desvios_arquivo`. (c) Levar o harness (`OCORR\testes\extrai.py`, `base.js`, `roda.js`, `recorte.py`) para `tests/` com fixtures recortados por usina física em `tests/fixtures/ocorrencias/<caso>/` (sem texto livre: `trackers_os.descricao` tem nome de pessoa e trava o push); injetar `hoje` e o último dia fechado. (d) Bloco `versao` no pacote. (e) Modo sombra: `falhas_AAAA-MM_sombra.json` com o diff por chave e motivo | conftest.py, tests/, falhas_job.py (fim do montar), app.py `_falhas_recalcular` | sombra com o mesmo código = diff vazio; pacote traz `versao` | baixo |
| 1 | **Estado da string, uma função** (A1, A2, A3). falhas_job publica `estado`/`voltou_tipo` por episódio; fecha por ausência só com registro completo e inversor nas vivas; nunca o nascer como hora; cache da 2C não congela dia incompleto. Tela e sino só leem | falhas_job.py 524-553, 662-690, 1009-1033; sala_controle.html 1713, 1743, 1758, 1072-1085; sala_controle.py 455, 567, 575-616 | Pacote de 19/12 com hoje = 19/12: 93 "voltou" com hora → voltou; 191 madrugada com fim em 19/12 → a_confirmar; 67 sem fim com "sem registro desde" → sem_noticia (20 hoje "encerrada" + 47 hoje "em aberto"); tela = sino (Marialva). Pacote de 18/12: as 146 que reabriram estão em a_confirmar. Reescrever (não apagar) test_sala_ocorrencia_dia1_01_12.py:64 e :67 e test_sala_controle_regras.py:204 | reduz o número de "voltou" de dezembro; Nexus lê `/api/sala/avisos` (manter os campos) |
| 2 | **Marcas e estados de incerteza** (A15 parte da tela, A16, regra 2e). ≈ em toda perda não medida (também nos desvios); "hora inferida" sem negrito; em `dias[i][5]`, "dia fechado sem prova de geração" no lugar de "sem comunicação" e "dia aberto" no lugar de "sem prova" (o `comunicou` do trackers_dia e o `COMUNICOU_CONTA` do 5080 ficam como estão); `sem_com_desde` e `visto_ate` como "sem notícia desde"; "vem de DD/MM" com `r.desde`; lista "telemetria sem resolução" (Aparecida 3, Salto Pirapora 3) até o portão do passo 4. NÃO usar a marca "sem dado da usina desde" do `ult_trk` | sala_controle.html 833, 844-845, 1133, 1325; falhas_job.py 1523, 1647-1650, 1767-1779; sala_controle.py; tests/test_falhas_dias_e_plant_id.py:62 e :73 (conferem os rótulos de `d[5]`) | Sobre o pacote de 19/12 10:14: 0 tracker com parada aberta e sem comunicação aberta (hoje 29; 30 pelo `sem_com_desde`; no de 18/12 11:12 eram 51); as 74 paradas sem fim com `visto_ate` anterior a 17/12 fora de "parados agora" (152 no de 18/12 11:12); contagem de cada marca na tela = no pacote (seção 6) | só visual |
| 3 | **Tracker: tabela única e episódios sem picote** (A4, A5, A6, A7 parte do worker, M3, M4). `trackers_dia_classe` com a precedência da regra 2a; emenda sem prova (parou de novo, pulo, buraco, virada); dia de volta = parado; "saiu:" com `fim_min`; piso do severo e "sem referência" própria; desvio sem célula do retorno; SC por trecho; frota por janela. kbModelo e ocorrenciasDe só leem (sai KB_LONGO e grau()). Se der tempo: id com hora + Desconsiderar/OS por sobreposição (M1) | falhas_job.py 1489-1539, 1584-1592, 1660-1760; app.py 16054, 16088, 16101; sala_controle.html 835-868, 1464-1545, 1129 | De 01 a 18/12: 0 tracker-dia em duas classes (hoje 720); Lista = Cards = sino por tracker-dia; 17/12 conta 708 trackers, não 736; Tupi Paulista T3.40 18/12 = 2 ocorrências; Sarandi TRK29 e Barretos 297415 TRK62 01/12 = parado; sombra: 8.017 → ~5.571 linhas (das 2.466 com "voltou e parou de novo", 2.446 casam com a linha seguinte no mesmo minuto e se emendam, em 1.219 cadeias; as outras 20 não; `OCORR\lacuna-L6\p06_t3.py`), cada emenda listada | maior mudança; 23 testes com fixture "voltou no dia" mudam de sentido (test_sala_frota_parada_14_12.py:41, test_sala_oc_semcom_desc_os_14_12.py:42-43) |
| 4 | **Leitura do pg** (A8, A7 parte do pg). `_pg_trk_plant_curvas` lê flh_com, manu_on, bot_emerg; flh_com=0 = lacuna; 0/0 descartado; portão de resolução por usina-dia; classe intervenção (se aprovada). Depois, backfill do pg de dezembro com a régua nova (grátis; o dia com classes não é recalculado sem forçar) | app.py 25821-25852, 15946-16185; trk_regua_v2.py; backfill `_trk_ev_backfill_fontes` | Casos G2, G5, G6, G9, G9b, G16 (seção 5); Guaratinguetá V T07 17/12 e Araçoiaba da Serra 1 T50 10/12 sem severo | muda o registro (gravador) do pg; rodar fora do solar |
| 5 | **Usina parada e evento em massa** (A12, M5). Portão "inversor gerando" pela potência (pg) ou pela soma de todas as strings + pico típico de 7 dias; usina parada = 1 ocorrência; massa em qualquer método | falhas.py 122-131, 184-194; falhas_job.py 889-892 | Ibaté 2 16/12: 0 string, 0 tracker individual, 1 ocorrência de usina; Marialva 19/12: evento em massa a confirmar | mexe na régua de strings de todas as fontes: conferir a sombra |
| 6 | **Sino** (A10). Comparação no worker depois de cada publicação; GET só lê; chave física; memória do dia; "vem de antes" amplo; frota = 1 aviso; voltou confirmado; retirada = correção ou "não confirmado"; marca "tardio" | sala_controle.py 552-563, 604-660, 704-733; app.py 35322-35352, 35437-35452; conferir o leitor no Nexus (nexus/performance/sala_avisos.py) | Replay 18/12 11:12 → 11:52 = 0 "parou" (hoje 2 avisos, 4 equipamentos); Ibaté 2 16/12 = 1 aviso; Ipixuna 16/12 09:17 = 16 strings, não 32; Ipixuna Inv 2.5 string 10 em 16/12 = 1 "parou", 0 "voltou"; GET não muda o mtime de sala_avisos.json | contrato com o Nexus (outro repositório) |
| 7 | **"Parou em", data da OS, App** (A9, M12). Rota lê o episódio aberto do pacote; livro fora da data; OS sem `||agora` (vazio e obrigatório); web não grava o registro | app.py 36141-36172, 15660-15690, 6798, 11989, 25599, 26105, 39067, 26135-26183, 12085, 25672; docs/redesign/Monitoramento (novo design).html:3035 | Barretos 297415 TRK28 → 18/11 10:50; Santa Bárbara I T51 → 18/12 11:40 com `_trk_eventos={}`; sem episódio → null e OS recusa envio; trocar o pacote muda a resposta sem reiniciar o web; 302 paradas de 19/12: 100% iguais (fora as de menos de 30 min) | depende do passo 3 |
| 8 | **Ipixuna do Pará** (M2) | falhas_job.py; sala_controle.py 604-612 | 129 pares → 0; 16/12 06:40 = 30 strings | decisão 7.15 |
| 9 | **Relatório semanal** (A18 e repartição E9) | relatorio_semanal.py 575-583, 617-618 (combinar com a sessão que tem +103 linhas sem commit) | 07-13/12 monta sem exceção; kWh de tracker = Σ d[4] dos dias do período | conflito com a outra sessão |
| 10 | **Geração por usina-dia** (A15 parte do servidor). Estado publicado; validade do PG pelos inversores; fallback por dia; GER_ATE por base; `yield_fonte` em cada linha | app.py 22988-23100, 30294-30420, 32226-32237; falhas_job.py 447-495, 586-592, 1614-1620 | Goytacazes 1 02/12 medida, yield 6,58, ST22 = 103,3 kWh; Aparecida 3 10/12 Inv 1 = 462,0; Ibaté 2 16/12 zero_medido e 17/12 sem_leitura; Barretos 17/12 no pacote de 19/12 10:14 = pendente ("sem prova"); Ipixuna 1 08/12 com aviso de divergência PG x BD | muda a perda de dezembro (para o valor certo) |
| 11 | **HOJE recalculado** (M8) | sala_controle.html 2889, 4409, 4444 | página carregada em 18/12 23:50 e relógio em 19/12 00:10: mesmo dia no aberta, no nHoje e nos Cards | baixo |
| 12 | **Deploy em lote, comparar pela sombra, conferir `/versao`** | | sombra: nenhum "voltou e parou de novo" sem prova; nenhum "voltou de madrugada" por registro com ts antes das 18:00 | reinício remonta sem a geração do banco (persistir a última geração boa resolve) |
| 13 | **Antes de 31/12:** virada do mês (A17) e remontar novembro (decisão 7.21) | falhas_job.py 526-550, 1009-1027; app.py 32187-32196; sala_controle.py 49-66 | `montar()` de novembro com o registro de 01/12: as 615 seguem em aberto com `desde`; Xavantina 2 Inv 1.7 st 7.6 NÃO encadeia | reescreve novembro |
| 14 | **Daqui para frente (gravador):** fotografia do dia fechado + livro de correções (regra 2f); trava carimbada; `vivas_ids` por inversor; `ang` do patamar e `lidos` por usina-dia nos trackers; `aComm` da API PV; `rastreou_min`; dezembro vira dado em 02/01 | app.py (gravadores), estado_backup.py | dias fechados com hash igual em 7 dias seguidos sem motivo registrado | só vale do corte em diante |

O que fica só para frente: prova da volta do tracker fora do pg, flh_com/aComm fora do pg, confirmação da volta da string pelas vizinhas em dias antigos (sem curva guardada), carimbo da trava, livro. Para dezembro, essas fontes saem com as marcas da seção 6.

---

## 5. Casos-ouro (dado real)

Duas categorias. **FÍSICA**: conferido no cru do banco da Thopen, só leitura. **CONSISTÊNCIA**: prova a regra do código sobre o pacote congelado, sem afirmar verdade física. A chave é `fonte|plant_id|equipamento|dia`. Dia com incidente conhecido não entra como FÍSICA. **O Levi assina os FÍSICOS antes dos testes** (decisão 7.19).

### Físicos (pg)

| # | Caso | Esperado | Hoje | Prova |
|---|---|---|---|---|
| G1 | Guaratinguetá V (pg 26) Tracker 35, 17/12 | PARADO (automático) o dia todo, aberto desde 27/11 11:20; 0 severo | certo | `OCORR\lacuna-L4\l07_cru.py 26 2026-12-17 "Tracker 04,Tracker 35" linha` |
| G2 | Santo Inácio XII (pg 6) Tracker 21, 01-18/12 | O que não muda: UM episódio, sem "voltou", vindo do mês anterior (desde 05/11 07:50). A classe depende da decisão 7.6. Se for aprovada: UMA ocorrência INTERVENÇÃO/COMANDO desde 05/11, com perda (`manu_on` em mais da metade de todos os dias de 01 a 18/12; em 01/12, 231 de 288 leituras). Se não for: UM PARADO com causa "modo manual" | 5 linhas no pacote de 19/12: 01/12 08:00-10:00 "vem do mês anterior"; "voltou em 06/12", "10/12" e "17/12"; aberta desde 17/12 17:20 | `l11_dias.py 6 2026-12-01 2026-12-07 "Tracker 21"`; `l09_trecho.py 6 2026-12-17 "Tracker 21" 05:00 19:00`; `manu_on` por dia em `OCORR\trk-prova-verif\agg_dez.json` |
| G3 | Santo Inácio XII Tracker 04 | PARADO desde "entre 16/12 18:30 e 17/12 10:00", ainda parado em 19/12 | "saiu: severo" em 19/12 | `l09_trecho.py 6 2026-12-19 "Tracker 04" 06:00 11:00` |
| G4 | Ibaté 2 (pg 2) Tracker 30, 04/12 | travado (±0,2°) até 13:10, volta 13:25. Classe pela decisão 7.3 | "severo 08:00-13:10, 57,3°", sem parado | `l09_trecho.py 2 2026-12-04 "Tracker 30" 06:00 13:40` |
| G5 | Guaratinguetá V Tracker 20, 17/12 | Normal com lacunas de comunicação: 0 parado, 0 severo, fora do contador de sem comunicação. São 115 de 146 leituras de 06-18 h com flh_com=0 (78,8%), abaixo do corte de 80% da classe 4. As 31 leituras válidas seguem o próprio alvo a 1,0° ou menos, de -36,7° a 32,4° | parado 14:20 + 3 severos. **Inverter** `OCORR\testes\prototipo_test_ocorrencias_ouro.py:61-67` | `l07_cru.py 26 2026-12-17 "Tracker 20,Tracker 05,Tracker 07,Tracker 31" linha`; `l08_flh.py 26 2026-12-17` |
| G6 | Guaratinguetá V Tracker 31, 17/12 | nenhuma ocorrência (controle) | certo | idem |
| G7 | Ibaté 2 (pg 2), 15 a 19/12 | Duas ocorrências da usina (regra 2d) e nenhuma string nem tracker individual em 16/12. (1) Usina parada de 15/12 ~11h até o intervalo "entre 16/12 18:00 e 18/12 11:25"; em 16/12, 11 de 12 inversores a 0 kW. (2) Comando fixo em 15,0° desde 15/12 ~14:00, com perda própria só a partir de 18/12 11:25, em aberto às 10:14 de 19/12. 17/12 fica "sem notícia": não abre nem fecha nenhuma das duas | 16/12: 81 strings + 42/49 trackers. Tracker 30: parado 15/12 08:00, "voltou em 18/12 e parou de novo às 11:20" e linha aberta 18/12 11:20 (48 avisos novos no sino) | `l07_cru.py 2 2026-12-16 "Tracker 01,Tracker 10" linha`; `OCORR\incidentes-verif\v17*`, `v18*`; `OCORR\redteam-aplica\a10_ibate2.py`; `OCORR\lacuna-L5\pg_todas.json` |
| G8 | Aparecida 3 (pg 8) Inversor 1, ST16/17/18 | voltou 15/12 16:20 (leitura); início "desde o religamento do inversor em 01/12 16:20, já sem corrente" | início 02/12 06:20 | `l14_inv_trecho.py 8 2026-12-15 "Inversor 1" 06:00 18:00 15,16,17,18,19,24,5` |
| G9 | Dias com leitura: Aparecida 3 (01-16/12) e Salto Pirapora 3 (01-18/12) | 0 parado, 0 severo, 1 linha "telemetria sem resolução" por usina-dia | 858 tracker-dias parados | `l16_degrau.py`, `l12_massa.py`, `OCORR\redteam-aplica\a13_regra_comando.py` |
| G9b | Aparecida 3, 17-18/12 (sem leitura de tracker no banco; em 16/12, só 87 leituras por tracker) | SEM LEITURA DA USINA ("sem notícia desde 16/12"), não telemetria: a classe 2 vem antes da 3 | 53 paradas abertas com `visto_ate` de antes de 17/12 (A16) | `OCORR\revisao\r01_degrau_dia.py` |
| G10 | Guaratinguetá V Tracker 05 | sem comunicação (100% flh_com=0), nunca parado | certo | `l07_cru.py 26 2026-12-17 "Tracker 05"` |
| G11 | Ipixuna 1 (pg 20) Inv 1.2 ST15/16/18, 17/12 | caiu 10:10 (leitura), voltou 15:40-15:50 (leitura; marca "junto com buraco do inversor") e a Sala diz "voltou" | "em aberto há 26 h" na Sala em 18/12 | `OCORR\strings-verif\v6.py` |
| G12 | Aparecida 3 Inv 4 ST06/ST08 | caiu 03/12 10:20 tipo "depois de buraco"; voltou 04/12 16:00 (leitura) | volta 05/12 06:00 | `OCORR\strings\curva_ver.py curvas\pg8_2026-12-04.json "Inversor 4" "ST 03,ST 06,ST 08,ST 01" 11:50 16:40` |
| G13 | Goytacazes 1 (pg 27) Inv 1.8 ST22 | 15/12: a volta de 16:30 a 17:00 (morre de novo às 17:05 com as vizinhas vivas) não fecha o episódio de 01/12. 16/12, conforme o piso (regra 2b, volta item 1). Ao pé da letra (2 vizinhas ou mais acima de 0,5 A e a string a 50% ou mais da mediana): volta lida às 15:55, com 0,18 A, mediana das vizinhas 0,28 A e 3 delas acima de 0,5 A, logo depois do inversor religar. Com o piso pela mediana das vizinhas ≥ 0,5 A: "entre 16/12 15:05 e 17/12 05:40". O teste aceita uma hora no intervalo de 16/12 15:05 a 17/12 05:40, do tipo lida ou entre leituras, e reprova 17/12 06:00 | fecha 15/12 16:30; volta 17/12 06:00 | `OCORR\strings-verif\v7.py`, `v15.py`, `OCORR\redteam-aplica\a11_goyta_piso.py` |
| G14 | Santa Bárbara I (pg 7), 18/12 (buraco 08:35-11:45) | T02, T33, T51, T52 continuam o episódio anterior; T04, T06, T09 fecham com hora incerta | "voltou em 18/12 e parou de novo às 11:40" + 4 avisos | `OCORR\incidentes-verif\v17*`, `v12*` |
| G15 | Geração Goytacazes 1 02/12 / Aparecida 3 10/12 / Ibaté 2 16-17/12 | medida 20.595,54 kWh (yield 6,58) / yield 1,81 (Inv 1 = 462,0 kWh) / zero_medido / sem_leitura | padrão 4,5 / padrão 4,5 / "sem geração" / 0,0 | `OCORR\lacuna-L5\ger_pg.py 27,8 saida.json`, `yields_pacote.py`, `zeros.py` |
| G16 | Passo 0, casos negativos: Ibaté 2 (pg 2) 16/12 e 18/12; Aparecida do Taboado 1 (pg 9) 09-10/12 e 17-18/12; Caxambu (pg 23) 12-14/12 | NENHUM vira "telemetria sem resolução". Ibaté 2 16/12 (posat sem arredondar com 138 valores): usina parada. Ibaté 2 18/12 (77 valores) e Taboado 1 09-10/12 (26 e 24 valores; |posat − alvo| mediano de 0,6° com o alvo fixo, frota em ~30,6° em 10/12; usina gerando 4,5-4,7 MWh com 14 de 14 inversores): comando fixo (classe 5). Taboado 1 17-18/12 (leituras 0/0 com flh_com=0, 146 de 151 e 56 de 56): sem comunicação ou sem leitura (classes 4 e 2). Caxambu 12-14/12: comando fixo pela regra do passo 0 (frota no próprio alvo de 15,0°, usina gerando). É caso de REGRA, não FÍSICO: o stow real está a conferir (seção 8) | 269 tracker-dias parados no pacote de 19/12 (Ibaté 2 98, Caxambu 93, Taboado 1 78). A regra a 0,1° mandaria os 9 usina-dias para telemetria | `OCORR\revisao\r01_degrau_dia.py`; `OCORR\redteam-aplica\a04_parados_degrau.py`, `a05_dispersao.py`, `a13_regra_comando.py`; `OCORR\lacuna-L5\pg_todas.json` |

Falta um gabarito físico de **ATRASO SEVERO** com dado válido, alvo normal e tracker andando atrás dele: os 5 candidatos conferidos eram falha de comunicação, alvo fixo em 15,0° ou frota em modo manual. Achar 1 ou 2 antes de travar o KPI 2.

### Consistência (pacote congelado)

| # | Entrada | Esperado | Hoje |
|---|---|---|---|
| K1 | pacote 19/12 10:14, hoje = 19/12 | 93 voltou; 191 a_confirmar; 67 sem_noticia (20 hoje "encerrada" + 47 hoje "em aberto": Guatambu 25, Aparecida 3 13, Colorado 2 11, Tanabi 7, Colider 2 4, Mandaguaçu 4, Colider 1 2, PE II 1); nunca "encerrada"; tela = sino | 284 com fim aparecendo "em aberto" + 47 sem notícia "em aberto" + 20 sem notícia "encerrada"; 47 de 88 discordam |
| K2 | pacote 18/12 11:12 | as 146 de 164 que reabriram em 19/12 estão em a_confirmar; Caroá 1.2 (inversores ausentes) não fecha as 123 | "voltou de madrugada 18/12" |
| K3 | pacote 18/12 + desvios.json 18/12 | 0 tracker-dia em duas classes; Lista = Cards | 720 |
| K4 | pacote 18/12 11:12 | 0 tracker com parada e sem comunicação abertas (Tanabi 1 parada 08/12 com sem_com_desde 09/12) | 51 |
| K5 | Tupi Paulista Tracker 3.40, 18/12 | 2 ocorrências (08:10-10:10 com pulo às 09:30; 12:50 em diante) em Lista, Cards e sino | 4 / 2 / 1 |
| K6 | Ipixuna do Pará 16/12 06:40 | 30 strings físicas; sino 16/12 09:17 com 16 | 60; 32 |
| K7 | TIM200 Tracker 45 (desconsiderada em 11/11) | fora de dezembro e listada em Desconsideradas | volta "em aberto" com 1.226,9 kWh |
| K8 | Primavera 1 Inv 1.4, 17/12 06:50 → 09:20 | Sala e sino dizem "voltou" | Sala "em aberto há 29 h" |
| K9 | replay do sino 18/12 11:12 → 11:52 | 0 "parou"; as 7 chaves sumidas ficam retirada_provisoria | 2 avisos (Guaratinguetá V T34, Boa Esperança do Sul 1 T17/18/21) |
| K10 | relatório semanal 07-13/12 com as 248 linhas de tracker da Barretos | monta; kWh = Σ d[4] | TypeError |
| K11 | Barretos 17/12 no pacote de 19/12 10:14 | "sem prova" (pendente) | "sem comunicação" |
| K12 | Araputanga, frota de 01/12 | sem os 37 trackers que vinham de 30/11 | 37 de 39 |
| K13 | Paranavaí 18/12 07:00 | título e linha com o mesmo número de trackers | "22 de 44" com 3 |
| K14 | Xavantina 2 Inv 1.7 st 7.6 | duas ocorrências (30/11 09:45-14:45; 01/12 09:45-15:45) | uma só |
| K15 | Sarandi (18750089) TRK29 e Barretos (297415) TRK62, 01/12 | parado, sem severo no KPI 2 | nas duas colunas |
| K16 | página aberta em 17/12 e relógio em 18/12 11:50 | aba conta 15 | 54 |
| K17 | invariantes em qualquer pacote | linhas do dia somam o episódio; geral = Σ recortes; pacote = feed + fora com motivo; id único | passam hoje (manter) |

Os aceites antigos que **saem** do gabarito: Aparecida 3 Trackers 41-58 e Tracker 16 (telemetria em degrau); Brodowski TRK3 01/12 (dois trackers físicos com o mesmo nome, e a v2 dá severo); Guaratinguetá V T07 13/12 e T31 15/12 como parado/severo (falha de comunicação); Barretos TRK25 e Fazenda Limão TRK2 em 17/12 (incidente da API PV); Altair 5 Inv 5.6 Ipv7 como "aberta falsa" (ela seguia parada); Ceilândia 1 TRK82 até a decisão 7.4.

---

## 6. Formato do relatório direto

Rota: `GET /api/ocorrencias/relatorio?ini=&fim=&cliente=&usina=&formato=xlsx|json`. Lê só dias fechados (a semana em curso sai "provisória"). Botão na Sala no geral e no recorte da lateral, levando o mesmo filtro. O mesmo número para o mesmo recorte na tela e no relatório.

**Cabeçalho (por período e recorte):** dias fechados até DD/MM HH:MM · versão da régua e commit · correções desde a última emissão.

**Aba Resumo, por cliente e, dentro, por usina (plant_id + nome do cadastro):**

| Coluna | Definição |
|---|---|
| Strings: caíram | registros com `caiu_em` no período (chaves físicas) |
| Strings: voltaram (hora lida / sem hora / entre leituras) | três colunas |
| Strings: seguem paradas | `em_aberto` no fim do período |
| Strings: sem notícia / a confirmar | à parte |
| Strings: fracas | classe `fraca` |
| Trackers PARADOS | trackers distintos com 1 dia parado ou mais; tracker-dias; abertos no fim |
| Trackers ATRASO SEVERO | trackers distintos (que não tiveram dia parado) e tracker-dias |
| dos parados, em frota parada | |
| Sem comunicação / telemetria sem resolução / intervenção | contadores à parte |
| Usina parada | ocorrências e horas |
| Perda medida (kWh) / perda estimada (≈ kWh) | separadas; total = medida, estimada ao lado |
| Eventos de inversor/usina e em massa | à parte |

Totais: por usina, por cliente e geral; P e S nunca somados no mesmo tracker.

**Aba Strings (uma linha por queda, ordenada por usina e inversor):** id · cliente · usina · plant_id · fonte · inversor · string(s) (as que caíram e voltaram juntas numa linha, com o número de strings) · caiu (dd/mm hh:mm + tipo) · voltou (dd/mm hh:mm, "entre dd/mm hh:mm e dd/mm hh:mm", "antes do sol de dd/mm", "em aberto há N d", "sem notícia desde dd/mm", "a confirmar") · horas solares paradas · dias · classe (sem corrente / fraca) · critério (min zerada / min abaixo) · evidência ("10:00 6,06 A (viz 7,11) → 10:10 0,00 A (viz 2,47)") · perda kWh (≈ se estimada) + base · OS · incerteza · marcas · versão. Seção "Recorrentes": uma linha por string com quedas em 5 dias ou mais, com os dias.

**Aba Trackers (uma linha por episódio):** id · cliente · usina · plant_id · fonte · tracker · classe (parado / atraso severo / sem comunicação / intervenção / telemetria sem resolução) · motivo (congelou_nao_retomou, amplitude, glitch, longo_4h, continuação, severo_recuperou) · início (hh:mm ou intervalo) · fim (hh:mm / segue / sem notícia desde / "volta não comprovada") · horas na janela solar · ângulo travado · pico ° · referência (alvo próprio / frota) · frota parada s/n · dias · perda kWh (≈) · OS · incerteza · prova ("cru do banco" / "sem prova no cru") · versão. Sub-eventos (severo antes da parada no mesmo dia) dentro da linha do parado.

**Aba Incertos:** cada item com motivo e `desde`. **Aba Fora da conta:** motivo, quantidade e lista (trancada com `trancada_em`, entrada vazia, cadastro incompleto, usina parada, fonte). **Aba Versão:** período, dias incluídos, gerado_em, hash da semana, commit, réguas, dias com captura parcial, correções posteriores (livro).

**Marcas de dezembro e o tamanho de cada uma (pacote de 19/12):**
- hora inferida: 813 voltas de string (132.713 kWh) e 397 inícios vindos do mês anterior (369 trackers + 28 strings);
- volta não comprovada / só o dia: 5.102 linhas de tracker (382.521 kWh);
- perda estimada: 82% da de tracker (531.588 de 650.247 kWh; hoje só os 227.273 kWh do fator 25%, 35% do total, levam ≈), 56% da de string (168.962 de 301.354 kWh; hoje nenhuma leva ≈);
- perda não calculada (sem kWp): 520 episódios;
- dia fechado sem prova de geração (hoje "sem comunicação"): 843 tracker-dias (52.911 kWh); dia aberto (hoje "sem prova"): 330 tracker-dias (7.117 kWh);
- telemetria sem resolução: Aparecida 3 + Salto Pirapora 3 (570 linhas, 24.941 kWh);
- provado no cru: só pg, depois do backfill do passo 4.

---

## 7. Decisões que só o Levi pode tomar (com a recomendação)

1. **Exclusividade por dia.** Tracker que atrasou de manhã e parou à tarde conta só como PARADO naquele dia? Recomendo sim (720 tracker-dias hoje nas duas colunas; os horários nunca se sobrepõem, a violação é da contagem diária).
2. **Dia em que o parado de vários dias volta.** Conta como parado, com as horas até a volta? Recomendo sim: em 648 de 1.818 casos o "severo" desse dia é a manhã da mesma parada.
3. **Parada que retoma no mesmo dia** (Ibaté 2 Tracker 30 em 04/12: travado até 13:10, volta 13:25). Recomendo: atraso severo se passar do piso; senão, fora. A mesma classe em Lista, Cards e sino (hoje 1.272 casos são "parado" na Lista e "desvio" nos Cards).
4. **Piso e referência do atraso severo.** Recomendo 13° (15° no batente), contra o alvo do próprio tracker quando existe (banco) e contra a mediana da frota nas outras fontes, com o MESMO número na régua do gráfico e no worker; médio, leve e "sem referência" fora do KPI 2. Batente sem volta todo dia (Ceilândia 1 TRK82, 17 dias, 136 kWh): recomendo item próprio "limitação recorrente", fora da conta diária.
5. **"Parados agora" sem os sem comunicação** (reverte a sua decisão de 08/09). Recomendo tirar e mostrar contador próprio ao lado: até 267 dos 901 de 18/12 eram sem comunicação; GreenYellow cai de 122 para ~15, Aparecida do Taboado 1 de 39 para 0. Confirmar o efeito na disponibilidade e na ronda do App.
6. **Modo manual, emergência e alvo fixo** (Santo Inácio XII T21 em manual desde antes de 01/12: `manu_on` em mais da metade de todos os dias de 01 a 18/12; o parado vem de 05/11. Alvo 15,0° na Ibaté 2, na Santa Bárbara I e na Caxambu). Recomendo classe "intervenção/comando" à parte, com perda, fora do KPI de defeito. O G2 tem um esperado para cada resposta. Pergunta adicional: o que é o alvo fixo em 15,0°?
7. **Rádio do tracker que cai** (flh_com=0; Guaratinguetá V T05 com 100% e T20 com 78,8%, 115 de 146 leituras, em 17/12). Recomendo: 80% ou mais do dia com flh_com=0 = sem comunicação; abaixo disso, a leitura com flh_com=0 é lacuna e o tracker é julgado pelas válidas (T20 em 17/12: normal com lacunas). Nos dois casos, nada de parado nem severo no trecho mudo.
8. **Frota parada.** Recomendo: os trackers contam no KPI 1 com "dos quais N em frota parada" (é perda real), e Lista e sino mostram 1 linha / 1 aviso da usina.
9. **Usina parada** (Ibaté 2 16/12, 0 kW o dia todo). Recomendo: 1 ocorrência de usina com a perda contada uma vez; 0 strings e 0 trackers individuais. Quando a usina parada e o comando fixo dos trackers se sobrepõem (Ibaté 2, de 15 a 19/12), recomendo duas ocorrências da usina, com a perda do trecho comum só na usina parada; o dia sem leitura nenhuma (17/12) fica "sem notícia" (regra 2d, G7).
10. **Telemetria em degrau** (Aparecida 3 de 01 a 16/12, depois sem leitura; Salto Pirapora 3 o mês inteiro). Recomendo: fora dos KPIs com 1 linha "dado sem resolução", e alguém cobrar a Thopen/integração para mandar leitura de 5 em 5 min.
11. **Hora da volta da string sem leitura.** Recomendo mostrar o intervalo real quando existe e senão "voltou antes do sol de DD (sem hora)"; nunca uma hora. Exemplo: "entre 16/12 15:05 e 17/12 05:40" na Goytacazes 1 ST22, com o piso pela mediana das vizinhas. Decidir junto o piso da volta lida: 2 vizinhas acima de 0,5 A (a regra 2b hoje, que dá volta às 15:55 com a mediana a 0,28 A) ou a mediana das vizinhas acima de 0,5 A (G13).
12. **String "fraca"** (abaixo de 10% das vizinhas sem zerar: 84% das quedas da SolarEdge, 487 episódios, 29 MWh). Recomendo categoria própria fora do KPI "sem corrente".
13. **String que cai todo dia** (Xavantina 1 Inv 2.3: 16 vezes em 19 dias). Recomendo UMA ocorrência recorrente desde o 1º dia, com os dias listados.
14. **Perda sem geração medida.** Recomendo o yield de referência da frota medida no mesmo dia (não o fixo 4,5), marcado ≈, em coluna à parte do total medido, trocado quando a base fechar.
15. **Ipixuna do Pará em duas fontes.** Recomendo deduplicar pela string física e início, ficando com a fonte de volta lida no dia; não descartar uma fonte inteira (elas divergem em 03/12 e 06/12).
16. **Trava e entrada vazia.** Recomendo valer a partir da data da decisão, com a queda antiga marcada "trancada depois" (hoje trancar apaga o mês e destrancar ressuscita).
17. **Sino.** Recomendo: rodar no worker a cada publicação, mesmo com ninguém no Nexus; aviso retirado marcado "não confirmado" (ou correção "retomou às HH:MM, foi atraso"); "parou" de tracker só confirmado, fora da janela de stow; marca "tardio"; recorrente que parou hoje entra em "novas hoje" com a marca.
18. **Nenhum deploy da plataforma das 06:00 às 18:30** como regra fixa (17/12 teve 7 deploys em horário solar e o sino ficou mudo 11:51-15:29). Recomendo sim.
19. **Assinar os gabaritos G1-G16** antes dos testes: os FÍSICOS como verdade física; o G16 na parte da Caxambu como regra.
20. **Janela do deploy único**: domingo 20/12 depois das 18:30 ou segunda antes das 06:00, com uma volta em modo sombra antes de valer. Recomendo domingo à noite.
21. **Dezembro: recontar com a régua nova e as marcas** (o código já remonta o mês inteiro até 02/01) ou congelar a foto de 19/12. Recomendo recontar, guardando a foto zero. **Remontar novembro** pela virada do mês (884 "voltou em 01/12", 615 seguiam mortas): recomendo sim.
22. **Cota e leituras.** Recomendo: não gastar a cota da API PV para reprovar dezembro; backfill só do banco da Thopen (grátis); autorizar 1 chamada ao /trackers da API PV lendo o cabeçalho de cota (para confirmar que a rota de trackers está fora das 800/dia e passar a guardar o `aComm`); autorizar 2 leituras do scadaGridco da Linhares 1 (16 e 17/12) antes de ~22/01, quando o 08/12 some.
23. **Dia fechado e relatório.** Recomendo fechar D em D+1 ~08:00 se tudo chegou (teto D+2 12:00 com as faltas marcadas) e correção depois da emissão como R01.
24. **Unidade dos números da Sala** (aba Ocorrências, sino, relatório): recomendo por equipamento distinto, não por linha agrupada.
25. **Quem corrige o relatório semanal** (arquivo com +103 linhas sem commit de outra sessão): recomendo a sessão dona do arquivo commitar primeiro e a correção entrar em cima.
26. **Data da OS sem parada consolidada**: recomendo campo vazio e obrigatório (hoje vai a hora da criação).

---

## 8. A conferir e refutados

### A conferir (incertos; não implementar como regra sem a prova)
- **Linhares 1, mecanismo exato:** por que os 60 canais deixaram a curva em 17/12 (trava provável, não provada; nenhum commit mexeu na curva do scadaGridco entre 16 e 17/12). Prova: registro do servidor de 16-17/12 e 2 leituras do scadaGridco antes de ~22/01.
- **API PV: aComm e cota da rota /trackers:** a documentação e o código indicam que /trackers está fora do custom_query e traz `aComm`; confirmar com 1 chamada lendo `X-RateLimit-Remaining-Day`.
- **Altair 60061 Inv 2.4 Ipv13/14:** destrava ou troca do id do inversor (IDS do último dia)? Precisa do `logs/strings_trancadas.log` do servidor.
- **SolarEdge, causa da recaída diária** (luz baixa x intermitência real; 158 das 165 recaídas): sem curva lida.
- **OS de string de mês anterior** (C9): se as OS de novembro seguem abertas hoje (o status veio do pacote congelado de nov) e se o filtro "Sem OS" conta essas strings.
- **Perda da Sarandi de 12 a 16/12** (A4): os trackers foram lidos; não zerar, mas o valor depende da geração.
- **Volta do último evento do dia** (TRK-CRU-06): o exemplo (Guaratinguetá V T31 15/12) era falha de comunicação; varrendo 138 casos pg não houve volta provada no dia.
- **Caxambu 12-14/12:** posat e alvo são bit a bit iguais o dia todo, com 1 valor cada: a frota em 15,8° e o alvo em 15,0°. A usina GERAVA (9,4-11,4 MWh, 6 de 6 inversores; `OCORR\lacuna-L5\pg_todas.json`), então não é usina desligada. Falta provar uma de duas coisas:
  - a frota ficou mesmo em 15° (comando não liberado, perda real). É o que a regra do passo 0 assume, na classe 5;
  - o dado congelou na posição de stow (sem perda). A seu favor: a Ibaté 2 em stow tem ruído no posat (138 valores sem arredondar em 16/12), e a Caxambu não tem nenhum.
  - A energia não decide: a potência fica travada em ~1,8 MW de 12 a 19/12, e a geração por irradiação é parecida antes e depois (1.582-1.699 de 12 a 14/12 contra 1.589-1.762 de 15 a 19/12).
  - O que muda: a perda de 93 tracker-dias. Prova: uma visita ou foto de campo dessas datas, ou o registro de comando da Thopen.
- **"Fim de curso" à tarde** (1.395 paradas que começam 14:00-15:40 com desvio ~16°): o batente é 53°; precisa de curva de 3 usinas.
- **Ibaté 2: Entrada 1 parado x overview 50 parados** em 18/12 11:35: causa não provada.
- **Coração 1 TRK34** parado de 16 a 18/12 com a usina "desligada": de onde vem a classe (curva viva ou "manter").
- **Sala aberta de um dia para o outro** (TV da sala de controle): define o peso de M8.
- **Gabarito de atraso severo físico:** não achado.
- **Ipixuna do Pará 06/12:** se a 2C leu nesse dia (174 strings só na pv, com religamento).
- **Linhas do scadaGridco que somem entre publicações** (B5).
- **Omissão do sino em 16/12:** 177 é número máximo (a lista de avisos vem cortada antes das 08:44).

### Refutados (saem do relatório)
- TRK-CRU-10 "dia calculado com dado parcial": a causa é o "voltou e parou de novo" (A5), não o dado.
- TRK-CRU-01 para Ibaté 2 e Aparecida do Taboado 1 "telemetria parada": o posat estava vivo; é usina parada / comando fixo.
- C3 "tracker parado e mudo no mesmo tracker-dia" (76 pelo de..ate): o tracker mudo é pulado antes do episódio; leitura errada do intervalo.
- E5 exemplo Salto Pirapora 3 Tracker 06 "41 tracker-dias novos": o `de/até` tem 2 dias, não 18.
- T02 parte do sino (novas_por_usina): o sino usa `ocorrencias_de_hoje`; ali o sino acerta e a Sala erra.
- T7 "infla o KPI de parados": o KPI vem da Entrada; a Aparecida 3 tem 0 lá.
- T6 "a v2 exige 13°": a própria v2 dá severo a 1.113 casos abaixo de 13°; o aceite Brodowski TRK3 01/12 cai.
- T3 "o sino está protegido": 604 segundas linhas seriam avisadas como "parou".
- A8 "frota sem prova = fonte congelou": nos 3 casos do banco era parada real.
- C1 "OS ou disponibilidade ≤ 30% como juiz de usina parada": a Xavantina 2 gerou o mês todo com OS aberta.
- C12 "remontar em D+3 troca a estimativa por medição": as estimativas de novembro são dias de geração zero.
- AUD-06 comparação PC x servidor de novembro (15.401 x 3.357 episódios): a cópia do PC veio de outro ambiente.
- AUD-10 "o relatório semanal é montado à mão toda semana": sem prova nos dados.
- S1 correção "o pacote manda sozinho": publicaria volta falsa (8 visíveis em 18/12, 146 no pacote).
- Altair 5 Inv 5.6 Ipv7 como "aberta falsa": ela seguia parada.
- L2 "Colorado 1 parou às 06:06": o registro diz 12:40.
- L1 "a régua |alvo − atual| > 10° do tracker_watch gera a data": a data vem da reabertura do livro; o problema é a hora, não a régua.
- Números corrigidos (o fato vale, o número não): recorrentes inflados pela continuação 111 de 248 (não 145); trackers com a mesma hora em 5 dias ou mais dependem do método (76 a 167); Assis às 10:30 são 17 trackers, não 26; frotas da Guatambu em 01/12 são 13/17, 16/19 e 35/45.

---

## 9. Correções não aplicadas

Revisão de 19/12, com as 12 correções do red team. Todas foram conferidas no código ou nos dados. As que aparecem abaixo não entraram como propostas, ou entraram de outro jeito. As demais entraram como pedidas: ≈ só no fator 25%, números do pacote de 18/12 marcados, rótulos de `dias[i][5]`, 813 das 1.752 voltas, Ibaté 2 em 19/12 10:14, G2 com dois esperados, G9 só com dias de leitura e 40 min na Goytacazes. Scripts em `OCORR\redteam-aplica`.

- **Passo 0, sobre exigir também o alvo sem resolução.** Não foi adotado, porque não separa a Caxambu de 12-14/12 (alvo com 1 valor) da Salto Pirapora 3, que tem alvo com 1 valor em 9 de 18 dias e é telemetria.
  - No lugar dele entrou a regra "frota parada no próprio alvo fixo e diferente de 0 → classe 5".
  - Também entrou a exigência de 50% de leituras válidas: sem ela, a Aparecida do Taboado 1 de 17-18/12 (leituras 0/0 com flh_com=0) cairia em telemetria. O red team não tinha pedido isso.
  - A Caxambu entrou no G16 como caso de REGRA, não FÍSICO: posat e alvo bit a bit iguais por 3 dias deixam aberta a hipótese de dado congelado (seção 8).
- **G5.** Entre as duas saídas propostas, ficou a de manter o corte em 80% e trocar o esperado. Não há degrau natural (237, 262 e 291 tracker-dias com 80%, 75% e 70% ou mais), então baixar para 75% seria ajustar o corte ao caso.
- **K1, sobre recontar o a_confirmar sem os 47.** Não muda nada: os 191 a_confirmar têm fim (voltou de madrugada, fim em 19/12) e os 67 sem notícia não têm. Os dois grupos são disjuntos, e o 191 se mantém.
- **A16 e passo 2: o red team contou 52 e 30, o relatório dizia 51.** A diferença é de critério: 51 e 29 são paradas abertas com sem comunicação aberta (`segue`); 52 e 30 são paradas abertas com `sem_com_desde`. Os dois números entraram.
- **G13: o red team propôs o intervalo "16/12 15:50 a 17/12 05:20".** Ficou "16/12 15:05 a 17/12 05:40". Aplicada ao pé da letra (2 vizinhas acima de 0,5 A), a regra 2b dá volta às 15:55. Com o piso pela mediana das vizinhas ≥ 0,5 A, dá "entre 15:05 e 05:40". As 05:20 não passam nesse segundo piso (mediana de 0,29 A). O intervalo cobre as duas leituras.
- **Passo 3: o red team propôs trocar 5.571 por 5.551.** Não foi aplicado. O 5.571 está certo: das 2.466 linhas com "voltou e parou de novo", só 2.446 casam com a linha seguinte no mesmo minuto e se emendam (`OCORR\lacuna-L6\p06_t3.py`). A origem do número agora está escrita no passo 3.
- **Seção 1 e A14, strings.** Os 22 string-dias são os que existem nos dois pacotes com perda diferente. Há mais 3 string-dias de 01-15/12 que só aparecem no de 19/12, e eles também entraram no texto.
- **Ibaté 2: uma ocorrência ou duas.** Escrito como recomendação: duas ocorrências da usina, usina parada e comando fixo (regra 2d, G7). A decisão fica com o Levi, no item 9 da seção 7.
