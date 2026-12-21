"""Language switching against the real launcher; installer UI uses isolated API fixtures."""
import json
import re
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]

# Infinity points at a closed local port, so a test
os.environ["MK8_INFINITY_ACCOUNTS"] = os.environ["MK8_INFINITY_DIRECTORY"] = "http://127.0.0.1:9"
WEB = ROOT / "apps/launcher/web"


class LanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def test_launcher_log_uses_the_selected_language(self):
        page = self.browser.new_page(locale="en-US")
        self.addCleanup(page.close)

        def route(request):
            path = request.request.url.removeprefix("http://mk8.test/")
            if path == "api/language":
                request.fulfill(json={"ok": True})
            elif not path:
                request.fulfill(content_type="text/html", body=(
                    '<meta name="mk8-language" content="en"><meta name="mk8-token" content="test">'
                    '<select id="language"><option>en</option><option>es</option><option>pt-BR</option></select>'
                    '<p id="warning"></p><pre id="log"></pre><script src="/i18n.js"></script>'
                ))
            else:
                request.fulfill(path=WEB / path)

        page.route("http://mk8.test/**", route)
        page.goto("http://mk8.test/")
        raw = (
            "ValueError: Ferramentas Linux ausentes: clang, lld Instale com: sudo apt install clang lld\n"
            "== Etapa 1/1: Ferramentas Linux ==\n"
            "Instalando os pacotes do Ubuntu que faltam: clang lld\n"
            "Importação: reaproveitando arquivos extraídos.\n"
            "MK8: verificando entradas e runtime.\n"
            "Ligando módulo sdk...\n"
            "Dependências verificadas: 109 executáveis/DLLs.\n"
            "== Etapa 1/1: Importação do Booster Course Pass ==\n"
            "  File \"C:\\Example\\import_dlc.py\", line 119\n"
            "ValueError: DLC: dados do jogo fora da pasta selecionada.\n"
            "ValueError: DLC: contents.dat tem 10 bytes. Esperado: 4096 bytes. "
            "O Booster Course Pass do pacote não corresponde à edição v65536 verificada; "
            "extraia uma nova cópia do seu console.\n"
            "ValueError: DLC: o SHA-256 de contents.dat não corresponde ao perfil.\n"
            "Etapa 1/1 (Importação do Booster Course Pass) falhou (exit code: 1). "
            "DLC: dados do jogo fora da pasta selecionada. Consulte o log, corrija e tente de novo.\n"
        )
        member = "a3e030a30e112d39de059a24f7c80b63.nca"
        warning = (
            "Etapa 1/1 (Importação do Booster Course Pass) falhou (exit code: 1). "
            f"DLC: falta o arquivo {member} (ou a variante .ncz) no NSP/NSZ do Booster Course Pass "
            "0100152000023001 v65536. Consulte o log, corrija e tente de novo."
        )
        page.evaluate("""async ([raw, warning]) => {
            await i18n.ready;
            i18n.log(document.getElementById('log'), raw);
            i18n.text(document.getElementById('warning'), warning, { translateFields: true });
        }""", [raw, warning])
        log = page.locator("#log")
        notice = page.locator("#warning")
        expect(log).to_contain_text("ValueError: Missing Linux tools: clang, lld Install with: sudo apt install clang lld")
        expect(log).to_contain_text("Step 1/1: Linux tools")
        expect(log).to_contain_text("Installing missing Ubuntu packages: clang lld")
        expect(log).to_contain_text("Import: reusing extracted files.")
        expect(log).to_contain_text("MK8: checking inputs and runtime.")
        expect(log).to_contain_text("Dependencies verified: 109 executables/DLLs.")
        expect(log).to_contain_text("Step 1/1: Booster Course Pass import")
        expect(log).to_contain_text("DLC: contents.dat is 10 bytes. Expected 4096 bytes. The package's Booster Course Pass")
        expect(log).to_contain_text("DLC: the SHA-256 checksum of contents.dat does not match the profile.")
        expect(log).to_contain_text("ValueError: DLC: game data is outside the selected folder.")
        expect(log).to_contain_text("Step 1/1 (Booster Course Pass import) failed (exit code: 1). DLC: game data is outside")
        self.assertIn('  File "C:\\Example\\import_dlc.py", line 119\n', log.text_content())
        expect(notice).to_have_text(
            "Step 1/1 (Booster Course Pass import) failed (exit code: 1). "
            f"DLC: the Booster Course Pass 0100152000023001 v65536 NSP/NSZ is missing {member} "
            "or its .ncz variant. Check the log, fix the error, and try again."
        )
        page.select_option("#language", "es")
        expect(log).to_contain_text("MK8: comprobando los archivos de entrada y el entorno de ejecución.")
        expect(log).to_contain_text("Dependencias verificadas: 109 ejecutables/DLL.")
        expect(log).to_contain_text("Enlazando módulo sdk...")
        expect(log).to_contain_text("Paso 1/1:")
        expect(log).to_contain_text("Paso 1/1: Herramientas de Linux")
        expect(log).to_contain_text("Instalando los paquetes de Ubuntu que faltan: clang lld")
        expect(log).to_contain_text("ValueError: DLC: los datos del juego están fuera de la carpeta seleccionada.")
        expect(log).to_contain_text("DLC: contents.dat tiene 10 bytes. Se esperaban 4096 bytes. El Booster Course Pass")
        expect(log).to_contain_text("DLC: la suma SHA-256 de contents.dat no coincide con el perfil.")
        expect(notice).to_contain_text(f"en el NSP/NSZ del Booster Course Pass 0100152000023001 v65536 falta {member}")
        page.select_option("#language", "pt-BR")
        expect(page.locator("html")).to_have_attribute("lang", "pt-BR")
        self.assertEqual(raw, log.text_content())
        self.assertEqual(warning, notice.text_content())
        import sys
        sys.path.insert(0, str(ROOT / "toolchain"))
        from messages import translate
        for origin in ("en", "es"):
            localized = translate(raw, origin)
            page.evaluate("raw => i18n.log(document.getElementById('log'), raw)", localized)
            for target in ("en", "es", "pt-BR"):
                page.select_option("#language", target)
                expect(page.locator("html")).to_have_attribute("lang", target)
                expect(log).to_have_text(translate(raw, target))
        filename = "ValueError: DLC: arquivo não corresponde ao perfil: Instalar"
        page.evaluate("raw => i18n.log(document.getElementById('log'), raw)", translate(filename, "es"))
        page.select_option("#language", "en")
        expect(log).to_have_text("ValueError: DLC: file does not match the profile: Instalar")

    def test_unsupported_saved_locale_and_catalog_failures(self):
        for saved, failed, language, text in (("fr", "", "en", "Installation"),
                                              ("en", "es.json", "en", "Installation"),
                                              ("en", "en.json", "pt-BR", "Language files unavailable."),
                                              ("es", "es.json", "pt-BR", "No se pudo cargar el idioma."),
                                              ("pt-BR", "en.json", "pt-BR", "Não foi possível carregar o idioma.")):
            with self.subTest(saved=saved, failed=failed):
                page = self.browser.new_page(locale="es-MX")
                def route(request):
                    path = request.request.url.removeprefix("http://mk8.test/")
                    if not path:
                        request.fulfill(content_type="text/html", body=(
                            f'<meta charset="utf-8"><meta name="mk8-language" content="{saved}"><meta name="mk8-token" content="test">'
                            '<body><p>Instalação</p><script src="/i18n.js"></script>'
                            '<script>i18n.ready.catch(() => {});</script></body>'))
                    elif path == failed:
                        request.fulfill(status=503, body="unavailable")
                    else:
                        request.fulfill(path=WEB / path)
                page.route("http://mk8.test/**", route)
                try:
                    page.goto("http://mk8.test/")
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator("body")).to_contain_text(text)
                finally:
                    page.close()

    def test_missing_catalog_keeps_installer_usable_and_allows_retry(self):
        page = self.browser.new_page(locale="en-US")
        self.addCleanup(page.close)

        def route(req):
            path = req.request.url.removeprefix("http://mk8.test/")
            if path.startswith("api/"):
                req.fulfill(json={"ok": True, "data": {"platform": "linux", "version": "test",
                    "app": "/app", "data": "/data", "free_gib": None}})
            else:
                req.fulfill(path=WEB / (path or "setup.html"))

        page.route("http://mk8.test/**", route)
        page.route("**/en.json", lambda req: req.fulfill(status=503), times=1)
        page.goto("http://mk8.test/")
        expect(page.locator("#language")).to_have_value("pt-BR")
        expect(page.locator("#data")).to_have_value("/data")
        page.select_option("#language", "en")
        page.click("#go-paths")
        page.fill("#data", "relative")
        expect(page.locator("#space")).to_have_text("Choose folders using absolute paths.")
        page.select_option("#language", "es")
        expect(page.locator("#space")).to_have_text("Elige carpetas con rutas absolutas.")

    def test_guide_uses_game_language(self):
        page = self.browser.new_page(locale="de-DE")
        self.addCleanup(page.close)
        for lang, title in [("", "How to Play"), ("pt-BR", "Como jogar"), ("es", "Cómo jugar")]:
            def route(req):
                path = req.request.url.removeprefix("http://mk8.test/")
                if path:
                    req.fulfill(path=WEB / path)
                else:
                    html = (WEB / "how-to-play.html").read_text(encoding="utf-8")
                    req.fulfill(content_type="text/html", body=html.replace("__LANGUAGE__", lang))

            page.route("http://mk8.test/**", route)
            page.goto("http://mk8.test/")
            expect(page.locator("h1")).to_have_text(title)
            page.unroute("http://mk8.test/**", route)

    def start_launcher(self, folder):
        state_file = folder / "launcher.json"
        if state_file.exists():
            state_file.unlink()
        process = subprocess.Popen(
            [os.environ.get("MK8_LAUNCHER_EXE", str(ROOT / "target/release/Launcher.exe")),
             "--headless", "--data-dir", str(folder)],
            env={**os.environ, "MK8_NATIVE_TOOLS": str(folder / "native-tools")},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self.addCleanup(lambda: process.poll() is None and process.terminate())
        deadline = time.monotonic() + 15
        while not state_file.exists():
            if process.poll() is not None or time.monotonic() > deadline:
                self.fail("Launcher did not start")
            time.sleep(0.05)
        return process, json.loads(state_file.read_text())["url"]

    def test_language_survives_new_server_and_preserves_user_data(self):
        with tempfile.TemporaryDirectory(prefix="mk8-language-ui-") as temporary:
            folder = Path(temporary)
            process, url = self.start_launcher(folder)
            page = self.browser.new_page(locale="en-US", viewport={"width": 1365, "height": 1024})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                with page.expect_request(lambda req: req.url.endswith("/api/status")) as initial_status:
                    page.goto(url)
                self.assertEqual(initial_status.value.headers["x-mk8-language"], "en")
                expect(page.get_by_role("heading", name="Installation", exact=True)).to_be_visible()
                page.locator('[data-tab="play"]').click()
                page.locator("#play-language").click()
                game_language = page.locator("#play-game-language")
                expect(game_language.locator('option[value="es"]')).to_have_text("Spanish (Spain)")
                expect(game_language.locator('option[value="es-419"]')).to_have_text("Spanish (Latin America)")
                expect(game_language.locator('option[value="pt"]')).to_have_text("Portuguese (Portugal)")
                for code in ("es-419", "pt"):
                    game_language.select_option(code)
                    expect(page.locator("#play-game-language-status")).to_contain_text("Saved")
                    self.assertIn(f"language = {code}", (folder / "user-no-mii/mk8d.ini").read_text().splitlines())
                expect(page.locator("html")).to_have_attribute("lang", "en")
                page.get_by_role("button", name="Settings", exact=True).click()
                page.get_by_role("tab", name="Controls", exact=True).click()
                vibration = page.get_by_role("slider", name="Rumble intensity")
                expect(vibration).to_have_value("25")
                expect(vibration).to_have_attribute("aria-valuetext", "25%")
                vibration.fill("35")
                expect(vibration).to_have_attribute("aria-valuetext", "35%")
                page.get_by_role("button", name="Save settings", exact=True).click()
                expect(page.locator("#settings-save")).to_be_disabled()
                expect(vibration).to_be_enabled()
                self.assertIn("rumble_intensity = 35", (folder / "user-no-mii/mk8d.ini").read_text())
                token = page.locator('meta[name="mk8-token"]').get_attribute("content")
                saved = page.request.post(url + "/api/username", headers={"X-MK8-Token": token}, data=json.dumps({"name": "Instalar"}))
                self.assertTrue(saved.json()["ok"])
                page.get_by_role("button", name="Online", exact=True).click()
                expect(page.locator("#rustendo-login")).to_have_text("Sign in to Rustendo")
                expect(page.locator("#infinity-login")).to_have_text("Sign in with Discord")
                page.locator("#online-steam").click()
                page.locator("#steam-invite-friends summary").click()
                page.locator("#friend-filter").fill("literal-private-value")
                page.get_by_label("Language", exact=True).select_option("pt-BR")
                expect(page.locator("html")).to_have_attribute("lang", "pt-BR")
                expect(page.locator("#rustendo-login")).to_have_text("Entrar no Rustendo")
                expect(page.locator("#friend-filter")).to_have_value("literal-private-value")
                with page.expect_request(lambda req: req.url.endswith("/api/status") and
                                          req.headers.get("x-mk8-language") == "es"):
                    page.get_by_label("Idioma", exact=True).select_option("es")
                expect(page.locator("html")).to_have_attribute("lang", "es")
                expect(page.locator("#rustendo-login")).to_have_text("Iniciar sesión en Rustendo")
                expect(page.locator("#infinity-login")).to_have_text("Iniciar sesión con Discord")
                expect(page.get_by_role("button", name="Crear sala", exact=True)).to_be_visible()
                expect(page.locator("#friend-filter")).to_have_value("literal-private-value")
                page.get_by_label("Idioma", exact=True).select_option("en")
                expect(page.get_by_role("button", name="Create room", exact=True)).to_be_visible()
                expect(page.locator('#steam-host-manual')).to_have_text('Create manual room')
                expect(page.locator('#steam-navigation option[value="manual"]')).to_have_text('Navigate manually in game')
                page.get_by_role("button", name="Install", exact=True).click()
                expect(page.locator('#prepare-dlc-package')).to_have_attribute('placeholder', 'Leave empty to build without importing DLC')
                expect(page.locator("#flow-step-2")).to_have_count(0)
                expect(page.locator("#flow-next")).to_have_text("Prepare game")
                response = page.request.post(url + "/api/language", headers={"X-MK8-Token": token}, data=json.dumps({"language": "fr"}))
                self.assertEqual(response.status, 400)
                self.assertEqual(json.loads((folder / "language.json").read_text()), "en")
                self.assertEqual(json.loads((folder / "username.json").read_text()), "Instalar")
                process.terminate()
                process.wait(timeout=10)
                process, url = self.start_launcher(folder)
                page.goto(url)
                expect(page.locator("html")).to_have_attribute("lang", "en")
                expect(page.get_by_role("heading", name="Installation", exact=True)).to_be_visible()
                page.get_by_role("button", name="Play", exact=True).click()
                expect(game_language).to_have_value("pt")
                page.get_by_role("button", name="Settings", exact=True).click()
                page.get_by_role("tab", name="Controls", exact=True).click()
                expect(vibration).to_be_enabled()
                expect(vibration).to_have_value("35")
                vibration.press("Home")
                expect(vibration).to_have_attribute("aria-valuetext", "0%")
                page.get_by_role("button", name="Save settings", exact=True).click()
                expect(vibration).to_be_enabled()
                expect(page.locator("#settings-save")).to_be_disabled()
                self.assertIn("controller_vibration = 0", (folder / "user-no-mii/mk8d.ini").read_text())
                page.get_by_role("button", name="Online", exact=True).click()
                page.locator("#online-steam").click()
                expect(page.get_by_role("heading", name="Your room", exact=True)).to_be_visible()
                page.get_by_label("Language", exact=True).select_option("pt-BR")
                page.reload()
                expect(page.get_by_role("heading", name="Instalação", exact=True)).to_be_visible()
                page.get_by_label("Idioma", exact=True).select_option("es")
                expect(page.locator("html")).to_have_attribute("lang", "es")
                page.reload()
                expect(page.get_by_role("heading", name="Instalación", exact=True)).to_be_visible()
                self.assertEqual(json.loads((folder / "language.json").read_text()), "es")
                page.get_by_label("Idioma", exact=True).select_option("en")
                expect(page.locator("html")).to_have_attribute("lang", "en")
                token = page.locator('meta[name="mk8-token"]').get_attribute("content")
                status = page.request.get(url + "/api/status", headers={"X-MK8-Token": token}).json()["data"]
                status["build"].update(state="running", phase="Compilando para o seu PC", percent=42, started_ms=int(time.time() * 1000) - 60000)
                page.route("**/api/status", lambda route: route.fulfill(json={"ok": True, "data": status}))
                expect(page.locator("#build-phase")).to_have_text("Compiling for your PC")
                expect(page.locator("#build-summary")).to_have_text("Compiling for your PC · 42%")
                page.get_by_label("Language", exact=True).select_option("pt-BR")
                expect(page.locator("#build-phase")).to_have_text("Compilando para o seu PC")
                page.get_by_label("Idioma", exact=True).select_option("es")
                expect(page.locator("#build-phase")).to_have_text("Compilando para tu PC")
                expect(page.locator("#build-summary")).to_have_text("Compilando para tu PC · 42%")
                page.get_by_label("Idioma", exact=True).select_option("en")
                expect(page.locator("#build-phase")).to_have_text("Compiling for your PC")
                status["build"].update(
                    state="failed",
                    detail="Falha de integridade no pacote da atualização 4.0.1. "
                           "Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo.",
                )
                expect(page.locator("#build-detail")).to_contain_text("The 4.0.1 update package failed integrity verification.")
                page.get_by_label("Language", exact=True).select_option("pt-BR")
                expect(page.locator("#build-detail")).to_contain_text("Falha de integridade no pacote da atualização 4.0.1.")
                page.get_by_label("Idioma", exact=True).select_option("es")
                expect(page.locator("#build-detail")).to_contain_text("El paquete de la actualización 4.0.1 no superó la verificación de integridad.")
                status["build"]["detail"] = (
                    "Falha de integridade no pacote do jogo base. "
                    "Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo."
                )
                expect(page.locator("#build-detail")).to_contain_text("El paquete del juego base no superó la verificación de integridad.")
                page.get_by_label("Idioma", exact=True).select_option("en")
                expect(page.locator("#build-detail")).to_contain_text("The base game package failed integrity verification.")
                page.unroute("**/api/status")
                expect(page.locator("#build-live")).to_be_hidden()
                page.set_viewport_size({"width": 390, "height": 844})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                screenshots = ROOT / "local/screenshots"
                screenshots.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshots / "launcher-english-mobile.png"), full_page=True)
                page.set_viewport_size({"width": 1365, "height": 1024})
                page.screenshot(path=str(screenshots / "launcher-english.png"), full_page=True)
                self.assertEqual(errors, [])
            finally:
                page.close()
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)

    def test_mod_import_runs_in_selected_language(self):
        from zipfile import ZipFile
        from test_tool_language import messages
        with tempfile.TemporaryDirectory(prefix="mk8-mod-language-") as temporary:
            folder = Path(temporary)
            archive = folder / "Instalar.zip"
            process, url = self.start_launcher(folder)
            page = self.browser.new_page(locale="es-MX")
            try:
                page.goto(url)
                token = page.locator('meta[name="mk8-token"]').get_attribute("content")
                for code in ("en", "es", "pt-BR", "unsupported"):
                    if code == "unsupported":
                        (folder / "language.json").write_text(json.dumps(code), encoding="utf-8")
                        page.reload()
                        expect(page.locator("html")).to_have_attribute("lang", "en")
                    else:
                        page.locator("#language").select_option(code)
                        expect(page.locator("html")).to_have_attribute("lang", code)
                    for entry, state, name in (("empty.txt", "failed", "Instalar"),
                                               ("Course/Instalar.txt", "done", f"Instalar-{code}")):
                        with ZipFile(archive, "w") as package:
                            package.writestr(entry, "synthetic fixture")
                        response = page.request.post(url + "/api/mods/import", headers={"X-MK8-Token": token},
                                                     data=json.dumps({"name": name, "path": str(archive)}))
                        self.assertTrue(response.json()["ok"], response.text())
                        self.assertEqual(response.json()["data"]["state"], "running", response.text())
                        deadline = time.monotonic() + 10
                        while True:
                            current = page.request.get(url + "/api/status", headers={"X-MK8-Token": token}).json()["data"]["mod_import"]
                            if current["state"] != "running" or time.monotonic() >= deadline:
                                break
                            time.sleep(0.05)
                        self.assertEqual(current["state"], state, current)
                        log = (folder / "mods-import.log").read_text(encoding="utf-8")
                        self.assertIn(messages.translate("Instalação de mod RomFS", code), log)
                        target = folder / "user-no-mii/mods" / name / "romfs"
                        if state == "failed":
                            expected = messages.translate("Não encontrei arquivos RomFS no pacote.", code)
                            self.assertIn("ValueError: " + expected, log, current)
                            self.assertFalse(target.exists())
                        else:
                            self.assertIn(messages.translate("== Concluído ==", code), log)
                            self.assertEqual((target / entry).read_text(), "synthetic fixture")
                page.goto(url + "/mii-model.html")
                expect(page.get_by_text("GLB model (up to 8 MiB)", exact=True)).to_be_visible()
            finally:
                page.close()
                process.terminate()
                process.wait(timeout=10)

    def test_rebuild_control_uses_existing_preparation(self):
        """Recompilação visível, bilíngue e bloqueada durante operações, sem arquivos comerciais."""
        page = self.browser.new_page(locale="en-US", viewport={"width": 1365, "height": 1024})
        self.addCleanup(page.close)
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        status = {
            "version": "0.1.8", "room_menu": 0, "windowed": False, "last_report": None,
            "data_dir": "C:/fixture", "native_dialogs": False, "tools_ready": True,
            "setup": {"state": "idle"}, "files": {"folder": True, "ready": True},
            "checks": [], "candidate": True, "candidate_stale": False, "installed": False,
            "game_pid": None, "game_exit": None, "updates": {"configured": False},
            "session": {"hosting": False, "slot": None, "connected": False, "internet_available": False},
            "build": {"state": "candidate", "detail": "", "percent": 100,
                      "started_ms": None, "duration_s": 20},
        }
        config = {"exefs": "C:/fixture/exefs", "base_package": "", "update_package": "", "prod_keys": ""}
        settings = json.loads((WEB.parent / "game-settings.json").read_text(encoding="utf-8"))
        settings["values"] = {
            field["key"]: field["default"]
            for group in settings["groups"]
            for field in group["fields"]
        }
        language = "en"

        def route(request):
            nonlocal language
            path = request.request.url.split("mk8.test", 1)[1]
            if path.startswith("/api/"):
                body = request.request.post_data_json if request.request.method == "POST" else None
                requests.append((path, body))
                data = {}
                if path == "/api/status":
                    data = status
                elif path == "/api/config":
                    data = config
                elif path == "/api/settings":
                    data = settings
                elif path == "/api/game-folder":
                    data = {"config": config}
                elif path == "/api/username":
                    data = "Teste"
                elif path == "/api/language":
                    language = body["language"]
                request.fulfill(json={"ok": True, "data": data})
            else:
                file = WEB / ("index.html" if path == "/" else path.split("?", 1)[0][1:])
                text = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".cjs": "text/javascript",
                        ".json": "application/json", ".css": "text/css", ".svg": "image/svg+xml"}
                if file.suffix in text:
                    body = file.read_text(encoding="utf-8").replace("__TOKEN__", "test").replace("__LANGUAGE__", language)
                    # Same rewrite as apps/launcher/src/server.rs for the vendored FFL.js modules.
                    body = body.replace("from 'three'", "from '/vendor/three/three.module.js'")
                    request.fulfill(body=body, content_type=text[file.suffix] + "; charset=utf-8")
                else:
                    binary = {".wasm": "application/wasm", ".png": "image/png",
                              ".svg": "image/svg+xml", ".ttf": "font/ttf", ".webp": "image/webp"}
                    request.fulfill(body=file.read_bytes(), content_type=binary[file.suffix])

        page.route("http://mk8.test/**", route)
        page.goto("http://mk8.test/#install")
        page.get_by_role("button", name="Install", exact=True).click()
        rebuild = page.locator("#build")
        expect(rebuild).to_have_text("Rebuild game")
        page.evaluate("refresh()")
        requests.clear()
        page.evaluate("Promise.all([refresh(), refresh()])")
        self.assertFalse({"/api/game/log", "/api/log"} & {path for path, _ in requests})
        expect(rebuild).to_be_visible()
        expect(rebuild).to_be_enabled()
        expect(page.locator("#build-done")).to_be_visible()
        expect(page.locator("#go-play")).to_be_visible()
        screenshots = ROOT / "local/screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        for width, height in ((1365, 1024), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            banner = page.locator("#build-done").bounding_box()
            for button in (rebuild, page.locator("#go-play")):
                expect(button).to_be_visible()
                box = button.bounding_box()
                self.assertGreaterEqual(box["y"], banner["y"] + banner["height"])
                self.assertGreaterEqual(box["x"], 0)
                self.assertLessEqual(box["x"] + box["width"], width)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(screenshots / f"launcher-rebuild-{width}.png"), full_page=True, animations="disabled")
        page.set_viewport_size({"width": 1365, "height": 1024})
        page.get_by_label("Language", exact=True).select_option("pt-BR")
        expect(rebuild).to_have_text("Recompilar jogo")
        page.get_by_label("Idioma", exact=True).select_option("en")
        expect(page.locator("html")).to_have_attribute("lang", "en")
        page.get_by_role("button", name="Install", exact=True).click()
        page.locator("#flow-step-1").click()
        rebuild.click()
        expect(page.locator("#build-done")).to_be_visible()
        page.wait_for_function("!busy")
        self.assertEqual([body for path, body in requests if path == "/api/prepare"], [{"dlc_package": ""}])
        self.assertEqual([body for path, body in requests if path == "/api/game-folder"], [{"path": "C:/fixture"}])

        # Ao reabrir, o manifesto existe e o supervisor começa no estado idle.
        status["build"].update(state="idle")
        page.reload()
        page.get_by_role("button", name="Install", exact=True).click()
        expect(rebuild).to_have_text("Rebuild game")
        page.evaluate("refresh()")
        requests.clear()
        page.evaluate("Promise.all([refresh(), refresh()])")
        self.assertFalse({"/api/game/log", "/api/log"} & {path for path, _ in requests})
        expect(rebuild).to_be_visible()
        for field, value in (("game_pid", 123), ("setup", {"state": "running", "steps": [], "total": 0})):
            previous = status[field]
            status[field] = value
            page.evaluate("refresh()")
            expect(rebuild).to_be_disabled()
            status[field] = previous
        status["build"].update(state="running")
        page.evaluate("refresh()")
        expect(rebuild).to_be_disabled()
        expect(rebuild).to_be_hidden()
        for state in ("failed", "cancelled"):
            status["build"].update(state=state)
            page.evaluate("refresh()")
            expect(rebuild).to_have_text("Try again")
            expect(rebuild).to_be_visible()
            expect(rebuild).to_be_enabled()
        status["build"].update(state="idle")
        status["candidate_stale"] = True
        page.evaluate("refresh()")
        expect(rebuild).to_have_text("Update build")
        status.update(candidate=False, candidate_stale=False)
        page.evaluate("refresh()")
        expect(rebuild).to_have_text("Prepare game")

        # A primeira compilação com pacotes oferece a limpeza somente depois do sucesso.
        config.update(base_package="base.nsp", update_package="update.nsz", exefs="")
        status["files"].update(folder=False, base_ok=True, update_ok=True)
        page.reload()
        expect(page.locator("#source-packages")).to_be_checked()
        status["build"].update(state="running", percent=50)
        page.evaluate("refresh()")
        status["build"].update(state="failed")
        page.evaluate("refresh()")
        expect(page.locator("#notice")).not_to_contain_text("free up space")
        status["build"].update(state="running")
        page.evaluate("refresh()")
        folder = "C:/fixture/imports/mk8-4.0.1/extracted"
        status["files"].update(import_folder=folder, imported=True)
        status.update(candidate=True)
        status["build"].update(state="candidate", percent=100)
        page.evaluate("refresh()")
        expect(page.locator("#source-folder")).to_be_checked()
        expect(page.locator("#game-folder")).to_have_value(folder)
        expect(page.locator("#notice")).to_contain_text("free up space")
        page.locator("#notice-close").click()
        page.evaluate("refresh()")
        expect(page.locator("#notice-popup")).to_be_hidden()

        # Após atualizar e remover os pacotes, preservar a validação da importação.
        status.update(candidate_stale=True, candidate_outdated=True)
        status["files"].update(base_ok=False, update_ok=False, keys_ok=False)
        status["build"].update(state="idle")
        page.reload()
        expect(page.locator("#source-folder")).to_be_checked()
        expect(page.locator("#game-folder")).to_have_value(folder)
        expect(page.locator("#notice")).not_to_contain_text("free up space")
        expect(rebuild).to_have_text("Update build")
        requests.clear()
        page.locator("#flow-step-1").click()
        rebuild.click()
        page.wait_for_function("!busy")
        self.assertEqual([path for path, body in requests if body is not None and
                          path in ("/api/config", "/api/game-folder", "/api/prepare")], ["/api/prepare"])
        status["checks"] = [{"name": "RomFS extraído", "ok": False, "detail": "Missing"}]
        page.reload()
        page.evaluate("refresh()")
        expect(page.locator("#source-packages")).to_be_checked()
        self.assertEqual(errors, [])

    def test_uninstaller_uses_saved_language_and_requires_full_removal_confirmation(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        submissions = []

        def route(request):
            path = request.request.url.removeprefix("http://mk8.test/")
            if path == "api/state":
                request.fulfill(json={"ok": True, "data": {"version": "test", "data": "D:/Games/MK8"}})
            elif path == "api/uninstall":
                submissions.append(request.request.post_data_json)
                request.fulfill(json={"ok": True, "data": {}})
            elif not path:
                html = (WEB / "uninstall.html").read_text(encoding="utf-8")
                request.fulfill(body=html.replace("__LANGUAGE__", "en"), content_type="text/html; charset=utf-8")
            else:
                request.fulfill(path=WEB / path)

        page.route("http://mk8.test/**", route)
        for purge in (False, True):
            page.goto("http://mk8.test/")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("[value=keep]")).to_be_checked()
            if purge:
                page.locator("[value=all]").check()
                expect(page.locator("#remove")).to_be_disabled()
                page.locator("#confirm").check()
            page.locator("#remove").click()
            expect(page.locator("#done")).to_be_visible()
            self.assertEqual(submissions[-1], {"purge": purge, "confirmed": purge})

    def test_installer_follows_spanish_locale_and_defaults_to_english(self):
        for locale, language, heading in (("es-MX", "es", "Bienvenido a MK8-online"),
                                          ("de-DE", "en", "Welcome to MK8-online")):
            with self.subTest(locale=locale):
                self.installer_language(locale, language, heading)

    def installer_language(self, locale, language, heading):
        page = self.browser.new_page(locale=locale, viewport={"width": 880, "height": 620})

        def route(request):
            path = request.request.url.split("mk8.test", 1)[1]
            if path.startswith("/api/"):
                request.fulfill(json={"ok": True, "data": {"version": "0.2.0", "app": "C:\\Apps\\MK8-online", "data": "D:\\Games\\MK8-online", "desktop": True, "update": False, "needed_gib": 30}})
                return
            file = WEB / ("setup.html" if path == "/" else path[1:])
            mime = {".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".css": "text/css",
                    ".svg": "image/svg+xml"}[file.suffix]
            request.fulfill(body=file.read_text(encoding="utf-8").replace("__TOKEN__", "test").replace("__LANGUAGE__", ""), content_type=mime + "; charset=utf-8")

        try:
            page.route("http://mk8.test/**", route)
            page.goto("http://mk8.test/")
            expect(page.get_by_role("heading", name=heading)).to_be_visible()
            expect(page.locator("html")).to_have_attribute("lang", language)
            expect(page.locator("#language")).to_have_value(language)
        finally:
            page.close()

    def test_installer_buttons_are_reachable_in_a_short_window(self):
        page = self.browser.new_page(locale="en-US", viewport={"width": 640, "height": 440})
        self.addCleanup(page.close)

        def route(request):
            path = request.request.url.removeprefix("http://mk8.test")
            if path.startswith("/api/"):
                request.fulfill(json={"ok": True, "data": {
                    "version": "0.6.4", "app": r"C:\Apps\MK8-online", "data": r"D:\Games\MK8-online",
                    "desktop": False, "update": False, "needed_gib": 30, "free_gib": 60,
                }})
                return
            file = WEB / ("setup.html" if path == "/" else path[1:])
            request.fulfill(path=file)

        page.route("http://mk8.test/**", route)
        page.goto("http://mk8.test/")
        start = page.locator("#go-paths")
        expect(start).not_to_be_in_viewport()
        page.mouse.move(490, 300)
        page.mouse.wheel(0, 900)
        expect(start).to_be_in_viewport(timeout=2500)
        start.click()
        expect(page.locator("#paths h1")).to_be_in_viewport()
        self.assertEqual(page.evaluate("window.scrollY"), 0)
        page.mouse.wheel(0, 900)
        expect(page.locator("#install")).to_be_in_viewport()

    def test_installer_refuses_data_folder_without_hard_links(self):
        page = self.browser.new_page(locale="en-US", viewport={"width": 880, "height": 620})

        def route(request):
            path = request.request.url.split("mk8.test", 1)[1]
            if path.startswith("/api/"):
                if path == "/api/state":
                    data = {"version": "0.4.0", "app": "C:\\Apps\\MK8-online", "data": "D:\\Games\\MK8-online", "desktop": True, "update": False, "needed_gib": 30}
                elif path == "/api/space":
                    folder = request.request.post_data_json["path"]
                    if folder.startswith("E:"):
                        return request.fulfill(json={"ok": False, "error": "Read error"})
                    supported = folder.startswith("C:")
                    data = {"free_gib": 400.0, "hard_disk": False, "file_system": "NTFS" if supported else "exFAT", "hard_links": supported}
                else:
                    data = {}
                request.fulfill(json={"ok": True, "data": data})
                return
            file = WEB / ("setup.html" if path == "/" else path[1:])
            mime = {".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".css": "text/css",
                    ".svg": "image/svg+xml"}[file.suffix]
            request.fulfill(body=file.read_text(encoding="utf-8").replace("__TOKEN__", "test").replace("__LANGUAGE__", ""), content_type=mime + "; charset=utf-8")

        try:
            page.route("http://mk8.test/**", route)
            page.goto("http://mk8.test/")
            page.get_by_role("button", name="Get started").click()
            page.locator("#data").fill("G:\\Jeux\\MK8-online")
            expect(page.locator("#space")).to_have_text(
                "The drive of the data folder uses exFAT, which does not support hard links. Game preparation needs an NTFS drive: choose another folder or convert the drive to NTFS.")
            expect(page.locator("#space")).to_have_class(re.compile(r"\bbad\b"))
            page.get_by_label("Language", exact=True).select_option("es")
            expect(page.locator("#space")).to_contain_text("unidad exFAT, que no admite enlaces físicos")
            expect(page.locator("#install")).to_be_disabled()
            expect(page.locator("#retry")).to_be_disabled()
            page.locator("#data").fill(r"E:\Games")
            expect(page.locator("#space-retry")).to_be_visible()
            expect(page.locator("#install")).to_be_disabled()
            page.locator("#data").fill(r"C:\Games")
            expect(page.locator("#install")).to_be_enabled()
            expect(page.locator("#space-retry")).to_be_hidden()
            page.locator("#data").fill("invalid")
            expect(page.locator("#install")).to_be_disabled()
        finally:
            page.close()

    def test_installer_switches_language_and_keeps_paths(self):
        page = self.browser.new_page(locale="pt-BR", viewport={"width": 880, "height": 620})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        requests = []

        def route(request):
            path = request.request.url.split("mk8.test", 1)[1]
            if path.startswith("/api/"):
                body = request.request.post_data_json if request.request.method == "POST" else {}
                requests.append((path, body))
                if path == "/api/state":
                    data = {"version": "0.1.5", "app": "C:\\Apps\\MK8-online", "data": "D:\\Games\\MK8-online", "desktop": True, "update": False, "needed_gib": 30}
                elif path == "/api/space":
                    data = {"free_gib": 21.5, "hard_disk": True}
                elif path == "/api/install":
                    request.fulfill(json={"ok": False, "error": "A instalação já está em andamento."}, status=400)
                    return
                else:
                    data = {}
                request.fulfill(json={"ok": True, "data": data})
            else:
                file = WEB / ("setup.html" if path == "/" else path[1:])
                mime = {".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".css": "text/css",
                    ".svg": "image/svg+xml"}[file.suffix]
                request.fulfill(body=file.read_text(encoding="utf-8").replace("__TOKEN__", "test").replace("__LANGUAGE__", ""), content_type=mime + "; charset=utf-8")

        try:
            page.route("http://mk8.test/**", route)
            page.goto("http://mk8.test/")
            expect(page.get_by_role("heading", name="Bem-vindo ao MK8-online")).to_be_visible()
            page.get_by_label("Idioma", exact=True).select_option("es")
            expect(page.get_by_role("heading", name="Bienvenido a MK8-online")).to_be_visible()
            page.get_by_label("Idioma", exact=True).select_option("en")
            expect(page.get_by_role("heading", name="Welcome to MK8-online")).to_be_visible()
            page.get_by_role("button", name="Get started").click()
            page.locator("#data").fill("E:\\Instalar\\MK8-online")
            expect(page.locator("#space")).to_contain_text("Only 21.5 GB free")
            expect(page.locator("#space")).to_contain_text("hard drive")
            page.get_by_role("button", name="Install", exact=True).click()
            expect(page.locator("#paths-error")).to_have_text("Installation is already in progress.")
            self.assertEqual(next(body["language"] for path, body in requests if path == "/api/install"), "en")
            page.get_by_label("Language", exact=True).select_option("pt-BR")
            expect(page.locator("#space")).to_contain_text("Só 21,5 GB")
            expect(page.locator("#paths-error")).to_have_text("A instalação já está em andamento.")
            expect(page.locator("#data")).to_have_value("E:\\Instalar\\MK8-online")
            page.get_by_label("Idioma", exact=True).select_option("es")
            expect(page.locator("#space")).to_contain_text("Solo hay 21,5 GB libres")
            expect(page.locator("#space")).to_contain_text("disco duro")
            expect(page.locator("#paths-error")).to_have_text("La instalación ya está en curso.")
            page.get_by_label("Idioma", exact=True).select_option("en")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            screenshots = ROOT / "local/screenshots"
            screenshots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(screenshots / "installer-english.png"), full_page=True)
            self.assertEqual(errors, [])
        finally:
            page.close()


    def test_installer_finishes_once_and_can_retry_opening(self):
        for launch in (True, False):
            with self.subTest(launch=launch):
                page = self.browser.new_page(locale="en-US")
                page.clock.install()
                progress = []
                finishes = []

                def route(request):
                    path = request.request.url.removeprefix("http://mk8.test")
                    if path == "/api/progress":
                        progress.append(request)
                        return
                    if path == "/api/finish":
                        finishes.append(request.request.post_data_json["launch"])
                        if launch and len(finishes) == 1:
                            request.fulfill(status=400, json={"ok": False, "error": "Initialization failed"})
                            return
                    if path.startswith("/api/"):
                        request.fulfill(json={"ok": True, "data": {
                            "version": "0.3.0", "app": r"C:\Apps\MK8-online", "data": r"D:\Games\MK8-online",
                            "desktop": False, "update": False, "needed_gib": 30, "free_gib": 40,
                        }})
                        return
                    file = WEB / ("setup.html" if path == "/" else path[1:])
                    request.fulfill(path=file)

                try:
                    page.route("http://mk8.test/**", route)
                    page.goto("http://mk8.test/")
                    page.locator("#go-paths").click()
                    expect(page.locator("#data")).to_have_value(r"D:\Games\MK8-online")
                    page.locator("#launch").set_checked(launch)
                    page.locator("#install").click()
                    expect(page.locator("#progress")).to_be_visible()
                    with page.expect_request("**/api/progress"):
                        page.clock.run_for(250)
                    page.clock.run_for(1000)
                    self.assertEqual(len(progress), 1)
                    progress[0].fulfill(json={"ok": True, "data": {"percent": 100, "state": "done"}})
                    expect(page.locator("#done")).to_be_visible()
                    if launch:
                        expect(page.get_by_role("alert")).to_have_text("Initialization failed")
                        self.assertEqual(finishes, [True])
                        with page.expect_response("**/api/finish"):
                            page.locator("#open").click()
                        self.assertEqual(finishes, [True, True])
                    else:
                        page.clock.run_for(1000)
                        self.assertEqual(finishes, [])
                        with page.expect_response("**/api/finish"):
                            page.locator("#close").click()
                        self.assertEqual(finishes, [False])
                finally:
                    page.close()


if __name__ == "__main__":
    unittest.main()
