(function () {
  if (window.__dbCartUnitsBootstrapped) {
    if (typeof window.dbInitUnitSelects === "function") {
      window.dbInitUnitSelects(document);
    }
    return;
  }
  window.__dbCartUnitsBootstrapped = true;

  function byId(id) {
    return document.getElementById(id);
  }

  function getFactor(selectEl) {
    if (!selectEl || !selectEl.options || selectEl.selectedIndex < 0) return 1;
    var opt = selectEl.options[selectEl.selectedIndex];
    var raw = opt.getAttribute("data-factor") || "1";
    var value = Number(raw);
    return Number.isFinite(value) && value > 0 ? value : 1;
  }

  function parseDisplay(value) {
    var normalized = String(value || "").trim().replace(",", ".");
    if (normalized === "") return 0;
    var n = Number(normalized);
    return Number.isFinite(n) ? n : 0;
  }

  function formatDisplay(value) {
    return String((Math.round(value * 100) / 100).toFixed(2)).replace(".", ",");
  }

  window.dbRecalcGrams = function (displayInputId, selectId, gramsInputId, send) {
    var displayInput = byId(displayInputId);
    var select = byId(selectId);
    var gramsInput = byId(gramsInputId);
    if (!displayInput || !select || !gramsInput) return;

    var display = parseDisplay(displayInput.value);
    var factor = getFactor(select);
    var grams = display * factor;
    gramsInput.value = String(grams);

    if (send) {
      gramsInput.dispatchEvent(new Event("change", { bubbles: true }));
    }
  };

  window.dbRecalcDisplayFromGrams = function (displayInputId, selectId, gramsInputId, sideUnitId) {
    var displayInput = byId(displayInputId);
    var select = byId(selectId);
    var gramsInput = byId(gramsInputId);
    if (!displayInput || !select || !gramsInput) return;

    var grams = Number(gramsInput.value || "0");
    var factor = getFactor(select);
    var display = factor > 0 ? grams / factor : 0;
    displayInput.value = formatDisplay(display);

    if (sideUnitId) {
      var sideUnit = byId(sideUnitId);
      if (sideUnit && select.options && select.selectedIndex >= 0) {
        var unitLabel = select.options[select.selectedIndex].getAttribute("data-unit-label") || "";
        sideUnit.textContent = unitLabel;
      }
    }
  };

  function hasOption(selectEl, value) {
    if (!selectEl || !selectEl.options) return false;
    for (var i = 0; i < selectEl.options.length; i += 1) {
      if (selectEl.options[i].value === value) return true;
    }
    return false;
  }

  function initUnitSelect(selectEl) {
    if (!selectEl) return;
    // Idempotency: initAllUnitSelects runs over `document` on every swap, so
    // an already initialized select is visited again. Without this mark it
    // would pile up one "change" listener per swap.
    if (selectEl.dataset.dbUnitsInit === "1") return;
    selectEl.dataset.dbUnitsInit = "1";
    var persistKey = selectEl.getAttribute("data-persist-key");
    var displayId = selectEl.getAttribute("data-display-id");
    var gramsId = selectEl.getAttribute("data-grams-id");
    var sideUnitId = selectEl.getAttribute("data-side-unit-id");

    if (persistKey) {
      var saved = window.localStorage ? window.localStorage.getItem(persistKey) : null;
      if (saved && hasOption(selectEl, saved)) {
        selectEl.value = saved;
        // A unit written as text follows its select (static/js/inline_fields.js).
        if (typeof window.dbInlineSelectSync === "function") window.dbInlineSelectSync(selectEl);
      }
    }

    if (displayId && gramsId) {
      window.dbRecalcDisplayFromGrams(displayId, selectEl.id, gramsId, sideUnitId);
    }

    selectEl.addEventListener("change", function () {
      if (persistKey && window.localStorage) {
        window.localStorage.setItem(persistKey, selectEl.value);
      }
    });
  }

  function initAllUnitSelects(root) {
    var scope = root || document;
    var selects = scope.querySelectorAll("select[data-persist-key]");
    selects.forEach(initUnitSelect);
  }
  window.dbInitUnitSelects = initAllUnitSelects;

  function bindInitEvents() {
    initAllUnitSelects(document);
    // Reacts to any swap (the whole cart, #cart_events_list or a
    // #cart_card_event_{id} card): the local cart refresh (decision
    // 2026-09-10) can insert new selects into targets other than
    // #main_content.
    //
    // It walks `document`, not `event.detail.target`: with
    // hx-swap="outerHTML" —the swap every cart action uses— the event's
    // target is the *replaced* node, already detached from the DOM, so the
    // newly inserted selects would not show up in its querySelectorAll
    // (finding 42 of audit/audit_intake_event.md, checked in the browser).
    // Walking the document is cheap and idempotent: initUnitSelect marks the
    // already initialized selects with data-db-units-init.
    document.body.addEventListener("htmx:afterSwap", function () {
      initAllUnitSelects(document);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bindInitEvents);
  } else {
    bindInitEvents();
  }
})();

(function () {
  // A partial refresh is not a page change and must not move the scroll
  // (frontend_conventions.md §5). The cart actions replace the whole card
  // with hx-swap="outerHTML", and when the focused node disappears from the
  // DOM —a button like `Apply all`, which has no id htmx could restore— the
  // browser may reposition the page on its own. Here the position is saved
  // before the swap and restored afterwards, only if it changed and only for
  // the cart targets.
  if (window.__dbCartScrollGuard) return;
  window.__dbCartScrollGuard = true;

  var CARD_MARGIN_PX = 96; // room for the fixed logo above a card
  var savedScrollY = null;
  // The meal to show once a confirmed one is gone (frontend §7.14): the one that
  // takes its place or, if it was the last, the one above.
  var nextCardId = null;
  // A pop-up that is open inside the card (an ingredient's settings) is
  // reopened after the card is repainted, so changing one setting does not
  // close it. A pop-up that is fading out is closing on purpose and stays
  // closed; if its row is gone (merged, moved) there is nothing to reopen.
  var openModalId = null;

  function findOpenModal(target) {
    var dialogs = target.querySelectorAll("dialog[open]");
    for (var i = 0; i < dialogs.length; i++) {
      var layer = dialogs[i].firstElementChild;
      if (layer && layer.id && layer.classList.contains("opacity-100")) return layer.id;
    }
    return null;
  }

  // Called after the swap and again after the settle: htmx settles the
  // classes of nodes that keep their id, so the new layer's opacity-0 comes
  // back once the swap is done and has to be lifted a second time.
  function reopenModal(clear) {
    if (!openModalId) return;
    var layer = document.getElementById(openModalId);
    if (clear) openModalId = null;
    if (!layer) return;
    var dialog = layer.closest("dialog");
    if (dialog && !dialog.open) dialog.showModal();
    layer.classList.remove("opacity-0");
    layer.classList.add("opacity-100");
  }

  function isCartTarget(target) {
    if (!target || !target.id) return false;
    return (
      target.id.indexOf("cart_card_event_") === 0 ||
      target.id === "cart_events_list" ||
      target.id === "cart_body"
    );
  }

  function showNextCard() {
    var card = nextCardId ? document.getElementById(nextCardId) : null;
    nextCardId = null;
    if (!card) return;
    var top = card.getBoundingClientRect().top + window.scrollY - CARD_MARGIN_PX;
    window.scrollTo({ top: Math.max(0, top), behavior: "auto" });
  }

  function restore(clear) {
    if (savedScrollY === null) return;
    if (Math.abs(window.scrollY - savedScrollY) >= 2) {
      window.scrollTo({ top: savedScrollY, behavior: "auto" });
    }
    if (clear) savedScrollY = null;
  }

  function bind() {
    // It arrives before the swap, with the confirmed card still in the list.
    document.body.addEventListener("mealConfirmed", function (event) {
      var eventId = event && event.detail ? event.detail.event_id : null;
      var card = document.getElementById("cart_card_event_" + eventId);
      var next = card && (card.nextElementSibling || card.previousElementSibling);
      nextCardId = next && next.id ? next.id : null;
    });

    document.body.addEventListener("htmx:beforeSwap", function (event) {
      var detail = event && event.detail ? event.detail : null;
      if (!detail || !isCartTarget(detail.target)) return;
      savedScrollY = window.scrollY;
      openModalId = findOpenModal(detail.target);
    });

    // A card that goes away (confirmed or deleted) leaves an empty answer, and
    // htmx sends neither afterSwap nor afterSettle for it. Nothing is restored
    // then, and the saved position must not wait for an unrelated swap.
    document.body.addEventListener("htmx:afterRequest", function (event) {
      var target = event && event.detail ? event.detail.target : null;
      if (!isCartTarget(target) || document.getElementById(target.id)) return;
      savedScrollY = null;
      openModalId = null;
      showNextCard();
    });

    // It is restored at both moments: afterSwap sets the right position right
    // away and afterSettle keeps it if the browser moves it while settling the
    // new content.
    document.body.addEventListener("htmx:afterSwap", function () {
      reopenModal(false);
      restore(false);
    });
    document.body.addEventListener("htmx:afterSettle", function () {
      reopenModal(true);
      restore(true);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();

(function () {
  // Success of POST /cart/plate/{id}/recipe (HX-Trigger,
  // frontend_conventions.md §7.13): the card does not change, so this notice
  // is the only confirmation the user gets.
  if (window.__dbCartRecipeNotice) return;
  window.__dbCartRecipeNotice = true;

  function bind() {
    document.body.addEventListener("recipeSaved", function () {
      if (window.dbShowAppNotice) window.dbShowAppNotice("Recipe saved");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
