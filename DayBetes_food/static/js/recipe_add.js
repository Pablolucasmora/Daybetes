// A recipe added to a meal, from its page or the + of its row
// (frontend_conventions.md §9.7): the page does not show the meal, so a notice says so.
(function () {
  if (window.__dbRecipeAddReady) return;
  window.__dbRecipeAddReady = true;

  document.body.addEventListener("recipeAdded", function () {
    if (window.dbShowAppNotice) window.dbShowAppNotice("Added to the meal");
  });
})();
