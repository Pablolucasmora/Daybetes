// Opens and closes the pop-ups built with components/modal.py. Each one is a
// <dialog> shown with showModal(), so the browser paints it above the whole
// page; `id` names the dimmed layer inside it (frontend_conventions.md §8).
(function () {
  window.dbOpenModal = function (id) {
    var layer = document.getElementById(id);
    if (!layer) return;
    var dialog = layer.closest("dialog");
    var opening = !dialog || !dialog.open;
    if (dialog && !dialog.open) {
      dialog.showModal();
      // A dialog that was hidden has no painted start state yet: reading the
      // layout makes the browser apply it, so the fade and the card's grow
      // always run instead of the pop-up appearing at once.
      void layer.offsetWidth;
    }
    window.requestAnimationFrame(function () {
      layer.classList.remove("opacity-0");
      layer.classList.add("opacity-100");
    });
    // For pop-ups that prepare themselves on opening (the glucometer, §9.19);
    // not when it was open already.
    if (opening) layer.dispatchEvent(new CustomEvent("dbModalOpened", { bubbles: true }));
  };

  // Motion shared by the pop-ups (frontend_conventions.md §10): opacity and
  // transform, short, and none when the system asks to reduce motion. The
  // card's height is the exception of §10 for the rescue and the food
  // actions pop-ups.
  var FADE_MS = 150;
  var HEIGHT_MS = 220;

  function reduced() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function clear(el) {
    el.style.transition = "";
    el.style.opacity = "";
    el.style.transform = "";
  }

  // Starts fading `el` out and leaves it hidden until `clear(el)`.
  function startFade(el) {
    if (!el || reduced()) return;
    el.style.transition = "opacity " + FADE_MS + "ms ease, transform " + FADE_MS + "ms ease";
    el.style.opacity = "0";
    el.style.transform = "translateY(-4px)";
  }

  // Fades `el` out, then runs `done` and gives `el` its styles back.
  function fadeOut(el, done) {
    if (!el || reduced()) {
      if (done) done();
      return;
    }
    startFade(el);
    window.setTimeout(function () {
      if (done) done();
      clear(el);
    }, FADE_MS);
  }

  // Replays the rise-in of `el` (the [data-enter] rules of input.css).
  function riseIn(el) {
    if (!el || reduced()) return;
    el.removeAttribute("data-enter");
    void el.offsetWidth;
    el.setAttribute("data-enter", "");
  }

  // Runs `change` and animates `card` from its old height to the new one,
  // instead of letting it jump. `fromHeight` is passed when the change
  // already happened (an htmx swap); afterwards the height is left free.
  function animateCardHeight(card, change, fromHeight) {
    if (!card || reduced()) {
      if (change) change();
      return;
    }
    var from = fromHeight != null ? fromHeight : card.offsetHeight;
    if (change) change();
    var to = card.offsetHeight;
    if (Math.abs(to - from) < 2) return;
    card.style.height = from + "px";
    card.style.overflow = "hidden";
    void card.offsetHeight;
    card.style.transition = "height " + HEIGHT_MS + "ms cubic-bezier(0.2, 0.8, 0.2, 1)";
    card.style.height = to + "px";
    window.setTimeout(function () {
      card.style.height = "";
      card.style.overflow = "";
      card.style.transition = "";
    }, HEIGHT_MS + 20);
  }

  window.dbModalMotion = {
    FADE_MS: FADE_MS,
    reduced: reduced,
    clear: clear,
    startFade: startFade,
    fadeOut: fadeOut,
    riseIn: riseIn,
    animateCardHeight: animateCardHeight,
  };

  window.dbCloseModal = function (id) {
    var layer = document.getElementById(id);
    if (!layer) return;
    layer.classList.remove("opacity-100");
    layer.classList.add("opacity-0");
    var dialog = layer.closest("dialog");
    // The dialog closes once the fade-out ends, unless it was reopened.
    window.setTimeout(function () {
      if (dialog && dialog.open && layer.classList.contains("opacity-0")) dialog.close();
    }, 200);
  };

  // A pop-up marked `data-reopen-after-swap` (ModalLayer(reopen_after_swap=True))
  // that an htmx swap replaces while open is opened again, with the same
  // sections unfolded and at the same scroll: a change inside the `Adjust` of a
  // base recipe repaints the whole cart card (frontend §9.5).
  var pending = [];
  document.addEventListener("htmx:beforeSwap", function (event) {
    var target = event.detail && event.detail.target;
    if (!target) return;
    var dialogs = target.querySelectorAll("dialog[data-reopen-after-swap][open]");
    pending = Array.prototype.map.call(dialogs, function (dialog) {
      var layer = dialog.querySelector("[id]");
      var card = dialog.querySelector("[data-modal-card]");
      return {
        layerId: layer ? layer.id : null,
        unfolded: Array.prototype.map.call(dialog.querySelectorAll("details[open][id]"), function (d) { return d.id; }),
        scroll: card ? card.scrollTop : 0,
      };
    });
  });
  document.addEventListener("htmx:afterSettle", function () {
    var reopen = pending;
    pending = [];
    reopen.forEach(function (state) {
      var layer = state.layerId && document.getElementById(state.layerId);
      if (!layer) return;
      var dialog = layer.closest("dialog");
      state.unfolded.forEach(function (id) {
        var section = document.getElementById(id);
        if (section && dialog && dialog.contains(section)) section.open = true;
      });
      if (dialog && !dialog.open) dialog.showModal();
      layer.classList.remove("opacity-0");
      layer.classList.add("opacity-100");
      var card = dialog && dialog.querySelector("[data-modal-card]");
      if (card) card.scrollTop = state.scroll;
    });
  });

  // `More detail` of a cart card (frontend §9.27) stays open when a change
  // inside it repaints the card.
  var unfoldedDetail = [];
  document.addEventListener("htmx:beforeSwap", function (event) {
    var target = event.detail && event.detail.target;
    if (!target) return;
    var open = target.matches("details[data-more-detail][open][id]") ? [target] : [];
    unfoldedDetail = open.concat(Array.prototype.slice.call(target.querySelectorAll("details[data-more-detail][open][id]")))
      .map(function (d) { return d.id; });
  });
  document.addEventListener("htmx:afterSettle", function () {
    unfoldedDetail.forEach(function (id) {
      var section = document.getElementById(id);
      if (section) section.open = true;
    });
    unfoldedDetail = [];
  });
})();

// htmx keeps a copy of the page for Back. A pop-up still open or closing when
// the page changes (☰ of the glucometer leaves while it fades) would come
// back as an invisible <dialog open> over the page, taking every tap: the
// copy is saved with every pop-up closed, and a restored one is closed too.
(function () {
  function closeAll(root) {
    root.querySelectorAll("dialog.db_modal[open]").forEach(function (dialog) {
      dialog.close();
      var layer = dialog.querySelector("[id]");
      if (layer) {
        layer.classList.remove("opacity-100");
        layer.classList.add("opacity-0");
      }
    });
  }
  document.addEventListener("htmx:beforeHistorySave", function (event) {
    closeAll((event.detail && event.detail.historyElt) || document);
  });
  document.addEventListener("htmx:historyRestore", function () {
    closeAll(document);
  });
})();
