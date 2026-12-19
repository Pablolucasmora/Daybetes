// Drafts of the forms with `data-draft-key` (frontend_conventions.md §7.14, §9.1):
// what is typed is kept in this browser and comes back after a reload, until the
// form is saved. Presentation only: the server never reads it.
(function () {
  if (window.__dbFormDraftsBootstrapped) return;
  window.__dbFormDraftsBootstrapped = true;

  function byName(form, name) {
    var all = form.querySelectorAll("input[name], select[name], textarea[name]");
    var result = [];
    for (var i = 0; i < all.length; i += 1) {
      if (all[i].name === name) result.push(all[i]);
    }
    return result;
  }

  function saveForm(form) {
    var key = form.getAttribute("data-draft-key");
    // Saved: a focusout or input while the page changes must not bring it back.
    if (!key || !window.localStorage || form.dataset.draftDone === "1") return;
    var fields = form.querySelectorAll("input[name], select[name], textarea[name]");
    var payload = {};
    for (var i = 0; i < fields.length; i += 1) {
      var el = fields[i];
      if (!el || el.disabled) continue;
      var type = (el.type || "").toLowerCase();
      if (type === "submit" || type === "button" || type === "reset" || type === "file" || type === "image") continue;
      var name = el.name;
      // The CSRF token is the session's, never part of a draft (csrf.js adds it).
      if (!name || name === "csrf_token") continue;
      if (type === "checkbox" && byName(form, name).length > 1) {
        // Several boxes with one name: the values that are on.
        if (!Array.isArray(payload[name])) payload[name] = [];
        if (el.checked) payload[name].push(el.value);
      } else if (type === "checkbox") {
        payload[name] = !!el.checked;
      } else if (type === "radio") {
        if (el.checked) payload[name] = el.value;
      } else {
        payload[name] = el.value;
      }
    }
    try {
      window.localStorage.setItem(key, JSON.stringify(payload));
    } catch (_) {}
  }

  function restoreForm(form) {
    var key = form.getAttribute("data-draft-key");
    if (!key || !window.localStorage) return;
    var raw = null;
    try { raw = window.localStorage.getItem(key); } catch (_) {}
    if (!raw) return;
    var data = null;
    try { data = JSON.parse(raw); } catch (_) { return; }
    if (!data || typeof data !== "object") return;

    var names = Object.keys(data);
    for (var i = 0; i < names.length; i += 1) {
      var name = names[i];
      var value = data[name];
      var fields = byName(form, name);
      for (var j = 0; j < fields.length; j += 1) {
        var el = fields[j];
        if (!el || el.disabled) continue;
        var type = (el.type || "").toLowerCase();
        if (type === "checkbox" && Array.isArray(value)) {
          if (!el.checked) el.checked = value.indexOf(el.value) !== -1;
        } else if (type === "checkbox") {
          el.checked = !!value;
        } else if (type === "radio") {
          if (!el.checked) el.checked = String(el.value) === String(value);
        } else if (el.hasAttribute("data-searchable-added-flag")) {
          continue;  // after the texts, below
        } else if (value != null) {
          if (!String(el.value || "").trim()) {
            el.value = String(value);
          }
        }
      }
    }
    // The Add mark of an autocomplete travels with its text: it is never empty
    // ("0"), and without it a restored new value would be rejected. It is only
    // restored where the text is the draft's (searchable_autocomplete.js).
    var flags = form.querySelectorAll("input[data-searchable-added-flag]");
    for (var f = 0; f < flags.length; f += 1) {
      var flag = flags[f];
      var textName = flag.name.replace(/__added$/, "");
      var text = byName(form, textName)[0];
      if (!text || data[flag.name] == null || data[textName] == null) continue;
      if (String(text.value || "").trim() === String(data[textName]).trim()) flag.value = String(data[flag.name]);
    }
  }

  function bindForm(form) {
    if (!form || form.dataset.draftBound === "1") return;
    form.dataset.draftBound = "1";
    restoreForm(form);
    form.addEventListener("focusout", function () { saveForm(form); });
    form.addEventListener("change", function () { saveForm(form); });
    form.addEventListener("input", function () { saveForm(form); });
    form.addEventListener("submit", function () { saveForm(form); });
    // Saved: the draft is done, or it would fill a field emptied on purpose
    // the next time the form opens. A validation error keeps it. Success is a
    // redirect or, for a form that stays on the page (the cart), the event its
    // route sends, named in `data-draft-done-event`.
    form.addEventListener("htmx:beforeOnLoad", function (event) {
      var xhr = event && event.detail ? event.detail.xhr : null;
      if (!xhr || xhr.status >= 400) return;
      var doneEvent = form.getAttribute("data-draft-done-event");
      var trigger = xhr.getResponseHeader("HX-Trigger") || "";
      // A redirect is HX-Location now and HX-Redirect only when the session
      // changes (code_conventions.md §9.4): either means it was saved.
      var redirected = !!xhr.getResponseHeader("HX-Location") || !!xhr.getResponseHeader("HX-Redirect");
      var done = redirected || (!!doneEvent && trigger.indexOf(doneEvent) !== -1);
      if (!done) return;
      form.dataset.draftDone = "1";
      try { window.localStorage.removeItem(form.getAttribute("data-draft-key")); } catch (_) {}
    });
  }

  // `Clear` of a create page (frontend_conventions.md §9.1): every field back to
  // empty, or to its `data-reset-value` (caffeine and alcohol start at 0), and the
  // draft gone. Hidden fields keep where the form goes (a recipe, a chat), except
  // the marks of what was filled for the user: a prefill and the `__added` flags.
  window.dbClearForm = function (form) {
    form = form || document.querySelector("form[data-draft-key]");
    if (!form) return;
    var fields = form.querySelectorAll("input[name], select[name], textarea[name]");
    for (var i = 0; i < fields.length; i += 1) {
      var el = fields[i];
      var type = (el.type || "").toLowerCase();
      var name = el.name;
      if (name === "csrf_token" || type === "checkbox" || type === "radio" || type === "file") continue;
      if (type === "hidden") {
        if (/__added$/.test(name)) el.value = "0";
        else if (name === "prefill_source" || name === "prefill_source_id") el.value = "";
        continue;
      }
      if (el.tagName === "SELECT") {
        var empty = el.querySelector("option[value='']");
        el.value = empty ? "" : (el.options[0] ? el.options[0].value : "");
      } else {
        el.value = el.getAttribute("data-reset-value") || "";
      }
      // A searchable field would open its list on `input`.
      if (!el.hasAttribute("data-searchable-input")) el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }
    try { window.localStorage.removeItem(form.getAttribute("data-draft-key")); } catch (_) {}
  };

  function bindAll(scope) {
    var root = scope || document;
    var forms = root.querySelectorAll("form[data-draft-key]");
    for (var i = 0; i < forms.length; i += 1) bindForm(forms[i]);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { bindAll(document); });
  } else {
    bindAll(document);
  }
  // The whole page: with an outerHTML swap `detail.target` is the element that was
  // replaced, so the new form would never be found in it. A bound form is skipped.
  document.body.addEventListener("htmx:afterSwap", function () { bindAll(document); });
})();
