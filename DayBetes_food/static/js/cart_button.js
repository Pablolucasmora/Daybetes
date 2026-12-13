// The floating cart button (#cart_button) is hidden on every page whose content
// carries data-hide-cart="true" (frontend_conventions.md §14): checked on each
// new page, whatever opened it (the island, a link, Back, a swipe, a reload).
// It says `dbCartShown` each time it shows again, so its text is asked for
// anew; and the cart's container rises from the bottom when it is tapped (a
// view transition, §10 and §14).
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
  var quickHidden = false;

  // ---- The cart rises from the bottom, and sinks when left (§10, §14) ----
  // htmx wraps the swap in a view transition (hx-swap `transition:true`). The
  // cart's container (#cart_body) carries the name `cart-sheet` in the new
  // picture, so it rises on its own at its real size while the page left and
  // the cart's background crossfade (input.css, `db-cart-rise`). Leaving the
  // cart plays the same backwards: the container carries the name in the old
  // picture and sinks (`db-cart-sink`). Without view transitions, or with
  // reduced motion, the cart comes and goes as any other page.
  var growing = false;
  var leaving = false;
  var GROW_MS = 700;  // the 480 ms rise or sink and some margin
  var root = document.documentElement;

  function canGrow() {
    return typeof document.startViewTransition === "function" &&
      window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
  }

  function isCartRequest(config) {
    return !!(config && config.elt && config.elt.id === "cart_button");
  }

  // Asked by navigation.js before it puts the page at the top: this one goes
  // up inside the transition instead.
  window.dbCartWillGrow = function (config) {
    return isCartRequest(config) && canGrow();
  };

  // The island stays above everything, as outside the animation: the cart's
  // picture is cut with a hole the island's shape (its pill, and DiaBot's
  // circle when it bulges, §9.11), so the cart passes behind it and is seen
  // under it. In the coordinates of `box`, the cart's container.
  function islandHole(box) {
    var island = document.getElementById("floating_island");
    var pill = island ? island.querySelector(".island_glass, .web_glass") : null;
    if (!pill) return "none";
    var p = pill.getBoundingClientRect();
    var L = p.left - box.left - 1, R = p.right - box.left + 1;
    var T = p.top - box.top - 1, B = p.bottom - box.top + 1;
    var hr = (B - T) / 2, cx = (L + R) / 2;
    var bump = pill.classList.contains("island_glass") ?
      parseFloat(window.getComputedStyle(island).getPropertyValue("--bump-d")) || 0 : 0;
    var r = bump / 2 + 1;
    var m = 40;  // room for the cards' shadows
    var outer = "M" + -m + " " + -m + "H" + (box.width + m) + "V" + (box.height + m) + "H" + -m + "Z";
    var hole;
    if (r > hr) {
      var dx = Math.sqrt(r * r - hr * hr);
      hole = "M" + (L + hr) + " " + T + "H" + (cx - dx) + "A" + r + " " + r + " 0 0 1 " + (cx + dx) + " " + T +
        "H" + (R - hr) + "A" + hr + " " + hr + " 0 0 1 " + (R - hr) + " " + B +
        "H" + (cx + dx) + "A" + r + " " + r + " 0 0 1 " + (cx - dx) + " " + B +
        "H" + (L + hr) + "A" + hr + " " + hr + " 0 0 1 " + (L + hr) + " " + T + "Z";
    } else {
      hole = "M" + (L + hr) + " " + T + "H" + (R - hr) + "A" + hr + " " + hr + " 0 0 1 " + (R - hr) + " " + B +
        "H" + (L + hr) + "A" + hr + " " + hr + " 0 0 1 " + (L + hr) + " " + T + "Z";
    }
    return 'path(evenodd, "' + outer + " " + hole + '")';
  }

  // Names the cart's container and cuts the island out of it.
  function markSheet(body) {
    body.style.viewTransitionName = "cart-sheet";
    root.style.setProperty("--db-cart-clip", islandHole(body.getBoundingClientRect()));
  }

  function clearLater() {
    window.setTimeout(function () {
      root.removeAttribute("data-vt");
      root.style.removeProperty("--db-cart-clip");
      var sheet = document.getElementById("cart_body");
      if (sheet) sheet.style.viewTransitionName = "";
    }, GROW_MS);
  }

  // Leaving the cart, unless a swipe is carrying the page (it has its own
  // movement, §13) or the cart is only being redrawn.
  function leavingCart(url) {
    var main = document.getElementById("main_content");
    if (!canGrow() || !main || main.style.transform) return null;
    if (url && /^\/cart(\/|\?|$)/.test(url)) return null;
    var body = main.querySelector("#cart_body");
    return body || null;
  }

  var SINK_MS = 480;  // the sink in input.css

  function startLeaving(body) {
    markSheet(body);
    root.setAttribute("data-vt", "cart-out");
    // The button stays hidden until the cart has sunk, then fades in.
    root.setAttribute("data-cart-wait", "");
    window.setTimeout(function () { root.removeAttribute("data-cart-wait"); }, SINK_MS);
    leaving = false;
    clearLater();
  }

  // The swap that leaves the cart goes in a view transition. htmx starts the
  // transition as it swaps, in the same call, so a mark not taken by then
  // (a swipe answered the page itself, §13) is dropped.
  function leaveWithTransition() {
    leaving = true;
    window.setTimeout(function () { leaving = false; }, 0);
  }

  // A page asked to the server (the island, a link, Back with nothing
  // behind).
  function beforeSwap(event) {
    var detail = event.detail || {};
    if (!detail.target || detail.target.id !== "main_content" || !detail.shouldSwap) return;
    var config = detail.requestConfig || {};
    if (!leavingCart(config.path)) return;
    detail.swapOverride = (detail.swapOverride || "innerHTML") + " transition:true";
    leaveWithTransition();
  }

  // Back to a page in the history (Back, the browser's back): htmx puts back
  // the page it kept, or the one it asks for when it kept none (Food, which
  // asks not to be kept); both tell their swap here before doing it.
  function beforeHistorySwap(event) {
    var detail = event.detail || {};
    if (!detail.swapSpec || !leavingCart(detail.path)) return;
    detail.swapSpec.transition = true;
    leaveWithTransition();
  }

  function beforeTransition(event) {
    if (leaving) {
      var body = leavingCart(null);
      if (body) startLeaving(body);
      else leaving = false;
      return;
    }
    var cart = event.target;
    if (!cart || cart.id !== "cart_button") return;
    if (!canGrow()) {
      event.preventDefault();
      return;
    }
    root.setAttribute("data-vt", "cart");
    var main = document.getElementById("main_content");
    if (main) main.setAttribute("data-enter", "cart");
    growing = true;
  }

  // Inside the transition's update: the cart at the top, the button already
  // gone from the new screen, and the mark dropped once the rise is over.
  function afterSwap(event) {
    var target = event.detail ? event.detail.target : null;
    if (!target || target.id !== "main_content") return;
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
    var body = document.getElementById("cart_body");
    if (body) markSheet(body);
    clearLater();
  }

  // The button's last text, kept so a reload writes it before the first paint
  // (layout.py); forgotten on a page with no button (the login after logging
  // out), so another account never sees it.
  var TEXT_KEY = "db_cart_text";

  function keepText(event) {
    var target = event.detail ? event.detail.target : null;
    if (!target || target.id !== "cart_summary") return;
    try { window.localStorage.setItem(TEXT_KEY, target.innerHTML); } catch (_) {}
  }

  function bind() {
    if (!document.getElementById("cart_button")) {
      try { window.localStorage.removeItem(TEXT_KEY); } catch (_) {}
    }
    document.body.addEventListener("htmx:afterSwap", keepText);
    sync();
    document.body.addEventListener("htmx:beforeTransition", beforeTransition);
    document.body.addEventListener("htmx:beforeSwap", beforeSwap);
    document.body.addEventListener("htmx:historyCacheHit", beforeHistorySwap);
    document.body.addEventListener("htmx:historyCacheMissLoad", beforeHistorySwap);
    document.body.addEventListener("htmx:afterSwap", function (event) { sync(); afterSwap(event); });
    document.body.addEventListener("cartVisibility", function (event) {
      quickHidden = !!(event.detail && event.detail.hidden);
      sync();
    });
    document.body.addEventListener("htmx:historyRestore", function () { sync(); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
