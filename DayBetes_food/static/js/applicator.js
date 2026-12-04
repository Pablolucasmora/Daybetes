// The sensor change pop-up (frontend_conventions.md §9.23). Presentation only:
// - The display repaints the time and the day it went on (real inputs laid
//   over it), with the glucometer's digits (window.dbLcd).
// - An arm is chosen by tapping it (a radio input); the place on its back
//   shows dotted.
// - ✓ plays the applicator pressing the sensor onto that arm from the side,
//   then sends the form (the button's htmx trigger is `applied`). Without an
//   arm, or with reduced motion, it sends at once.
// - A new one takes the current time each time the pop-up opens.
(function () {
  if (window.__dbApplicatorReady) return;
  window.__dbApplicatorReady = true;

  var APPLY_MS = 850;

  function reduced() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function setUp(box) {
    if (box.__dbReady || !window.dbLcd) return;
    box.__dbReady = true;
    var lcd = window.dbLcd;
    var map = JSON.parse(box.getAttribute("data-lcd-digits") || "{}");
    var hour = box.querySelector("[data-lcd-hour]");
    var day = box.querySelector("[data-lcd-day]");
    var save = box.querySelector("[data-applicator-save]");
    var dialog = box.closest("dialog");
    var form = box.closest("form");
    var editing = box.hasAttribute("data-editing");

    function paintMoment() {
      var time = /^\d{2}:\d{2}$/.test(hour.value) ? hour.value : "";
      var slots = lcd.slotsOf(box, ".lcd_time");
      lcd.paint(slots.slice(0, 2), time ? String(parseInt(time.slice(0, 2), 10)) : "--", map);
      lcd.paint(slots.slice(2), time ? time.slice(3) : "--", map);
      var parts = /^\d{4}-\d{2}-\d{2}$/.test(day.value) ? day.value.split("-") : null;
      lcd.paint(lcd.slotsOf(box, ".lcd_date"), parts ? parseInt(parts[2], 10) + "-" + parseInt(parts[1], 10) : "--", map);
    }

    function chosen() {
      return box.querySelector("[data-applicator-arm]:checked");
    }

    // The sensor shows on the arm once it is on it: a correction from the
    // start, a new one after the animation.
    function reset() {
      box.removeAttribute("data-applying");
      box.toggleAttribute("data-placed", editing);
    }

    hour.addEventListener("input", paintMoment);
    day.addEventListener("input", paintMoment);
    [hour, day].forEach(function (field) {
      field.addEventListener("click", function () {
        try {
          field.showPicker();
        } catch (_) {}
      });
    });
    box.addEventListener("change", function (event) {
      if (event.target.matches("[data-applicator-arm]") && !editing) box.removeAttribute("data-placed");
    });

    save.addEventListener("click", function () {
      if (box.hasAttribute("data-applying")) return;
      if (!chosen() || reduced()) {
        window.htmx.trigger(save, "applied");
        return;
      }
      box.removeAttribute("data-placed");
      void box.offsetWidth;
      box.setAttribute("data-applying", "");
      window.setTimeout(function () {
        box.removeAttribute("data-applying");
        box.setAttribute("data-placed", "");
        window.htmx.trigger(save, "applied");
      }, APPLY_MS);
    });

    if (form) {
      form.addEventListener("reset", function () {
        window.setTimeout(function () {
          reset();
          paintMoment();
        }, 0);
      });
    }
    if (dialog) {
      dialog.addEventListener("dbModalOpened", function () {
        reset();
        if (editing) return;
        var now = new Date();
        hour.value = lcd.pad(now.getHours()) + ":" + lcd.pad(now.getMinutes());
        day.value = now.getFullYear() + "-" + lcd.pad(now.getMonth() + 1) + "-" + lcd.pad(now.getDate());
        paintMoment();
      });
    }
    reset();
    paintMoment();
  }

  // `+` of the brands unfolds the way to add one or delete one. Listened to
  // on the way down: the pop-up's form stops clicks from bubbling.
  document.addEventListener("click", function (event) {
    var toggle = event.target.closest("[data-applicator-manage]");
    if (!toggle) return;
    var brands = toggle.closest("[data-applicator-brands]");
    var open = !brands.hasAttribute("data-managing");
    brands.toggleAttribute("data-managing", open);
    var plus = brands.querySelector(".applicator_chip_add");
    plus.textContent = open ? "\u2212" : "+";
    plus.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      var name = brands.querySelector("[name=brand_name]");
      if (name) name.focus({ preventScroll: true });
    }
  }, true);
  // Added: the form folds back before the new chips come (the swap waits
  // for it, `swap:240ms`). An error keeps it open (the answer is managing).
  document.body.addEventListener("htmx:beforeSwap", function (event) {
    var brands = event.detail.target;
    if (!brands || !brands.matches || !brands.matches("[data-applicator-brands][data-managing]")) return;
    if (/data-managing/.test(event.detail.serverResponse || "")) return;
    brands.removeAttribute("data-managing");
    var plus = brands.querySelector(".applicator_chip_add");
    if (plus) {
      plus.textContent = "+";
      plus.setAttribute("aria-expanded", "false");
    }
  });
  // Enter in the new brand adds it.
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" || !event.target.closest(".applicator_brand_form")) return;
    event.preventDefault();
    var add = event.target.closest(".applicator_brand_form").querySelector(".applicator_brand_add");
    if (add) add.click();
  });

  function scan() {
    document.querySelectorAll("[data-applicator]").forEach(setUp);
  }

  document.addEventListener("DOMContentLoaded", scan);
  document.body.addEventListener("htmx:afterSettle", scan);
  document.body.addEventListener("htmx:historyRestore", scan);
  scan();
})();
