// The morning check-in pop-up (frontend_conventions.md §9.22). Presentation only:
// - Each fader is a real range input; moving it sets its answer (a hidden
//   input) and the word under it. An untouched fader has no answer, and a
//   tap on its knob, without moving it, takes the answer away again.
// - LOGGED is a knob: each tap turns it to the next answer; anything but ALL
//   unfolds WHY?. WOKE is a switch (`woke` yes / no) that shows on the
//   display why it came on. NOTE unfolds the note.
// - Keys of a `data-clock-single` group answer one hidden input: one or none
//   pressed. NO… (or +) unfolds WHAT WAS DIFFERENT?; LATER… unfolds the date.
// - A context key (`data-clock-chip`) marked sends its hidden inputs (they
//   are disabled otherwise) and unfolds its own question under the keys.
//   Each row shows three keys. "Something else…" searches the rest
//   (`data-clock-spare`) in a list that floats over the clock, and adds new
//   words as ALL DAY or as A FEW HOURS: what is picked shows, lit, under the
//   field, with its question (an UNTIL for new words of a day too). Unmarked
//   there, it goes back to the list (new words are dropped).
// - A date stepper moves a day with − / +, never before its `data-min`;
//   NOT SURE leaves it empty. A new period's end goes into its key's input.
// - FINGER CHECK opens the glucometer over the clock with the reason
//   `morning`; once the reading is saved (`dbFingerChecked`, from
//   static/js/study_log.js) its light and the display's drop go out.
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
    var woke = clock.querySelector("[data-clock-woke]");
    var wokeAnswer = clock.querySelector("[data-clock-woke-answer]");
    var wakeLine = clock.querySelector("[data-clock-wake-line]");
    var sheet = clock.closest(".clock_sheet");
    var logDate = clock.getAttribute("data-log-date");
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
      woke.checked = wokeAnswer.value === "yes";
      paintWoke();
      clock.querySelectorAll("[data-clock-date]").forEach(paintDate);
      closeResults();
      var knob = clock.querySelector("[data-clock-knob]");
      if (knob) {
        var positions = JSON.parse(knob.parentElement.getAttribute("data-positions") || "[]");
        var current = knob.parentElement.querySelector("[data-clock-knob-value]").value;
        paintKnob(
          knob,
          positions.map(function (position) {
            return position[0];
          }).indexOf(current)
        );
      }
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
    function paintWoke() {
      if (wakeLine) wakeLine.textContent = woke.checked ? wakeLine.getAttribute("data-clock-wake-line") : "";
    }
    woke.addEventListener("change", function () {
      wokeAnswer.value = woke.checked ? "yes" : "no";
      paintWoke();
    });

    // --- Drawers and keys ---------------------------------------------------
    function pressed(key) {
      return key.getAttribute("aria-pressed") === "true";
    }
    function press(key, on) {
      key.setAttribute("aria-pressed", on ? "true" : "false");
    }
    function drawer(name) {
      return clock.querySelector('[data-clock-drawer="' + CSS.escape(name) + '"]');
    }
    function setDrawer(name, open) {
      var box = drawer(name);
      if (!box) return;
      box.toggleAttribute("data-open", open);
      box.inert = !open;
      // Once unfolded it stops clipping, so a list can float out of it.
      window.clearTimeout(box._settle);
      box.removeAttribute("data-settled");
      if (open) {
        box._settle = window.setTimeout(function () {
          if (box.hasAttribute("data-open")) box.setAttribute("data-settled", "");
        }, 260);
      }
      clock.querySelectorAll('[data-clock-open="' + name + '"][aria-expanded]').forEach(function (key) {
        key.setAttribute("aria-expanded", open ? "true" : "false");
      });
    }
    function isOpen(name) {
      var box = drawer(name);
      return !!box && box.hasAttribute("data-open");
    }

    function chipInputs(key) {
      return key.parentElement.querySelectorAll("input[type=hidden]");
    }

    function follow(key) {
      var kind = key.parentElement.getAttribute("data-clock-kind");
      var group = key.getAttribute("data-clock-chip");
      setDrawer((group === "day" ? "day-" : "hour-") + kind, pressed(key));
    }

    function toggleChip(key) {
      if (key.disabled) return;
      press(key, !pressed(key));
      chipInputs(key).forEach(function (input) {
        input.disabled = !pressed(key);
      });
      follow(key);
      var wrap = key.parentElement;
      if (!pressed(key) && wrap.closest("[data-clock-picked]")) putBack(wrap);
    }

    // A key unmarked under the search field leaves it: back to the list, or
    // gone with its question if it was new words.
    function putBack(wrap) {
      var name = "day-" + wrap.getAttribute("data-clock-kind");
      if (wrap.hasAttribute("data-clock-own")) {
        var own = drawer(name);
        if (own && own.hasAttribute("data-clock-own")) own.remove();
        wrap.remove();
        return;
      }
      var key = wrap.querySelector("[data-clock-chip]");
      var row = clock.querySelector('[data-clock-group="' + key.getAttribute("data-clock-chip") + '"] .clock_chips');
      if (!row) return wrap.remove();
      wrap.setAttribute("data-clock-spare", "true");
      wrap.className = "hidden";
      key.removeAttribute("data-new");
      row.appendChild(wrap);
    }

    function answerSingle(group, key) {
      var on = !pressed(key);
      group.querySelectorAll("[data-value]").forEach(function (other) {
        press(other, false);
      });
      press(key, on);
      var value = on ? key.getAttribute("data-value") : "";
      var hidden = group.querySelector("[data-clock-value]");
      if (hidden) hidden.value = value;
      if (group.hasAttribute("data-clock-day")) setDrawer("other", value === "no");
      var later = group.getAttribute("data-clock-later");
      if (later) setDrawer(later, value === "later");
      if (group.hasAttribute("data-clock-stress")) {
        var stress = clock.querySelector('[data-clock-kind="stress"]');
        var stressKey = stress && stress.querySelector("[data-clock-chip]");
        var stressInput = stress && stress.querySelector("input[name=moments]");
        if (stressInput) stressInput.value = value || "other_stress";
        if (value && stressKey && !pressed(stressKey)) toggleChip(stressKey);
      }
    }

    function turnKnob(knob) {
      var wrap = knob.parentElement;
      var positions = JSON.parse(wrap.getAttribute("data-positions") || "[]");
      var hidden = wrap.querySelector("[data-clock-knob-value]");
      var index = -1;
      positions.forEach(function (position, i) {
        if (position[0] === hidden.value) index = i;
      });
      // After NONE it goes back to no answer.
      paintKnob(knob, index + 1 < positions.length ? index + 1 : -1);
    }

    function paintKnob(knob, index) {
      var wrap = knob.parentElement;
      var positions = JSON.parse(wrap.getAttribute("data-positions") || "[]");
      var hidden = wrap.querySelector("[data-clock-knob-value]");
      var word = wrap.querySelector("[data-clock-knob-word]");
      var touched = index >= 0;
      hidden.value = touched ? positions[index][0] : "";
      knob.toggleAttribute("data-touched", touched);
      knob.querySelector(".clock_knob_cap").style.setProperty("--rot", -90 + Math.max(index, 0) * 60 + "deg");
      knob.querySelectorAll(".clock_knob_mark").forEach(function (mark, i) {
        mark.toggleAttribute("data-on", i === index);
      });
      word.textContent = touched ? positions[index][1] : "—";
      setDrawer("why", touched && positions[index][0] !== "all");
    }

    // --- Dates ----------------------------------------------------------------
    function parseDay(text) {
      var parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text || "");
      return parts ? new Date(+parts[1], +parts[2] - 1, +parts[3]) : null;
    }
    function isoDay(day) {
      return day.getFullYear() + "-" + lcd.pad(day.getMonth() + 1) + "-" + lcd.pad(day.getDate());
    }
    function shortDay(day) {
      return lcd.pad(day.getDate()) + "-" + lcd.pad(day.getMonth() + 1);
    }

    function paintDate(stepper) {
      var hidden = stepper.querySelector("[data-clock-date-value]");
      var read = stepper.querySelector("[data-clock-date-read]");
      var hint = stepper.querySelector("[data-clock-date-hint]");
      var unsure = stepper.querySelector("[data-unsure]");
      var day = parseDay(hidden.value);
      read.toggleAttribute("data-empty", !day);
      read.textContent = day ? shortDay(day) : "-- --";
      press(unsure, !day);
      if (!day) hint.textContent = "No date: it asks every morning";
      else if (hidden.value === logDate) hint.textContent = "Ends today: it asks tomorrow if it went on";
      else if (hidden.value < logDate) hint.textContent = "It ended yesterday";
      else hint.textContent = "It won't ask until " + shortDay(day);
      var kind = stepper.getAttribute("data-clock-until-for");
      if (kind) {
        var target = clock.querySelector('[data-clock-until="' + CSS.escape(kind) + '"]');
        if (target) target.value = hidden.value;
      }
    }

    function stepDate(stepper, step) {
      var hidden = stepper.querySelector("[data-clock-date-value]");
      var min = parseDay(stepper.getAttribute("data-min"));
      var day = parseDay(hidden.value);
      if (!day) {
        day = parseDay(logDate);
      } else {
        day.setDate(day.getDate() + step);
      }
      if (min && day < min) day = min;
      hidden.value = isoDay(day);
      paintDate(stepper);
    }

    // --- Something else: the search field -----------------------------------
    var search = clock.querySelector("[data-clock-search]");
    var results = clock.querySelector("[data-clock-results]");
    var ROW = "w-full flex items-center justify-between gap-2 text-left px-2.5 py-2 rounded-lg hover:bg-control text-sm text-gray-800 transition-colors";
    var GROUP_TAGS = { day: "ALL DAY", hour: "A FEW HOURS" };

    function closeResults() {
      if (!results) return;
      results.hidden = true;
      results.textContent = "";
    }

    function chipLabel(wrap) {
      var key = wrap.querySelector("[data-clock-chip]");
      return key ? key.textContent.trim() : "";
    }

    function row(text, tag, attrs, add) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = ROW + (add ? " font-semibold text-ink" : "");
      Object.keys(attrs).forEach(function (name) {
        button.setAttribute(name, attrs[name]);
      });
      var words = document.createElement("span");
      if (add) {
        var plus = document.createElement("span");
        plus.className = "inline-flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-md bg-ink text-white text-xs mr-2";
        plus.setAttribute("aria-hidden", "true");
        plus.textContent = "+";
        words.appendChild(plus);
      }
      words.appendChild(document.createTextNode(text));
      var label = document.createElement("span");
      label.className = "clock_tag";
      label.textContent = tag;
      button.appendChild(words);
      button.appendChild(label);
      var item = document.createElement("li");
      item.appendChild(button);
      return item;
    }

    function renderResults() {
      if (!search || !results) return;
      var typed = search.value.replace(/\s+/g, " ").trim();
      var lower = typed.toLowerCase();
      var list = document.createElement("ul");
      var groups = clock.querySelectorAll("[data-clock-group]");
      var exact = false;
      clock.querySelectorAll("[data-clock-kind]").forEach(function (wrap) {
        if (chipLabel(wrap).toLowerCase() === lower || wrap.getAttribute("data-clock-kind").toLowerCase() === lower) exact = true;
      });
      // New words go first, once per group: the likeliest choice (frontend §9.1).
      if (typed && !exact) {
        groups.forEach(function (group) {
          var name = group.getAttribute("data-clock-group");
          list.appendChild(row("Add: '" + typed + "'", GROUP_TAGS[name], { "data-clock-add": name }, true));
        });
      }
      clock.querySelectorAll("[data-clock-spare]").forEach(function (wrap) {
        var label = chipLabel(wrap);
        if (lower && label.toLowerCase().indexOf(lower) === -1) return;
        var name = wrap.querySelector("[data-clock-chip]").getAttribute("data-clock-chip");
        list.appendChild(row(label, GROUP_TAGS[name], { "data-clock-pick": wrap.getAttribute("data-clock-kind") }, false));
      });
      results.textContent = "";
      if (!list.children.length) return closeResults();
      results.appendChild(list);
      results.hidden = false;
    }

    var picked = clock.querySelector("[data-clock-picked]");

    function bringOut(wrap) {
      wrap.removeAttribute("data-clock-spare");
      wrap.className = "contents";
      if (picked) picked.appendChild(wrap);
      var key = wrap.querySelector("[data-clock-chip]");
      key.setAttribute("data-new", "");
      if (!pressed(key)) toggleChip(key);
      search.value = "";
      closeResults();
    }

    function addOwn(groupName) {
      var words = search.value.replace(/\s+/g, " ").trim();
      if (!words || !clock.querySelector('[data-clock-group="' + groupName + '"]')) return;
      var wrap = document.createElement("span");
      wrap.className = "contents";
      wrap.setAttribute("data-clock-kind", words);
      wrap.setAttribute("data-clock-own", "");
      var key = document.createElement("button");
      key.type = "button";
      key.className = "clock_btn clock_chip";
      key.setAttribute("data-clock-chip", groupName);
      key.textContent = words.toUpperCase();
      wrap.appendChild(key);
      var names = groupName === "day" ? ["period_kind", "period_until"] : ["moments"];
      names.forEach(function (name) {
        var input = document.createElement("input");
        input.type = "hidden";
        input.name = name;
        input.value = name === "period_until" ? "" : words;
        input.disabled = true;
        if (name === "period_until") input.setAttribute("data-clock-until", words);
        wrap.appendChild(input);
      });
      if (groupName === "day") ownUntil(words);
      bringOut(wrap);
    }

    // New words of a day get their UNTIL, copied from the page's template.
    function ownUntil(words) {
      var template = clock.querySelector("[data-clock-own-until]");
      if (!template || drawer("day-" + words)) return;
      var box = template.content.firstElementChild.cloneNode(true);
      box.setAttribute("data-clock-drawer", "day-" + words);
      box.setAttribute("data-clock-own", "");
      box.querySelector("[data-clock-own-label]").textContent = words.toUpperCase() + " UNTIL";
      var stepper = box.querySelector("[data-clock-date]");
      stepper.setAttribute("data-clock-until-for", words);
      template.parentNode.insertBefore(box, template);
      paintDate(stepper);
    }

    if (search) {
      search.addEventListener("focus", renderResults);
      search.addEventListener("input", renderResults);
      search.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
          event.stopPropagation();
          closeResults();
        } else if (event.key === "Enter") {
          event.preventDefault();
          var first = results.querySelector("button");
          if (first) first.click();
        }
      });
      // Focus moving elsewhere, or a tap anywhere but the field and its list
      // (on the clock, around it or on a part that takes no focus), closes it.
      clock.addEventListener("focusin", function (event) {
        if (!event.target.closest(".clock_search")) closeResults();
      });
      document.addEventListener(
        "pointerdown",
        function (event) {
          if (results.hidden) return;
          var field = search.closest(".clock_search");
          if (!field || !field.contains(event.target)) closeResults();
        },
        true
      );
    }

    // --- Finger check -------------------------------------------------------------
    function fingerCheck(key) {
      var id = key.getAttribute("data-clock-finger");
      var layer = document.getElementById(id);
      if (!layer || !window.dbOpenModal) return;
      var reason = layer.querySelector("[data-lcd-reason-input]");
      if (reason) reason.value = "morning";
      window.dbOpenModal(id);
    }
    clock.addEventListener("dbFingerChecked", function () {
      var key = clock.querySelector("[data-clock-finger]");
      if (key) press(key, true);
      if (sheet) sheet.setAttribute("data-checked", "");
    });

    clock.addEventListener("click", function (event) {
      var key = event.target.closest("button");
      if (!key || !clock.contains(key)) return;
      if (key.hasAttribute("data-clock-chip")) return toggleChip(key);
      if (key.hasAttribute("data-clock-knob")) return turnKnob(key);
      if (key.hasAttribute("data-clock-finger")) return fingerCheck(key);
      if (key.hasAttribute("data-clock-add")) return addOwn(key.getAttribute("data-clock-add"));
      if (key.hasAttribute("data-clock-pick")) {
        var spare = clock.querySelector('[data-clock-kind="' + CSS.escape(key.getAttribute("data-clock-pick")) + '"]');
        return spare && bringOut(spare);
      }
      if (!key.closest(".clock_search")) closeResults();
      var name = key.getAttribute("data-clock-open");
      if (name) return setDrawer(name, !isOpen(name));
      var stepper = key.closest("[data-clock-date]");
      if (stepper) {
        if (key.hasAttribute("data-unsure")) {
          stepper.querySelector("[data-clock-date-value]").value = "";
          return paintDate(stepper);
        }
        if (key.hasAttribute("data-step")) return stepDate(stepper, parseInt(key.getAttribute("data-step"), 10));
      }
      var single = key.closest("[data-clock-single]");
      if (single && key.hasAttribute("data-value")) answerSingle(single, key);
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
