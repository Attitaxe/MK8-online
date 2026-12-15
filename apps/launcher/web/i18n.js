"use strict";
// Portuguese source messages stay separate from protocol values and user data.
// Each other language has a catalog (/<language>.json) keyed by the Portuguese source.
window.i18n = (() => {
  const languages = ["es", "en", "pt-BR"];
  const saved = document.querySelector('meta[name="mk8-language"]').content;
  // Without a saved choice: the browser language for Portuguese and Spanish, English otherwise.
  const browser = navigator.language.toLowerCase();
  let language = saved ? (languages.includes(saved) ? saved : "en") : browser.startsWith("pt") ? "pt-BR" : browser.startsWith("es") ? "es" : "en";
  let catalog = {};
  let patterns = [];
  let exact = new Map();
  const catalogs = new Map();
  function catalogError() {
    return language === "pt-BR" ? "Não foi possível carregar o idioma." : language === "es" ? "No se pudo cargar el idioma seleccionado." : "Could not load the selected language.";
  }
  function fetchCatalog(code) {
    if (!catalogs.has(code)) {
      const pending = fetch(`/${code}.json`).then((response) => {
        if (!response.ok) throw Error(catalogError());
        return response.json();
      }).catch(() => { catalogs.delete(code); throw Error(catalogError()); });
      catalogs.set(code, pending);
    }
    return catalogs.get(code);
  }
  async function load(next) {
    const [en, es] = await Promise.all([fetchCatalog("en"), fetchCatalog("es").catch((error) => {
      if (next === "es") throw error;
      return {};
    })]);
    const exact = new Map(), patterns = [];
    for (const [source, english] of Object.entries(en)) {
      for (const template of new Set([source, english, es[source] || english])) {
        const fields = [...template.matchAll(/\{(\d+)\}/g)].map((match) => Number(match[1]));
        if (fields.length) {
          const parts = template.split(/\{\d+\}/);
          patterns.push({ source, fields, pattern: new RegExp("^" + parts.map(escape).join("(.*?)") + "$", "s") });
        } else if (!exact.has(template)) exact.set(template, source);
      }
    }
    for (const source of Object.keys(en)) if (!/\{\d+\}/.test(source)) exact.set(source, source);
    patterns.sort((a, b) => b.source.length - a.source.length);
    return { catalog: next === "pt-BR" ? {} : next === "es" ? { ...en, ...es } : en, patterns, exact };
  }
  function use(next, loaded) {
    language = next;
    catalog = loaded.catalog;
    patterns = loaded.patterns;
    exact = loaded.exact;
  }
  const dynamic = new WeakMap();
  const logs = new WeakMap();
  const staticText = new WeakMap();
  const registeredAttributes = new WeakMap();
  const picker = document.getElementById("language");
  const escape = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function nested(source, index) {
    if (source.startsWith("== Etapa ") || source.startsWith("Etapa ")) return index === 2 || index === 4;
    return index === 0 && (["Preparação interrompida:", "Preparação completa:", "Importação anterior incompleta (",
      "A importação anterior está incompleta (", "Falha de integridade no pacote ", "{0} O Booster Course Pass",
      "{0} Execute uma preparação completa", "Falha na importação ("].some((prefix) => source.startsWith(prefix))
      || ["ValueError: {0}", "RuntimeError: {0}", "Erro: {0}", "erro: {0}"].includes(source));
  }
  function t(value, translateFields = false, depth = 0) {
    if (value == null) return "";
    const original = String(value), key = original.trim();
    if (!key || depth > 6) return original;
    let source = exact.get(key), fields;
    if (source === undefined) {
      for (const rule of patterns) {
        const match = rule.pattern.exec(key);
        if (match) {
          source = rule.source;
          fields = Object.fromEntries(rule.fields.map((index, order) => [index, match[order + 1]]));
          break;
        }
      }
    }
    if (source === undefined) return original;
    const target = language === "pt-BR" ? source : catalog[source] ?? source;
    const translated = fields ? target.replace(/\{(\d+)\}/g, (_, n) =>
      nested(source, Number(n)) ? t(fields[n], translateFields, depth + 1) : fields[n]) : target;
    const start = original.indexOf(key);
    return original.slice(0, start) + translated + original.slice(start + key.length);
  }
  function text(element, value, { translateFields = false } = {}) {
    logs.delete(element);
    dynamic.set(element, { parts: [String(value ?? "")], translateFields });
    const translated = t(value, translateFields);
    if (element.textContent !== translated) element.textContent = translated;
  }
  function log(element, value) {
    const source = String(value ?? "");
    if (logs.get(element) === source) return;
    const lines = source.split(/(?<=\n)/);
    dynamic.set(element, { parts: lines, translateFields: true });
    logs.set(element, source);
    const translated = lines.map((line) => t(line, true)).join("");
    if (element.textContent !== translated) element.textContent = translated;
  }
  // Register trusted interface templates when modules create them after page load.
  function register(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (staticText.has(node) || !node.nodeValue.trim() || node.parentElement.closest('script, style, textarea, [data-user-content]') || dynamic.has(node.parentElement)) continue;
      if (node.parentElement.tagName === 'OPTION' && !node.parentElement.hasAttribute('value')) node.parentElement.value = node.parentElement.textContent;
      staticText.set(node, node.nodeValue);
      node.nodeValue = t(node.nodeValue);
    }
    for (const element of [root, ...root.querySelectorAll('[aria-label], [placeholder], [title]')]) {
      if (!element.getAttribute) continue;
      const names = registeredAttributes.get(element) || new Map();
      for (const name of ['aria-label', 'placeholder', 'title']) {
        if (!element.hasAttribute(name) || names.has(name)) continue;
        const source = element.getAttribute(name);
        names.set(name, source);
        element.setAttribute(name, t(source));
      }
      registeredAttributes.set(element, names);
    }
  }
  function html(element, markup) {
    // Callers supply only interface templates, never logs or user-entered markup.
    element.innerHTML = markup;
    register(element);
  }
  function append(element, value) {
    const current = dynamic.get(element);
    const parts = [...(current?.parts ?? [element.textContent]), String(value)];
    const translateFields = current?.translateFields ?? false;
    logs.delete(element);
    dynamic.set(element, { parts, translateFields });
    element.textContent = parts.map((part) => t(part, translateFields)).join("");
  }
  function render() {
    document.documentElement.lang = language;
    if (picker) picker.value = language;
    const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (staticText.has(node)) node.nodeValue = t(staticText.get(node));
    }
    for (const element of document.querySelectorAll('[aria-label], [placeholder], [title]'))
      for (const [name, source] of registeredAttributes.get(element) || []) element.setAttribute(name, t(source));
    for (const element of document.querySelectorAll("*")) {
      if (!dynamic.has(element)) continue;
      const { parts, translateFields } = dynamic.get(element);
      const translated = parts.map((part) => t(part, translateFields)).join("");
      if (element.textContent !== translated) element.textContent = translated;
    }
  }
  if (picker) picker.disabled = true;
  const ready = load(language).catch(() => {
    const warning = document.createElement("p");
    warning.setAttribute("role", "alert");
    warning.textContent = language === "pt-BR"
      ? "Não foi possível carregar o idioma. Selecione o idioma novamente para tentar de novo."
      : language === "es"
      ? "No se pudo cargar el idioma. Se usará portugués. Vuelve a elegir el idioma para reintentar."
      : "Language files unavailable. Showing Portuguese. Select your language again to retry.";
    (document.querySelector("main") || document.body).prepend(warning);
    window.addEventListener("languagechange", () => warning.remove(), { once: true });
    language = "pt-BR";
    return { catalog: {}, patterns: [], exact: new Map() };
  }).then((loaded) => {
    use(language, loaded);
    register(document.documentElement);
    render();
    if (picker) picker.disabled = false;
  }).catch((error) => {
    document.documentElement.lang = language;
    document.body.textContent = catalogError();
    throw error;
  });
  picker?.addEventListener("change", async () => {
    const next = picker.value;
    picker.disabled = true;
    try {
      const loaded = await load(next);
      const response = await fetch("/api/language", {
        method: "POST",
        headers: { "X-MK8-Token": document.querySelector('meta[name="mk8-token"]').content, "Content-Type": "application/json" },
        body: JSON.stringify({ language: next }),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw Error(result.error || "Falha ao salvar o idioma.");
      use(next, loaded);
      render();
      window.dispatchEvent(new Event("languagechange"));
    } catch (error) {
      picker.value = language;
      window.alert(t("Falha ao salvar o idioma.") + " " + error.message);
    } finally {
      picker.disabled = false;
    }
  });
  return { get language() { return language; }, t, text, log, append, html, register, ready };
})();
