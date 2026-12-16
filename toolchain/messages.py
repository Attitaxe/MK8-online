"""Launcher catalogs for diagnostics emitted by project tools."""
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys
import threading

WEB = Path(__file__).resolve().parents[1] / "apps/launcher/web"
FIELD = re.compile(r"\{(\d+)\}")


def language(value):
    return value if value in ("en", "es", "pt-BR") else "en"


@lru_cache(maxsize=2)
def catalog(code):
    return json.loads((WEB / f"{code}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def rules():
    exact, templates = {}, []
    for source, target in catalog("en").items():
        for template in (source, target, catalog("es").get(source, target)):
            fields = [int(match[1]) for match in FIELD.finditer(template)]
            if fields:
                parts = FIELD.split(template)[::2]
                pattern = re.compile("^" + "(.*?)".join(map(re.escape, parts)) + "$", re.S)
                templates.append((len(FIELD.sub("", source)), parts[0], pattern, source, fields))
            else:
                exact.setdefault(template, source)
    exact.update((source, source) for source in catalog("en") if not FIELD.search(source))
    return exact, sorted(templates, key=lambda entry: entry[0], reverse=True)


def nested(source, index):
    if source.startswith(("== Etapa ", "Etapa ")):
        return index in (2, 4)
    return index == 0 and (source.startswith((
        "Preparação interrompida:", "Preparação completa:", "Importação anterior incompleta (",
        "A importação anterior está incompleta (", "Falha de integridade no pacote ",
        "{0} O Booster Course Pass", "{0} Execute uma preparação completa", "Falha na importação ("))
        or source in ("ValueError: {0}", "RuntimeError: {0}", "Erro: {0}", "erro: {0}"))


def translate(text, code, depth=0):
    code = language(code)
    value = str(text)
    if depth > 6 or not value.strip():
        return value
    if "\n" in value.strip():
        return "".join(translate(line, code, depth + 1) for line in value.splitlines(keepends=True))
    key = value.strip()
    english = catalog("en")
    exact, templates = rules()
    source, fields = exact.get(key), {}
    if source is None:
        for _, prefix, pattern, candidate, indices in templates:
            if not key.startswith(prefix):
                continue
            match = pattern.fullmatch(key)
            if match:
                fields = dict(zip(indices, match.groups()))
                source = candidate
                break
    if source is None:
        return value
    target = source if code == "pt-BR" else catalog(code).get(source, english.get(source, source))
    result = FIELD.sub(lambda match: translate(fields[int(match[1])], code, depth + 1)
                       if nested(source, int(match[1])) else fields[int(match[1])], target) if fields else target
    start = value.index(key)
    return value[:start] + result + value[start + len(key):]


class Output:
    def __init__(self, stream, code):
        self.stream, self.code = stream, code
        self.pending = ""
        self.lock = threading.RLock()

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def write(self, text):
        with self.lock:
            self.pending += text
            while "\n" in self.pending:
                line, self.pending = self.pending.split("\n", 1)
                self.stream.write(translate(line, self.code) + "\n")
        return len(text)

    def flush(self):
        with self.lock:
            if self.pending:
                self.stream.write(translate(self.pending, self.code))
                self.pending = ""
            self.stream.flush()


def configure():
    code = os.environ.get("MK8_TOOL_LANGUAGE", "en")
    for index, argument in enumerate(sys.argv[1:], 1):
        if argument == "--language":
            if index + 1 == len(sys.argv):
                raise SystemExit("--language requires a value")
            code = sys.argv[index + 1]
            del sys.argv[index:index + 2]
            break
        if argument.startswith("--language="):
            code = argument.split("=", 1)[1]
            del sys.argv[index]
            break
    code = language(code)
    os.environ["MK8_TOOL_LANGUAGE"] = code
    catalog("en")
    catalog("es")
    sys.stdout = Output(sys.stdout, code)
    sys.stderr = Output(sys.stderr, code)
    return code
