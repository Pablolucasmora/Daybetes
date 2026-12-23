// Fields written as text, shared by the food forms and the cart
// (frontend_conventions.md §9.1, §9.5):
// - an inline choice ("by eye ⌄") is a visible text over an invisible native
//   select; the text follows what the select says;
// - a tap on one of these fields focuses it where it is: the page does not
//   scroll it up above the keyboard.
(function () {
  if (window.__dbInlineFieldsReady) {
    if (typeof window.dbInlineFieldsSync === "function") window.dbInlineFieldsSync();
    return;
  }
  window.__dbInlineFieldsReady = true;

  function syncPick(select) {
    var holder = select.parentNode;
    var text = holder ? holder.querySelector("[data-inline-select-text]") : null;
    if (!text) return;
    var option = select.options[select.selectedIndex];
    var chosen = select.value !== "" && !!option;
    // An option may say itself shorter in the row (the cart's unit: "serving").
    var said = option ? option.getAttribute("data-short-text") || option.text : "";
    text.textContent = chosen ? said : text.dataset.emptyText || said;
    if (text.hasAttribute("data-keep-style")) return;
    text.classList.toggle("text-ink", chosen);
    text.classList.toggle("font-semibold", chosen);
    text.classList.toggle("text-muted", !chosen);
    text.classList.toggle("font-medium", !chosen);
  }

  function syncAll() {
    document.querySelectorAll("select[data-inline-select]").forEach(syncPick);
  }
  window.dbInlineFieldsSync = syncAll;
  window.dbInlineSelectSync = syncPick;

  document.addEventListener("change", function (event) {
    if (event.target && event.target.matches && event.target.matches("select[data-inline-select]")) {
      syncPick(event.target);
      // One that saves itself is redrawn with its card, and htmx gives the
      // focus back to the new select with the same id: on iOS, a focused select
      // opens its list again. Let go of it before the swap.
      if (event.target.hasAttribute("hx-post")) event.target.blur();
    }
  });

  // The tap's own focus is cancelled and given again without scrolling; a drag
  // is not a tap. If the browser still scrolls once the keyboard is up, the
  // position is put back.
  var FIELD = ".label_value, .inline_field, .inline_note, .quiet_number";
  var touchStart = null;

  var stillUntil = 0;

  function keepStill(y) {
    stillUntil = Date.now() + 600;
    function back() {
      if (Date.now() >= stillUntil) return;
      if (Math.abs(window.scrollY - y) > 1) window.scrollTo({ top: y, behavior: "auto" });
      if (Date.now() < stillUntil) requestAnimationFrame(back);
    }
    requestAnimationFrame(back);
  }

  document.addEventListener("touchstart", function (event) {
    var touch = event.touches && event.touches[0];
    touchStart = touch ? { x: touch.clientX, y: touch.clientY } : null;
  }, { passive: true });

  // The finger scrolls: the page is theirs, not held in place any more.
  document.addEventListener("touchmove", function () {
    stillUntil = 0;
  }, { passive: true });

  document.addEventListener("touchend", function (event) {
    var field = event.target && event.target.closest ? event.target.closest(FIELD) : null;
    if (!field || field.readOnly || document.activeElement === field || !touchStart) return;
    var touch = event.changedTouches && event.changedTouches[0];
    if (touch && Math.abs(touch.clientX - touchStart.x) + Math.abs(touch.clientY - touchStart.y) > 10) return;
    event.preventDefault();
    var y = window.scrollY;
    field.focus({ preventScroll: true });
    if (typeof field.select === "function" && !field.matches(".inline_note")) field.select();
    keepStill(y);
  }, { passive: false });

  function start() {
    syncAll();
    setTimeout(syncAll, 0);
    document.body.addEventListener("htmx:afterSettle", function () {
      syncAll();
      setTimeout(syncAll, 0);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
