"use strict";

(() => {
  const byId = id => document.getElementById(id);
  const root = document.documentElement;
  const slider = byId("partage");
  const views = document.querySelectorAll("[data-vue]");
  const rules = document.querySelectorAll("[data-regle]");
  const languages = document.querySelectorAll("[data-lang]");
  const en = () => root.lang === "en";
  const copy = (fr, english) => en() ? english : fr;
  let rule = "evenodd";

  // The value is the percentage of the page occupied by the direct export.
  function compare() {
    const n = slider.valueAsNumber;
    slider.parentElement.style.setProperty("--part", n + "%");
    const value = n === 0 ? copy("Avec Pochoir", "With Pochoir") :
      n === 100 ? copy("Transfert direct", "Direct import") :
      copy(n + " % direct à gauche, " + (100 - n) + " % avec Pochoir à droite",
           n + "% direct on the left, " + (100 - n) + "% with Pochoir on the right");
    slider.setAttribute("aria-valuetext", value);
    for (const button of views) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.vue) === n));
    }
  }

  function clip() {
    const gap = rule === "evenodd";
    const file = gap ? "reserve.svg" : "plein.svg";
    byId("limite").setAttribute("clip-rule", rule);
    byId("surface").setAttribute("fill-rule", rule);
    byId("detail").textContent = gap ? "12 – 44 / 76 – 108 mm" : "12 – 108 mm";
    byId("dessin").href = "exemples/" + file;
    byId("dessin").textContent = file + " ↗";
    for (const button of rules) {
      button.setAttribute("aria-pressed", String(button.dataset.regle === rule));
    }
    byId("intervalle").textContent = gap
      ? copy("De 4 à 116 mm en direct. Après découpe, deux traits de 32 mm séparés par 32 mm de blanc.",
             "Direct from 4 to 116 mm. After trimming, two 32 mm strokes with a 32 mm gap.")
      : copy("De 4 à 116 mm en direct. Après découpe, un trait continu de 96 mm.",
             "Direct from 4 to 116 mm. After trimming, one continuous 96 mm stroke.");
  }

  function translate(lang) {
    root.lang = lang;
    for (const a of document.querySelectorAll('a[href^="#"]')) {
      a.setAttribute("href", url(lang, a.hash.slice(1).split("/").at(-1)));
    }
    document.title = "Pochoir · " + copy("Le feu du large", "Offshore Light");
    for (const button of languages) {
      button.setAttribute("aria-pressed", String(lang === button.dataset.lang));
    }
    byId("vues").setAttribute("aria-label", copy("Vue du phare", "Lighthouse view"));
    slider.setAttribute("aria-label", copy("Part du transfert direct à gauche", "Share of direct import on the left"));
    compare();
    clip();
  }

  function current() {
    return { pochoir: { rule, part: slider.valueAsNumber } };
  }
  // Some browsers have already copied the history entry by pagehide.
  function remember() {
    try { history.replaceState(current(), ""); } catch { /* Local history may be read-only. */ }
  }
  slider.addEventListener("input", compare);
  slider.addEventListener("change", remember);
  for (const button of views) {
    button.addEventListener("click", () => {
      slider.value = button.dataset.vue;
      compare();
      remember();
    });
  }
  for (const button of rules) {
    button.addEventListener("click", () => {
      rule = button.dataset.regle;
      clip();
      remember();
    });
  }

  // The language and the section can be bookmarked together, including offline.
  const read = () => {
    const parts = location.hash.slice(1).split("/");
    const lang = parts[0] === "en" ? "en" : "fr";
    return { lang, target: ["essai", "python"].includes(parts.at(-1)) ? parts.at(-1) : "" };
  };
  function show() {
    const { lang, target } = read();
    translate(lang);
    if (target) byId(target).focus({ preventScroll: true });
    if (target) byId(target).scrollIntoView();
  }
  function url(lang, target) {
    const parts = lang === "en" ? ["en"] : [];
    if (target) parts.push(target);
    return "#" + (parts.join("/") || "fr");
  }
  for (const button of languages) {
    button.addEventListener("click", () => {
      translate(button.dataset.lang);
      try { history.replaceState(current(), "", url(root.lang, read().target)); } catch { /* Keep the visible language. */ }
    });
  }
  for (const anchor of document.querySelectorAll('a[href^="#"]')) {
    const target = anchor.hash.slice(1);
    anchor.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const to = url(root.lang, target);
      // Update focus once. A second jump on hashchange can undo a quick Tab.
      if (location.hash !== to) {
        try { history.pushState(current(), "", to); }
        catch { location.hash = to; return; }
      }
      show();
    });
  }
  function restore(saved) {
    if (!saved || !["nonzero", "evenodd"].includes(saved.rule)
        || !Number.isInteger(saved.part) || saved.part < 0 || saved.part > 100) return;
    rule = saved.rule;
    slider.valueAsNumber = saved.part;
    clip();
    compare();
  }
  // A section can also come back without a new document or a pageshow.
  window.addEventListener("popstate", event => restore(event.state?.pochoir));
  window.addEventListener("hashchange", () => {
    show();
    if (!history.state?.pochoir) remember();
  });
  window.addEventListener("pagehide", remember);
  window.addEventListener("pageshow", event => {
    if (event.persisted) return;
    if (performance.getEntriesByType("navigation")[0]?.type === "back_forward") {
      restore(history.state?.pochoir);
    } else remember();
    compare();
  });
  root.classList.add("js");
  show();
})();
