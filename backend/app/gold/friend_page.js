"use strict";
(() => {
  const data = JSON.parse(document.getElementById("gold-data").textContent);
  const STORE_KEY = "gold-friend:" + data.export_id;
  // From the rules, so an export can offer fewer roles: key -> role, such as "1" -> "decorative".
  const KEYS = Object.fromEntries(data.rules.map((rule) => [rule.key.toLowerCase(), rule.name.toLowerCase()]));
  const ROLE_KEYS = data.rules.map((rule) => rule.key).filter((key) => key !== "S");
  const CONTEXT_NAMES = [
    ["page_title", "Page title"],
    ["nearest_heading", "Nearest heading"],
    ["figcaption", "Caption"],
    ["surrounding_text", "Surrounding text"],
    ["parent_text", "Text of the surrounding link or button"],
    ["file_name", "File name"],
    ["source_url", "Image URL"],
  ];
  const app = document.getElementById("app");
  const status = document.getElementById("status");

  let storageWorks = true;
  let state = load();

  function load() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY));
      if (saved && typeof saved.labeller === "string" && Array.isArray(saved.labels)) return saved;
    } catch (error) {
      storageWorks = false;
    }
    return { labeller: "", labels: [], downloaded: 0 };
  }

  function save() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(state));
    } catch (error) {
      storageWorks = false;
    }
  }

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (name === "onclick") node.addEventListener("click", value);
      else if (name === "onsubmit") node.addEventListener("submit", value);
      else node.setAttribute(name, value === true ? "" : String(value));
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function current() {
    return data.items[state.labels.length] || null;
  }

  function give(label) {
    const item = current();
    if (!item || !state.labeller) return;
    state.labels.push({ image_id: item.id, label, at: new Date().toISOString() });
    save();
    announce(`Labelled ${label}.`);
    render();
  }

  function undo() {
    if (!state.labeller || state.labels.length === 0) return;
    const taken = state.labels.pop();
    save();
    announce(`Took back ${taken.label}.`);
    render();
  }

  function announce(text) {
    status.textContent = "";
    status.textContent = text;
  }

  function download() {
    const payload = {
      format: "gold-friend-labels",
      version: 1,
      export_id: data.export_id,
      labeller: state.labeller,
      saved_at: new Date().toISOString(),
      labels: state.labels,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const link = el("a", { href: URL.createObjectURL(blob), download: "labels.json" });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    state.downloaded = state.labels.length;
    save();
    render();
  }

  function renderRules() {
    const list = document.getElementById("rules");
    if (data.note) list.before(el("p", { class: "muted" }, data.note));
    for (const rule of data.rules) {
      list.append(el("li", {}, el("b", {}, el("kbd", {}, rule.key), rule.name), rule.text));
    }
  }

  function renderStart() {
    const input = el("input", { type: "text", id: "labeller", maxlength: 40, autocomplete: "name" });
    input.value = state.labeller;
    const form = el(
      "form",
      {
        class: "card",
        onsubmit: (event) => {
          event.preventDefault();
          const name = input.value.trim();
          if (!name) return;
          state.labeller = name;
          save();
          render();
        },
      },
      el("p", {}, `${data.items.length} images. Press a key for each one; you can stop and come back later in this browser.`),
      el("label", { for: "labeller" }, "Your name "),
      input,
      " ",
      el("button", { type: "submit", class: "primary" }, "Start"),
    );
    app.replaceChildren(form);
    input.focus();
  }

  function button(key, text, action, disabled) {
    return el("button", { type: "button", onclick: action, disabled }, el("kbd", {}, key), text);
  }

  function picture(src, alt, caption, className) {
    return el("figure", {}, el("img", { src, alt, class: className }), el("figcaption", {}, caption));
  }

  function linkFacts(links) {
    if (!links) return "";
    const yesNo = (value) => (value ? "yes" : "no");
    const rows = [el("li", {}, "In a link or button: " + yesNo(links.in_link))];
    if (links.in_link) {
      rows.push(
        el("li", {}, "Link has its own text or name: " + yesNo(links.link_has_own_text)),
        el("li", {}, "Link only leads to the image itself, its file page or a gallery: " + yesNo(links.link_to_self)),
      );
    }
    return el("ul", { "aria-label": "Link facts", class: "facts" }, rows);
  }

  function renderItem(item) {
    let siteAlt;
    if (item.alt_kind === "missing") siteAlt = el("i", {}, "none (no alt attribute)");
    else if (item.alt_kind === "empty") siteAlt = el("i", {}, 'empty (alt="")');
    else siteAlt = el("q", {}, item.alt);

    const safeUrl = /^https?:\/\//i.test(item.page_url);
    const rows = [
      el("dt", {}, "Site's alt (reference only)"), el("dd", {}, siteAlt),
      el("dt", {}, "Link facts"), el("dd", {}, linkFacts(item.links)),
      el("dt", {}, "Page"),
      el("dd", {}, safeUrl
        ? el("a", { href: item.page_url, target: "_blank", rel: "noreferrer noopener" }, item.page_url)
        : item.page_url),
    ];
    for (const [key, name] of CONTEXT_NAMES) {
      if (item.context[key]) rows.push(el("dt", {}, name), el("dd", {}, item.context[key]));
    }
    const html = item.context.outer_html +
      (item.context.parent_interactive ? `\n\nInside:\n${item.context.parent_interactive}` : "");

    return el(
      "article",
      { class: "card", "aria-label": `Image ${state.labels.length + 1}` },
      el("div", { class: "pictures" },
        item.screenshot && picture(item.screenshot, "The image as shown on the page",
          `On the page (${item.width}×${item.height}px)`),
        picture(item.image, "The image file", "Image file", "file"),
      ),
      el("dl", {}, rows),
      el("details", {}, el("summary", {}, "HTML"), el("pre", {}, html)),
    );
  }

  function render() {
    if (!state.labeller) return renderStart();
    const item = current();
    const done = state.labels.length;
    const total = data.items.length;
    const unsaved = done !== state.downloaded;

    const header = el(
      "p",
      { class: "muted" },
      `${state.labeller} · ${done} of ${total} done · `,
      el("button", {
        type: "button",
        disabled: done > 0,
        title: done > 0 ? "Undo all labels first to change the name" : null,
        onclick: () => { state.labeller = ""; save(); render(); },
      }, "Change name"),
    );
    const labels = el(
      "div",
      { class: "bar", role: "group", "aria-label": "Labels" },
      ROLE_KEYS.map((key) => button(key, KEYS[key.toLowerCase()], () => give(KEYS[key.toLowerCase()]), !item)),
      button("S", "skip", () => give("skip"), !item),
      button("Z", "undo", undo, done === 0),
    );
    const save_ = el(
      "div",
      { class: "bar" },
      el("button", { type: "button", class: "primary", onclick: download, disabled: done === 0 }, "Download labels"),
      el("span", { class: "muted" }, unsaved ? "Labels not downloaded yet." : "All labels downloaded."),
    );
    const parts = [header];
    if (!storageWorks) {
      parts.push(el("p", { class: "notice" },
        "This browser is not keeping your progress. Download your labels before you close the page."));
    }
    parts.push(labels, save_);
    if (item) parts.push(renderItem(item));
    else parts.push(el("p", { class: "card" },
      "All images are labelled. Thank you! Press Download labels and send the labels.json file back."));
    app.replaceChildren(...parts);
  }

  window.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target.closest && event.target.closest("input, textarea, select")) return;
    if (!state.labeller) return;
    const key = event.key.toLowerCase();
    if (key === "z") undo();
    else if (KEYS[key]) give(KEYS[key]);
    else return;
    event.preventDefault();
  });

  window.addEventListener("beforeunload", (event) => {
    if (state.labels.length !== state.downloaded && !storageWorks) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  renderRules();
  render();
})();
