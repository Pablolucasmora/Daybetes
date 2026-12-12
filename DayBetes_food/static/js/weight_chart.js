// The weight charts of the History pop-up (components/history/weight_trend.py,
// frontend_conventions.md §9.14): a finger on a chart shows "kg · day" of the
// nearest weight, as in the glucose chart. The points come in
// `data-weight-chart`, already placed in the chart's units. Delegated, so it
// works for charts that arrive with any swap.
(function () {
  if (window.__dbWeightChartReady) return;
  window.__dbWeightChartReady = true;

  function show(area, event) {
    var box = area.closest("[data-weight-chart]");
    var svg = area.ownerSVGElement;
    if (!box || !svg) return;
    var data = box.__dbWeight || (box.__dbWeight = JSON.parse(box.getAttribute("data-weight-chart") || "{}"));
    var points = data.points || [];
    if (!points.length) return;
    var rect = svg.getBoundingClientRect();
    var px = ((event.clientX - rect.left) / rect.width) * data.w;
    var best = points[0];
    points.forEach(function (p) { if (Math.abs(p[0] - px) < Math.abs(best[0] - px)) best = p; });
    var tip = svg.querySelector(".weight_tip");
    var text = svg.querySelector(".weight_tip_text");
    var bg = svg.querySelector(".weight_tip_bg");
    var line = svg.querySelector(".weight_tip_line");
    var dot = svg.querySelector(".weight_tip_dot");
    tip.style.display = "";
    line.setAttribute("x1", best[0]); line.setAttribute("x2", best[0]);
    dot.setAttribute("cx", best[0]); dot.setAttribute("cy", best[1]);
    text.textContent = best[2];
    var width = best[2].length * 6.1 + 14;
    var left = Math.min(Math.max(best[0] - width / 2, 0), data.w - width);
    // Above the point, or below it when the point is near the top.
    var top = best[1] > 30 ? best[1] - 28 : best[1] + 10;
    bg.setAttribute("x", left); bg.setAttribute("width", width); bg.setAttribute("y", top);
    text.setAttribute("x", left + width / 2); text.setAttribute("y", top + 12.5);
  }

  function hide(area) {
    var svg = area.ownerSVGElement;
    var tip = svg ? svg.querySelector(".weight_tip") : null;
    if (tip) tip.style.display = "none";
  }

  function area(event) {
    return event.target && event.target.closest ? event.target.closest(".weight_scrub") : null;
  }

  ["pointermove", "pointerdown"].forEach(function (type) {
    document.addEventListener(type, function (event) {
      var scrub = area(event);
      if (scrub) show(scrub, event);
    });
  });
  document.addEventListener("pointerout", function (event) {
    var scrub = area(event);
    if (scrub) hide(scrub);
  });
})();
