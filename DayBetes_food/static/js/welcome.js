// The welcome (frontend_conventions.md §9.28). Its answers are radios, which a
// browser never unticks: tapping a chosen card again, or `Clear`, leaves the
// question empty, so a tap by mistake is not final. DiaBot at the bottom
// follows how many questions have an answer.
//
// The page comes whole and this plays it as a chat (user's decision of
// 2026-12-12): each `data-step` shows in turn. DiaBot's bubbles come after its
// typing dots, with a pause to read the one before; a question's cards wait
// until it has an answer or `Skip this one`. With less motion asked for, or
// without this script, the page is all there at once.
(function () {
    "use strict";

    var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    var playing = new WeakSet();

    function sleep(ms) {
        return new Promise(function (resolve) { setTimeout(resolve, ms); });
    }

    function clamp(value, low, high) {
        return Math.max(low, Math.min(high, value));
    }

    function reveal(el) {
        el.setAttribute("data-shown", "true");
        requestAnimationFrame(function () {
            el.scrollIntoView({ block: "nearest", behavior: "smooth" });
        });
    }

    // Resolves once the question has an answer, or `Skip this one` is pressed.
    function answered(question) {
        return new Promise(function (resolve) {
            if (question.querySelector("input:checked")) return resolve();
            function done() {
                question.removeEventListener("change", done);
                question.removeEventListener("welcome:next", done);
                resolve();
            }
            question.addEventListener("change", done);
            question.addEventListener("welcome:next", done);
        });
    }

    async function play(page) {
        var template = page.querySelector("template[data-welcome-typing]");
        var steps = Array.prototype.slice.call(page.querySelectorAll("[data-step]"));
        // Time to read what came before the next bubble: about 25 ms a letter.
        var readFor = 400;
        for (var i = 0; i < steps.length; i++) {
            var step = steps[i];
            if (!page.isConnected) return;
            var kind = step.getAttribute("data-step");
            if (kind === "say") {
                await sleep(readFor);
                var text = step.textContent.trim();
                var typing = template ? template.content.firstElementChild.cloneNode(true) : null;
                if (typing) {
                    typing.setAttribute("data-shown", "true");
                    step.parentNode.insertBefore(typing, step);
                    reveal(typing);
                    await sleep(clamp(350 + text.length * 8, 550, 1100));
                    typing.remove();
                }
                reveal(step);
                readFor = clamp(text.length * 25, 500, 1800);
            } else if (kind === "choices") {
                await sleep(250);
                reveal(step);
                var question = step.closest("[data-question]");
                if (question) {
                    await answered(question);
                    question.setAttribute("data-done", "true");
                }
                readFor = 450;
            } else {
                await sleep(readFor);
                reveal(step);
            }
        }
    }

    function start(root) {
        var page = root.querySelector ? root.querySelector("[data-welcome-page]") : null;
        if (!page || playing.has(page)) return;
        if (page.hasAttribute("data-flow")) {
            // A copy brought back from history: its chat is not running, show it all.
            page.removeAttribute("data-flow");
            return;
        }
        if (reduceMotion.matches) return;
        page.setAttribute("data-flow", "true");
        playing.add(page);
        play(page);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () { start(document); });
    } else {
        start(document);
    }
    document.addEventListener("htmx:afterSettle", function (event) { start(event.target); });

    function form(el) {
        return el && el.closest ? el.closest("[data-welcome]") : null;
    }

    function update(welcome) {
        var names = ["level", "insulin_method", "food_review"];
        var answered = names.filter(function (name) {
            return welcome.querySelector('input[name="' + name + '"]:checked');
        }).length;
        var state = answered === 0 ? "none" : answered === names.length ? "all" : "some";
        welcome.setAttribute("data-answered", state);
        var face = welcome.querySelector("[data-welcome-face]");
        if (face) {
            face.setAttribute("data-avatar", { none: "normal", some: "happy", all: "celebrating" }[state]);
        }
    }

    // Whether the radio under the finger was already chosen, read before the
    // browser ticks it on the click.
    var wasChecked = null;
    document.addEventListener("pointerdown", function (event) {
        var label = event.target.closest && event.target.closest(".welcome_choice");
        var input = label && form(label) ? label.querySelector("input[type=radio]") : null;
        wasChecked = input ? { input: input, checked: input.checked } : null;
    }, true);

    document.addEventListener("click", function (event) {
        var target = event.target;
        if (target instanceof HTMLInputElement && target.type === "radio" && form(target)) {
            if (wasChecked && wasChecked.input === target && wasChecked.checked) {
                target.checked = false;
                target.dispatchEvent(new Event("change", { bubbles: true }));
            }
            wasChecked = null;
            return;
        }
        var next = target.closest && target.closest("[data-welcome-next]");
        if (next) {
            var asked = next.closest("[data-question]");
            if (asked) asked.dispatchEvent(new Event("welcome:next"));
            return;
        }
        var clear = target.closest && target.closest("[data-welcome-clear]");
        var welcome = form(clear);
        if (!clear || !welcome) return;
        var name = clear.getAttribute("data-welcome-clear");
        welcome.querySelectorAll('input[name="' + name + '"]').forEach(function (input) {
            input.checked = false;
        });
        update(welcome);
        var first = welcome.querySelector('input[name="' + name + '"]');
        if (first) first.focus({ preventScroll: true });
    });

    document.addEventListener("change", function (event) {
        var welcome = form(event.target);
        if (welcome) update(welcome);
    });
})();
