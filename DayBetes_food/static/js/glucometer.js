// The glucometer pop-up (frontend_conventions.md §9.19). Presentation only:
// - The LCD repaints what the form holds. The value, the time and the date are
//   real inputs laid over their part of the screen, transparent, so a tap types
//   or opens the phone's own picker; tapping the value selects it, so typing
//   replaces it. The reason steps on a tap and lives in a hidden input; NOTE
//   unfolds the note inside the screen. The digit map and the reasons come
//   from the meter (`data-lcd-digits`, `data-lcd-reasons`), so they are
//   defined once, in components/glucometer.py.
// - Opening it (`dbModalOpened`, static/js/modal.js): a new reading takes the
//   current time, the strip, shown whole under the meter, slides in and,
//   once it is in, the value takes the focus, so the keyboard comes up.
// - ✓ sends the reading at once; meanwhile the blood fills the strip's tip.
//   When it is saved (`studyLogChanged`, static/js/study_log.js calls
//   `dbGlucometerSaved`), the screen blinks and the strip slides out, whole,
//   before the pop-up closes. An error takes the blood back.
// - With the phone keyboard open, ✓ closes it first and the strip waits for it
//   to be down: the page moving under the keyboard made the strip look as if
//   it went out, in and out again.
// - The motion is the exception of §10: it never holds the request, and with
//   reduced motion it does not run.
(function () {
  if (window.__dbGlucometerReady) return;
  window.__dbGlucometerReady = true;

  var BLEED_MS = 180;
  var BLINK_MS = 120;
  var SLIDE_MS = 260;
  var FADE_MS = 150;
  var KEYBOARD_MS = 600;
  // The value takes the focus (and the phone its keyboard) once the strip is
  // in: it fades in, waits and slides (stripIn), so the page does not move
  // under the keyboard while it does.
  var FOCUS_MS = FADE_MS + 60 + SLIDE_MS + 80;

  function reduced() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function pad(number) {
    return (number < 10 ? "0" : "") + number;
  }

  function paint(slots, text, map) {
    text = text.slice(-slots.length);
    while (text.length < slots.length) text = " " + text;
    slots.forEach(function (slot, index) {
      var lit = map[text.charAt(index)] || "";
      slot.querySelectorAll("[data-seg]").forEach(function (segment) {
        segment.toggleAttribute("data-on", lit.indexOf(segment.getAttribute("data-seg")) !== -1);
      });
    });
  }

  function slotsOf(meter, selector) {
    var box = meter.querySelector(selector);
    return box ? Array.prototype.slice.call(box.querySelectorAll("[data-lcd-slot]")) : [];
  }

  // The strip: "out" is whole and visible under the meter, "in" is inside its
  // port (input.css, .meter_strip[data-state]).
  function setStrip(meter, state) {
    var strip = meter.querySelector("[data-meter-strip]");
    if (strip) strip.setAttribute("data-state", state);
  }

  function stripIn(meter) {
    meter.removeAttribute("data-bled");
    if (reduced()) {
      setStrip(meter, "in");
      return;
    }
    // Straight to "hidden", with no slide, then it fades in whole, out of the
    // meter, and only then goes in.
    var strip = meter.querySelector("[data-meter-strip]");
    if (strip) strip.style.transition = "none";
    setStrip(meter, "hidden");
    void meter.offsetWidth;
    if (strip) strip.style.transition = "";
    setStrip(meter, "out");
    window.setTimeout(function () {
      setStrip(meter, "in");
    }, FADE_MS + 60);
  }

  // Shared with the scale (static/js/scale.js), which paints its display the
  // same way.
  // Puts the cursor on the value `wait` ms after a pop-up opened, if it is
  // still open and nothing else took the focus meanwhile. A phone shows its
  // keyboard; iOS only does when the focus comes from a tap, so there it
  // stays down until the value is tapped.
  function focusValue(dialog, input, wait) {
    window.setTimeout(function () {
      if (!dialog.open || !input.isConnected) return;
      var current = document.activeElement;
      if (current && current !== document.body && dialog.contains(current) && current.tagName !== "FORM") return;
      input.focus({ preventScroll: true });
    }, wait);
  }

  window.dbLcd = { paint: paint, slotsOf: slotsOf, pad: pad, focusValue: focusValue };

  function setUp(meter) {
    if (meter.__dbReady) return;
    meter.__dbReady = true;
    var map = JSON.parse(meter.getAttribute("data-lcd-digits") || "{}");
    var reasons = JSON.parse(meter.getAttribute("data-lcd-reasons") || "[]");
    var form = meter.closest("form");
    var dialog = meter.closest("dialog");
    var input = meter.querySelector("[data-lcd-input]");
    var reasonInput = meter.querySelector("[data-lcd-reason-input]");
    var reasonText = meter.querySelector("[data-lcd-reason]");
    var hour = meter.querySelector("[data-lcd-hour]");
    var day = meter.querySelector("[data-lcd-day]");
    var noteToggle = meter.querySelector("[data-meter-note-toggle]");
    var noteBox = form ? form.querySelector("[data-meter-note]") : null;
    var save = meter.querySelector("[data-meter-save]");
    var history = meter.querySelector("[aria-label=Readings]");

    // ☰ on the readings page itself only closes the meter: going there again
    // would push the same page twice into the history.
    if (history) {
      history.addEventListener("htmx:confirm", function (event) {
        if (!document.querySelector("[data-glucometer-log]")) return;
        event.preventDefault();
        var layer = dialog && dialog.querySelector("[id]");
        if (layer && window.dbCloseModal) window.dbCloseModal(layer.id);
      });
    }

    function paintValue() {
      var digits = input.value.replace(/\D/g, "").slice(0, 3);
      if (digits !== input.value) input.value = digits;
      paint(slotsOf(meter, ".lcd_value"), digits || "---", map);
    }

    function paintMoment() {
      var time = /^\d{2}:\d{2}$/.test(hour.value) ? hour.value : "";
      var timeSlots = slotsOf(meter, ".lcd_time");
      paint(timeSlots.slice(0, 2), time ? String(parseInt(time.slice(0, 2), 10)) : "--", map);
      paint(timeSlots.slice(2), time ? time.slice(3) : "--", map);
      var parts = /^\d{4}-\d{2}-\d{2}$/.test(day.value) ? day.value.split("-") : null;
      paint(slotsOf(meter, ".lcd_date"), parts ? parseInt(parts[2], 10) + "-" + parseInt(parts[1], 10) : "--", map);
    }

    function paintReason() {
      var index = 0;
      reasons.forEach(function (reason, i) {
        if (reason[0] === reasonInput.value) index = i;
      });
      reasonText.textContent = reasons[index][1];
      reasonText.classList.toggle("lcd_dim", !reasons[index][0]);
    }

    function noteField() {
      return noteBox ? noteBox.querySelector("textarea") : null;
    }

    function noteOpen() {
      return !!noteBox && noteBox.hasAttribute("data-open");
    }

    function setNote(open) {
      if (!noteBox) return;
      noteBox.toggleAttribute("data-open", open);
      noteBox.inert = !open;
    }

    function paintNote() {
      var note = noteField();
      noteToggle.textContent = noteOpen() ? "NOTE −" : note && note.value.trim() ? "NOTE ·" : "NOTE +";
    }

    function paintAll() {
      paintValue();
      paintMoment();
      paintReason();
      paintNote();
    }

    input.addEventListener("input", paintValue);
    // A tap on the value selects it (iOS needs it after the focus settles).
    input.addEventListener("focus", function () {
      window.setTimeout(function () {
        try {
          input.setSelectionRange(0, input.value.length);
        } catch (_) {
          input.select();
        }
      }, 0);
    });
    hour.addEventListener("input", paintMoment);
    day.addEventListener("input", paintMoment);
    // On a computer a click only focuses a field of the time; open the picker.
    [hour, day].forEach(function (field) {
      field.addEventListener("click", function () {
        try {
          field.showPicker();
        } catch (_) {}
      });
    });
    reasonText.addEventListener("click", function () {
      var index = 0;
      reasons.forEach(function (reason, i) {
        if (reason[0] === reasonInput.value) index = i;
      });
      reasonInput.value = reasons[(index + 1) % reasons.length][0];
      paintReason();
    });
    noteToggle.addEventListener("click", function () {
      if (!noteBox) return;
      var open = !noteOpen();
      setNote(open);
      var note = noteField();
      if (open && note) note.focus({ preventScroll: true });
      paintNote();
    });
    if (noteBox) noteBox.addEventListener("input", paintNote);
    // Enter on the phone keyboard saves, like ✓.
    input.addEventListener("keydown", function (event) {
      if (event.key !== "Enter") return;
      event.preventDefault();
      if (save) save.click();
    });

    // ✓: the blood fills the tip while the request goes; an error takes it back.
    if (save) {
      save.addEventListener("click", function () {
        var typing = document.activeElement;
        meter.__dbKeyboard = !!(typing && meter.contains(typing) && /^(text|textarea)$/.test(typing.type));
        if (meter.__dbKeyboard) typing.blur();
        if (!input.value) return;
        meter.__dbBledAt = Date.now();
        meter.setAttribute("data-bled", "");
      });
      save.addEventListener("htmx:afterRequest", function (event) {
        var failed = !event.detail.successful || !event.detail.xhr || event.detail.xhr.responseText.trim() !== "";
        if (failed) meter.removeAttribute("data-bled");
      });
    }

    if (dialog) {
      dialog.addEventListener("dbModalOpened", function () {
        if (dialog.hasAttribute("data-meter-new")) {
          var now = new Date();
          hour.value = pad(now.getHours()) + ":" + pad(now.getMinutes());
          day.value = now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate());
          var note = noteField();
          setNote(!!(note && note.value.trim()));
        }
        paintAll();
        stripIn(meter);
        focusValue(dialog, input, reduced() ? 0 : FOCUS_MS);
      });
      // A reset form (after a save) is repainted too.
      if (form) {
        form.addEventListener("reset", function () {
          window.setTimeout(function () {
            setNote(false);
            paintAll();
          }, 0);
        });
      }
      // Opened before this ran (a reading to correct, swapped in and opened
      // at once): its strip goes in now.
      if (dialog.open) {
        stripIn(meter);
        focusValue(dialog, input, reduced() ? 0 : FOCUS_MS);
      }
    }
    paintAll();
  }

  // Saved: once the blood has filled the tip, the screen blinks and the strip
  // slides out; then `done` closes the pop-up.
  window.dbGlucometerSaved = function (meter, done) {
    if (reduced()) {
      done();
      return;
    }
    meter.setAttribute("data-bled", "");
    var waited = Date.now() - (meter.__dbBledAt || 0);
    var wait = Math.max(0, BLEED_MS - waited);
    whenKeyboardDown(meter, wait, function () {
      var lcd = meter.querySelector("[data-lcd]");
      if (lcd) lcd.setAttribute("data-blink", "");
      window.setTimeout(function () {
        if (lcd) lcd.removeAttribute("data-blink");
        setStrip(meter, "out");
        window.setTimeout(function () {
          setStrip(meter, "hidden");
          window.setTimeout(done, FADE_MS);
        }, SLIDE_MS);
      }, BLINK_MS);
    });
  };

  // Runs `next` after `wait` ms and, if ✓ closed the keyboard, once it is
  // down: the visible area is the page's full height again, or KEYBOARD_MS
  // have passed since ✓.
  function whenKeyboardDown(meter, wait, next) {
    var since = meter.__dbBledAt || Date.now();
    var viewport = window.visualViewport;
    function check() {
      var down = !meter.__dbKeyboard || !viewport || viewport.height >= window.innerHeight - 2;
      if (down || Date.now() - since >= KEYBOARD_MS) {
        meter.__dbKeyboard = false;
        // One more frame, so the page has stopped moving.
        window.requestAnimationFrame(next);
        return;
      }
      window.setTimeout(check, 50);
    }
    window.setTimeout(check, wait);
  }

  function scan() {
    document.querySelectorAll("[data-glucometer]").forEach(setUp);
  }

  document.addEventListener("DOMContentLoaded", scan);
  document.body.addEventListener("htmx:afterSettle", scan);
  document.body.addEventListener("htmx:historyRestore", scan);
  scan();
})();
