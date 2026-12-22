<div align="center">

<img src="docs/tag-ratone-tend.png" alt="RatOne" width="160">

# MK8-online

[English](README.md) · **Português (Brasil)** · [Español](README.es.md)

</div>

Jogue **Mario Kart 8 Deluxe 4.0.1** nativamente no Windows ou no Linux. O launcher usa recompilação estática para gerar um executável para PC a partir da sua cópia do jogo. Dá para jogar sozinho, em tela dividida ou online.

> **Use sua própria cópia.** O projeto não inclui arquivos do jogo, chaves do console, saves nem código recompilado do jogo.

## Download

**[Teste público 0.9.0][release]** · [Notas da versão](docs/releases/0.9.0.md) · [Todas as versões](https://github.com/Vnnc1/MK8-online/releases)

| Sistema | Escolha o pacote |
| --- | --- |
| Windows x64 | [Instalador][setup] · [ZIP portátil][portable] |
| Linux amd64 | [AppImage][appimage] · [tar.gz][tar] |

No **Windows**, execute o instalador. Para usar o modo portátil, extraia o ZIP em uma pasta com permissão de gravação e abra `Launcher.exe`. Mantenha o arquivo `portable.txt` na mesma pasta.

O suporte ao Linux é experimental. Siga o [guia de instalação no Linux](docs/pt-BR/LINUX.md) ou as [instruções para o Steam Deck](docs/pt-BR/LINUX.md#steam-deck-ubuntu-via-distrobox).

<details>
<summary><strong>Já instalou? Veja como atualizar sem perder os saves</strong></summary>

Mantenha a pasta de dados. Na versão instalada, selecione **Suporte → Atualizar agora**. Se usa a versão portátil do Windows até a 0.8.1, escolha **Baixar ZIP portátil**, feche o jogo e o launcher e substitua apenas o `Launcher.exe`.

Após a atualização, use **Instalar → Atualizar a build** se o launcher pedir. Mantenha `imports/mk8-4.0.1/extracted` e `dlc` na pasta de dados. Guarde uma cópia dos arquivos originais e das chaves em outro local. [Guia de atualização e backup](docs/pt-BR/GUIDE.md#atualização-modo-portátil-e-desinstalação)

</details>

## Primeiros passos

- Placa de vídeo e driver compatíveis com **Vulkan 1.3 ou superior**. No Windows, também é preciso ter o WebView2.
- Cerca de **28 GiB livres**, além do espaço para ferramentas e cache. Um SSD ajuda na primeira compilação.
- Acesso à internet para os downloads iniciais.

1. Abra **Instalar → Arquivos do jogo**. Em **Pacotes do jogo**, selecione o jogo base, a **atualização 4.0.1** e o arquivo `prod.keys` do seu console. Se você tem uma cópia extraída com a atualização aplicada, escolha [Pasta já extraída](docs/pt-BR/GUIDE.md#instalar-e-jogar).
2. Escolha **Preparar jogo**. O launcher baixa as ferramentas e compila o jogo no seu PC. Reserve cerca de 30 minutos. Se a preparação parar, **Tentar de novo** aproveita as etapas concluídas.
3. Em **Perfil Mii**, [crie um Mii ou importe um arquivo `.charinfo`](docs/pt-BR/GUIDE.md#mii). Aguarde a preparação do perfil.
4. Abra **Jogar**. Para correr sem uma conta, clique na seta ao lado de **Iniciar jogo** e escolha **Iniciar offline**.

## Jogar com amigos

- **Tela dividida** — Inicie offline e escolha **Multijogador** no jogo. Veja como [conectar os controles](docs/pt-BR/GUIDE.md#controles) ou ativar o [modo experimental para 5 a 8 jogadores](docs/pt-BR/GUIDE.md#gráficos).
- **Online** — Em **Jogar**, escolha [Infinity](docs/pt-BR/GUIDE.md#conta-infinity) ou [Rustendo](docs/pt-BR/GUIDE.md#conta-rustendo) (experimental) e clique em **Iniciar jogo**. Entre na sua conta quando o launcher pedir.
- **Steam ou LAN** — Abra **Online → Steam** para convidar amigos. O [guia de salas](docs/pt-BR/GUIDE.md#salas-steam-com-amigos) também explica como acessar o modo LAN no jogo.

## Personalize o jogo

| Quero… | Onde encontrar |
| --- | --- |
| [Importar um save](docs/pt-BR/GUIDE.md#importar-saves) | Jogar → Saves → Importar save |
| [Ajustar os gráficos](docs/pt-BR/GUIDE.md#gráficos), o áudio ou os controles | [F1 → Ajustes](docs/pt-BR/GUIDE.md#menu-do-jogo-e-configurações) no jogo |
| Adicionar o [Booster Course Pass](docs/pt-BR/GUIDE.md#dlc-booster-course-pass), o [CTGP Deluxe](docs/pt-BR/GUIDE.md#pacote-de-pistas-ctgp-deluxe) (só offline) ou [mods](docs/pt-BR/GUIDE.md#mods-de-romfs) | Jogar → Conteúdo adicional |
| Ocultar a [atividade no Discord](docs/pt-BR/GUIDE.md#discord-rich-presence) | Configurações → Configurações do launcher |

<details>
<summary><strong>O que mudou na 0.9.0?</strong></summary>

- Em **Mods RomFS → Explorar GameBanana**, procure e instale mods em ZIP, RAR e 7Z. Escolha [Usar como → Variante](docs/pt-BR/GUIDE.md#variantes-cosméticas-nativas) para manter o piloto ou a peça original ao lado do mod. No jogo, selecione o piloto ou pressione **X** na peça. Os outros PCs veem o original. As variantes aceitam até quatro jogadores locais e ficam desativadas no CTGP.
- A **tela dividida** ajusta a renderização ao número de jogadores. A [correção do VS para 5 a 8 jogadores](docs/pt-BR/log/controllers.md) evita uma falha ao sair após a troca de pista. Conclua a atualização da compilação para aplicar a correção.
- Para jogar sem abrir o Spacewar, desative **Integração com a Steam** em **Configurações → Configurações do launcher**. Se a Steam já estiver conectada, reinicie o launcher.

</details>

## Precisa de ajuda?

Consulte o [guia do usuário](docs/pt-BR/GUIDE.md) e a [solução de problemas](docs/pt-BR/GUIDE.md#solução-de-problemas) ou entre no [Discord](https://discord.gg/Ge6uuhhd7s). O projeto está em teste público. Entre os [problemas conhecidos](docs/pt-BR/STATUS.md) estão os engasgos no primeiro uso de shaders e o aumento do consumo de memória de vídeo entre pistas.

**Se o jogo travar, deixe a janela aberta.** No launcher, escolha **Suporte → Gerar relatório**. Confira se o ZIP contém dados pessoais ou capturas de tela que você prefere manter em sigilo. [Abra uma issue](https://github.com/Vnnc1/MK8-online/issues/new) com os passos para reproduzir a falha e anexe o relatório revisado. [Como registrar um problema recorrente com F10](docs/pt-BR/GUIDE.md#relatar-um-problema)

## Como contribuir

[Compilar o projeto ou enviar uma alteração](docs/pt-BR/CONTRIBUTING.md) · [Roteiro](docs/pt-BR/ROADMAP.md) · [Apoiar o projeto no Ko-fi](https://ko-fi.com/vnnic)

## Créditos e licença

[**RatOne**](https://github.com/Vnnc1) criou e mantém o MK8-online. A base do projeto vem do SMM2Recomp (GPLv3) e do LASRecomp (MIT). O editor de Mii usa o [FFL.js](https://github.com/ariankordi/FFL.js) (AGPL-3.0). O instalador do Windows inclui o FFmpeg (LGPL 2.1). O código-fonte do FFmpeg acompanha cada versão.

A [GPL-3.0-or-later](LICENSE) cobre o código do projeto. Os colaboradores mantêm o crédito e os direitos sobre suas contribuições. Os [componentes de terceiros](docs/pt-BR/THIRD_PARTY.md) mantêm suas [próprias licenças](docs/licenses).

O projeto é independente, sem afiliação nem endosso da Nintendo ou da Valve. A licença não concede direitos sobre o código, os recursos ou as marcas da Nintendo. Mario Kart e outros nomes pertencem aos respectivos titulares.

[release]: https://github.com/Vnnc1/MK8-online/releases/tag/v0.9.0
[setup]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-setup.exe
[portable]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-windows-x64-portable.zip
[appimage]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.AppImage
[tar]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.tar.gz
