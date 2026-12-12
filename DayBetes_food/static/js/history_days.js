// The days next to the open one in the History, kept in the tab's memory, so
// the arrows change the day without waiting for the network
// (frontend_conventions.md §9.14, decision of the user of 2026-12-12).
//
// - Once a day is in the page, 300 ms later the previous and the next day are
//   asked for, as a preload (a pure read), into dbPageCache (page_cache.js):
//   kept 60 s and never past a save.
// - An arrow whose day is in memory draws it from there: the same swap the
//   request would do (only #history_day, the URL replaced, the page at the
//   top, §5), and the same htmx events, so the chart still draws itself in.
// - Anything else (the calendar, a day not in memory yet) asks as before.
(function () {
  if (window.__dbHistoryDaysReady) return;
  window.__dbHistoryDaysReady = true;

  var DAY_ID = "history_day";
  var DELAY_MS = 300;
  var timer = null;

  function dayButtons() {
    var day = document.getElementById(DAY_ID);
    if (!day) return [];
    return Array.prototype.filter.call(day.querySelectorAll("[hx-get]"), function (el) {
      return el.getAttribute("hx-target") === "#" + DAY_ID && !el.disabled;
    });
  }

  function preloadNeighbours() {
    clearTimeout(timer);
    if (!window.dbPageCache || !document.getElementById(DAY_ID)) return;
    timer = setTimeout(function () {
      if (document.visibilityState !== "visible") return;
      var seen = {};
      dayButtons().forEach(function (button) {
        var url = button.getAttribute("hx-get");
        // The arrows only: the calendar's days are many and rarely chosen.
        if (seen[url] || !/Previous day|Next day/.test(button.getAttribute("aria-label") || "")) return;
        seen[url] = true;
        window.dbPageCache.load(url);
      });
    }, DELAY_MS);
  }

  function toTop() {
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  // An arrow with its day in memory: drawn from there instead of the request.
  document.addEventListener("htmx:beforeRequest", function (event) {
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    var target = detail.target;
    if (!target || target.id !== DAY_ID || String(config.verb).toLowerCase() !== "get") return;
    if (!window.dbPageCache || !window.htmx || typeof window.htmx.swap !== "function") return;
    var url = config.path;
    var html = window.dbPageCache.get(url);
    if (html === null) return;
    var holder = document.createElement("template");
    holder.innerHTML = html;
    var day = holder.content.getElementById(DAY_ID);
    if (!day) return;
    event.preventDefault();
    toTop();
    window.history.replaceState(window.history.state, "", url);
    if (window.dbHistory && typeof window.dbHistory.setCurrent === "function") window.dbHistory.setCurrent(url);
    window.htmx.swap(
      target,
      day.outerHTML,
      { swapStyle: "outerHTML", swapDelay: 0, settleDelay: 20 },
      { contextElement: target, eventInfo: { target: target, elt: target, pathInfo: { requestPath: url } } }
    );
    toTop();
    window.requestAnimationFrame(toTop);
  });

  document.addEventListener("htmx:afterSettle", preloadNeighbours);
  document.addEventListener("htmx:historyRestore", preloadNeighbours);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", preloadNeighbours);
  } else {
    preloadNeighbours();
  }
})();
