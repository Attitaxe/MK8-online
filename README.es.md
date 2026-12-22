<div align="center">

<img src="docs/tag-ratone-tend.png" alt="RatOne" width="160">

# MK8-online

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español**

</div>

Juega a **Mario Kart 8 Deluxe 4.0.1** de forma nativa en Windows o Linux. El launcher usa la recompilación estática para crear un ejecutable de PC a partir de tu copia del juego. Puedes jugar en solitario, en pantalla dividida o en línea.

> **Necesitas tu propia copia.** El proyecto no incluye archivos del juego, claves de la consola, partidas guardadas ni código recompilado del juego.

## Descarga

**[Prueba pública 0.9.0][release]** · [Notas de la versión](docs/releases/0.9.0.md) · [Todas las versiones](https://github.com/Vnnc1/MK8-online/releases)

| Sistema | Elige un paquete |
| --- | --- |
| Windows x64 | [Instalador][setup] · [ZIP portátil][portable] |
| Linux amd64 | [AppImage][appimage] · [tar.gz][tar] |

En **Windows**, ejecuta el instalador. Para usar el modo portátil, extrae el ZIP en una carpeta con permisos de escritura y abre `Launcher.exe`. Deja `portable.txt` en la misma carpeta.

El soporte para Linux es experimental. Consulta la [guía de instalación en Linux](docs/en/LINUX.md) o las [instrucciones para Steam Deck](docs/en/LINUX.md#steam-deck-ubuntu-via-distrobox). Las guías técnicas enlazadas están en inglés y también se ofrecen en portugués.

<details>
<summary><strong>¿Ya lo tienes instalado? Actualiza sin perder tus partidas</strong></summary>

Conserva tu carpeta de datos. En la versión instalada elige **Soporte → Actualizar ahora**. Si usas la versión portátil de Windows 0.8.1 o anterior, selecciona **Descargar ZIP portátil**, cierra el juego y el launcher y sustituye solo `Launcher.exe`.

Después de actualizar, usa **Instalar → Actualizar compilación** si el launcher te lo pide. Conserva `imports/mk8-4.0.1/extracted` y `dlc` en la carpeta de datos. Guarda una copia de los archivos originales y las claves por separado. [Actualizaciones y copias de seguridad](docs/en/GUIDE.md#updating-portable-mode-and-uninstalling)

</details>

## Primeros pasos

- Una GPU y un controlador compatibles con **Vulkan 1.3 o posterior**. En Windows también necesitas WebView2.
- Unos **28 GiB libres**, además del espacio para las herramientas y la caché. Un SSD acelera la primera compilación.
- Conexión a internet para las descargas iniciales.

1. Abre **Instalar → Archivos del juego**. En **Paquetes del juego**, elige el juego base, la **actualización 4.0.1** y el archivo `prod.keys` de tu consola. Si tienes una copia extraída con la actualización aplicada, elige [Carpeta ya extraída](docs/en/GUIDE.md#install-and-play).
2. Elige **Preparar juego**. El launcher descarga las herramientas y compila el juego en tu PC. Calcula unos 30 minutos. Si se interrumpe el proceso, **Reintentar** aprovecha los pasos completados.
3. En **Perfil Mii**, [crea un Mii o importa un archivo `.charinfo`](docs/en/GUIDE.md#mii). Espera a que termine la preparación del perfil.
4. Abre **Jugar**. Para correr sin una cuenta, haz clic en la flecha junto a **Iniciar juego** y elige **Iniciar sin conexión**.

## Juega con amigos

- **Pantalla dividida** — Inicia el juego sin conexión y elige **Multijugador**. Consulta cómo [conectar los mandos](docs/en/GUIDE.md#controllers) o activar el [modo experimental para 5 a 8 jugadores](docs/en/GUIDE.md#graphics).
- **En línea** — En **Jugar**, elige [Infinity](docs/en/GUIDE.md#infinity-account) o [Rustendo](docs/en/GUIDE.md#rustendo-account) (experimental) y pulsa **Iniciar juego**. Inicia sesión cuando se te solicite.
- **Steam o LAN** — Abre **En línea → Steam** para invitar a tus amigos. La [guía de salas](docs/en/GUIDE.md#steam-rooms-with-friends) también explica cómo acceder al modo LAN en el juego.

## Personaliza el juego

| Quiero… | Dónde encontrarlo |
| --- | --- |
| [Importar una partida guardada](docs/en/GUIDE.md#importing-save-data) | Jugar → Partidas guardadas → Importar partida guardada |
| [Ajustar los gráficos](docs/en/GUIDE.md#graphics), el sonido o los controles | [F1 → Ajustes](docs/en/GUIDE.md#in-game-menu-and-settings) en el juego |
| Añadir [Booster Course Pass](docs/en/GUIDE.md#booster-course-pass-dlc), [CTGP Deluxe](docs/en/GUIDE.md#ctgp-deluxe-course-pack) (solo sin conexión) o [mods](docs/en/GUIDE.md#romfs-mods) | Jugar → Contenido adicional |
| Ocultar la [actividad en Discord](docs/en/GUIDE.md#discord-rich-presence) | Configuración → Configuración del launcher |

<details>
<summary><strong>¿Qué cambia en la versión 0.9.0?</strong></summary>

- En **Mods RomFS → Explorar GameBanana** puedes buscar e instalar mods en ZIP, RAR y 7Z. Elige [Usar como → Variante](docs/en/GUIDE.md#native-cosmetic-variants) para conservar el piloto o la pieza original junto al mod. En el juego, selecciona al piloto o pulsa **X** sobre la pieza. Los demás equipos ven el original. Las variantes admiten hasta cuatro jugadores locales y se desactivan en CTGP.
- La **pantalla dividida** adapta el trabajo gráfico al número de jugadores. La [corrección del modo VS para 5 a 8 jugadores](docs/en/log/controllers.md) evita un cierre inesperado al salir tras cambiar de circuito. Completa la actualización de la compilación para aplicarla.
- Para jugar sin abrir Spacewar, desactiva **Integración con Steam** en **Configuración → Configuración del launcher**. Si Steam ya está conectado, reinicia el launcher.

</details>

## ¿Necesitas ayuda?

Consulta la [guía del usuario](docs/en/GUIDE.md) y la [solución de problemas](docs/en/GUIDE.md#troubleshooting) o entra en [Discord](https://discord.gg/Ge6uuhhd7s). El proyecto está en pruebas públicas. Entre los [problemas conocidos](docs/en/STATUS.md) están los tirones al usar por primera vez ciertos sombreadores y el aumento del consumo de memoria de vídeo entre circuitos.

**Si el juego se bloquea, déjalo abierto.** Elige **Soporte → Crear informe** en el launcher. Comprueba si el ZIP contiene datos personales o capturas de pantalla que prefieras mantener en privado. [Informa del problema](https://github.com/Vnnc1/MK8-online/issues/new) con los pasos para reproducirlo y adjunta el informe revisado. [Cómo registrar un problema recurrente con F10](docs/en/GUIDE.md#reporting-a-problem)

## Cómo contribuir

[Compilar el proyecto o enviar un cambio](docs/es/CONTRIBUTING.md) · [Hoja de ruta](docs/en/ROADMAP.md) · [Apoyar el proyecto en Ko-fi](https://ko-fi.com/vnnic)

## Créditos y licencia

[**RatOne**](https://github.com/Vnnc1) creó y mantiene MK8-online. El proyecto se basa en SMM2Recomp (GPLv3) y LASRecomp (MIT). El editor de Mii utiliza [FFL.js](https://github.com/ariankordi/FFL.js) (AGPL-3.0). El instalador de Windows incluye FFmpeg (LGPL 2.1). El código fuente de FFmpeg acompaña a cada versión.

La [GPL-3.0-or-later](LICENSE) cubre el código del proyecto. Los colaboradores conservan el reconocimiento y los derechos sobre sus aportaciones. Los [componentes de terceros](docs/en/THIRD_PARTY.md) mantienen sus [propias licencias](docs/licenses).

Este proyecto es independiente y no cuenta con la afiliación ni el respaldo de Nintendo o Valve. La licencia no otorga derechos sobre el código, los recursos ni las marcas de Nintendo. Mario Kart y los demás nombres pertenecen a sus respectivos titulares.

[release]: https://github.com/Vnnc1/MK8-online/releases/tag/v0.9.0
[setup]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-setup.exe
[portable]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-windows-x64-portable.zip
[appimage]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.AppImage
[tar]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.tar.gz
