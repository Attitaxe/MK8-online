# Registro técnico — Desempenho e memória

[Índice](README.md) · [English](../../en/log/performance.md)

## Inicialização das threads gráficas

O teste serial dos pacotes de desenho passou a conferir o pipeline escolhido pelo renderizador preparado (`mk8_gpl_use`). Depois da correção do teste, `MK8_DRAW_PACKET_TSAN=1` no Ubuntu mostrou duas condições de corrida nas caches sem sincronização da prioridade e do número de núcleos disponíveis. Como as consultas ocorrem na inicialização, cada thread agora lê os valores diretamente. Os limites das threads e o comportamento de `MK8_BUILD_PRIORITY=0` continuam iguais.

O teste com quatro threads passou por 100 rodadas com o ThreadSanitizer. A comparação serial, as verificações de memória e comportamento indefinido e o teste sem janela com `MK8_DRAW_PACKET_VULKAN=1` também passaram. No Windows foram verificadas a afinidade do processo e a reutilização de pipelines.

## Medição em tela dividida

O escalonador da 4.0.1 em `main+0xafecc8` informa a decisão final de cada câmera ocupada uma vez por ciclo. O estado 1 reutiliza a imagem. Os estados 0 e 2 pedem uma nova imagem. `[mk8:views]` informa a média por jogador em pelo menos um segundo, antes da apresentação e da geração de quadros. A meta vem do intervalo do jogo antes de pular quadros. Mudar a quantidade de jogadores ou a meta reinicia a amostra. Após dois segundos sem amostra, o F1 mostra um traço. Bibliotecas antigas do jogo não fornecem essa medição.

Em Mario Kart Stadium para quatro no Windows, uma amostra a 60 Hz teve 240 imagens novas em 240. A 30 Hz foram 122 em 244. Com o salto adaptativo em 2×, foram 116 em 232 com meta de 60 Hz. A contagem para três jogadores exclui a quarta tela vazia. A velocidade em `[mk8:perf]` continua sendo uma estimativa baseada no tempo de quadro.

Com `LARECOMP_VK_PROF`, o histograma de passes usa o tamanho final do executor preparado e informa os índices fora da faixa separadamente. Windows e Ubuntu registraram fins de passe nas linhas 7307 e 7638, antes fora da tabela. No Windows, um registro de `LARECOMP_GPUPROF_AT` a 60 Hz perdeu 86 marcas após a 511ª. O log sinaliza os registros incompletos e conta as marcas omitidas. Exclua esses registros do cálculo do tempo total da GPU por quadro.

Com **Mostrar FPS** ativo, a frequência aparece no contador durante a corrida. O contador deixa espaço para os itens de dois a quatro jogadores e fica entre as telas centrais com sete ou oito. Com cinco ou seis jogadores, a taxa de saída fica em uma linha separada para deixar visíveis os itens do jogador 3 mesmo com a fonte mais larga do Linux. Na pausa do multijogador local, os contadores ficam ocultos para que todos vejam seus controles. Testes com seis jogadores em 768×432 no Windows e no Ubuntu conferiram os itens, a pausa e a retomada. O F1 continua abrindo a pausa normal durante a corrida.

## Tela dividida local

### Escolha do modo de gravação

A [PR #430](https://github.com/Vnnc1/MK8-online/pull/430) usa três threads para gravar comandos em corridas locais com dois ou mais jogadores quando o envio em lotes está inativo. O modo de 5–8 jogadores mantém os padrões de inicialização. O renderizador usa a mesma contagem de jogadores locais que define os lotes. A troca ocorre após a apresentação, sem submissões abertas nem predicados ativos na GPU. Antes de voltar à gravação serial, o renderizador aguarda o envio do trabalho pendente e mantém as threads para a próxima corrida.

`MK8_PARALLEL_RECORD=0` desativa a gravação paralela. `1` solicita o uso explícito. DLSS, FSR 4, a geração de quadros ou captura de profundidade desses recursos e as condições na GPU ativadas explicitamente continuam tendo prioridade quando ativos. Com dois jogadores, as câmeras mantêm a meta original de 60 Hz. O host agora compila com `-O3`. No Linux, o host também solicita páginas grandes transparentes para a memória do jogo quando disponíveis.

Os [resultados anteriores do autor](../../../OPTIMIZATION_LOG.md) usaram outra versão do renderizador e opções experimentais. A integração mantém o resultado atual da oclusão, um quadro de adiantamento na fila e o aquecimento opcional de pipelines. O experimento com o resultado anterior falhou no teste nativo de oclusão.

Comparamos a gravação paralela desligada e ligada na mesma build (`d6de8077`), com a mesma cache inicial e o mesmo save em cada PC. MK8 4.0.1, Mario Kart Stadium, 1× em 1920×1080, controles simulados, bloom ativo, sem pular nem gerar quadros. No Windows, usamos apresentação imediata para evitar um limite de 35 FPS também observado nos menus. No Ubuntu, usamos FIFO relaxado.

A tabela mostra **média de FPS / 1% baixo** até o quadro 5600, incluindo a entrada na pista. As amostras medem os quadros do jogo. Cada câmera pode ter uma frequência menor.

| Sistema | Jogadores | Meta por câmera | Gravação desligada | Gravação ligada |
| --- | ---: | ---: | ---: | ---: |
| Windows, Intel Graphics | 2 | 60 Hz | 56,4 / 36 | 56,8 / 44 |
| Windows, Intel Graphics | 3 | 60 Hz | 59,6 / 51 | 55,6 / 43 |
| Windows, Intel Graphics | 4 | 60 Hz | 59,6 / 54 | 55,9–56,2 / 44 |
| VM Ubuntu, GTX 1650 SUPER | 3 | 60 Hz | 41,4 / 27 | 43,2 / 30 |
| VM Ubuntu, GTX 1650 SUPER | 4 | 30 Hz | 54,5 / 35 | 55,5 / 38 |
| VM Ubuntu, GTX 1650 SUPER | 4 | 60 Hz | 45,2 / 29 | 46,0 / 31 |

As threads extras reduziram o desempenho nos dois testes com lotes no Windows. Desligar os lotes e manter as threads atingiu apenas 45,2 FPS com quatro jogadores nesse PC. Por isso, a seleção automática mantém os lotes existentes com três ou quatro jogadores a 60 Hz. Nas máquinas que se beneficiam das duas opções, ative a gravação de comandos em várias threads nas opções experimentais do launcher.

### Envio em lotes

Com os 60 FPS ativados e três ou quatro jogadores locais na corrida, `chunk_submit.py` envia o trabalho a cada 300 desenhos. O código consulta a contagem local já existente no início de cada lista de comandos. Na transição entre menu e corrida, zera a contagem parcial e mantém identificadores únicos na cache de vértices. A opção de 5–8 jogadores continua selecionando 300 na abertura. Um valor explícito de `MK8_SUBMIT_DRAWS` tem prioridade nos dois casos, incluindo 0 para desativar os lotes.

MK8 4.0.1, Mario Kart Stadium, quatro controles simulados, 1920×1080 nativos, bloom ligado, salto e geração de quadros desligados. Cada execução usou uma cópia privada do mesmo save e da mesma cache aquecida na respectiva máquina. A única captura de tela foi no final. A usou `1f9df8ab`, B mudou apenas o envio. As seções de código do jogo coincidiram no Windows. No Ubuntu cada par usou a mesma biblioteca do jogo.

| Máquina | Mediana de FPS, A → B | Mediana da espera por quadro, A → B | Tempo de quadro p99 com perfil, A → B |
| --- | ---: | ---: | ---: |
| Windows, GPU Intel integrada do Core Ultra 9 275HX | 45,4 → 59,9 | 10,22 → 0,30 ms | 33,27 → 22,17 ms |
| VM Ubuntu 24.04, GeForce GTX 1650 SUPER | 32,3 → 42,0 | 9,24 → 1,00 ms | 50,24 → 34,22 ms |

FPS e espera usam intervalos completos de dois segundos do log entre os quadros 406 e 1016 da pista, com três execuções de cada versão na ordem AB BA AB. O p99 usa um par BA separado com perfil nos 611 quadros. As medições cobrem a largada, excluem a transição de carregamento e não medem o relógio da corrida nem comparam com emuladores. Lotes menores também aumentaram as alocações temporárias de upload.

## Tamanho dos lotes e relógio da corrida

Uma segunda comparação em `9e9b41e7` manteve em cada máquina o executável, o save, o driver e as caches aquecidas de pipelines e de tradução. O teste silencioso `four-player` confirmou a GPU, as quatro câmeras atualizadas e a resolução nativa de 1080p no mesmo trecho de Mario Kart Stadium descrito acima. As três ordens foram 0/300/600, 600/0/300 e 300/600/0 desenhos. Zero desativa os lotes. FPS, espera e pedidos de upload são medianas das execuções sem perfil.

| Máquina | Desenhos por lote | FPS | Espera por quadro | Pedidos de upload por quadro | Cópia | Preparação dos descritores | Alocação dos descritores |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows, Intel | 0 | 41,19 | 10,77 ms | 0,87 MiB | 1,90 ms | 2,19 ms | 0,75 ms |
| | 300 | 55,02 | 3,38 ms | 1,92 MiB | 2,21 ms | 2,28 ms | 0,71 ms |
| | 600 | 58,03 | 1,27 ms | 1,72 MiB | 2,12 ms | 2,23 ms | 0,76 ms |
| VM Ubuntu, GTX 1650 SUPER | 0 | 31,63 | 9,41 ms | 0,87 MiB | 3,83 ms | 4,75 ms | 1,74 ms |
| | 300 | 41,98 | 1,03 ms | 1,88 MiB | 4,65 ms | 5,01 ms | 1,83 ms |
| | 600 | 42,78 | 1,60 ms | 1,65 MiB | 4,41 ms | 4,81 ms | 1,77 ms |

O contador de upload soma o espaço solicitado. Ele não identifica cópias redundantes nem o pico de uso de memória. As últimas três colunas mostram tempos exclusivos de CPU por quadro em intervalos de 480 quadros entre amostras cumulativas de `MK8_DRAW_PROFILE`, em execuções separadas. A instrumentação aumenta o tempo de gravação dos comandos. As verificações de vida útil dos buffers de upload foram mantidas.

Para conferir o relógio de forma independente, com quatro jogadores em Battle Stadium, o cronômetro caiu 30 segundos entre os quadros 4300 e 6100. Sem lotes e com lotes de 300 desenhos, respectivamente, a soma dos tempos de 1.800 quadros foi de 32,47 e 30,53 segundos no Windows, 41,69 e 39,13 no Ubuntu. Cada execução incluiu capturas do cronômetro. Na máquina com Ubuntu o relógio do jogo ainda ficou lento nessa configuração.

Com 600 desenhos houve menos pedidos de espaço temporário. As faixas de FPS em Mario Kart Stadium se sobrepuseram às da opção automática nos dois PCs. Em uma verificação adicional em Battle Stadium com quatro jogadores, os ajustes do runtime e a correção do VS, o envio automático a cada 300 desenhos atingiu 58,54 FPS no Windows e 48,67 no Ubuntu. Forçar 600 desenhos rendeu 54,90 e 46,26 FPS nos mesmos 1.798 quadros. Com três jogadores em Mario Kart Stadium, 300 também foi mais rápido no Windows e o resultado foi próximo no Ubuntu. Essas verificações de uma execução por opção favorecem manter 300 como padrão.

## Tradutor em paralelo (item 7 do plano): sem ganho neste PC, não alterado — 2026-12-20

A tradução roda numa thread dedicada (`g_tq = jobq_create(1)`) e as faltas pegam `translate_lock`. Uma auditoria de `nvn/maxwell` mostrou que ele já é reentrante: seus buffers de trabalho são por thread (o compile-ahead do upstream traduzia ao lado do jogo), seus únicos globais são valores de depuração e `maxwell_gmem_no_import` (definido uma vez na criação do dispositivo), e o pacote (`translation_cache.c`) tem lock próprio. Duas threads traduzindo o mesmo shader inédito o gravariam duas vezes (sem deduplicação do que está em andamento).

Medido com o pacote de traduções removido e os caches SPIR-V e de pipelines mantidos (o caso logo depois de uma atualização que muda o tradutor), Mario Kart Stadium, `LARECOMP_VK_PROF=1`, uma build de medição com `MK8_XT=2` (duas threads de tradução, sem lock), alternadas:

| Pacote de traduções frio | Traduzidos | Tempo de tradução | Entrada na pista: desenhos pulados (2 s) | Pior quadro da entrada |
| --- | --- | --- | --- | --- |
| 1 thread (`ezmk353_`, `6p_eaf5r`) | 498 / 517 | 1.279 / 1.485 ms | 963 / 995 | 306 / 355 ms |
| 2 threads (`hvazp38x`, `5vyglnlu`) | 520 / 502 | 1.814 / 1.561 ms | 1.014 / 987 | 294 / 271 ms |

A tradução leva 3–5 ms por shader; a entrada na pista traduz cerca de 160 em cerca de 0,9 s na sua thread enquanto as threads de montagem criam programas e pipelines, que é o que segura os desenhos. Duas threads em dois núcleos físicos deixaram cada tradução mais lenta (mais tempo total) e a entrada não melhorou; alguns shaders foram traduzidos duas vezes. Com o item 4, o pacote só fica frio depois de atualizações que mudam o tradutor ou numa primeira execução, onde as compilações GLSL (70–110 ms cada) dominam de qualquer jeito. Nenhuma mudança no código; com o pacote frio a entrada não fica pior que com ele aquecido (`6kbp8tuc`: 198–215 ms, cerca de 1.150 desenhos pulados).

## Bibliotecas de pipeline, opcionais (item 6 do plano) — 2026-12-20

Na entrada da pista com caches aquecidos, a UHD 620 criou cerca de 800 pipelines em dois segundos e pulou cerca de 2.000 desenhos enquanto eles eram montados (`h1d06qp0`, `LARECOMP_VK_PROF=1`). `toolchain/pipeline_library.py` adiciona `VK_EXT_graphics_pipeline_library`, **desligado por padrão**: `MK8_PIPELINE_LIBRARY=1` liga em GPUs que oferecem a extensão e o recurso `graphicsPipelineLibrary`.

- Um pipeline é dividido em quatro partes: entrada de vértices (atributos, fluxos, classe de topologia), pré-rasterização (os estágios de vértice e geometria do programa, tamanho de ponto, rasterização), shader de fragmento (estágio de fragmento, multiamostragem, formatos de profundidade/estêncil) e saída de fragmento (formatos, mistura, máscaras de escrita, multiamostragem). Cada parte é montada uma vez na fila de montagem e compartilhada por todo pipeline que concorda nela, então variantes de um programa reaproveitam as suas duas partes de shader.
- Cada parte é criada a partir das próprias informações de criação de `build_pipeline`, só com os membros do seu subconjunto, então um pipeline ligado tem o mesmo estado que o completo. A chave de uma parte é a chave do pipeline com os campos das outras partes zerados; o patch se recusa a aplicar se `PipeKey` ganhar um campo, se outro estágio ganhar uma constante de especialização ou se as informações de criação passarem a ler estado do programa além de estágios e layout.
- Um desenho cujo pipeline ainda está sendo montado liga as suas quatro partes (sem otimização na ligação) e desenha com isso, em vez de ser pulado ou esperar; o pipeline completo continua sendo montado como antes e o substitui quando fica pronto. Uma parte que falha deixa o desenho no caminho antigo.
- Pipelines ligados e partes ficam até o fim, como os pipelines do executor.

O `game.log` agora informa se a GPU oferece bibliotecas ("pipeline libraries: off (this GPU has them: MK8_PIPELINE_LIBRARY=1)"), para juntar relatos de outras GPUs. **Não executado numa GPU real:** o driver da Intel UHD 620 (Vulkan 1.3.215) não tem `VK_EXT_graphics_pipeline_library`. Verificado aqui: a build, as fontes preparadas (desligado, o caminho do desenho é o anterior) e um harness nativo (`tests/test_pipeline_library.py`) sobre um `vkCreateGraphicsPipelines` simulado que confere as informações de criação de cada parte e quais partes pipelines que diferem num campo compartilham. Desligado, não custa nada mensurável: corridas alternadas no Stadium de builds sem e com o módulo fizeram 51,9 / 52,7 e 52,8 / 52,0 fps (`z7ugmt8y`, `pipbg9nt`, `j9pki0fw`, `1bz9w78i`), e o log mostra "off (this GPU has none)", ou "unavailable on this GPU" com `MK8_PIPELINE_LIBRARY=1`. Necessário antes de ligar por padrão: corridas em NVIDIA, AMD e Steam Deck com `MK8_PIPELINE_LIBRARY=0` e `=1`, comparando desenhos pulados na entrada da pista, piores quadros e imagens.

## Condições de oclusão depois de um reset do contador decididas pela GPU — 2026-12-20

A seção anterior encontrou 9,1 s de esperas de condição de oclusão por corrida no Stadium na UHD 620. Uma build de medição contou o formato de cada condição que esperou (3.000 de 3.000, corridas `84qsk922` e `44q2sevo`): `ResetCounter`, uma consulta de oclusão, um relatório `SAMPLES_PASSED` ainda pendente no envio em gravação, comparado no modo 1 ("desenhar se diferente") com um operando que nenhum relatório escreve e que vale 0. Depois do reset o relatório contém exatamente as amostras dessa consulta, então a condição é "a consulta contou alguma amostra". `toolchain/conditional_gpu.py` agora copia o resultado dessa consulta para o buffer de predicado e grava os desenhos seguintes sob `VK_EXT_conditional_rendering`, como o caminho opcional já fazia para outros formatos. A decisão é a mesma que a CPU tomava depois da espera; a CPU continua recebendo os valores exatos dos relatórios quando o envio termina.

Ligado por padrão onde a extensão existe. `MK8_OCCL_GPU=0` volta à espera. `MK8_OCCL_GPU=1` solicita todos os formatos elegíveis. O gravador paralelo não reproduz esses predicados e aguarda o resultado atual. O log mostra as condições na GPU como "off (parallel recording)" enquanto esse gravador está ativo.

Mesmo PC, caches aquecidos, mesma build, alternadas (`MK8_OCCL_GPU=0` para desligado):

| Mario Kart Stadium | FPS médio | 1% low | Quadros acima de 33 ms | Pior |
| --- | --- | --- | --- | --- |
| Ligado (`koou_afm`, `_krdjx6s`) | 55,0 / 54,6 | 27 / 27 | 248 / 131 | 608 / 708 ms |
| Desligado (`l7wfhyys`, `1tu56inp`) | 52,6 / 51,7 | 25 / 24 | 375 / 536 | 999 / 848 ms |

Com `LARECOMP_VK_PROF=1` (`h1d06qp0`): 0 esperas condicionais na pista (1.818 esperas / 9,1 s antes), mais de 20.000 condições decididas pela GPU, 53,2 fps contra 48,1 na corrida com perfil antes da mudança. O quadro de entrada na pista em si (254–342 ms) não melhorou: ali é a execução de comandos. As imagens nos quadros 6800 e 7200 mostram corredores distantes e brilhos de luz como antes (as posições mudam entre execuções, então sem comparação de pixels). `tests/test_conditional_gpu.py` verifica o formato, os padrões e a precedência da gravação paralela.

## Texturas na entrada da pista (item 5 do plano): não é o custo neste PC; as esperas de oclusão são — 2026-12-20

Mesmo PC (i3-10110U, UHD 620), Mario Kart Stadium, caches aquecidos, `LARECOMP_VK_PROF=1` mais uma build só de medição que cronometrou cada `vkCreateImageView` (`nfztmg9s`):

| Janela de entrada (2 s) | Custo |
| --- | --- |
| Image views criadas | 2.775 em **7,7 ms** (0,003 ms cada) |
| Envios de textura (132 MB, caminho simples, sem decodificar ASTC/BC na CPU) | ~100 ms |
| Disso, hash completo + deswizzle (benchmark nativo nesta CPU: 9 e 6,5 GB/s) | ~37 ms |
| Esperas de condição de oclusão (`conditional samples`) | **5 esperas, 202–210 ms** |

Então `toolchain/view_batch.py` (criação de views em paralelo, ainda não portado) quase nada economizaria na Intel, e dividir o deswizzle em threads no máximo 10–20 ms espalhados por vários quadros; nenhum dos dois foi alterado. O pior quadro da entrada (291–331 ms) é execução de comandos (desenhos, chaves de pipeline, descriptor sets, montagem de programas) mais esperas da GPU.

**Esperas de condição de oclusão na corrida inteira:** 1.818 esperas, 9,1 s por corrida no Stadium (de cerca de 85 s). `MK8_OCCL_KNOWN=1` (atalho exato para condição cujo outro relatório já foi resolvido) deixou 1.772 esperas e 9,2 s; `MK8_OCCL_GPU=1` deixou 1.897 e 9,6 s (`37kxnxnl`). O formato registrado é diferente do de oito jogadores para o qual esses foram feitos: um operando é um relatório ainda pendente na submissão atual, e o outro nunca foi escrito por um relatório nesta sessão (sem slot, sem sequência), com 1–8 queries entre eles. É a maior espera isolada medida neste PC e o próximo alvo para suavidade.

## Traduções mantidas entre atualizações: o cache de tradução identificado pelo tradutor — 2026-12-20

Item 4 do plano. `cache/xlate.pack` era marcado com o tamanho e a data do executável do runtime, então toda build nova, mesmo sem mexer no tradutor de shaders, traduzia tudo de novo na primeira sessão (489 traduções, 1,25 s de tempo do tradutor numa corrida no Mario Kart Stadium, enquanto o prefetch espera por elas no caminho do quadro). A build agora grava `mk8_translator_id()` numa unidade própria (`toolchain/host.py`, `translator_id`): um hash das fontes preparadas do tradutor (`nvn/maxwell/`, `nvn/castle_blur.h`), de `runtime/mk8/graphics/translation_cache.c`, do compilador e das opções que mudam o código (não as pastas). O pacote é marcado com esse id (formato versão 4). Só essa unidade recompila quando o tradutor muda. Uma build sem o id volta ao tamanho e à data do executável.

No mesmo PC: uma corrida preencheu um pacote novo (489 traduzidos), depois o executável foi religado (SHA-256 e data novos, mesmo tradutor), e a corrida seguinte o leu: **26 traduzidos** (variantes novas), 998 lidos. Pacotes existentes (versão 3) são substituídos uma vez, na primeira sessão depois desta atualização.

## Plano de engasgos de shader, itens 1–3: aquecimento por pista, pipelines prontos entregues ao jogo, estágios compilados juntos — 2026-12-20

Mesmo PC (Intel Core i3-10110U, 2 núcleos / 4 threads, UHD 620, Windows 10), Mario Kart Stadium com `scripts/test-race.py time-trial --last-frame 7200`, todas as corridas a partir do mesmo cache.

**Itens 1 e 2** (`toolchain/pipeline_warm.py`, `runtime/mk8/graphics/pipeline_warm.c`) substituem o replay antigo (`cache/pipeline_recipes2.bin`, que levava bytes de shader do jogo e destruía o que montava):
- Cada pipeline que o jogo cria é gravado uma vez por pista (a pasta do último arquivo `Course/<nome>/` lido) em `cache/pipeline_recipes3.bin`: a identidade de cada estágio no pacote de SPIR-V e a chave do pipeline sem o ponteiro do programa. Sem bytes do jogo nem texto de shader; uma receita só se remonta a partir do `cache/spirv.pack` desta própria máquina.
- Quando uma pista começa a carregar, threads de prioridade mínima montam as receitas dela a partir do pacote (sem tradução, sem compilar GLSL) e as guardam num pool. `build_pipeline` pega o que já está pronto para os mesmos estágios e a mesma chave em vez de criá-lo: mesmo SPIR-V, mesma chave, mesmas informações de criação, então a renderização não muda. O jogo nunca espera o aquecimento; um pipeline que ele não terminou é o jogo quem monta. Os que nenhum desenho usou são destruídos quando a próxima pista carrega.
- Finais danificados do catálogo são sobrescritos; outro tamanho de chave recomeça o arquivo.

**Item 3** (`toolchain/stage_compile.py`, `runtime/mk8/graphics/stage_compile.c`): `compile_program` procura cada estágio no cache de SPIR-V primeiro; quando um estágio de vértice e um de fragmento novos precisam ser compilados de GLSL (70–110 ms cada), o de fragmento roda numa thread auxiliar ao mesmo tempo (uma auxiliar a partir de 3 núcleos lógicos, na prioridade do pool de builds). Mesmo trabalho, mesmo SPIR-V. `MK8_PARALLEL_STAGES=0` desliga.

Três corridas alternadas de cada jeito:

| Corridas | Pipelines pegos do aquecimento | Pior quadro na entrada | Desenhos pulados, primeiros 10 s |
| --- | --- | --- | --- |
| Aquecimento e estágios juntos (`a_v21cjo`, `qstooxfl`, `loz6wwat`) | 482–516, nenhum montado atrasado | 278 / 433 / 459 ms | 3.222 / 4.288 / 980 |
| Nenhum dos dois (`sw7p8686`, `2_2odv2a`, `tm2ngu7j`) | — | 337 / 353 / 460 ms | 847 / 2.286 / 1.037 |

O aquecimento montou os 526 pipelines da pista em 0,31 s da tela de carregamento, e os 117 do menu foram todos usados. Mesmo assim, **não houve ganho mensurável neste PC**: o travamento na entrada e os desenhos pulados vêm da montagem dos *programas* do jogo (consulta de tradução, SPIR-V, módulos, cerca de 380 programas na entrada), que o aquecimento não consegue fazer sem o código do jogo, e variam muito entre corridas idênticas. Só 2–4 dos 8–16 programas compilados de GLSL por corrida tinham os dois estágios novos. Por isso o aquecimento é **opcional** (`MK8_PIPELINE_WARM=1`); os estágios em paralelo ficam ligados. Nenhum erro nos logs; quadros finais renderizados intactos.

Próximo passo para esse travamento: deixar a montagem de programas mais barata ou adiantada (o item 4 mantém as traduções entre atualizações; o item 6, bibliotecas de pipeline, elimina a espera por programa).

## Engasgos de shader com cache aquecido: um pacote de SPIR-V no lugar de um arquivo por shader — 2026-12-20

Mesmo PC (notebook com Intel UHD 620, Windows 10), Mario Kart Stadium com `scripts/test-race.py time-trial --last-frame 7200`. Uma build só de medição (cronômetros em cada etapa da montagem de programas e pipelines, registrados a cada 2 s) mostrou para onde vai o trabalho de shader com todos os caches aquecidos:

| Etapa (caches aquecidos, por chamada) | Custo |
| --- | --- |
| Ler o arquivo SPIR-V de um shader em `cache/spirv/` | 1 ms ao entrar na pista, muitas vezes 5–50 ms durante a corrida, 1,7–1,9 ms em média |
| Criar um pipeline a partir do cache do driver | 0,4–0,7 ms |
| Criar um módulo de shader | 0,03 ms |
| Compilar GLSL para SPIR-V (shader que o cache ainda não tem) | 70–110 ms |
| Traduzir Maxwell para GLSL (falta em `cache/xlate.pack`) | 0,9–2 ms |

O cache original abre um arquivo por estágio de cada programa e o toca (`utime`) para que a limpeza o mantenha. Ler esses arquivos tomou mais tempo das threads de montagem do que o driver gastou criando todos os pipelines da pista (597 ms para 602 leituras contra 147 ms para 511 pipelines na entrada). Durante a corrida, um programa à espera de uma dessas leituras faz seus desenhos esperarem (alvos não escaláveis) ou serem pulados por alguns quadros. O cache de tradução já tinha medido o mesmo custo de abertura por arquivo no Windows e escolhido um único arquivo de pacote.

`toolchain/spirv_pack.py` com `runtime/mk8/graphics/spirv_pack.c` faz o mesmo para o SPIR-V. `cache/spirv.pack` é aberto uma vez e indexado na memória, e um acerto custa um posicionamento e uma leitura. Cada registro leva a chave original (estágio e fonte GLSL), um segundo hash da fonte e um hash das palavras; um registro que não confere é compilado de novo e gravado como novo. Um shader que o pacote não tem ainda é procurado em `cache/spirv/`, então um cache existente passa para o pacote conforme é usado, sem compilar nada de novo. Um final cortado por uma falha é sobrescrito. Acima de 768 MB o pacote recomeça vazio (mudanças no tradutor deixam registros antigos para trás). `MK8_SPIRV_PACK=0` mantém o cache por arquivo.

Corridas alternadas com cache aquecido, mesma pista e mesmo conteúdo de cache (os runtimes diferem só pelo pacote):

| Corrida | Leituras de SPIR-V | Montagens de programa | Compilações GLSL (variantes novas) | Pior quadro | Desenhos pulados na pista |
| --- | --- | --- | --- | --- | --- |
| Pacote (`ej199kgs`) | 1.093 em 204 ms (0,19 ms cada) | 565 em 2.669 ms | 21 em 2.245 ms | 294 ms | 4.391 |
| Arquivos (`lbm59kwe`) | 1.165 em 2.245 ms (1,93 ms cada) | 592 em 5.085 ms | 31 em 2.725 ms | 434 ms | 5.695 |
| Arquivos (`yywtpdj3`) | 1.102 em 1.824 ms (1,66 ms cada) | 557 em 3.566 ms | 22 em 1.595 ms | 593 ms | 6.530 |

Sem as compilações GLSL, as montagens de programa caem de 2,0–2,4 s para 0,4 s por corrida. Os quadros finais mostram a mesma cena renderizada intacta, e os registros não têm erros. As médias (51–54 FPS) continuam limitadas por esta GPU e seus 15 W, que esquenta depois de várias corridas seguidas.

Outros achados nas mesmas corridas:

- **O travamento na entrada da pista com cache aquecido não é só shader.** O pior quadro (`LARECOMP_VK_PROF=1`, 456 ms) se divide em 400 ms de execução de comandos, 108 ms deles esperando a GPU; essa janela de 2 s gastou 135 ms esperando programas, 52 ms montando chaves de pipeline e 88 ms em texturas (100 MB enviados, 2.565 vistas de imagem criadas).
- **Cada corrida ainda encontra 14–31 variantes de shader que o cache não tem.** 37 das 49 novas de uma corrida já tinham aparecido em outras: as variantes que uma corrida mostra dependem da corrida, e o cache de um jogador as reúne com o tempo. Cada uma custa 70–110 ms de compilação GLSL numa thread de montagem.
- **`MK8_PIPELINE_WARM=1` depois de uma atualização.** O cache de tradução está ligado ao executável do runtime (tamanho e data), então cada build nova traduz de novo. Com o cache de tradução removido e as receitas mantidas, a reprodução remontou 641 receitas em 4 s na tela de título, e a entrada na pista ficou igual (369 contra 430 ms): não é a tradução que esse travamento espera.

### Plano para os engasgos de shader

Em ordem de ganho esperado sobre o que foi medido:

1. **Aquecimento por pista durante a tela de carregamento.** Marcar cada receita de `cache/pipeline_recipes2.bin` com a pista em que foi gravada e, quando uma pista começa a carregar (`mk8_course_folder`), montar seus programas e pipelines no grupo de montagem antes do primeiro quadro. Isso leva as esperas completas dos alvos não escaláveis (mapas de sombra e cubo, `toolchain/prefetch_nowait.py`) para a tela de carregamento. Só vale para pistas já jogadas; nada do jogo é distribuído.
2. **Entregar ao jogo os pipelines reproduzidos em vez de destruí-los.** Hoje a reprodução enche o cache do driver e destrói o pipeline, então o jogo ainda paga 0,4–0,7 ms de criação por pipeline em cada sessão. Um conjunto indexado pela chave do pipeline sem o ponteiro do programa, mais um hash do GLSL de cada estágio, deixaria `build_pipeline` pegar um pipeline pronto (layouts montados do mesmo SPIR-V são compatíveis). Custa memória, então serve para PCs com mais RAM.
3. **Compilação GLSL de variantes novas (70–110 ms cada).** Compilá-las com prioridade abaixo das leituras e, em PCs com muitos núcleos, em paralelo entre si (hoje dividem o grupo de montagem). Medir o nível de otimização zero do `shaderc` contra uma chamada direta ao glslang.
4. **Chave do cache de tradução.** Chavear `cache/xlate.pack` por uma impressão digital das fontes do tradutor calculada na build, em vez do tamanho e da data do executável, para que uma atualização que não mexe no tradutor mantenha as traduções.
5. **Envio de texturas na entrada (100 MB, 2.565 vistas).** Espalhar os envios pelo sobrevoo de abertura ou levá-los para uma fila de transferência; medir `toolchain/view_batch.py` (não portado) na Intel, onde criar vistas pode custar mais que os 0,06 ms medidos na AMD.
6. **Longo prazo: `VK_EXT_graphics_pipeline_library`.** Montar separadamente as bibliotecas de entrada de vértices, pré-rasterização, fragmento e saída e ligá-las rapidamente no desenho (como o DXVK faz), otimizando depois em segundo plano. Nenhum desenho esperaria nem seria pulado por um pipeline. Uma refatoração grande de `exec.c`, atrás de uma verificação de suporte.
7. **Tradutor em paralelo.** `translate_lock` permite uma tradução por vez; um tradutor sem estado compartilhado deixaria caches frios (primeiras visitas a uma pista) traduzirem em todas as threads de montagem.

Para PCs mais fracos, esses itens reduzem a carga das threads de montagem que disputa 2–4 núcleos com o jogo (junto de `toolchain/build_priority.py`, resolução dinâmica e pular quadros). Para PCs mais fortes, os itens 1, 2 e 6 removem as esperas que restam com cache aquecido.

## CPUs com poucos núcleos: pool de compilação de shaders — 07/12/2026

O pool que compila shaders e pipelines tinha `núcleos lógicos − 4` threads (no mínimo 4) em prioridade normal. Numa CPU de 4 threads, essas 4 disputavam os núcleos com as threads do jogo; um processo limitado a 4 núcleos de uma CPU maior chegava a receber 16.

O `toolchain/build_priority.py` muda duas coisas:
- **Tamanho:** conta os núcleos que o processo pode usar (afinidade). Com 8 ou menos, o pool fica com a metade (no mínimo 2).
- **Prioridade:** nessas CPUs, as threads de compilação rodam abaixo do normal. Um desenho que precisa de um pipeline ainda na fila o compila ele mesmo, então nada fica sem compilar.

`MK8_BUILD_PRIORITY=0` restaura o comportamento antigo.

A/B com o jogo preso a 4 processadores lógicos, cache frio, GP de uma pista, duas execuções de cada lado:

| | Antes | Depois |
|---|---|---|
| Quadros acima de 33 ms | 49 / 51 | 36 / 32 |
| Quadros acima de 50 ms | 27 / 29 | 15 / 14 |
| Quadros acima de 100 ms | 6 / 8 | 4 / 6 |
| 0,1% mais lento | 14 / 12 FPS | 18 / 16 FPS |

O FPS médio ficou igual (cerca de 58,5–59,1).

## PCs mais fracos: câmera lenta, entrada de pista e resolução dinâmica — 07/12/2026

**O tempo de jogo anda por quadro.** No Contra o Relógio forçado a cerca de 22 FPS (resolução interna 4x numa RX 580), o cronômetro marcou 0:13.79 no quadro 3.600, o mesmo valor a 60 FPS. Abaixo de 60 FPS o jogo roda em câmera lenta (30 FPS é metade da velocidade). Por isso as linhas `[mk8:perf]` agora mostram a velocidade do jogo.

**O "preso em 30" (#302) não é o vsync nem o regulador de ritmo.** Na mesma execução:
- não houve nenhuma linha `[pace]`;
- os quadros ficaram espalhados entre 33 e 50 ms, sem ficar presos em 33.

O limite é a própria GPU ou CPU. A alavanca é manter 60 FPS.

**Entrada de pista (cache frio × quente, GP de uma pista, RX 580):**

| | Cache frio | Cache quente |
|---|---|---|
| FPS médio | 59,4 | 59,7 |
| Quadros acima de 100 ms | 5 | 2 |
| Pior quadro | 682 ms | 340 ms |

Os quadros longos caem todos nos primeiros 5 s da pista (sobrevoo de apresentação). No meio da corrida a compilação assíncrona de shaders e o prefetch seguram o ritmo, mesmo com 53 intervalos compilando.

**Resolução dinâmica:**
- **Mediana em vez de média** (`toolchain/dynres_median.py`). Sem tempo de GPU no Vulkan, ela decidia pela média de 30 quadros, e um quadro de carregamento a fazia oscilar: 8 trocas em 50 s numa GPU folgada. Cada troca realoca os render targets, o que é outro engasgo. Com a mediana, foram 0 trocas, com o mesmo FPS.
- **Ponto de partida em GPUs integradas** (`toolchain/auto_resolution.py`). Enquanto o `mk8d.ini` não tem a linha `resolution`, a sessão começa em Dinâmica. O launcher grava só o que o jogador mudou, então essa linha indica uma escolha. O `game.log` registra a decisão. Ao salvar as configurações, o jogo grava a escolha, que passa a aparecer no launcher e no F1. Uma resolução escolhida pelo jogador, inclusive Match display, é mantida.

## Resumo de desempenho no game.log — 07/12/2026

A maioria dos relatos de desempenho (#302, #222) chegava sem números. Agora o `game.log` traz, sem nenhuma variável de depuração:
- **Uma linha por pista**, gravada quando a próxima começa (sobrevive a um crash posterior).
- **Uma linha da sessão**, ao sair.

Exemplo real (RX 580, GP de duas pistas):

```
[mk8:perf] course Gu_FirstCircuit: 12555 frames, 59.7 fps average, 1% low 54 fps, 0.1% low 30 fps; over 33 ms 12, over 50 ms 8, over 100 ms 3 (1 with shader compiles, 2 at course entry); worst 559 ms; pauses over 2 s 0
[mk8:perf] session: 18498 frames, 59.5 fps average, 1% low 54 fps, ...
```

Como funciona:
- **Pista atual:** vem das leituras de `Course/<pasta>/` na RomFS (o gancho do upstream estava vazio no MK8). Ela também passa a aparecer no campo `level` das linhas `[vk] t=`.
- **Compilação de shader:** um quadro longo é atribuído a ela quando houve compilação de pipeline ou programa desde o quadro anterior.
- **Entrada da pista:** são os 5 primeiros segundos depois que a pista muda.
- **Pausas:** quadros acima de 2 s (janela minimizada, carregamento longo) ficam fora das médias.

Arquivos: `runtime/mk8/graphics/perf_summary.c` e `toolchain/perf_summary.py`.

## Views de attachments em paralelo (`toolchain/view_batch.py`) — não portado (06/12/2026)

O `view_batch.py` cria em paralelo as image views de cada pass. Ele foi medido em 1,19 s no primeiro quadro de corrida (2.221 views a ~0,95 ms cada, no Linux), e está desligado desde #104/#105. Medição nesta RX 580 (Windows, `LARECOMP_VK_PROF=1`, contra o relógio):
- 2.041 views criadas na entrada da pista;
- o quadro mais longo levou 295 ms: 130 ms de execução, que contém todas as views, mais 126 ms de prefetch;
- portanto, menos de 0,064 ms por view.

O ganho aqui seria de poucas dezenas de ms, com o risco de threads de trabalho criando as cópias R32 da sombra (#105). Não foi portado. O custo alto por view parece específico do driver onde foi medido. Se um relatório de entrada de pista mostrar "views created" alto com `cpu exec` alto, reabra esta decisão.

## Memória do processo crescendo por pista (#206) — 05–06/12/2026

**Medição (RX 580, runtime 0.7.1, GP de 4 corridas, `MK8_TRACE_VRAM=1`).** A memória privada vai de 4,4 para 6,5–6,7 GB e o working set de 2,4 para 3,6 GB. O crescimento acontece em degraus na carga de cada pista nova e fica estável durante a corrida. O rastreio agora divide a memória comprometida por dono:
- **Janela do jogo** (`GUEST_LO..GUEST_HI`): fixa em 3.164 MB do início ao fim.
- **Fora dela:** 457 → 3.128 MB.
- **Heap padrão do processo** (o `malloc` do runtime): 356 → 974 MB só na carga da 2ª pista. Os outros heaps, de driver e bibliotecas, ficam em cerca de 1 MB. A memória do sistema gerenciada pela VMA quase não muda (32 MB).
- **Histograma do heap padrão:** o salto está em blocos de 64 KB a 1 MB, que passam de 1.197 (206 MB) para 2.621 (700 MB), com tamanhos variados (muitos perto de 320 KB). Não é uma estrutura de tamanho fixo.

**Hipóteses descartadas por medição (nada disso foi mantido no código):**
- **Pipelines gráficos:** acompanham a memória (660 → 1.675, r=0,93). Liberar os ociosos por 120 s manteve só 560–1.000 vivos, mas a memória privada terminou igual (6,45 GB). O driver não devolve essa memória.
- **Código-fonte GLSL dos programas:** só 14 MB para 578 programas.
- **Listas de comandos gravadas:** aposentar as listas dos memory pools finalizados (5.527 listas em 49 pools) não mudou o heap padrão (993 MB contra 974).

**Causa encontrada (06/12/2026).** Uma build de diagnóstico (`MK8_MALLOC_SITES=1` na preparação do runtime, `runtime/mk8/support/malloc_sites.c`) registra o `malloc` do runtime por arquivo e linha. Quase tudo vem de uma linha só: a cópia de cada lista de comandos em `nvnCommandBufferEndRecording` (`cmdbuf.c:300`). Ela ocupa 57–79 MB durante a 1ª pista e 555–597 MB depois da carga da 2ª. O número de blocos fica em ~25 mil (cerca de 20 mil no cemitério), mas as listas da 2ª pista são muito maiores. O cemitério guarda as listas aposentadas por **contagem** (`GRAVE_DELAY` = 20.000 listas, uns 3 s de jogo), não por bytes. Então a memória acompanha o volume de comandos por quadro da pista.

**Tentativa insegura, desfeita:** liberar a lista aposentada assim que a tradução assíncrona passa do ticket da aposentadoria (margem de 256 listas) derrubou o jogo com `0xc0000005` aos 46 s. Listas aposentadas ainda são chamadas (`CMD_CALL`) por outras listas pelo ponteiro da cópia antiga depois de aposentadas. O atraso de 20.000 listas encobre esse uso, que também significa que a chamada lê conteúdo velho.

**Correção (06/12/2026, `toolchain/list_graveyard.py`).** Primeiro medi as releituras. Toda leitura de uma lista no cemitério passou a ser registrada: tradução, varredura de prefetch, `CopyCommands` e varredura de fences. Num GP de 4 corridas houve 689.900 releituras, entre 0 e 1.325 listas depois da aposentadoria. 98% vieram antes de 256 listas e nenhuma passou de 4.000.

O cemitério agora libera uma lista quando duas condições valem:
- passaram 5.000 listas desde a aposentadoria ou desde a última leitura;
- com tradução assíncrona, o tradutor já terminou o item mais novo que estava na fila quando a lista foi aposentada.

Uma lista lida de novo depois de 5.000 listas (aposentada pela estimativa, mas ainda em uso) volta para o fim da fila em vez de ser liberada.

Medição no mesmo GP de 4 corridas, na RX 580:

| | Antes | Depois |
|---|---|---|
| Heap padrão no fim | 1.213 MB | 631 MB |
| Memória fora da janela do jogo | 2.749 MB | 2.126 MB |
| Memória privada do processo | 6.207 MB | 5.338 MB |
| Listas aposentadas guardadas | ~17–20 mil | ~6 mil |

A corrida segue a 60 FPS, no mesmo ritmo (quadro 46.000 aos ~790 s nos dois), sem crash e com imagem correta. O restante do crescimento por pista é do driver (pipelines) e não muda com isso.

**Cuidado ao medir soluços com `MK8_TRACE_VRAM=1`.** O próprio rastreio causa um quadro longo a cada 10 s, de 110 a 190 ms, quando percorre a memória do processo (VirtualQuery). A cada 30 s o pico chega a 280–350 ms, porque o HeapWalk trava o heap. Os picos crescem com o número de regiões, e a cadência exata (t=38,6, 48,7, 58,7…) denuncia a origem. Para medir soluços de verdade, rode sem o rastreio ou com `LARECOMP_VK_PROF=1`. Num GP de 4 corridas sem rastreio (06/12, RX 580), a média foi de 59,67 FPS, com 13 quadros acima de 100 ms em 13 min, contra 82 com o rastreio. Desses 13, onze ficam no carregamento das pistas, com compilação de shaders. Os outros dois caem exatamente nos quadros em que `scripts/test-race.py` salva a captura (`--shots`, leitura da GPU e PNG). Não sobrou nenhum soluço de corrida que não viesse do teste.

**Investigação (histórico):** medir a maior idade, em listas, com que uma lista aposentada ainda é executada ou chamada, para encurtar o atraso com margem comprovada ou limitá-lo por bytes. Outra opção é fazer a chamada resolver para a lista mais nova gravada no mesmo endereço guest, como no console. A primeira pergunta original era: identificar o ponto de chamada dessas alocações. Uma build de diagnóstico pode registrar o `malloc` do runtime por arquivo e linha numa tabela lateral, ou o VMMap/WPR pode ser usado com permissão do mantenedor. Linhas novas do rastreio: `host` (programas, código-fonte, pipelines, privada), `committed` (janela do jogo, fora dela, heaps) e `default heap blocks`/`common 64K-1M sizes` a cada 30 s.

## Envio de texturas no início da pista (28 de novembro de 2026)

A build combinada para Windows registrou um quadro de 532 ms no início de Berlin Byways, na Moon Cup. Em um teste separado de Grand Prix automatizado a 50 cc, reorganizar as texturas do jogo para enviá-las ao Vulkan consumiu 26–27 ms do quadro mais lento, mesmo com o cache de shaders aquecido. Copiar juntos os quatro setores de 16 bytes de cada linha completa de 64 bytes reduziu esse trabalho para 10–11 ms. As linhas parciais usam o laço de cópia original.

Em duas execuções de referência e duas com a mudança, intercaladas no mesmo executável e com o mesmo cache inicial de Berlin, os piores quadros foram de 235/254 ms e 195/197 ms, respectivamente. Condições: MK8D 4.0.1, RTX 5070 Ti Laptop, resolução interna de 1080p, janela de 720p, geração de quadros desligada e limite de 4 GiB de RAM residente. A captura final ocorreu após o carregamento medido. A preparação dos shaders e outras operações de renderização ainda contribuem para a pausa. A regressão nativa compara o envio e a leitura com o conversor da revisão fixada, incluindo buffers desalinhados, linhas parciais e layouts 3D.

## Opção de 60 FPS em tela dividida no Windows

A opção afeta as corridas locais de três e quatro jogadores. Com a preferência desligada, o jogo mantém a alternância das vistas. Ao ativá-la, cada câmera pode atualizar a cada quadro apresentado. O ajuste preserva a seleção do mapa de profundidade adequado para o bloom. Na build combinada anterior, quatro vistas mudaram em cada um dos 691 intervalos amostrados de um único quadro na largada de Bowser’s Castle; com a opção desligada, cada vista registrou 30,02 atualizações/s. Na candidata isolada baseada na 0.5.0, quatro jogadores virtuais repetiram a mesma largada a 1×. Com a opção desligada, as vistas atualizaram entre 29,97 e 30,04 vezes/s em 13,95 s. Com a opção ligada, as quatro vistas mudaram nos 594 intervalos capturados próximos de 16,7 ms. O motor registrou 60 FPS e a captura do desktop registrou 56,72 quadros distintos/s. Os testes terminaram normalmente e preservaram os 50 arquivos protegidos. A taxa obtida depende da máquina, da pista e da resolução.

## Validação de desempenho e RE dos stalls — 20/11/2026

Runtime recompilado do master atual em uma raiz local nova (`local/qualification/perf-2026-11-20/`, identidade
`fe1986c7…`, exe `8202faee…`; após o experimento, `33b71a41…`/`4b0617f3…`), com a instrumentação E2 de
present/submit e o Yaz0 nativo confirmados na árvore construída (Yaz0 medido em 0,4–2,1 ms por arquivo de até
1 MB). **O host nunca ficou ocioso**: load average entre 16,6 e 118,8 durante toda a rodada, por builds de outros
agentes (`cc1`/`cc1plus`/`rustc`) e dois processos longos do usuário; nada foi encerrado. Por isso **nenhum número de
tempo é publicado** e a corrida completa + reinício/save **não foi executada**: a execução diagnóstica terminou com
status 0 e captura correta do menu (900 quadros a 19,1 fps sob carga). O relatório completo, com comandos, endereços
e log cru, está em [PERF-2026-11-20.md](../../en/reports/PERF-2026-11-20.md).

A análise somente-leitura localizou a tabela de bind do NVN (`0x7000585ae4`, slots em `0x700130b000+0x3e0/0x3e8/
0x3f8/0x400`), os 7 pontos de `SetRenderEnableConditional` (`f_70006a0d50`, `f_70006e8210`, `f_70006e846c`,
`f_70006e8840`, `f_70006e8ab4`), o laço que repõe os contadores (`f_7000aed30c+0xc0/+0x264`, SAMPLES_PASSED tipo 1
com slot por entrada) e, com `LARECOMP_PROF_SVC=1`, os LR de guest das esperas de kernel (`0x700408d9f8` futex com
timeout de ~200 ms, `0x7004096678` WaitSynchronization, `0x7004096f2c` ArbitrateLock de mutex em `0x7253413130`,
`0x70040a0154` SendSyncRequest no handle `0x10b`, 1,68 s no boot). O stall de 901 ms do boot é `other` (898,5 ms, 5
draws), compatível com esse IPC de boot, não com GPU. Confirmado de novo que Y4 são 1.617 esperas/973 ms em
`ship3.log` no campo `waits:` (não no `waits` do prefetch).

Experimento novo, **desligado por padrão**: `MK8_OCCL_STALE=1` (`toolchain/occlusion.py`) mantém o valor do último
submit concluído em vez de esperar o relatório pendente; `tests/test_occlusion.py` ganhou o caso nativo (passa
compilado nativamente neste host; o controle negativo com o gate desativado falha). Não validado em execução — falta
host ocioso. `gameplay_verified` continua falso.

**Segunda tentativa de medir (20/11, 08:22): bloqueada.** O host não estava ocioso — um build externo
(`/home/mitchell/Projects/mkdx-x64-wt`, `ninja -j2` + `cc1`, fora deste repositório) elevou a carga de 7,8 para 17,8 e
a memória livre caiu a 5–8 GiB. Pelo limite de ~8, **nenhuma execução de tempo foi iniciada**. O runtime foi
recompilado no HEAD `08fa336` (`--runtime-only`, 221/221 unidades, candidato `1898e0aa…`, exe `bf848bcb…`) com todos
os marcadores conferidos (`[present] flush`, `[submit] pre`, `mk8_acquire_timeout_ns`, `MK8_OCCL_STALE`,
`mk8_yaz0_loop`, 35 símbolos FSR/FFX). O driver ABBA (`local/qualification/perf-2026-11-20/abba.py`, ABBA
intercalado, `nice -n 10`, gate em load 8) e os comandos exatos ficaram registrados em
[PERF-2026-11-20.md](../../en/reports/PERF-2026-11-20.md) §10. Nenhum tempo foi medido; os números da tabela de base continuam os de
18–20/11.

**Terceira tentativa (20/11, 09:00–09:35): também abortada.** Runtime recompilado de uma árvore limpa no HEAD
`339ce6a` (`git worktree …/clean-head`, sem as edições FSR4 ainda não commitadas; candidato `b86f515e…`, exe
`1cdb5d72…`, marcadores `[present] flush`/`[submit] pre`/`mk8_acquire_timeout_ns`/`MK8_OCCL_STALE`/`mk8_yaz0_loop`
conferidos, FSR desligado). A primeira execução foi contaminada por um segundo `mk8drecomp` de
`MK8-online-linux-fsr4` (20,5 fps no quadro 3.516, máx. 1.195 ms); o detector foi endurecido (gate por
`/proc/<pid>/exe`, monitor de carga em execução, retry, mediana de corrida ≥50 fps). Outras tentativas morreram a
7,4 fps (quadro 1.814, pico de carga 12,4) e 35,8 fps (quadro 2.430); às 09:31 a carga subiu a 26–70 (cross-`cc1`
aarch64, `mariokartdx-linux`, Steam/wine, `tesseract`) e os blocos foram parados. **Nenhuma execução limpa; nenhum
tempo publicado.**

## Pausas de vários segundos: importação do heap guest — 19/11/2026

As pausas de 0,4–18 s que sobravam no perfil não eram orçamento de shader nem a fila de apresentação: eram a importação do heap do jogo como **uma única alocação host-pointer** (`VK_EXT_external_memory_host`), 3.100 MB fixados no primeiro uso da GPU. Com `toolchain/submit_profile.py`, toda submissão ≥1 s tinha `copies 0 layouts 0 full 0` e a divisão `lock`/`call` deu `lock 0,0` — o tempo estava dentro de `vkQueueSubmit2`. `strace -T` registrou 2.886 ioctls `AMDGPU_CS`, 15,3 s de tempo de kernel e 1.147 retornos `EAGAIN`; `LARECOMP_VK_NO_GMEM=1` eliminou **todas** as pausas, e `MK8_GMEM_MB` mostrou que o custo cresce com o tamanho importado.

**Correção (padrão):** `toolchain/gmem_cap.py` limita a importação a **1.024 MB** (`MK8_GMEM_MB`; 0 = heap inteiro) e `toolchain/gmem_map.py` lê a memória global dos shaders por cópias por desenho (o caminho gmap já usado no Android), com o BDA desligado nesse modo (`MK8_GMEM_MAP=0` restaura o caminho antigo; `MK8_GMEM_MB=0 MK8_GMEM_MAP=0` restaura o comportamento anterior). O limite sozinho não bastava: em 512/1.024 MB os dígitos do HUD sumiam (moedas/volta) porque leituras de memória global acima do limite davam zero; desligar o BDA junto foi o que os trouxe de volta. Leituras de vértice/índice acima do limite caem para cópias (corretas, registradas em `[gmem]`).

**Medições (3.600 quadros, mesma janela):** heap inteiro **24 quadros >200 ms, pior 18.455 ms**; padrão novo **0–1 quadros >200 ms, pior 239 ms** (159 ms de exec do guest; a execução com as variáveis explícitas deu 201 ms). HUD `05`/`1/3` correto e quadro dentro da variação normal entre execuções (1,6% de pixels diferentes; outras execuções variaram 1,3–11%). A importação caiu de 724–805 ms para 31–45 ms. `tests.test_gmem_cap` 2 aprovados (limite por ambiente em harness nativo). `MADV_HUGEPAGE` (`toolchain/gmem_thp.py`) foi testado e **piorou**: importação de 3.585 ms contra 724 ms; removido.

**Pausas residuais (atribuídas):** na janela de 3.600 quadros do padrão novo sobram só **2 quadros ≥100 ms**, ambos na carga da pista (2.109: 115 ms; 2.137: 239 ms), não na corrida. O de 2.109 coincide com `[mk8:yaz0] 94.817 KB em 127,0 ms` e leituras de RomFS (337 MB); o de 2.137 com 772 traduções de shader (163 ms; 426/126 ms com cache quente), 15,6 MB de upload e 3.293 draws. Com cache quente a carga continua em 213 ms (yaz0 + upload), então a tradução não é o custo dominante. Numa sessão de 6.000 quadros que passou para uma **segunda pista** (Rainbow Road; `local/qualification/track2-05600.png`, HUD `03`/`1/3`, 1º), o único quadro ≥100 ms em corrida foi **143 ms no quadro 5.307**, uma espera de pipeline de primeira visita (`worst 131 ms`, 23 compilações). `toolchain/prefetch_nowait.py` passou os alvos não escaláveis (sombra/sonda/cube map) pelo mesmo orçamento de 4 ms do caminho normal: a espera máxima caiu para **3–4 ms** (`waits 29 (39 ms total, worst 4 ms)`) e, se o build não ficar pronto, o desenho é pulado naquele quadro e adotado no seguinte (`MK8_INLINE_PIPE=1` restaura a espera antiga). Repetição de 6.000 quadros: ≥100 ms só na carga (2.111: 107 ms; 2.137: 143 ms) e na captura (3.599: 533 ms). Numa das execuções houve duas pausas de ~630 ms em `present` (quadros 32 e 5.324) que não se repetiram na seguinte e não vêm do pipeline — são o mesmo tipo de contenção de compositor/host já visto; ficam registradas, não atribuídas. Não sobra pausa de vários segundos. `gameplay_verified` continua falso; a validação cobre duas pistas e o HUD, não todas as pistas/efeitos.

## Pré-aquecimento de pipelines gráficos — 19/11/2026

O primeiro desenho que usa cada pipeline o compila no caminho de render/submit. Uma tentativa de pré-aquecer o cache do driver a partir de um catálogo gravado (`toolchain/pipeline_warm.py`, `cache/pipeline_recipes2.bin`) foi implementada e testada, mas **não demonstrou ganho na comparação controlada**: com o mesmo binário, a mesma pasta de dados e cache de driver quente, a pior entrada ficou em **174 ms com o replay e 178 ms sem ele** (janela de quadros 2000–2600); o pior quadro da corrida foi 1.613 ms com e 1.040 ms sem, dentro do ruído do host. O pico de 4.117 ms de uma execução anterior não se repetiu e foi atribuído a contenção do host, não a compilação de pipeline. O catálogo cobre apenas pipelines que uma execução anterior já viu; não cobre a primeira passagem por uma pista ou efeito, que continua compilando sob demanda (a execução com cache de driver frio teve 223 compilações e 1,4 s na entrada).

A gravação e o replay são **opt-in** (`MK8_PIPELINE_WARM=1`) e sua função é recuperar um cache de driver perdido (por exemplo, uma sessão encerrada sem salvar), não eliminar a primeira compilação. Cada receita usa um `Prog` privado, traduz e compila na própria thread e não usa as filas nem as tabelas de programas/pipelines do jogo; com cache de driver frio (`vk_pipelines.bin` ausente ou menor que 1 MiB) o replay é pulado. Uma primeira tentativa chamava `get_program` na thread de replay: ela corrompeu a tabela de programas, o jogo passou a pular 10.777 draws/s e a imagem mostrou artefatos. A versão atual usa programas privados e ficou com **0 draws pulados**; a captura `active1-03600.png` está normal. Uma tentativa intermediária usava as filas de build do jogo e fez o prefetch esperar 79,8 s; a versão final não usa nenhuma das duas.

**Testes:** `tests.test_pipeline_warm` 2 aprovados e `tests.test_fsr` 5 aprovados. `tests.test_pipeline` e `tests.test_texture_retire` falham no ambiente atual (gen.py do upstream com Python 3.14 e link cruzado do clang), sem relação com esta mudança. O runtime ativo foi recompilado com `--runtime-only` (219 unidades).

**Caminho de apresentação (20/11/2026):** `toolchain/submit_profile.py` fica na build (registra `[present]` lock/chamada e `[acquire]` acima de 5 ms; `[submit]` só com `LARECOMP_VK_PROF`). Em cinco sessões de 6.000 quadros (duas pistas), **nenhuma chamada `vkQueuePresentKHR` passou de 5 ms** e o acquire ficou ≤17 ms; a pausa de ~630 ms do quadro 5.324 **não se repetiu**. `toolchain/acquire_bound.py` limita o acquire (`MK8_ACQUIRE_MS`, padrão 100; 0 = `UINT64_MAX`): era a única espera WSI sem limite. O quadro 3.795 (151 ms) caiu em `present` mas **antes** do submit (`vkEndCommandBuffer`/flush), não no WSI; essa parte ainda não está instrumentada.  O quadro de 3.795 (151 ms) e os de ~100 ms da build ativa vêm de `vkQueueSubmit2` (`[submit] 91,6 ms lock 0,0 call`, 0 cópias), a mesma pressão de memória reduzida pelo limite — não do WSI. Baixar o limite para 256/512 MB eliminou essas pausas na pista 1, mas a sessão de duas pistas com **512 MB teve 506 ms no quadro 816 e uma rajada de até 1.138 ms na carga da segunda pista** (cópias de vértice/índice acima do limite); **768 MB também foi pior** (518 ms no 1.328, 522 ms no 3.500, 325 ms no 5.428, importação em 171,9 ms). `toolchain/vcache_above.py` passou os intervalos acima do limite pelo cache de vértices já existente (uma cópia por intervalo via ring, em vez de uma por desenho). Com **512 MB** uma sessão de duas pistas ficou limpa (sem quadro ≥100 ms em corrida; carga 156/204 ms), mas **duas repetições** da build final tiveram picos de **exec de 220–537 ms** em 753–860 draws (trabalho do cache/cópias acima do limite), então **1.024 MB continua o padrão**; o cache segue ativo para os intervalos acima de 1 GB. **Próximas alavancas no submit (análise de 20/11/2026):** o tempo de `vkQueueSubmit2` é ICD+kernel (lista de BOs, `AMDGPU_CS`, PTEs adiados); os candidatos de menor risco são `MK8_COMPUTE_SUBMIT=0` (remove um submit por dispatch, ~7–9 CS por quadro), `vmaSetCurrentFrameIndex` + `VMA_ALLOCATOR_CREATE_EXT_MEMORY_BUDGET_BIT`, pré-alocar os chunks do ring e lotes maiores de command lists (maior risco: `vc_pend`/`gcopy` são por sequência de envio). **`MK8_COMPUTE_SUBMIT=0` rejeitado (20/11/2026):** a sessão de duas pistas caiu para centenas de quadros ≥100 ms (pior **5.249 ms**, 9 fps no fim): sem o submit por dispatch, os desenhos passam a esperar resultados de compute. O padrão (submit após cada dispatch que escreve) fica. **Y4 (submeter no fim da query de oclusão) rejeitado (20/11/2026):** a mudança em `toolchain/occlusion.py` (submeter o command buffer quando o relatório de samples termina) baixou a espera de conditional samples de 1.617/973 ms/114 ms para 2.308/100 ms/21 ms, mas acrescentou ~6.400 submits (33.198 contra 26.791, +24%) e **129 submits >100 ms** (pior 2.388,9 ms) numa sessão de duas pistas — regressão clara. Revertido; fica registrado que a espera de oclusão só compensa se o submit extra for evitado. **`collect_per_frame` não validado:** a execução de teste foi contaminada pela carga dos 15 auditorores e a repetição com ele mostrou os mesmos submits de segundos; foi desligado do `host.py` até um teste em host ocioso. A instrumentação E2 (`[present] flush` e `[submit] pre` acima de 50 ms com o quadro) foi adicionada e não registrou eventos >50 ms na execução testada.**Auditoria e consenso (20/11/2026):** 15 auditorias somente-leitura e 5 revisores em 3 rodadas (todos aceitaram a tabela final) estão em `docs/AUDIT-2026-11-20.md`, com as correções (por exemplo: o cache de vértices está inerte no Linux; o hash já é 4 pistas × 32 B; F5 e o relógio N4 estavam errados; Y4 é real: 1.617 esperas/973 ms/pior 114 ms) e o resultado dos experimentos (Y4 e MK8_COMPUTE_SUBMIT=0 rejeitados; collect_per_frame sem validação; Yaz0 rápido verificado byte a byte). **Pendente:** a primeira passagem por cada pista/efeito continua compilando pipelines sob demanda, e as pausas de vários segundos sob contenção do host (outros processos compilando, 22 GB em zram) continuam. A execução de referência de 18/11, em máquina ociosa, fez 60 FPS sem essas pausas. Qualificar e atacar a primeira passagem exige uma máquina ociosa e uma reprodução concreta (pista/cena).

**Perfil da primeira visita (19/11/2026):** com cache de driver frio, a entrada teve 223 compilações de pipeline, mas só 85 ms de espera no caminho do desenho; o custo de 1,19 s foi a criação de **2.221 image views** e 91,6 MB de texturas no primeiro uso, além de 8.500 draws pulados pelo orçamento de 4 ms. `MK8_SHADER_BURST_WAIT_MS` (padrão 0, desligado) espera durante um surto de mais de 64 builds e pelos 120 quadros seguintes: 250 ms reduziu os pulos para 2.500; a espera total eliminou os pulos, mas a entrada foi 2,36 s contra 1,20 s. O gargalo real é a criação de views/texturas; corrigi-lo exige criá-las fora da thread do jogo (backend de textura thread-safe), uma mudança maior. O orçamento original continua sendo o padrão.

**Views dos anexos em paralelo (19/11/2026):** a criação das 2.221 views da entrada custava 2.040–2.327 ms do bloco `pre`. `toolchain/view_batch.py` resolve os anexos da passagem na thread de render e cria as views em quatro workers; a tabela de views tem mutex, duplicatas criadas por corrida são destruídas e um worker sem vaga não despeja entradas. `MK8_VIEW_BATCH=0` mantém o caminho antigo. A/B na mesma build, cache frio: `pre` **2.327 → 480 ms**; na build ativa, sob carga do host, 1.774 ms. As capturas `vbbase-03600.png`, `vbnew-03600.png` e `vbactive-03600.png` estão normais; os draws pulados e as pausas de `submit` de 3,7–16,4 s continuam sendo orçamento/host, não as views. `tests.test_view_batch` 2 aprovados (2D, 3D, format view, depth, clamp, sem imagem). As texturas (91,6 MB, 30–48 ms no `tex`) não foram movidas: o upload usa os comandos de staging da submissão e fica na thread de render.

## Persistência do cache de pipelines

Validação manual posterior com Nextendo: mantenedor confirmou que os testes rodaram perfeitamente em `local/nextendo-playtest-iub0kdkc`, runtime `268ccc00`. Login confirmado pelo log; sessão de aproximadamente 11 minutos encerrada com código 0, sem `FATAL`. Sete gravações periódicas de cache registradas, agora também exercidas no jogo real. Últimas cinco janelas registram 60 FPS e máximo de quadro de 18 ms; são o fim da sessão, não uma medição de todas as corridas. Saves originais preservados. Pistas, modos e quantidade de corridas não foram detalhados; esta confirmação não encerra automaticamente as issues de CTGP, split-screen, Miis ou APU, nem qualifica multiplayer Steam entre duas máquinas. `gameplay_verified` permanece falso.

Corrigida perda potencial do cache: a gravação anterior removia `vk_pipelines.bin` antes do rename e ignorava erros de fechamento/substituição. A preparação validada agora verifica snapshot completo, alocação, escrita e fechamento, e usa substituição com `MoveFileExA` no Windows sem apagar previamente o destino. O wrapper público mantém sua ABI; o gravador periódico recebe o resultado real, mantém builds pendentes em caso de falha e tenta novamente após o intervalo normal de 60 s. Não emite sucesso fictício nem entra em repetição rápida. Isso protege trabalho já compilado; não demonstra a causa dos engasgos relatados nem elimina compilação na primeira utilização.

Seis testes aprovados: cinco de runtime stalls e um novo teste nativo da função preparada, com arquivos reais e falhas de snapshot incompleto, escrita parcial, fechamento e destino bloqueado. O cache anterior permanece intacto; após desbloqueio, a substituição funciona. Agendador também testado com falha inicial e retry sem novas compilações. Host recompilado (220 unidades, guest reutilizado), SHA-256 `268ccc0083c572863b2a5006520f88cd23e3216673fc97a3ab9046ed73f24966`. Teste de integração em andamento em `local/race-grand-prix-e9lev31t`, saves isolados e cache copiado. Sem setup/publicação. Faróis #49, Miis brancos, CTGP/split-screen e validação da APU #52 continuam pendentes.

## Recuperação de memória e pré-teste Vulkan — continuação

Revisão de `memory-check-0h2eizvj` após relato de engasgos: encerramento 0 em aproximadamente 265 s de runtime, sem `FATAL` nem acionamento registrado do fallback de snapshot. Captura 6300 confirma corrida, volta 1/3; captura 14400 mostra carregamento. As 16 capturas periódicas foram correlacionadas ao próximo resumo de frames: 15 coincidem com máximos de 368–617 ms (a última, em loading, 131 ms). O diagnóstico síncrono introduziu pausas; esses números não devem ser usados como desempenho normal. Durante frames 4200–14000 há ainda um pico de 570 ms sem captura no mesmo intervalo, próximo de estatística detalhada de VRAM, causa não isolada. Pausas de 1831 ms/3782 ms coincidem com transições, uploads e 630/428 compilações, não prova de tempo exclusivamente gasto em shaders. No fim, heap 0 registra 1776 MB reservados em blocos e 876 MB em alocações; isso não é medição de pico nem garantia de ausência de pressão de memória.

Helper privado `open-memory-check.py` ajustado para remover capturas periódicas e estatísticas detalhadas de VRAM, mantendo logs usuais de frames. Correção do método de medição, não patch de gameplay.

Teste automático posterior concluído em `local/race-grand-prix-jd01947u`: runtime `a92e1d9b`, saída 0 em 216,4 s, saves isolados e cache copiado da sessão manual. Capturas pontuais nos frames 3500 e 12000 confirmam corrida em Mario Kart Stadium, voltas 1/3 e 3/3; não houve captura periódica no trecho medido nem estatísticas detalhadas de VRAM. Análise de 67 janelas de aproximadamente 2 s, entre 73,8 e 205,9 s (frames 3800–11899, excluindo as capturas): mediana 60,0 FPS, mínimo por janela 57,6 FPS, máximo de quadro 41 ms; duas janelas com máximo acima de 33 ms e nenhuma acima de 50 ms. Os picos de 38/41 ms coincidem com janelas com 3/15 compilações, sem isolamento da causa. Sem FATAL nem acionamento da recuperação de snapshot. Resumo e CSV privados em `performance-summary.json` e `performance.csv`. Não mede 1% low, pico de VRAM, corrida completa até resultados ou copa completa. Pista diferente da sessão manual e cache reaproveitado impedem comparação controlada antes/depois; não qualifica CTGP, split-screen ou a APU da #52. `gameplay_verified=false`.

Ensaio manual monitorado solicitado pelo mantenedor: `local/memory-check-0h2eizvj`, mesmo runtime `a92e1d9b`, saves/perfil/cache copiados, `MK8_TRACE_VRAM=1` e capturas a cada 900 frames. Processo abriu e logs de heaps/alocações estão ativos. Solicitada copa 150cc completa seguida de fechamento normal. Resultado ainda pendente; RX 580 local não reproduz automaticamente os limites da APU AMD da #52.

Após `26a6dce`, adicionado `snapshot_memory.py`: caminho `snapshot_image` anteriormente abortava na primeira falha de `vmaCreateImage`, ao contrário das texturas principais. Recuperação limitada a `VK_ERROR_OUT_OF_DEVICE_MEMORY`: coleta recursos diferidos já concluídos, repete a alocação e tenta preferência por memória de host compatível. Formato, dimensões, samples e flags mantidos; outros erros retornam imediatamente e esgotamento continua sendo falha. Teste C do helper preparado cobre sucesso inicial, recuperação após coleta, fallback, esgotamento e device-lost/host-OOM sem repetição indevida. 14 testes de textura também passaram. Isso trata uma lacuna no caminho de snapshots observado próximo ao ponto da #52, sem provar que a GPU AMD integrada do relator agora completa corridas.

Pré-teste Vulkan do launcher agora executa `SDL_Init(VIDEO)` e `SDL_Vulkan_LoadLibrary` com a DLL local no subprocesso, libera SDL/Vulkan ao terminar e informa erro real do SDL. Erro Windows 193 distingue formato/arquitetura inválida de módulo ausente (126); não identifica ficticiamente a dependência culpada. Teste com DLL sintética que exporta `vkGetInstanceProcAddr` mas rejeita consultas confirma recusa do SDL; teste direcionado real passou com casos ausente/corrompido/dependência ausente/válido. Suíte completa: dois casos passaram, terceiro falhou apenas na limpeza de `C:/Users/<user>/AppData/Local/Temp/mk8-vulkan-bundle-h6pptnfo/runtime.exe` com WinError 5; arquivo preservado, sem contornar a exclusão bloqueada. Não declarar toda a suíte aprovada. Launcher compilado, 36 testes Rust aprovados, Clippy e formatação aprovados. #47 exige novo diagnóstico do relator para determinar a DLL/arquitetura causadora.

Runtime host recompilado, SHA-256 `a92e1d9be2087e9404e5f4de420a329728c9772b04381163d162991f060ef9e4`; ensaio curto iniciado em `local/race-time-trial-uq7i4xq7` com saves isolados e `MK8_TRACE_VRAM=1`. Sem setup, commit ou publicação nesta rodada. Pendentes controles #50, iluminação #49, Miis brancos, variantes DLC #36 e recursos de importação/portabilidade.

Resultado do ensaio: saída 0 em 70,2 s; captura `frame-03400.png` inspecionada mostra seleção de cilindrada, não corrida. Sequência automática não alcançou a pista; os 60 FPS observados no fim são do menu. Sem qualificação da recuperação em GPU com pouca memória. Teste Vulkan direcionado repetido e aprovado em 6,34 s; falha de limpeza da suíte completa permanece registrada acima. Nenhum arquivo bloqueado foi removido por outro mecanismo.

## Engasgos e FPS oscilando nas corridas — 14/11/2026

**Medição nesta máquina** (RX 580 8 GB, driver AMD 26.1.1; GP Mushroom Cup, corrida 1, quadros 3000–14000; `scripts/frame-stats.py`):

| Execução | Cache | FPS | p99 | Pior | >25 ms |
| --- | --- | --- | --- | --- | --- |
| `race-grand-prix-odwx3qkw` | jogo vazio (driver aquecido) | 59,95 | 17,74 | 47,4 ms | 17 |
| `xchoj6wg` / `oy047b4c` | aquecido, FIFO | 59,99 / 59,98 | 17,66 / 17,61 | 30,8 / 32,5 ms | 5 / 7 |
| `a8nu0oou` / `59bxbx65` | aquecido, FIFO_RELAXED | 59,99 / 60,00 | 17,66 / 17,62 | 29,4 / 30,1 ms | 4 / 3 |

Aqui a oscilação em corrida não se reproduz. Engasgos grandes ficam nas transições: fim da corrida, com 475–519 ms em `other` enquanto uma thread do jogo espera ~265 ms por um núcleo emulado ocupado por outra (`kernel.c` não tem preempção dentro do código guest), e carregamento de pista com centenas de compilações.

**Modo de apresentação (`toolchain/present_mode.py`, padrão).** O driver AMD no Windows não oferece MAILBOX, então o runtime usava FIFO sem registrar isso. Agora a ordem é MAILBOX → FIFO_RELAXED → FIFO, o modo aparece no log (`[vk] present mode …`) e `LARECOMP_VK_PRESENT=fifo|relaxed|immediate|mailbox` continua escolhendo. Na tabela, FIFO e FIFO_RELAXED medem igual, porque aqui quase nenhum quadro perde o prazo. **O ganho em máquinas que perdem o prazo com frequência não está comprovado.** `tests/test_present_mode.py` compila a escolha preparada (AMD sem MAILBOX, MAILBOX disponível, só FIFO, escolhas explícitas e recusas). Runtime recompilado com `--runtime-only`, candidato `6dde4ee3…`.

**Picos restantes em corrida (≤ 30 ms, cache aquecido).** Vêm principalmente do prefetch de shaders. Na primeira vez que um programa aparece *na sessão*, `scan_draw` espera a tradução Maxwell→GLSL dele no caminho do quadro (`job_run_or_wait(g_tq, …)`, um único tradutor), porque a chave do pipeline depende do texto traduzido. São 13–34 programas novos por janela, 3–7 ms cada. Isso se repete a cada sessão porque só SPIR-V e pipelines vão para o disco, não a tradução. Além disso, a varredura custa ~0,6–0,9 ms por quadro.

**Cache de traduções (`toolchain/translation_cache.py`, `runtime/mk8/graphics/translation_cache.c`, padrão; `MK8_TRANSLATION_CACHE=0` desliga).**
- **Onde atua:** as quatro traduções do backend Vulkan em `exec.c` (três estágios de programa e compute) passam por `mk8_translate_cached`. `translate.c` (que os testes compilam sozinho) e `ahead.c` ficam intactos.
- **Chave:** cobre tudo que `maxwell_translate` lê: cabeçalho e as palavras de código até onde a própria varredura de fim para (reproduzida), `ShaderKey`, globais do tradutor e o executável do runtime (tamanho e data). Variáveis de depuração que mudam a saída desviam o cache.
- **Formato:** um único `cache/xlate.pack`, aberto uma vez e indexado em memória. Cada registro tem um segundo hash da chave e um hash do conteúdo; um registro que não confere é traduzido de novo. Outro runtime começa um pack novo. Um final cortado (falha durante a escrita) encerra o índice ali e é sobrescrito.
- **Por que pack:** a primeira versão, com um arquivo por shader, custava 0,2–0,6 ms só para abrir no Windows (medido), quase o mesmo que traduzir. No pack, uma leitura custa ~0,04 ms, contra ~0,9 ms de tradução.
- **Ganho já na primeira sessão:** com o cache vazio, mais da metade das buscas já acerta, porque o mesmo shader era traduzido de novo para cada programa e chave.
- **Tamanho:** a corrida 1 gravou ~11 MB (615 traduções).

A/B no mesmo build (`cb567004…`), com o mesmo SPIR-V e os mesmos pipelines de `race-grand-prix-a_k0sjcc`, quadros 3000–14000:

| Execução | Prefetch > 5 ms | > 10 ms | Prefetch antes da corrida | Pior quadro | FPS |
| --- | --- | --- | --- | --- | --- |
| `x_caqan8` / `rj4yge6a`, desligado | 22 / 27 | 10 / 14 | 1.629 / 1.506 ms | 34,8 / 41,2 ms | 59,97 / 59,97 |
| `tnd1lp2e` / `7pfxb1qx`, ligado | 5 / 7 | 2 / 2 | 1.240 / 1.125 ms | 37,4 / 29,9 ms | 59,94 / 60,00 |

Os picos de prefetch caíram ~75–85% e o carregamento ficou ~0,3–0,4 s mais curto. A média já era 60 FPS. O pior quadro e a contagem acima de 17,5 ms variam entre execuções idênticas (127–295) e não são atribuídos à mudança. Captura do quadro 14200 com o cache ligado inspecionada: chegada, 3/3, imagem correta.

`tests/test_translation_cache.py` usa o tradutor real em vários processos sobre a mesma pasta: leitura igual campo a campo, bytes além do trecho lido, chave/código/global diferentes, registro danificado (segundo hash, texto GLSL e campo da `ShaderInfo`) nunca servido, final de lixo, runtime novo, `=0` e desvio de depuração. Sem a conferência do hash de conteúdo, o teste falha. Runtime recompilado com `--runtime-only`; 49 testes relacionados passaram. **Ainda não validado:** máquina mais fraca, em que a tradução pesa mais, e sessão com as 4 pistas.

Ao repetir as corridas, o disco C: caiu abaixo da reserva de 4 GiB: cada sessão copia ~650 MB de cache, e o próprio roteiro interrompeu uma execução. Foram removidas só as cópias `data/cache` das 15 sessões criadas nesta rodada (sem junções, sem jogo aberto); logs e capturas ficaram.

**Relatório de jogador (#8, 0.1.8, RTX 3060 notebook, 830 s):** média de 59,3 FPS em corrida, com 18 janelas abaixo de 57 FPS. Em 10 delas houve ≥ 10 compilações (até 759 na largada, cache frio). Num trecho de 8 s ficou travado em 30,0 FPS sem compilação, com espera pela GPU de 99–495 ms por janela, o que indica GPU no limite. O modo de apresentação não aparecia no log; numa NVIDIA ele provavelmente era MAILBOX. Faltam relatórios 0.2.x com a linha `[vk] present mode` e a GPU de quem vê a oscilação.

## VRAM em sessões longas — 14/11/2026

**Medição.** `race-grand-prix-ov14d8nd`: 180.000 quadros, 50 min, 3 GPs da Copa Cogumelo (12 corridas) no mesmo processo, `MK8_TRACE_VRAM=1`. Saída 0, sem `FATAL`. **Não há crescimento exponencial.**
- **1º GP:** o reservado da VMA sobe de 752 para 1.520 MB, o dobro, enquanto cada pista é vista pela primeira vez. No Gerenciador de Tarefas isso parece "exponencial".
- **Depois:** o uso fica entre ~900 e 1.100 MB. O reservado sobe devagar, 1.520 → 1.904 MB nos GPs 2 e 3, por fragmentação.
- **Cache de vértices:** subia sem parar, 31 → 130 MB, até o teto de 768 MB (`VC_BUDGET`). A cada carregamento os buffers do jogo mudam de endereço, e as faixas antigas só saíam ao atingir esse teto.
- **Alocações:** 4.056 → 10.160.
- **Texturas sem uso há mais de 1 minuto:** oscilam entre ~340 e 510 MB.

**Texturas retidas.** As maiores são alvos de renderização em tamanhos variáveis (38 tamanhos distintos na sessão, de 1454×818 a 1905×1071) criados sobre os **mesmos endereços**, `refs 2`, `finalized 0`. O jogo reaproveita a memória para alvos de outro tamanho e abandona os objetos antigos sem finalizá-los. No console isso não custa nada; aqui cada objeto tem imagem Vulkan própria.

**Liberação de imagens ociosas (`toolchain/texture_retire.py`, padrão; `MK8_TEXTURE_IDLE_S=<s>`, 60 por padrão, 0 desliga).**
- **Quando:** a cada ~10 s, na thread de tradução, logo depois da submissão do quadro.
- **O que sai:** imagens que nenhum uso tocou nos últimos 60 s e que se encaixam em um destes casos:
  - conteúdo vindo da memória guest (não escrito pela GPU): o próximo uso recria e recarrega a imagem, como o console lê essa memória;
  - alvo escrito pela GPU cujo endereço recebeu, depois do último uso, uma textura de outro formato: no console o conteúdo antigo também deixou de existir ali.
- **O que nunca sai:** imagem apresentada, com vídeo pendente ou envolvida numa cópia de profundidade adiada.
- **O que fica:** o registro do backend.

**Por que é seguro (auditoria dos 47 acessos diretos a `->backend`):**
- O passe de render, `copy_texture`, a amostragem e o memo por quadro passam antes por `vk_view`/`vk_tex` → `tex_backend`, cujo ramo "sem imagem" (`pool_release.py`) recria a imagem.
- `pass_layout`, as flags e os logs leem só metadados.
- Os aliases de cópia validam o handle.
- A sombra de profundidade recopia a cada submissão.
- Os descriptor sets são por submissão.
- A liberação esquece as views (incrementa `vk_view_gen`), invalida os snapshots daquela imagem e adia a destruição até a GPU terminar as submissões que podiam lê-la.
- O carimbo de uso passa a ser sempre registrado, não só com `MK8_TRACE_VRAM`, e o backend novo nasce carimbado.

**A/B no mesmo build** (`bccd7dce…`), GP completo com o cache `xh0dhyxh`:

| Execução | Reservado no fim | Pico em uso | Em uso nas corridas 2–4 | Ociosas > 1 min | FPS |
| --- | --- | --- | --- | --- | --- |
| `qa8ysx5_`, desligado | 1.776 MB | 1.249 MB | 731–869 MB | até 719 MB | 60 |
| `0so9vrpg`, padrão 60 s | 1.392 MB | 834 MB | 561–690 MB | até 237 MB | 60 |
| `xlgl6t9w`, estresse 10 s | 1.264 MB | 658 MB | 501–549 MB | até 180 MB | 60 |

Nas três execuções: saída 0, sem `FATAL`/exceção/perda de dispositivo e p99 de 17,4–17,6 ms em todas as corridas.
- **Estresse:** liberou 10.300 imagens, 2,3 GB somados com recriações; os alvos substituídos também foram liberados.
- **Capturas** (Sweet Sweet Canyon, Thwomp Ruins e a 5ª corrida no Estádio): imagem correta, sem textura preta ou faltando.
- **Custo:** todos os quadros acima de 100 ms continuam nas transições entre corridas. No modo padrão, algumas transições ganharam um quadro a mais de ~100–250 ms (16 quadros/3,4 s contra 13/2,9 s desligado), compatível com recriar texturas liberadas durante a corrida quando a tela volta. Para trocar VRAM por menos recriação, `MK8_TEXTURE_IDLE_S` pode ser maior.

**Teste:** `tests/test_texture_retire.py` extrai `mk8_retire_image` do `textures.c` preparado e cobre: textura da CPU ociosa liberada, recente mantida, alvo não substituído mantido, substituído depois do último uso liberado e antes mantido, apresentada, com vídeo ou com alias mantidas, um único fim de passe, snapshots esquecidos. Também confere o carimbo sempre ativo e a recriação vindo antes em `tex_backend`. `tests/test_pool_release.py` ganhou o campo novo e extrai só até o código novo.

**Não validado:** GPU de 4 GB ou integrada, onde o ganho importa mais; telas fora da corrida (menus, MKTV, multijogador); sessões de várias horas.

**Hipótese descartada.** A resolução variável não vem da medição de GPU. Com `MK8_TIMESTAMP_TOP_GPU=1` (início e fim medidos na GPU, em vez de misturar relógio do host e GPU), `race-grand-prix-a_yjfgwl` usou os mesmos ~6 tamanhos de alvo que o padrão (`x0sdgcp3`), com a mesma VRAM e 60 FPS. O padrão não muda.

**Cache de vértices por idade (`toolchain/vertex_cache_age.py`, padrão; `MK8_VCACHE_IDLE_S=<s>`, 60 por padrão, 0 desliga).**
- **Como funciona:** a cada ~10 s, `vc_flush` marca a submissão pendente e descarta as faixas sem uso desde a marca de ~60 s antes. O descarte passa por `vc_drop`, que só libera o buffer depois que a GPU termina as submissões que podiam lê-lo. A varredura para antes de encher a lista de descarte, para não esperar a GPU.
- **Medição** (GP completo `race-grand-prix-vunwgxoi`, contra `race-grand-prix-2avu_1go`): o cache ficou em ~21–26 MB em vez de subir até 98 MB, e as alocações caíram de ~8.350 para ~4.100. FPS de 59,99–60,00 nas quatro corridas, p99 de 17,5 ms, sem `FATAL`. A pista seguinte copia de novo só o que usa.
- **Teste:** `tests/test_vertex_cache_age.py` usa a tabela real, `vc_drop` e `vc_free_dead` do `exec.c` preparado. A entrada ociosa sai entre 60 e 70 s após o último uso, a usada fica, a da submissão pendente nunca sai, os buffers só são destruídos depois da GPU e `=0` desliga.

Runtime `--runtime-only`, candidato `ee1f252a…`.

**Folga de CPU na corrida.** `MK8_SAMPLE=6000:8`, `race-grand-prix-ofuel2rl`, a 60 FPS nesta máquina (Xeon E5-2666 v3 Haswell, 2,9 GHz, por núcleo parecido com uma i7-3770). A thread de tradução, com desenhos e driver AMD, usa 43% de um núcleo, ~7 ms por quadro; a principal do jogo, 31%; as demais, 26% e 18%. Uma CPU com metade do desempenho por núcleo ainda caberia em 60 FPS na corrida. O relato de 1 FPS (#7: GTX 1070 + i7-3770) não se explica por CPU e precisa do log dele. `LARECOMP_LOG_PACE` não serve para isso: o "ocupado" sai igual ao período, porque a espera do ritmo nessa thread não é contada como bloqueio.

## Congelamento ao cruzar a chegada: Yaz0 nativo e preempção de núcleo — 14/11/2026

**Sintoma.** No fim de toda corrida (e no primeiro carregamento), quadros de 475–564 ms só em `other`, com o log mostrando uma thread do jogo esperando ~260 ms por um núcleo emulado. O `kernel.c` fixado entrega o núcleo apenas em chamadas de kernel (`core_check` em `rt_svc`), sem preempção dentro do código guest.

**Duas inversões de prioridade:**
- **Núcleo 2:** um worker de prioridade 52 descompactava os arquivos da próxima tela em `f_7000a88a44`, que é o decodificador **Yaz0** do jogo (constante `Yaz0`, retornos -1/-2). São dois arquivos de ~92 MB por fim de corrida. Como código recompilado, com registradores em memória e acessos pelas macros guest, o laço levava ~0,5 s com o núcleo preso.
- **Núcleo 0:** um worker de prioridade 45 monta a próxima tela por ~0,5 s sem chamar o kernel, enquanto a thread principal (44) espera. `MK8_SAMPLE` na janela da transição não achou função dominante: é lógica de jogo espalhada.

**Yaz0 nativo (`toolchain/yaz0_native.py`, `runtime/mk8/support/yaz0.c`; `MK8_YAZ0_GUEST=1` volta ao laço guest).**
- **Patch:** uma linha antes do laço, na cópia de build de `main_230.c`, conferida por SHA-256 e com CRLF normalizado. O cabeçalho (magic e tamanho pelos helpers de ordem de bytes do próprio jogo, retornos -1/-2 e `size < 1`) continua no guest.
- **Laço nativo:** faz as mesmas leituras e escritas, na mesma ordem, inclusive o excesso da última cópia, e deixa x8–x13 e as flags como o guest deixava. `mk8_yaz0_loop` foi exportado pelo executável.
- **Medido:** 94.817 KB em 192 ms e 91.736 KB em 205 ms.
- **Efeito:** a espera no núcleo 2 sumiu dos logs. O congelamento visível continuou, porque vinha do núcleo 0.
- **Teste:** `tests/test_yaz0_native.py` extrai, no momento do teste, o laço do `main_230.c` gerado localmente (nada privado entra no repositório) e compara o laço do jogo com o nativo, junto de um decodificador independente em Python. Cobre literais, cópias curtas, longas e sobrepostas, e um tamanho menor que o fluxo. Com um erro de comprimento ou sem as flags, o teste falha.

**Preempção nas chamadas indiretas (`toolchain/core_preempt.py`, padrão; `MK8_NO_PREEMPT=1` desliga).**
- **Ponto de checagem:** `rt_dispatch`, por onde passa toda chamada indireta do guest (virtuais, ponteiros de função). Lê uma flag global, ligada só enquanto algum núcleo tem uma thread esperando com prioridade melhor que a do dono.
- **Caminho lento:** faz o mesmo que `rt_svc` (`core_check` sob `g_klock`), com `trylock` para nunca esperar pelo lock ali.
- **Por que é seguro:** continua uma thread por núcleo de cada vez. Uma thread de prioridade melhor tomar o núcleo numa chamada indireta é uma intercalação que o Horizon permite em qualquer instrução, e uma chamada guest já podia ceder o núcleo na próxima chamada de kernel.
- **Teste:** `tests/test_core_preempt.py` roda as funções reais de núcleo do `kernel.c` preparado com threads reais. A espera da thread de prioridade melhor cai para 0,0 ms (era ~220 ms), sem sobreposição no núcleo. Com prioridade igual ou desligado, espera o trabalho inteiro.

A/B no mesmo build (`b7180f73…`), cache `race-grand-prix-xh0dhyxh`, fim da corrida 1:

| Execução | Pior quadro na transição | Quadros > 50 ms (soma) | Espera de núcleo | Corrida 3000–14000: > 20 ms |
| --- | --- | --- | --- | --- |
| `yscjaxvn` / `par8c_om`, desligada | 533 / 564 ms | 1.458 / 1.464 ms | 262 / 264 ms | 30 / 38 |
| `5p3rtv2d` / `3c3pphsa`, ligada | 337 / 300 ms | 760 / 685 ms | nenhuma | 7 / 7 |

O congelamento caiu pela metade e os pequenos tropeços de 20 ms+ durante a corrida também diminuíram. A média continua em 60 FPS. A captura do quadro 15600 mostra a corrida 2 iniciada normalmente.

**Ainda resta:** ~190 ms de trabalho do jogo e o primeiro quadro da tela nova, ~300 ms, dos quais ~250 ms são tradução das listas e prefetch.

**GP completo com tudo ligado** (preempção, Yaz0 nativo e cache de traduções), `race-grand-prix-2avu_1go`, contra o GP anterior `race-grand-prix-xh0dhyxh`:
- **Estabilidade:** saída 0 em 1.086 s, sem `FATAL`/exceção e sem espera de núcleo registrada.
- **Yaz0:** 142 arquivos descompactados nativamente, 579 MB em 1,3 s.
- **Corridas:** 59,95–60,00 FPS e p99 17,56–17,59 ms nas quatro.
- **Transições:** antes, cada uma tinha três quadros de 294–614 ms, com 455–613 ms parados em `other`. Agora são um ou dois quadros de 202–375 ms, com no máximo 219 ms em `other`. Os quadros 15999/31999/47999 são capturas do próprio teste e ficam fora da comparação.

Runtime final `--runtime-only`, candidato `c9b9aaa4…`. Passaram 80 testes relacionados mais `test_native`, sem mudança em Rust. **Não validado:** máquina mais fraca, multijogador, áudio e controle manual durante as transições. `gameplay_verified` continua falso.

## Investigação ampliada: shaders, concorrência e medição — 10/11/2026

Aplicado `toolchain/shader_storage.py` pela preparação normal, com limites de substituição conferidos. As tabelas de programas (4.096 slots) e pipelines (8.192 slots) tinham sondagem sem limite: uma tabela cheia não terminava a busca de uma chave nova. Agora crescem antes de 75% de ocupação, preservam os ponteiros dos objetos e verificam overflow/alocação. Isso evita a saturação da busca; **não limita o consumo dos próprios shaders/pipelines nem implementa sua expulsão da GPU**.

Pedidos repetidos do mesmo pipeline enquanto o programa compila agora compartilham uma solicitação. Quando a tabela separada de pendências fica cheia, retorna NULL para o chamador liberar o candidato e deixar a construção para o draw, em vez de compilar um pipeline que não poderia ser recuperado. A disputa entre worker e execução inline agora decide quem executa sob o mutex da fila: não sobra um ponteiro retirado da fila, mas ainda passível de ser tomado e concluído por outra thread. Os testes de fila e duplicação falharam nas assertions esperadas ao desativar apenas esta adaptação em cópias temporárias; a saturação de pendências também reproduziu falha no código anterior.

O salvamento periódico inclui pipelines construídos antes de a thread de gravação iniciar. O teste de relógio simulado confirma gravações em 60, 120 e 310 segundos, respeitando o intervalo mínimo e o fim das rajadas. O analisador `scripts/frame-stats.py` aceita resíduos negativos de contabilidade assíncrona sem perder o quadro completo e informa linhas inválidas rejeitadas; totais nulos/não finitos não entram no FPS.

**Correção da evidência anterior:** o compilador com `-O1` define `NDEBUG`. Alguns testes nativos, inclusive os de descritores recém-adicionados, não restauravam `assert`; a execução anterior dos 39 testes não comprovava todas as verificações descritas abaixo. Adicionado `-UNDEBUG` aos comandos afetados e repetida a suíte. A fixture de descarte foi corrigida para aceitar invalidação de views por ponteiro mesmo após a imagem ser aposentada, como faz o código real, e passou a verificar explicitamente sete descartes únicos, sem handle nulo nem duplicação.

Validação atual: suíte ampliada com 46 testes, sem testes ignorados; inclui os 11 de descritores com assertions ativas, 20.000 entradas em cada tabela de shaders/pipelines com colisões, 20.000 pedidos repetidos, tabela de pendências cheia e disputa determinística entre threads. São executáveis nativos com fixtures sem GPU, mais verificações da preparação e do analisador. Compilação completa Windows: 212 unidades e link concluídos. Novo SHA-256 de `local/performance-validation/host/mk8drecomp.exe`: `4377658d6bcd5919b98e6267af04314759d0ad074e9fa72f5476a3d66a696172`. O executável é de desenvolvimento, sem biblioteca do jogo; não é um pacote jogável independente.

Nenhuma partida ou medição de VRAM/FPS foi executada nesta rodada. Permanecem pendentes a qualificação em GPU real, caches de pipelines ao reiniciar e retenção de listas durante sessões extensas. `MK8_RELEASE_POOL_TEXTURES` continua desligado por padrão e `gameplay_verified` continua falso. Usar o roteiro abaixo na outra máquina, incluindo uma execução com cache frio e outra com cache aquecido, mesma resolução e pistas; repetir por pelo menos uma hora, registrando transições e verificando se a memória estabiliza ou cresce a cada copa.

## Liberação de descritores e validação sem jogo — 10/11/2026

Implementadas nas fontes locais as correções de ownership encontradas na auditoria abaixo. `toolchain/descriptor_lifetime.py` é aplicado pela preparação normal do host; não exige ativar um experimento. Finalizar pools de texturas ou samplers zera o handle guest e libera sua referência, mantendo o objeto enquanto comandos gravados/copiados ou o executor ainda o utilizam. O prefetch empresta as referências, sem duplicá-las. A destruição das entradas ocorre na thread de tradução; os backends de textura continuam usando o descarte GPU adiado existente. O modo síncrono drena pools aposentados antes de executar novas submissões.

O histórico de cubemaps passou de 64 slots estáticos para registros por pool, removidos quando sua última referência acaba. Continua preservando o cubemap quando o jogo reutiliza o slot com uma textura 2D: a correção de iluminação não foi desligada. O reset agora aguarda a tradução antes de tocar no renderer, elimina gravações inacabadas, listas ativas/aposentadas e referências do executor, e libera pools antes de invalidar os backends. Os buffers de comandos são rastreados para que suas listas sem faixa de memória também participem desse descarte. Não se antecipa o prazo de 20.000 listas durante gameplay normal.

A revisão da integração encontrou duas referências ausentes adicionais: a apresentação enfileirada e `g_last_presented`, usado para reapresentar o último quadro. Ambas agora mantêm a textura até seu último uso; reapresentar a mesma textura retém antes de liberar. Corrigida também a leitura de `it->handles` antes de verificar se a alocação de `it` falhou. Tamanhos inválidos e falhas de alocação de pools/entradas interrompem com diagnóstico, sem retornar sucesso fictício. `MK8_TRACE_VRAM` agora informa pools vivos, finalizados ainda retidos, referências, descarte pendente e bytes de entradas no host; esse último contador não representa VRAM.

**Validação sem ROM/save:** suíte da área com 39 testes, incluindo 11 novos testes nativos de descritores. Cobrem pool finalizado atrás de apresentação bloqueada, destruição na thread correta, comandos copiados e estado persistente, prefetch sem referência extra, 130 pools simultâneos, 200 ciclos de criação/finalização de texturas e samplers, reutilização do endereço guest enquanto o pool anterior continua gravado, oito threads/80.000 pares de retain/release, reset das quatro categorias de listas, repetição de finalização/reset, apresentação enfileirada/repetida, modo síncrono e falhas de alocação injetadas. O teste de falha distingue o diagnóstico explícito de uma exceção por acesso nulo. A suíte também cobre aliases de imagens, orçamento de shaders, fences, pacing e salvamento do cache já existentes.

Compilação completa do host Windows concluída: 212 unidades e link, incluindo os consumidores da estrutura `NvnDescPool` modificada. Artefato local de validação: `local/performance-validation/host/mk8drecomp.exe`, SHA-256 `d1203d7b632579098ddd819ebdc8ab95aaa267aaa6eca6c40a38580d3f70db4d`. Usa o perfil de desenvolvimento e não contém a biblioteca recompilada do jogo; não é instalador nem substituição independente de uma instalação preparada. Upstream conferido pelo manifesto, sem alteração das fontes originais. Foram provisionados Python 3.12, compilador e dependências locais para esses testes; a limitação de ferramentas descrita na auditoria anterior foi superada. Nenhuma partida executada e nenhuma release publicada.

### Reproduzir e validar em outra máquina

1. Executar `scripts/setup-tools.ps1` para provisionar Python 3.12 e pacotes. Com `local/python/Scripts/python.exe`, executar `scripts/fetch-upstream.py smm2recomp`, `scripts/setup-native.py` e `scripts/setup-runtime-deps.py`, nesta ordem, para obter fontes fixadas, compilador e dependências gráficas. O setup de Python sozinho não instala os três.
2. Executar `local/python/Scripts/python.exe scripts/verify-graphics.py`. O comando verifica hashes do upstream e recusa sucesso com pré-requisitos ausentes ou testes ignorados. Não requer dados comerciais.
3. Na instalação de desenvolvimento com jogo já preparado, recompilar pelo caminho existente: `local/python/Scripts/python.exe toolchain/build.py --config <config.json> --local <pasta-de-dados> --runtime-only`. Usar os caminhos reais dessa instalação, sem substituir saves nem copiar DLLs/EXE isoladamente. A alteração de estruturas exige todos os consumidores do host recompilados, o que o cache de headers do pipeline invalida automaticamente.
4. Para a sessão de diagnóstico, iniciar pelo launcher com `LARECOMP_VK_PROF=1`, `MK8_FRAME_TIMES=1` e `MK8_TRACE_VRAM=1` no ambiente. Manter `MK8_RELEASE_POOL_TEXTURES` desligado e os demais padrões. Fazer três copas consecutivas no mesmo processo, visitar menus entre elas e testar retorno ao título/reinicialização. Conferir imagem continuamente, iluminação/reflexos, áudio, controle, cronômetro e save. Testar também Contra o Relógio e, separadamente, tela dividida/multiplayer se forem usados.
5. Guardar o `game.log` de cada comparação antes da rotação. Analisar janelas equivalentes com `python scripts/frame-stats.py <game.log> --from <primeiro-quadro> --to <último-quadro>`. Comparar mesma máquina, pistas, resolução e cópias do mesmo cache inicial. Separar primeira visita/repetição e excluir capturas. Registrar p95/p99, máximo, quadros acima de 33,4/50 ms e memória ativa/reservada/dedicada/compartilhada em cada transição. Encerrar o launcher e remover as variáveis de diagnóstico antes da medição final sem instrumentação.

**Limites:** estes testes comprovam os caminhos de liberação exercitados e a compilação, não ausência universal de vazamentos ou estabilidade visual. Pools que o jogo não finaliza e listas ainda referenciadas continuam vivos. A reserva/fragmentação da VMA, o custo de primeira compilação e os draws omitidos pelo orçamento de shaders permanecem investigações separadas; seus padrões não foram alterados sem evidência de corrida. A falha experimental de `MK8_RELEASE_POOL_TEXTURES` continua sem solução demonstrada. Ainda falta validar resets com GPU real, sessões prolongadas, múltiplos drivers, relógio, áudio e saves; `gameplay_verified=false`. Não há medição nova de FPS ou redução de VRAM nesta rodada.

## Auditoria de VRAM e engasgos — 10/11/2026

Revisão estática do checkout, sem executar o jogo. Esta cópia não contém `local/`, build, logs privados das sessões anteriores nem o compilador nativo configurado. As medições abaixo são evidências históricas deste documento, não novas medições. O fetch completo do upstream falhou ao renomear a pasta temporária (WinError 5); não se contornaram permissões. Os arquivos `objects.c`, `cmdbuf.c` e `vulkan/textures.c` do commit fixado `9dd1858fe8f4688ae5daa390c5e18d027300ada6` foram lidos remotamente, conferindo SHA-256 com o manifesto após normalização LF/CRLF. Nenhum runtime ou padrão foi alterado.

Achados, em ordem de investigação:

1. **Alta — finalização de pools de descritores sem liberação.** No upstream fixado, `runtime/nvn/objects.c:554–571`, `desc_pool_init` aloca o pool e suas entradas, mas `nvnTexturePoolFinalize` é vazio. Nenhuma adaptação em `toolchain`/`runtime/mk8` substitui essa finalização. `toolchain/texture_lifetime.py` acrescenta uma referência forte por entrada registrada; essa referência só cai quando o slot é sobrescrito. Finalizar um pool não libera suas entradas, referências ou registro. Isso deixa texturas e potencialmente imagens Vulkan vivas após a finalização do dono. É uma falha concreta de ciclo de vida; sua contribuição na corrida relatada ainda precisa de rastreio, pois a sessão histórica `ddpqpo1_` não registrou finalização de pool de descritores. Não confundir esse pool com `nvnMemoryPoolFinalize`, já tratado pelas correções anteriores.
2. **Alta — histórico de cubemaps sem descarte.** `toolchain/texture_pool.py:30–65` mantém tabelas para até 64 pools e uma referência por cubemap histórico. Não há remoção de pool, limpeza das tabelas ou hook de reset desse histórico. Trocar o slot por uma textura 2D preserva deliberadamente o cubemap para evitar a cintilação já diagnosticada; isso também prolonga sua vida. Depois de 64 pools distintos com histórico, criar outro histórico falha silenciosamente. Os testes atuais cobrem substituição do slot, mas não finalização/reset nem saturação. A correção precisa preservar as referências consumidas pela tradução assíncrona; desativar o histórico indiscriminadamente reintroduz a falha de iluminação.
3. **Média — descarte de comandos por contagem, não por conclusão de uso.** `cmdbuf.c:63–88` conserva listas aposentadas por mais de 20.000 novas listas, e `texture_lifetime.py` preserva esse mecanismo. `runtime/mk8/graphics/command_texture_refs.inc` só libera suas texturas quando a lista é descartada. Isso pode manter recursos após voltar ao menu se a produção de listas diminui; o limite é de listas, não de bytes. É retenção potencial, não prova de vazamento ilimitado. Antes de substituir o prazo, rastrear o último uso por comandos reutilizáveis, tickets da tradução e conclusão GPU; simplesmente reduzir 20.000 não prova segurança.
4. **Alta para fidelidade visual — o orçamento de shaders omite draws.** `toolchain/shader_budget.py:43–100` usa 4 ms por quadro por padrão e retorna sem o draw quando a compilação não ficou pronta. Pode explicar objetos/efeitos que somem momentaneamente mesmo com 60 FPS. A elegibilidade usa `TexBackend.scalable` como aproximação de alvo redesenhado a cada quadro; essa propriedade não prova que o conteúdo seja descartável. Outros alvos e compute continuam esperando completamente. Portanto, 4 ms não é limite de duração do quadro nem elimina pausas de compilação. Evidência histórica separada: Water Park teve 343 ms esperando shader; repetições com cache reduziram esses picos.
5. **Média — reserva da VMA não é limite de VRAM.** `toolchain/host.py:243` prefere blocos de 128 MiB, sem estabelecer orçamento total. No GP histórico completo `dka1cgd3`, o heap 0 terminou no menu com 1.648 MiB reservados e 923 MiB ativos. Há reserva excedente e recursos ainda ativos; os números não demonstram, isoladamente, vazamento nem esgotamento da GPU. `toolchain/vram_trace.py` esclarece que a estimativa VMA não usa `VK_EXT_memory_budget`; memória compartilhada também inclui o heap guest importado. Faltam dados para atribuir os engasgos tardios especificamente a pressão/residência de VRAM.
6. **Risco já demonstrado — descarte agressivo não resolveu a sessão longa.** `toolchain/pool_release.py` mantém `MK8_RELEASE_POOL_TEXTURES` desligado por padrão. O comparativo histórico elevou o pico reservado de 2.272 para 2.528 MiB e, na quarta pista, apresentou 50,91 contra 59,52 FPS, com aumento de `SyncWait` mesmo sem novas compilações. Não promover essa opção como solução para VRAM. A causa dessa regressão continua aberta.

Próxima validação: instrumentar criação/finalização e referências por pool (descritores, histórico, comandos e dono guest), bytes de imagens e descarte pendente, junto dos frametimes e tempos de shaders/prefetch/SyncWait. Repetir a mesma copa pelo menos três vezes no mesmo processo, registrando entrada/saída de pista e menu; usar o mesmo cache inicial nas comparações. Separar primeira visita de repetição, capturas de janelas cronometradas e memória ativa de reservada/dedicada/compartilhada. Priorizar a correção de ownership dos pools antes de qualquer expulsão por idade. Validar finalização com trabalho ainda na fila, múltiplos aliases, reset e mais de 64 ciclos de pool. Não há correção de performance validada nem nova qualificação de gameplay nesta auditoria.


### Compiladores em paralelo no Linux (Steam Deck)

`native.default_workers` usava no Linux metade das threads (até 8): 4 compiladores num Steam Deck (4 núcleos, 8 threads), enquanto o Windows usa todas as threads menos duas, limitadas pela memória livre (320 MiB por compilador, 1 GiB reservado). O Linux agora segue a mesma regra, com o `MemAvailable` de `/proc/meminfo`: 6 compiladores no Deck com ~11 GB livres; sem `/proc/meminfo`, a metade de antes. `MK8_NATIVE_JOBS` continua forçando. O ganho de tempo ainda não foi medido num Deck.

## Guest compilado em -O2 — 2026-12

Módulos guest gerados agora compilam em `-O2` (antes `-O1`; ainda limitados ao alvo portátil `x86-64-v2`, sem AVX). Corridas curtas de GP com PROF (segmento de corrida, envs do wrapper) vs baseline `-O1`: exec 6,88 → 6,40–7,42 ms/quadro em três corridas, medianas de janela de corrida 55,7–56,5 vs 54,7 fps, 0 FATAL — dentro do ruído entre corridas, sem dano observado; tempo de compilação do guest cresce ~18%. Mantido pela direção consistentemente não-negativa, que tende a valer mais sob carga de split-screen.

## Harness de corrida: copa 200cc completa automatizada — 2026-12

`scripts/test-race.py grand-prix --full-cup` reproduz o fluxo de menus do Grand Prix 200cc verificado pelo usuário (título → 1P → Grand Prix → 4xDOWN por 50/100/150/espelho até 200cc → confirmar classe/personagem/kart/copa) e segura A para acelerar e avançar os resultados, cobrindo as quatro corridas (janela de 46.000 frames, replays rp00–rp03 salvos por sessão). A mesma mudança remove o DOWN pré-menu que selecionava 2P por engano em boots rápidos e adiciona a captura de input ao vivo (`toolchain/input_capture.py` + `scripts/input-capture.py`, formato de replay `LARECOMP_INPUT`) para derivar novas receitas de sessões jogadas.

O conversor aceita tanto `0` quanto `0x0` ao soltar um botão. Use `python scripts/input-capture.py game.log --chunk 119` para separar os blocos de um botão mantido pressionado por um quadro de pausa. O conversor rejeita blocos de tamanho não positivo e sequências maiores que o limite do runtime. Os limites explícitos de quadros e tempo têm prioridade sobre os padrões da copa completa.

| Build | p50 | p10 | min | >33ms | >50ms | FATAL | modo 30fps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| +copa 200cc completa, receita verificada pelo usuário (388 janelas) | 60,0 | 56,6 | 37,4 | — | — (pico dentro do ruído) | 0 | 0 (4 corridas, replays rp00-rp03 salvos na sessão; paridade por captura) |

## Primeiro PC fraco de teste: notebook com Intel UHD 620 — 2026-12-13

Primeiros testes num notebook de 2 núcleos: Core i3-10110U (2 núcleos, 4 threads), Intel UHD Graphics 620 (driver Intel 31.0.101.2145, Vulkan 1.3.215; o driver antigo do fabricante foi trocado), 12 GB de RAM, 6051 MB compartilhados com a GPU, janela de 1280x720. Cache de shaders frio em todas as execuções, `scripts/test-race.py`.

A revisão das mudanças de desempenho integradas encontrou e corrigiu estes problemas, cada um com um teste que falha sem a correção:
- `shader_budget.py`: um draw pulado por causa do programa é pulado antes do `begin_pass`, então um alvo novo cujos primeiros draws esperavam programas nunca era limpo, e a memória que sobrou do driver aparecia na tela. Neste PC o primeiro quadro do sobrevoo da pista mostrou listras azuis e magenta em 2 de 5 entradas no Mario Kart Stadium. Agora um alvo precisa ter tido um passo (`TexBackend.mk8_begun`) antes que seus draws possam ser pulados. Depois da correção: 0 de 11 entradas corrompidas, e o pior quadro da entrada ficou entre 0,8 e 1,3 s.
- `tex_dynamic.py`: o backstop de 600 quadros nunca chegava a vencer. Cada amostra igual zerava a referência, então uma textura cujos bytes amostrados não mudavam nunca mais recebia hash completo. Agora o pulo só adia a próxima checagem periódica.
- `present_barrier.py`: a transição de layout da imagem adquirida tinha estágio de origem `NONE`, então não ficava ordenada depois da espera do semáforo do acquire (`COLOR_ATTACHMENT_OUTPUT`). Agora usa esse estágio. A checagem sem lock de `dp.pending` é uma leitura com acquire.
- `prog_memo.py`: o memo devolvia o programa anterior quando `nvnProgramSetShaders` reaproveitava o objeto de programa. Agora compara os endereços de código dos estágios.
- `rgba_upload.py`: a cópia do quadro de vídeo rodava dentro do `pending_lock`, que a thread de render usa. Agora roda fora dele.

Copa do Cogumelo completa em 200cc (`--full-cup`; o limite de 850 s acabou uma vez neste PC, no Sweet Sweet Canyon, e o padrão agora é 1500 s): 4 corridas em 818 s, todas as pistas desenhadas corretamente, 0 FATAL.

| Execução | p50 | p10 | mín | >33 ms | >50 ms | pior | FATAL |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Copa completa, resolução dinâmica (378 janelas) | 59,9 | 50,6 | 10,3 | 46 | 24 | 4.661 ms (entrada de pista, cache frio) | 0 |

Por pista (`[mk8:perf]`): Mario Kart Stadium 56,0 fps de média (velocidade do jogo 93%), Water Park 57,3 (96%), Sweet Sweet Canyon 58,1 (97%). Primeiras visitas com cache frio travam 4 a 6 s na entrada da pista.

Resolução, Mario Kart Stadium, quadros 3000 a 9000:

| Resolução | Média | p10 | Espera da thread de render pela GPU a cada 2 s |
| --- | --- | --- | --- |
| 100% (720p) | 31,8 | 27,8 | 1.400 ms |
| Dinâmica (termina em 50%) | 56,0 | 47,9 | 665 ms |
| 50% | 56,1 | 49,0 | 628 ms |

Quem limita este PC é a GPU. A resolução dinâmica, padrão nas GPUs integradas, faz o certo aqui. Ela só enxerga o tempo de quadro: o caminho Vulkan não passa tempo de GPU para o `output_scale`.

Testado e descartado: importar o heap do jogo aqui. O heap compartilhado fica 200 MB abaixo do limite de 6,25 GB, mesmo com a importação limitada a 1 GB. Com 1 GB importado, a tela de título rodou a 22 fps (60 sem). O driver Intel do Windows lida mal com memória importada, então GPUs Intel integradas com 16 GB de RAM ou mais, que passam do limite, podem ficar mais lentas com a importação.

Pendente para esta classe de PC:
1. Sem a importação, um draw que lê vértices escritos por um dispatch de compute espera a GPU na CPU: cerca de 60.000 esperas por corrida e 550 a 660 ms de espera a cada 2 s. Isso limita as execuções em 50% a cerca de 56 fps. Um buffer no lado da GPU para saída de compute lida como vértice eliminaria essas esperas.
2. Testar a importação do heap em outra iGPU Intel com 16 GB ou mais, e deixá-la desligada na Intel no Windows se for igualmente lenta lá.
3. Entradas de pista com cache frio (4 a 6 s): pré-aquecer pipelines (`MK8_PIPELINE_WARM`) ou distribuir um cache para CPUs de 2 núcleos.
4. Timestamps de GPU para a resolução dinâmica no Vulkan, para ela não baixar a resolução quando o limite é a CPU.
5. 0,8 a 1,3 GB enviados a cada 2 s pelas cópias por draw dos storage buffers.

## Resultados de compute na GPU sem importar o heap — 2026-12-13

GPUs integradas com pouca memória compartilhada não importam o heap do jogo (`toolchain/shared_vram.py`). Nesses PCs um dispatch de compute não tinha caminho até a memória do jogo: o `gfast_prepare` retornava antes de preencher a tabela de endereços, leituras e escritas iam para o buffer de zeros de 4 KB ligado no lugar do heap, e os resultados se perdiam. Mesmo assim, todo draw cujo intervalo de vértices ou índices dividia uma página de 64 KB com os storage buffers do dispatch esperava esse dispatch na CPU. No notebook com Intel UHD 620 (i3-10110U) isso dava uma espera por dispatch, cerca de 225.000 esperas por copa 200cc.

`toolchain/compute_gpu.py` (ligado por padrão sem a importação, `MK8_CW_GPU=0` volta ao caminho antigo):
- O dispatch recebe a mesma tabela de endereços que teria com a importação, sobre uma cópia dos seus storage buffers na memória transitória. Os trechos que dispatches anteriores ainda detêm são copiados na GPU, então uma cadeia de dispatches vê os resultados uns dos outros. Depois de um dispatch que escreve, cada intervalo vira um resultado vivo (intervalo do jogo, buffer e offset, submissão).
- Um stream de vértices ou um intervalo de índices de 16/32 bits contido no resultado vivo mais novo que o sobrepõe liga esse buffer direto. Uma leitura que não sobrepõe nenhum resultado vivo não espera (intervalos de bytes em vez de páginas de 64 KB). Uma sobreposição parcial espera como antes.
- O resultado volta para a memória do jogo quando sua submissão termina: depois de cada espera pela GPU (SyncWait, flushes e report values usam `vk_wait_seq`), depois de cada submit e antes de o anel transitório reutilizar o chunk. Um resultado ligado segura o chunk até os draws que o leem terminarem.
- Storage buffers fora do heap ou acima de 8 MB, ou mais de 16 intervalos, ficam no caminho antigo e fazem toda leitura esperar até o próximo flush. Com o heap importado nada muda.

Imagem: as capturas do sobrevoo e da contagem (quadros 1500 a 3000) batem pixel a pixel com o caminho antigo até o quadro 2100. Depois, só diferem onde a própria corrida diverge entre execuções (posições, itens), como acontece entre duas execuções do caminho antigo. O clarão branco na largada aparece nos dois modos, no quadro 2400 ou 2430 conforme a execução. As quatro pistas da copa aparecem corretas.

Medido no mesmo notebook **na bateria** (CPU a 2,1 de 2,6 GHz), por isso mais lento que as execuções na tomada da seção do PC fraco. Só linhas da mesma sessão são comparáveis. A copa do caminho antigo rodou depois, com menos bateria.

| Execução | Média | p10 | Espera da thread de render pela GPU a cada 2 s | Esperas de compute |
| --- | --- | --- | --- | --- |
| Mario Kart Stadium, 50%, quadros 3000–9000, `MK8_CW_GPU=1` | 36,9 | 28,7 | 420 ms | 182 |
| Igual, `MK8_CW_GPU=0` | 31,3 | 24,3 | 623 ms | 29.999 |
| Copa completa, resolução dinâmica, `MK8_CW_GPU=1` (653 janelas) | 32,7 | 25,2 | 572 ms | 1.876 |
| Copa completa, resolução dinâmica, `MK8_CW_GPU=0` (685 janelas) | 31,1 | 22,9 | 654 ms | 224.999 |

As esperas por resultados de compute caem 99%. No profiler, as checagens de compute antes dos draws levam 25 a 56 ms a cada 2 s em vez de 300 a 450 ms. As duas copas tiveram 0 FATAL. O 0,1% low foi 8 fps com o caminho novo e 11 com o antigo, e os quadros acima de 50 ms foram 1.076 contra 1.026. Quem limita este PC continua sendo a GPU. Repetir a copa na tomada para medir o ganho em regime.

Contadores (`[mk8] compute results on the GPU:` a cada 3000 dispatches), copa completa: 216.000 dispatches, 1,5 GB copiados na entrada, 771.754 cópias na GPU a partir de resultados anteriores, 657.163 ligações de vértice/índice, 1,4 GB devolvidos, 0 dispatches no caminho antigo.

Os storage buffers dos estágios de draw continuam copiados por draw da memória do jogo (`gfx_gmap`): um resultado vivo ali só é visto depois de devolvido. O contador dessas leituras ficou em 0 nestas execuções.

## Entrada de pista no notebook com Intel UHD 620: cache de pipelines frio vs quente — 2026-12-14

Cinco copas 200cc completas (`scripts/test-race.py grand-prix --full-cup`, na tomada, resolução dinâmica, com os resultados de compute na GPU). O harness de corrida começa cada execução com `data/cache` vazio, então as entradas de pista de 4–6 s medidas em 2026-12-13 eram todas primeiras visitas. `--cache-from` reaproveitou o cache da execução fria nas quentes. `MK8_PIPELINE_WARM=1` acrescenta o replay dos pipelines gravados.

| Execução | Cache | Replay | Pior quadro por pista (Estádio / Water Park / Sweet Sweet Canyon / Thwomp Ruins) | p10 | Draws pulados |
|---|---|---|---|---|---|
| `2zxgcv61` | frio | gravando | 1077 / 902 / 597 / 591 ms | 53,5 | 129.123 |
| `zdic6reg` | quente | — | 440 / 208 / 393 / — ms | 43,5 | 5.891 |
| `5bcffl50` | quente | ligado | 434 / 202 / 240 / 323 ms | 48,3 | 7.180 |
| `dj6flszd` | quente | ligado, prioridade mínima | 348 / 447 / 432 / 277 ms | 45,8 | 4.802 |
| `5von3kmv` | quente | — | 520 / 226 / 219 / 330 ms | 46,0 | 6.127 |

`zdic6reg` registrou só três pistas no log. Todas as execuções tiveram 0 FATAL.

- **O cache em disco já tira a maior parte da travada de entrada.** O pior quadro de cada pista cai de 600–1080 ms para 200–520 ms, e a primeira janela do Estádio sobe de 26 para 42–47 FPS. O jogador encontra o caso frio uma vez por pista, e de novo depois de atualizar o driver.
- **O replay não traz ganho mensurável sobre um cache quente**, mesmo com a thread em prioridade mínima, então continua opcional. No Windows essa thread rodava em prioridade normal ao lado das threads do jogo (só o Linux a reduzia). `toolchain/pipeline_warm.py` agora usa `THREAD_PRIORITY_LOWEST` ali.
- **A execução fria tem o melhor p10 porque desenha menos.** Enquanto faltam pipelines, o orçamento de shaders pula esses draws: 129.123 pulados contra cerca de 6.000 com cache quente. Todas as execuções ficam no piso da resolução dinâmica (0,50) durante as corridas, então esta GPU continua sendo o limite com a cena completa.
- **O que sobra na entrada com cache quente** (200–520 ms, 2–3 quadros por pista durante o sobrevoo de abertura): criação de pipelines para alvos não escaláveis (mapas de sombra, cube maps), que espera inteira de propósito (`toolchain/prefetch_nowait.py`), mais 175–290 MB de uploads nos mesmos 2 s.

## Onde o quadro gasta tempo no notebook com Intel UHD 620, e o cache de vértices sem importação — 2026-12-14

**A resolução não é a alavanca principal aqui.** A janela de teste é 1280x720, e `output_scale.c` arredonda a escala para baixo em múltiplos de 0,2 (o menor passo que mantém todos os alvos de renderização em pixels inteiros). Nessa janela, Match display renderiza a 0,6 (1152x648), e a Dinâmica no piso de 0,50 renderiza a 0,2 (384x216, muito borrado). Em tela cheia 1920x1080, o piso é 0,4. Mario Kart Stadium, cache quente, `LARECOMP_SCALE` fixo, quadros 3000–9000:

| Escala | Tamanho | Média | p10 |
|---|---|---|---|
| 0,2 | 384x216 | 57,3 | 51,3 |
| 0,4 | 768x432 | 51,6 | 44,8 |
| 0,6 | 1152x648 | 40,0 | 34,8 |

**A GPU fica ocupada menos da metade do tempo.** `LARECOMP_VK_PROF=1` em 0,4, a cada 2 s: trabalho de GPU ~900 ms, thread de renderização ~1100–1200 ms (cópias de vértices/índices ~240 ms disso), `SyncWait` 430–540 ms, 1,1–1,2 GB enviados. Um quadro perfilado (`LARECOMP_GPUPROF_AT`) levou 13,7 ms de GPU, 40% num único draw de tela cheia num passo com 5 alvos. CPU e GPU dividem o limite de 15 W e a mesma memória, então cópias na CPU também custam clock e banda da GPU. `MK8_ASYNC_AHEAD=2` e `MK8_OCCL_STALE=1` não mudaram nada além do ruído (49,7 / 50,5 / 50,4 FPS).

**Cache de vértices sem importar o heap** (`toolchain/vcache_staged.py`, ligado por padrão, `MK8_VCACHE_STAGED=0` volta às cópias por draw). Sem a importação, cada draw copiava seus vértices e índices para o anel de upload. O cache de vértices na GPU, que atualiza só as páginas que a CPU escreveu (rastreamento de escrita do sistema), precisava da importação apenas como origem da cópia. Agora ele copia as páginas escritas da memória do jogo pelo anel de upload. As proteções continuam as mesmas: marcação de páginas lidas pela GPU, páginas escritas por shaders de armazenamento nunca entram no cache, resultados de compute na GPU são verificados antes.

| Stadium, 0,4, a cada 2 s | Cópias por draw | Cache de vértices |
|---|---|---|
| Média / p10 | 51,0 / 44,1 | 54,7 / 46,8 |
| Enviado | 1.167 MB | 63 MB |
| Tempo de CPU em vértices/índices | 240 ms | 68 ms |

O cache guarda 23 MB e atualiza 3–10 MB a cada 2 s. Copa 200cc completa, cache quente, resolução dinâmica (`x9wwmvfg` contra as copas quentes `5von3kmv` e `zdic6reg` do mesmo dia):

| | Antes | Cache de vértices |
|---|---|---|
| p50 / p10 | 57,7 / 46,0 e 57,1 / 43,5 | 60,0 / 50,4 |
| Enviado a cada 2 s | 979–1.059 MB | 84 MB |
| Quadros acima de 50 ms (4 pistas) | 134 e 180 | 31 |
| Velocidade do jogo por pista | 88–93% | 92–98% |

0 FATAL, e as capturas das quatro pistas estão corretas. Um teste nativo (`tests/test_vcache_staged.py`) verifica que o primeiro uso copia a faixa inteira, uma página reescrita copia só ela com os bytes novos, nada escrito não copia nada, e páginas escritas pela GPU ficam fora do cache.

**Continuação: o "draw de 40%" era GPU ociosa** (`toolchain/gpuprof_idle.py`). As linhas do perfil iam até a próxima marca, e nenhuma marca fechava um envio, então o último passo de cada envio absorvia a espera pelo seguinte. Com uma marca no fim de cada envio, os quadros 6000 e 7500 em 0,4 mostram 8,3 ms de trabalho de GPU cada (3,4 ms ociosos num deles); o passo mais caro é o de geometria principal, com 1,4–1,7 ms, e nenhum draw isolado se destaca.

Escalas fixas de novo, com o cache de vértices (Estádio, quadros 3000–9000):

| Escala | Tamanho | Antes do cache | Com o cache |
|---|---|---|---|
| 0,2 | 384x216 | 57,3 / p10 51,3 | 59,5 / p10 57,9 |
| 0,3 | 576x324 | — | 57,4 / p10 52,2 |
| 0,4 | 768x432 | 51,6 / 44,8 | 56,1 / 51,7 |
| 0,6 | 1152x648 | 40,0 / 34,8 | 45,2 / 41,0 |

0,3 não é múltiplo de 0,2 (forçado com `LARECOMP_SCALE`); as capturas do Estádio não mostram emendas transparentes em volta dos karts, mas só uma pista foi verificada.

**Barreiras e threads (mesmo dia).** Pular a barreira completa no início de cada passo (build descartável, sem commit) deixou o FPS igual em 0,4 (56,1 contra 56,0), enquanto a espera pela GPU caiu de 594 para 404 ms a cada 2 s: as barreiras não são o limite. CPU por thread durante a corrida (amostra de 10 s): as quatro threads mais ocupadas usam 56%, 49%, 30% e 19% de um núcleo (165% no total, em 2 núcleos / 4 threads). Nenhuma thread está saturada: o quadro é limitado por latência. O jogo espera a cerca do quadro anterior (`SyncWait`), e esse quadro ainda precisa passar pela thread de tradução (~8–9 ms de CPU) e depois pela GPU (~8 ms). A alavanca que sobra é o tempo de CPU da thread de renderização por draw (`draw` ~900 ms a cada 2 s, ~300 ms disso fora das categorias medidas, provavelmente na gravação de comandos do driver) e enviar mais cedo o trabalho de cada quadro.

**CPU por draw na thread de renderização (mesmo dia).** Um build descartável mediu as partes de `draw_()` que o perfil não nomeava: viewport e checagens de composição ~20 ms, ligação de descritores ~33 ms e as chamadas de draw ~58 ms a cada 2 s (de ~730 ms de `draw`). Um profiler por amostragem nas duas threads mais ocupadas (20 s no meio da corrida, com símbolos PDB) não achou ponto quente. A thread de renderização passa ~52% do tempo esperando trabalho, ~28% no nosso código espalhado por muitas funções (nenhuma acima de 5%: `draw_` 4,7%, `pipe_key_cached` 2,6%, `stage_set` 2,2%) e ~13% no driver da Intel. A thread do jogo roda código do jogo 28% do tempo e espera 55%: metade na cerca da GPU (`SyncWait`), metade nas próprias threads auxiliares. Acelerar a tradução encurtaria a cadeia em poucos milissegundos no máximo, e nenhuma mudança isolada chega lá. A alavanca que sobra é qual cerca o jogo espera e quão cedo esse envio chega à GPU.

**O que o jogo espera, e o orçamento de energia (mesmo dia).** Medir o `nvnSyncWait` (build descartável) mostrou o jogo esperando, uma vez por quadro, a cerca enfileirada junto com o present anterior. Nos trechos lentos essa espera começa ~10 ms depois do present e dura ~10 ms: ~3 ms até a tradução chegar à cerca e ~6,5 ms de GPU. Cada quadro sai em dois envios grandes de ~440 draws, mais alguns pequenos. Enviar no início de um passo quando havia 100 draws pendentes (`MK8_SUBMIT_DRAWS`, sem commit) reduziu a espera de ~600 para ~450 ms a cada 2 s, mas não o FPS: 54,4 em três corridas contra 54,3 sem a mudança. A CPU explica por quê. O i3 roda a ~3,1 GHz com o jogo fechado, mas a ~1,75 GHz durante a corrida (83% do clock base de 2,1 GHz), porque os 15 W são divididos com a GPU. Tirar trabalho do caminho crítico só muda a energia de lugar, e por isso uma resolução menor ajuda mesmo onde a GPU não é o limite. Nesta máquina, os ganhos que restam vêm de fazer menos trabalho no total (CPU e GPU), não de sobrepô-lo melhor. Num desktop com orçamentos de energia separados, a mesma sobreposição pode compensar.

**Plano de energia do Windows (mesmo dia).** Com o plano Desempenho Máximo no lugar do plano personalizado da máquina, a CPU rodou a ~2,2 GHz no meio da corrida em vez de ~1,75 GHz, mas o FPS quase não mudou: 55,2 / p10 49,3 e 55,2 / 49,5, contra 54,9 / 47,8 na média de quatro corridas com o plano personalizado (53,5–56,7). A GPU toma a energia de volta. O plano personalizado foi restaurado em seguida.

## 1080p nativo no notebook com Intel UHD 620 — 2026-12-14

Copa Grand Prix completa com a janela e a renderização nos tamanhos do próprio jogo (`LARECOMP_WINDOW=1920x1080`, `LARECOMP_SCALE=1`; o 3D é desenhado em 1440x810 e composto em 1920x1080, como no console), com cache de pipelines aquecido em corridas na escala 0,4. Imagens corretas nas quatro pistas, 0 erros.

| Pista | FPS médio (velocidade do jogo) | 1% low | quadros acima de 50 ms |
|---|---|---|---|
| Menus | 28,6 (48%) | 14 | 129 |
| Mario Kart Stadium | 30,5 (51%) | 15 | 755 |
| Water Park | 36,3 (60%) | 27 | 14 |
| Sweet Sweet Canyon | 34,6 (58%) | 27 | 12 |

A lógica do jogo avança uma vez por quadro, então a corrida roda a cerca de metade da velocidade. Nesse tamanho, a GPU é o limite: 21,7 ms de trabalho de GPU por quadro (quadro 7000, Stadium). O passo de geometria principal leva 4,6 ms, o G-buffer 2,4 ms e dois passos de pós-processamento em tela cheia a 1440x810 2,1 e 1,4 ms. A composição final em 1080p leva 2,6 ms e as cópias de feedback (um alvo lido enquanto é desenhado) 2,0 ms. A GPU fica ociosa 4,1 ms entre envios. As quedas do Stadium vieram de pipelines ausentes do cache da escala 0,4: 5–19 compilações a cada 2 s, com draws pulados e quadros de 80–160 ms.

- Tirar a barreira completa do início de cada passo (build descartável) corrompeu a imagem em blocos pretos neste driver: essas barreiras são obrigatórias.
- Enviar no início de um passo quando há 100 draws pendentes (`toolchain/early_submit.py`, `MK8_SUBMIT_DRAWS=100`; removido no merge do #314, cujo `chunk_submit` agora é dono do `MK8_SUBMIT_DRAWS`) deu 32,4 e 32,8 FPS no Stadium contra 30,2 e 31,1 em corridas curtas, mas a copa inteira ficou em 33,3 contra 33,9 FPS ponderados (Stadium 32,9, Water Park 33,9, Sweet Sweet Canyon 33,2). Fica como opção, para máquinas cuja GPU não divide energia com a CPU.

**Custos dos shaders traduzidos em 1080p (mesmo dia).** Builds descartáveis, Stadium nos quadros 3000–9000, corridas-base entre 30,2 e 34,1 FPS. Desligar o `robustBufferAccess` deu 34,7 contra 34,1: sem custo mensurável, então continua ligado (o `robustImageAccess` já vinha desligado por padrão). Ler a profundidade presa ao passo direto na imagem, sem copiá-la, quando o draw não escreve profundidade: 38,2 e 39,4 FPS contra 33,0, com ~35% menos cópias de feedback. Mas uma captura saiu com faixas de cor errada na tela inteira. O Vulkan só define essa leitura com a extensão `VK_EXT_attachment_feedback_loop_layout`, que o driver da Intel deste notebook (Vulkan 1.3.215) não oferece. Não foi mantido. As cópias de profundidade valem ~4–5 ms por quadro aqui, então um driver com a extensão, ou um jeito válido de evitar a cópia, é a maior alavanca encontrada em 1080p.

**Cópias de feedback mantidas em limpezas e dispatches que não as tocam (mesmo dia).** Um rastreio de quadro em 1080p mostrou a profundidade principal de 1440x810 sendo copiada de novo depois de um compute dispatch, de uma limpeza de profundidade de outro alvo e de uma limpeza de cor: cada um desses eventos invalidava todas as cópias. `toolchain/snapshot_precise.py` invalida só a cópia da textura limpa, e mantém as cópias de profundidade durante dispatches (formatos de profundidade não podem ser imagens de armazenamento). Cópias e uploads para texturas continuam invalidando todas; `MK8_SNAP_PRECISE=0` volta ao comportamento antigo. Stadium nos quadros 3000–9000: 38,7 e 38,0 FPS contra 35,1 e 34,6 sem a mudança, p10 34,5 / 32,8 contra 31,4 / 30,9, ~40% menos cópias de feedback, imagens idênticas. Copa inteira em 1080p contra a corrida anterior: Stadium 38,3 FPS (1% low 31, 12 quadros acima de 50 ms) contra 30,5 (15, 755); Water Park 37,7 contra 36,3; Sweet Sweet Canyon 37,9 contra 34,6. Velocidade do jogo 63–64% contra 51–60%, 0 erros, todas as capturas corretas.

**Próximas alavancas em 1080p medidas, sem ganho (mesmo dia).** Com a mudança das cópias, um quadro perfilado do Stadium (`local/race-grand-prix-_1v4c20m`, quadro 7000) levou 17,2 ms de trabalho de GPU e 17,3 ms de GPU ociosa: a GPU deixou de ser o limite. A cada 2 s a thread de renderização gasta ~1000 ms e `SyncWait` ~850 ms (cerca de 12 ms por quadro), e a renderização condicional espera ~270 ms. Ler os contadores de oclusão com uma submissão de atraso (`MK8_OCCL_STALE=1`): 38,8 FPS contra 37,7, um par, dentro do ruído. `spirv-opt` só nos fragment shaders (experimento temporário, cache aquecido antes): 37,4 / 37,6 contra 38,8 / 37,9, sem ganho. Nenhum dos dois foi mantido. O custo que resta é a CPU e a GPU se alternando dentro do quadro.

**Sobreposição CPU/GPU em 1080p (mesmo dia).** Uma linha do tempo temporária (marcas `[tl]` na thread do jogo, na de tradução e na conclusão da GPU; não commitada) mostrou cada quadro chegando à thread de tradução como um único item no present. Passavam ~12,5 ms de gravação antes da primeira submissão, com a GPU parada, e depois o jogo esperava o fence do quadro que tinha acabado de apresentar. Submeter no início dos passes (`MK8_SUBMIT_DRAWS`) fez a GPU começar ~5 ms antes. Na bateria deu 20,8 / 20,9 FPS contra 19,2 / 19,6. Na tomada, corridas intercaladas no Stadium, quadros 3000–9000: base 40,5 / 40,0, 100 desenhos 41,1 / 40,2, 150 desenhos 41,9 / 39,6, 300 desenhos 39,8 / 40,0. A espera pela GPU caiu ~10%, mas o FPS ficou dentro do ruído, então a opção continua desligada. Começar a GPU mais cedo só redistribui a energia dentro dos 15 W compartilhados, então traduzir os comandos enquanto o jogo os grava também não deve compensar neste notebook.

**Última cópia de profundidade: teto do ganho (mesmo dia).** Depois do `snapshot_precise` sobra uma cópia da profundidade de 1440x810 por quadro (~0,7 ms de GPU, porque a profundidade é limpa uma vez por quadro). Pular essa cópia de vez (o experimento antigo de leitura direta, que corrompe e serve só de teto) deu 41,0 / 41,2 FPS contra 40,8 / 40,0. No máximo ~1 FPS, dentro do ruído, então um caminho correto de profundidade só leitura (anexo e amostrador ambos em layout só leitura) não compensa a complexidade neste notebook. Os alvos de render mantêm os formatos do jogo (R11G11B10F, RGBA8, RGB10A2) e o ASTC continua nativo, então nenhuma troca de formato economiza banda.

## Memoização das consultas de pipeline (#354)

O renderizador guarda consultas de programas e pipelines, compartilha layouts de descritores e separa os bindings por conjunto. A consulta de programa confere os endereços dos shaders ativos além do ponteiro e das chaves. Reutilizar o objeto com shaders diferentes exige nova consulta.

A regressão compilada falhou antes da verificação dos endereços. Os 15 testes passaram no Windows e no Ubuntu, inclusive a reabertura do catálogo com a gravação desativada em outro processo. As duas corridas curtas de GP no Windows mantiveram 60 FPS entre capturas. O ganho de FPS relatado pelo autor ainda não foi confirmado.

## Verificação de texturas (#355)

Mantidos o escalonamento de oito quadros e a verificação completa periódica de 120 quadros, sujeita ao orçamento existente. Reiniciar o prazo quando a amostra coincidia podia esconder escritas fora da amostra indefinidamente sem rastreamento pelo sistema. Após um hash completo sem mudança, reutiliza-se a amostra anterior. O perfil conta essas reutilizações e informa os bytes enviados por caminho.

## Tradução e submissão (#356)

Acertos no cache dispensam a trava do tradutor. Os limites do heap são definidos na inicialização e as leituras do arquivo continuam sob trava. A barreira de aquisição usa o mesmo estágio da espera pelo semáforo. A apresentação ainda verifica trabalho pendente sob mutex. Por padrão há uma submissão por despacho. `MK8_CW_SUBMIT_EVERY=2` envia no segundo despacho adiado.

## Custos de desenho e envio (#357)

O renderizador pula buscas de sombras irrelevantes e descarta intervalos sem interseção antes de consultar as páginas marcadas. O envio de vídeo reutiliza o buffer pendente e preserva o quadro anterior se o aumento falhar. Vértices acima do limite continuam usando cópias temporárias. A segunda importação proposta misturava deslocamentos e endereços absolutos e não conferia o retorno da vinculação. O catálogo opcional de pipelines agora aceita 8192 receitas.

## Gráficos mais leves em 1080p na Intel UHD 620 — 2026-12-18

Objetivo: jogo mais leve em 1080p sem baixar a resolução. Mesmo PC (i3-10110U, Intel UHD 620), Contra o Relógio no Mario Kart Stadium, quadros 1500–4300, cache de shaders da corrida de aquecimento copiado para cada corrida, FSR 1, `scripts/test-race.py --set` (novo: muda uma configuração só na cópia da sessão).

| Corrida | FPS médio (quadros) | Média da pista | Velocidade do jogo | 1% low |
| --- | --- | --- | --- | --- |
| 1x (1080p), original | 36,4 | 38,0 | 63% | 23 |
| 1x, mapas de sombra em 50% | 36,1 | — | — | — |
| 1x, mapas de sombra em 25% | 35,9 | — | — | — |
| 1x, bloom desligado | 34,7 | 36,7 | 61% | 21 |
| 1x, perfil Leve (sem bloom + pular quadros) | 35,7 | 36,9 | 61% | 22 |
| 75% interna, FSR 1 | 58,1 | 57,0 | 95% | 28 |
| 50% interna, FSR 1 | 59,1 | 58,7 | 98% | 51 |

- Os mapas de sombra (um alvo de profundidade 2048×2048, formato `0x34`, e um 1024×1024 de duas camadas, `0x32`) foram desenhados menores como alvos escaláveis com fator próprio. Sem ganho e sem mudança visível na sombra do kart em 25%: o experimento foi removido.
- Bloom e pular quadros ficam dentro da variação entre corridas. Até o menu roda a 33 FPS em 1x: esta GPU é limitada pelos pixels desenhados por quadro, então é a resolução interna que muda a taxa de quadros. Em 75% a imagem mantém karts, itens, HUD e minimapa nítidos; o texto dos painéis fica mais suave.

## Pular quadros em corrida solo pulava uma vista e desenhava três — 2026-12-18

O renderizador de corrida mantém quatro espaços de vista mesmo numa corrida solo. Com Vídeo → Pular quadros ligado, o agendador dobrava o ritmo de todos os espaços; no turno pulado a vista do jogador reaproveitava a imagem guardada (estado 1), mas os três espaços vazios não têm imagem guardada e passavam a "desenhar" (estado 2), então a opção desenhava três vistas que ninguém vê. Um registro temporário por vista mostrou `v0 cache … state 1 | v1-v3 cache 0 state 2`. `mk8_frame_skip_view` agora limita o ritmo dobrado às vistas com jogador (a contagem de telas das regras da corrida, o mesmo campo que o ritmo de tela dividida lê); espaços vazios mantêm o estado do próprio jogo.

Mesmo PC (Intel UHD 620), Contra o Relógio no Mario Kart Stadium em 1x (1080p), cache aquecido, corridas alternadas para anular o aquecimento:

| Pular quadros | Média da pista | Velocidade do jogo |
| --- | --- | --- |
| Ligado | 36,9 | 61% |
| Desligado | 30,5 | 51% |
| Ligado | 37,9 | 63% |
| Desligado | 30,5 | 51% |

Um quadro a cada dois agora leva 0,7 ms de tradução em vez de ~17 ms, mas ainda ~20 ms no total: a GPU ainda faz o pós-processamento de tela cheia (bloom, composição, a cópia 640×360 que os telões leem) e termina o quadro anterior. As imagens da corrida mostraram kart, itens, HUD e minimapa intactos. O padrão Desligado não muda.

### Pular mais quadros em 1x, e o perfil Médio — 2026-12-18

O que a GPU ainda faz num turno pulado: 3–4 passes de tela cheia (composição para 1080p, a cópia HDR, a cópia 640×360 que os telões leem, HUD, cópia final), cerca de 5 ms, contra ~65 passes e ~1.200 desenhos num turno desenhado. Um turno pulado ainda leva 16–22 ms: espera o turno desenhado anterior na GPU, e nunca fica abaixo da apresentação a 60 Hz. O MK8 também baixa a resolução da própria cena sob carga (1695×953, 1582×890 e 1440×810 vistos numa corrida).

Experimento, não mantido: desenhar a vista solo um turno a cada três quando atrasa (corridas alternadas, pular quadros ligado, 1x): 41,6 e 40,2 FPS (69% e 67% da velocidade) contra 37,9 e 36,9 (63% e 61%) para um a cada dois, com a cena atualizando ~15–20 vezes por segundo. Pular também os passes de tela cheia economizaria no máximo ~5 ms a cada dois turnos. Em 1x esta GPU não mantém a velocidade total do jogo.

Perfil Médio (75% interna, FSR 1) na mesma corrida: pular quadros desligado 52,8 FPS (88% da velocidade, 1% low 41); ligado 58,1 FPS (97%, 1% low 36).
