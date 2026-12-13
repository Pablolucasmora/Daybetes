// The morning check-in pop-up (frontend_conventions.md §9.22). Presentation only:
// - Each fader is a real range input; moving it sets its answer (a hidden
//   input) and the word under it. An untouched fader has no answer, and a
//   tap on its knob, without moving it, takes the answer away again.
// - The switch sets `symptoms` (yes / no); NOTE unfolds the note.
// - The display shows the current time and the morning chosen (the date
//   input laid over it opens the picker), with the glucometer's digits.
// - When it opens by itself in the morning (the menu marks its layer with
//   `data-clock-ring`, static/js/study_log.js), the clock rings: it shakes on
//   its legs for a moment, the bells more. Opened by hand it does not. Not
//   with reduced motion (§10).
(function () {
  if (window.__dbClockReady) return;
  window.__dbClockReady = true;

  var RING_MS = 1200;

  function reduced() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function setUp(clock) {
    if (clock.__dbReady || !window.dbLcd) return;
    clock.__dbReady = true;
    var lcd = window.dbLcd;
    var map = JSON.parse(clock.getAttribute("data-lcd-digits") || "{}");
    var form = clock.closest("form");
    var dialog = clock.closest("dialog");
    var day = clock.querySelector("[data-lcd-day]");
    var symptoms = clock.querySelector("[data-clock-symptoms]");
    var symptomsAnswer = clock.querySelector("[data-clock-symptoms-answer]");
    var noteBox = clock.querySelector("[data-clock-note]");
    var noteToggle = clock.querySelector("[data-clock-note-toggle]");

    function paintFader(fader) {
      var input = fader.querySelector("[data-clock-fader]");
      var answer = fader.querySelector("[data-clock-answer]");
      var word = fader.querySelector("[data-clock-word]");
      var words = JSON.parse(fader.getAttribute("data-words") || "[]");
      var touched = answer.value !== "";
      fader.toggleAttribute("data-touched", touched);
      word.textContent = touched ? words[parseInt(answer.value, 10)] : "—";
      if (touched) input.value = answer.value;
    }

    function paintTime() {
      var now = new Date();
      var slots = lcd.slotsOf(clock, ".clock_time");
      lcd.paint(slots.slice(0, 2), String(now.getHours()), map);
      lcd.paint(slots.slice(2), lcd.pad(now.getMinutes()), map);
    }

    function paintDay() {
      var parts = /^\d{4}-\d{2}-\d{2}$/.test(day.value) ? day.value.split("-") : null;
      lcd.paint(lcd.slotsOf(clock, ".lcd_date"), parts ? parseInt(parts[2], 10) + "-" + parseInt(parts[1], 10) : "--", map);
    }

    function noteOpen() {
      return noteBox.hasAttribute("data-open");
    }

    function paintNote() {
      var field = noteBox.querySelector("textarea");
      noteToggle.textContent = noteOpen() ? "NOTE −" : field.value.trim() ? "NOTE ·" : "NOTE +";
    }

    function setNote(open) {
      noteBox.toggleAttribute("data-open", open);
      noteBox.inert = !open;
      paintNote();
    }

    function paintAll() {
      clock.querySelectorAll(".clock_fader").forEach(paintFader);
      symptoms.checked = symptomsAnswer.value === "yes";
      paintTime();
      paintDay();
      setNote(!!noteBox.querySelector("textarea").value.trim());
    }

    clock.querySelectorAll(".clock_fader").forEach(function (fader) {
      var input = fader.querySelector("[data-clock-fader]");
      var answer = fader.querySelector("[data-clock-answer]");
      // A tap that does not move it (on the knob) clears it: back to no
      // answer, for a fader moved by mistake. A drag or a tap elsewhere on
      // the track answers.
      var before = null;
      var moved = false;
      input.addEventListener("pointerdown", function () {
        before = answer.value;
        moved = false;
      });
      input.addEventListener("input", function () {
        moved = true;
        answer.value = input.value;
        paintFader(fader);
      });
      input.addEventListener("pointerup", function () {
        if (before !== null && before !== "" && !moved && answer.value === before) {
          answer.value = "";
          input.value = "2";
          paintFader(fader);
        }
        before = null;
      });
    });
    symptoms.addEventListener("change", function () {
      symptomsAnswer.value = symptoms.checked ? "yes" : "no";
    });
    day.addEventListener("input", paintDay);
    day.addEventListener("click", function () {
      try {
        day.showPicker();
      } catch (_) {}
    });
    noteToggle.addEventListener("click", function () {
      var open = !noteOpen();
      setNote(open);
      if (open) noteBox.querySelector("textarea").focus({ preventScroll: true });
    });
    noteBox.addEventListener("input", paintNote);
    if (form) {
      form.addEventListener("reset", function () {
        window.setTimeout(paintAll, 0);
      });
    }

    function ring() {
      if (reduced()) return;
      clock.removeAttribute("data-ringing");
      void clock.offsetWidth;
      clock.setAttribute("data-ringing", "");
      window.clearTimeout(clock.__dbRing);
      clock.__dbRing = window.setTimeout(function () {
        clock.removeAttribute("data-ringing");
      }, RING_MS);
    }

    if (dialog) {
      dialog.addEventListener("dbModalOpened", function (event) {
        paintTime();
        var layer = event.target;
        if (layer && layer.hasAttribute && layer.hasAttribute("data-clock-ring")) {
          layer.removeAttribute("data-clock-ring");
          ring();
        }
      });
    }
    paintAll();
  }

  function scan() {
    document.querySelectorAll("[data-clock]").forEach(setUp);
  }

  document.addEventListener("DOMContentLoaded", scan);
  document.body.addEventListener("htmx:afterSettle", scan);
  document.body.addEventListener("htmx:historyRestore", scan);
  scan();
})();
