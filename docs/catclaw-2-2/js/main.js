(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = v => Math.max(0, Math.min(1, v));
  const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

  /* ---- films: a local picture, and YouTube only after a click ---- */
  const data = window.CATCLAW;
  function play(box, id, title) {
    const f = el("iframe", { title, allow: "autoplay; encrypted-media; picture-in-picture; fullscreen", allowFullscreen: true, referrerPolicy: "strict-origin-when-cross-origin",
      src: `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0` });
    box.replaceChildren(f); f.focus();
  }
  const trailer = $("#trailer .player");
  const playTrailer = () => play(trailer, data.trailer.id, "NetClaw 2.2: CatClaw, the official trailer");
  $("button", trailer).addEventListener("click", playTrailer);
  $("#play-trailer").addEventListener("click", e => { e.preventDefault(); $("#trailer").scrollIntoView({ block: "center" }); playTrailer(); });

  const asleep = '<svg viewBox="0 0 120 40" aria-hidden="true"><path d="M8 14q18 18 36 0M76 14q18 18 36 0" fill="none" stroke="#ffc44d" stroke-width="4" stroke-linecap="round"/></svg>';
  $("#gallery").replaceChildren(...data.acts.map(act => el("div", { className: "act" },
    el("h3", { textContent: act.title }), el("p", { textContent: act.note }),
    el("ul", { className: "films" }, ...act.films.map(v => {
      const box = el("div", { className: "player" }), li = el("li");
      const words = el("div", {}, el("h4", {}, el("span", { textContent: v.n + " " }), v.title));
      const p = el("p", { textContent: v.text + " " });
      if (v.id) {
        if (v.img) box.append(el("img", { src: `img/ep-${String(v.n).padStart(2, "0")}.webp`, width: 640, height: 360, loading: "lazy", alt: "" }));
        const b = el("button", { type: "button" }, el("span", { className: "tri" }));
        b.setAttribute("aria-label", `Play episode ${v.n}: ${v.title}`);
        b.addEventListener("click", () => { li.classList.add("playing"); play(box, v.id, `Episode ${v.n}: ${v.title}`); });
        box.append(b);
        p.append(el("a", { href: "https://youtu.be/" + v.id, textContent: `YouTube${v.len ? ", " + v.len : ""}` }));
      } else { box.classList.add("soon"); box.innerHTML = asleep; p.append(el("strong", { textContent: "Coming." })); }
      words.append(p); li.append(box, words); return li;
    })))));

  /* ---- copy buttons ---- */
  const say = $("#say");
  $$(".cmd").forEach(c => {
    const b = el("button", { type: "button", textContent: "Copy" });
    b.setAttribute("aria-label", "Copy: " + c.dataset.label);
    b.addEventListener("click", async () => {
      const text = $("code", c).textContent.trim() + "\n"; let ok = true;
      try { await navigator.clipboard.writeText(text); }
      catch { const t = el("textarea", { value: text }); document.body.append(t); t.select(); ok = document.execCommand("copy"); t.remove(); b.focus(); }
      b.textContent = ok ? "Copied" : "Press Ctrl+C"; say.textContent = ok ? "Copied to the clipboard" : "Copying did not work";
      setTimeout(() => { b.textContent = "Copy"; say.textContent = ""; }, 1800);
    });
    c.append(b);
  });

  /* ---- the diagram: follow one question ---- */
  const drawings = $$(".map svg"), steps = $$(".walk-steps button");
  steps.forEach((b, i) => b.addEventListener("click", () => {
    const on = b.getAttribute("aria-pressed") !== "true";
    steps.forEach(x => x.setAttribute("aria-pressed", x === b && on));
    drawings.forEach(d => { d.classList.toggle("walk", on); $$("[data-s]", d).forEach(e => e.classList.toggle("now", e.dataset.s.includes(i + 1))); });
  }));

  /* ---- contents ---- */
  const pop = $("#toc-pop"); $$("a", pop).forEach(a => a.addEventListener("click", () => pop.hidePopover && pop.hidePopover()));
  const sections = $$("main > section[id]"), links = $$(".toc a"), teeth = $$(".mini .lit");
  const bar = $(".bar"), rail = $(".rail"), hero = $(".hero"), heroCat = $(".hero .cat"), endCat = $(".finale .cat"), path = $(".path");
  const pinned = getComputedStyle($(".stage")).position === "sticky";
  let ticking = false, last = "";

  function paint() {
    ticking = false;
    const y = scrollY, h = innerHeight, heroEnd = hero.offsetHeight - h * .55;
    if (!calm && pinned) {
      const p = clamp(y / Math.max(1, hero.offsetHeight - h));
      heroCat.style.setProperty("--g", clamp(p / .6).toFixed(3));
      heroCat.style.setProperty("--c", (.07 + .93 * clamp((p - .45) / .5)).toFixed(3));
    }
    const past = y > heroEnd; bar.classList.toggle("away", !past); rail.classList.toggle("away", !past);
    bar.inert = !past;
    let cur = -1; sections.forEach((s, i) => { if (s.getBoundingClientRect().top < h * .4) cur = i; });
    const total = document.documentElement.scrollHeight - h, first = sections[0].offsetTop - h * .4;
    const read = clamp((y - first) / Math.max(1, total - h * .8 - first));
    teeth.forEach((t, i) => t.classList.toggle("on", past && read * teeth.length >= i + (i ? 0 : .01)));
    const id = cur < 0 ? "" : sections[cur].id;
    if (id !== last) { last = id; links.forEach(a => a.hash === "#" + id ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")); }
    if (!calm) {
      const r = path.getBoundingClientRect(); path.style.setProperty("--p", clamp((h * .62 - r.top) / r.height).toFixed(3));
      const e = endCat.getBoundingClientRect(); endCat.style.setProperty("--c", (1 - clamp((h * .72 - e.top) / (h * .5))).toFixed(3)); endCat.style.setProperty("--e", (1 - clamp((h * .34 - e.top) / (h * .16))).toFixed(3));
    }
  }
  const ask = () => { if (!ticking) { ticking = true; requestAnimationFrame(paint); } };
  addEventListener("scroll", ask, { passive: true }); addEventListener("resize", ask); paint();

  /* ---- printing opens every fold ---- */
  let opened = [];
  addEventListener("beforeprint", () => { opened = $$("details:not([open])"); opened.forEach(d => d.open = true); });
  addEventListener("afterprint", () => { opened.forEach(d => d.open = false); });
})();
