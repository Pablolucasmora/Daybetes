// Quick log pop-up: Rescue, Exercise and Rough tabs (frontend_conventions.md §9.6).
// Presentation only: the lines are painted by the server and the server
// converts every amount. This switches the tab (its food list and the meal
// type below, or the rough meal form), links the carbs number of the Rough
// tab to its ruler and writes its date and time as text, shows the picker or the
// "+ Add another food" button, removes lines, moves an amount with − / +, adds
// a repeated food to its line and closes the pop-up when the meal is registered. Nothing is stored in localStorage
// and no field takes the focus on its own (it would open a phone keyboard).
//
// Motion (frontend_conventions.md §10) uses the helpers every pop-up shares
// (window.dbModalMotion, static/js/modal.js). The card's height is the
// exception the user asked for: it grows and shrinks instead of jumping.
(function () {
  if (window.__dbRescueBootstrapped) return;
  window.__dbRescueBootstrapped = true;

  var MODAL_ID = "rescue_modal";
  var motion = window.dbModalMotion;
  // Step of the − / + buttons per amount unit (AmountInputUnit codes).
  var STEP_BY_UNIT = { portion: 1, g: 10, oz: 1, lb: 0.25 };
  var pickerFadeStartedAt = 0;
  var heightBeforeSwap = null;

  function byId(id) {
    return document.getElementById(id);
  }

  // The same body on the Food page of the quick mode (frontend §9.27).
  function isInline() {
    var body = byId("rescue_modal_body");
    return !!(body && body.hasAttribute("data-rescue-inline"));
  }

  function lineCount() {
    var lines = byId("rescue_lines");
    return lines ? lines.querySelectorAll("[data-rescue-line]").length : 0;
  }

  // ---- Motion ----

  // Only the rescue pop-up fades an element back in; the other helpers are
  // shared (static/js/modal.js).
  function fadeIn(el) {
    if (!el || motion.reduced()) return;
    el.style.opacity = "0";
    el.style.transform = "translateY(4px)";
    void el.offsetWidth;
    el.style.transition = "opacity 200ms ease, transform 200ms cubic-bezier(0.2, 0.8, 0.2, 1)";
    el.style.opacity = "1";
    el.style.transform = "none";
    window.setTimeout(function () { motion.clear(el); }, 220);
  }

  function card() {
    var form = byId("rescue_form");
    return form ? form.closest("[data-modal-card]") : null;
  }

  // The pop-up card grows and shrinks with its content (§10, exception).
  function animateCardHeight(change, fromHeight) {
    motion.animateCardHeight(card(), change, fromHeight);
  }

  // ---- Picker and lines ----

  function setPickerVisible(show) {
    var picker = byId("rescue_picker");
    var addAnother = byId("rescue_add_another");
    if (picker) picker.classList.toggle("hidden", !show);
    if (addAnother) addAnother.classList.toggle("hidden", show || lineCount() === 0);
  }

  function showPicker() {
    setPickerVisible(true);
    fadeIn(byId("rescue_picker"));
  }

  function hidePicker() {
    var picker = byId("rescue_picker");
    var wasHidden = picker && picker.classList.contains("hidden");
    setPickerVisible(false);
    if (!wasHidden) fadeIn(byId("rescue_add_another"));
  }

  function clearSearch() {
    var search = byId("rescue_search_input");
    if (search && search.value) {
      search.value = "";
      if (window.htmx) window.htmx.trigger(search, "input");
    }
  }

  // ---- Which meal it is for (§9.6) ----
  // While meals of the cart wait with their injection, the form asks whether it
  // goes to one of them. The button stays off until it is answered and says where
  // it goes. A rescue or an exercise snack never asks.

  function waitingQuestion(form) {
    return form ? form.querySelector("[data-waiting-question]") : null;
  }

  function isApart(select) {
    return !!select && (select.getAttribute("data-apart-types") || "").split(" ").indexOf(select.value) >= 0;
  }

  function waitingAnswer(question) {
    return question ? question.querySelector('input[name="waiting_meal"]:checked') : null;
  }

  function refresh() {
    var submit = byId("rescue_submit");
    var select = byId("rescue_meal_type");
    var question = waitingQuestion(byId("rescue_form"));
    var asks = !!question && !isApart(select);
    var answer = asks ? waitingAnswer(question) : null;
    if (question) question.classList.toggle("hidden", !asks);
    if (submit) {
      submit.disabled = lineCount() === 0 || (asks && !answer);
      // Without the select it adds to an eaten meal: the server's text stays.
      if (select) submit.textContent = (answer && answer.getAttribute("data-submit-label")) || submitLabel(select.value);
    }
    refreshRough();
  }

  function refreshRough() {
    var question = waitingQuestion(byId("rough_form"));
    var submit = byId("rough_submit");
    if (!question || !submit) return;
    var answer = waitingAnswer(question);
    var label = answer ? answer.getAttribute("data-submit-label") : "";
    submit.disabled = !answer;
    submit.textContent = label || "Log rough meal";
    // That meal has its own time and insulin.
    var bar = byId("rough_bar");
    if (bar) bar.classList.toggle("hidden", !!label);
  }

  document.addEventListener("change", function (event) {
    var target = event.target;
    if (!target || (target.id !== "rescue_meal_type" && target.name !== "waiting_meal")) return;
    animateCardHeight(refresh);
  });

  function submitLabel(mealType) {
    return mealType === "rescue" ? "Log rescue" : "Log meal";
  }

  // The Rough tab shows its own form in place of the rescue one; what was
  // typed in either stays. A food tab selects its meal type below (it can
  // still be changed) and asks the server for its food list, keeping what is
  // typed in the search.
  function chooseTab(tab) {
    var kind = tab.getAttribute("data-rescue-tab");
    if (!kind || tab.getAttribute("aria-selected") === "true") return;
    markTab(tab);
    var rough = kind === "rough";
    var rescueForm = byId("rescue_form");
    var roughForm = byId("rough_form");
    if (rescueForm && roughForm && rescueForm.classList.contains("hidden") !== rough) {
      animateCardHeight(function () {
        rescueForm.classList.toggle("hidden", rough);
        roughForm.classList.toggle("hidden", !rough);
      });
    }
    if (rough) return;
    var input = byId("rescue_kind_input");
    if (!input || input.value === kind) return;
    input.value = kind;
    var mealType = tab.getAttribute("data-meal-type");
    var select = byId("rescue_meal_type");
    if (select && mealType) select.value = mealType;
    refresh();
    var results = byId("rescue_picker_results");
    if (results && window.htmx) window.htmx.trigger(results, "rescueKind");
  }

  function markTab(tab) {
    var tabs = tab.parentNode ? tab.parentNode.querySelectorAll("[data-rescue-tab]") : [];
    tabs.forEach(function (el) {
      var active = el === tab;
      el.setAttribute("aria-selected", active ? "true" : "false");
      String(el.getAttribute("data-active-cls") || "").split(" ").forEach(function (c) {
        if (c) el.classList.toggle(c, active);
      });
      String(el.getAttribute("data-idle-cls") || "").split(" ").forEach(function (c) {
        if (c) el.classList.toggle(c, !active);
      });
    });
  }

  // Date and time of the Rough tab read as text over their invisible native
  // controls: "Today", "Yesterday" or a short date, and the time.
  function pad(value) {
    return value < 10 ? "0" + value : String(value);
  }

  function dayKey(date) {
    return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
  }

  function syncRoughWhen() {
    var dateInput = byId("rough_date_input");
    var timeInput = byId("rough_time_input");
    var dateText = byId("rough_date_text");
    var timeText = byId("rough_time_text");
    if (dateInput && dateText && dateInput.value) {
      var today = new Date();
      var yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
      var picked = new Date(dateInput.value + "T00:00");
      if (dateInput.value === dayKey(today)) dateText.textContent = "Today";
      else if (dateInput.value === dayKey(yesterday)) dateText.textContent = "Yesterday";
      else dateText.textContent = picked.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
    }
    if (timeInput && timeText && timeInput.value) timeText.textContent = timeInput.value;
  }

  document.addEventListener("change", function (event) {
    var id = event.target ? event.target.id : "";
    if (id === "rough_date_input" || id === "rough_time_input") syncRoughWhen();
  });

  // Carbs of the Rough tab: the big number and the ruler under it write each
  // other. The number is as wide as what is typed (or its "?"), so it stays
  // centred with its unit; above the end of the ruler the needle stays there.
  function syncRoughCarbs(fromRuler) {
    var input = byId("rough_carbs_input");
    var range = byId("rough_carbs_range");
    var needle = byId("rough_needle");
    if (!input || !range) return;
    if (fromRuler) input.value = range.value;
    input.style.width = Math.max(1, String(input.value || "").length) + 0.3 + "ch";
    var value = parseFloat(String(input.value || "").replace(",", "."));
    var max = Number(range.max) || 150;
    if (!fromRuler && Number.isFinite(value)) range.value = String(Math.min(max, Math.max(0, value)));
    if (!needle) return;
    needle.classList.toggle("hidden", !Number.isFinite(value));
    if (Number.isFinite(value)) needle.style.left = (Math.min(max, Math.max(0, value)) / max) * 100 + "%";
  }

  document.addEventListener("input", function (event) {
    var id = event.target ? event.target.id : "";
    if (id === "rough_carbs_input") syncRoughCarbs(false);
    else if (id === "rough_carbs_range") syncRoughCarbs(true);
  });

  function formatAmount(value) {
    return String(Math.round(value * 100) / 100);
  }

  // Picking a food already in the list adds to its line instead of a second
  // one, as the cart does (§9.6; the server merges them anyway, §4.6.4).
  // Returns false when there is no such line.
  function addToExistingLine(key) {
    var lines = byId("rescue_lines");
    if (!lines || !key) return false;
    var line = null;
    lines.querySelectorAll("[data-rescue-line]").forEach(function (el) {
      if (el.getAttribute("data-rescue-line") === key) line = el;
    });
    if (!line) return false;
    var input = line.querySelector("input[name='amount_value']");
    var unit = line.querySelector("select[name='amount_unit']");
    var servingG = parseFloat(line.getAttribute("data-rescue-serving-g") || "");
    var current = parseFloat(String(input && input.value ? input.value : "0").replace(",", "."));
    if (!Number.isFinite(current)) current = 0;
    if (input && unit && unit.value === "portion") {
      input.value = formatAmount(current + 1);
    } else if (input && unit && unit.value === "g" && Number.isFinite(servingG) && servingG > 0) {
      input.value = formatAmount(current + servingG);
    }
    // Otherwise there is no reliable amount to add: the line is only
    // highlighted so the user adjusts it.
    line.style.transition = "box-shadow 200ms ease";
    line.style.boxShadow = "0 0 0 2px var(--color-ink)";
    window.setTimeout(function () { line.style.boxShadow = ""; }, 700);
    return true;
  }

  function stepAmount(button) {
    var line = button.closest("[data-rescue-line]");
    if (!line) return;
    var input = line.querySelector("input[name='amount_value']");
    var unit = line.querySelector("select[name='amount_unit']");
    if (!input) return;
    var step = STEP_BY_UNIT[unit ? unit.value : "g"] || 1;
    var current = parseFloat(String(input.value || "0").replace(",", "."));
    if (!Number.isFinite(current)) current = 0;
    var next = current + step * Number(button.getAttribute("data-rescue-step") || "0");
    // Never down to zero: a portion of 0 g is not admitted (decision 2026-09-22).
    if (next <= 0) next = current > step ? step : current;
    input.value = formatAmount(next);
  }

  // Capture phase: the pop-up card stops the bubbling of its clicks
  // (components/modal.py), so a listener on document would never see them.
  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!target || !target.closest || !target.closest("#rescue_modal_body")) return;

    var tab = target.closest("[data-rescue-tab]");
    if (tab) {
      chooseTab(tab);
      return;
    }
    var pick = target.closest("[data-rescue-pick]");
    if (pick) {
      if (addToExistingLine(pick.getAttribute("data-rescue-pick"))) {
        // Stops htmx from asking for a second line.
        event.preventDefault();
        event.stopPropagation();
        motion.fadeOut(byId("rescue_picker"), function () {
          animateCardHeight(function () {
            clearSearch();
            hidePicker();
          });
        });
        return;
      }
      // The picker starts to fade while the line is requested; htmx
      // carries on with the click.
      pickerFadeStartedAt = Date.now();
      var picker = byId("rescue_picker");
      if (picker) {
        motion.startFade(picker);
      }
      return;
    }
    var remove = target.closest("[data-rescue-remove]");
    if (remove) {
      var line = remove.closest("[data-rescue-line]");
      motion.fadeOut(line, function () {
        animateCardHeight(function () {
          if (line) line.remove();
          if (lineCount() === 0) showPicker();
          else setPickerVisible(false);
        });
        refresh();
      });
      return;
    }
    var step = target.closest("[data-rescue-step]");
    if (step) {
      stepAmount(step);
      return;
    }
    // Clear, on the Food page of the quick mode (frontend §9.27): no lines left.
    if (target.closest("[data-rescue-clear]")) {
      var all = byId("rescue_lines");
      if (all) all.innerHTML = "";
      var error = byId("rescue_form_error");
      if (error) error.innerHTML = "";
      clearSearch();
      showPicker();
      refresh();
      return;
    }
    if (target.closest("#rescue_add_another")) {
      animateCardHeight(function () {
        byId("rescue_add_another").classList.add("hidden");
        showPicker();
      });
    }
  }, true);

  document.body.addEventListener("htmx:afterSwap", function (event) {
    var target = event && event.detail ? event.detail.target : null;
    if (!target) return;
    if (target.id === "rescue_lines") {
      // The new line takes no space until the picker has faded out: then
      // the picker leaves and the line comes in as one height change of the
      // card, instead of the card growing first and shrinking after.
      var lines = target.querySelectorAll("[data-rescue-line]");
      var line = lines.length ? lines[lines.length - 1] : null;
      if (line) line.classList.add("hidden");
      var wait = Math.max(0, motion.FADE_MS - (Date.now() - pickerFadeStartedAt));
      window.setTimeout(function () {
        animateCardHeight(function () {
          var picker = byId("rescue_picker");
          if (picker) motion.clear(picker);
          clearSearch();
          hidePicker();
          if (line) line.classList.remove("hidden");
        });
        motion.riseIn(line);
        refresh();
      }, motion.reduced() ? 0 : wait);
    } else if (heightBeforeSwap != null && (target.id === "rescue_picker_results" || target.id === "rescue_form_error" || target.id === "rough_form_error")) {
      // New search results or a validation message: the card follows.
      var from = heightBeforeSwap;
      heightBeforeSwap = null;
      animateCardHeight(null, from);
    } else if (target.id === "rescue_modal_body") {
      // The form arrived complete (with its food list): only now does the
      // pop-up open, in one animation instead of growing as parts arrive.
      // On the Food page of the quick mode it is not a pop-up (§9.27).
      refresh();
      if (!isInline() && window.dbOpenModal) window.dbOpenModal(MODAL_ID);
    }
  });

  document.body.addEventListener("htmx:beforeSwap", function (event) {
    var target = event && event.detail ? event.detail.target : null;
    if (!target || ["rescue_picker_results", "rescue_form_error", "rough_form_error"].indexOf(target.id) < 0) return;
    var el = card();
    heightBeforeSwap = el ? el.offsetHeight : null;
  });

  // The line request failed: the picker comes back.
  document.body.addEventListener("htmx:responseError", function (event) {
    var target = event && event.detail ? event.detail.target : null;
    if (target && target.id === "rescue_lines") {
      var picker = byId("rescue_picker");
      if (picker) motion.clear(picker);
    }
  });

  // Success of POST /food/rescue/log or /food/rescue/rough (HX-Trigger).
  // The pop-up also logs other meal types, and meals without detail (§9.6), and
  // adds to an eaten meal from the history mode of Food (§9.14).
  document.body.addEventListener("rescueRegistered", function (event) {
    var detail = event && event.detail ? event.detail : null;
    var isRescue = !detail || !detail.meal_type || detail.meal_type === "rescue";
    var notice = detail && detail.eaten ? "Added to the meal" : detail && detail.rough ? "Rough meal registered" : isRescue ? "Rescue registered" : "Meal registered";
    if (isInline()) {
      // On the page it stays open, empty again, on the tab it was on.
      var body = byId("rescue_modal_body");
      var kind = byId("rescue_kind_input");
      var tab = detail && detail.rough ? "rough" : kind ? kind.value : "";
      if (window.htmx) {
        window.htmx.ajax("GET", "/food/rescue/form?inline=true&kind=" + encodeURIComponent(tab), {
          target: body,
          swap: "innerHTML",
        });
      }
    } else if (window.dbCloseModal) {
      window.dbCloseModal(MODAL_ID);
    }
    if (window.dbShowAppNotice) window.dbShowAppNotice(notice);
  });

  // ---- The form kept in memory (frontend_conventions.md §12) ----
  // Asked for 300 ms after a page with a button that opens the pop-up and is
  // marked for it (data-rescue-preload: what is used in a hurry), and
  // again after a save, so a tap in a low never waits for the network: a pure
  // read, kept 60 s and never past a save (page_cache.js). Not in the history
  // mode of Food: there it adds to the meal chosen in `Add to`.
  var FORM_PATH = "/food/rescue/form";
  var PRELOAD_MS = 300;
  var preloadTimer = null;
  // How far each kept form's clock (the server's zone) is from this one's,
  // in minutes, measured when it arrived: its time is this clock's plus that.
  var offsetMinutes = {};

  function historyMode() {
    var selector = byId("meal_selector");
    return !!(selector && selector.getAttribute("name") === "eaten_event_id");
  }

  function openerUrl(el) {
    var url = el && el.getAttribute ? el.getAttribute("hx-get") || "" : "";
    if (url.indexOf(FORM_PATH) !== 0 || url.indexOf("inline=") >= 0) return "";
    return url;
  }

  function openerUrls() {
    var urls = [];
    document.querySelectorAll("[data-rescue-preload]").forEach(function (el) {
      var url = openerUrl(el);
      if (url && urls.indexOf(url) < 0) urls.push(url);
    });
    return urls;
  }

  function preloadForm() {
    window.clearTimeout(preloadTimer);
    preloadTimer = window.setTimeout(function () {
      if (!window.dbPageCache || historyMode() || document.visibilityState !== "visible") return;
      openerUrls().forEach(function (url) {
        var known = window.dbPageCache.get(url);
        if (known !== null && offsetMinutes[url] != null) return;
        var asked = minuteOf(new Date());
        window.dbPageCache.load(url).then(function (html) {
          var then = html === null ? null : formTime(html);
          if (then) offsetMinutes[url] = Math.round((then.getTime() - asked.getTime()) / 60000);
        });
      });
    }, PRELOAD_MS);
  }

  function minuteOf(date) {
    var copy = new Date(date.getTime());
    copy.setSeconds(0, 0);
    return copy;
  }

  // The date and time a form was drawn with, read as this clock's.
  function formTime(html) {
    var holder = document.createElement("template");
    holder.innerHTML = html;
    var date = holder.content.querySelector('input[name="meal_date"]');
    var hour = holder.content.querySelector('input[name="meal_hour"]');
    var parts = date && hour ? (date.getAttribute("value") + "T" + hour.getAttribute("value")).match(/^(\d+)-(\d+)-(\d+)T(\d+):(\d+)$/) : null;
    return parts ? new Date(+parts[1], +parts[2] - 1, +parts[3], +parts[4], +parts[5]) : null;
  }

  // The kept form with the time of now in the server's zone, as a new request
  // would have it; null when the day has changed since it was asked for.
  function freshForm(url, html) {
    var then = formTime(html);
    if (!then) return null;
    var now = new Date(minuteOf(new Date()).getTime() + offsetMinutes[url] * 60000);
    if (dayKey(now) !== dayKey(then)) return null;
    var holder = document.createElement("template");
    holder.innerHTML = html;
    var hours = holder.content.querySelectorAll('input[name="meal_hour"]');
    var time = pad(now.getHours()) + ":" + pad(now.getMinutes());
    hours.forEach(function (input) { input.setAttribute("value", time); });
    holder.content.querySelectorAll("#rough_time_text").forEach(function (text) { text.textContent = time; });
    return holder.innerHTML;
  }

  function isPreload(config) {
    var headers = (config && config.headers) || {};
    return headers["HX-Preloaded"] === "true";
  }

  function fromMemory(event) {
    var config = (event.detail || {}).requestConfig || {};
    var url = openerUrl(config.elt);
    if (!url || isPreload(config) || !window.dbPageCache || !window.htmx || historyMode()) return;
    var body = byId("rescue_modal_body");
    var html = offsetMinutes[url] != null ? window.dbPageCache.get(url) : null;
    if (!body || html === null) return;
    html = freshForm(url, html);
    if (html === null) return;
    event.preventDefault();
    // As htmx would draw the response: the afterSwap above opens the pop-up.
    window.htmx.swap(
      body,
      html,
      { swapStyle: "innerHTML", swapDelay: 0, settleDelay: 0 },
      { contextElement: body, eventInfo: { target: body, elt: config.elt, pathInfo: { requestPath: url } } }
    );
  }

  document.body.addEventListener("htmx:beforeRequest", fromMemory);
  document.body.addEventListener("htmx:afterSwap", function (event) {
    var target = event && event.detail ? event.detail.target : null;
    if (target && target.id === "main_content") preloadForm();
  });
  document.body.addEventListener("htmx:historyRestore", preloadForm);
  document.body.addEventListener("dbDataChanged", preloadForm);
  preloadForm();
})();
