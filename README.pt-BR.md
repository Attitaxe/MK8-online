<div align="center">

<img src="docs/tag-ratone-tend.png" alt="RatOne — criador e mantenedor do MK8-online" width="560">

# MK8-online

### Prepare uma vez. Corra nativamente. Conecte-se com amigos.

**Criado e mantido por [RatOne](https://github.com/Vnnc1)**

[English](README.md) · **Português (Brasil)**

![Versão](https://img.shields.io/badge/Vers%C3%A3o-0.8.1-ef795d)
![Estado](https://img.shields.io/badge/Estado-Teste_p%C3%BAblico-e6a23c)
![Plataformas](https://img.shields.io/badge/Windows_x64-Linux_amd64_%28experimental%29-0078D6)
![Gráficos](https://img.shields.io/badge/Gr%C3%A1ficos-Vulkan-AC162C)
[![Licença](https://img.shields.io/badge/Licen%C3%A7a-GPL--3.0--or--later-blue)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-Entrar-5865F2?logo=discord&logoColor=white)](https://discord.gg/Ge6uuhhd7s)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Apoiar-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/vnnic)

[Download](https://github.com/Vnnc1/MK8-online/releases) · [Guia do usuário](docs/pt-BR/GUIDE.md) · [Estado](docs/pt-BR/STATUS.md) · [Roteiro](docs/pt-BR/ROADMAP.md) · [Relatar um problema](https://github.com/Vnnc1/MK8-online/issues) · [Discord](https://discord.gg/Ge6uuhhd7s) · [Apoiar no Ko-fi](https://ko-fi.com/vnnic)

</div>

O MK8-online é uma recompilação estática experimental do **Mario Kart 8 Deluxe 4.0.1** para Windows x64 e Linux amd64. O executável AArch64 do jogo é traduzido para C e compilado no seu PC. Um runtime Vulkan fornece gráficos, áudio, entrada e serviços de sistema. Um launcher em Rust/Tauri cuida da preparação, das builds, das atualizações, dos Miis e do jogo online.

> [!IMPORTANT]
> Use seus próprios arquivos do jogo e as chaves do seu console. O repositório e as releases não incluem ROMs, recursos do jogo, chaves, saves nem código recompilado do jogo. A compilação acontece localmente, a partir dos seus arquivos.

## Recursos

- **Build nativa:** o jogo roda como executável nativo de Windows ou Linux, sem emulador.
- **Launcher guiado:** instalação, build do jogo, atualizações, desinstalação e relatórios de diagnóstico, em inglês, português do Brasil e espanhol. As ferramentas herdam o idioma selecionado no launcher; idiomas sem suporte usam inglês.
- A presença opcional no Discord mostra o tempo de jogo, o menu principal e o total de jogadores humanos em todos os PCs nas salas e corridas. As corridas também mostram a pista com a foto e o ícone da copa, o modo e, online, a sala. Cada jogador em tela dividida conta separadamente. A CPU fica de fora.
- **Criador de Mii:** seu Mii aparece nos retratos, nas roupas, no piloto e no minimapa do jogo. Na prévia, o corpo toca as animações do próprio jogo e mostra a altura e o porte escolhidos. A prévia 3D inicia ao abrir o editor de Mii. No Linux, se o processo da página do WebKit falhar, o launcher recarrega a página uma vez e desativa o WebGL até fechar a janela. Alterações não salvas podem ser perdidas.
- Para **jogar online**, escolha **Infinity** ou **Rustendo (Experimental)** em **Jogar** e selecione **Iniciar jogo**. O launcher recomenda o servidor que responde mais rápido. A seta ao lado de **Iniciar jogo** oferece a opção **Iniciar offline**. Também é possível jogar com amigos em **Online → Steam** ou no modo LAN do jogo. Em **Configurações → Configurações do launcher**, desative **Integração com a Steam** para jogar sem abrir o Spacewar. Se a Steam já estiver conectada, reinicie o launcher.
- **Gráficos:** escala da resolução interna com FSR 1/3/4 e DLSS, filtragem anisotrópica até 16x, além de ultrawide e geração de quadros experimentais. A distância da câmera e o enquadramento ultrawide também funcionam no VS local em equipes, nos cinco modos de batalha local e no VS mundial online com um jogador local. A iluminação agora acompanha as mudanças de resolução interna do jogo em Ice Ice Outpost. A correção de bloom em resoluções ampliadas também cobre as luzes das árvores em Vancouver Velocity. O cinema do MKTV também mantém a iluminação ao voltar de corridas VS. No Linux, selecione FSR 3 ou 4 na página FSR. As configurações mostram a alternativa e o último método informado pelo jogo.
- **Seletor de câmera:** Cada jogador local começa em terceira pessoa. Abra as estatísticas do kart ou pause o jogo e incline o analógico direito para um dos lados para escolher terceira pessoa, primeira pessoa (veículo) ou primeira pessoa (personagem). Com um Joy-Con na horizontal, pressione o analógico para avançar para a próxima vista. Clicar no painel de câmera também avança a vista daquele jogador.
- **Controles:** controles SDL, teclado, Pro Controller e Joy-Con do Switch, com vibração HD, direção por movimento e tela dividida local. No Windows, pressione o botão vermelho SYNC no Wii Remote ou Wii U Pro Controller novo e selecione **Configurações → Configurações do launcher → Parear controle**. A vibração fica desativada nos dois modelos. Solte os botões mantidos durante a reconexão antes de apertá-los de novo. Segure o [Wii Remote Plus](docs/pt-BR/log/controllers.md#wii-remote-plus) na horizontal, com o direcional à esquerda. Use 2 para confirmar e 1 para voltar. Os botões compartilhados dos menus acompanham automaticamente o controle Xbox ou PlayStation do jogador 1. Também é possível escolher os ícones em Controles sem alterar o mapeamento. Clicar na tela de título mantém o controle do jogador 1. Veja o [guia de controles](docs/pt-BR/GUIDE.md#controles) para usar a direção por movimento com a Entrada Steam no Windows. O menu de configurações do jogo oferece quatro temas nativos e troca de seção por L/R. As ações do F1 nativo têm um degradê branco com destaque dourado no centro ao selecionar. O seletor de categoria é mais alto que as opções abaixo dele. O F1 inclui medição da zona morta, câmera do primeiro jogador, taxas de quadros e três perfis de mods. Abra **F1 → Mods** para ativar ou desativar mods RomFS, mudar a ordem e conferir qual tem prioridade nos arquivos em comum. **F1 → Sair** permite reiniciar o jogo, voltar ao launcher aberto ou fechar as duas janelas. Por padrão, Home/Guide abre as configurações. Desative **Botão Home abre as configurações** em Controles para deixar o botão com o sistema. Menos + Mais e F1 continuam funcionando. Alternar do controle para o teclado durante a navegação no menu não dispara mais a asserção de tecla do ImGui.
- **Tela dividida** [ajusta a renderização](docs/pt-BR/log/performance.md#tela-dividida-local) automaticamente conforme o número de jogadores locais e a opção de 60 FPS. Para ver a frequência média de atualização por câmera e a meta, ative **Interface → Mostrar FPS** antes da corrida.
- **Pular quadros** reutiliza vistas quando a renderização atrasa no modo solo ou em tela dividida. Também detecta a alternância de quadros lentos e rápidos, como 23 ms e 17 ms. Ative em **F1 → Ajustes → Avançado**. A opção começa desativada.
- **F1 nativo:** escolha monitor, apresentação e dispositivo de áudio. No launcher, ative a opção experimental 5.1 Surround em Ajustes → Áudio. O renderizador estéreo original é usado por padrão e quando os seis canais estão indisponíveis. O F1 também oferece Automático, que solicita 5.1 quando a SDL informa seis canais ou mais. Feche o jogo e reabra pelo launcher para aplicar essas opções, o filtro anisotrópico ou alterações nas variantes de mods. Em Interface, reduza as animações do menu.
- **Tela cheia:** o ponteiro do mouse é ocultado por padrão quando fica parado. A opção fica em F1 → Ajustes → Tela.
- **Música das pistas:** desligue a opção nos ajustes de áudio para silenciar as faixas e a música da Superestrela, mantendo os efeitos sonoros.
- **Conteúdo extra:** DLC Booster Course Pass opcional e pacote de pistas CTGP Deluxe experimental, ambos a partir dos seus arquivos, além de mods de RomFS que você mesmo instala (texturas, modelos, músicas). Por padrão, o launcher adiciona 16 copas do CTGP com nomes localizados para as pistas e rótulos dos consoles.
- **DSU:** Controles XInput podem receber movimento de um servidor DSU local. Veja o [guia de controles](docs/pt-BR/GUIDE.md#controles).

Desde a 0.8.0, o launcher indica os tamanhos encontrado e esperado dos arquivos da DLC ou apontam divergência de SHA-256 quando os tamanhos coincidem.

## Download

| Plataforma | Pacote |
| --- | --- |
| Windows x64 | [Instalador](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-setup.exe) · [ZIP portátil](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-windows-x64-portable.zip) |
| Linux amd64 (experimental) | [AppImage](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.AppImage) · [tar.gz](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.tar.gz) · [Guia Linux](docs/pt-BR/LINUX.md) |

[Versão pública 0.8.1](https://github.com/Vnnc1/MK8-online/releases/tag/v0.8.1) · [Notas da versão 0.8.1](docs/releases/0.8.1.md) · [Todas as versões](https://github.com/Vnnc1/MK8-online/releases)

Desde a 0.8.0, no Ubuntu 24.04, **Preparar jogo** pode pedir autorização pelo sistema para instalar os pacotes ausentes. A preparação continua após a verificação.

No Linux sem Python 3.12, o launcher da 0.8.0 instala o interpretador privado sem os links simbólicos opcionais que bloqueavam a preparação na 0.7.1.

**As builds de desenvolvimento** corrigem uma falha intermitente que podia deixar a janela do launcher em branco ou sem responder ao abrir, principalmente no Ubuntu. A correção dispensa recompilar o jogo.

Se o instalador encontrar outro AppImage de mesmo nome e conteúdo diferente, ele mostra o caminho e preserva o arquivo. Escolha outra pasta do programa. Uma cópia idêntica pode ser reutilizada.

**Steam Deck (novo, em testes):** no modo desktop, abra o AppImage e aceite criar o ambiente Ubuntu; ele prepara tudo sozinho e cria a entrada **MK8-online — Jogar** para adicionar à Steam no modo de jogo. [Passo a passo](docs/pt-BR/LINUX.md#steam-deck-ubuntu-via-distrobox)

No Bazzite e em outros sistemas OSTree com Distrobox, o pacote de desenvolvimento oferece o ambiente Ubuntu mesmo quando o launcher já abre no sistema.

## Requisitos

- Windows x64 com WebView2, ou Linux amd64 ([detalhes](docs/pt-BR/LINUX.md))
- GPU e driver com **Vulkan 1.3** ou mais novo
- Seu próprio jogo base, a **atualização 4.0.1** e o `prod.keys`
- Cerca de **28 GiB** livres em disco (SSD recomendado) e internet na primeira configuração
  - Após uma compilação completa bem-sucedida, o launcher verifica os espelhos antigos de `game-data` e remove duplicatas confirmadas. Hard links podem inflar a soma dos tamanhos das pastas. Preserve a pasta ativa mesmo que outra pareça mais recente.

## Início rápido

O launcher salva automaticamente os caminhos dos pacotes e das chaves em **Arquivos do jogo**.

1. Execute o instalador e escolha as pastas do aplicativo e dos dados. Não é preciso ser administrador.
2. Em **Instalar → Arquivos do jogo**, escolha **Pacotes do jogo** para extrair o jogo base e a atualização 4.0.1 com as chaves do console, ou **Pasta já extraída** para o launcher conferir o executável, os recursos e os metadados da 4.0.1.
3. Escolha **Preparar jogo**. O launcher baixa as ferramentas que faltam e compila o jogo na mesma operação. A primeira build leva cerca de 30 minutos. O jogo lê os recursos diretamente da pasta de uma nova importação de pacotes.
4. Crie um Mii ou importe um arquivo `.charinfo` em **Perfil Mii**. **Iniciar jogo** usa o servidor escolhido em **Jogar**. Faça login em **Online → Infinity** ou **Online → Rustendo**. Para jogar localmente, escolha **Iniciar offline** pela seta. Ao abrir um perfil salvo com a biblioteca de peças instalada, o launcher prepara os modelos que faltam para o jogo. Se o jogo estiver aberto durante a preparação dos modelos Mii, feche-o e reabra **Perfil Mii** para tentar novamente. Se a prévia 3D estiver indisponível, você ainda pode editar e salvar usando as opções numeradas.

Ao selecionar uma pasta já extraída, use uma com a atualização 4.0.1 aplicada. O launcher confere o `control.nacp` antes de preparar a build.

Após uma compilação bem-sucedida com pacotes, o launcher seleciona `imports/mk8-4.0.1/extracted` na pasta de dados para recompilações futuras. Mantenha essa pasta. Você pode remover as cópias locais dos pacotes do jogo base e da atualização se tiver cópias de segurança. O launcher reutiliza o DLC instalado em `dlc` separadamente. Guarde o pacote do DLC e as chaves para uma nova importação ou reparo.

Se você preparou o jogo antes da [correção do modo VS para 5–8 jogadores](docs/pt-BR/log/controllers.md), use **Preparar jogo** novamente para atualizar a biblioteca do jogo. A correção mantém os jogadores 5 a 8 registrados entre corridas e evita uma falha ao sair pelo menu de pausa.

Em **Configurações → Configurações do jogo → Controles**, ajuste a zona morta e a vibração ou selecione um comando e pressione o novo botão ou tecla.
Na janela de mapeamento do teclado, **Tab** navega pelos botões e **Esc** cancela. Escolha **Usar Tab** para atribuir essa tecla. A aba Jogar usa os últimos ajustes salvos e permite revisar as alterações pendentes.
Em **Imagem**, compare o bloom na N64 Rainbow Road ou ative os 60 FPS para três a oito jogadores locais. A 0.8.0 também oferece **Experimental → Tela dividida local para 5–8 jogadores**. Salve a configuração e reinicie o jogo. Esse modo ativa por padrão a gravação paralela de comandos em configurações compatíveis. Veja o [guia de gráficos](docs/pt-BR/GUIDE.md#gráficos).
Com os 60 FPS ativados, corridas de três ou quatro jogadores enviam lotes menores de trabalho à GPU automaticamente. Você pode deixar a opção experimental de envio desativada.
As configurações do jogo no launcher incluem descrições curtas, ficam bloqueadas durante a execução e são atualizadas quando o jogo fecha. Para excluir um Mii salvo, selecione-o em **Perfil Mii** e confirme usando o botão da lixeira.

Traga seu progresso da versão 4.0.1 por **Jogar → Saves → Importar save**. Escolha o jogo normal ou o CTGP Deluxe. [Guia de importação](docs/pt-BR/GUIDE.md#importar-saves)

Use **Jogar → Conteúdo adicional** para importar e ativar o Booster Course Pass ou o CTGP Deluxe, importar fontes do console ou instalar e gerenciar mods RomFS. Em **Mods RomFS → Explorar GameBanana**, pesquise por título, navegue pelas categorias e baixe arquivos. Escolha **Instalar de um arquivo** para mods em ZIP, RAR ou 7Z. Em coletâneas, selecione as pastas a instalar. Busque os mods instalados pelo nome ou marque **Somente ativos**. [Guia de mods](docs/pt-BR/GUIDE.md#mods-de-romfs)

Nesta branch de desenvolvimento, prepare o jogo uma vez. Para aplicar as correções do seletor e do minimapa a uma build existente, escolha **Instalar → Atualizar a build**. Abra **Jogar → Conteúdo adicional → Mods RomFS**. Em **Usar como**, escolha [Variante](docs/pt-BR/GUIDE.md#variantes-cosméticas-nativas) para manter um piloto ou uma peça ao lado do original. O seletor reconhece os oito pilotos de DLC com arquivos numerados. Quando o mod inclui vários pilotos, escolha quais exibir e edite os nomes em **Pilotos do pacote**. O seletor lê os retratos correspondentes em PNG e nos arquivos de menu do mod. Use **Complemento** para pacotes separados de imagens ou vozes. Ative os mods e reinicie o jogo para aplicar as mudanças.

No multijogador, suas variantes ficam no seu PC. Os outros jogadores recebem os IDs originais de piloto e peças. O suporte a Infinity e Rustendo é experimental.

Os pacotes Linux incluem o importador do Booster Course Pass e o runtime .NET. Se uma build de desenvolvimento anterior pedir o SDK .NET 10 durante a importação, abra o launcher corrigido com a pasta de dados existente e tente novamente.

Importe novamente o CTGP Deluxe para aplicar as correções de áudio das pistas da 0.7.1, incluindo a seleção das músicas do jogo original reaproveitadas pelas pistas do CTGP. Seu save do CTGP é preservado.
Após uma falha de inicialização com mods, o launcher verifica quais mods reproduzem a falha e mostra o que desativou. [Recuperação de mods RomFS](docs/pt-BR/GUIDE.md#mods-de-romfs)
O CTGP Deluxe funciona apenas offline.

Se uma instalação do Booster Course Pass falhar na verificação, desative-a em **Jogar → Conteúdo adicional** para jogar o jogo base enquanto você repara a importação.

**Configurações → Áudio → Áudio dos vídeos** habilita a trilha sonora embutida nos créditos do jogo base.

**Usando o ZIP portátil no Windows?** Extraia o ZIP numa pasta gravável e abra `Launcher.exe`. Em **Suporte → Modo portátil**, você encontra a pasta que pode mover e o local dos seus saves. [Guia do modo portátil](docs/pt-BR/GUIDE.md#atualização-modo-portátil-e-desinstalação)

**Atualizando?** Use **Suporte → Atualizar agora** numa instalação comum ou **Baixar ZIP portátil** numa cópia portátil no Windows. Mantenha a pasta de dados e rode **Atualizar a build** se o launcher pedir. O launcher reaproveita uma biblioteca de jogo compatível ou faz a compilação completa automaticamente. Se faltar a chave inglesa com um menu personalizado do CTGP, abra **Instalar → Preparar jogo → Ferramentas**. O [guia do usuário](docs/pt-BR/GUIDE.md) cobre gráficos, controles, jogo online, DLC, CTGP, modo portátil e solução de problemas.

**Resolução interna.** Em 2×, o jogo renderiza em 3840×2160 mesmo em uma janela de 1080p. A última sessão nas configurações mostra os tamanhos de entrada e saída da etapa final de exibição.

## Estado do projeto

O MK8-online está em **teste público**. Ele chega ao menu e completa copas inteiras, e já houve corridas online, mas tem defeitos conhecidos e **não está qualificado**: `gameplay_verified` e `multiplayer_verified` continuam `false`. No PC de referência (RX 580), os trechos de corrida medidos ficam em torno de 60 FPS. Os engasgos de shaders no primeiro uso e o crescimento da VRAM entre pistas continuam em aberto.

[Estado atual](docs/pt-BR/STATUS.md) · [Roteiro](docs/pt-BR/ROADMAP.md)

## Contribuir

Os créditos do projeto estão no fim da página **Suporte**.

Revise o ZIP antes de compartilhá-lo. Desde a 0.8.0, os relatórios incluem os logs de instalação do CTGP e do FSR quando disponíveis. No Linux, o Python 3 pode criar o relatório se faltar o `bsdtar`.

Para investigar um problema recorrente, escolha um perfil em **Suporte → Modo de depuração** antes de iniciar o jogo. Ele vale para uma única execução. Em versões compatíveis, pressione **F10** ao observar o problema e aguarde cinco segundos antes de gerar o relatório. O primeiro intervalo longo entre quadros que atende aos critérios também gera um registro automático sem imagem.

A captura de imagens com F10 vale para uma partida. Ao gerar um relatório, você pode excluir as imagens do ZIP. A aba Suporte mostra quantas imagens foram incluídas no último ZIP.

Ao relatar um bug, anexe o ZIP de diagnóstico de **Suporte → Gerar relatório**. Se o jogo travar, deixe-o aberto enquanto gera o ZIP para que o launcher possa solicitar uma captura das threads ([como relatar](docs/pt-BR/GUIDE.md#relatar-um-problema)). Para compilar a partir do código-fonte ou enviar mudanças, leia o [CONTRIBUTING](docs/pt-BR/CONTRIBUTING.md). Agentes de IA também devem seguir o [AGENTS](AGENTS.md).

Desde a 0.8.0, o launcher identifica violações de acesso no Vulkan da Intel quando o registro situa a instrução da falha em `igvk64.dll`.

## Créditos e licença

**O MK8-online é criado e mantido por RatOne.** A base de tradução e de runtime vem do **SMM2Recomp** e do **LASRecomp**, com outros trabalhos creditados de outros projetos e colaboradores. Os autores upstream mantêm o crédito e a autoria das suas contribuições. O criador de Mii desenha os rostos com o [FFL.js](https://github.com/ariankordi/FFL.js) (AGPL-3.0). Veja [fontes de terceiros e licenças](docs/pt-BR/THIRD_PARTY.md) e [docs/licenses](docs/licenses).

O código do projeto é licenciado sob **[GPL-3.0-or-later](LICENSE)**. As dependências mantêm suas próprias licenças: o snapshot do SMM2Recomp inclui GPLv3, o LASRecomp inclui avisos MIT e o setup leva o FFmpeg (LGPL 2.1), com o código-fonte anexado a cada release. A licença não concede direitos sobre o código, os recursos ou as marcas da Nintendo.

O MK8-online é um projeto comunitário independente, sem afiliação nem endosso da Nintendo ou da Valve. Mario Kart e nomes relacionados pertencem aos respectivos donos.
