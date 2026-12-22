# Linux amd64 · 0.8.1 (experimental)

[Início](../../README.pt-BR.md) · [English](../en/LINUX.md) · **Português (Brasil)**

Baixe o [AppImage][appimage] e o [arquivo SHA-256][checksum] na mesma pasta. O AppImage traz o launcher, o importador e o código-fonte usado para compilar o jogo no seu PC. A versão para Linux se baseia no [porte de mitch030504](https://github.com/Vnnc1/MK8-online/pull/83).

| Requisito | O que é preciso |
| --- | --- |
| CPU e GPU | Processador Intel ou AMD de 64 bits e placa de vídeo com driver Vulkan 1.3 |
| Sistema | glibc 2.39 ou mais recente e WebKitGTK 4.1. A compilação é feita no Ubuntu 24.04 LTS. |
| Sistemas antigos | No Ubuntu 22.04, Debian 12 ou Mint 21, use o Ubuntu 24.04 no [Distrobox](#steam-deck-ubuntu-via-distrobox). |

## Instalação

Siga as instruções para o seu sistema.

- **Ubuntu 24.04** — [Confira e abra o AppImage](#iniciar). Se faltar o WebKitGTK, instale primeiro o pacote `libwebkit2gtk-4.1-0`. O launcher pode pedir autorização para instalar as ferramentas de compilação depois.
- **Steam Deck** — Comece no modo desktop e siga as [instruções do Distrobox](#steam-deck-ubuntu-via-distrobox). A primeira configuração leva de 5 a 15 minutos e ocupa cerca de 2 GB.
- **Outras distribuições** — Confira as [bibliotecas da sua distribuição](#outras-distribuições-arch-cachyos-fedora) e [inicie o AppImage](#iniciar).

Prefere o [pacote tar.gz][tar]? Baixe também o [arquivo SHA-256][tarsum] e siga os [passos para o tar.gz](#pacote-targz).

Quando o launcher abrir, siga os [primeiros passos](../../README.pt-BR.md#primeiros-passos) para preparar o jogo e o Mii. Se o instalador encontrar um AppImage diferente com o mesmo nome, escolha outra pasta para o programa. Ele pode reutilizar uma cópia idêntica.

Por padrão, os dados ficam em `$XDG_DATA_HOME/MK8-online` ou `~/.local/share/MK8-online`. Mantenha o launcher e os dados em pastas com permissão de gravação. Ao pedir ajuda, informe a distribuição, a GPU, o driver e o modo de jogo e inclua o [relatório do launcher](GUIDE.md#relatar-um-problema).

### Pacotes do Ubuntu 24.04

**Preparar jogo** pode pedir autorização pelo sistema para instalar os pacotes que faltam. A preparação continua após a verificação. Se cancelar, tente de novo quando quiser. Se a autorização gráfica estiver indisponível ou o APT falhar, execute o comando indicado no erro e tente novamente.

Para instalar os pacotes manualmente ou compilar a partir do código-fonte, use a lista completa abaixo. Mantenha instalado o driver Vulkan da sua GPU.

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

### Steam Deck: Ubuntu via Distrobox

> [!NOTE]
> Novo na 0.7.1 e **ainda em testes**: o fluxo foi conferido no Linux com substitutos do Distrobox, não num Steam Deck físico. O jogo continua experimental. Se algo falhar, relate com o texto da janela de terminal e o relatório de **Suporte**.

1. No modo desktop, baixe o AppImage e abra-o (se não abrir: *Propriedades → Permissões → É executável*).
2. Aceite criar o ambiente Ubuntu 24.04. A janela de terminal mostra o progresso (cerca de 2 GB, de 5 a 15 minutos, uma única vez).
3. No launcher, escolha os arquivos do jogo, **Preparar jogo** e **Iniciar jogo**.
4. Para o modo de jogo, na Steam: *Adicionar um jogo → Adicionar um jogo não-Steam → MK8-online — Jogar*.

No Bazzite e em outros sistemas OSTree com Distrobox, o AppImage oferece o ambiente Ubuntu mesmo quando o launcher já abre no sistema. O WebKitGTK permite abrir a janela, mas a preparação também precisa de compiladores.

Ao abrir o pacote num sistema imutável (SteamOS, Bazzite, Fedora Atomic) com Distrobox, o AppRun:

- cria o contêiner `mk8-ubuntu` a partir de `docker.io/library/ubuntu:24.04` na primeira abertura, depois de perguntar, com as bibliotecas do launcher, os compiladores e os drivers Vulkan do Mesa (os mesmos pacotes da lista do Ubuntu acima);
- instala os pacotes ausentes em **Ferramentas** com sudo sem senha dentro do contêiner;
- executa o launcher dentro dele em toda abertura, inclusive pelo menu e pela Steam (`MK8_DISTROBOX` escolhe outro nome de contêiner; `MK8_NO_DISTROBOX=1` desliga isso);
- cria duas entradas no menu quando o launcher é instalado: **MK8-online** e **MK8-online — Jogar**, que inicia o modo Solo direto.

Para o modo de jogo, no modo desktop abra a Steam → *Adicionar um jogo → Adicionar um jogo não-Steam* e escolha **MK8-online — Jogar**. Não é preciso `launch.sh`: o atalho inicia o jogo no contêiner com `--play`, mantendo a identidade do atalho no modo de jogo ([#232](https://github.com/Vnnc1/MK8-online/issues/232), [#267](https://github.com/Vnnc1/MK8-online/pull/267)).

Um contêiner criado à mão com as instruções antigas (`distrobox create --name mk8-ubuntu --image docker.io/library/ubuntu:24.04`) é usado como está.

### Iniciar

Abra um terminal na pasta do download. Se a verificação falhar, pare e baixe os dois arquivos de novo.

```sh
sha256sum -c MK8-online-0.8.1-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.8.1-linux-x86_64.AppImage &&
./MK8-online-0.8.1-linux-x86_64.AppImage
```

Sem FUSE:

```sh
./MK8-online-0.8.1-linux-x86_64.AppImage --appimage-extract-and-run
```

[Documentação do AppImage](https://docs.appimage.org/user-guide/run-appimages.html) · [Fonte Linux 0.8.1](https://github.com/Vnnc1/MK8-online/tree/v0.8.1)

### Contêineres com /tmp montado com noexec

A imagem Fedora 44 usada pelo modelo Steam Headless 2 do Unraid pode extrair o AppImage 0.6.3 e depois sair com código 127 por falta de `libwebkit2gtk-4.1.so.0`. A versão 0.6.3 também precisava do `bsdtar` para extrair o launcher. A versão 0.8.1 abre sem ele. Em um terminal como root **dentro do contêiner Fedora**, instale os dois pacotes. Inclua esse comando na sua imagem derivada se costuma recriar o contêiner. [Modelo do Steam Headless](https://steamheadless.com/docs/installation/deployment/unraid-template/)

```sh
dnf --repo=fedora --repo=updates install -y webkit2gtk4.1 bsdtar
```

Na área de trabalho do contêiner, execute os comandos abaixo na pasta do download como usuário habitual. A pasta pessoal precisa estar em um sistema de arquivos que permita execução.

```sh
sha256sum -c MK8-online-0.8.1-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.8.1-linux-x86_64.AppImage &&
mkdir -p -m 700 "$HOME/tmp" &&
TMPDIR="$HOME/tmp" APPIMAGE_EXTRACT_AND_RUN=1 ./MK8-online-0.8.1-linux-x86_64.AppImage
```

Com esses pacotes instalados, o AppImage 0.6.3 abriu a janela de instalação e serviu a interface do launcher no Steam Headless 2.44.20261019.1 com `/tmp` montado com `noexec`. O teste usou uma tela virtual. [Verificação no Steam Headless](https://github.com/PlugNChug/MK8-online/actions/runs/46038695417)

### Pacote tar.gz

Na pasta do download, confira o arquivo e extraia o conteúdo em um local que permita gravação e execução. Use as mesmas bibliotecas do AppImage.

```sh
sha256sum -c MK8-online-0.8.1-linux-x86_64.tar.gz.sha256 &&
tar -xzf MK8-online-0.8.1-linux-x86_64.tar.gz &&
./MK8-online/AppRun
```

No teste em contêiner da versão 0.6.3, o tar.gz e o AppImage com TMPDIR em um sistema de arquivos executável iniciaram o servidor do launcher e executaram o importador em um contêiner Ubuntu 24.04 com /tmp montado com noexec. O AppImage também abriu a janela com APPIMAGE_EXTRACT_AND_RUN=1. Se a inicialização falhar, execute o launcher pelo terminal e guarde a primeira mensagem de erro. [Verificação no contêiner](https://github.com/PlugNChug/MK8-online/actions/runs/46033999648)

[appimage]: https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.AppImage
[checksum]: https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.AppImage.sha256
[tar]: https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.tar.gz
[tarsum]: https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.tar.gz.sha256
