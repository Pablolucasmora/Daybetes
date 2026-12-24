// Changing the unit of an amount keeps the food and rewrites the number
// (frontend_conventions.md §9.6): 1 serving of 40 g becomes 40 g, not 1 g.
// For the selects marked with data-amount-convert, each option with its grams in
// data-factor. Presentation only: the server converts what is sent by itself
// (code_conventions.md §7.13).
(function () {
  if (window.__dbAmountUnitBootstrapped) return;
  window.__dbAmountUnitBootstrapped = true;

  // The number is written with a step no larger than this, so what is saved is
  // at most half of it away from what was there.
  var STEP_G = 0.5;
  // select -> {factor, grams, text}: the unit before the change and, after one,
  // the exact grams, so going back and forth does not add up rounding.
  var states = new WeakMap();

  function factorOf(option) {
    var value = option ? parseFloat(option.getAttribute("data-factor") || "") : NaN;
    return Number.isFinite(value) && value > 0 ? value : null;
  }

  function startingFactor(select) {
    for (var i = 0; i < select.options.length; i += 1) {
      if (select.options[i].defaultSelected) return factorOf(select.options[i]);
    }
    return factorOf(select.options[0]);
  }

  function write(amount, factor) {
    var digits = Math.min(4, Math.max(1, Math.ceil(Math.log10(factor / STEP_G))));
    return String(Number(amount.toFixed(digits)));
  }

  document.addEventListener("change", function (event) {
    var select = event.target;
    if (!select || !select.matches || !select.matches("select[data-amount-convert]")) return;
    var row = select.closest("[data-amount-row]");
    var input = row ? row.querySelector("input[name='amount_value']") : null;
    var state = states.get(select) || { factor: startingFactor(select) };
    var factor = factorOf(select.options[select.selectedIndex]);
    var typed = input ? input.value.trim().replace(",", ".") : "";
    var amount = typed === "" ? NaN : Number(typed);
    var next = { factor: factor };
    if (factor && state.factor && Number.isFinite(amount) && amount > 0) {
      // Untouched since the last change: from its exact grams.
      next.grams = state.text === input.value ? state.grams : amount * state.factor;
      next.text = write(next.grams / factor, factor);
      input.value = next.text;
    }
    states.set(select, next);
  }, true);
})();
