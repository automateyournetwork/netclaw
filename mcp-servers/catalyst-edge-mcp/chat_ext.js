/* NetClaw Edge chat: copy helpers. Same-origin, no network, no eval, no innerHTML. Fails silent if the bundle's DOM differs. */
(function () {
  "use strict";
  var MARK = "data-nc-copy";
  var MSG = "article.chat-message, [role='log'] article";
  var CODE = "pre";
  var INPUT = "#standard-chat-message, textarea";

  function writeFallback(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return writeFallback(text); });
    }
    return Promise.resolve(writeFallback(text));
  }

  function flash(btn, label, ok) {
    var old = btn.getAttribute("data-label") || btn.textContent;
    btn.setAttribute("data-label", old);
    btn.textContent = ok ? "Copied" : "Copy failed";
    window.setTimeout(function () { btn.textContent = old; }, 1400);
  }

  function makeButton(label, aria, getText) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "nc-copy-btn";
    b.setAttribute(MARK, "1");
    b.setAttribute("aria-label", aria);
    b.textContent = label;
    b.style.cssText = "font:12px system-ui,sans-serif;padding:3px 9px;margin:6px 6px 0 0;border-radius:6px;cursor:pointer;" +
      "background:#101821;color:#dae2ec;border:1px solid #2a3745";
    b.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      var t = "";
      try { t = getText(); } catch (e) { t = ""; }
      copyText(t).then(function (ok) { flash(b, label, ok); });
    });
    return b;
  }

  function has(el) {
    for (var i = 0; i < el.children.length; i++) {
      if (el.children[i].getAttribute && el.children[i].getAttribute(MARK)) return true;
    }
    return false;
  }

  function roleOf(el) {
    if (el.classList.contains("user")) return "You";
    var a = el.querySelector(".chat-author");
    return a ? a.textContent.trim() : "NetClaw";
  }

  function bodyOf(el) {
    var t = el.querySelector(".chat-message-text");
    return (t || el).textContent.trim();
  }

  function transcript() {
    var out = [];
    document.querySelectorAll(MSG).forEach(function (m) {
      out.push("**" + roleOf(m) + "**\n\n" + bodyOf(m));
    });
    return out.join("\n\n---\n\n");
  }

  function decorate() {
    document.querySelectorAll(MSG).forEach(function (m) {
      if (has(m)) return;
      m.appendChild(makeButton("Copy", "Copy this message", function () { return bodyOf(m); }));
    });
    document.querySelectorAll(CODE).forEach(function (p) {
      var host = p.parentElement;
      if (!host || p.getAttribute("data-nc-code")) return;
      p.setAttribute("data-nc-code", "1");
      host.insertBefore(makeButton("Copy code", "Copy this code block", function () { return p.textContent; }), p.nextSibling);
    });
    var input = document.querySelector(INPUT);
    var bar = document.querySelector(".chat-composer-toolbar") || (input && input.parentElement);
    if (bar && !bar.querySelector("[data-nc-bar]")) {
      var wrap = document.createElement("span");
      wrap.setAttribute("data-nc-bar", "1");
      wrap.appendChild(makeButton("Copy all", "Copy the whole conversation", transcript));
      wrap.appendChild(makeButton("Copy input", "Copy the text in the message box", function () { return input ? input.value : ""; }));
      var paste = makeButton("Paste", "Paste clipboard into the message box", function () { return ""; });
      paste.addEventListener("click", function () {
        if (!input || !navigator.clipboard || !navigator.clipboard.readText) return;
        navigator.clipboard.readText().then(function (t) { setValue(input, input.value + t); }, function () {});
      }, true);
      wrap.appendChild(paste);
      var clear = makeButton("Clear", "Clear the message box", function () { return ""; });
      clear.addEventListener("click", function () { if (input) setValue(input, ""); }, true);
      wrap.appendChild(clear);
      bar.appendChild(wrap);
    }
  }

  function setValue(input, v) {     // React-controlled textarea: use the native setter, then fire a real input event
    var d = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value");
    if (d && d.set) d.set.call(input, v); else input.value = v;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
  }

  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    window.requestAnimationFrame(function () {
      pending = false;
      try { decorate(); } catch (e) { /* fail silent */ }
    });
  }

  try {
    new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
    schedule();
  } catch (e) { /* fail silent */ }
})();
