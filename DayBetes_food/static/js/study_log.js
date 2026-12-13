// Study logs (frontend_conventions.md §9.18 and §9.19). Presentation only:
// - `studyLogChanged` (HX-Trigger of every write under /log) closes the pop-up
//   that saved, gives the notice and repaints what shows the logs: the list of
//   the page (`data-study-log-refresh`, the URL that gives it) or, from the
//   menu, the menu itself. The glucometer first lets its strip go out
//   (static/js/glucometer.js); the reading is already saved by then.
// - A new-log pop-up is left clean for the next time: its form is reset.
// - From 6:00, while this morning's check-in is missing, the menu marks its
//   block with `data-check-in-auto` and the check-in opens by itself, once a
//   day in this browser (localStorage), so closing it is enough to go on.
//   That opening, and only that one, rings the clock.
(function () {
  if (window.__dbStudyLogReady) return;
  window.__dbStudyLogReady = true;

  var CHECK_IN_KEY = "check_in_auto_opened";

  function refresh() {
    if (!window.htmx) return;
    var list = document.querySelector("[data-study-log-refresh]");
    if (list) {
      window.htmx.ajax("GET", list.getAttribute("data-study-log-refresh"), { target: list, swap: "innerHTML" });
    } else if (window.dbRepaintHistory && window.dbRepaintHistory()) {
      // A reading or a sensor change of the History (history_days.js).
    } else if (document.querySelector("[data-menu-study]")) {
      window.htmx.ajax("GET", "/menu", { target: "#main_content", swap: "innerHTML" });
    }
  }

  document.body.addEventListener("studyLogChanged", function (event) {
    var detail = event && event.detail ? event.detail : {};
    var modal = detail.modal ? document.getElementById(detail.modal) : null;

    function finish() {
      if (modal && window.dbCloseModal) window.dbCloseModal(detail.modal);
      if (modal && detail.modal.indexOf("study_log_new_") === 0) {
        var form = modal.querySelector("form");
        if (form) form.reset();
        var error = document.getElementById(detail.modal + "_error");
        if (error) error.innerHTML = "";
      }
      if (detail.notice && window.dbShowAppNotice) window.dbShowAppNotice(detail.notice);
      // A finger check taken from the open alarm clock (alarm_clock.js): the
      // clock stays, with its answers, and only puts its light out; saving
      // the check-in repaints everything after.
      var finger = meter ? document.querySelector("dialog[open] [data-clock] [data-clock-finger]") : null;
      if (finger) {
        finger.dispatchEvent(new CustomEvent("dbFingerChecked", { bubbles: true }));
        return;
      }
      // The repaint replaces the pop-ups too: it waits for the fade-out.
      window.setTimeout(refresh, modal ? 220 : 0);
    }

    var meter = modal ? modal.querySelector("[data-glucometer]") : null;
    if (meter && window.dbGlucometerSaved) window.dbGlucometerSaved(meter, finish);
    else finish();
  });

  function openCheckInOnce() {
    var block = document.querySelector("[data-check-in-auto]");
    if (!block || !window.dbOpenModal) return;
    var day = block.getAttribute("data-check-in-day");
    try {
      if (window.localStorage.getItem(CHECK_IN_KEY) === day) return;
      window.localStorage.setItem(CHECK_IN_KEY, day);
    } catch (_) {
      // Storage blocked (private window): open it, at worst once per visit.
      if (window.__dbCheckInOpened === day) return;
      window.__dbCheckInOpened = day;
    }
    var modalId = block.getAttribute("data-check-in-auto");
    // Only this opening rings the clock (static/js/alarm_clock.js).
    var layer = document.getElementById(modalId);
    if (layer) layer.setAttribute("data-clock-ring", "");
    window.dbOpenModal(modalId);
  }

  document.addEventListener("DOMContentLoaded", openCheckInOnce);
  document.body.addEventListener("htmx:afterSettle", openCheckInOnce);
  openCheckInOnce();
})();
