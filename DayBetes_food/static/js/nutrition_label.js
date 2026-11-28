// The nutrition label of the create pages (frontend_conventions.md §9.1).
// Presentation only: the one field posted is the smart-macros text, which the
// server parses (measurement §5.4). Its two ways of filling it:
// - Fields: each value on its line; they are written into the text as
//   "<number> <macro>" pairs, the grammar of smart_macros.js.
// - Type it: the text is typed at once and the label reads it back, read-only.
// The last way used is the user's default (users.label_mode). The inline
// selects and the still tap are static/js/inline_fields.js.
(function () {
  if (window.__dbNutritionLabelReady) {
    if (typeof window.dbNutritionLabelInitAll === "function") window.dbNutritionLabelInitAll();
    return;
  }
  window.__dbNutritionLabelReady = true;

  // One word per field that parse_smart_macros understands (domain/nutrition.py).
  var WORDS = {
    calories_100g: "kcal",
    carbs_100g: "hc",
    sugars_100g: "az",
    fiber_100g: "fibra",
    proteins_100g: "prot",
    fats_100g: "grasas",
    saturated_100g: "sat"
  };
  var NUMBER = /^[0-9]+(?:[.,][0-9]+)?$/;
  var TAB_ON = ["bg-control", "text-ink"];
  var TAB_OFF = ["text-gray-600"];

  // The way the user fills the label by default is theirs (users.label_mode,
  // frontend §9.1): the page draws it, and a change is kept on the server.
  function defaultMode(label) {
    return label.dataset.modeDefault === "type" ? "type" : "fields";
  }

  function storeMode(label, mode) {
    document.querySelectorAll("[data-nutrition-label]").forEach(function (other) {
      other.dataset.modeDefault = mode;
    });
    if (!window.htmx) return;
    window.htmx.ajax("POST", "/food/label_mode", { source: label, values: { mode: mode }, swap: "none" });
  }

  function partsOf(label) {
    return {
      raw: label.querySelector("[data-label-raw]"),
      typeBox: label.querySelector("[data-label-type-box]"),
      error: label.querySelector("[data-label-error]"),
      cells: Array.prototype.slice.call(label.querySelectorAll("[data-label-macro]")),
      tabs: Array.prototype.slice.call(label.querySelectorAll("[data-label-mode]"))
    };
  }

  function showError(label, message) {
    var error = partsOf(label).error;
    if (!error) return;
    error.textContent = message || "";
    error.classList.toggle("hidden", !message);
  }

  // Fields -> text. A value that is not a number is marked and not written.
  function compose(label) {
    var parts = partsOf(label);
    var pairs = [];
    var wrong = false;
    parts.cells.forEach(function (cell) {
      var value = String(cell.value || "").trim();
      var bad = !!value && !NUMBER.test(value);
      cell.setAttribute("aria-invalid", bad ? "true" : "false");
      cell.classList.toggle("text-danger", bad);
      if (bad) wrong = true;
      if (value && !bad) pairs.push(value + " " + WORDS[cell.dataset.labelMacro]);
    });
    if (parts.raw) parts.raw.value = pairs.join(" ");
    showError(label, wrong ? "Write only numbers on the label, e.g. 4.5." : "");
  }

  // Text -> fields, with the same parser as the preview of smart macros.
  function fill(label) {
    var parts = partsOf(label);
    if (!parts.raw || typeof window.dbSmartMacrosParse !== "function") return;
    var parsed = window.dbSmartMacrosParse(parts.raw.value || "");
    showError(label, parsed.error);
    if (parsed.error) return;
    parts.cells.forEach(function (cell) {
      var value = parsed.values[cell.dataset.labelMacro];
      cell.value = value === null || value === undefined ? "" : String(value);
      cell.setAttribute("aria-invalid", "false");
      cell.classList.remove("text-danger");
    });
  }

  function setMode(label, mode, remember) {
    var parts = partsOf(label);
    var typing = mode === "type";
    if (!typing && label.dataset.mode === "type") fill(label);
    label.dataset.mode = mode;
    if (parts.typeBox) parts.typeBox.classList.toggle("hidden", !typing);
    parts.cells.forEach(function (cell) {
      cell.readOnly = typing;
      cell.tabIndex = typing ? -1 : 0;
    });
    parts.tabs.forEach(function (tab) {
      var on = tab.dataset.labelMode === mode;
      tab.setAttribute("aria-checked", on ? "true" : "false");
      TAB_ON.forEach(function (name) { tab.classList.toggle(name, on); });
      TAB_OFF.forEach(function (name) { tab.classList.toggle(name, !on); });
    });
    if (remember && mode !== defaultMode(label)) storeMode(label, mode);
  }

  // A draft (form_drafts.js) may bring the text back after the label was
  // drawn: the empty fields are filled from it.
  function resync(label) {
    var parts = partsOf(label);
    if (!parts.raw) return;
    var empty = parts.cells.every(function (cell) { return !String(cell.value || "").trim(); });
    if (String(parts.raw.value || "").trim() && empty) fill(label);
  }

  function bindLabel(label) {
    if (label.dataset.labelBound === "1") return;
    label.dataset.labelBound = "1";
    var parts = partsOf(label);
    // On the label, before the form: the draft saved on `input` reads the
    // text already written.
    label.addEventListener("input", function (event) {
      if (event.target.hasAttribute("data-label-macro")) compose(label);
      else if (event.target.hasAttribute("data-label-raw")) fill(label);
    });
    parts.tabs.forEach(function (tab) {
      function choose() {
        setMode(label, tab.dataset.labelMode, true);
        if (tab.dataset.labelMode === "type" && parts.raw) parts.raw.focus();
      }
      tab.addEventListener("click", choose);
      tab.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          choose();
        }
      });
    });
    if (parts.raw && String(parts.raw.value || "").trim()) fill(label);
    else compose(label);
    setMode(label, defaultMode(label), false);
  }

  function initAll() {
    document.querySelectorAll("[data-nutrition-label]").forEach(function (label) {
      bindLabel(label);
      resync(label);
    });
  }
  window.dbNutritionLabelInitAll = initAll;

  function start() {
    initAll();
    // After the drafts of the form are restored (same tick or the next).
    setTimeout(initAll, 0);
    document.body.addEventListener("htmx:afterSettle", function () {
      initAll();
      setTimeout(initAll, 0);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
