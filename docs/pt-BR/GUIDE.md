# Guia do usuário

[Início](../../README.pt-BR.md) · [English](../en/GUIDE.md) · **Português (Brasil)**

Primeira vez aqui? [Baixe o launcher](../../README.pt-BR.md#download) ou siga as [instruções para Linux](LINUX.md). Este guia também cobre recursos da branch `fix-chore` que chegaram depois do teste público 0.8.1. Consulte o [estado técnico](STATUS.md) para saber o que já foi testado.

- **Primeiros passos** — [Requisitos](#requisitos) · [Instalar e jogar](#instalar-e-jogar) · [Mii](#mii) · [Saves](#importar-saves) · [Atualização e modo portátil](#atualização-modo-portátil-e-desinstalação)
- **Configurações** — [Gráficos](#gráficos) · [Controles](#controles) · [Menu F1 e áudio](#menu-do-jogo-e-configurações) · [Discord](#discord-rich-presence)
- **Multijogador** — [Escolher o servidor](#qual-servidor-usar) · [Infinity](#conta-infinity) · [Rustendo](#conta-rustendo) · [Steam e LAN](#salas-steam-com-amigos)
- **Conteúdo adicional** — [DLC](#dlc-booster-course-pass) · [CTGP Deluxe](#pacote-de-pistas-ctgp-deluxe) · [Mods](#mods-de-romfs) · [Variantes](#variantes-cosméticas-nativas) · [Fontes](#fontes-do-console)
- **Ajuda** — [Solução de problemas](#solução-de-problemas) · [Relatar um problema](#relatar-um-problema)

## Requisitos

- **Windows x64** com WebView2. O launcher instala sozinho um **Python 3.12 x64** privado.
- **Linux amd64 (experimental)** com as bibliotecas do [guia de Linux](LINUX.md). Se necessário, o launcher baixa uma cópia privada do Python 3.12.
- GPU e driver com **Vulkan 1.3 ou mais novo**. Não há especificação mínima geral de CPU/GPU qualificada.
- Seu próprio jogo base, a **atualização 4.0.1** e o `prod.keys` do seu console, ou uma pasta do jogo já extraída e suportada.
- Cerca de **28 GiB livres** para extração e preparação (incluindo 4 GiB de reserva de segurança), além de espaço para ferramentas e caches. SSD recomendado.
- Internet para o primeiro download das ferramentas (cerca de 0,4 GiB) e para atualizações.
- **Para Miis:** o criador baixa `AFLResHigh_2_3.dat` no primeiro uso (veja [Mii](#mii)).
- **Para salas Steam:** Steam conectada e uma DLL Steamworks compatível de 64 bits de um jogo instalado (veja [Salas Steam](#salas-steam-com-amigos)). Nenhum arquivo da Valve é distribuído.

## Instalar e jogar

1. No Windows, [baixe o instalador](../../README.pt-BR.md#download) e escolha as pastas do aplicativo e dos dados. A instalação é por usuário e dispensa permissões de administrador. Para os demais pacotes, siga as instruções do [ZIP portátil](#atualização-modo-portátil-e-desinstalação) ou do [Linux](LINUX.md).
2. Em **Instalar → Arquivos do jogo**, selecione o jogo base e a atualização 4.0.1. O launcher encontra as chaves junto do jogo, ou selecione as suas. Também é possível incluir aqui um NSP/NSZ opcional do Booster Course Pass.
3. Escolha **Preparar jogo**. O launcher baixa as ferramentas que faltam, compila o jogo e importa a DLC selecionada. Uma build limpa leva cerca de 30 minutos. Se a preparação for interrompida, **Tentar de novo** reaproveita o que já foi feito.
4. Em **Perfil Mii**, [crie ou importe um Mii](#mii) e aguarde a preparação dos modelos.
5. Para jogar localmente, abra **Jogar** e escolha **Iniciar offline** na seta ao lado de **Iniciar jogo**. Para jogar online, selecione [Infinity](#conta-infinity) ou [Rustendo](#conta-rustendo) e clique em **Iniciar jogo**. Entre na sua conta pela aba **Online** se o launcher pedir.

**Parar jogo** solicita o encerramento normal. Na próxima vez, o launcher abre na aba **Jogar** se a compilação estiver em dia.

**Pasta já extraída.** Selecione a pasta que contém `exefs`, `romfs` e `control.nacp` (ou `control/control.nacp`). Antes da build, o launcher mostra o que encontrou para o executável, `romfs/Course` e a versão lida em `control.nacp`. Extraia o jogo com a atualização 4.0.1 aplicada. O launcher usa as fontes do sistema quando nenhuma pasta de fontes do console foi configurada.

**Pacotes do jogo.** Selecione o jogo base e a atualização 4.0.1, além de `prod.keys` se o launcher precisar delas. O launcher extrai os arquivos durante a preparação. A importação direta de NSP/NSZ aceita duas variantes verificadas do programa base. O perfil ativo é o 4.0.1 AArch64; outras versões do jogo e importação de XCI/XCZ não foram validadas.

**Pasta de dados.** A instalação padrão do Windows usa `%LOCALAPPDATA%\MK8-online`. A pasta é mantida após atualizações e desinstalação. Veja onde ficam os dados no [modo portátil](#atualização-modo-portátil-e-desinstalação) e no [Linux](LINUX.md#instalação).

**Idioma:** o launcher e o instalador oferecem English, Português (Brasil) e Español (**Language / Idioma**). O idioma do jogo é escolhido à parte, em **Jogar → Idioma**.

Em **Instalar → Preparar jogo → Ferramentas**, é possível acompanhar o progresso, consultar os logs e instalar as ferramentas separadamente. No Windows, o CPython vem do pacote oficial do NuGet na versão definida pelo projeto. O launcher verifica os hashes do pacote e das dependências e tenta outra fonte no Windows se o download da versão fixada do Zig falhar. Mantenha o antivírus ativo.

## Discord Rich Presence

O Discord Rich Presence vem ativado: enquanto você joga, o Discord mostra **Jogando MK8 Online** com o ícone do projeto, o título do jogo e o tempo de partida. Para esconder, desative **Discord Rich Presence** em **Configurações → Configurações do launcher**. As alterações valem na próxima vez que iniciar o jogo. Abra o Discord para desktop e permita o compartilhamento de atividades. Se a opção estiver indisponível, `MK8_DISCORD_APP_ID` foi definido como `0` ou com um valor inválido.

## Atualização, modo portátil e desinstalação

**Atualizar:** use **Suporte → Atualizar agora** numa instalação comum. A pasta de dados e os saves são mantidos. Atualizar o launcher não atualiza o jogo: cada versão do launcher recompila o jogo a partir dos seus arquivos. Até você escolher **Atualizar a build** em **Preparar jogo**, só **Instalar** e **Suporte** ficam abertos e o jogo não inicia. A atualização instala as ferramentas que faltam e atualiza o runtime. Uma biblioteca de jogo compatível é reaproveitada. O launcher faz a preparação completa se a biblioteca ou o recibo de compilação estiver ausente ou incompatível. A preparação completa registra a compatibilidade para atualizações futuras.

**Inicialização direta:** `Launcher.exe --play` abre o jogo solo já preparado sem a janela do launcher. Acrescente `--data-dir "D:\MK8\data"` para selecionar dados existentes. As validações de arquivos, Vulkan e bloqueios continuam; não instala ferramentas nem recompila. Erros retornam código de saída diferente de zero. Salas Steam continuam pelo launcher.

**Começar com o ZIP portátil do Windows.** Extraia `MK8-online-<versão>-windows-x64-portable.zip` (`MK8-online-<versão>-portable.zip` até a 0.6.4) numa pasta gravável antes de abrir `Launcher.exe`. O arquivo `portable.txt` incluído ativa o modo portátil. Na primeira abertura, o launcher cria `portable/` ao lado do executável para os arquivos do launcher, ferramentas e dados do jogo. Por padrão, saves e ajustes ficam em `portable/data/`. Abra sempre o launcher na mesma pasta extraída. Uma instalação comum separada mantém seus próprios dados.

**Atualizar uma cópia portátil do Windows.** Mantenha `portable.txt` e `portable/` no lugar. A pasta contém seus saves, configurações e compilações.

- **Até a versão 0.8.1** — Escolha **Suporte → Baixar ZIP portátil** ou [baixe o novo ZIP](https://github.com/Vnnc1/MK8-online/releases). Feche o jogo e o launcher e substitua apenas o `Launcher.exe` pelo arquivo do novo ZIP.
- **Quando a opção Atualizar agora estiver disponível** — Em **Suporte**, selecione **Atualizar agora**. O launcher confere o SHA-256 do ZIP, substitui os arquivos e abre de novo. Se a nova versão não abrir, ele restaura a anterior.

Depois de atualizar, escolha **Atualizar a build** se o launcher pedir.

**Mover ou fazer backup de uma cópia portátil.** Abra o launcher uma vez antes de movê-lo. Em **Suporte → Modo portátil**, escolha **Abrir pasta portátil**. Feche o jogo e o launcher e copie ou mova a pasta inteira, incluindo `Launcher.exe`, `portable.txt` e `portable/`. Abra a cópia no novo local para corrigir os caminhos internos e o ambiente Python. O launcher guarda os metadados anteriores em `portable/.relocation-backups/`. Aponte os atalhos da área de trabalho ou da Steam para o novo executável. Arquivos selecionados fora de `portable/` continuam nos caminhos originais. Se usar `--data-dir` fora da pasta portátil, faça backup dessa pasta separadamente e mantenha o atalho apontando para ela.

**Espaço em disco no Windows.** Na `fix-chore`, uma nova importação do jogo base e da atualização 4.0.1 guarda os recursos usados pelo jogo em uma única pasta. No modo portátil com a pasta de dados padrão, ela fica em `portable/data/imports/mk8-4.0.1/extracted/romfs`. Uma instalação em NTFS ocupou **12,83 GiB em disco** após a preparação. A soma dos tamanhos dos arquivos por caminho foi **12,93 GiB**. A medição inclui o launcher, as ferramentas e os caches de compilação. Os pacotes de origem estavam em outra pasta e não havia DLC instalada. Reserve os 28 GiB livres indicados acima para a extração e a preparação.

**Instalações existentes.** Você pode continuar jogando sem reimportar. Instalações antigas podem mostrar um RomFS em `imports` e outro em `game-data`. Na medição anterior, os dois caminhos compartilhavam 11,31 GiB de recursos do jogo por meio de links físicos do NTFS. Mantenha as duas pastas. Ao copiar uma instalação antiga para outra unidade, use uma ferramenta que preserve os links físicos para evitar a duplicação dos arquivos.

Após uma atualização, conclua a etapa **Instalar → Preparar jogo → Ferramentas**. O launcher verifica as ferramentas ativas e remove as versões antigas que reconhece. Mantenha as ferramentas ativas para reparos e recompilações.

**Desinstalar:** abra **Uninstall.exe** ao lado de **Launcher.exe**. Por padrão, saves, Miis, configurações e o jogo preparado são mantidos; escolha a mesma pasta de dados ao reinstalar para reutilizá-los. A remoção completa mostra a pasta de dados e pede confirmação.

## Importar saves

Feche o jogo e abra **Jogar → Saves → Importar save**. Escolha a pasta extraída do save de conta do Mario Kart 8 Deluxe 4.0.1 que contém `userdata.dat`. Se o backup estiver em ZIP, extraia antes. Escolha **Jogo normal** ou **CTGP Deluxe** e confirme. O launcher copia o arquivo de progresso validado e os arquivos compatíveis de índice de fantasmas, fantasmas e replays do MKTV presentes na pasta. O save anterior do modo escolhido é substituído por inteiro.

Em **Jogar → Saves**, **Abrir saves ativos** abre os dados usados pelo jogo. **Abrir backups de importação** abre as cópias do save anterior quando uma importação substitui um save existente no modo escolhido.

Se o modo já tiver um save, o launcher mostra o caminho do backup em `save-backups`, dentro da pasta de dados. Para restaurar um backup compatível, importe essa pasta no mesmo modo. Para recuperar manualmente, feche o jogo e o launcher, mova a pasta `save_0` atual para um local seguro e copie o backup com o nome `save_0`. Use `user-no-mii/save` no jogo normal ou `user-no-mii/save-ctgp` no CTGP.

A importação aceita o formato de save da versão 4.0.1. Um emulador pode gravar outro formato quando executa uma versão anterior do jogo. Antes de exportar de um jogo na versão 4.0.1, confira se ele mostra o progresso que você quer importar.

## Mii

1. Abra **Perfil Mii** e aguarde o primeiro download da biblioteca. O criador baixa `AFLResHigh_2_3.dat` de uma cópia do antigo CDN Miitomo no Internet Archive, confere tamanho e SHA-256 do ZIP e da biblioteca e guarda o arquivo na pasta de dados para uso offline. Para usar um arquivo que você já tem, abra **Usar um arquivo local**, depois **Procurar** e **Usar**.
2. Digite um nome (1 a 10 caracteres) e escolha **Criar Mii**. Percorra as abas e escolha as opções; cada botão mostra seu Mii com aquela opção. **Corpo** tem tipo, altura, porte e cor favorita.
3. Escolha **Salvar Mii**. Na primeira vez, o launcher prepara os modelos Mii do jogo; **Jogar** mostra o andamento e libera o botão ao terminar.

Para transferir um Mii entre builds ou PCs, selecione-o em **Perfil Mii**, salve as alterações e escolha **Exportar .charinfo**. No outro launcher, escolha **Importar Mii do Switch (.charinfo)** e abra o arquivo salvo. O Mii importado se torna o perfil ativo. Se ele já existir, selecione-o na lista.

O solo e as salas Steam usam o Mii ativo. Você pode ter vários Miis e trocar entre eles no topo da tela. **Perfil Mii** no menu **F1** do jogo traz esta tela à frente. Sem a biblioteca, as opções ficam numeradas e os rostos não são desenhados.

Se a prévia 3D estiver indisponível, você ainda pode editar e salvar usando as opções numeradas. No Linux, se a página do WebKit travar, o launcher a recarrega uma vez com o WebGL desligado até o fim da sessão. Você pode perder edições não salvas. Se o jogo estava aberto durante a preparação do Mii, feche o jogo e abra **Perfil Mii** de novo para tentar outra vez.

Para ler seus arquivos amiibo `.bin`, abra a tela **amiibo** do jogo e escolha **Ler amiibo (F2)**. Você pode selecionar um arquivo ou uma pasta. Os trajes desbloqueados nessa tela ficam no save do jogo.

## Gráficos

Abra **Configurações → Configurações do jogo → Imagem**. Original 16:9 é o padrão. Selecione Tema do menu, Proporção da imagem ou Bloom para ver uma captura do jogo.

A **resolução interna** determina quantos pixels o jogo desenha. Em 2×, o jogo renderiza a 3840×2160 mesmo em uma janela de 1080p. Confira os tamanhos de entrada e saída na última sessão em Configurações.

**Ampliação:** escolha uma resolução interna menor, como **75%**, e um método:

| Método | Disponibilidade |
| --- | --- |
| Bilinear, FSR 1 | Integrados |
| FSR 3.1.6 | Componente opcional |
| FSR 4.1.2 | Componente opcional, GPUs RDNA 4 compatíveis |
| DLSS Super Resolution | Componente opcional, GPUs RTX compatíveis |

Os componentes opcionais são baixados do fabricante depois que você aceita os termos no launcher. O painel mostra o método e as dimensões informados pelo jogo; a resolução real pode ser arredondada para os alvos de renderização. Se um provedor for recusado, o jogo usa a ampliação integrada. No jogo, **F1 → Ajustes → Gráficos** mostra a mesma lista; reabra o jogo pelo launcher para carregar outro provedor temporal.

No Linux, os ampliadores temporais e a geração de quadros FSR 3 são compilados no seu PC a partir do SDK do fabricante, na aba **FSR** do launcher, depois que você aceita a licença. Abra essa aba pela barra lateral ou pelo atalho abaixo do seletor de ampliação nas configurações de vídeo e escolha a **Versão** em **Ampliação**. Para testar a ampliação temporal separadamente, desative a **Geração de quadros** e reinicie o jogo.

**Proporção:** Original 16:9, Esticar ou **Ultrawide (experimental)**. No Windows, o ultrawide mostra mais da pista entre 16:9 e 32:9 e mantém o HUD proporcional. Funciona no Contra o Relógio, no Grand Prix, no VS local com ou sem equipes e nos cinco modos de batalha local com um jogador local, além do VS mundial online. O modo espectador, a tela dividida e os replays mantêm o enquadramento em 16:9. Clique em **Salvar configurações** antes de iniciar o jogo.

**Distância da câmera de pilotagem:** de 75% a 150% (100% é a original). Afasta ou aproxima as câmeras frontal e traseira nessas mesmas corridas. O close-up inicial mantém a distância original.

**Tela dividida local para 5–8 jogadores** vem desativada. Ative a opção em **Experimental**, salve e reinicie o jogo. Escolha o número de jogadores no menu multijogador. A opção só afeta partidas locais.

Na branch `fix-chore`, use **Preparar jogo** de novo se a sua compilação for anterior à [correção do VS para 5 a 8 jogadores](log/controllers.md). Assim o jogo mantém os jogadores 5 a 8 registrados entre corridas e evita uma falha ao sair pelo menu de pausa após a troca de pista.

**60 FPS em tela dividida com 3 a 8 jogadores** controla a frequência de atualização de cada tela. Com a opção desativada por padrão, a meta é de 30 FPS por tela. Com cinco a oito jogadores, o jogo alterna entre as telas 1–4 e 5–8. Ativar os 60 FPS define a meta de atualizar todas as telas a cada quadro e aumenta a carga da GPU. Se o PC atrasar, a opção de pular quadros ainda pode reduzir essa frequência.

Com os 60 FPS ativados, corridas de três ou quatro jogadores enviam o trabalho à GPU a cada 300 desenhos para que ela comece mais cedo. O modo de 5–8 jogadores já usa esses lotes. Deixe a opção experimental desativada para usar a seleção automática. Ativá-la força o envio em lotes até nos menus e no jogo solo.

**Qualidade gráfica:** no topo de Vídeo. **Original** é o jogo como ele é (o padrão). **Médio** desenha o jogo em 75% da tela e **Leve** em 50%, ampliados com AMD FSR 1; janela, tela cheia e a resolução da tela ficam como estão. Na 0.8.1, que desenhava menos pixels em 75%, o Médio levou uma corrida de 38 para 57 FPS numa Intel UHD 620; sombras menores ou Bloom desligado não mudaram nada lá. Os dois ativam a opção de pular quadros. Se o PC atrasar, cada câmera pode ser atualizada com metade da frequência para ajudar a manter a velocidade do jogo. O Leve também desliga o Bloom. Karts, itens e HUD são desenhados como sempre. Mudar uma dessas opções à mão mostra **Personalizado**. Clique em **Salvar configurações** antes de iniciar o jogo.

**Bloom:** ligado por padrão. Desligado, remove o halo em torno das superfícies luminosas; as próprias luzes continuam acesas.

**Geração de quadros (experimental, desligada por padrão):** interpola uma imagem entre quadros renderizados. Isso aumenta a taxa de saída sem acelerar a simulação. Exige monitor de alta frequência e folga na GPU, e não elimina engasgos de shaders.

**Contador de FPS:** mostra os FPS do jogo, os FPS de saída e os milissegundos por quadro do jogo.

Ative **F1 → Ajustes → Interface → Mostrar FPS** antes de iniciar uma corrida. **Por jogador** mostra a média de atualizações por segundo das câmeras ocupadas e a meta. Por exemplo, **30.0 / 60 Hz** indica cerca de 30 atualizações por segundo por câmera com meta de 60. Quadros gerados ficam fora da contagem. No multijogador local, o F1 abre a pausa normal durante a corrida. Avançado também mostra a frequência quando disponível, ou um traço sem amostra recente. Recompile o jogo se a sua build for anterior ao contador. O log do Suporte estima a velocidade do jogo a partir dos tempos de quadro.

## Controles

Controles compatíveis com a SDL, teclado e controles do Switch são suportados. A Entrada Steam pode ficar ativada para o Spacewar no solo ou numa sala Steam; um controle virtual inativo da Steam deixa a vaga livre para o controle físico detectado pelo GameInput do Windows.

**Controles do Wii no Windows (versões de desenvolvimento).** Pressione o botão vermelho **SYNC** do controle e escolha **Configurações → Configurações do launcher → Parear controle**. A vibração fica desativada no Wii Remote e no Wii U Pro Controller. Solte os botões que estavam pressionados durante a reconexão antes de usá-los de novo. Segure o [Wii Remote Plus](log/controllers.md#wii-remote-plus) na horizontal, com o direcional à esquerda. Pressione **2** para confirmar e **1** para voltar.

Em **Controles → Zona morta dos analógicos**, escolha de 0 a 50% para ignorar movimentos pequenos perto do centro dos dois analógicos. O ajuste vale para todos os controles e o padrão é 10%. A opção fica no launcher e no menu F1 durante o jogo.

**Escolher o jogador 1:** na tela de título, pressione um botão no controle desejado. Um clique do mouse mantém o controle do jogador 1. Se o jogador 1 estiver sem controle, o clique seleciona o teclado. Para escolher o teclado, pressione uma tecla como **K** ou toque na tela sensível ao toque. Pressione **SL** ou **SR** para um Joy-Con na horizontal. Com um Joy-Con esquerdo e um direito, um botão frontal seleciona o par; com várias metades conectadas, segure **L** no esquerdo e **R** no direito que deseja combinar e solte os dois. Volte ao título para escolher de novo.

**Adicionar jogadores:** ao entrar na seleção de personagens, **Controller assignment** destaca a primeira vaga. Pressione **L + R** no controle, **SL + SR** num Joy-Con na horizontal ou **Enter** num teclado disponível para entrar. **Cancel**, **Esc** ou o botão Voltar do jogador 1 cancelam; quando todos entrarem, o jogador 1 confirma com **OK**. Com cinco a oito jogadores, a tela abre na primeira vez depois da tela de título mesmo com todos os controles já conectados: o jogador 1 continua, e os demais entram de novo na ordem em que pressionarem **L + R**. Volte à tela de título para escolher a ordem de novo.

**Reatribuir:** na seleção de personagens, com dois a quatro jogadores locais, pressione **+** no controle do jogador 1 (ou a tecla de Start, ou clique em **−/+**) para abrir o menu de controles. Selecione uma linha para atribuir um controle livre ou trocar dois jogadores e use **Apply**.

**Keyboard Splitter no Windows:** o MK8-online tem uma vaga para o teclado nativo. Se uma tecla mover dois jogadores, abra o menu de controles na seleção de personagens e escolha **Clear all**. Pressione os botões mapeados como **L + R** em cada um dos dois controles virtuais, na ordem dos jogadores, e escolha **Apply**. Isso remove a atribuição do teclado nativo e deixa apenas os controles virtuais enviarem comandos para esses jogadores.

**Separar um par de Joy-Con:** no menu de controles, selecione o jogador que vai receber uma metade e segure **SL + SR** nesse Joy-Con. **Apply** separa o par e **Cancel** mantém. Cada metade passa a controlar o próprio jogador. Pro Controller e teclado podem ser combinados com Joy-Con em qualquer ordem.

**Desconexões:** numa corrida local em tela dividida, quem desconecta fica sem comandos e os demais continuam. Um controle identificável volta à mesma vaga ao reconectar.

Durante uma corrida solo, se o único controle atribuído for desconectado, você pode reconectá-lo sem fio ou conectar outro controle para assumir o Jogador 1. Isso também funciona quando USB e Bluetooth identificam o controle como dispositivos diferentes. As atribuições explícitas de jogadores e os pares de Joy-Cons mantêm suas vagas.

A **vibração HD** funciona no Pro Controller original do Switch, nos Joy-Con individuais e em um par identificável de Joy-Con oficiais via Bluetooth. No Windows, há também um modo opcional para o DualSense via USB. Os demais controles usam a vibração padrão da SDL.

A zona morta dos analógicos começa em 10%. A **intensidade da vibração** começa em 25% para a vibração padrão e os controles Nintendo e em 50% para o DualSense com vibração HD via USB. Se você já escolheu uma intensidade, ela vale para todos os jogadores, mesmo ao trocar de modo. Selecione 0% para desativar a vibração de todos os controles. As opções anteriores ligado e desligado passam a 100% e 0%.

**Vibração HD do DualSense via USB (Windows)**

A vibração HD do DualSense vem desligada. O launcher só baixa a biblioteca depois que você ativa a opção.

1. Conecte o DualSense com um cabo USB de dados. Mantenha o dispositivo de reprodução do controle habilitado no Windows. Continue usando os alto-falantes ou fones habituais para o som do jogo.
2. Em **Configurações → Configurações do jogo → Controles**, ative **Vibração HD do DualSense (USB)**, salve e inicie o jogo. Se ativar a opção em **F1 → Controles** durante a partida e aparecer **Pendente**, feche o menu para salvar. Escolha **F1 → Sair → Voltar ao launcher** e abra o jogo novamente. **Reiniciar jogo** mantém o mesmo processo e a instalação continua pendente.
3. Na primeira abertura com a opção ligada, o launcher baixa o [RenHDrum 0.8.0](THIRD_PARTY.md) do GitHub (cerca de 1 MB) e confere o tamanho e o SHA-256. A cópia verificada funciona sem internet e continua disponível após atualizar a build do jogo. O launcher pode permanecer aberto.

Nos estados **Pendente** e **Falha na instalação**, a vibração padrão continua com a intensidade inicial de 25%. **Ligado** indica que o launcher verificou o RenHDrum para esta sessão. A intensidade inicial da vibração HD do DualSense via USB passa a 50%. Um valor salvo, inclusive 0%, sempre tem prioridade. Se a instalação falhar, mantenha a opção selecionada, saia do jogo e abra-o novamente pelo launcher com acesso à internet. Depois que a biblioteca carregar, desligue e ligue a vibração HD no F1 para comparar os modos na mesma sessão. Desligar a opção mantém a cópia local.

Se sentir apenas a vibração padrão, confira se o cabo transmite dados, se o Windows reconhece o dispositivo de áudio de quatro canais a 48 kHz do controle e se o Steam Input ou outro remapeador está ocultando o controle físico. Confira a **intensidade da vibração** e procure `[RenHDrum] DualSense USB ready` em `game.log`. Se a opção estiver indisponível no launcher, atualize a build do jogo para Windows. Via Bluetooth, o DualSense usa a vibração padrão. O modo HD atua apenas nos motores das empunhaduras e mantém o alto-falante e os gatilhos adaptáveis inalterados.

**Direção por movimento:** conecte um controle que forneça giroscópio e acelerômetro à SDL. No menu de pausa da corrida, pressione **Y** para ativar os **controles por movimento** e segure o controle como um volante.

Para usar um controle XInput com um servidor Cemuhook/DSU local, mantenha o mapeamento dos botões. Feche o launcher, defina `MK8_DSU=1:0` no ambiente dele e abra-o novamente. Isso associa o jogador 1 à vaga 0 do servidor em `127.0.0.1:26760`. O formato é `jogador:vaga[:porta]`, com um jogador de 1 a 4 e uma vaga de 0 a 3. Ative os **controles por movimento** conforme indicado acima. Os sensores nativos da SDL e o movimento da Steam têm prioridade. Remova a variável e reinicie para desativar o DSU.

No Windows, o jogo pode ler os sensores de movimento de um Switch Pro Controller via Bluetooth enquanto a Entrada Steam cuida dos botões e analógicos. O leitor de movimento inicia automaticamente. Se o controle desconectar, reconecte-o por Bluetooth para retomar a direção. Se os controles por movimento estiverem indisponíveis na sua configuração, selecione **Desativar Entrada Steam** em **Propriedades → Controle** do jogo na Steam e reinicie para usar o controle nativo. [Relato sobre a Entrada Steam #164](https://github.com/Vnnc1/MK8-online/issues/164)

## Menu do jogo e configurações

O Nativo é o tema padrão do menu do jogo. Neon combina violeta e turquesa, Glacial usa azul e Brasa combina cobre e vinho. As três variações usam os painéis e cursores do jogo. Os avisos também acompanham as cores escolhidas.

Abra o menu com **Home/Guide**, **Menos + Mais** (Back + Start), **F1** ou a chave inglesa. Se o Home deve ficar com o sistema (na Steam ele abre o menu da própria Steam, por exemplo para sair do jogo), desligue **Controles → Home abre os ajustes**; Menos + Mais continua abrindo o menu. Em **Ajustes → Interface → Tema do menu**, use esquerda e direita para experimentar as cores. Os botões de ombro L/R (LB/RB) trocam a seção. B volta um nível. Também é possível escolher em **Configurações → Vídeo** no launcher.

**Continuar** volta diretamente ao jogo. **Online** mostra a sessão atual e os atalhos disponíveis do launcher. **Ajustes** reúne Rápidos, Tela, Gráficos, Áudio, Controles, Jogabilidade, Interface e Avançado. Os ajustes são salvos automaticamente. Alguns só entram em vigor ao reiniciar. Em **Sair**, escolha **Reiniciar jogo** para recomeçar sem fechar a janela. Se o launcher estiver aberto, **Voltar ao launcher** fecha só o jogo e **Sair para a área de trabalho** fecha as duas janelas.

**Mods → Perfis de mods** guarda a ordem e a seleção em três perfis locais. Escolha o perfil, digite um nome opcional e confirme **Salvar seleção atual**. O perfil inclui todos os mods, mesmo durante uma busca. **Carregar perfil** exige as mesmas pastas de mods. Se alguma mudou, a seleção é preservada. O perfil não inclui os arquivos dos mods.

**F1 → Mods** lista os mods instalados em ordem de carregamento. Busque por nome, autor ou categoria. Abra um mod e selecione o nome para ativá-lo ou desativá-lo. Use esquerda ou direita em **Ordem de carga** para mudar sua posição na lista completa, mesmo com a busca ativa. Se dois mods ativos substituírem o mesmo arquivo, o último tem prioridade. Salve seu progresso e volte à lista. Para substituições comuns, confirme **Reiniciar para aplicar**. Se aparecer **Alterações de variantes**, feche o jogo e reabra pelo launcher para atualizar o seletor. Isso também vale para perfis que alteram variantes. As variantes ficam fora da lista de arquivos em conflito. Instale ou remova mods em **Jogar → Conteúdo adicional** no launcher.

O botão **Info** do menu principal abre a janela local **How to Play**, com controles, drift, itens, assistências e modos. Feche com **Back to game** ou Esc.

No launcher, **Configurações** reúne vídeo, áudio, ícones dos botões, ordem dos controles e mapeamento de teclado e controle. O arquivo `user-no-mii/mk8d.ini` é o mesmo do menu F1. **Jogar → Idioma** oferece as opções Espanhol (Espanha), Espanhol (América Latina) e Português (Portugal). **Salvar configurações** aplica as alterações no próximo início. **Recarregar do jogo** lê os valores gravados pelo menu F1. Não é possível salvar enquanto o jogo ou uma preparação usa os dados.

Para trocar uma tecla, abra **Configurações → Configurações do jogo → Controles** no launcher e selecione um comando. Na branch `fix-chore`, **Tab** navega pelos botões e **Esc** cancela. Escolha **Usar Tab** para atribuir essa tecla.

No **F1 → Ajustes** nativo, escolha o monitor e a apresentação em **Tela** e a saída em **Áudio**. Feche o jogo e reabra pelo launcher para aplicar essas opções e o filtro anisotrópico em **Gráficos**. O número do monitor segue a ordem do SDL e pode mudar ao reconectar as telas. Saídas de áudio com nomes iguais compartilham uma opção. Se a saída não estiver disponível, o jogo tenta a padrão. A apresentação automática preserva a preferência por Mailbox. VSync usa FIFO. Imediato pode causar cortes na imagem. Modos indisponíveis usam FIFO. `LARECOMP_VK_PRESENT` tem prioridade.

- No launcher, **Configurações → Configurações do jogo → Áudio → Áudio dos vídeos** ativa a trilha sonora dos créditos do jogo base.
- **Áudio → Música das pistas** — Desative a opção para silenciar a música das pistas e da Superestrela sem desligar os efeitos sonoros.
- **Áudio → Canais de áudio** — O padrão é estéreo. O modo 5.1 experimental volta para estéreo quando não há seis canais disponíveis. A opção automática solicita 5.1 se a SDL detectar pelo menos seis canais. Reabra o jogo pelo launcher para aplicar a mudança.
- **Avançado → Pular quadros** — Ative a opção para reutilizar imagens já renderizadas quando uma corrida solo ou em tela dividida ficar lenta. A opção vem desativada.

Para mudar a câmera de um jogador, abra as estatísticas do kart ou pause o jogo e incline o analógico direito para um dos lados. Escolha terceira pessoa (padrão) ou primeira pessoa pelo veículo ou pelo personagem. Clique no painel de câmera do jogador ou pressione o analógico de um Joy-Con na horizontal para alternar as vistas.

Em **Controles → Calibrar analógicos**, solte os dois analógicos do primeiro controle e selecione **Iniciar**. Um par de Joy-Con conta como um controle. Após meio segundo, o jogo mede o maior desvio radial por dois segundos e sugere um ponto percentual acima do valor arredondado para cima. Selecione **Aplicar** para mudar a zona morta de todos os controles. Se o valor ultrapassar 50% ou faltarem amostras, repita a medição.

**Jogabilidade → Câmera P1** usa a mesma seleção do menu de pausa para o primeiro jogador durante a sessão. **Avançado** mostra a taxa de renderização, o tempo médio por quadro e a taxa de saída com quadros gerados. Com um provedor ativo, a interpolação interna de 120 FPS fica suspensa. Se o provedor não informar a contagem, **Quadros enviados** indica quantos quadros o jogo enviou ao provedor. Os valores são atualizados a cada segundo enquanto o menu está aberto e não medem a velocidade da simulação.

**Controles → Teste de controle** mostra botões, gatilhos e analógicos do primeiro controle SDL. Os comandos continuam navegando no menu. **Interface → Reduzir animações** desativa os deslizes de página e os pulsos de seleção do F1.

**Tela → Ocultar cursor** vem ativado. Em tela cheia, o ponteiro some após dois segundos de inatividade. Usar o mouse, abrir o menu F1 ou sair da tela cheia faz o ponteiro voltar.

Para mudar um mapeamento, selecione o comando em **Configurações → Configurações do jogo → Controles** e pressione a tecla ou o botão no dispositivo correspondente. Em **Configurações do launcher**, você pode trocar a paleta ou ativar **Cantos arredondados**.

## Conta Infinity

**Online → Infinity** faz o login com o Discord. A aba Online abre na Steam: o launcher só contata o Infinity depois que você o escolhe ou tem uma conta. O servidor oficial é mantido pelo InfinityMP, em São Paulo, Brasil. Relate problemas nas [issues do projeto](https://github.com/Vnnc1/MK8-online/issues) e diga se jogou por conexão direta ou pelo relay.

1. Escolha **Entrar com o Discord** e conclua no navegador. Confira se a página mostra o mesmo código do launcher.
2. Aceite as regras. O login coloca você no servidor do Infinity no Discord, e sua conta do Discord precisa ter pelo menos 7 dias.
3. Escolha um gamertag se este for seu primeiro jogo do Infinity.

Depois do login, o launcher seleciona o primeiro servidor oficial com vaga e volta para **Jogar**, que mostra o servidor abaixo de **Iniciar jogo**. **Iniciar jogo** reserva seu lugar nele, ou coloca você na fila quando ele está cheio (o botão passa a mostrar **Sair da fila**), e abre o jogo; depois escolha **Jogar on-line** no jogo. **Iniciar offline**, pela seta, não precisa de conta.

> [!NOTE]
> Se algo falhar, use **Iniciar offline** e relate o problema nas [issues do projeto](https://github.com/Vnnc1/MK8-online/issues).

Para jogar em outro servidor, escolha **Trocar servidor** e depois **Usar este servidor**. Os oficiais aparecem primeiro; abra **Servidores da comunidade** para ver os de outras pessoas. O launcher guarda sua escolha até você entrar com o Discord de novo.

Em uma sessão do Infinity, escolha **F1 → Online → Abrir Infinity** para ver quantas pessoas estão no servidor, as salas abertas a todos com a pista em jogo, a sua sala com o ID dela e os seus amigos. Uma sala de amigos só aparece para quem está nela. Para entrar em uma corrida ou na partida de um amigo, use o **Jogar on-line** do jogo. Um servidor anterior ao DeluxeKartMP 0.3.0 não lista as salas ali.

Em uma sessão do Rustendo, **F1 → Online** mostra seu nome de jogador. Escolha **Abrir Rustendo** para ver seus amigos. O Rustendo não lista salas nesse menu.

Só é possível jogar online enquanto você estiver no servidor do Discord. Todos os jogos do Infinity neste computador usam a mesma conta, então **Sair do Infinity** sai de todos eles. Ela fica criptografada para o seu usuário do Windows ou, no Linux, em um arquivo que só o seu usuário pode ler.

## Conta Rustendo

O Rustendo é o nosso próprio servidor online, ainda **experimental**: pode ter bugs e quedas. O servidor fica em Falkenstein, Alemanha. Você precisa de uma conta em [rustendo.network](https://rustendo.network) com o e-mail confirmado.

1. Abra **Online → Rustendo** e escolha **Entrar no Rustendo**. O login abre no navegador; se você o fechou, escolha **Abrir o navegador de novo**.
2. Depois de entrar, escolha **Jogar no Rustendo**.

Seus amigos do Rustendo aparecem no jogo, mas entrar na sala de um amigo pela lista de amigos ainda não funciona. **Sair do Rustendo** esquece a conta neste computador. Ela fica criptografada para o seu usuário do Windows ou, no Linux, em um arquivo que só o seu usuário pode ler.

## Qual servidor usar

Os dois servidores continuam liberados, e você pode usar qualquer um. O launcher mede em segundo plano quanto cada servidor de jogo demora para responder da sua conexão (o Infinity em São Paulo, Brasil; o Rustendo em Falkenstein, Alemanha) e recomenda um: na aba **Online**, no aviso da primeira vez que uma nova versão do launcher abre e em uma notificação quando a recomendação muda. Em geral, quem joga da América do Sul fica melhor no Infinity, e quem joga da Europa, no Rustendo; a América do Norte ainda não tem servidor próprio. A corrida liga os jogadores direto entre si, então a distância entre vocês pesa mais na corrida; a distância até o servidor pesa ao achar e entrar em salas.

A medição só abre uma conexão com cada servidor de jogo e não envia dados sobre você. O launcher mede de novo a cada 30 minutos enquanto está aberto.

## Salas Steam com amigos

Na branch `fix-chore`, você pode jogar sem abrir o Spacewar. Desative **Configurações → Configurações do launcher → Integração com a Steam**. Se a Steam já estiver conectada, reinicie o launcher. Para usar as salas Steam, ative a integração de novo.

Cada jogador precisa do próprio jogo preparado (mesma versão 4.0.1 e configuração de DLC, com CTGP Deluxe desativado), de um Mii e da Steam aberta. Abra **Online → Steam** para ver convites e salas. A Steam mostra o launcher como **Spacewar** (AppID 480, o aplicativo de testes da Steam). O launcher lista as salas de MK8-online de amigos conforme a presença deles na Steam fica disponível. Escolha **Entrar** ou aceite um convite para se conectar à sala Steam antes de o anfitrião aparecer na lista LAN do jogo.

1. Como anfitrião, escolha **Online → Steam → Criar sala**, depois **Convidar** ao lado do amigo em **Amigos da Steam**, ou use **Convidar pela Steam**. O jogo do anfitrião abre e cria a sala LAN.
2. **Amigo:** aceite o convite no launcher (**Aceitar**), no chat da Steam ou com **Entrar** na sala do amigo e escolha **um ou dois jogadores locais**. O jogo abre a lista de salas LAN e entra; com dois jogadores, o segundo se registra e escolhe o Mii antes.
3. Todos escolhem personagem e kart; o anfitrião define as regras.

Se a entrada automática parar, continue à mão: no menu principal, segure **L + R** e clique o **analógico esquerdo** para mostrar **LAN Play**. O anfitrião usa **Create Room**; os convidados escolhem a sala em **Lobby**.

**DLL Steam:** o launcher tenta a DLL configurada, a pasta de dados e a pasta do executável e depois procura nas bibliotecas Steam instaladas, passando à próxima candidata se uma não inicializar as interfaces necessárias. Se ainda faltar `SteamAPI_SteamFriends_v017`, aponte `MK8_STEAM_DLL` para o caminho completo de uma `steam_api64.dll` compatível (`libsteam_api.so` no Linux) e reabra o launcher.

**Limites conhecidos:** um amigo com o launcher fechado verá a Steam tentar abrir o Spacewar; abra o launcher e use **Entrar**. Uma corrida completa entre dois PCs ainda não foi qualificada, e só dois jogadores foram testados (o jogo aceita até 12 em LAN).

## DLC Booster Course Pass

Importe na preparação (**Arquivos do jogo**) ou depois em **Jogar → Conteúdo adicional → Booster Course Pass**: selecione o NSP ou NSZ do Booster Course Pass v65536 (título `0100152000023001`) e, se necessário, suas chaves, e use **Importar DLC NSP/NSZ…**. O importador confere os hashes dos NCAs, o CNMT e os arquivos extraídos. Uma reinstalação com falha preserva a instalação anterior.

Em **Jogar → Conteúdo adicional → Booster Course Pass**, use o interruptor depois que o launcher verificar a instalação. Novas importações começam desativadas. Se a verificação falhar, desative a DLC para jogar o jogo base enquanto corrige a importação. Seus arquivos e saves ficam no lugar. **Reinstalar ou selecionar outro NSP/NSZ** permite escolher outro pacote. O launcher substitui os arquivos depois de validá-los.

## Pacote de pistas CTGP Deluxe

O CTGP Deluxe 1.1.1 foi feito para o MK8 3.0.3. O MK8-online adapta seus recursos de pistas ao 4.0.1 sem executar o plugin original. A compatibilidade é incompleta: persistem bugs por pista, defeitos gráficos e quedas de desempenho.

1. Baixe o CTGP Deluxe em [ctgpdx.com](https://www.ctgpdx.com/download) (uso pessoal) e extraia.
2. **Jogar → Conteúdo adicional → CTGP Deluxe**: escolha a pasta extraída (a que tem `atmosphere/`) e clique em **Importar CTGP…**. No mesmo disco da pasta de dados leva segundos e não ocupa espaço extra (hardlinks). Escolha onde ficam as pistas:
   - **Em 16 copas novas (padrão)** — as 64 pistas em mais duas páginas de copas (L/R), com nomes, imagens, músicas e ícones próprios.
   - **No lugar das copas do jogo base** — 48 pistas, +16 com o DLC.
   - **No lugar das copas do DLC** — 48 pistas ao lado das 48 originais; requer o Booster Course Pass.
3. Em **Jogar → Conteúdo adicional → CTGP Deluxe**, ligue o interruptor depois que o launcher verificar a importação. Uma nova importação começa desativada. Desligue o interruptor para jogar o jogo original. Com o CTGP ligado, o jogo usa saves próprios, criados uma vez como cópia dos seus.

Com o CTGP Deluxe ativado, **Iniciar jogo** abre offline e mantém a configuração da DLC. Os menus próprios e o botão aleatório do CTGP não estão disponíveis. Os fantasmas de staff são os da pista original. O MK8-online não distribui o CTGP.

Se você importou o pacote antes da 0.7.1, selecione a mesma pasta extraída do CTGP em **Importar novamente…** para atualizar as cores das copas, músicas, nomes localizados das pistas e rótulos dos consoles. Seu save do CTGP é preservado.

## Mods de RomFS

**Usa a versão 0.8.1?** Abra **Jogar → Conteúdo adicional → Mods RomFS**. Escolha **Instalar de um ZIP**, dê um nome ao mod e selecione o arquivo. Você também pode usar **Abrir pasta de mods** para instalar manualmente em `<nome do mod>/romfs/`. Ative o mod antes de iniciar o jogo.

**Na branch `fix-chore`**, você também pode explorar o GameBanana, instalar arquivos RAR e 7Z e usar [variantes nativas](#variantes-cosméticas-nativas).

**Explorar GameBanana** abre o catálogo público de MK8 Deluxe em **Jogar → Conteúdo adicional → Mods RomFS**. Ao abrir o catálogo, o launcher consulta o GameBanana para obter a lista e as imagens. A pesquisa envia o título e os filtros. Os mods locais continuam disponíveis sem internet.

1. Escolha **Mods → Skins → Characters** e um piloto, **Courses** para pistas ou **Sons e música → Soundtrack** para músicas. As categorias vêm do GameBanana e mantêm os nomes originais. Em janelas estreitas, use o menu de categorias.
2. Pesquise na categoria atual, ordene os resultados ou mude de página. **Pesquisar por nome da pista** preenche a busca por título. Mods que omitem o nome ou usam outra grafia podem ficar de fora.
3. Abra a página do mod e confira os requisitos e as instruções do autor em **Ver no GameBanana**. Escolha **Baixar** ao lado do arquivo desejado. **Abrir downloads** mostra a pasta `gamebanana/` dentro da pasta de dados do launcher.
4. Após baixar um ZIP, RAR ou 7Z, escolha **Instalar de um arquivo**, revise o nome sugerido ou selecione as pastas e confirme. O download por si só mantém a lista de mods instalados intacta.

O launcher baixa arquivos ZIP, RAR e 7Z de até 4 GiB com as verificações do GameBanana concluídas e aprovadas. Confere o tamanho e a soma de verificação e mantém pelo menos 4 GiB livres. Essas verificações não garantem segurança nem compatibilidade. Prefira autores de confiança e confira se o mod funciona com RomFS na versão 4.0.1. O launcher reaproveita um arquivo idêntico. Se houver um arquivo diferente com o mesmo nome, mova-o antes de tentar novamente.

Use mods feitos para o MK8 Deluxe 4.0.1. Em **Jogar → Conteúdo adicional → Mods RomFS**, escolha **Instalar de um arquivo**, selecione um ZIP, RAR ou 7Z e informe o nome do mod. Use um arquivo sem senha e sem divisão em partes. Ele pode conter uma pasta `romfs/` ou pastas de recursos como `Driver/`, `Audio/` e `Model/`, inclusive dentro de outra pasta. Mods novos começam desativados. RAR e 7Z exigem o leitor de arquivos compactados do sistema. Se estiver indisponível, use um ZIP ou instale manualmente. **Abrir pasta de mods** também permite instalar manualmente em `<nome do mod>/romfs/`.

Se houver várias pastas `romfs/`, **Escolher mods do pacote** substitui o campo de nome. Filtre por pasta ou seção e use **Selecionar visíveis** para acrescentar os resultados à seleção. O seletor conta as pastas marcadas que o filtro ocultou. **Instalar** inclui essas pastas e **Limpar seleção** também as desmarca. Cada pasta pode ser ativada separadamente. O seletor numera nomes repetidos e mostra quantas das 128 vagas estão livres. Mods desativados também ocupam vagas.

Com o jogo aberto, você pode buscar mods instalados e reabrir o GameBanana para cancelar um download. Feche o jogo antes de instalar ou editar mods. Use **Limpar filtros** para ver a ordem completa antes de mover um mod.

Em builds com o seletor nativo, deixe **Usar os pilotos como variantes** marcado para escolher os pilotos compatíveis ao lado dos originais. Desmarque para usar essas pastas como substituições comuns. Ative os mods desejados após a instalação. Uma coletânea com uma só pasta `romfs/` é instalada como um único mod. Depois da instalação, escolha os pilotos em **Usar como → Variante**.

O importador procura retratos PNG ao lado da pasta `romfs/` de cada piloto. Para um único modelo, reconhece `tc_Chara_…^l.png` (seleção), `tc_MapChara_…^l.png` (minimapa) e `tc_edChara_…^l.png` (resultados), inclusive para cores numeradas. Os PNGs correspondentes em `romfs/UI/` têm prioridade sobre os retratos dos arquivos de menu. O jogo usa um ícone genérico para cada retrato ausente. Os originais ficam intactos. Se o conjunto ultrapassar o limite do menu, o launcher tenta miniaturas de seleção de 96 e depois de 64 pixels. Se ainda faltar espaço, desative algumas variantes.

Use **Buscar nos mods instalados** para localizar um mod pelo nome. Marque **Somente ativos** para limitar a busca aos mods ativos. Os números continuam indicando a ordem de carregamento completa. Se houver linhas ocultas, limpe os filtros para mudar a ordem dos mods.

Use a tabela para ativar, renomear, excluir ou mudar a ordem dos mods. As mudanças valem na próxima execução. Os mods mais abaixo têm prioridade quando substituem o mesmo arquivo. Quando uma falha deixa um registro de mods, o launcher tenta reproduzi-la automaticamente até a tela de título, offline e num perfil de teste. Ele desativa o mod ou a combinação que conseguiu isolar e mostra o resultado com a opção **Abrir log**. Se o teste não isolar a falha, a mensagem lista todos os mods ativos que foram desativados para recuperar o jogo. Falhas durante uma corrida ou online podem exigir o cenário original para reprodução.

Os mods ativos carregam com **Iniciar jogo** e com **Iniciar offline**. No online, use apenas mods cosméticos.

Só arquivos de RomFS são carregados: patches de ExeFS, patches IPS, cheats e plugins executáveis não funcionam. Um mod em **Substituição** que troca o layout do menu (`UI/cmn/common.sarc` ou `menu.sarc`) desliga a entrada nativa do Menu do launcher enquanto estiver ativo. Combine os mods instalados à mão com seus amigos da Steam. Para o CTGP Deluxe, use o importador acima.

### Variantes cosméticas nativas

Nas compilações de desenvolvimento com o seletor, uma aparência alternativa de personagem ou veículo usa a posição e os atributos do original. Prepare o MK8 Deluxe 4.0.1 uma vez com um launcher compatível. Se a biblioteca do jogo for anterior ao seletor, escolha **Instalar → Atualizar a build** para fazer uma preparação completa. As substituições mantêm o comportamento anterior até você mudar a opção **Usar como**. Depois, basta trocar os mods e reiniciar o jogo.

1. Abra **Jogar → Conteúdo adicional → Mods RomFS**. Instale um ZIP, RAR ou 7Z de confiança ou use uma pasta existente. Os mods importados começam desativados. A coluna **Ativo** e a ordem de carregamento independem de **Usar como**.
2. Clique no botão em **Usar como** para analisar o mod. **Substituição** aplica os arquivos em todo o jogo. Para um piloto, kart, pneu ou planador compatível, escolha **Variante**. Em **Pilotos do pacote**, escolha os pilotos ou as cores e edite os nomes. **Selecionar visíveis** e **Desmarcar visíveis** afetam só as linhas exibidas pelo filtro. As linhas indisponíveis explicam o motivo. Salve e ative o mod.
3. Para um mod separado de nomes, retratos, vozes, cores dos veículos ou miniaturas de peças, configure primeiro o piloto. No mod separado, escolha **Complemento**, selecione a variante de destino e marque os arquivos desejados. Ative os dois mods. O complemento não cria uma opção própria no seletor.
4. Use **Iniciar jogo** ou **Iniciar offline**. Selecione o piloto original para ver as opções ou pressione **X** no kart, pneu ou planador original. **L/R** mudam a página de pilotos. Para voltar à aparência do jogo, escolha o original. Os desbloqueios do jogo continuam valendo.

O seletor compara os arquivos de menu do mod com os da instalação 4.0.1. Ele usa os nomes e retratos alterados de modelos e cores compatíveis e mantém os menus e os demais pilotos intactos. Cada piloto pode ter retratos diferentes na seleção, no minimapa e nos resultados. Os complementos vinculados têm prioridade para os recursos escolhidos.

O nome que você digita para cada piloto tem prioridade. Apague o texto para voltar ao nome sugerido. O launcher procura o nome no seu idioma e depois em inglês. Se a coletânea não alterar o nome, o seletor combina o nome do pacote com o piloto ou a cor original. Quando várias opções usam o mesmo modelo, elas mantêm o nome do pacote até você definir nomes individuais.

Mantenha os nomes originais dos arquivos dos pilotos de DLC. O seletor reconhece `Driver/DrvChr01.szs` a `Driver/DrvChr08.szs` e os arquivos numerados correspondentes de trajes e vozes. Por exemplo, um mod com `Driver/DrvChr08.szs` aparece entre as opções da Pauline.

Desative o mod para ocultar as opções dele. Volte a **Substituição** para aplicar todos os arquivos globalmente. O launcher guarda a configuração da variante e preserva os vínculos ao renomear o mod. Mantenha as demais substituições em outra pasta, pois o seletor reserva o mod inteiro. Arquivos `variant.json` existentes continuam funcionando.

Se uma instalação antiga indicar um ID de variante duplicado, deixe apenas uma das variantes em conflito ativa e confira os complementos dela antes de jogar. Renomear a pasta preserva o ID.

O seletor aceita até quatro jogadores locais. Em uma corrida em rede, cada PC aplica as variantes apenas aos seus jogadores locais. O jogo envia os IDs originais de piloto e peças. Os demais jogadores veem seu piloto e suas peças originais mesmo que tenham os mesmos mods. Eles não precisam instalar os seus. Mods em **Substituição** continuam valendo para todos os pilotos no PC em que estão ativos. O suporte a Infinity e Rustendo é experimental.

O seletor fica desligado com CTGP, modo de 5–8 jogadores, partidas sem mods ou layouts de menu conflitantes. Neste runtime os mods marcados ficam fora das substituições globais mesmo com o seletor desligado. Roupas de Mii não são compatíveis. Se a preparação falhar, confira o marcador e desative o mod afetado. As preferências cosméticas ficam separadas dos saves.

## Fontes do console

Por padrão, os diálogos usam fontes substitutas (Segoe UI antes de Arial no Windows). Para usar fontes extraídas do seu próprio Switch:

1. Com homebrew funcionando, coloque o `.nro` dos [releases do SharedFontDumper](https://github.com/simontime/SharedFontDumper/releases) em `switch/` no SD e abra pelo Homebrew Menu. Pressione **A** para extrair TTFs individuais e **+** para sair.
2. Copie a pasta `fonts` do SD para o PC.
3. Em **Jogar → Conteúdo adicional → Fontes do jogo**, use **Importar pasta de fontes**. É necessário `FontStandard.ttf` ou `nintendo_udsg-r_std_003.ttf/.bfttf`; fontes regionais/de botões são opcionais.

O interruptor **Usar fontes importadas** seleciona as fontes do console. Desligue para usar a fonte do sistema e manter os arquivos importados. As mudanças valem no próximo início. `shared_font.bin` e arquivos de firmware não são aceitos.

## Relatar um problema

Em **Suporte → Modo de depuração**, escolha um perfil antes de iniciar o jogo. **Geral** registra threads em esperas prolongadas. **Desempenho** também registra memória de vídeo e texturas. **Gráficos** acrescenta detalhes dos alvos de renderização em esperas longas por shaders. **Controles** conta leituras e registra os botões usados pelo jogador 2 em cada intervalo.

A depuração pode afetar o desempenho. Vale para uma execução. Escolha **Desativado** para cancelar. Se o launcher indicar que o jogo precisa de atualização para usar **F10**, prepare-o novamente uma vez. Trocar de perfil dispensa recompilação. Mantenha pelo menos 4,25 GiB livres.

1. Se quiser incluir uma imagem da janela do jogo, marque a opção antes de jogar. Ela vem desmarcada. A captura pode causar uma breve pausa e mostrar nomes de jogadores sem ocultá-los.
2. Pressione **F10** assim que perceber o problema. O registro inclui até 30 segundos anteriores (limite de 4.096 quadros) e cinco segundos seguintes. A imagem opcional mostra o próximo quadro apresentado. Se o jogo parar de apresentar quadros, use o relatório de travamento do launcher.
3. Aguarde cinco segundos com o jogo em execução. Nesse intervalo, novas solicitações são ignoradas. É possível registrar até três incidentes por execução.
4. Gere o relatório antes de fechar o launcher ou iniciar outra partida. Se você ativou as capturas, pode omitir as imagens deste ZIP sem alterar a próxima execução. A aba Suporte mostra quantas imagens entraram no último ZIP. Confira o arquivo antes de compartilhá-lo. Ele inclui o perfil usado e dados de hardware. O modo não grava vídeo, áudio ou sequências de comandos nem envia o relatório automaticamente.

Com o runtime atualizado, o primeiro intervalo entre quadros acima de 100 ms e abaixo de 2 s durante uma pista gera `hitch.log` automaticamente. O detector aguarda cinco segundos após a entrada na pista ou uma pausa de pelo menos dois segundos. Ignora o menu identificado como Gu_Menu e as capturas manuais em andamento. Esse registro usa o mesmo histórico, sem imagem, e preserva os três registros de F10. Use F10 para problemas visuais que não afetam o tempo entre quadros.

Em **Suporte → Gerar relatório**, crie o ZIP de diagnóstico e anexe a uma [issue](https://github.com/Vnnc1/MK8-online/issues) com CPU/GPU, versão do launcher, o que você fez e o que aconteceu. Para multijogador, anexe relatórios dos **dois** PCs. Os relatórios incluem logs do jogo, da build, das ferramentas e do DLC; caminhos pessoais e nomes de conta são ocultados, e saves e chaves ficam de fora. Revise os anexos antes de compartilhar. Nunca publique ROMs, chaves do console ou arquivos privados.

A aba **Suporte** também prepara um rascunho de issue no GitHub para você revisar e publicar; nada é enviado automaticamente.

Se o jogo travar, deixe a janela aberta e volte ao launcher com **Alt+Tab**. Use **Suporte → Gerar relatório** antes de fechar o jogo. O launcher solicita uma captura das threads do jogo em execução e cria o ZIP mesmo se o tempo de espera acabar. Erros de inicialização podem incluir a etapa da falha, o executável e o diretório de trabalho envolvidos. Se o Vulkan perder o dispositivo, o `game.log` inclui um resumo de até 64 tentativas recentes de submissão.

## Solução de problemas

| Sintoma | O que fazer |
| --- | --- |
| A build parou com a mensagem `MAX_PATH` do RomFS | Instale a 0.5.0 ou mais nova, mantenha a mesma pasta de dados e tente de novo em **Instalar → Preparar jogo**. O trabalho concluído é reaproveitado. |
| O jogo fecha inesperadamente | O launcher mostra a última mensagem fatal do runtime e guarda um ZIP de diagnóstico em **Suporte**. Anexe-o a uma issue. |
| O launcher abre com a janela em branco no Ubuntu | As versões de desenvolvimento incluem uma [correção na inicialização](STATUS.md) que dispensa recompilar o jogo. |
| Uma correção da versão nova não aparece | Escolha **Atualizar a build** em **Instalar → Preparar jogo**. A maioria das correções do runtime exige recompilação. |
| Engasgo na primeira vez que um efeito aparece | Esperado com cache de shaders frio; o cache em disco ajuda nas corridas seguintes. |
| Lista de amigos Steam vazia ou falta `SteamAPI_SteamFriends_v017` | Veja [DLL Steam](#salas-steam-com-amigos). |
| O controle não responde | Informe o modelo e o tipo de conexão junto com o relatório de **Suporte**. |
| Linux: **Ferramentas** diz que o Python 3.12 não foi encontrado | Desde a 0.7.1, o launcher baixa um Python 3.12 privado quando o sistema não tem um. Se o erro aparecer, confira a conexão, ou defina `MK8_PYTHON312` com o caminho de um Python 3.12 e reabra o launcher. O launcher também procura instalações do uv em `UV_PYTHON_INSTALL_DIR` ou `XDG_DATA_HOME/uv/python`. |
