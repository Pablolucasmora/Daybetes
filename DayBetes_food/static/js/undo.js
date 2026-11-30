// Undo bar (frontend_conventions.md §9.17). The server answers a change that can
// be undone with the `undoAvailable` event ({id, label, carry}); this shows the
// bar with what was done and `Undo`. Only the last change: a new one replaces
// the bar. It goes when the page changes (another page, back, a reload, which
// starts with the bar hidden). When the change itself goes to another page
// (`carry`), the bar shows there once. Nothing is stored.
(function () {
  if (window.__dbUndoBootstrapped) return;
  window.__dbUndoBootstrapped = true;

  var current = null;
  var carried = null;

  function bar() {
    return document.getElementById("undo_bar");
  }

  function show(detail) {
    var el = bar();
    if (!el || !detail) return;
    current = detail;
    document.getElementById("undo_bar_label").textContent = detail.label || "Changed";
    el.classList.remove("opacity-0", "invisible", "pointer-events-none");
  }

  function hide() {
    current = null;
    var el = bar();
    if (el) el.classList.add("opacity-0", "invisible", "pointer-events-none");
  }

  document.body.addEventListener("undoAvailable", function (event) {
    var detail = event.detail || {};
    if (detail.carry) {
      carried = detail;
      return;
    }
    show(detail);
  });

  function pageChanged() {
    if (carried) {
      var detail = carried;
      carried = null;
      show(detail);
      return;
    }
    hide();
  }

  // A page of the web is a swap of #main_content (navigation.js); a change
  // inside the page swaps its own part and keeps the bar.
  document.body.addEventListener("htmx:afterSettle", function (event) {
    var target = event.detail && event.detail.target;
    if (target && target.id === "main_content") pageChanged();
  });
  document.body.addEventListener("htmx:historyRestore", hide);
  window.addEventListener("popstate", hide);

  document.addEventListener("click", function (event) {
    var button = event.target && event.target.closest ? event.target.closest("#undo_bar_button") : null;
    if (!button || !current || !window.htmx) return;
    var id = current.id;
    hide();
    // htmx sends the CSRF header (static/js/csrf.js); the answer reloads the page.
    window.htmx.ajax("POST", "/undo/" + encodeURIComponent(id), { swap: "none", target: document.body });
  });
})();
