"""Tool diagnostics follow the operation locale without translating user data."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
import messages


# The launcher starts every tool with these (crates/build-manager, apps/launcher/src/setup.rs): the output is
# UTF-8 whatever the console code page or the caller's environment.
UTF8 = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


class ToolLanguageTests(unittest.TestCase):
    def test_supported_languages_and_fallback(self):
        raw = "Conteúdo do jogo base não corresponde às variantes verificadas do perfil. Selecione um pacote compatível ou uma pasta já extraída."
        expected = {"en": "The base game content", "es": "El contenido del juego base", "pt-BR": "Conteúdo do jogo base"}
        for code in ("en", "es", "pt-BR", "fr", "", "es-MX"):
            with self.subTest(code=code):
                result = messages.translate(raw, code)
                self.assertTrue(result.startswith(expected.get(code, expected["en"])))
                self.assertEqual(messages.translate(result, "pt-BR"), raw)

    def test_reordered_fields_and_nested_diagnostics_preserve_paths(self):
        path = r"C:\Instalar\{1}.nca"
        raw = ("== Etapa 1/1: Importação do Booster Course Pass ==\n"
               f"ValueError: DLC: arquivo não corresponde ao perfil: {path}\n"
               "Falha de integridade no pacote do jogo base. O conteúdo reconvertido não corresponde ao MK8 4.0.1 "
               f"({path} difere do 4.0.1). Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo.\n")
        for code in ("en", "es", "pt-BR"):
            translated = messages.translate(raw, code)
            self.assertIn(path, translated)
            self.assertEqual(messages.translate(translated, "pt-BR"), raw)
            if code == "en":
                self.assertIn(f"({path} differs from 4.0.1)", translated)
                self.assertIn("Step 1/1: Booster Course Pass import", translated)
        raw = "DLC: falta o arquivo Instalar (ou a variante .ncz) no NSP/NSZ do Booster Course Pass 0100152000023001 v65536."
        self.assertEqual(messages.translate(messages.translate(raw, "en"), "pt-BR"), raw)
        self.assertIn("Instalar", messages.translate(raw, "es"))

    def test_stream_fragments_flush_and_protocol_values(self):
        stream = io.StringIO()
        output = messages.Output(stream, "en")
        for fragment in ("ValueError: ", "Pacote ", "truncado.", "\n"):
            output.write(fragment)
        output.write("Importação 4.0.1 verificada.")
        output.flush()
        self.assertEqual(stream.getvalue(), "ValueError: Truncated package.\n4.0.1 import verified.")
        for value in ('{"state":"failed","path":"Instalar"}\n', '+ cc -o "C:/Instalar/file.o"\n', 'third-party diagnostic\n'):
            self.assertEqual(messages.translate(value, "es"), value)

    def test_subprocess_stdout_stderr_and_cli_override(self):
        script = "from messages import configure; import sys; configure(); print('Pacote truncado.'); print('Importação 4.0.1 verificada.', file=sys.stderr)"
        for code, expected in (("en", "Truncated package."), ("es", "Paquete truncado."), ("pt-BR", "Pacote truncado."), ("fr", "Truncated package.")):
            for argument in ([], ["--language", code], [f"--language={code}"]):
                env = {**os.environ, **UTF8, "MK8_TOOL_LANGUAGE": "es" if argument else code}
                result = subprocess.run([sys.executable, "-u", "-c", script, *argument], cwd=ROOT / "toolchain",
                                        env=env, capture_output=True, encoding="utf-8", check=True)
                self.assertEqual(result.stdout.strip(), expected)
                self.assertEqual(result.stderr.strip(), messages.translate("Importação 4.0.1 verificada.", code))

    @unittest.skipUnless(sys.platform == "win32", "Windows DLL setup")
    def test_dll_checker_uses_operation_language(self):
        import zstandard
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "deps").mkdir()
            # Empty tar archive keeps the checker offline.
            (folder / "deps/ucrt64.files").write_bytes(zstandard.compress(bytes(1024)))
            for code in ("en", "es", "pt-BR"):
                result = subprocess.run([sys.executable, str(ROOT / "scripts/runtime-dlls.py"), temporary],
                                        env={**os.environ, "MK8_NATIVE_TOOLS": temporary, "MK8_TOOL_LANGUAGE": code},
                                        capture_output=True, text=True, check=True)
                self.assertEqual(result.stdout.strip(), messages.translate("Dependências verificadas: 0 executáveis/DLLs.", code))

    def test_build_check_localizes_errors_but_preserves_json_protocol(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            config = folder / "config.json"
            config.write_text("{}", encoding="utf-8")
            for code in ("en", "es", "pt-BR", "unsupported"):
                result = subprocess.run([sys.executable, str(ROOT / "toolchain/build.py"),
                                         "--config", str(config), "--local", str(folder / "state"),
                                         "--check", "--language", code],
                                        env={**os.environ, **UTF8}, capture_output=True, encoding="utf-8", timeout=20)
                self.assertEqual(result.returncode, 1, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(set(payload), {"ok", "errors"})
                self.assertFalse(payload["ok"])
                self.assertIn(messages.translate("ExeFS do MK8 ausente: main", code), payload["errors"])
                self.assertFalse((folder / "state").exists())

    def test_real_mii_cli_reports_validation_in_operation_language(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            afl = folder / "private.dat"
            afl.write_bytes(b"not a verified resource")
            for code in ("en", "es", "pt-BR", "fr"):
                result = subprocess.run([sys.executable, str(ROOT / "toolchain/mii_resource_nx.py"),
                                         "--language", code, str(afl), str(folder / "output")],
                                        env={**os.environ, **UTF8, "MK8_TOOL_LANGUAGE": "es"}, capture_output=True,
                                        encoding="utf-8")
                self.assertNotEqual(result.returncode, 0)
                expected = messages.translate("Unsupported AFL resource; expected the verified AFLResHigh_2_3.dat", code)
                self.assertIn("ValueError: " + expected, result.stderr)
                self.assertFalse((folder / "output").exists())

    @unittest.skipUnless(os.environ.get("MK8_LAUNCHER_EXE"), "built launcher required")
    def test_supervisor_preserves_explicit_operation_language(self):
        def encoded(value):
            if os.name != "nt":
                return {"Unix": list(os.fsencode(value))}
            raw = str(value).encode("utf-16-le")
            return {"Windows": [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]}

        script = "from messages import configure; configure(); print('Pacote truncado.')"
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            task = {"root": str(folder / "root"), "local": str(folder / "data"),
                    "log": str(folder / "task.log"), "parent": os.getpid(),
                    "program": encoded(sys.executable), "args": [encoded("-c"), encoded(script)],
                    "cwd": str(ROOT / "toolchain")}
            for code in ("en", "es", "pt-BR", "unsupported"):
                (folder / "task.log").write_text("", encoding="utf-8")
                task["env"] = [[encoded("MK8_TOOL_LANGUAGE"), encoded(code)]]
                result = subprocess.run([os.environ["MK8_LAUNCHER_EXE"], "--task-supervisor"],
                                        input=json.dumps(task) + "\n", capture_output=True, text=True,
                                        env={**os.environ, "MK8_TOOL_LANGUAGE": "es"}, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), "READY")
                self.assertEqual((folder / "task.log").read_text(encoding="utf-8").strip(),
                                 messages.translate("Pacote truncado.", code))

    def test_child_tool_inherits_normalized_locale(self):
        child = "from messages import configure; configure(); print('Pacote truncado.')"
        parent = "from messages import configure; import subprocess,sys; configure(); subprocess.run([sys.executable,'-c',sys.argv[1]], check=True)"
        for code in ("pt-BR", "es", "unsupported"):
            result = subprocess.run([sys.executable, "-c", parent, child], cwd=ROOT / "toolchain",
                                    env={**os.environ, **UTF8, "MK8_TOOL_LANGUAGE": code}, capture_output=True,
                                    encoding="utf-8", check=True)
            self.assertEqual(result.stdout.strip(), messages.translate("Pacote truncado.", code))


if __name__ == "__main__":
    unittest.main()
