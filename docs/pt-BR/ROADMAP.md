# Pendências e roteiro

[English](../en/ROADMAP.md) · **Português** · [Resumo do estado](STATUS.md)

O MK8-online é **experimental**: ele chega ao menu, completa corridas e já rodou duas instâncias multijogador numa máquina, mas tem defeitos conhecidos. Nada aqui está qualificado (`gameplay_verified=false`). Os detalhes técnicos e as evidências de cada item ficam em [STATUS.md](STATUS.md).

Legenda: **[bloqueia]** impede o uso normal · **[visível]** atrapalha, mas dá para testar · **[validação]** funciona em teste, falta provar no uso real · **[próximo]** planejado para depois desta versão.

## Versão 0.9.0

- **[validação] Variantes em rede.** Uma corrida mundial com variantes foi concluída no Infinity no Windows. Falta conferir o Rustendo em uma partida real e ampliar os testes entre Windows e Linux. Até quatro jogadores locais podem usar o [seletor](GUIDE.md#variantes-cosméticas-nativas).
- **[validação] Controles e tela dividida.** Repetir a sequência de duas pistas e saída pelo menu de pausa com cinco a oito controles físicos. O [teste com seis jogadores](log/controllers.md) já passou com comandos por script nos dois sistemas.
- **[validação] Desempenho.** Comparar a frequência de atualização por jogador e a velocidade da corrida em mais GPUs. A [gravação paralela dos comandos gráficos](log/performance.md#tela-dividida-local) varia com o número de jogadores e a meta de cada câmera.
- **[validação] Fluxo online.** Conferir o login, a busca de salas e a volta ao modo offline nos dois serviços. A 0.9.0 mantém **Iniciar offline** na seta ao lado de **Iniciar jogo**.

## Versão 0.8.1

- **[validação] Rustendo entre casas.** Entrar e jogar pelo launcher funciona; a sala de um amigo ainda não chega ao jogo.
- **[validação] Perfis gráficos em outras GPUs fracas.** Medido só numa Intel UHD 620; confirmar Médio e Leve em outras GPUs integradas e mais antigas.
- **[validação] Áudio 5.1** em sistemas surround reais.
- **[visível] Velocidade total em 1x em GPUs fracas.** A corrida avança um passo por quadro, então uma GPU que não desenha 60 FPS deixa a corrida lenta. Pular quadros desenha a cena a cada dois quadros, mas o quadro pulado ainda espera a GPU; o Médio é a resposta hoje.
- **[próximo] Fim de quadro mais barato.** As cópias de tela cheia no fim de cada quadro custam ~1,3 ms cada na UHD 620; verificar quais o jogo nunca lê.

## Versão 0.8.0

- **[validação] Infinity entre duas casas.** O Infinity está disponível em **Jogar**. Duas instâncias no mesmo PC correram num servidor local, por conexão direta e pelo relay. Falta: uma corrida entre duas casas pelo servidor oficial, Room ID e amigos entre casas, o relay pela internet e o Linux.
- **[validação] Vibração HD do DualSense por USB e movimento via DSU** (#377). Confirmar em controles físicos fora dos testes dos autores.
- **[validação] Tela dividida para 5 a 8 jogadores.** Entradas por script chegaram a uma corrida com oito jogadores; controles físicos ainda pendentes.
- **[visível] Pausas de shader em Dolphin Shoals.** A primeira montagem dos shaders da água pode pausar a corrida por 2 a 5 s com o cache vazio.
- **[visível] Encerramento lento depois de fechar a janela.** O jogo pode seguir renderizando por alguns segundos enquanto espera a GPU e salva o cache de pipelines.
- **[próximo] Serviço online.** Os dois servidores continuam: o Infinity (servidor oficial em São Paulo, Brasil) e o Rustendo, nosso próprio servidor na Alemanha, ainda experimental. O launcher recomenda o que responde mais rápido da conexão de cada jogador.
- **[próximo] PCs mais fracos e configurações do jogador.** Continuar reduzindo o custo de CPU e GPU em processadores de 2 núcleos, vídeo integrado e GPUs mais antigas, e dar aos jogadores mais configurações de gráficos e desempenho para ajustar ao próprio PC.
- **[próximo] Vulkan 1.2.** O suporte a GPUs e drivers que só oferecem Vulkan 1.2 está em desenvolvimento; a 0.8.0 ainda exige Vulkan 1.3. Outros trabalhos de compatibilidade e portabilidade (hardware, drivers, sistemas) serão revisados com o tempo.

## Versão 0.7.1

- **[validação] Steam Deck e Linux imutável.** O pacote prepara sozinho o Distrobox Ubuntu 24.04 e cria o atalho **MK8-online — Jogar**; testado no Linux com substitutos do Distrobox. Falta: Distrobox e Podman reais, um Steam Deck físico (preparação, corrida, modo de jogo) e o tempo de compilação com 6 compiladores no Deck.
- **[validação] Aviso de Vulkan 1.3** (#326). Conferir com um relator que o aviso aparece antes da preparação e some após atualizar o driver.

- **[validação] Correções da 0.7.1.** Falta conferir em uso real: corrida numa GPU Maxwell (#157, #234, #246), pacote DLC de um relator (#257) e preparação nova no Debian 13 (#258, #298).
- **[validação] Controles com a Steam aberta.** A 0.7.1 descarta a cópia virtual da Steam de um controle que o Windows também lista (#278). Falta a confirmação dos relatores das #291 e #296 (Pro Controller).
- **[visível] Vibração chacoalhando no drift roxo** (#241). Proposta: segurar o pico e limitar a taxa de envio nos controles com motores comuns. Precisa de medição com pad virtual e de um controle Xbox físico.
- **[visível] Mii 3D ausente nos lobbies** (#301). Aguardando o relatório do relator.

## Candidata 0.7.0

- **Instalação pelo launcher.** Começar pelos arquivos do jogo e usar uma única ação para instalar as ferramentas que faltam e preparar o jogo. As atualizações da 0.6.5 recompilaram a biblioteca incompatível no Windows e no Linux. O pacote Windows também reaproveitou uma biblioteca compatível em uma atualização só do runtime.
- **Modo portátil.** Mostrar qual pasta mover, avisar quando os dados ficam fora dela e oferecer o ZIP portátil do Windows verificado pelo Suporte. [Guia do modo portátil](GUIDE.md#atualização-modo-portátil-e-desinstalação)
- **Importação de saves.** Importar saves de conta compatíveis com 4.0.1 no jogo normal ou CTGP com backup automático. [Guia de importação](GUIDE.md#importar-saves)
- **Cobertura das câmeras.** A [PR #240](https://github.com/Vnnc1/MK8-online/pull/240) foi integrada à 0.7.0. A prévia Windows preserva as proporções da interface de batalha e o enquadramento original com dois jogadores. Faltam os ensaios de batalha online e de enquadramento em tela dividida com três e quatro jogadores.
- **Primeira pessoa.** O seletor por jogador começa em terceira pessoa para todos. A seleção de kart e a pausa passaram no teste com dois jogadores locais. A troca independente de câmeras funcionou com três jogadores a 30 e a 60 FPS.

## Após a 0.5.0

- Validar no Steam Deck físico a preparação em modo desktop, uma corrida completa, áudio, controles e recarga de saves. O AppImage amd64 e a lista de dependências do Ubuntu estão no [guia Linux](LINUX.md).
- Repetir o solo sem DLC na RTX 4090 do relato, validar DLSS e FSR 4 nas GPUs correspondentes e registrar conexão, resultado e reconexão entre dois PCs no Infinity e na Steam.
- Acompanhar os engasgos com cache frio e o aviso de cubemap nas pistas identificadas. [Estado da 0.5.0](STATUS.md) · [Notas da versão](../releases/0.5.0.md)

## Ultrawide e menu nativo — entrega experimental

- **Implementado e revisado no candidato isolado:** opção Original/Esticar/Ultrawide no launcher e no jogo; câmeras solo validadas entre 16:9 e 32:9, HUD proporcional nas bordas, transições e banner de classe. Menu nativo opt-in, recursos derivados privados, persistência e integração CTGP. A integração está incluída na 0.4.0.
- **Verificação automática concluída:** regressões nativas/navegador, Rust/formatação/Clippy, build host/guest com consumidores conferidos e revisão independente. O candidato novo percorreu Stadium até Water Park e persistiu uma preferência de Settings entre dois processos reais. A qualificação humana de áudio/controle/relógio e recarga de progresso novo permanece pendente; evidência manual da combinação anterior não substitui esse reteste. Manter fallback 16:9 nos caminhos sem suporte demonstrado; matriz real em STATUS.
- **Extensão TT:** o close-up inicial foi reproduzido em 16:9 e incluído com identidade/modo/flag específicos; regressões nativas e rebuild concluídos, com close-up/corrida/Settings exercitados em 21:9 e 32:9. Manter fallback nos demais caminhos desconhecidos e qualificação completa pendente.
- **Validação futura:** todas as pistas/efeitos, equivalência da tinta, MKTV/replays, Batalha, VS com equipes, outros modos online e tela dividida; outra GPU e monitor ultrawide físico. A geração de quadros mantém a câmera ampla desde a 0.6.0 (interpolação da imagem final no Vulkan); falta reteste num monitor 32:9 real. Não extrapolar evidência de uma corrida para todos os modos.
- **Distância da câmera de pilotagem** já disponível no candidato local. O ajuste de 75% a 150% atua na câmera do jogador local após o close-up no Contra o Relógio, no Grand Prix, no VS local com ou sem equipes e nos cinco modos de batalha local, além do VS mundial online. O campo de visão é preservado. Os testes visuais cobriram aproximação de paredes, vista traseira, turbo, água, planador, antigravidade e resgate nas pistas descritas em STATUS. Uma prévia de primeira pessoa adiciona os modos de personagem e veículo por jogador na seleção de kart e na pausa. A prévia agora usa o visual e o som dos painéis de assistência do jogo e responde ao analógico direito. O layout anterior foi verificado manualmente em solo e tela dividida com dois jogadores. As novas entradas e os demais arranjos precisam de reteste físico.
- **Movimento:** ampliar o teste de direção por movimento para outros controles após a validação física de Switch Pro Controller e Joy-Con.
- **Multiplayer adiado pelo mantenedor:** o laptop tem o jogo, mas falta uma conta Steam separada. Exigir versões/DLC/CTGP compatíveis, duas contas, corrida inteira/resultados e reconexão em dois PCs, com logs sanitizados. Não bloqueia a entrega solo experimental.
- **Direção por movimento e vibração HD.** Em corrida, o piloto confirmou a direção e o planador por movimento com o Switch Pro Controller via Bluetooth. Dois Joy-Con horizontais também permitiram dirigir por movimento de forma independente na mesma corrida. Os testes físicos cobriram a separação dos lados, a mudança de frequência e a parada da vibração. Os resultados estão em [STATUS.md](STATUS.md).

## Prioridades após a 0.4.0 experimental

A 0.3.0 reúne CTGP no perfil 4.0.1 (64 pistas/16 copas adicionais), redesign padrão, DLC opcional, Miis e as PRs aceitas da fix-chore. A 0.4.0 acrescenta portabilidade no Windows, controles, melhorias gráficas e correções de saves. Veja as [notas bilíngues](../releases/0.4.0.md). Não representa compatibilidade completa; o plugin CTGP original não é executado.

- **[bloqueia]** Corrigir a descoberta de DLLs Steam quando uma cópia local incompatível oculta outra instalada. Validar as interfaces SteamUser e SteamFriends nas configurações das issues #69–71.
- **[bloqueia]** Renovar corretamente a sessão autenticada na reconexão Steam à mesma sala (#32), preservando proteção antirreplay, e validar retorno/corrida entre dois PCs.
- **[bloqueia]** Investigar falha de inicialização SDL/Vulkan apesar do preflight aprovado (#5) e crashes de memória em Intel/AMD integradas (#11/#17).
- **[visível]** Retestar os defeitos gráficos #8/#26 e perfis de desempenho #7; pausas de shaders ainda existem. Mais pistas CTGP, GPUs e três/quatro jogadores precisam de cobertura.
- **[validação]** Upgrade 0.3.0 → 0.4.0, reconstrução do jogo, saves/reinício, peças Mii, DLC e bibliotecas locais em máquinas dos testadores. Corrida completa, áudio/controle/relógio e multiplayer permanecem sem qualificação global.

Os registros por versão abaixo são históricos; a revisão atual de todas as Issues está em STATUS.

Preparação 0.1.7: Python 3.12 x64 privado baixado automaticamente, com reparo de ambientes incompatíveis/incompletos e backup. Resta acompanhar instalações em outras máquinas; detalhes em STATUS.md.

Preparação 0.1.8 (testes): recuperação de caches, isolamento Python/pip, coordenação de processos e tratamento de arquivos bloqueados/unidades indisponíveis. Carregador Vulkan incluído. Resta validar em máquinas dos relatos e com antivírus/dispositivos reais; não altera a qualificação de gameplay.

Republicação 0.2.0: setup aprovado pelo usuário em 13/11, com download verificado da biblioteca Mii, preparação Python sem PowerShell e conclusão da conversão Mii acompanhada na tela Jogar. GameSir pelo receptor USB confirmado com a Steam conectada após desativar Entrada Steam para Spacewar e reiniciar jogo e launcher. Acompanhar outros controles e instalações; isso não qualifica uma corrida multiplayer.

## 1. Multijogador

- **[validação — 0.2.0]** A interface pública usa salas Steam, convites de amigos e entrada automática experimental no lobby LAN. Anfitrião Steam e dois jogos com transporte local no mesmo PC foram exercitados. Falta confirmar o convidado por outra conta/PC e corridas inteiras entre duas máquinas; AppID 480 e `steam_api64.dll` local continuam requisitos. LAN/relay/P2P abaixo permanecem caminhos de desenvolvimento pela API.

- **[validação]** Um erro de comunicação apareceu uma vez com duas instâncias na mesma máquina (não reproduzido na repetição). Se aparecer entre duas máquinas, testar com `MK8_ASYNC_SUBMIT=0` e enviar os relatórios dos dois PCs.

- **[validação]** Corrida entre **duas máquinas** pela LAN direta (UDP 47820 no firewall do anfitrião). O transporte e o roteiro já existem; falta repetir com dois PCs reais.
- **[validação]** Sala pela internet com **relay público** HTTPS/UDP (`mk8-relay`). Até agora só foi testado em loopback; NAT, latência e MTU não foram medidos.
- Verificado em 08/11/2026 com a build atual: relay em loopback e LAN direta com dois jogos na mesma corrida, 60 FPS, sem erro de comunicação. Corrida VS e Batalha funcionam. Vídeos dos menus corrigidos.
- **[visível]** No lobby LAN, o nome do segundo jogador aparece espelhado.
- **[visível]** Tela dividida: depois do applet de controles, a seleção de personagens para 2 jogadores ignora os botões dos dois jogadores, embora o jogo leia e receba os dois controles (diagnósticos em `toolchain/split_screen.py`).
- **[validação]** Mais de quatro jogos reais (até 12), com perda/atraso de rede e reconexão.

## 2. Imagem

- **[visível]** O halo de bloom do letreiro do estádio some em cerca de 1 a cada 4 quadros (parâmetros da cadeia secundária de bloom).
- **[visível]** Pontos coloridos, sombras e fidelidade geral da imagem.
- Corrigido: alternância de brilho da cena a 30 Hz (cubemap de ambiente lido num ID de textura reaproveitado).
- Corrigido: exposição estourada (reflexo especular BC3 gerado por shader no início da corrida escrito numa view inválida; `toolchain/bc_render.py`). 7 de 7 GPs limpos.

## 3. Desempenho (prioridade atual: VRAM)

- **[visível]** A memória de vídeo cresce ao trocar de pista. Foram corrigidas listas de comandos que sobreviviam à finalização de seus buffers/pools; algumas imagens antigas grandes continuam pertencendo a texturas não finalizadas pelo jogo. O candidato com blocos VMA de 128 MiB percorreu quatro pistas e voltou à seleção de copas, com ~60 FPS nos trechos medidos e pico reservado de 1.648 MiB no heap 0. Falta isolar o efeito dos blocos menores e verificar estabilização repetindo copas/pistas; a memória ativa caiu no menu, mas a reserva permaneceu.
- **[validação]** A liberação direta de imagens de pools permanece opt-in (`MK8_RELEASE_POOL_TEXTURES=1`). A possível regressão de FPS no GP de Thwomp Ruins não se repetiu no Contra o Relógio parcial, que não teve despachos de compute no trecho medido; a dependência específica ainda não foi identificada.

- **[visível]** Primeiro uso de efeitos: com a espera limitada (padrão, 4 ms por quadro), o efeito pode faltar por alguns quadros em vez de travar a tela; o cache em disco resolve nas corridas seguintes.
- **[visível]** Picos menores de 25–45 ms ao entrar em áreas novas (prefetch de shaders) e na tradução de comandos.
- Melhorado: anel de 32 envios, tradução de comandos numa thread própria e espera limitada de shaders. No GP completo: 59,99 FPS, p95 17,3 ms, p99 17,6 ms, pior quadro 38 ms (no início do dia: 57,9 FPS, p95 21,2 ms, picos de 160–370 ms). O jogo roda a 99,7% da velocidade real.
- Corrigido: travamento (`c0000005`) no início da corrida ao comparar samplers copiados pelo jogo.
- **[validação]** 60 FPS estáveis e velocidade correta do jogo: o MK8 avança um passo por quadro, então abaixo de 60 FPS o jogo fica em câmera lenta.

## 4. Qualificação da corrida

- **[validação]** Áudio, controle físico, reinício/save, relógio e imagem verificados juntos numa corrida inteira.
- **[validação — 0.2.0]** Criador Mii com miniaturas, prévia do corpo do jogo e preparação de recursos para o renderer original: retratos, Mii Suits, piloto e minimapa observados localmente. Falta qualificar todas as peças, o lobby LAN, comparação com recursos de console e corrida completa; a biblioteca AFL é baixada do Internet Archive com hashes verificados ou selecionada localmente pelo usuário, sem ser incluída no GitHub/instalador.

## 5. Launcher e distribuição

- Incluído no setup 0.1.6: inglês e PT-BR no launcher e instalador, com seleção e preferência persistente. Os READMEs acompanham os dois idiomas.
- **[validação]** Antes de tornar o repositório público, revisar nome/e-mail de autoria e commit no histórico Git. A revisão de 08/11 encontrou esses metadados pessoais nos 21 commits alcançáveis; a varredura de conteúdo não encontrou credenciais pelos padrões utilizados. O histórico não foi reescrito.

- **[validação]** Atualização pelo botão **Atualizar agora** contra um Release publicado de verdade (os testes unitários cobrem versão, asset e SHA-256).
- Instância única: duas janelas do Launcher competiriam pela mesma pasta de dados.
- Fechar a janela não interrompe uma preparação ou o jogo em andamento.
- Importação XCI/XCZ, DLC e outras versões do jogo estão fora do escopo até o percurso atual ser qualificado.

## Como ajudar

1. Instale pelo `setup.exe` do Release mais recente e prepare com os arquivos do **seu** console.
2. Ao encontrar um problema: **Suporte → Gerar relatório**. Abra uma issue com o `.zip`, o que você fez e o que esperava.
3. Para testar multijogador em duas máquinas, siga **Multijogador → Como testar em duas máquinas** e envie os relatórios dos dois PCs.
