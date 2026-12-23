// The view of the Food page lives in its URL (frontend_conventions.md §5), so
// that Back comes back to the pill, tab and filters that were showing.
//
// Every request of the list replaces the URL of the current history entry with
// the header's state (it adds no entry). The page has no saved copy
// (hx-history="false"), so coming back asks /food for that URL again.
//
// The search text is health data and does not go in the URL: it is kept in
// sessionStorage with the URL it belongs to, and given back only when that
// entry is reached again with Back (popstate). Opening Food anew starts empty.
//
// Back also returns to where the list was scrolled to, the one page that does
// not come back at its top (§5). Kept in memory with the URL it belongs to.
(function () {
  if (window.__dbFoodView) return;
  window.__dbFoodView = true;

  var STORAGE_KEY = "dbFoodSearch";
  var VIEW_FIELDS = [
    ["food_filter", "filter"],
    ["food_search_mode", "search_mode"],
    ["food_food_mode", "food_mode"],
    ["food_favs_mode", "favs_mode"],
    ["food_recipes_mode", "recipes_mode"],
    ["food_recipes_meal", "meal_type"],
  ];
  var cameBack = false;
  var leftAt = null;       // { url, y }: the Food page left last
  var searchReturnY = null; // where to go once the search that came back is drawn

  function byId(id) {
    return document.getElementById(id);
  }

  function readStored() {
    try {
      return JSON.parse(window.sessionStorage.getItem(STORAGE_KEY) || "null");
    } catch (_) {
      return null;
    }
  }

  function store(url, text) {
    try {
      if (text) {
        window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ url: url, text: text }));
      } else {
        window.sessionStorage.removeItem(STORAGE_KEY);
      }
    } catch (_) {}
  }

  function viewUrl() {
    var params = new URLSearchParams();
    VIEW_FIELDS.forEach(function (pair) {
      var field = byId(pair[0]);
      if (field && field.value) params.set(pair[1], field.value);
    });
    return "/food?" + params.toString();
  }

  function isFoodListRequest(event) {
    var path = event.detail.path || "";
    return path.indexOf("/food/list") === 0 && path.indexOf("/food/list/external") !== 0;
  }

  function here() {
    return window.location.pathname + window.location.search;
  }

  window.addEventListener("popstate", function () {
    cameBack = true;
  });
  // A new page is not a way back, even after going back to another page.
  document.addEventListener("htmx:pushedIntoHistory", function () {
    cameBack = false;
  });

  function rememberScroll() {
    if (document.querySelector("[data-food-view]")) leftAt = { url: here(), y: window.scrollY };
  }

  // Capture: before navigation.js puts the scroll at the top for the new page.
  document.addEventListener("htmx:beforeSwap", function (event) {
    var detail = event.detail || {};
    if (detail.target && detail.target.id === "main_content" && detail.shouldSwap) rememberScroll();
  }, true);
  // Left with a swipe, without a request (navigation.js).
  document.addEventListener("db:page-left", rememberScroll);

  // Where Back would return to on that Food URL; the swipe's preview shows it
  // there before arriving (swipe_nav.js, §13).
  window.dbFoodScroll = function (url) {
    return leftAt && leftAt.url === url ? leftAt.y : 0;
  };

  // Twice: the page can still grow as it settles.
  function scrollBackTo(y) {
    window.scrollTo({ top: y, behavior: "auto" });
    window.requestAnimationFrame(function () { window.scrollTo({ top: y, behavior: "auto" }); });
  }

  // The page just arrived, with its list already in it: the search comes back,
  // and is asked for, only after Back.
  function arrive() {
    var view = document.querySelector("[data-food-view]:not([data-arrived])");
    if (!view) return;
    view.setAttribute("data-arrived", "true");
    var input = byId("food_search_input");
    var stored = readStored();
    var y = window.dbFoodScroll(here());
    searchReturnY = null;
    if (!cameBack) {
      store("", "");
      leftAt = null;
    } else if (stored && stored.url === here() && input && window.htmx) {
      input.value = stored.text;
      searchReturnY = y;
      window.htmx.ajax("GET", "/food/list", { source: input, target: "#food-list", swap: "innerHTML" });
    } else if (y > 0) {
      scrollBackTo(y);
    }
    cameBack = false;
  }

  document.addEventListener("htmx:load", arrive);
  document.addEventListener("htmx:historyRestore", arrive);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", arrive);
  } else {
    arrive();
  }

  document.addEventListener("htmx:configRequest", function (event) {
    if (!isFoodListRequest(event) || !document.querySelector("[data-food-view]")) return;
    var input = byId("food_search_input");

    var url = viewUrl();
    if (here() !== url) {
      // Keeps history.state: it carries dbDepth (navigation.js) and htmx's mark.
      window.history.replaceState(window.history.state, "", url);
    }
    store(url, input ? input.value : "");
  });

  // A new list (a search, a pill, a tab, a filter) starts at the top of the
  // page, so its first results are in view; done just before it is drawn
  // (frontend_conventions.md §5). Results of other sources, added below the
  // list, leave the scroll where it is.
  document.addEventListener("htmx:beforeSwap", function (event) {
    var target = event.detail ? event.detail.target : null;
    if (!target || target.id !== "food-list" || !event.detail.shouldSwap) return;
    if (window.scrollY > 0) window.scrollTo(0, 0);
  });

  document.addEventListener("htmx:afterSettle", function (event) {
    var target = event.detail ? event.detail.target : null;
    if (searchReturnY === null || !target || target.id !== "food-list") return;
    var y = searchReturnY;
    searchReturnY = null;
    if (y > 0) scrollBackTo(y);
  });
})();
