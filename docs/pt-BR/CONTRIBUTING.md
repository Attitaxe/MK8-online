# Como contribuir com o MK8-online

[English](../../CONTRIBUTING.md) · **Português (Brasil)** · [Español](../es/CONTRIBUTING.md)

[Só quer jogar? Baixe o launcher.](../../README.pt-BR.md#download)

Você pode relatar um problema, melhorar uma tradução ou testar a interface do launcher sem compilar o jogo. Para mexer no código, consulte o [roteiro](ROADMAP.md) e as [issues abertas](https://github.com/Vnnc1/MK8-online/issues).

- [Relatar um problema](#relatar-um-problema)
- [Editar a documentação](#editar-a-documentação)
- [Rodar o launcher](#rodar-o-launcher)
- [Localizar os arquivos](#localizar-os-arquivos)
- [Testar a mudança](#testar-a-mudança)
- [Abrir um pull request](#abrir-um-pull-request)

> **Proteja seus dados.** Nunca inclua arquivos do jogo, chaves do console, saves, recursos gráficos ou sonoros nem código gerado do jogo em commits, anexos ou dados de teste. Se o teste grava dados, use uma cópia separada.

## Relatar um problema

1. [Procure relatos semelhantes](https://github.com/Vnnc1/MK8-online/issues). Informe a versão do launcher, o sistema operacional, o processador, a placa de vídeo e a versão do driver.
2. Descreva os passos, o resultado esperado e o que aconteceu. Inclua o modo de jogo, a pista, o número de jogadores e os mods ativos.
3. **Se o jogo travar, deixe a janela aberta.** Escolha **Suporte → Gerar relatório**. Confira os dados pessoais e as capturas de tela do ZIP antes de anexá-lo. Em partidas entre PCs, gere um relatório em cada máquina.

[Registrar um problema recorrente com F10](GUIDE.md#relatar-um-problema) · [Abrir uma issue](https://github.com/Vnnc1/MK8-online/issues/new)

## Editar a documentação

Você pode editar arquivos Markdown direto no GitHub. Comece na branch [`fix-chore`](https://github.com/Vnnc1/MK8-online/tree/fix-chore), abra a prévia da página e confira os links. Não é preciso instalar um compilador.

- Atualize o README e o guia de contribuição em inglês, português brasileiro e espanhol na mesma mudança. Mantenha os guias técnicos em [inglês](../en) e [português](.) em dia.
- Substitua as informações desatualizadas no [estado do projeto](STATUS.md). No [registro técnico](log/README.md), inclua a data das descobertas e use uma seção por assunto, começando pela mais recente. Registre o histórico nas [notas de versão](../releases).
- Mantenha os redirecionamentos em `docs/STATUS.md` e `docs/THIRD_PARTY.md`. Há comentários no código que apontam para eles.

## Rodar o launcher

Faça um fork do repositório e clone o seu fork. Na raiz do clone, crie uma branch a partir da versão mais recente de `fix-chore`. Troque `my-change` por um nome curto.

```sh
git fetch https://github.com/Vnnc1/MK8-online.git fix-chore
git switch -c my-change FETCH_HEAD
```

Use o Rust estável com `rustfmt` e Clippy e o Python 3.12 de 64 bits. No Linux, troque `python` por `python3.12` nos comandos se não estiver em um ambiente virtual com essa versão. O importador requer o SDK do .NET 10.

<details>
<summary><strong>Windows x64 · PowerShell 7</strong></summary>

Instale as ferramentas de compilação C++ do Visual Studio, o SDK do Windows e o WebView2 Runtime. Na raiz do repositório, execute o comando abaixo.

```powershell
.\scripts\start-launcher.ps1
```

O script baixa e verifica as versões fixadas dos projetos de origem, compila o launcher em modo release e abre a janela.

</details>

<details>
<summary><strong>Linux amd64 · Ubuntu 24.04</strong></summary>

Instale os [pacotes do Ubuntu](LINUX.md#pacotes-do-ubuntu-2404). Execute os comandos na raiz do repositório.

```sh
python3.12 scripts/fetch-upstream.py
cargo build --release --locked -p mk8-online
./target/release/Launcher --data-dir "$PWD/local/launcher-test"
```

</details>

<details>
<summary><strong>Ver a interface com dados de exemplo</strong></summary>

Com as ferramentas de compilação do seu sistema instaladas, execute o comando na raiz do repositório.

```sh
python scripts/preview-launcher.py
```

O script compila o launcher em modo debug e abre a prévia no navegador. Edite [os arquivos da interface](../../apps/launcher/web) e recarregue a página. O script define `MK8_WEB_ROOT` e guarda os dados em `local/design-preview`. Pressione **Ctrl+C** para encerrar.

- Acrescente `/?storyboard=1#install` ao endereço do servidor para simular a instalação sem executá-la.
- Use `--no-build` para reutilizar uma compilação de debug ou `--target-dir PATH` para escolher a pasta do Cargo.

A versão de release incorpora a interface ao executável. Recompile antes de testar uma alteração.

</details>

## Localizar os arquivos

| Área | Por onde começar |
| --- | --- |
| Launcher | [Interface e traduções](../../apps/launcher/web) · [Código em Rust](../../apps/launcher/src) |
| Instalação e Miis | [Instalador](../../crates/installer) · [Validação](../../crates/manifest) · [Progresso da compilação](../../crates/build-manager) |
| Jogo online | [Salas e Steam](../../crates/session) · [Transporte](../../crates/transport) |
| Jogo | [Perfis e símbolos](../../games/mk8d) · [Recompilador](../../toolchain) · [Runtime](../../runtime/mk8) |
| Automação | [Scripts](../../scripts) · [Testes](../../tests) · [Manifestos de origem](../../upstream/manifests) |

Faça as adaptações do MK8 em `toolchain` ou `runtime/mk8`. Preserve as cópias baixadas e os arquivos gerados. As pastas `local/`, `target/` e `prebuilt/` guardam dados privados ou gerados.

Os transportes internos LAN, relay e P2P e o conversor estático de cabeça Mii só estão disponíveis pela API. Consulte o [registro técnico](log/README.md). Agentes de programação devem ler o [AGENTS.md](../../AGENTS.md).

## Testar a mudança

Escolha os testes que cobrem a alteração. Os fluxos de [Windows](../../.github/workflows/ci.yml) e [Linux](../../.github/workflows/linux.yml) listam as dependências e os testes de cada sistema.

<details>
<summary><strong>Rust</strong></summary>

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
```

</details>

<details>
<summary><strong>Interface do launcher e traduções</strong></summary>

Use um ambiente virtual com Python 3.12. No Windows, os testes procuram `target/release/Launcher.exe`. No Linux, execute antes `export MK8_LAUNCHER_EXE="$PWD/target/release/Launcher"`. Para usar outro caminho, ajuste a mesma variável.

Os testes de importação de mods também exigem o ambiente Python do projeto em `local/python`. Baixe as versões fixadas com `python scripts/fetch-upstream.py` e execute `.\scripts\setup-tools.ps1` no Windows ou `python3.12 scripts/setup-linux.py` no Linux. Rode os comandos do navegador abaixo em um ambiente de desenvolvimento separado.

```sh
cargo build --release --locked -p mk8-online
python -m pip install playwright
python -m playwright install chromium
python -m unittest discover -s tests -p test_launcher_languages.py
python -m unittest discover -s tests -p test_launcher_e2e.py
```

Para incluir o teste de relay, aponte `MK8_TEST_RELAY_EXE` para o executável do relay.

</details>

<details>
<summary><strong>Compilação do jogo e testes de regressão</strong></summary>

Depois de baixar as versões fixadas dos projetos de origem, rode `.\scripts\setup-tools.ps1` no Windows ou `python3.12 scripts/setup-linux.py` no Linux para preparar o ambiente Python do projeto. Siga o fluxo do seu sistema para instalar as dependências nativas.

- **Só o host** — Reutilize uma cópia preparada se o código do guest ainda for válido. Troque a pasta do exemplo pela sua cópia de teste.
- **Guest ou gerador** — Gere de novo e compile as unidades afetadas.
- **Estruturas compartilhadas ou ABI** — Recompile todos os componentes que as utilizam.

```powershell
.\local\python\Scripts\python.exe toolchain/build.py --config 'E:\MK8-TEST\config.json' --local 'E:\MK8-TEST' --runtime-only
```

Aguarde o fim da compilação e teste o comportamento alterado nessa versão. Rode os testes Python da área. Para executar a suíte completa (`python -m unittest discover -s tests`), instale também as dependências do navegador e do sistema indicadas acima.

Para testar a importação de DLC, use seus próprios arquivos e uma pasta isolada.

```powershell
.\local\python\Scripts\python.exe toolchain/import_dlc.py --package 'D:\Switch\BoosterCoursePass.nsp' --keys 'D:\Switch\prod.keys' --local 'E:\MK8-TEST'
```

</details>

<details>
<summary><strong>Desempenho com quatro jogadores</strong></summary>

Use uma cópia preparada da versão 4.0.1 com o contador de vistas. Substitua o nome da GPU pelo nome exato que aparece em `[vk] using` no log do jogo.

```sh
python scripts/test-race.py four-player --expect-gpu "Intel(R) Graphics"
```

O teste roda sem som e copia o save, o arquivo INI e o perfil Mii de `local/`. Mede o início da corrida no Estádio Mario Kart em 1080p nativo e confere a GPU, a pista, os jogadores, o tamanho dos lotes e a frequência de atualização de cada vista.

Compare `benchmark` em cada `run.json`. Use o mesmo `--cache-from PATH`, alterne a ordem das execuções e passe `--env MK8_SUBMIT_DRAWS=0` para medir sem lotes. [Detalhes da medição](log/performance.md#tela-dividida-local)

</details>

<details>
<summary><strong>Pacotes para Windows</strong></summary>

- `python scripts/package-launcher.py` gera `target/portable/Launcher.exe`.
- `python scripts/release.py` cria o instalador de teste na pasta `dist/` do diretório de saída do Cargo. Instale manualmente as compilações de mesma versão. O atualizador só oferece versões mais novas.

Consulte os pré-requisitos e as verificações de empacotamento no [guia de publicação](RELEASING.md).

</details>

## Abrir um pull request

- Escolha [`Vnnc1/MK8-online`](https://github.com/Vnnc1/MK8-online) → **`fix-chore`** como destino. Mantenha o foco da mudança. Antes de fazer o commit local, revise as alterações preparadas e rode `git diff --cached --check`.
- Explique o problema e a solução. Informe os resultados dos testes e o que ficou sem verificação. Para mudanças visuais, inclua capturas de antes e depois.
- Dê crédito às fontes externas no [THIRD_PARTY](THIRD_PARTY.md) e na versão em inglês. Preserve os avisos de licença.
