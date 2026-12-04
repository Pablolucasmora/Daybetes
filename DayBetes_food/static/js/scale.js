// The weight scale pop-up (frontend_conventions.md §9.20). Presentation only:
// - The display repaints what the form holds, with the glucometer's digits
//   (window.dbLcd, static/js/glucometer.js). The weight, the time and the date
//   are real inputs laid over their part of the display, transparent.
// - ☰ (the left foot pad) unfolds the last weights between the electrode bar
//   and the scale; tapping it again folds them. A weight of the list comes
//   back on the scale to correct it (the server swaps the layer); closing the
//   pop-up then brings the new scale back (`data-scale-restore`).
// - A new weight takes the current time each time the pop-up opens, and the
//   weight takes the focus once it has faded in (the keyboard comes up).
(function () {
  if (window.__dbScaleReady) return;
  window.__dbScaleReady = true;
  var FOCUS_MS = 260;

  function setDrawer(sheet, open) {
    var drawer = sheet.querySelector("[data-scale-drawer]");
    if (!drawer) return;
    drawer.toggleAttribute("data-open", open);
    drawer.inert = !open;
  }

  function setUp(sheet) {
    if (sheet.__dbReady || !window.dbLcd) return;
    sheet.__dbReady = true;
    var lcd = window.dbLcd;
    var map = JSON.parse(sheet.getAttribute("data-lcd-digits") || "{}");
    var input = sheet.querySelector("[data-scale-input]");
    var hour = sheet.querySelector("[data-lcd-hour]");
    var day = sheet.querySelector("[data-lcd-day]");
    var save = sheet.querySelector("[data-scale-save]");
    var history = sheet.querySelector("[data-scale-history]");
    var dialog = sheet.closest("dialog");
    var editing = !!sheet.querySelector(".scale_badge");

    function paintValue() {
      var raw = input.value.replace(",", ".").replace(/[^\d.]/g, "");
      var parts = raw.split(".");
      var whole = parts[0].slice(0, 3);
      var text = parts.length > 1 ? whole + "." + parts[1].slice(0, 1) : whole;
      if (text !== input.value) input.value = text;
      lcd.paint(lcd.slotsOf(sheet, ".scale_whole"), whole || "---", map);
      lcd.paint(lcd.slotsOf(sheet, ".scale_decimal"), parts.length > 1 && parts[1] ? parts[1].slice(0, 1) : whole ? "0" : "-", map);
    }

    function paintMoment() {
      var time = /^\d{2}:\d{2}$/.test(hour.value) ? hour.value : "";
      var timeSlots = lcd.slotsOf(sheet, ".lcd_time");
      lcd.paint(timeSlots.slice(0, 2), time ? String(parseInt(time.slice(0, 2), 10)) : "--", map);
      lcd.paint(timeSlots.slice(2), time ? time.slice(3) : "--", map);
      var parts = /^\d{4}-\d{2}-\d{2}$/.test(day.value) ? day.value.split("-") : null;
      lcd.paint(lcd.slotsOf(sheet, ".lcd_date"), parts ? parseInt(parts[2], 10) + "-" + parseInt(parts[1], 10) : "--", map);
    }

    input.addEventListener("input", paintValue);
    input.addEventListener("focus", function () {
      window.setTimeout(function () {
        try {
          input.setSelectionRange(0, input.value.length);
        } catch (_) {
          input.select();
        }
      }, 0);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key !== "Enter") return;
      event.preventDefault();
      if (save) save.click();
    });
    hour.addEventListener("input", paintMoment);
    day.addEventListener("input", paintMoment);
    [hour, day].forEach(function (field) {
      field.addEventListener("click", function () {
        try {
          field.showPicker();
        } catch (_) {}
      });
    });

    // ☰: open, the list is fetched again and unfolds; open already, it folds.
    if (history) {
      history.addEventListener("htmx:confirm", function (event) {
        var drawer = sheet.querySelector("[data-scale-drawer]");
        if (!drawer || !drawer.hasAttribute("data-open")) return;
        event.preventDefault();
        setDrawer(sheet, false);
      });
      history.addEventListener("htmx:afterRequest", function (event) {
        if (event.detail.successful) setDrawer(sheet, true);
      });
    }
    // A weight of the list: the list folds while the scale with it is asked
    // for (its swap waits for the fold, `swap:320ms`, components/scale.py).
    sheet.addEventListener("click", function (event) {
      if (event.target.closest("[data-scale-pick]")) setDrawer(sheet, false);
    });
    if (save) {
      save.addEventListener("click", function () {
        var typing = document.activeElement;
        if (typing && sheet.contains(typing) && typing.type === "text") typing.blur();
      });
    }

    if (dialog && !dialog.__dbScale) {
      dialog.__dbScale = true;
      dialog.addEventListener("dbModalOpened", function () {
        var current = dialog.querySelector("[data-scale]");
        if (!current || current.querySelector(".scale_badge")) return;
        var now = new Date();
        var h = current.querySelector("[data-lcd-hour]");
        var d = current.querySelector("[data-lcd-day]");
        h.value = lcd.pad(now.getHours()) + ":" + lcd.pad(now.getMinutes());
        d.value = now.getFullYear() + "-" + lcd.pad(now.getMonth() + 1) + "-" + lcd.pad(now.getDate());
        h.dispatchEvent(new Event("input"));
        setDrawer(current, false);
      });
      // After the pop-up's fade, the weight takes the focus (the keyboard).
      dialog.addEventListener("dbModalOpened", function () {
        var current = dialog.querySelector("[data-scale-input]");
        if (current) lcd.focusValue(dialog, current, FOCUS_MS);
      });
      // A weight corrected (or left) on the scale: the new one comes back.
      dialog.addEventListener("close", function () {
        var layer = dialog.querySelector("[data-scale-layer]");
        var restore = dialog.getAttribute("data-scale-restore");
        if (layer && restore && layer.querySelector(".scale_badge") && window.htmx) {
          window.htmx.ajax("GET", restore, { target: layer, swap: "outerHTML" });
        } else if (layer) {
          var current = layer.querySelector("[data-scale]");
          if (current) setDrawer(current, false);
        }
      });
    }
    if (editing) setDrawer(sheet, false);
    paintValue();
    paintMoment();
  }

  function scan() {
    document.querySelectorAll("[data-scale]").forEach(setUp);
  }

  document.addEventListener("DOMContentLoaded", scan);
  document.body.addEventListener("htmx:afterSettle", scan);
  document.body.addEventListener("htmx:historyRestore", scan);
  scan();
})();
