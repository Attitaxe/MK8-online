# Linux amd64 · 0.5.0 (experimental)

[English](../en/LINUX.md) · **Português** · [AppImage](https://github.com/Vnnc1/MK8-online/releases/download/v0.5.0/MK8-online-0.5.0-linux-x86_64.AppImage) · [SHA-256](https://github.com/Vnnc1/MK8-online/releases/download/v0.5.0/MK8-online-0.5.0-linux-x86_64.AppImage.sha256)

O AppImage inclui o launcher nativo para Linux, o importador e os fontes usados para compilar o jogo no seu PC. A edição Linux 0.5.0 vem do porte de mitch030504 na PR #83.

| | |
| --- | --- |
| CPU / sistema | Intel ou AMD de 64 bits, Linux amd64 |
| GPU | Driver Vulkan 1.3 |
| Distribuição de referência | Ubuntu 24.04 LTS amd64 (ambiente de compilação) |
| Mínimo | glibc 2.39 e WebKitGTK 4.1: Ubuntu 24.04, Debian 13, Fedora 40, Arch/CachyOS atuais. Ubuntu 22.04, Debian 12 e Mint 21 precisam de um Distrobox com Ubuntu 24.04; o AppImage explica isso numa janela em vez de fechar calado. |
| Hardware testado | Intel Iris Xe (registro de pista renderizada pelo porte) |
| Steam Deck | Configuração automática pelo AppImage (nova na 0.7.1, em testes), modo desktop e atalho para o modo de jogo; aguardando uma corrida no aparelho físico |

[Porte e testes de hardware](https://github.com/Vnnc1/MK8-online/pull/83)

## Instalação

1. **Ubuntu 24.04** — instale os [pacotes](#pacotes-do-ubuntu-2404) abaixo. Eles fornecem as bibliotecas da interface, o Python 3.12 e o compilador usado para preparar seu jogo. Mantenha instalado o driver Vulkan da sua GPU.
2. **Steam Deck** — no modo desktop, baixe o AppImage e abra-o (clique duplo; se não abrir, *Propriedades → Permissões → É executável*). O SteamOS não traz as bibliotecas do launcher, então o AppImage oferece criar um ambiente Ubuntu 24.04 ([Distrobox](#steam-deck-ubuntu-via-distrobox), incluído no SteamOS 3.5+) na sua pasta pessoal: aceite, e uma janela de terminal mostra a preparação (cerca de 2 GB, de 5 a 15 minutos, uma única vez). Depois o launcher abre dentro dele, agora e em todas as próximas vezes, sem alterar a partição de sistema.
3. Baixe o AppImage **e** seu arquivo SHA-256 na mesma pasta e [inicie-o](#iniciar). O tar.gz da release também abre por `MK8-online/AppRun`.
4. Em **Instalar → Arquivos do jogo**, selecione seus arquivos de jogo base, atualização 4.0.1 e chaves do console. O DLC é opcional. Escolha **Preparar jogo** para instalar as ferramentas que faltam e compilar o jogo, depois **Jogar agora**.

Os dados ficam em `$XDG_DATA_HOME/MK8-online` ou `~/.local/share/MK8-online`. Mantenha o launcher e os dados em pastas graváveis. Para relatar um problema, envie a distribuição, a GPU, o driver, o modo de jogo e o relatório da tela **Suporte**.

### Pacotes do Ubuntu 24.04

Nas builds de desenvolvimento no Ubuntu 24.04, **Preparar jogo** pode pedir autorização pelo sistema para instalar os pacotes ausentes. A preparação continua após a verificação. Se cancelar, tente novamente quando quiser. Se a autorização gráfica estiver indisponível ou o APT falhar, execute o comando indicado no erro e tente novamente. A lista completa para instalação manual está abaixo.

```sh
sudo apt update
sudo apt install build-essential clang lld llvm cmake pkg-config python3.12-venv curl ca-certificates \
  libarchive-tools zstd file libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev \
  librsvg2-dev libdbus-1-dev libvulkan-dev libshaderc-dev libavcodec-dev libavformat-dev \
  libavutil-dev libswscale-dev libx11-dev libxext-dev libxfixes-dev libxrandr-dev libxcursor-dev \
  libxi-dev libxss-dev libxtst-dev libwayland-dev libxkbcommon-dev libasound2-dev libpulse-dev \
  libpipewire-0.3-dev libdecor-0-dev libudev-dev fonts-dejavu-core
```

Se a etapa de ferramentas precisar compilar o SDL, instale o CMake e os pacotes de desenvolvimento de vídeo e áudio no ambiente de build. A lista do Ubuntu acima inclui esses pacotes. Para outras distribuições, consulte as [dependências de compilação do SDL no Linux](https://wiki.libsdl.org/SDL3/README-linux#build-dependencies).

Para usar a fonte alternativa do sistema, instale a DejaVu Sans no ambiente em que você executa o jogo. O pacote é `fonts-dejavu-core` no Ubuntu e Debian, `ttf-dejavu` no Arch e CachyOS e `dejavu-sans-fonts` no Fedora.

### Outras distribuições (Arch, CachyOS, Fedora)

O AppImage e o arquivo tar usam a biblioteca WebKitGTK 4.1 do ambiente que executa o launcher. No Fedora, instale `webkit2gtk4.1` e `bsdtar` com `sudo dnf install webkit2gtk4.1 bsdtar`. No SteamOS, instale `libwebkit2gtk-4.1-0` e `libarchive-tools` com `sudo apt install libwebkit2gtk-4.1-0 libarchive-tools` dentro do Distrobox Ubuntu e abra o launcher no mesmo contêiner. Se o AppImage fechar imediatamente, execute-o no terminal para ver qual dependência falta e como instalá-la. [Pacote do Fedora](https://packages.fedoraproject.org/pkgs/webkitgtk/webkit2gtk4.1/)

A etapa de ferramentas precisa de um **Python 3.12** de 64 bits. O launcher procura `MK8_PYTHON312`, `python3.12`, um `python3` que seja 3.12 e as instalações do pyenv, uv e asdf. Se não encontrar nenhum, como no Debian 13, que traz só o Python 3.13, ele baixa um CPython 3.12.16 privado do python-build-standalone (35 MB), confere o tamanho e o SHA-256 e o guarda em `local/` sem alterar o sistema. Para indicar um interpretador específico, abra o launcher com `MK8_PYTHON312=/caminho/para/python3.12`.

Mantenha essa instalação do Python disponível, pois o ambiente de ferramentas usa links simbólicos para ela. Se a instalação deixar um ambiente incompleto, tente **Preparar jogo** de novo. A preparação preserva o ambiente antigo em `local/python-incomplete-*/`, no diretório da versão ativa, e cria um novo.

No Arch, os pacotes de compilação equivalentes são:

```sh
sudo pacman -S --needed base-devel clang lld llvm cmake ninja pkgconf curl vulkan-headers vulkan-icd-loader   shaderc ffmpeg webkit2gtk-4.1 libx11 libxext libxrandr libxcursor libxi libxss wayland wayland-protocols   libxkbcommon libdecor alsa-lib libpulse pipewire ttf-dejavu
```

O jogo usa as bibliotecas (FFmpeg, SDL) do ambiente em que foi compilado. Em sistemas imutáveis (SteamOS, Bazzite, Fedora Atomic), compile **e abra** o launcher dentro do mesmo Distrobox; abri-lo fora dele falha com `error while loading shared libraries`. Sem DejaVu Sans, o jogo usa uma fonte TrueType indicada pelo fontconfig.

### Login no Nextendo

O runtime 0.7.0 lembra o login no Nextendo pelo chaveiro Secret Service do ambiente gráfico. Ele usa a biblioteca `libsecret-1.so.0` no ambiente que executa o jogo, com um provedor Secret Service como o GNOME Keyring ou o KWallet configurado para Secret Service. Se o chaveiro estiver indisponível, o login dura pela sessão atual do launcher. **Online → Nextendo → Sair do Nextendo** remove o login salvo.

### Steam Deck: Ubuntu via Distrobox

> [!NOTE]
> Novo na 0.7.1 e **ainda em testes**: o fluxo foi conferido no Linux com substitutos do Distrobox, não num Steam Deck físico. O jogo continua experimental. Se algo falhar, relate com o texto da janela de terminal e o relatório de **Suporte**.

1. No modo desktop, baixe o AppImage e abra-o (se não abrir: *Propriedades → Permissões → É executável*).
2. Aceite criar o ambiente Ubuntu 24.04. A janela de terminal mostra o progresso (cerca de 2 GB, de 5 a 15 minutos, uma única vez).
3. No launcher, escolha os arquivos do jogo, **Preparar jogo** e **Iniciar jogo**.
4. Para o modo de jogo, na Steam: *Adicionar um jogo → Adicionar um jogo não-Steam → MK8-online — Jogar*.

No Bazzite e em outros sistemas OSTree com Distrobox, o pacote de desenvolvimento oferece o ambiente Ubuntu mesmo quando o launcher já abre no sistema. O WebKitGTK permite abrir a janela, mas a preparação também precisa de compiladores.

Ao abrir o pacote num sistema imutável (SteamOS, Bazzite, Fedora Atomic) com Distrobox, o AppRun:

- cria o contêiner `mk8-ubuntu` a partir de `docker.io/library/ubuntu:24.04` na primeira abertura, depois de perguntar, com as bibliotecas do launcher, os compiladores e os drivers Vulkan do Mesa (os mesmos pacotes da lista do Ubuntu acima);
- instala os pacotes ausentes em **Ferramentas** com sudo sem senha dentro do contêiner;
- executa o launcher dentro dele em toda abertura, inclusive pelo menu e pela Steam (`MK8_DISTROBOX` escolhe outro nome de contêiner; `MK8_NO_DISTROBOX=1` desliga isso);
- cria duas entradas no menu quando o launcher é instalado: **MK8-online** e **MK8-online — Jogar**, que inicia o modo Solo direto.

Para o modo de jogo, no modo desktop abra a Steam → *Adicionar um jogo → Adicionar um jogo não-Steam* e escolha **MK8-online — Jogar**. Não é preciso `launch.sh`: o atalho inicia o jogo no contêiner com `--play`, mantendo a identidade do atalho no modo de jogo ([#232](https://github.com/Vnnc1/MK8-online/issues/232), [#267](https://github.com/Vnnc1/MK8-online/pull/267)).

Um contêiner criado à mão com as instruções antigas (`distrobox create --name mk8-ubuntu --image docker.io/library/ubuntu:24.04`) é usado como está.

### Iniciar

```sh
sha256sum -c MK8-online-0.5.0-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.5.0-linux-x86_64.AppImage &&
./MK8-online-0.5.0-linux-x86_64.AppImage
```

Sem FUSE:

```sh
./MK8-online-0.5.0-linux-x86_64.AppImage --appimage-extract-and-run
```

[Documentação do AppImage](https://docs.appimage.org/user-guide/run-appimages.html) · [Fonte Linux 0.5.0](https://github.com/Vnnc1/MK8-online/tree/edfc423697977594b49db64b67c433c73086664f)

### Contêineres com /tmp montado com noexec

A imagem Fedora 44 usada pelo modelo Steam Headless 2 do Unraid pode extrair o AppImage 0.6.3 e depois sair com código 127 por falta de `libwebkit2gtk-4.1.so.0`. O launcher também usa `bsdtar` para extrair seus arquivos no primeiro uso. Em um terminal como root **dentro do contêiner Fedora**, instale os dois pacotes. Inclua esse comando na sua imagem derivada se costuma recriar o contêiner. [Modelo do Steam Headless](https://steamheadless.com/docs/installation/deployment/unraid-template/)

```sh
dnf --repo=fedora --repo=updates install -y webkit2gtk4.1 bsdtar
```

Na área de trabalho do contêiner, execute os comandos abaixo na pasta do download como usuário habitual. A pasta pessoal precisa estar em um sistema de arquivos que permita execução.

```sh
sha256sum -c MK8-online-0.6.3-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.6.3-linux-x86_64.AppImage &&
mkdir -p -m 700 "$HOME/tmp" &&
TMPDIR="$HOME/tmp" APPIMAGE_EXTRACT_AND_RUN=1 ./MK8-online-0.6.3-linux-x86_64.AppImage
```

Com esses pacotes instalados, o AppImage da release abriu a janela de instalação e serviu a interface do launcher no Steam Headless 2.44.20261019.1 com `/tmp` montado com `noexec`. O teste usou uma tela virtual. [Verificação no Steam Headless](https://github.com/PlugNChug/MK8-online/actions/runs/46038695417)

Também é possível usar o pacote tar.gz em um sistema de arquivos que permita escrita e execução. Ele usa as mesmas bibliotecas e o `bsdtar` (`libarchive-tools` no Ubuntu).

```sh
sha256sum -c MK8-online-0.6.3-linux-x86_64.tar.gz.sha256 &&
tar -xzf MK8-online-0.6.3-linux-x86_64.tar.gz &&
./MK8-online/AppRun
```

O tar.gz e o AppImage com TMPDIR em um sistema de arquivos executável iniciaram o servidor do launcher e executaram o importador em um contêiner Ubuntu 24.04 com /tmp montado com noexec. O AppImage também abriu a janela com APPIMAGE_EXTRACT_AND_RUN=1. Se a inicialização falhar, execute o launcher pelo terminal e guarde a primeira mensagem de erro. [Verificação no contêiner](https://github.com/PlugNChug/MK8-online/actions/runs/46033999648)
