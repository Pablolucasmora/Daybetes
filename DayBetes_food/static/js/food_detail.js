(function () {
  if (window.__dbFoodDetailBootstrapped) {
    if (typeof window.dbFoodDetailBindAll === "function") {
      window.dbFoodDetailBindAll(document);
    }
    return;
  }
  window.__dbFoodDetailBootstrapped = true;

  function byId(id) {
    return document.getElementById(id);
  }

  function toNumber(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n : 0;
  }

  function parseDisplay(value) {
    var normalized = String(value || "").trim().replace(",", ".");
    if (!normalized) return 0;
    var n = Number(normalized);
    return Number.isFinite(n) ? n : 0;
  }

  function formatValue(value, decimals) {
    var d = typeof decimals === "number" ? decimals : 1;
    var factor = Math.pow(10, d);
    var rounded = Math.round(value * factor) / factor;
    return String(rounded.toFixed(d)).replace(".", ",");
  }

  function selectedOption(selectEl) {
    if (!selectEl || !selectEl.options || selectEl.selectedIndex < 0) return null;
    return selectEl.options[selectEl.selectedIndex];
  }

  function getFactor(selectEl) {
    var opt = selectedOption(selectEl);
    if (!opt) return 1;
    var raw = opt.getAttribute("data-factor") || "1";
    var n = Number(raw);
    return Number.isFinite(n) && n > 0 ? n : 1;
  }

  function getUnitLabel(selectEl) {
    var opt = selectedOption(selectEl);
    if (!opt) return "serving";
    return opt.getAttribute("data-unit-label") || "serving";
  }

  // Catalog macros are per 100 g of RAW food, so a weight taken already cooked
  // is converted back with cooking_factor = cooked/raw, same as
  // portion_macro_amount on the server (measurement_conventions.md 5.2). Only
  // the macros use it: the form still sends the weighed amount.
  function macroGrams(root, grams) {
    var checkbox = root.querySelector("input[name='is_cooked_weight']");
    if (!checkbox || !checkbox.checked) return grams;
    var factor = toNumber(root.getAttribute("data-detail-cooking-factor"));
    return factor > 0 ? grams / factor : grams;
  }

  function updateMacros(root, grams) {
    var nodes = root.querySelectorAll("[data-detail-macro-key]");
    // The label's second column says the amount it is for (frontend §9.4).
    var head = root.querySelector("[data-detail-amount-head]");
    if (head) head.textContent = "in " + String(Math.round(grams * 10) / 10).replace(".", ",") + " g";
    var rawGrams = macroGrams(root, grams);
    var anyUnknown = false;
    for (var i = 0; i < nodes.length; i += 1) {
      var node = nodes[i];
      var rawPer100 = node.getAttribute("data-per100");
      if (rawPer100 === null || rawPer100 === "") {
        // Unknown is not 0 (measurement §2): keep the em dash.
        node.textContent = "—";
        anyUnknown = true;
        continue;
      }
      var per100 = toNumber(rawPer100);
      var value = (rawGrams * per100) / 100;
      var unit = node.getAttribute("data-unit") || "g";
      var decimals = unit === "kcal" ? 0 : 1;
      node.textContent = formatValue(value, decimals) + " " + unit;
    }
    var grid = nodes.length ? nodes[0].closest("[id$='_macros']") : null;
    var noteId = (root.id || "food_detail") + "_macros_unknown";
    var note = document.getElementById(noteId);
    if (anyUnknown) {
      if (!note && grid && grid.parentNode) {
        note = document.createElement("p");
        note.id = noteId;
        note.className = "text-xs text-muted px-1";
        note.textContent = "Some nutrients are unknown.";
        grid.parentNode.insertBefore(note, grid.nextSibling);
      } else if (note) {
        note.textContent = "Some nutrients are unknown.";
      }
    } else if (note) {
      note.remove();
    }
  }

  function getRefs(root) {
    var displayId = root.getAttribute("data-detail-display-id");
    var selectId = root.getAttribute("data-detail-select-id");
    var gramsId = root.getAttribute("data-detail-grams-id");
    var sideUnitId = root.getAttribute("data-detail-side-unit-id");
    var plateValueId = root.getAttribute("data-detail-plate-value-id");
    var plateUnitId = root.getAttribute("data-detail-plate-unit-id");
    var plateUnitBtnId = root.getAttribute("data-detail-plate-unit-btn-id");
    var plateGramsId = root.getAttribute("data-detail-plate-grams-id");
    var plateEquivalentId = root.getAttribute("data-detail-plate-equivalent-id");
    var leftoversId = root.getAttribute("data-detail-leftovers-id");
    return {
      displayInput: byId(displayId),
      select: byId(selectId),
      gramsInput: byId(gramsId),
      sideUnit: byId(sideUnitId),
      plateValueInput: byId(plateValueId),
      plateUnitInput: byId(plateUnitId),
      plateUnitBtn: byId(plateUnitBtnId),
      plateGramsInput: byId(plateGramsId),
      plateEquivalent: byId(plateEquivalentId),
      leftovers: byId(leftoversId),
    };
  }

  function persist(root, refs) {
    var key = root.getAttribute("data-detail-persist-key");
    if (!key || !refs.gramsInput || !refs.select) return;
    var payload = {
      grams: String(refs.gramsInput.value || "0"),
      unit: String(refs.select.value || "portion"),
      plateValue: refs.plateValueInput ? String(refs.plateValueInput.value || "100") : "100",
      plateUnit: refs.plateUnitInput ? String(refs.plateUnitInput.value || "%") : "%",
    };
    try {
      if (window.localStorage) {
        window.localStorage.setItem(key, JSON.stringify(payload));
      }
    } catch (_) {
      // localStorage blocked (private window, disabled data): ignore it.
    }
  }

  function hasOption(selectEl, value) {
    if (!selectEl || !selectEl.options) return false;
    for (var i = 0; i < selectEl.options.length; i += 1) {
      if (selectEl.options[i].value === value) return true;
    }
    return false;
  }

  function restore(root, refs) {
    var key = root.getAttribute("data-detail-persist-key");
    if (!key || !refs.gramsInput || !refs.select) return;
    var raw = null;
    try {
      raw = window.localStorage ? window.localStorage.getItem(key) : null;
    } catch (_) {
      return;
    }
    if (!raw) return;
    var payload = null;
    try {
      payload = JSON.parse(raw);
    } catch (_) {
      return;
    }
    if (!payload) return;

    var unitAccepted = typeof payload.unit === "string" && hasOption(refs.select, payload.unit);
    var grams = Number(String(payload.grams != null ? payload.grams : "").replace(",", "."));
    if (unitAccepted && Number.isFinite(grams) && grams > 0) {
      refs.select.value = payload.unit;
      refs.gramsInput.value = String(grams);
    } else {
      // The saved unit no longer exists (e.g. "portion" on a food that lost its
      // serving): ignore the unit and the grams and keep what the server painted.
    }
    if (refs.plateValueInput && payload.plateValue != null) {
      refs.plateValueInput.value = String(payload.plateValue);
    }
    if (refs.plateUnitInput && typeof payload.plateUnit === "string") {
      refs.plateUnitInput.value = payload.plateUnit === "g" ? "g" : "%";
    }
  }

  function updatePlateUnitButton(refs, root) {
    if (!refs || !refs.plateUnitBtn || !refs.plateUnitInput) return;
    refs.plateUnitBtn.textContent = refs.plateUnitInput.value === "g" ? "g" : "%";
    // A recipe's cooked total only applies to a plate in grams (frontend §9.7).
    var cooked = root ? root.querySelector("[data-detail-cooked-total]") : null;
    if (cooked) cooked.style.display = refs.plateUnitInput.value === "g" ? "" : "none";
  }

  // What a plate in grams is weighed against: a recipe's cooked total when given,
  // otherwise the amount above (frontend §9.7). Its raw ingredients and the
  // cooked dish do not weigh the same.
  function plateBase(root, refs) {
    var total = Math.max(0, toNumber(refs.gramsInput ? refs.gramsInput.value : "0"));
    var input = root.querySelector("input[name='cooked_total']");
    var cooked = input ? parseDisplay(input.value) : 0;
    return cooked > 0 ? cooked : total;
  }

  function updatePlateEquivalent(root, refs, plateGrams, baseGrams) {
    if (!refs || !refs.plateEquivalent) return;
    var unit = root.getAttribute("data-detail-base-unit") || "g";
    var totalGrams = Math.max(0, baseGrams);
    refs.plateEquivalent.textContent =
      "You eat " + formatValue(plateGrams, 1) + " of " + formatValue(totalGrams, 1) + " " + unit;
  }

  function updateLeftovers(root, refs, plateGrams, baseGrams) {
    if (!refs || !refs.leftovers) return;
    var unit = root.getAttribute("data-detail-base-unit") || "g";
    var totalGrams = Math.max(0, baseGrams);
    var leftovers = Math.max(0, totalGrams - Math.max(0, plateGrams));
    refs.leftovers.textContent = "Left over: " + formatValue(leftovers, 1) + " " + unit;
    refs.leftovers.style.display = leftovers > 0.05 ? "" : "none";
    // Where the rest goes and in how many containers, only when there is a rest
    // (frontend §9.4).
    var choice = root.querySelector("[data-detail-leftovers-choice]");
    if (choice) choice.style.display = leftovers > 0.05 ? "" : "none";
  }

  function platedGramsFromState(root, refs, normalizeInput) {
    if (!refs || !refs.gramsInput) return 0;
    var shouldNormalize = !!normalizeInput;
    var totalGrams = Math.max(0, toNumber(refs.gramsInput.value || "0"));
    if (!refs.plateGramsInput || !refs.plateValueInput || !refs.plateUnitInput) {
      return totalGrams;
    }
    var unit = refs.plateUnitInput ? refs.plateUnitInput.value : "%";
    var rawValue = refs.plateValueInput ? parseDisplay(refs.plateValueInput.value) : 100;
    var grams = 0;
    var base = totalGrams;
    var shown = 0;
    if (unit === "g") {
      base = plateBase(root, refs);
      shown = Math.max(0, Math.min(base, rawValue));
      if (shouldNormalize && refs.plateValueInput) {
        refs.plateValueInput.value = formatValue(shown, 1);
      }
      grams = base > 0 ? (totalGrams * shown) / base : 0;
    } else {
      var pct = Math.max(0, Math.min(100, rawValue));
      if (shouldNormalize && refs.plateValueInput) {
        refs.plateValueInput.value = formatValue(pct, 1);
      }
      grams = (totalGrams * pct) / 100;
      shown = grams;
    }
    grams = Math.max(0, Math.min(totalGrams, grams));
    refs.plateGramsInput.value = String(grams);
    updatePlateUnitButton(refs, root);
    updatePlateEquivalent(root, refs, shown, base);
    updateLeftovers(root, refs, shown, base);
    return grams;
  }

  function refreshPlate(root, refs, normalizeInput) {
    var plated = platedGramsFromState(root, refs, normalizeInput);
    updateMacros(root, plated);
  }

  function syncDisplayFromGrams(root, refs) {
    if (!refs.displayInput || !refs.select || !refs.gramsInput) return;
    var grams = toNumber(refs.gramsInput.value || "0");
    var factor = getFactor(refs.select);
    var display = factor > 0 ? grams / factor : 0;
    refs.displayInput.value = formatValue(display, 2);
    if (refs.sideUnit) {
      refs.sideUnit.textContent = getUnitLabel(refs.select);
    }
    refreshPlate(root, refs, false);
  }

  function syncGramsFromDisplay(root, refs) {
    if (!refs.displayInput || !refs.select || !refs.gramsInput) return;
    var display = parseDisplay(refs.displayInput.value);
    var grams = display * getFactor(refs.select);
    refs.gramsInput.value = String(grams);
    if (refs.sideUnit) {
      refs.sideUnit.textContent = getUnitLabel(refs.select);
    }
    refreshPlate(root, refs, true);
  }

  function bindOne(root) {
    if (!root || root.dataset.detailBound === "1") return;
    root.dataset.detailBound = "1";

    var refs = getRefs(root);
    if (!refs.displayInput || !refs.select || !refs.gramsInput) return;

    restore(root, refs);
    updatePlateUnitButton(refs, root);
    syncDisplayFromGrams(root, refs);

    refs.displayInput.addEventListener("change", function () {
      syncGramsFromDisplay(root, refs);
      persist(root, refs);
    });
    refs.displayInput.addEventListener("blur", function () {
      syncGramsFromDisplay(root, refs);
      persist(root, refs);
    });

    refs.select.addEventListener("change", function () {
      syncDisplayFromGrams(root, refs);
      persist(root, refs);
    });

    if (refs.plateValueInput) {
      refs.plateValueInput.addEventListener("input", function () {
        refreshPlate(root, refs, false);
        persist(root, refs);
      });
      refs.plateValueInput.addEventListener("change", function () {
        refreshPlate(root, refs, true);
        persist(root, refs);
      });
      refs.plateValueInput.addEventListener("blur", function () {
        refreshPlate(root, refs, true);
        persist(root, refs);
      });
    }
  }

  function bindAll(scope) {
    var root = scope || document;
    var nodes = root.querySelectorAll("[data-food-detail='true']");
    for (var i = 0; i < nodes.length; i += 1) {
      bindOne(nodes[i]);
    }
  }
  window.dbFoodDetailBindAll = bindAll;

  window.dbFoodDetailRefresh = function (rootId) {
    var root = typeof rootId === "string" ? byId(rootId) : rootId;
    if (!root) return;
    var refs = getRefs(root);
    syncGramsFromDisplay(root, refs);
    persist(root, refs);
  };

  window.dbFoodDetailOnUnitChange = function (rootId) {
    var root = typeof rootId === "string" ? byId(rootId) : rootId;
    if (!root) return;
    var refs = getRefs(root);
    syncDisplayFromGrams(root, refs);
    persist(root, refs);
  };

  window.dbFoodDetailPlateRefresh = function (rootId) {
    var root = typeof rootId === "string" ? byId(rootId) : rootId;
    if (!root) return;
    var refs = getRefs(root);
    refreshPlate(root, refs, false);
    persist(root, refs);
  };

  window.dbFoodDetailTogglePlateUnit = function (rootId) {
    var root = typeof rootId === "string" ? byId(rootId) : rootId;
    if (!root) return;
    var refs = getRefs(root);
    if (!refs.plateUnitInput || !refs.plateValueInput) return;

    var total = toNumber(refs.gramsInput ? refs.gramsInput.value : "0");
    var currentPlated = platedGramsFromState(root, refs, false);
    var fraction = total > 0 ? currentPlated / total : 0;
    if (refs.plateUnitInput.value === "%") {
      refs.plateUnitInput.value = "g";
      refs.plateValueInput.value = formatValue(fraction * plateBase(root, refs), 1);
    } else {
      refs.plateUnitInput.value = "%";
      refs.plateValueInput.value = formatValue(fraction * 100, 1);
    }
    refreshPlate(root, refs, true);
    persist(root, refs);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      bindAll(document);
    });
  } else {
    bindAll(document);
  }

  document.body.addEventListener("htmx:afterSwap", function (event) {
    var target = event && event.detail ? event.detail.target : null;
    bindAll(target || document);
  });

})();

// The ⋯ menu of a food's page (frontend_conventions.md §9.4): a tap outside
// it or on one of its options closes it.
(function () {
  if (window.__dbDetailMenuReady) return;
  window.__dbDetailMenuReady = true;
  document.addEventListener("click", function (event) {
    document.querySelectorAll("details[data-detail-menu][open]").forEach(function (menu) {
      var inside = menu.contains(event.target);
      var onSummary = inside && event.target.closest("summary");
      if (!inside || (!onSummary && event.target.closest("button"))) menu.open = false;
    });
  });
})();
