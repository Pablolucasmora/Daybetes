// Min / Time switch of an offset with nothing stored yet (frontend_conventions.md §7.3).
// With a value the switch posts and the server repaints the card in the other form.
// With none there is nothing to save, so the switch only swaps the visible field
// here and the browser remembers the choice, so a repaint or a reload keeps it.
(function () {
  if (window.__dbCartOffsetBootstrapped) return;
  window.__dbCartOffsetBootstrapped = true;

  function storageKey(controlId) {
    return "offset_view_" + controlId;
  }

  function show(control, mode, focus) {
    var id = control.id;
    var minutes = document.getElementById(id + "_minutes");
    var time = document.getElementById(id + "_time");
    var unit = document.getElementById(id + "_unit");
    var button = control.querySelector("[data-offset-switch]");
    if (!minutes || !time) return;
    var isTime = mode === "time";
    control.dataset.mode = isTime ? "time" : "minutes";
    minutes.classList.toggle("hidden", isTime);
    time.classList.toggle("hidden", !isTime);
    if (unit) unit.textContent = isTime ? "" : "min";
    // The button names the form it switches to.
    if (button) button.textContent = isTime ? "Min" : "Time";
    if (focus) (isTime ? time : minutes).focus();
  }

  window.dbOffsetToggle = function (controlId) {
    var control = document.getElementById(controlId);
    if (!control) return;
    var next = control.dataset.mode === "time" ? "minutes" : "time";
    show(control, next, true);
    try {
      if (next === "time") window.localStorage.setItem(storageKey(controlId), "time");
      else window.localStorage.removeItem(storageKey(controlId));
    } catch (_) {
      // localStorage blocked (private window, disabled data): the switch still works.
    }
  };

  function restore() {
    document.querySelectorAll("[data-offset-local]").forEach(function (control) {
      var saved = null;
      try { saved = window.localStorage.getItem(storageKey(control.id)); } catch (_) {}
      if (saved === "time" && control.dataset.mode !== "time") show(control, "time", false);
    });
  }

  function bind() {
    restore();
    document.body.addEventListener("htmx:afterSwap", restore);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
})();
