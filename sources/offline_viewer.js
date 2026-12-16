(() => {
  "use strict";

  const start = () => {
    const warningButton = document.getElementById("warnings-button");
    const warningDialog = document.getElementById("warnings-dialog");
    if (warningButton && warningDialog) {
      warningButton.addEventListener("click", () => warningDialog.showModal());
    }
    const viewer = document.getElementById("viewer");
    const error = document.getElementById("error");
    const archiveElement = document.getElementById("archive");
    if (!viewer || !error || !archiveElement) {
      if (error) error.textContent = "Offline viewer: missing viewer or archive.";
      return;
    }
    // Missing dependency lists must not consume the flex layout's entire height.
    error.style.maxHeight = "25vh";
    error.style.overflow = "auto";
    error.style.flexShrink = "0";

    const translations = [
      ["Help page could not be loaded: ", "Hilfeseite konnte nicht geladen werden: "],
      ["Asset could not be loaded: ", "Ressource konnte nicht geladen werden: "],
      ["Help link target missing: ", "Ziel des Hilfelinks fehlt: "],
      ["Help fragment missing: ", "Abschnitt der Hilfeseite fehlt: "],
      ["Parameter image could not be loaded: ", "Parameterbild konnte nicht geladen werden: "],
      ["Parameter details missing: ", "Parameterdetails fehlen: "],
      ["Parameter link not present in the list; using search: ", "Parameterlink nicht in der Liste; Suche wird verwendet: "],
      ["The corresponding page or entry is unavailable in the selected language.", "Die entsprechende Seite oder der Eintrag ist in der gewählten Sprache nicht verfügbar."],
      ["Original URL copied.", "Original-URL kopiert."],
      ["Original URL is unavailable for this page.", "Für diese Seite ist keine Original-URL verfügbar."],
      ["Could not copy the original URL: ", "Original-URL konnte nicht kopiert werden: "],
      ["Language preference could not be saved: ", "Sprachauswahl konnte nicht gespeichert werden: "],
      ["Language preference is unavailable: ", "Sprachauswahl ist nicht verfügbar: "],
      ["A filter value is unavailable in this language.", "Ein Filterwert ist in dieser Sprache nicht verfügbar."],
      ["Missing archive page: ", "Archivseite fehlt: "],
      ["Missing archive resource: ", "Archivressource fehlt: "],
      ["Missing archive data for: ", "Archivdaten fehlen für: "],
      ["Cannot open archive: ", "Archiv kann nicht geöffnet werden: "],
      ["Cannot open fragment ", "Abschnitt kann nicht geöffnet werden: "],
      ["Fragment not found: ", "Abschnitt nicht gefunden: "],
      ["Circular stylesheet import: ", "Zyklischer Stylesheet-Import: "],
      ["Cannot load ", "Laden fehlgeschlagen: "],
      ["Cannot open ", "Öffnen fehlgeschlagen: "],
      ["Cannot show parameter preview: ", "Parametervorschau kann nicht angezeigt werden: "],
      ["Parameter not found: ", "Parameter nicht gefunden: "],
      ["External URL unavailable offline: ", "Externe URL offline nicht verfügbar: "],
      ["Invalid offline URL: ", "Ungültige Offline-URL: "],
      ["Embedded navigation is unavailable offline.", "Eingebettete Navigation ist offline nicht verfügbar."],
      ["Embedded frames and objects are unavailable offline.", "Eingebettete Frames und Objekte sind offline nicht verfügbar."],
      ["Forms cannot submit in the offline viewer.", "Formulare können im Offline-Viewer nicht gesendet werden."],
      ["Opening non-HTML resource: ", "Ressource ohne HTML wird geöffnet: "],
      ["Invalid saved offline location.", "Gespeicherte Offline-Adresse ist ungültig."],
      ["Invalid page.", "Ungültige Seite."]
    ];
    function translateMessage(message, target) {
      const prefix = /^(?:EN|DE): /.exec(message);
      const head = prefix ? prefix[0] : "";
      let text = message.slice(head.length);
      for (const [en, de] of translations) {
        const from = target === "de" ? en : de;
        const to = target === "de" ? de : en;
        if (text.startsWith(from)) {
          text = to + text.slice(from.length);
          break;
        }
      }
      return head + text;
    }
    const notices = new Set();
    const missingResources = new Set();
    function notice(message) {
      notices.add(translateMessage(message, "en"));
      error.textContent = Array.from(notices, item => translateMessage(item, document.documentElement.lang)).join("\n");
      error.hidden = false;
    }

    let archive;
    try {
      archive = JSON.parse(archiveElement.textContent);
      if (!archive || !archive.files || !archive.data) throw new Error("invalid archive");
      if (typeof DecompressionStream !== "function") throw new Error("gzip decompression is not supported by this browser");
    } catch (e) {
      notice("Cannot open archive: " + e.message);
      return;
    }

    const bilingual = document.documentElement.dataset.bilingual === "true";
    const languageButton = document.getElementById("language");
    const contextMenu = document.getElementById("context-menu");
    const copyButton = document.getElementById("copy-original");
    const openButton = document.getElementById("open-original");
    const labels = {
      en: { parameters: "Parameters", errors: "Errors", constants: "NC constants", help: "Drive help",
        copy: "Copy original URL", open: "Open original page", unavailable: "The corresponding page or entry is unavailable in the selected language.",
        language: "Switch language", copied: "Original URL copied.", clipboard: "Could not copy the original URL: ",
        source: "Original URL is unavailable for this page.", storage: "Language preference could not be saved: " },
      de: { parameters: "Parameter", errors: "Fehler", constants: "NC-Konstanten", help: "Antriebshilfe",
        copy: "Original-URL kopieren", open: "Originalseite öffnen", unavailable: "Die entsprechende Seite oder der Eintrag ist in der gewählten Sprache nicht verfügbar.",
        language: "Sprache wechseln", copied: "Original-URL kopiert.", clipboard: "Original-URL konnte nicht kopiert werden: ",
        source: "Für diese Seite ist keine Original-URL verfügbar.", storage: "Sprachauswahl konnte nicht gespeichert werden: " }
    };
    let language = document.documentElement.lang === "de" ? "de" : "en";
    if (bilingual) {
      try {
        const saved = localStorage.getItem("acopos-language");
        language = saved === "de" || saved === "en" ? saved : (navigator.language.toLowerCase().startsWith("de") ? "de" : "en");
      } catch (e) {
        notice("Language preference is unavailable: " + e.message);
        language = navigator.language.toLowerCase().startsWith("de") ? "de" : "en";
      }
    }

    function updateLanguage() {
      document.documentElement.lang = language;
      document.title = language === "de" ? "ACOPOS Referenz" : "ACOPOS Reference";
      document.querySelectorAll("[data-i18n]").forEach(node => { node.textContent = labels[language][node.dataset.i18n]; });
      languageButton.setAttribute("aria-label", labels[language].language);
      languageButton.title = labels[language].language;
      languageButton.textContent = language === "de" ? "DE / EN" : "EN / DE";
      copyButton.textContent = labels[language].copy;
      openButton.textContent = labels[language].open;
      const close = warningDialog && warningDialog.querySelector('button[type="submit"]');
      if (close) close.textContent = language === "de" ? "Schließen" : "Close";
      const title = document.getElementById("warnings-title");
      if (title) {
        const count = title.textContent.match(/\d+$/);
        title.textContent = (language === "de" ? "Unvollständige Inhalte" : "Incomplete content") + ": " + (count ? count[0] : "");
        warningButton.title = title.textContent;
        warningButton.setAttribute("aria-label", title.textContent);
      }
      if (warningDialog) warningDialog.querySelectorAll("li").forEach(item => {
        if (!item.dataset.original) item.dataset.original = item.textContent;
        item.textContent = translateMessage(item.dataset.original, language);
      });
      error.textContent = Array.from(notices, item => translateMessage(item, language)).join("\n");
    }
    updateLanguage();

    const bytesCache = new Map();
    const urlCache = new Map();
    const objectURLs = new Set();
    const origin = "https://offline.invalid/";
    let current = null;
    let sequence = 0;
    let parameterDocument;
    let constantsDocument;

    function resolve(base, reference) {
      const value = reference.trim();
      if (/^(?:data:|blob:)/i.test(value)) return { embedded: value };
      if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith("//")) {
        return { error: "External URL unavailable offline: " + value };
      }
      try {
        const mapped = value.startsWith("/assets/") ? "/acopos_help/assets" + value : value;
        const url = new URL(mapped, origin + base);
        if (url.origin !== "https://offline.invalid") throw new Error("external URL");
        return { path: decodeURIComponent(url.pathname.slice(1)), hash: url.hash };
      } catch (_) {
        return { error: "Invalid offline URL: " + value };
      }
    }

    function entry(path, selectedLanguage = language) {
      const key = bilingual ? selectedLanguage + "/" + path : path;
      return Object.prototype.hasOwnProperty.call(archive.files, key) && archive.files[key];
    }

    function bytes(path, selectedLanguage = language) {
      const file = entry(path, selectedLanguage);
      if (!file) return Promise.reject(new Error("Missing archive resource: " + path));
      if (!bytesCache.has(file.hash)) {
        bytesCache.set(file.hash, (async () => {
          const encoded = archive.data[file.hash];
          if (typeof encoded !== "string") throw new Error("Missing archive data for: " + path);
          const binary = atob(encoded);
          const compressed = new Uint8Array(binary.length);
          for (let i = 0; i < binary.length; i++) compressed[i] = binary.charCodeAt(i);
          const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream("gzip"));
          return new Uint8Array(await new Response(stream).arrayBuffer());
        })());
      }
      return bytesCache.get(file.hash);
    }

    async function text(path, selectedLanguage = language) {
      return new TextDecoder("utf-8").decode(await bytes(path, selectedLanguage));
    }

    function constantData() {
      if (!constantsDocument) {
        if (!entry("nc_constants.html")) {
          console.warn("Missing archive resource: nc_constants.html");
          constantsDocument = Promise.resolve(null);
        } else {
          constantsDocument = text("nc_constants.html").then(html => {
            const doc = new DOMParser().parseFromString(html, "text/html");
            const constants = new Map();
            for (const row of doc.querySelectorAll("tr.constant")) {
              const cells = row.querySelectorAll("td");
              if (cells.length < 5) throw new Error("Invalid NC constants table");
              const values = Array.from(cells, cell => cell.textContent.trim());
              if (!values[0] || constants.has(values[0])) throw new Error("Invalid NC constant name");
              constants.set(values[0], { decimal: values[2], hexadecimal: values[3], description: values[4] });
            }
            return constants;
          });
        }
      }
      return constantsDocument;
    }

    function makeURL(content, mime) {
      const url = URL.createObjectURL(new Blob([content], { type: mime }));
      objectURLs.add(url);
      return url;
    }

    async function replaceAsync(input, pattern, replacer) {
      const matches = Array.from(input.matchAll(pattern));
      const replacements = await Promise.all(matches.map(match => replacer(...match)));
      let output = "", offset = 0;
      matches.forEach((match, i) => {
        output += input.slice(offset, match.index) + replacements[i];
        offset = match.index + match[0].length;
      });
      return output + input.slice(offset);
    }

    async function resource(base, ref, stack = []) {
      if (!ref || ref.startsWith("#")) return ref;
      const target = resolve(base, ref);
      if (target.embedded) return target.embedded;
      if (target.error) {
        notice(target.error);
        return "data:,";
      }
      if (!entry(target.path)) {
        if (!missingResources.has(target.path)) {
          missingResources.add(target.path);
          console.warn("Missing archive resource: " + target.path);
        }
        return "data:,";
      }
      if (stack.includes(target.path)) {
        notice("Circular stylesheet import: " + target.path);
        return "data:,";
      }
      try {
        const file = entry(target.path);
        const css = /\.css$/i.test(target.path) || /^text\/css(?:;|$)/i.test(file.mime || "");
        const cacheKey = language + "\n" + (css ? target.path + "\n" + stack.join("\n") : target.path);
        if (!urlCache.has(cacheKey)) {
          urlCache.set(cacheKey, (async () => {
            const content = css
              ? await rewriteCSS(await text(target.path), target.path, [...stack, target.path])
              : await bytes(target.path);
            return makeURL(content, css ? "text/css" : (file.mime || "application/octet-stream"));
          })());
        }
        return (await urlCache.get(cacheKey)) + target.hash;
      } catch (e) {
        notice("Cannot load " + target.path + ": " + e.message);
        return "data:,";
      }
    }

    async function rewriteCSS(css, base, stack = []) {
      // Handles both url(...) and the quoted form of @import.
      return replaceAsync(css, /url\(\s*(?:(["'])(.*?)\1|([^)]*?))\s*\)|@import\s+(["'])(.*?)\4/gi,
        async (match, quote, quoted, unquoted, importQuote, imported) => {
          const ref = (quoted !== undefined ? quoted : unquoted !== undefined ? unquoted : imported).trim();
          const url = await resource(base, ref, stack);
          return importQuote ? '@import url("' + url + '")' : 'url("' + url + '")';
        });
    }

    function stateURL(path, hash) {
      return "#offline=" + encodeURIComponent((bilingual ? language + "/" : "") + path + (hash || ""));
    }

    function saveState(path, hash, replace) {
      const state = { offlineViewer: true, path, hash: hash || "", language };
      history[replace ? "replaceState" : "pushState"](state, "", stateURL(path, hash));
    }

    function selectPage(path) {
      const selected = path.startsWith("acopos_help/")
        ? "acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html"
        : path;
      document.querySelectorAll("nav button[data-page]").forEach(button => {
        if (button.dataset.page === selected) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
      });
    }

    function scrollToHash(hash) {
      if (!hash || hash.startsWith("#q=")) return;
      try {
        const id = decodeURIComponent(hash.slice(1));
        const doc = viewer.contentDocument;
        const target = doc.getElementById(id) || Array.from(doc.getElementsByName(id))[0];
        if (!target) {
          notice("Fragment not found: " + hash);
          return;
        }
        if (target.matches("details.param")) {
          if (target.classList.contains("hidden")) {
            doc.getElementById("search").value = "";
            doc.getElementById("type").value = "";
            const access = doc.getElementById("access");
            access.value = "";
            access.dispatchEvent(new doc.defaultView.Event("change"));
          }
          target.open = true;
        } else if (target.matches("details.error")) {
          if (target.classList.contains("hidden")) doc.getElementById("clear").click();
          target.open = true;
        }
        target.scrollIntoView();
      } catch (e) {
        notice("Cannot open fragment " + hash + ": " + e.message);
      }
    }

    function installConstantPreviews(doc, constants) {
      const win = doc.defaultView;
      const german = (doc.documentElement.lang || document.documentElement.lang).toLowerCase().startsWith("de");
      const markerStyle = ".nc-constant-ref{text-decoration:underline dotted;text-underline-offset:2px;cursor:help}";
      const style = doc.createElement("style");
      style.textContent = markerStyle;
      doc.head.append(style);
      let host = null, shown = null, hovered = null, focused = null, hideTimer;

      function hide() {
        clearTimeout(hideTimer);
        if (shown) shown.removeAttribute("aria-describedby");
        if (host) host.remove();
        host = shown = null;
      }

      function scheduleHide() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => { if (!focused && !hovered) hide(); }, 150);
      }

      function show(trigger) {
        clearTimeout(hideTimer);
        const info = constants.get(trigger.dataset.ncConstant);
        if (!info) return;
        if (shown === trigger && host) return;
        if (shown !== trigger) hide();
        shown = trigger;
        host = doc.createElement("aside");
        host.id = "nc-constant-preview";
        host.setAttribute("role", "tooltip");
        host.style.cssText = "position:fixed;z-index:2147483647;visibility:hidden;width:min(360px,calc(100vw - 16px));max-height:calc(100vh - 16px);overflow:auto;box-sizing:border-box";
        const shadow = host.attachShadow({ mode: "open" });
        const css = doc.createElement("style");
        css.textContent = ":host{background:white;color:#202a2e;border:1px solid #9da8a8;box-shadow:0 4px 16px #0004}.box{padding:10px 12px;font:14px Georgia,serif;overflow-wrap:anywhere}strong{font:700 1rem 'Trebuchet MS',sans-serif}dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0 0}dt{font-weight:bold;color:#536269}dd{margin:0}";
        const box = doc.createElement("div");
        box.className = "box";
        const heading = doc.createElement("strong");
        heading.textContent = trigger.dataset.ncConstant;
        const list = doc.createElement("dl");
        for (const [label, value] of [
          [german ? "Dezimal" : "Decimal", info.decimal],
          [german ? "Hexadezimal" : "Hexadecimal", info.hexadecimal],
          [german ? "Bedeutung" : "Meaning", info.description]
        ]) {
          const term = doc.createElement("dt"), detail = doc.createElement("dd");
          term.textContent = label;
          detail.textContent = value;
          list.append(term, detail);
        }
        box.append(heading, list);
        shadow.append(css, box);
        host.addEventListener("pointerenter", () => clearTimeout(hideTimer));
        host.addEventListener("pointerleave", () => { if (!focused && !hovered) hide(); });
        trigger.setAttribute("aria-describedby", host.id);
        doc.body.append(host);
        const rect = trigger.getBoundingClientRect();
        let bounds = host.getBoundingClientRect();
        const below = win.innerHeight - rect.bottom;
        const above = rect.top;
        const showBelow = below >= bounds.height + 4 || below >= above;
        const available = (showBelow ? below : above) - 4;
        if (bounds.height > available) {
          host.style.maxHeight = Math.max(1, available - 1) + "px";
          bounds = host.getBoundingClientRect();
        }
        const left = Math.max(0, Math.min(rect.left, win.innerWidth - bounds.width - 1));
        const top = showBelow ? rect.bottom + 4 : Math.max(0, rect.top - bounds.height - 4);
        host.style.left = left + "px";
        host.style.top = top + "px";
        host.style.visibility = "visible";
      }

      function mark(node) {
        const texts = [];
        if (node.nodeType === 3) texts.push(node);
        else {
          const walker = doc.createTreeWalker(node, win.NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) texts.push(walker.currentNode);
        }
        for (const textNode of texts) {
          const parent = textNode.parentElement;
          if (!parent || parent.closest("script,style,noscript,textarea,select,option,[contenteditable],.nc-constant-ref,#nc-constant-preview")) continue;
          const value = textNode.nodeValue;
          const pattern = /\bnc[A-Za-z0-9_]+\b/g;
          let match, offset = 0, fragment;
          while ((match = pattern.exec(value))) {
            if (!constants.has(match[0])) continue;
            if (!fragment) fragment = doc.createDocumentFragment();
            fragment.append(doc.createTextNode(value.slice(offset, match.index)));
            const span = doc.createElement("span");
            span.className = "nc-constant-ref";
            span.dataset.ncConstant = match[0];
            span.textContent = match[0];
            if (!parent.closest("a[href],button,summary,[tabindex]")) span.tabIndex = 0;
            fragment.append(span);
            offset = match.index + match[0].length;
          }
          if (fragment) {
            fragment.append(doc.createTextNode(value.slice(offset)));
            textNode.replaceWith(fragment);
          }
        }
      }

      function register(root) {
        if (root !== doc.body) {
          const shadowStyle = doc.createElement("style");
          shadowStyle.textContent = markerStyle;
          root.append(shadowStyle);
        }
        mark(root);
        root.addEventListener("pointerover", event => {
          const trigger = event.target.closest && event.target.closest(".nc-constant-ref");
          if (!trigger || trigger === hovered) return;
          hovered = trigger;
          show(trigger);
        });
        root.addEventListener("pointerout", event => {
          const trigger = event.target.closest && event.target.closest(".nc-constant-ref");
          if (!trigger || trigger !== hovered || (event.relatedTarget && trigger.contains(event.relatedTarget))) return;
          hovered = null;
          if (focused && focused !== trigger) show(focused);
          else if (!focused) scheduleHide();
        });
        root.addEventListener("focusin", event => {
          let trigger = event.target.closest && event.target.closest(".nc-constant-ref");
          if (!trigger && event.target.querySelectorAll) {
            const children = event.target.querySelectorAll(".nc-constant-ref");
            if (children.length === 1) trigger = children[0];
          }
          if (trigger) { focused = trigger; show(trigger); }
        });
        root.addEventListener("focusout", event => {
          if (!focused || (event.relatedTarget && focused.contains(event.relatedTarget))) return;
          focused = null;
          if (hovered) show(hovered);
          else scheduleHide();
        });
        const observer = new win.MutationObserver(records => {
          for (const record of records) {
            if (record.type === "characterData") mark(record.target);
            else for (const added of record.addedNodes) mark(added);
          }
        });
        observer.observe(root, { subtree: true, childList: true, characterData: true });
      }

      doc.addEventListener("keydown", event => {
        if (event.key === "Escape") { focused = hovered = null; hide(); }
      });
      doc.addEventListener("scroll", hide, { capture: true, passive: true });
      win.addEventListener("resize", hide);
      register(doc.body);
      return register;
    }

    function installParameterPreviews(doc, decorateConstants) {
      let activeLink = null;
      let preview = null;
      let hideTimer;
      let request = 0;

      function hide() {
        clearTimeout(hideTimer);
        request++;
        activeLink = null;
        if (preview) preview.remove();
        preview = null;
      }

      function scheduleHide() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hide, 150);
      }

      async function show(link, hash) {
        hide();
        activeLink = link;
        const pending = request;
        try {
          if (!parameterDocument) {
            parameterDocument = text("acopos_parameters.html")
              .then(html => new DOMParser().parseFromString(html, "text/html"));
          }
          const parameters = await parameterDocument;
          const host = doc.createElement("aside");
          host.id = "parameter-preview";
          host.setAttribute("role", "region");
          const shadow = host.attachShadow({ mode: "open" });
          const style = doc.createElement("style");
          style.textContent = `
            :host{position:fixed;z-index:2147483646;display:block;width:min(480px,calc(100vw - 16px));
              box-sizing:border-box;overflow:auto;background:#fff;color:#202a2e;
              border:1px solid #9da8a8;box-shadow:0 4px 16px #0004}
            .preview{padding:12px;font:14px Georgia,serif;overflow-wrap:anywhere}
            h2{margin:0 0 8px;font:700 1rem 'Trebuchet MS',sans-serif}
            table{border-collapse:collapse;width:100%;margin:8px 0}
            th,td{border-bottom:1px solid #e1e5e3;padding:5px;text-align:left;vertical-align:top}
            th{width:35%;color:#536269}
            table p{margin:0}
            img{max-width:100%;height:auto}
          `;
          const content = doc.createElement("div");
          content.className = "preview";
          const heading = doc.createElement("h2");
          if (hash.startsWith("#param-")) {
            const id = hash.slice(1);
            const parameter = parameters.getElementById(id);
            const summary = parameter && parameter.querySelector(":scope > summary");
            const details = parameter && parameter.querySelector(":scope > .details");
            if (!summary || !details) throw new Error("Parameter not found: " + id);
            heading.textContent = summary.textContent.trim();
            content.append(heading, doc.importNode(details, true));
          } else {
            const query = decodeURIComponent(hash.slice(3));
            const german = parameters.documentElement.lang.toLowerCase().startsWith("de");
            heading.textContent = (german ? "Suche: " : "Search: ") + query;
            content.append(heading);
            const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
            const matches = Array.from(parameters.querySelectorAll("details.param[id]"))
              .filter(item => terms.every(term => (item.dataset.search || "").includes(term)));
            if (!matches.length) {
              const empty = doc.createElement("p");
              empty.textContent = german ? "Keine passenden Parameter." : "No matching parameters.";
              content.append(empty);
            } else {
              const list = doc.createElement("ul");
              for (const match of matches) {
                const item = doc.createElement("li");
                const anchor = doc.createElement("a");
                anchor.setAttribute("href", "#" + match.id);
                anchor.textContent = match.querySelector(":scope > summary").textContent.trim();
                item.append(anchor);
                list.append(item);
              }
              content.append(list);
            }
          }
          host.setAttribute("aria-label", heading.textContent);
          shadow.append(style, content);
          decorateConstants(shadow);
          await Promise.all(Array.from(content.querySelectorAll("img[src]"), async img => {
            img.setAttribute("src", await resource("acopos_parameters.html", img.getAttribute("src")));
          }));
          if (pending !== request || !link.isConnected) return;

          shadow.addEventListener("click", event => {
            const anchor = event.target.closest("a[href]");
            if (!anchor) return;
            const href = anchor.getAttribute("href");
            if (/^(?:https?:|\/\/)/i.test(href)) {
              anchor.target = "_blank";
              anchor.rel = "noopener noreferrer";
              return;
            }
            event.preventDefault();
            const target = resolve("acopos_parameters.html", href);
            if (target.error || target.embedded) notice(target.error || "Embedded navigation is unavailable offline.");
            else navigate(target.path, target.hash);
          });
          host.addEventListener("pointerenter", () => clearTimeout(hideTimer));
          host.addEventListener("pointerleave", event => {
            if (!event.relatedTarget || !link.contains(event.relatedTarget)) hide();
          });
          host.style.visibility = "hidden";
          doc.body.append(host);
          preview = host;
          const rect = link.getBoundingClientRect();
          const width = host.getBoundingClientRect().width;
          const win = doc.defaultView;
          const right = win.innerWidth - rect.right;
          const left = rect.left;
          if (right >= width + 1 || left >= width) {
            host.style.maxHeight = Math.min(480, win.innerHeight * 0.65) + "px";
            const height = host.getBoundingClientRect().height;
            host.style.left = (right >= width + 1 ? rect.right : rect.left - width) + "px";
            host.style.top = Math.max(0, Math.min(rect.top, win.innerHeight - height - 1)) + "px";
          } else {
            const below = win.innerHeight - rect.bottom;
            const above = rect.top;
            const showBelow = below >= 220 || below >= above;
            host.style.maxHeight = Math.max(1, Math.min(480, win.innerHeight * 0.65, (showBelow ? below : above) - 8)) + "px";
            const height = host.getBoundingClientRect().height;
            host.style.left = Math.max(0, Math.min(rect.left, win.innerWidth - width - 1)) + "px";
            host.style.top = (showBelow ? rect.bottom : rect.top - height) + "px";
          }
          host.style.visibility = "visible";
        } catch (e) {
          if (pending === request) notice("Cannot show parameter preview: " + e.message);
        }
      }

      doc.addEventListener("pointerover", event => {
        const link = event.target.closest && event.target.closest("a[data-offline-href]");
        if (!link || !current) return;
        const target = resolve(current.path, link.getAttribute("data-offline-href"));
        if (target.path !== "acopos_parameters.html" || !/^#(?:param-\d+|q=.+)$/.test(target.hash || "")) return;
        clearTimeout(hideTimer);
        if (link !== activeLink) show(link, target.hash);
      });
      doc.addEventListener("pointerout", event => {
        if (!activeLink || !activeLink.contains(event.target)) return;
        if (event.relatedTarget && (activeLink.contains(event.relatedTarget) || (preview && preview.contains(event.relatedTarget)))) return;
        scheduleHide();
      });
      doc.addEventListener("scroll", hide, { passive: true });
      doc.defaultView.addEventListener("resize", hide);
    }

    // Called by the bootstrap inserted before the original page scripts.
    window.__offlineViewer = {
      follow(ref) {
        if (!current) return;
        const target = resolve(current.path, ref);
        if (target.error || target.embedded) {
          notice(target.error || "Embedded navigation is unavailable offline.");
          return;
        }
        navigate(target.path, target.hash);
      },
      search(hash) {
        if (!current) return;
        if (!hash && current.hash.startsWith("#param-")) return;
        current.hash = hash;
        saveState(current.path, hash, true);
      },
      problem(message) { notice(message); }
    };

    async function prepare(path, hash) {
      const html = await text(path);
      const doc = new DOMParser().parseFromString(html, "text/html");
      if (path.startsWith("acopos_help/ncsoftware/acp10_drivefunctions/")) {
        doc.documentElement.style.setProperty("background-color", "#f4f1ea", "important");
        doc.body.style.setProperty("background-color", "#f4f1ea", "important");
      }
      doc.querySelectorAll("base, meta[http-equiv='Content-Security-Policy' i], meta[http-equiv='refresh' i]").forEach(node => node.remove());
      const csp = doc.createElement("meta");
      csp.httpEquiv = "Content-Security-Policy";
      csp.content = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; style-src 'unsafe-inline' blob:; img-src blob: data:; font-src blob: data:; media-src blob: data:; connect-src 'none'; frame-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'";
      doc.head.prepend(csp);

      const bootstrap = doc.createElement("script");
      bootstrap.textContent = `
        window.__offlineHash = ${JSON.stringify(hash || "").replace(/</g, "\\u003c")};
        document.addEventListener("click", function(e) {
          var a = e.target.closest && e.target.closest("a[href], area[href]");
          if (!a) return;
          if (a.hasAttribute("data-offline-new-tab")) return;
          var href = a.getAttribute("data-offline-href") || a.getAttribute("href");
          if (/^(?:https?:|\\/\\/)/i.test(href)) return;
          if (/^javascript:/i.test(href)) return;
          e.preventDefault();
          parent.__offlineViewer.follow(href);
        }, true);
        document.addEventListener("submit", function(e) {
          e.preventDefault();
          parent.__offlineViewer.problem("Forms cannot submit in the offline viewer.");
        }, true);
      `;
      csp.after(bootstrap);

      for (const a of doc.querySelectorAll("a[href], area[href]")) {
        const href = a.getAttribute("href");
        if (/^(?:https?:|\/\/)/i.test(href.trim())) {
          a.setAttribute("href", href.trim().startsWith("//") ? "https:" + href.trim() : href.trim());
          a.setAttribute("target", "_blank");
          a.setAttribute("rel", "noopener noreferrer");
        } else if (!/^javascript:/i.test(href)) {
          a.setAttribute("data-offline-href", href);
          const target = resolve(path, href);
          if ((path === "acopos_parameters.html" || path === "acopos_errors.html") &&
              target.path && target.path.startsWith("acopos_help/ncsoftware/acp10_drivefunctions/") &&
              entry(target.path)) {
            a.setAttribute("href", new URL(stateURL(target.path, target.hash), location.href).href);
            a.setAttribute("target", "_blank");
            a.setAttribute("rel", "noopener noreferrer");
            a.setAttribute("data-offline-new-tab", "");
          } else {
            a.setAttribute("href", "#");
          }
        }
      }

      if (path === "acopos_parameters.html" || path === "nc_constants.html") {
        for (const script of doc.querySelectorAll("script:not([src])")) {
          if (script.textContent.includes("history.replaceState(null,''")) {
            script.textContent = script.textContent
              .replace(/location\.hash/g, "window.__offlineHash")
              .replace("history.replaceState(null,'',raw?'#q='+encodeURIComponent(input.value):location.pathname)",
                "parent.__offlineViewer.search(raw?'#q='+encodeURIComponent(input.value):'')");
          }
        }
      }

      const jobs = [];
      for (const node of doc.querySelectorAll("[src], [poster], link[href], [background], [srcset], [style], style, svg [href], [xlink\\:href]")) {
        if (node.matches("iframe, frame, object, embed")) {
          notice("Embedded frames and objects are unavailable offline.");
          node.remove();
          continue;
        }
        for (const attr of ["src", "poster", "background", "href", "xlink:href"]) {
          if (!node.hasAttribute(attr)) continue;
          if (attr === "href" && !node.matches("link, svg *")) continue;
          const value = node.getAttribute(attr);
          jobs.push(resource(path, value).then(url => node.setAttribute(attr, url)));
        }
        if (node.hasAttribute("srcset")) {
          const candidates = node.getAttribute("srcset").split(",");
          jobs.push(Promise.all(candidates.map(async candidate => {
            const parts = candidate.trim().split(/\s+/);
            parts[0] = await resource(path, parts[0]);
            return parts.join(" ");
          })).then(values => node.setAttribute("srcset", values.join(", "))));
        }
        if (node.hasAttribute("style")) {
          jobs.push(rewriteCSS(node.getAttribute("style"), path).then(value => node.setAttribute("style", value)));
        }
        if (node.localName === "style") {
          jobs.push(rewriteCSS(node.textContent, path).then(value => { node.textContent = value; }));
        }
      }
      await Promise.all(jobs);
      return "<!DOCTYPE html>\n" + doc.documentElement.outerHTML;
    }

    function originalURL(target) {
      if (!current) return null;
      const path = current.path;
      const row = target && target.closest && target.closest("details.param, details.error");
      let source;
      let fragment = "";
      if (row && (path === "acopos_parameters.html" || path === "acopos_errors.html")) {
        source = row.dataset.sourcePath;
      } else if (path === "acopos_parameters.html") {
        source = "ncsoftware/acp10_parameter/acp10_parameter_nach_nummern.htm";
      } else if (path === "acopos_errors.html") {
        source = "ncsoftware/acp10_errortext/index.htm";
      } else if (path === "nc_constants.html") {
        source = "libraries/ncglobal/dataconst/ncconstants.html";
      } else if (path.startsWith("acopos_help/")) {
        source = path.slice("acopos_help/".length);
        fragment = current.hash;
      }
      if (!source || source.startsWith("/") || source.split("/").some(part => !part || part === "." || part === "..") ||
          /[\\?#:]/.test(source)) return null;
      const version = document.documentElement.dataset.helpVersion;
      if (!version) return null;
      const encodedPath = source.split("/").map(encodeURIComponent).join("/");
      return "https://help.br-automation.com/#/" + language + "/" + encodeURIComponent(version) + "/" +
        encodedPath + (fragment ? "#" + encodeURIComponent(decodeURIComponent(fragment.slice(1))) : "");
    }

    let contextURL = null;
    function showContextMenu(event, inViewer) {
      event.preventDefault();
      try {
        contextURL = originalURL(event.target);
      } catch (e) {
        contextURL = null;
        notice(labels[language].source + " " + e.message);
      }
      copyButton.disabled = openButton.disabled = !contextURL;
      if (!contextURL) notice(labels[language].source);
      contextMenu.hidden = false;
      const frame = inViewer ? viewer.getBoundingClientRect() : { left: 0, top: 0 };
      contextMenu.style.left = Math.max(0, Math.min(event.clientX + frame.left, window.innerWidth - contextMenu.offsetWidth)) + "px";
      contextMenu.style.top = Math.max(0, Math.min(event.clientY + frame.top, window.innerHeight - contextMenu.offsetHeight)) + "px";
      if (contextURL) copyButton.focus();
    }
    document.addEventListener("contextmenu", event => showContextMenu(event, false));
    document.addEventListener("click", event => {
      if (!contextMenu.contains(event.target)) contextMenu.hidden = true;
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") contextMenu.hidden = true;
    });
    copyButton.addEventListener("click", async () => {
      if (!contextURL) return;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(contextURL);
        } else {
          const input = document.createElement("textarea");
          input.value = contextURL;
          input.style.position = "fixed";
          input.style.opacity = "0";
          document.body.append(input);
          let copied;
          try {
            input.select();
            copied = document.execCommand("copy");
          } finally {
            input.remove();
          }
          if (!copied) throw new Error("Clipboard access denied");
        }
        notice(labels[language].copied);
      } catch (e) {
        notice(labels[language].clipboard + e.message);
      }
      contextMenu.hidden = true;
    });
    openButton.addEventListener("click", () => {
      if (contextURL) window.open(contextURL, "_blank", "noopener,noreferrer");
      contextMenu.hidden = true;
    });

    function captureView() {
      const doc = viewer.contentDocument;
      if (!doc) return { controls: [], opened: [], scrollY: 0 };
      const controls = Array.from(doc.querySelectorAll(".tools input, .tools select")).map(node => ({
        key: node.id ? "#" + node.id : '[data-filter="' + node.dataset.filter + '"]', value: node.value
      }));
      const opened = Array.from(doc.querySelectorAll("details.param[open], details.error[open]")).map(node => ({
        id: node.id, number: node.dataset.sourceNumber
      }));
      return { controls, opened, scrollY: doc.defaultView.scrollY };
    }

    async function switchLanguage(next) {
      if (!bilingual || !current || next === language) return;
      if (!entry(current.path, next)) { notice(labels[language].unavailable); return; }
      languageButton.disabled = true;
      const previous = current;
      const previousSequence = sequence;
      const view = captureView();
      let hash = current.hash;
      if (current.path === "acopos_parameters.html" || current.path === "acopos_errors.html") {
        try {
          const target = new DOMParser().parseFromString(await text(current.path, next), "text/html");
          const doc = viewer.contentDocument;
          const selected = hash && !hash.startsWith("#q=") ? doc.getElementById(decodeURIComponent(hash.slice(1))) : null;
          const requested = selected && selected.matches("details.param,details.error")
            ? [...view.opened, { id: selected.id, number: selected.dataset.sourceNumber }] : view.opened;
          for (const item of requested) {
            const counterpart = item.number
              ? Array.from(target.querySelectorAll("details.error")).find(row => row.dataset.sourceNumber === item.number)
              : target.getElementById(item.id);
            if (!counterpart) {
              languageButton.disabled = false;
              notice(labels[language].unavailable);
              return;
            }
            if (selected && item.id === selected.id) hash = "#" + counterpart.id;
            item.id = counterpart.id;
          }
        } catch (e) {
          languageButton.disabled = false;
          notice(labels[language].unavailable + " " + e.message);
          return;
        }
      }
      if (current !== previous || sequence !== previousSequence) {
        return;
      }
      language = next;
      parameterDocument = constantsDocument = undefined;
      updateLanguage();
      try { localStorage.setItem("acopos-language", language); }
      catch (e) { notice(labels[language].storage + e.message); }
      await navigate(current.path, hash, { view });
    }
    languageButton.addEventListener("click", () => switchLanguage(language === "de" ? "en" : "de"));
    languageButton.hidden = !bilingual;

    async function navigate(path, hash = "", options = {}) {
      if (!entry(path)) {
        notice("Missing archive page: " + path);
        return;
      }
      if (!languageButton.disabled && current && current.language === language && current.path === path && hash !== current.hash && !hash.startsWith("#q=")) {
        current.hash = hash;
        if (!options.pop) saveState(path, hash, false);
        scrollToHash(hash);
        return;
      }
      const id = ++sequence;
      try {
        languageButton.disabled = true;
        const file = entry(path);
        if (!/\.(?:html?|xhtml)$/i.test(path) && !/^text\/html/i.test(file.mime || "")) {
          notice("Opening non-HTML resource: " + path);
          const url = await resource(path, path.startsWith("/") ? path : "/" + path);
          if (id !== sequence) return;
          current = { path, hash, language };
          selectPage(path);
          if (!options.pop) saveState(path, hash, false);
          viewer.removeAttribute("srcdoc");
          viewer.src = url + hash;
          languageButton.disabled = false;
          return;
        }
        const [html, constants] = await Promise.all([prepare(path, hash), constantData()]);
        if (id !== sequence) return;
        current = { path, hash, language };
        selectPage(path);
        if (!options.pop) saveState(path, hash, !!options.replace);
        viewer.onload = () => {
          if (id === sequence) {
            const decorateConstants = constants
              ? installConstantPreviews(viewer.contentDocument, constants)
              : () => {};
            installParameterPreviews(viewer.contentDocument, decorateConstants);
            viewer.contentDocument.addEventListener("contextmenu", event => showContextMenu(event, true));
            viewer.contentDocument.addEventListener("click", () => { contextMenu.hidden = true; });
            viewer.contentDocument.addEventListener("keydown", event => {
              if (event.key === "Escape") contextMenu.hidden = true;
            });
            if (options.view) {
              for (const control of options.view.controls) {
                const node = viewer.contentDocument.querySelector(control.key);
                if (!node) continue;
                node.value = control.value;
                if (control.value && node.value !== control.value) {
                  notice(language === "de" ? "Ein Filterwert ist in dieser Sprache nicht verfügbar." :
                    "A filter value is unavailable in this language.");
                }
                node.dispatchEvent(new viewer.contentWindow.Event(node.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
              }
              for (const item of options.view.opened) {
                const node = viewer.contentDocument.getElementById(item.id);
                if (node) node.open = true;
              }
              viewer.contentWindow.scrollTo(0, options.view.scrollY);
            }
            scrollToHash(hash);
            languageButton.disabled = false;
          }
        };
        viewer.srcdoc = html;
      } catch (e) {
        if (id === sequence) {
          languageButton.disabled = false;
          notice("Cannot open " + path + ": " + e.message);
        }
      }
    }

    document.addEventListener("click", event => {
      const button = event.target.closest("[data-page]");
      if (!button) return;
      event.preventDefault();
      const target = resolve("", button.getAttribute("data-page"));
      if (target.error || target.embedded) notice(target.error || "Invalid page.");
      else navigate(target.path, target.hash);
    });
    window.addEventListener("popstate", event => {
      const state = event.state;
      if (state && state.offlineViewer) {
        if (bilingual && (state.language === "de" || state.language === "en") && state.language !== language) {
          language = state.language;
          parameterDocument = constantsDocument = undefined;
          updateLanguage();
        }
        navigate(state.path, state.hash, { pop: true });
      }
    });
    window.addEventListener("unload", () => objectURLs.forEach(url => URL.revokeObjectURL(url)));

    let initial = "acopos_parameters.html";
    let initialHash = "";
    if (location.hash.startsWith("#offline=")) {
      try {
        let saved = decodeURIComponent(location.hash.slice(9));
        const savedLanguage = /^(de|en)\//.exec(saved);
        if (bilingual && savedLanguage) {
          language = savedLanguage[1];
          saved = saved.slice(3);
          updateLanguage();
        }
        const target = resolve("", saved);
        if (!target.error && !target.embedded) {
          initial = target.path;
          initialHash = target.hash;
        }
      } catch (_) {
        notice("Invalid saved offline location.");
      }
    }
    navigate(initial, initialHash, { replace: true });
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
