// The pen of `Log injection` (frontend_conventions.md §9.9, components/pen_art.py).
// Presentation only:
// - Choosing another pen in the selector shows that pen; a pen of the home's kit
//   opens the pop-up with itself chosen.
// - A dose never passes from one pen to another: another pen, or opening the pop-up
//   again, empties the window. A rapid dose left there could be logged as basal.
// - `penCreated` adds the drawing of the new pen (before insulin_pens.js chooses it).
// - dbPlayInjection plays the injection, once the server has saved it: the cap comes
//   off, the needle goes in and the window counts down. A tap skips it; with
//   reduced motion it is not played.
(function () {
  if (window.__dbDosePenReady) return;
  window.__dbDosePenReady = true;

  var SKIN_EDGE = 34; // px of skin seen on the left (.dose_skin)

  function stageOf(el) {
    var form = el && el.closest ? el.closest("form") : null;
    return form ? form.querySelector("[data-dose-stage]") : null;
  }

  function paint(select) {
    var stage = stageOf(select);
    if (!stage) return;
    var pens = stage.querySelector("[data-dose-pens]");
    pens.querySelectorAll("[data-dose-pen]").forEach(function (pen) {
      var chosen = pen.dataset.dosePen === (select.value || "");
      pen.hidden = !chosen;
      if (chosen) pens.dataset.penArt = pen.dataset.penArt;
    });
    // `+ New pen` leaves the same pen, and its dose.
    if (stage.dataset.pen !== select.value) pens.querySelector("input").value = "";
    stage.dataset.pen = select.value;
  }

  // insulin_pens.js, loaded before, has already undone the choice of `+ New pen`.
  document.addEventListener("change", function (event) {
    if (event.target.matches && event.target.matches("select[data-pen-select]")) paint(event.target);
  });

  window.dbOpenInjection = function (modalId, penId) {
    var modal = document.getElementById(modalId);
    var select = modal ? modal.querySelector("select[data-pen-select]") : null;
    if (select && select.value !== String(penId) && select.querySelector('option[value="' + penId + '"]')) {
      select.value = String(penId);
      select.dispatchEvent(new Event("change", { bubbles: true }));
    }
    var units = modal ? modal.querySelector("[data-dose-pens] input") : null;
    if (units) units.value = "";
    if (window.dbOpenModal) window.dbOpenModal(modalId);
  };

  // In the capture phase, so the drawing is there when the new pen is chosen.
  document.addEventListener("penCreated", function (event) {
    var drawing = event.detail && event.detail.drawing;
    if (!drawing) return;
    document.querySelectorAll("[data-dose-pens]").forEach(function (pens) {
      pens.querySelector("input").insertAdjacentHTML("beforebegin", drawing);
    });
  }, true);

  function text(units) {
    return String(Math.round(units * 10) / 10);
  }

  window.dbPlayInjection = function (modalId) {
    var modal = document.getElementById(modalId);
    var stage = modal ? modal.querySelector("[data-dose-stage]") : null;
    var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!stage || still || !stage.offsetWidth || !stage.animate) return Promise.resolve();
    var form = stage.closest("form");
    var pens = stage.querySelector("[data-dose-pens]");
    var input = pens.querySelector("input");
    var hint = stage.querySelector("[data-dose-hint]");
    var typed = input.value;
    var dose = parseFloat(typed.replace(",", ".")) || 0;

    // Already saved: nothing here can be sent again while it plays.
    form.inert = true;
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    stage.scrollIntoView({ block: "nearest" });
    hint.textContent = dose ? "✓ " + text(dose) + " U logged" : "✓ Logged";
    stage.classList.add("dose_stage_on");

    // Small enough to see it whole, from the needle to the button.
    var style = getComputedStyle(pens);
    var tip = parseFloat(style.getPropertyValue("--pen-tip")) / 100;
    var shown = pens.offsetWidth * (1 - tip);
    var scale = (stage.offsetWidth - SKIN_EDGE - 56) / shown;
    var right = parseFloat(style.right) || 0;
    var push = stage.offsetWidth - right - shown * scale - SKIN_EDGE;
    var far = "translateX(0) scale(" + scale + ")";
    var near = "translateX(" + -push + "px) scale(" + scale + ")";
    var motion = pens.animate(
      [
        { transform: "none", offset: 0, easing: "cubic-bezier(.3,.8,.3,1)" },
        { transform: far, offset: 0.34, easing: "ease-in" },
        { transform: near, offset: 0.46 },
        { transform: near, offset: 0.84, easing: "ease-out" },
        { transform: far, offset: 1 },
      ],
      { duration: 1350, fill: "forwards" }
    );

    return new Promise(function (resolve) {
      var done = false;
      function count() {
        if (done) return;
        var at = (motion.currentTime || 0) / 1350;
        if (dose) input.value = text(dose * (1 - Math.min(Math.max((at - 0.48) / 0.32, 0), 1)));
        requestAnimationFrame(count);
      }
      function finish() {
        if (done) return;
        done = true;
        document.removeEventListener("pointerdown", finish, true);
        resolve();
        // Left as it was, in case the page behind is not repainted.
        window.setTimeout(function () {
          motion.cancel();
          input.value = typed;
          form.inert = false;
          stage.classList.remove("dose_stage_on");
        }, 400);
      }
      motion.onfinish = finish;
      window.setTimeout(finish, 2000); // a page in the background does not animate
      document.addEventListener("pointerdown", finish, true);
      requestAnimationFrame(count);
    });
  };
})();
