"use strict";

(() => {
  const dialog = $("gamebanana");
  const grid = $("gb-grid");
  const categories = $("gb-categories");
  const narrow = $("gb-narrow");
  const term = $("gb-term");
  const track = $("gb-track");
  const files = $("gb-files");
  const t = i18n.t;
  const request = (action, params = {}) => api("gamebanana", { action, ...params });
  const cache = new Map();
  let kind = "Mod", path = [], page = 1, search = "", listing = 0, categoryView = 0;
  let selected, activeButton, downloading = false;

  function element(tag, className, text) {
    const el = document.createElement(tag);
    el.className = className;
    if (text != null) el.textContent = text;
    return el;
  }

  function error(message = "") {
    $("gb-error").hidden = !message;
    i18n.text($("gb-error"), message);
  }

  function retry(parent, err, reload) {
    const btn = element("button", "ghost", t("Tentar novamente"));
    btn.onclick = reload;
    parent.replaceChildren(element("p", "hint error", t(err.message)), btn);
  }

  function size(bytes) {
    const unit = bytes >= 1048576 ? "MiB" : "KiB";
    return (bytes / (unit === "MiB" ? 1048576 : 1024)).toLocaleString(i18n.language,
      { maximumFractionDigits: 1 }) + " " + unit;
  }

  function picture(item) {
    const frame = element("span", "gb-picture");
    const fallback = element("span", "gb-placeholder", kind === "Sound" ? "♫" : "MK8");
    fallback.setAttribute("aria-hidden", "true");
    frame.append(fallback);
    if (item.image) {
      const image = new Image();
      image.alt = "";
      image.loading = "lazy";
      image.crossOrigin = "anonymous";
      image.referrerPolicy = "no-referrer";
      image.onerror = () => image.remove();
      image.src = item.image;
      frame.append(image);
    }
    return frame;
  }

  function card(item) {
    const button = element("button", "gb-tile");
    const meta = element("span", "gb-meta");
    meta.append(element("span", "", item.category), element("span", "gb-likes", "♥ " + (item.likes || 0)));
    button.append(picture(item), meta, element("strong", "", item.name), element("span", "gb-by", item.author));
    button.title = item.name;
    button.onclick = () => showFiles(item, button);
    return button;
  }

  async function browse(next = 1) {
    const seq = ++listing;
    const query = term.value.trim();
    page = query === search ? next : 1;
    search = query;
    const paging = document.activeElement === $("gb-prev") || document.activeElement === $("gb-next");
    error();
    grid.replaceChildren();
    grid.setAttribute("aria-busy", "true");
    $("gb-count").textContent = t("Carregando…");
    $("gb-page").textContent = "";
    $("gb-prev").disabled = $("gb-next").disabled = true;
    try {
      const data = await request("browse", { kind, category: path.at(-1)?.id, page, search, sort: $("gb-sort").value });
      if (seq !== listing) return;
      grid.replaceChildren(...data.items.map(card));
      if (!data.items.length) {
        const empty = data.count ? "Nenhum resultado visível nesta página." : "Nenhum resultado. Tente outro título ou categoria.";
        grid.append(element("p", "hint", t(empty)));
      }
      grid.scrollTop = 0;
      $("gb-count").textContent = t("Resultados · {0}").replace("{0}", data.count.toLocaleString(i18n.language));
      $("gb-page").textContent = page + " / " + Math.max(1, data.pages);
      $("gb-prev").disabled = page <= 1;
      $("gb-next").disabled = page >= data.pages;
    } catch (err) {
      if (seq !== listing) return;
      $("gb-count").textContent = "";
      retry(grid, err, () => browse(page));
    } finally {
      if (seq === listing) {
        grid.removeAttribute("aria-busy");
        if (paging && dialog.open && document.activeElement === document.body)
          (grid.querySelector("button") || term).focus();
      }
    }
  }

  function categoryButton(category, route, current, up = false) {
    const button = element("button", "gb-category");
    if (up) button.append(element("span", "gb-direction", "‹"));
    button.append(element("span", "", category.name));
    if (!up && !current && category.children) button.append(element("span", "gb-direction", "›"));
    if (current) button.setAttribute("aria-current", "true");
    button.onclick = () => {
      path = route;
      loadCategories(true);
      browse();
    };
    return button;
  }

  // shortcut: match track names in titles until GameBanana supplies per-track categories.
  function trackFilter() {
    const root = path[0]?.name;
    const show = kind === "Sound" ? !root || root === "Soundtrack" : root === "Courses";
    $("gb-track-filter").hidden = !show;
    if (!show && track.value) track.value = term.value = "";
  }

  async function loadCategories(focus = false) {
    trackFilter();
    const seq = ++categoryView;
    const parents = path.at(-1)?.children ? path : path.slice(0, -1);
    const parent = parents.at(-1)?.id;
    const key = kind + (parent || "");
    const top = { name: t(kind === "Mod" ? "Todos os mods" : "Todos os sons") };
    const list = element("div", "gb-choices");
    const scroll = categories.dataset.level === key ? categories.lastElementChild.scrollTop : 0;
    const ancestors = [top, ...parents].map((item, i) =>
      categoryButton({ name: item.name }, parents.slice(0, i), i === path.length, i < parents.length));
    categories.replaceChildren(...ancestors, list);
    narrow.disabled = true;
    categories.dataset.level = key;
    try {
      if (!cache.has(key)) cache.set(key, await request("categories", { kind, parent }));
      if (seq !== categoryView) return;
      for (const item of cache.get(key))
        list.append(categoryButton(item, [...parents, item], item.id === path.at(-1)?.id));
      const choices = [...categories.querySelectorAll("button")];
      narrow.replaceChildren(...choices.map((btn, i) =>
        new Option(btn.textContent, i, false, btn.hasAttribute("aria-current"))));
      narrow.onchange = () => choices[narrow.selectedIndex].click();
      narrow.disabled = false;
      list.scrollTop = scroll;
      if (focus) (narrow.offsetWidth ? narrow : categories.querySelector("[aria-current]"))?.focus({ preventScroll: true });
    } catch (err) {
      if (seq === categoryView) {
        narrow.replaceChildren();
        retry(list, err, loadCategories);
      }
    }
  }

  $("gb-kinds").onclick = event => {
    const next = event.target.dataset.kind;
    if (!next || next === kind) return;
    kind = next;
    grid.classList.toggle("gb-sounds", kind === "Sound");
    path = [];
    for (const btn of $("gb-kinds").children) btn.setAttribute("aria-pressed", btn.dataset.kind === kind);
    loadCategories();
    browse();
  };
  $("gb-search").onsubmit = event => {
    event.preventDefault();
    browse();
  };
  term.oninput = () => {
    track.value = "";
    if (!term.value && search) browse();
  };
  track.onchange = () => {
    term.value = track.value;
    browse();
  };
  $("gb-sort").onchange = () => browse();
  $("gb-prev").onclick = () => browse(page - 1);
  $("gb-next").onclick = () => browse(page + 1);

  function fileRow(file) {
    const row = element("div", "gb-file");
    const info = element("div", "");
    info.id = "gb-file-" + file.id;
    info.append(element("strong", "", file.name), element("span", "hint",
      [file.size && size(file.size), file.description].filter(Boolean).join(" · ")));
    row.append(info);
    if (file.blocked) {
      const reasons = { format: "Somente ZIP, RAR ou 7Z.", scan: "Verificação de segurança indisponível ou reprovada.",
        invalid: "Metadados incompletos ou arquivo maior que 4 GiB." };
      info.append(element("span", "hint error", t(reasons[file.blocked])));
    } else {
      const btn = element("button", "primary", t("Baixar"));
      btn.setAttribute("aria-describedby", info.id);
      btn.onclick = () => download(file);
      row.append(btn);
    }
    return row;
  }

  async function showFiles(item, button) {
    selected = item;
    activeButton = button;
    error();
    $("gb-browser").hidden = true;
    $("gb-detail").hidden = false;
    $("gb-back").focus();
    $("gb-install").hidden = $("gb-path").hidden = true;
    $("gb-state").textContent = "";
    const preview = $("gb-selected");
    preview.replaceChildren(element("h3", "", item.name),
      element("p", "hint", [item.author, item.category].filter(Boolean).join(" · ")));
    if (item.image) preview.prepend(picture(item));
    files.replaceChildren(element("p", "hint", t("Carregando…")));
    try {
      const data = await request("files", { kind, id: item.id });
      if (selected !== item) return;
      if (data.description) preview.append(element("p", "", data.description));
      files.replaceChildren(...data.files.map(fileRow));
      if (!data.files.length) files.append(element("p", "hint", t("Sem arquivos disponíveis. Confira a página do autor.")));
    } catch (err) {
      if (selected === item) retry(files, err, () => showFiles(item, button));
    }
  }

  async function download(file) {
    downloading = file;
    error();
    $("gb-path").hidden = $("gb-install").hidden = true;
    $("gb-back").disabled = true;
    for (const btn of files.querySelectorAll("button")) btn.disabled = true;
    const bar = $("gb-bar");
    bar.max = file.size;
    bar.value = 0;
    $("gb-progress").hidden = false;
    $("gb-cancel").disabled = false;
    $("gb-cancel").focus();
    $("gb-state").textContent = t("Baixando…") + " " + file.name;
    const timer = setInterval(async () => {
      const bytes = await request("progress").catch(() => null);
      if (bytes == null || downloading !== file) return;
      bar.value = bytes;
      $("gb-state").textContent = t("Baixando…") + " " + size(bytes) + " / " + size(file.size);
    }, 500);
    try {
      const { path } = await request("download", { kind, id: selected.id, file: file.id });
      $("gb-state").textContent = t("Download verificado e salvo.");
      $("gb-path").textContent = path;
      $("gb-path").hidden = false;
      $("gb-install").hidden = false;
      if (dialog.open) $("gb-path").scrollIntoView({ block: "nearest" });
      if (!dialog.open) notice("Download verificado e salvo.");
    } catch (err) {
      $("gb-state").textContent = "";
      error(err.message);
      if (!dialog.open) notice(err.message, true);
    } finally {
      clearInterval(timer);
      downloading = false;
      $("gb-progress").hidden = true;
      $("gb-back").disabled = false;
      for (const btn of files.querySelectorAll("button")) btn.disabled = false;
      if (dialog.open) ($("gb-install").hidden || modsList.disabled ? $("gb-back") : $("gb-install")).focus();
    }
  }

  $("gb-cancel").onclick = async () => {
    $("gb-cancel").disabled = true;
    try { await request("cancel"); }
    catch (err) { error(err.message); }
  };
  $("gb-install").onclick = () => {
    if (modsList.disabled) return error("Aguarde o fim da operação para instalar mods.");
    dialog.close();
    openModEditor();
    $("mod-zip").value = $("gb-path").textContent;
    $("mod-name").value = selected.name.replace(/[\\/:*?"<>|=#\x00-\x1f]/g, " ").trim().replace(/^\.+|\.+$/g, "").slice(0, 60);
    $("mod-zip").dispatchEvent(new Event("input"));
  };
  $("gb-source").onclick = () => request("source", { kind, id: selected.id }).catch(err => error(err.message));
  $("gb-folder").onclick = () => api("open", { what: "gamebanana" }).catch(err => error(err.message));
  $("gb-back").onclick = () => {
    selected = null;
    error();
    $("gb-detail").hidden = true;
    $("gb-browser").hidden = false;
    activeButton.focus({ preventScroll: true });
  };
  $("gb-close").onclick = () => dialog.close();
  dialog.onclose = () => {
    if (selected && !downloading) {
      selected = null;
      $("gb-detail").hidden = true;
      $("gb-browser").hidden = false;
    }
  };
  // Chromium can make repeated dialog cancel events non-cancelable.
  dialog.onkeydown = event => {
    if (event.key === "Escape" && selected && !downloading && !event.isComposing) {
      event.preventDefault();
      $("gb-back").click();
    }
  };
  $("browse-gamebanana").onclick = () => {
    $("gb-folder").hidden = $("open-mods").hidden;
    dialog.showModal();
    if (track.options.length === 1) {
      request("courses").then(names => {
        const courses = [...new Set(names)].sort();
        for (const name of courses) {
          const base = name.replace(/^(?:SNES|N64|GBA|GCN|DS|Wii|3DS|Tour) /, "");
          track.add(new Option(name, courses.includes(base) ? name : base));
        }
      }).catch(err => error(err.message));
    }
    if (selected) return (downloading ? $("gb-cancel") : $("gb-back")).focus();
    loadCategories();
    browse(page);
    term.focus();
  };
})();
