// The glucose chart (frontend_conventions.md §9.24, components/glucose_chart.py):
// - The line draws in from left to right, once per card: a wipe of about 1.3 s
//   at the pace of the hours, so it goes on across the gaps (frontend §10).
//   Markers fade in as it passes.
// - In the History, a finger on the chart shows "value · HH:MM" at that point,
//   or "New sensor · warming up" inside a warm-up, plus a dose and a
//   glucometer reading within 10 min.
// - In the History, a tap on a pill, the strip or a drop focuses it (§9.24).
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
      // What is within 10 min of the finger and the chart draws without its
      // number: a dose (basal is not drawn at all) and a glucometer reading.
      var nearest = function (list) {
        var found = null;
        (list || []).forEach(function (d) {
          if (Math.abs(d[0] - t) <= 1 / 6 && (found === null || Math.abs(d[0] - t) < Math.abs(found[0] - t))) found = d;
        });
        return found;
      };
      var dose = nearest(data.doses);
      if (dose) label += " · " + dose[1] + " " + dose[2];
      var meter = nearest(data.meters);
      if (meter) label += " · Glucometer " + meter[1];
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
    // A tap (a press that did not slide) may focus a glucometer drop.
    var down = null;
    area.addEventListener("pointerdown", function (event) {
      down = [event.clientX, event.clientY];
      move(event);
    });
    area.addEventListener("click", function (event) {
      event.stopPropagation();
      if (down && Math.abs(event.clientX - down[0]) + Math.abs(event.clientY - down[1]) > 8) return;
      if (svg.__dbTap) svg.__dbTap(event);
    });
    area.addEventListener("pointerleave", function () { tip.style.display = "none"; });
  }

  // Focus on tap, History only (frontend §9.24): a pill, a stretch of the strip
  // or a drop shows its stretch and the text of the panel under the chart.
  // Tapping it again, or a place of the chart with nothing to focus, goes back.
  function focus(box) {
    var svg = box.querySelector("svg");
    if (!svg || svg.__dbFocus) return;
    var data = JSON.parse(box.getAttribute("data-glucose-chart") || "{}");
    if (!data.focus) return;
    svg.__dbFocus = true;
    var span = data.w - data.padL - data.padR;
    var x = function (t) { return data.padL + (t / 24) * span; };
    var panel = box.parentElement ? box.parentElement.querySelector(".glucose_focus_panel") : null;
    var band = svg.querySelector(".glucose_focus_band");
    var clip = svg.querySelector(".glucose_focus_clip");
    var line = svg.querySelector(".glucose_focus_line");
    var current = null;

    function show(key) {
      current = key && key !== current ? key : null;
      svg.classList.toggle("glucose_focusing", !!current);
      svg.querySelectorAll(".glucose_target").forEach(function (target) {
        target.classList.toggle("glucose_target_on", target.getAttribute("data-focus") === current);
      });
      svg.querySelectorAll("[data-focus-layer]").forEach(function (layer) {
        layer.style.display = layer.getAttribute("data-focus-layer") === current ? "" : "none";
      });
      var stretch = current ? data.focus[current] : null;
      var open = !!(stretch && stretch[1] > stretch[0]);
      if (open) {
        var left = x(stretch[0]), width = x(stretch[1]) - left;
        [band, clip].forEach(function (rect) {
          if (rect) { rect.setAttribute("x", left); rect.setAttribute("width", width); }
        });
      }
      if (band) band.style.display = open ? "" : "none";
      if (line) line.style.display = open ? "" : "none";
      if (panel) {
        panel.hidden = !current;
        panel.querySelectorAll("[data-focus-panel]").forEach(function (block) {
          block.hidden = block.getAttribute("data-focus-panel") !== current;
        });
      }
    }

    svg.addEventListener("click", function (event) {
      var target = event.target.closest("[data-focus]");
      event.stopPropagation();
      if (target && svg.contains(target)) show(target.getAttribute("data-focus"));
      else if (current) show(null);
    });
    // From the scrub (it lies over the drops): the nearest drop within 10.
    svg.__dbTap = function (event) {
      var rect = svg.getBoundingClientRect();
      var px = ((event.clientX - rect.left) / rect.width) * data.w;
      var py = ((event.clientY - rect.top) / rect.height) * (rect.height / rect.width) * data.w;
      var best = null, bestD = 10;
      (data.drops || []).forEach(function (drop) {
        var d = Math.hypot(drop[1] - px, drop[2] - py);
        if (d <= bestD) { best = drop[0]; bestD = d; }
      });
      if (best) show(best === current ? null : best);
      else if (current) show(null);
    };
  }

  function init(root) {
    (root || document).querySelectorAll("[data-glucose-chart]").forEach(function (box) {
      draw(box);
      scrub(box);
      focus(box);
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
