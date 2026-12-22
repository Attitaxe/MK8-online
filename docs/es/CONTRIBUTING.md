# Cómo contribuir a MK8-online

[English](../../CONTRIBUTING.md) · [Português (Brasil)](../pt-BR/CONTRIBUTING.md) · **Español**

[¿Solo quieres jugar? Descarga el launcher.](../../README.es.md#descarga)

Puedes informar de un error, mejorar una traducción o probar la interfaz del launcher sin compilar el juego. Si quieres modificar el código, consulta la [hoja de ruta](../en/ROADMAP.md) y los [temas abiertos](https://github.com/Vnnc1/MK8-online/issues). Los enlaces a la documentación técnica llevan a la versión en inglés.

- [Informar de un error](#informar-de-un-error)
- [Editar la documentación](#editar-la-documentación)
- [Ejecutar el launcher](#ejecutar-el-launcher)
- [Localizar los archivos](#localizar-los-archivos)
- [Probar los cambios](#probar-los-cambios)
- [Enviar una solicitud de cambios](#enviar-una-solicitud-de-cambios)

> **Protege tus datos.** Nunca incluyas archivos del juego, claves de la consola, partidas guardadas, recursos gráficos o de audio ni código generado del juego en commits, adjuntos o datos de prueba. Si una prueba modifica tus datos, usa una copia aparte.

## Informar de un error

1. [Busca informes similares](https://github.com/Vnnc1/MK8-online/issues). Indica la versión del launcher, el sistema operativo, el procesador, la tarjeta gráfica y la versión del controlador.
2. Describe los pasos, qué esperabas y qué ocurrió. Incluye el modo de juego, el circuito, el número de jugadores y los mods activos.
3. **Si el juego se bloquea, déjalo abierto.** Elige **Soporte → Crear informe**. Revisa los datos personales y las capturas de pantalla del ZIP antes de adjuntarlo. En partidas entre varios equipos, genera un informe en cada uno.

[Registrar un problema recurrente con F10](../en/GUIDE.md#reporting-a-problem) · [Abrir un informe en GitHub](https://github.com/Vnnc1/MK8-online/issues/new)

## Editar la documentación

Puedes editar Markdown directamente en GitHub. Empieza en la rama [`fix-chore`](https://github.com/Vnnc1/MK8-online/tree/fix-chore), abre la vista previa de la página y comprueba los enlaces. No necesitas un compilador.

- Actualiza el README y la guía de contribución en inglés, portugués de Brasil y español en el mismo cambio. Mantén al día las guías técnicas en [inglés](../en) y [portugués](../pt-BR).
- Sustituye la información obsoleta en el [estado del proyecto](../en/STATUS.md). En el [registro técnico](../en/log/README.md), anota la fecha de cada hallazgo y usa una sección por tema, empezando por el más reciente. Guarda el historial en las [notas de cada versión](../releases).
- Conserva las redirecciones de `docs/STATUS.md` y `docs/THIRD_PARTY.md`. Hay comentarios en el código que apuntan a ellas.

## Ejecutar el launcher

Crea un fork del repositorio y clónalo. Desde la raíz de tu copia, crea una rama a partir de la última versión de `fix-chore`. Sustituye `my-change` por un nombre corto.

```sh
git fetch https://github.com/Vnnc1/MK8-online.git fix-chore
git switch -c my-change FETCH_HEAD
```

Usa Rust estable con `rustfmt` y Clippy y Python 3.12 de 64 bits. En Linux, sustituye `python` por `python3.12` en los comandos salvo que hayas activado un entorno virtual con esa versión. El importador necesita el SDK de .NET 10.

<details>
<summary><strong>Windows x64 · PowerShell 7</strong></summary>

Instala las herramientas de compilación de C++ de Visual Studio, el SDK de Windows y WebView2 Runtime. Ejecuta este comando desde la raíz del repositorio.

```powershell
.\scripts\start-launcher.ps1
```

El script descarga y verifica las versiones fijadas de los proyectos de origen, compila el launcher en modo release y lo abre.

</details>

<details>
<summary><strong>Linux amd64 · Ubuntu 24.04</strong></summary>

Instala los [paquetes de Ubuntu](../en/LINUX.md#ubuntu-2404-packages). Ejecuta estos comandos desde la raíz del repositorio.

```sh
python3.12 scripts/fetch-upstream.py
cargo build --release --locked -p mk8-online
./target/release/Launcher --data-dir "$PWD/local/launcher-test"
```

</details>

<details>
<summary><strong>Probar la interfaz con datos de ejemplo</strong></summary>

Una vez instaladas las herramientas de compilación de tu sistema, ejecuta este comando desde la raíz del repositorio.

```sh
python scripts/preview-launcher.py
```

El script compila el launcher en modo de depuración y abre la vista previa en el navegador. Edita [los archivos de la interfaz](../../apps/launcher/web) y recarga la página. El script define `MK8_WEB_ROOT` y guarda los datos en `local/design-preview`. Pulsa **Ctrl+C** para salir.

- Añade `/?storyboard=1#install` a la dirección del servidor para simular la instalación sin ejecutarla.
- Usa `--no-build` para reutilizar una compilación de depuración o `--target-dir PATH` para elegir el directorio de Cargo.

Las compilaciones de release incorporan la interfaz al ejecutable. Vuelve a compilarlas antes de probar un cambio.

</details>

## Localizar los archivos

| Área | Por dónde empezar |
| --- | --- |
| Launcher | [Interfaz y traducciones](../../apps/launcher/web) · [Código en Rust](../../apps/launcher/src) |
| Instalación y Miis | [Instalador](../../crates/installer) · [Validación](../../crates/manifest) · [Progreso de la compilación](../../crates/build-manager) |
| Juego en línea | [Salas y Steam](../../crates/session) · [Transporte](../../crates/transport) |
| Juego | [Perfiles y símbolos](../../games/mk8d) · [Recompilador](../../toolchain) · [Runtime](../../runtime/mk8) |
| Automatización | [Scripts](../../scripts) · [Pruebas](../../tests) · [Manifiestos de origen](../../upstream/manifests) |

Haz las adaptaciones de MK8 en `toolchain` o `runtime/mk8`. Conserva intactas las copias descargadas y los archivos generados. Los directorios `local/`, `target/` y `prebuilt/` contienen datos privados o generados.

Los transportes internos LAN, relay y P2P y el conversor estático de cabezas Mii solo están disponibles a través de la API. Consulta el [registro técnico](../en/log/README.md). Los agentes de programación deben leer [AGENTS.md](../../AGENTS.md) en portugués.

## Probar los cambios

Elige las pruebas que cubran tus cambios. Los flujos de [Windows](../../.github/workflows/ci.yml) y [Linux](../../.github/workflows/linux.yml) enumeran las dependencias y las pruebas de cada sistema.

<details>
<summary><strong>Rust</strong></summary>

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
```

</details>

<details>
<summary><strong>Interfaz del launcher y traducciones</strong></summary>

Usa un entorno virtual con Python 3.12. En Windows, las pruebas buscan `target/release/Launcher.exe`. En Linux, ejecuta primero `export MK8_LAUNCHER_EXE="$PWD/target/release/Launcher"`. Ajusta la misma variable si tu ejecutable está en otra ruta.

Las pruebas de importación de mods también requieren el entorno de Python del proyecto en `local/python`. Descarga las versiones fijadas con `python scripts/fetch-upstream.py` y ejecuta `.\scripts\setup-tools.ps1` en Windows o `python3.12 scripts/setup-linux.py` en Linux. Ejecuta los comandos del navegador en un entorno de desarrollo aparte.

```sh
cargo build --release --locked -p mk8-online
python -m pip install playwright
python -m playwright install chromium
python -m unittest discover -s tests -p test_launcher_languages.py
python -m unittest discover -s tests -p test_launcher_e2e.py
```

Para incluir la prueba de relay, asigna a `MK8_TEST_RELAY_EXE` la ruta del ejecutable de relay.

</details>

<details>
<summary><strong>Compilación del juego y pruebas de regresión</strong></summary>

Tras descargar las versiones fijadas de los proyectos de origen, ejecuta `.\scripts\setup-tools.ps1` en Windows o `python3.12 scripts/setup-linux.py` en Linux para preparar el entorno de Python del proyecto. Sigue el flujo de tu sistema para instalar las dependencias nativas.

- **Solo el host** — Reutiliza una copia preparada si el código del guest sigue siendo válido. Sustituye la carpeta del ejemplo por tu copia de prueba.
- **Guest o generador** — Vuelve a generar y compilar las unidades afectadas.
- **Estructuras compartidas o ABI** — Vuelve a compilar todos los componentes que las usan.

```powershell
.\local\python\Scripts\python.exe toolchain/build.py --config 'E:\MK8-TEST\config.json' --local 'E:\MK8-TEST' --runtime-only
```

Espera a que termine la compilación y comprueba el comportamiento que has cambiado en esa versión. Ejecuta las pruebas de Python correspondientes. Para ejecutar todas las pruebas (`python -m unittest discover -s tests`), instala también las dependencias del navegador y del sistema indicadas arriba.

Para probar la importación de DLC, usa tus propios archivos y una carpeta aislada.

```powershell
.\local\python\Scripts\python.exe toolchain/import_dlc.py --package 'D:\Switch\BoosterCoursePass.nsp' --keys 'D:\Switch\prod.keys' --local 'E:\MK8-TEST'
```

</details>

<details>
<summary><strong>Rendimiento con cuatro jugadores</strong></summary>

Usa una copia preparada de la versión 4.0.1 con el contador de vistas. Sustituye el nombre de la GPU por el nombre exacto que aparece en `[vk] using` en el registro del juego.

```sh
python scripts/test-race.py four-player --expect-gpu "Intel(R) Graphics"
```

La prueba se ejecuta sin sonido y copia la partida, el archivo INI y el perfil Mii de `local/`. Mide el inicio de la carrera en el Estadio Mario Kart a 1080p nativos y comprueba la GPU, el circuito, los jugadores, el tamaño de los lotes y la frecuencia de actualización de cada vista.

Compara `benchmark` en cada `run.json`. Usa el mismo `--cache-from PATH`, alterna el orden de las ejecuciones y añade `--env MK8_SUBMIT_DRAWS=0` para medir sin lotes. [Detalles de la medición](../en/log/performance.md#local-split-screen)

</details>

<details>
<summary><strong>Paquetes para Windows</strong></summary>

- `python scripts/package-launcher.py` genera `target/portable/Launcher.exe`.
- `python scripts/release.py` crea el instalador de prueba en la carpeta `dist/` del directorio de salida de Cargo. Instala manualmente las compilaciones de la misma versión. El actualizador solo ofrece versiones más recientes.

Consulta los requisitos y las comprobaciones de los paquetes en la [guía de publicación](../en/RELEASING.md).

</details>

## Enviar una solicitud de cambios

- Selecciona [`Vnnc1/MK8-online`](https://github.com/Vnnc1/MK8-online) → **`fix-chore`** como destino. Limita el cambio a un solo tema. Antes de hacer un commit local, revisa los cambios preparados y ejecuta `git diff --cached --check`.
- Explica el problema y la solución. Incluye los resultados de las pruebas y lo que no pudiste comprobar. Para cambios visuales, añade capturas del antes y el después.
- Reconoce las aportaciones externas en [THIRD_PARTY](../en/THIRD_PARTY.md) y su versión en portugués. Conserva los avisos de licencia.
