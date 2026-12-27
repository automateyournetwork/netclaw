/* NetClaw Edge chat: gateway status pill (asleep / waking / ready, Wake, Stay awake). Same-origin fetch only; no eval, no innerHTML. */
(function () {
  "use strict";
  (function () {
    var box = document.createElement("div");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    box.style.cssText = "position:fixed;left:14px;bottom:14px;z-index:2147483000;display:flex;gap:8px;align-items:center;padding:7px 12px;" +
      "border-radius:999px;font:12px/1.2 system-ui,sans-serif;background:#161b22;color:#e6edf3;border:1px solid #2a3139;box-shadow:0 2px 10px rgba(0,0,0,.4)";
    var dot = document.createElement("span");
    dot.style.cssText = "width:9px;height:9px;border-radius:50%;background:#8b949e";
    var label = document.createElement("span");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.style.cssText = "cursor:pointer;border:1px solid #2a3139;background:#21262d;color:#e6edf3;border-radius:999px;padding:3px 10px;font:inherit";
    btn.hidden = true;
    box.appendChild(dot); box.appendChild(label); box.appendChild(btn);
    var action = null, timer = null;

    function act() {
      if (!action) return;
      btn.disabled = true;
      fetch(action, { method: "POST", credentials: "same-origin" }).then(function () { poll(); }, function () { poll(); });
    }
    btn.addEventListener("click", act);

    function paint(st) {
      var state = st && st.state;
      var color = "#8b949e", text = "", showBtn = "", url = null;
      if (state === "asleep") {
        color = "#8b949e"; text = "Asleep. I wake when you message me (about " + (st.last_wake_s ? Math.round(st.last_wake_s) : 50) + " s).";
        showBtn = "Wake up"; url = "/api/chat/gateway/wake";
      } else if (state === "waking") {
        color = "#d29922"; text = "I'm waking up, hang tight" + (st.waking_for_s != null ? " (" + Math.round(st.waking_for_s) + " s)" : "") + ".";
      } else if (st && st.warn) {
        color = "#d29922"; text = "I'm going to sleep in " + Math.max(0, st.sleep_in_s || 0) + " s if you don't need anything else.";
        showBtn = "Stay awake"; url = "/api/chat/gateway/stay";
      } else if (state === "ready") {
        color = "#3fb950"; text = st.mode === "cold" && st.sleep_in_s != null ? "Ready. Sleeps in " + Math.floor(st.sleep_in_s / 60) + ":" +
          ("0" + (st.sleep_in_s % 60)).slice(-2) + " if idle." : "Ready.";
      } else { box.style.display = "none"; return; }
      box.style.display = "flex";
      dot.style.background = color;
      label.textContent = text;
      action = url; btn.hidden = !showBtn; btn.textContent = showBtn; btn.disabled = false;
    }

    function poll() {
      clearTimeout(timer);
      fetch("/api/chat/gateway", { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (st) {
          paint(st);
          timer = setTimeout(poll, st && (st.state === "waking" || st.warn) ? 2000 : st && st.state === "asleep" ? 3000 : 8000);
        })
        .catch(function () { timer = setTimeout(poll, 15000); });
    }

    /* a chat message wakes the agent: look again right after any chat request returns, and when the tab comes back, so the pill never keeps saying "Asleep" after an answer */
    if (window.fetch && !window.__ncWakeFetch) { window.__ncWakeFetch = true; var _f = window.fetch;
      window.fetch = function (u) { var p = _f.apply(this, arguments); try { if (/\/api\/chat\//.test(String(u && u.url || u)) && !/\/gateway\b/.test(String(u && u.url || u))) { p.then(function () { setTimeout(poll, 800); }, function () {}); } } catch (e) {} return p; }; }
    document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });
    function mount() { if (document.body) { document.body.appendChild(box); poll(); } else { setTimeout(mount, 200); } }
    mount();
  })();
})();
