// Entry animations play when something arrives, never when it is only
// repainted (frontend_conventions.md §10).
// - What htmx puts in place of a part of the page (not a whole new page in
//   #main_content) is marked `data-repainted` before it is first drawn, so
//   the food list rows and a page's staggered blocks do not come in again
//   (input.css). htmx says so on each element it has just put in.
// - Unless the request is the user asking for new content (`data-arrives` on
//   what asked: a tab, a filter, the search or `Load more` in Food), or what it
//   replaces said it was waiting for it (the results of other sources): those
//   come in as they arrive, in cascade.
// - A folded section animates its content only when the user opens it
//   (`data-opening`), not when its card is repainted already open.
(function () {
  if (window.__dbEntryMotion) return;
  window.__dbEntryMotion = true;

  var OPENING_MS = 260; // a little more than the animation in input.css

  function isWholePage(detail) {
    var target = detail && detail.target;
    return !!(target && target.id === "main_content");
  }

  function arrives(elt) {
    return !!(elt && elt.getAttribute && elt.getAttribute("data-arrives") === "true");
  }

  function markRepainted(event) {
    if (isWholePage(event.detail)) return;
    var detail = event.detail || {};
    var asker = (detail.requestConfig && detail.requestConfig.elt) || detail.elt;
    if (arrives(asker) || arrives(detail.target)) {
      // A repaint before may have marked the list itself (innerHTML).
      if (detail.target && detail.target.removeAttribute) detail.target.removeAttribute("data-repainted");
      return;
    }
    var elt = event.target;
    if (elt && elt.nodeType === 1 && elt.id !== "main_content") elt.setAttribute("data-repainted", "");
  }

  function markOpening(event) {
    var summary = event.target && event.target.closest ? event.target.closest("summary") : null;
    var details = summary ? summary.parentElement : null;
    if (!details || details.tagName !== "DETAILS" || details.open) return;
    details.setAttribute("data-opening", "");
    window.setTimeout(function () { details.removeAttribute("data-opening"); }, OPENING_MS);
  }

  document.addEventListener("htmx:afterSwap", markRepainted);
  document.addEventListener("htmx:oobAfterSwap", markRepainted);
  // Capture: before the browser opens it, and whatever the summary's own
  // handlers do.
  document.addEventListener("click", markOpening, true);
})();
