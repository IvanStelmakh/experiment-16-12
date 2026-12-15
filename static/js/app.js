/*
 * Site-wide behaviour. Loaded on every page after HTMX and KaTeX.
 */

(function () {
  "use strict";

  // --- Math --------------------------------------------------------------------

  // Math in markdown is kept as $…$ / $$…$$ by the server and rendered here,
  // inside elements marked [data-math].
  var MATH_OPTIONS = {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "$", right: "$", display: false },
    ],
    ignoredClasses: ["katex"], // never re-render finished math
    throwOnError: false,
  };

  // New content: render it whole when it lands inside a [data-math] region,
  // otherwise render the [data-math] elements it contains.
  function renderMath(root) {
    if (typeof window.renderMathInElement !== "function" || !root.querySelectorAll) return;
    var inRegion = root.closest && root.closest("[data-math]");
    var targets = inRegion ? [root] : Array.prototype.slice.call(root.querySelectorAll("[data-math]"));
    targets.forEach(function (el) {
      window.renderMathInElement(el, MATH_OPTIONS);
    });
  }

  // htmx.onLoad runs for the page and for every piece of content HTMX inserts,
  // whatever the swap style (including out-of-band swaps).
  if (window.htmx) {
    window.htmx.onLoad(renderMath);
  } else {
    document.addEventListener("DOMContentLoaded", function () {
      renderMath(document.body);
    });
  }
  document.addEventListener("answer:preview", event => renderMath(event.target));
  document.addEventListener("chat:render", event => renderMath(event.target));

  // Both chat composers and exercise forms (including HTMX swaps) use the same keys.
  const copyTimers = new WeakMap();
  document.addEventListener("click", async event => {
    const button = event.target.closest("[data-copy-symbol]");
    if (!button) return;
    const symbol = button.querySelector("span");
    const status = button.closest(".answer-symbol").querySelector('[role="status"]');
    try {
      await navigator.clipboard.writeText(symbol.textContent);
      status.textContent = "Знак " + symbol.textContent + " скопирован. Вставь его в поле.";
    } catch {
      window.getSelection()?.selectAllChildren(symbol);
      status.textContent = "Скопируй выделенный знак вручную.";
    }
    clearTimeout(copyTimers.get(status));
    copyTimers.set(status, setTimeout(() => { status.textContent = ""; }, 3000));
  });

  // --- Dialogs -----------------------------------------------------------------

  // Dialogs are loaded into #dialog-root via HTMX: focus moves into the dialog,
  // Tab stays inside it, and closing (a close button, a click on the backdrop,
  // Escape) gives focus back to the control that opened it.
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';
  var opener = null;
  var pressedOnBackdrop = false;

  function openDialog() {
    return document.querySelector(".dialog-backdrop");
  }

  // Focusable controls that are shown (the × button is hidden on phones).
  function focusables(root) {
    return Array.prototype.slice.call(root.querySelectorAll(FOCUSABLE)).filter(function (el) {
      return el.getClientRects().length > 0;
    });
  }

  function closeDialog(backdrop) {
    backdrop.remove();
    if (opener && document.contains(opener)) opener.focus();
    opener = null;
  }

  document.addEventListener("htmx:beforeRequest", function () {
    opener = document.activeElement;
  });

  if (window.htmx) {
    window.htmx.onLoad(function (root) {
      var backdrop = root.querySelector && (root.matches(".dialog-backdrop") ? root : root.querySelector(".dialog-backdrop"));
      if (!backdrop) return;
      var first = focusables(backdrop)[0];
      if (first) first.focus();
    });
  }

  // A click closes the dialog on the backdrop only when it also started there:
  // selecting text in the dialog and releasing outside it must not close it.
  document.addEventListener("pointerdown", function (event) {
    pressedOnBackdrop = event.target.classList && event.target.classList.contains("dialog-backdrop");
  });

  document.addEventListener("click", function (event) {
    var closer = event.target.closest && event.target.closest("[data-dialog-close]");
    var onBackdrop = event.target.classList && event.target.classList.contains("dialog-backdrop");
    if (closer || (onBackdrop && pressedOnBackdrop)) {
      var backdrop = event.target.closest(".dialog-backdrop");
      if (backdrop) closeDialog(backdrop);
    }
  });

  document.addEventListener("keydown", function (event) {
    var backdrop = openDialog();
    if (!backdrop) return;
    if (event.key === "Escape") {
      closeDialog(backdrop);
      return;
    }
    if (event.key !== "Tab") return;
    var focusable = focusables(backdrop);
    if (!focusable.length) return;
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !backdrop.contains(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !backdrop.contains(document.activeElement))) {
      event.preventDefault();
      first.focus();
    }
  });

  // --- Header menus ------------------------------------------------------------

  // <details class="menu"> (the account menu and ☰): close on a click outside or
  // Escape; Escape gives focus back to the menu's button.
  document.addEventListener("click", function (event) {
    document.querySelectorAll("details.menu[open]").forEach(function (menu) {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    document.querySelectorAll("details.menu[open]").forEach(function (menu) {
      var hadFocus = menu.contains(document.activeElement);
      menu.open = false;
      if (hadFocus) menu.querySelector("summary").focus();
    });
  });
})();
