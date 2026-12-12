// The glucose chart (frontend_conventions.md §9.24, components/glucose_chart.py):
// - The line draws in from left to right, once per card: a wipe of about 1.3 s
//   at the pace of the hours, so it goes on across the gaps (frontend §10).
//   Markers fade in as it passes.
// - In the History, a finger on the chart shows "value · HH:MM" at that point,
//   or "New sensor · warming up" inside a warm-up, plus a dose within 10 min.
// - The Glucose / Macros / Fitness tabs of the History card, page only. The open
//   one stays while the History is open (from day to day, or back from a meal
//   or a workout); coming in again starts at Glucose (frontend §9.14).
// - `glucoseImported` (HX-Trigger of the import and of "Real dose?"): gives the
//   notice and repaints every card with `data-glucose-refresh`; in the History
//   the whole day is asked for again so the list shows the doses too.
// - The import form is left clean after each upload.
// - Until it is drawn the line is hidden, so it never flashes complete first.
(function () {
  if (window.__dbGlucoseChartReady) return;
  window.__dbGlucoseChartReady = true;

  var DRAW_MS = 1300;
  var reduced = function () {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  };

  function hhmm(hours) {
    var h = Math.floor(hours);
    var m = Math.round((hours - h) * 60);
    if (m === 60) { h += 1; m = 0; }
    return String(h % 24).padStart(2, "0") + ":" + String(m).padStart(2, "0");
  }

  // A wipe from left to right: the line shows up hour after hour at the same
  // pace, gaps (warm-up, lost Bluetooth) included, so the draw never stops or
  // starts again at a cut. Each marker fades in when the wipe reaches it.
  function draw(box) {
    if (box.__dbDrawn) return;
    box.__dbDrawn = true;
    var svg = box.querySelector("svg");
    var path = svg ? svg.querySelector(".glucose_line") : null;
    if (!path || reduced()) {
      box.classList.add("glucose_drawn");
      return;
    }
    var data = JSON.parse(box.getAttribute("data-glucose-chart") || "{}");
    var left = data.padL || 0;
    var full = (data.w || 0) - left - (data.padR || 0);
    var ns = "http://www.w3.org/2000/svg";
    var id = "glucose_wipe_" + Math.random().toString(36).slice(2);
    var clip = document.createElementNS(ns, "clipPath");
    clip.setAttribute("id", id);
    var rect = document.createElementNS(ns, "rect");
    rect.setAttribute("x", left - 4);
    rect.setAttribute("y", -50);
    rect.setAttribute("width", 0);
    rect.setAttribute("height", 1000);
    clip.appendChild(rect);
    svg.appendChild(clip);
    path.setAttribute("clip-path", "url(#" + id + ")");

    // Where each marker is on screen, in chart units: getBBox() would miss the
    // translate of a pill's group.
    var frame = svg.getBoundingClientRect();
    var unit = (data.w || frame.width) / frame.width;
    svg.querySelectorAll(".glucose_marker").forEach(function (marker) {
      var at = marker.getBoundingClientRect();
      var centre = (at.left + at.width / 2 - frame.left) * unit;
      var share = Math.min(Math.max((centre - left) / full, 0), 1);
      marker.style.setProperty("--glucose-at", Math.round(share * DRAW_MS) + "ms");
    });
    box.classList.add("glucose_drawn");

    // A native SVG animation, on the same clock as the markers' CSS delays.
    var grow = document.createElementNS(ns, "animate");
    grow.setAttribute("attributeName", "width");
    grow.setAttribute("from", "0");
    grow.setAttribute("to", String(full + 8));
    grow.setAttribute("dur", DRAW_MS + "ms");
    grow.setAttribute("begin", "indefinite");
    grow.setAttribute("fill", "freeze");
    rect.appendChild(grow);
    grow.addEventListener("endEvent", function () {
      path.removeAttribute("clip-path");
      clip.remove();
    });
    grow.beginElement();
  }

  function scrub(box) {
    var svg = box.querySelector("svg");
    var area = svg ? svg.querySelector(".glucose_scrub") : null;
    if (!area || area.__dbScrub) return;
    area.__dbScrub = true;
    var data = JSON.parse(box.getAttribute("data-glucose-chart") || "{}");
    var points = data.points || [];
    var span = data.w - data.padL - data.padR;
    var x = function (t) { return data.padL + (t / 24) * span; };
    var y = function (v) {
      var c = Math.min(Math.max(v, data.yMin), data.yMax);
      return data.padT + (1 - (c - data.yMin) / (data.yMax - data.yMin)) * (data.plotB - data.padT);
    };
    var tip = svg.querySelector(".glucose_tip");
    var line = svg.querySelector(".glucose_tip_line");
    var dot = svg.querySelector(".glucose_tip_dot");
    var bg = svg.querySelector(".glucose_tip_bg");
    var text = svg.querySelector(".glucose_tip_text");

    function move(event) {
      event.stopPropagation();
      var rect = svg.getBoundingClientRect();
      var px = ((event.clientX - rect.left) / rect.width) * data.w;
      var t = ((px - data.padL) / span) * 24;
      var warm = (data.warmups || []).some(function (w) { return t >= w[0] && t <= w[1]; });
      var X = px, Y = null, label;
      if (warm) {
        label = "New sensor · warming up";
      } else {
        var best = null;
        points.forEach(function (p) {
          if (best === null || Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
        });
        if (!best || Math.abs(best[0] - t) > data.gap) {
          tip.style.display = "none";
          return;
        }
        X = x(best[0]); Y = y(best[1]); label = best[1] + " · " + hhmm(best[0]);
      }
      // A dose within 10 min of the finger, as its dot may carry no units.
      var dose = null;
      (data.doses || []).forEach(function (d) {
        if (Math.abs(d[0] - t) <= 1 / 6 && (dose === null || Math.abs(d[0] - t) < Math.abs(dose[0] - t))) dose = d;
      });
      if (dose) label += " · " + dose[1] + " " + dose[2];
      tip.style.display = "";
      line.setAttribute("x1", X); line.setAttribute("x2", X);
      dot.style.display = Y === null ? "none" : "";
      if (Y !== null) { dot.setAttribute("cx", X); dot.setAttribute("cy", Y); }
      text.textContent = label;
      var width = label.length * 6.1 + 14;
      var left = Math.min(Math.max(X - width / 2, 0), data.w - width);
      bg.setAttribute("x", left); bg.setAttribute("width", width); text.setAttribute("x", left + width / 2);
    }
    area.addEventListener("pointermove", move);
    area.addEventListener("pointerdown", move);
    area.addEventListener("click", function (event) { event.stopPropagation(); });
    area.addEventListener("pointerleave", function () { tip.style.display = "none"; });
  }

  function init(root) {
    (root || document).querySelectorAll("[data-glucose-chart]").forEach(function (box) {
      draw(box);
      scrub(box);
    });
  }

  // Tabs of the History card (frontend §9.14).
  document.addEventListener("click", function (event) {
    var button = event.target.closest ? event.target.closest("[data-history-tab]") : null;
    if (!button) return;
    openTab = button.getAttribute("data-history-tab");
    showTab(openTab);
  });

  var openTab = "glucose";

  function showTab(tab) {
    document.querySelectorAll("[data-history-panel]").forEach(function (panel) {
      var names = panel.getAttribute("data-history-panel").split(" ");
      panel.classList.toggle("hidden", names.indexOf(tab) === -1);
    });
    document.querySelectorAll("[data-history-tab]").forEach(function (other) {
      var on = other.getAttribute("data-history-tab") === tab;
      other.classList.toggle("glucose_tab_on", on);
      other.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (tab === "glucose") init(document);
  }

  // After a swap: the new day comes with Glucose open.
  function keepTab() {
    if (document.getElementById("history_day")) {
      if (openTab !== "glucose") showTab(openTab);
    } else if (window.location.pathname.indexOf("/history") !== 0) {
      openTab = "glucose";
    }
  }
  document.body.addEventListener("htmx:afterSwap", keepTab);
  // Again once settled: htmx gives the elements with an id their own classes back then.
  document.body.addEventListener("htmx:afterSettle", keepTab);
  document.body.addEventListener("htmx:historyRestore", keepTab);

  document.body.addEventListener("glucoseImported", function (event) {
    var detail = event && event.detail ? event.detail : {};
    if (detail.notice && window.dbShowAppNotice) window.dbShowAppNotice(detail.notice);
    if (detail.modal && window.dbCloseModal) window.dbCloseModal(detail.modal);
    if (!window.htmx) return;
    var day = document.getElementById("history_day");
    if (day) {
      // The History: the list shows the doses too, so the whole day comes again.
      window.htmx.ajax("GET", window.location.pathname + window.location.search, {
        target: "#history_day", select: "#history_day", swap: "outerHTML",
      });
      return;
    }
    document.querySelectorAll("[data-glucose-refresh]").forEach(function (card) {
      window.htmx.ajax("GET", card.getAttribute("data-glucose-refresh"), { target: card, swap: "outerHTML" });
    });
  });

  document.body.addEventListener("htmx:afterRequest", function (event) {
    var form = event.detail && event.detail.elt;
    if (form && form.matches && form.matches("[data-glucose-import]")) form.reset();
  });

  // Drawn as soon as the card is in the page: until then the line is hidden
  // (input.css), so a new day never shows its whole curve for an instant
  // before the wipe. Again after settling, for what arrives then.
  document.body.addEventListener("htmx:afterSwap", function () { init(document); });
  document.body.addEventListener("htmx:afterSettle", function (event) {
    init(event.detail && event.detail.elt ? event.detail.elt.parentNode || document : document);
  });
  // The swipe preview has no scripts and nothing in it moves (frontend §13):
  // its chart shows complete.
  document.addEventListener("db:swipe-preview", function (event) {
    var root = event.detail && event.detail.root;
    if (!root) return;
    root.querySelectorAll("[data-glucose-chart]").forEach(function (box) { box.classList.add("glucose_drawn"); });
  });
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { init(document); });
  } else {
    init(document);
  }
})();
