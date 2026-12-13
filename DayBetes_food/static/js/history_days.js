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
// - `dbRepaintHistory`: after a record edited in its pop-up is saved or
//   deleted (§9.14), it closes the pop-up and asks again for what shows the
//   record: the open day, with its bands folded as they were, or the meal.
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

  var SLOT_ID = "study_log_modal_slot";

  // A band is known by its label and its turn: Night comes twice in a day.
  function folds(root) {
    var seen = {};
    return Array.prototype.map.call(root.querySelectorAll("details.glucose_fold"), function (el) {
      var label = el.querySelector(".web_section_label");
      var name = label ? label.textContent : "";
      seen[name] = (seen[name] || 0) + 1;
      return { key: name + "#" + seen[name], el: el };
    });
  }

  // True when this page shows records of the History and was repainted.
  // Later than the save itself, so the cache of days already knows of it.
  window.dbRepaintHistory = function (delayMs) {
    if (!window.htmx || !document.querySelector("[data-history-records]")) return false;
    var slot = document.getElementById(SLOT_ID);
    if (slot && window.dbCloseModal) {
      slot.querySelectorAll("dialog[open]").forEach(function (dialog) {
        var layer = dialog.querySelector("[id]");
        if (layer) window.dbCloseModal(layer.id);
      });
    }
    window.setTimeout(function () {
      var url = window.location.pathname + window.location.search;
      var day = document.getElementById(DAY_ID);
      if (!day) {
        window.htmx.ajax("GET", url, { target: "#main_content", swap: "innerHTML" });
        return;
      }
      var open = {};
      folds(day).forEach(function (fold) { open[fold.key] = fold.el.open; });
      window.htmx.ajax("GET", url, { target: "#" + DAY_ID, select: "#" + DAY_ID, swap: "outerHTML" }).then(function () {
        var fresh = document.getElementById(DAY_ID);
        if (!fresh) return;
        folds(fresh).forEach(function (fold) {
          if (Object.prototype.hasOwnProperty.call(open, fold.key)) fold.el.open = open[fold.key];
        });
      });
    }, delayMs || 0);
    return true;
  };

  document.addEventListener("htmx:afterSettle", preloadNeighbours);
  document.addEventListener("htmx:historyRestore", preloadNeighbours);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", preloadNeighbours);
  } else {
    preloadNeighbours();
  }
})();
