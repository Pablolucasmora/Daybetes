// The floating cart button (#cart_button) is hidden on every page whose content
// carries data-hide-cart="true" (frontend_conventions.md §14): checked on each
// new page, whatever opened it (the island, a link, Back, a swipe, a reload).
// It says `dbCartShown` each time it shows again, so its text is asked for
// anew; and the cart's container rises from the bottom when it is tapped
// (§10 and §14).
// The last text it showed is kept in this browser and written before the
// first paint (layout.py), so a reload shows it and not "Cart" (§14).
(function () {
  if (window.__dbCartButton) return;
  window.__dbCartButton = true;

  function setVisible(cart, visible) {
    if (cart.__hideTimer) {
      window.clearTimeout(cart.__hideTimer);
      cart.__hideTimer = null;
    }
    if (visible) {
      if (cart.__hidden) document.body.dispatchEvent(new CustomEvent("dbCartShown"));
      cart.__hidden = false;
      cart.style.visibility = "";
      cart.style.opacity = "";
      cart.style.pointerEvents = "";
      cart.classList.remove("invisible", "opacity-0", "pointer-events-none");
      cart.classList.add("opacity-100");
      return;
    }
    cart.__hidden = true;
    cart.style.visibility = "";
    cart.classList.remove("opacity-100");
    cart.classList.add("opacity-0", "pointer-events-none");
    cart.__hideTimer = window.setTimeout(function () {
      cart.classList.add("invisible");
      cart.__hideTimer = null;
    }, 110);
  }

  // `root`: the content that decides, the page shown by default; a swipe
  // passes the page it is about to show (swipe_nav.js, §13).
  function sync(root) {
    var cart = document.getElementById("cart_button");
    if (!cart) return;
    var content = root && root.querySelector ? root : document.getElementById("main_content");
    var hide = quickHidden || !!(content && content.querySelector("[data-hide-cart='true']"));
    setVisible(cart, !hide);
  }

  window.dbSyncCartButton = sync;

  // The quick mode with no meal in the cart hides it on every page
  // (frontend §9.27): GET /cart/visibility answers in this event.
  // The last answer is kept, so a reload starts hidden (layout.py).
  var HIDDEN_KEY = "db_cart_quick_hidden";
  var quickHidden = false;
  try { quickHidden = window.localStorage.getItem(HIDDEN_KEY) === "1"; } catch (_) {}

  // ---- The cart rises from the bottom, and sinks when left (§10, §14) ----
  // The cart's container (#cart_body) moves in the real page, under the
  // island (fixed, above everything), so the island keeps its glass and its
  // shadow and the empty cart moves the same as a full one.
  // - Coming in: a copy of the page left fades away in a layer of its own,
  //   over the cart's page and under the island, while the container rises
  //   (`data-cart-rise`). No view transition: its pictures of the page have no
  //   live glass, and the island turned see-through for a moment.
  // - Leaving: the container sinks first (`data-cart-sink`) and the page
  //   reached is drawn when it has gone, with its usual entry. The request
  //   goes out at once, so the sink hides the wait instead of adding to it.
  // Both marks sit on <html>, outside the page htmx keeps for Back.
  // With reduced motion, the cart comes and goes as any other page.
  var MOVE_MS = 480;     // the rise and the sink in input.css
  var FADE_MS = 220;     // the page left fading, as in input.css
  var STUCK_MS = 4000;   // a sink no page answered: the cart comes back
  var root = document.documentElement;
  var growing = false;
  var sinkAt = 0;
  var sinkTimer = null;

  function canGrow() {
    return window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
  }

  // The floating button, or another that opens the cart the same way
  // (`data-cart-open`: DiaBot's bar, §9.11), with its rise and its preload.
  function isCartRequest(config) {
    var elt = config && config.elt;
    return !!(elt && (elt.id === "cart_button" || (elt.hasAttribute && elt.hasAttribute("data-cart-open"))));
  }

  function isPreload(config) {
    var headers = (config && config.headers) || {};
    return headers["HX-Preloaded"] === "true";
  }

  // Asked by navigation.js before it puts the page at the top: the cart goes
  // up when it is in place, and a page reached from it when it has sunk.
  window.dbCartWillGrow = function (config) {
    return (isCartRequest(config) && canGrow()) || sinkAt > 0;
  };

  // Where DiaBot was when the cart was opened from it: Back from the cart
  // brings the chat back there, not to its top nor its last turn (§9.11,
  // user's request of 2026-12-18). DiaBot keeps no copy in history, so it is
  // remembered here, as the cart is asked for.
  var leftAt = null;

  function here() {
    return window.location.pathname + window.location.search;
  }

  function rememberLeft(event) {
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    if (!isCartRequest(config) || isPreload(config)) return;
    leftAt = document.getElementById("assistant_thread") ? { url: here(), y: window.scrollY } : null;
    // Set on the page left: the browser keeps it per history entry, and
    // decides by the entry it goes back to.
    setRestoration("manual");
  }

  // The page reached from the cart: DiaBot and Food where they were left, any
  // other page at its top. Again on the next frame, once its meal's foods have folded.
  function landBack(url) {
    var back = leftAt;
    leftAt = null;
    var y = back && back.url === url && document.getElementById("assistant_thread") ? back.y : 0;
    if (!y && typeof window.dbFoodScroll === "function") y = window.dbFoodScroll(url);
    window.scrollTo({ top: y, behavior: "auto" });
    if (y) window.requestAnimationFrame(function () { window.scrollTo({ top: y, behavior: "auto" }); });
  }

  // Going back from the cart, the browser does not put back the scroll of
  // the page it reaches: it did so at once, over the cart still sinking,
  // which jumped. Where that page lands is decided here (landBack). Once
  // landed, the browser's own again.
  function setRestoration(mode) {
    if ("scrollRestoration" in window.history) window.history.scrollRestoration = mode;
  }

  // DiaBot puts itself at its last turn (assistant_page.py) and Food where it
  // was left (food_view.js), so they keep the browser out too.
  function syncRestoration() {
    var own = document.querySelector("#main_content #cart_body, #main_content #assistant_thread, #main_content [data-food-view]");
    setRestoration(own ? "manual" : "auto");
  }

  // Asked by dbBack (navigation.js): the cart sinks from where it is, so the
  // page is not put at the top first.
  window.dbCartWillSink = function () {
    return leavingCart();
  };

  function mark(name, ms) {
    root.setAttribute(name, "");
    window.setTimeout(function () { root.removeAttribute(name); }, ms);
  }

  // ---- Coming in ----

  // The page left, copied where it is into a layer that fades away. A copy
  // and not the page itself: htmx keeps the page for Back right after this.
  // Its ids go, so nothing finds it twice, and it takes no touches.
  function fadeLeftPage(main) {
    if (!main.firstElementChild) return;
    var rect = main.getBoundingClientRect();
    var layer = main.cloneNode(true);
    layer.removeAttribute("id");
    layer.removeAttribute("hx-history-elt");
    layer.removeAttribute("data-enter");
    layer.querySelectorAll("[id]").forEach(function (node) { node.removeAttribute("id"); });
    layer.className += " db_cart_leaving";
    layer.setAttribute("aria-hidden", "true");
    layer.inert = true;
    layer.style.cssText = "position:fixed;margin:0;left:" + rect.left + "px;top:" + rect.top +
      "px;width:" + rect.width + "px;";
    document.body.appendChild(layer);
    window.setTimeout(function () { layer.remove(); }, FADE_MS + 60);
  }

  function startGrowing() {
    var main = document.getElementById("main_content");
    if (!main) return;
    fadeLeftPage(main);
    main.setAttribute("data-enter", "cart");
    growing = true;
  }

  // The cart asked to the server: the layer goes in as its answer is drawn.
  function growOnSwap(event) {
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    if (!detail.shouldSwap || !detail.target || detail.target.id !== "main_content") return;
    if (!isCartRequest(config) || isPreload(config) || !canGrow()) return;
    startGrowing();
  }

  // The cart kept in memory (§12): drawn from there, as htmx would draw it.
  function growFromMemory(event) {
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    if (!isCartRequest(config) || isPreload(config) || !window.dbPageCache) return;
    var html = window.dbPageCache.get(CART_URL);
    if (html === null) return;
    event.preventDefault();
    if (!canGrow()) {
      window.dbPageCache.show(CART_URL, html);
      return;
    }
    startGrowing();
    window.dbPageCache.show(CART_URL, html);
  }

  // ---- Leaving ----

  // Leaving the cart, unless a swipe is carrying the page (it has its own
  // movement, §13) or the cart is only being redrawn.
  function leavingCart(url) {
    var main = document.getElementById("main_content");
    if (!canGrow() || !main || main.style.transform || main.hasAttribute("data-swipe")) return false;
    if (url && /^\/cart(\/|\?|$)/.test(url)) return false;
    return !!main.querySelector("#cart_body");
  }

  function startSink() {
    sinkAt = Date.now();
    root.setAttribute("data-cart-sink", "");
    window.clearTimeout(sinkTimer);
    sinkTimer = window.setTimeout(stopSink, MOVE_MS + STUCK_MS);
  }

  function stopSink() {
    window.clearTimeout(sinkTimer);
    sinkTimer = null;
    sinkAt = 0;
    root.removeAttribute("data-cart-sink");
  }

  function sinkLeft() {
    return Math.max(0, MOVE_MS - (Date.now() - sinkAt));
  }

  // A page asked to the server (the island, a link, Back with nothing
  // behind): the sink starts as the request goes out.
  function beforeSend(event) {
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    if (!detail.target || detail.target.id !== "main_content") return;
    if (String(config.verb || "get").toLowerCase() !== "get" || isPreload(config)) return;
    if (leavingCart(config.path)) startSink();
  }

  // Its answer waits for the sink to end.
  function beforeSwap(event) {
    var detail = event.detail || {};
    if (!sinkAt || !detail.target || detail.target.id !== "main_content") return;
    if (!detail.shouldSwap) {
      stopSink();
      return;
    }
    detail.swapOverride = (detail.swapOverride || "innerHTML") + " swap:" + sinkLeft() + "ms";
  }

  function afterRequest(event) {
    var detail = event.detail || {};
    if (sinkAt && detail.target && detail.target.id === "main_content" && !detail.successful) stopSink();
  }

  // Back to a page in the history (Back, the browser's back). htmx would draw
  // it at once, so its restore is taken over: the page htmx kept is drawn as
  // htmx draws it, once the cart has sunk...
  function historyHit(event) {
    var detail = event.detail || {};
    if (!detail.item || !detail.historyElt || !leavingCart(detail.path) || !window.htmx) return;
    event.preventDefault();
    startSink();
    window.setTimeout(function () {
      // htmx's own restore gives its swap no target, so the sink ends here.
      stopSink();
      window.scrollTo({ top: 0, behavior: "auto" });
      window.htmx.swap(detail.historyElt, detail.item.content, detail.swapSpec,
        { contextElement: detail.historyElt, title: detail.item.title });
      if (window.dbHistory) window.dbHistory.setCurrent(detail.path);
      window.htmx.trigger(document.body, "htmx:historyRestore", detail);
      landBack(detail.path);
    }, sinkLeft());
  }

  // ...and one it did not keep (Food) is asked for meanwhile, as swipe_nav.js
  // does, and drawn when both are done.
  function historyMiss(event) {
    var detail = event.detail || {};
    var url = detail.path;
    if (!url || !leavingCart(url) || !window.dbPageCache) return;
    event.preventDefault();
    startSink();
    window.dbPageCache.load(url).then(function (html) {
      window.setTimeout(function () {
        stopSink();
        if (html === null || !window.dbPageCache.restore(url, html)) {
          window.location.reload();
          return;
        }
        landBack(url);
      }, sinkLeft());
    });
  }

  // Inside the swap: the cart at the top and rising, the button already gone
  // from the new screen; or the page reached from the cart, at the top.
  function afterSwap(event) {
    var target = event.detail ? event.detail.target : null;
    if (!target || target.id !== "main_content") return;
    if (sinkAt) {
      stopSink();
      window.scrollTo({ top: 0, behavior: "auto" });
    }
    if (!growing) {
      // Removed only when the next page arrives: removing it earlier would
      // play the cart's own entry after the rise.
      target.removeAttribute("data-enter");
      return;
    }
    growing = false;
    window.scrollTo({ top: 0, behavior: "auto" });
    var cart = document.getElementById("cart_button");
    if (cart) cart.classList.add("invisible");
    mark("data-cart-rise", MOVE_MS + 100);
  }

  // ---- The cart kept in memory (§12) ----
  // Asked for 300 ms after a page with the button arrives, and again after a
  // save, so a tap never waits for the network: a pure read, kept 60 s and
  // never past a save (page_cache.js).
  var CART_URL = "/cart";
  var PRELOAD_MS = 300;
  var preloadTimer = null;

  function preloadCart() {
    window.clearTimeout(preloadTimer);
    preloadTimer = window.setTimeout(function () {
      var cart = document.getElementById("cart_button");
      var opener = cart && !cart.__hidden ? cart : document.querySelector("[data-cart-open]");
      if (!opener || !window.dbPageCache) return;
      if (document.visibilityState !== "visible") return;
      window.dbPageCache.load(CART_URL);
    }, PRELOAD_MS);
  }

  // The button's last text, kept so a reload writes it before the first paint
  // (layout.py); forgotten on a page with no button (the login after logging
  // out), so another account never sees it. So are whether the quick mode hid
  // it and the dot of Food to review (layout.py).
  var TEXT_KEY = "db_cart_text";
  var ACCOUNT_KEYS = [TEXT_KEY, HIDDEN_KEY, "db_review_dot"];

  function keepText(event) {
    var target = event.detail ? event.detail.target : null;
    if (!target || target.id !== "cart_summary") return;
    try { window.localStorage.setItem(TEXT_KEY, target.innerHTML); } catch (_) {}
  }

  function bind() {
    if (!document.getElementById("cart_button")) {
      ACCOUNT_KEYS.forEach(function (key) {
        try { window.localStorage.removeItem(key); } catch (_) {}
      });
    }
    document.body.addEventListener("htmx:afterSwap", keepText);
    sync();
    document.body.addEventListener("htmx:beforeRequest", rememberLeft);
    document.body.addEventListener("htmx:beforeRequest", growFromMemory);
    document.body.addEventListener("htmx:beforeSend", beforeSend);
    document.body.addEventListener("htmx:beforeSwap", beforeSwap);
    document.body.addEventListener("htmx:beforeSwap", growOnSwap);
    document.body.addEventListener("htmx:afterRequest", afterRequest);
    document.body.addEventListener("htmx:historyCacheHit", historyHit);
    document.body.addEventListener("htmx:historyCacheMiss", historyMiss);
    document.body.addEventListener("htmx:afterSwap", function (event) { sync(); afterSwap(event); syncRestoration(); preloadCart(); });
    document.body.addEventListener("dbDataChanged", preloadCart);
    document.body.addEventListener("cartVisibility", function (event) {
      quickHidden = !!(event.detail && event.detail.hidden);
      try { window.localStorage.setItem(HIDDEN_KEY, quickHidden ? "1" : "0"); } catch (_) {}
      sync();
    });
    document.body.addEventListener("htmx:historyRestore", function () { sync(); syncRestoration(); preloadCart(); });
    syncRestoration();
    preloadCart();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
