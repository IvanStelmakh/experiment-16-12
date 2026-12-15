(() => {
  const practice = document.querySelector("#practice");
  if (!practice) return;

  const draftKey = step => ["practice", practice.dataset.student, step.dataset.step].join(":");

  function save(form) {
    const key = draftKey(form.closest("[data-step]"));
    const text = form.elements.answer;
    const numbers = [...form.querySelectorAll("[data-number]")].map(input => input.value);
    const choices = [...form.querySelectorAll("[name=choice]:checked")].map(input => input.value);
    const value = text ? text.value : {numbers, choices};
    try {
      if (text?.value || numbers.some(Boolean) || choices.length) localStorage.setItem(key, JSON.stringify(value));
      else localStorage.removeItem(key);
    } catch { /* Storage can be disabled. Grading still works. */ }
  }

  let pendingPreview;
  let delay;
  function preview(form) {
    clearTimeout(delay);
    pendingPreview?.abort();
    const target = form.querySelector(".answer-preview");
    if (!target) return;
    const answer = form.elements.answer;
    const values = answer ? [answer.value.trim()] :
      [...form.querySelectorAll("[data-number]")].map(input => input.value.trim());
    if (!values.some(Boolean)) {
      target.hidden = true;
      target.replaceChildren();
      return;
    }

    // Plain numbers need no preview. Once open, keep the panel in place
    // while a student edits a fraction or moves between fields.
    if (!answer && target.hidden && values.every(value => /^[-+]?\d*([.,]\d*)?$/.test(value))) return;
    const data = new URLSearchParams({kind: form.dataset.kind});
    values.forEach(value => data.append(answer ? "answer" : "value", value));
    const controller = new AbortController();
    pendingPreview = controller;
    delay = setTimeout(async () => {
      let html = "";
      try {
        const response = await fetch(form.dataset.preview, {
          method: "POST",
          headers: {"X-CSRFToken": form.elements.csrfmiddlewaretoken.value},
          body: data,
          signal: controller.signal,
        });
        if (response.ok && !response.redirected) html = await response.text();
      } catch { /* Preview is optional. Fall back to the current text below. */ }
      if (controller.signal.aborted || !target.isConnected) return;
      if (!html) {
        // An unfinished expression such as "1/" has no rendered form yet.
        // Show the current input safely without collapsing an open preview.
        if (!target.hidden) {
          target.querySelector(".prose").textContent = values.map(value => value || "…").join("; ");
        }
        return;
      }
      // Replace the previous preview and typeset the new one in the same frame.
      target.innerHTML = html;
      target.dispatchEvent(new CustomEvent("answer:preview", {bubbles: true}));
      target.hidden = false;
    }, 300);
  }

  function restore() {
    for (const step of practice.querySelectorAll("[data-step]")) {
      const form = step.querySelector(".answer-form");
      const key = draftKey(step);
      try {
        if (!form) {
          localStorage.removeItem(key);
          continue;
        }
        const value = JSON.parse(localStorage.getItem(key));
        if (typeof value === "string" && form.elements.answer) {
          form.elements.answer.value = value;
          preview(form);
        } else if (value) {
          // Older drafts stored a single array of either numbers or selections.
          const inputs = form.querySelectorAll("[data-number]");
          const numbers = Array.isArray(value) && inputs.length ? value : value.numbers;
          const choices = Array.isArray(value) && !inputs.length ? value : value.choices;
          inputs.forEach((input, i) => {
            if (typeof numbers?.[i] === "string") input.value = numbers[i];
          });
          if (inputs.length) preview(form);
          form.querySelectorAll("[name=choice]").forEach(input => {
            input.checked = choices?.includes(input.value) ?? false;
          });
        }
      } catch { /* Ignore unavailable or corrupt drafts. */ }
    }
  }

  practice.addEventListener("input", event => {
    const field = event.target;
    const form = field.closest(".answer-form");
    if (!form) return;
    form.querySelector(".answer-error").replaceChildren();
    if (field.name === "photo") {
      const info = form.querySelector(".photo-selection");
      info.hidden = !field.files.length;
      info.querySelector("span").textContent = field.files[0]?.name || "";
      return;
    }
    save(form);
    if (field.name === "answer" || field.hasAttribute("data-number")) preview(form);
  });
  practice.addEventListener("click", event => {
    if (!event.target.matches("[data-remove]")) return;
    const input = event.target.form.elements.photo;
    input.value = "";
    input.dispatchEvent(new Event("input", {bubbles: true}));
    input.focus();
  });

  practice.addEventListener("click", async event => {
    const button = event.target.closest("[data-copy-symbol]");
    if (!button) return;
    const symbol = button.querySelector("span");
    const hint = button.nextElementSibling;
    try {
      await navigator.clipboard.writeText(symbol.textContent);
      hint.textContent = "Знак скопирован. Вставь его в ответ.";
    } catch {
      // Manual copying still works when clipboard access is unavailable.
      window.getSelection()?.selectAllChildren(symbol);
      hint.textContent = "Скопируй выделенный знак вручную.";
    }
  });

  // Exercise navigation can finish while a previous step is still being graded.
  // Never apply that response (including progress badges) to a different exercise.
  practice.addEventListener("htmx:beforeRequest", event => {
    const form = event.target;
    if (!form.hasAttribute("data-answer-request")) return;
    // A detached form's events no longer bubble to the document. Listen on
    // the form itself before HTMX processes any response headers or swaps.
    form.addEventListener("htmx:beforeOnLoad", checkResponse, {once: true});
  });

  function checkResponse(event) {
    const form = event.currentTarget;
    const url = event.detail.xhr.responseURL;
    if (!practice.contains(form)) {
      event.preventDefault();
    } else if (url && new URL(url).pathname !== new URL(form.action).pathname) {
      event.preventDefault();
      location.assign(url);
    }
  }

  // The result can be shorter than the form, especially on the last step.
  // Keep the current viewport scrollable even while the math is re-rendering.
  practice.addEventListener("htmx:beforeSwap", event => {
    const target = event.detail.target;
    if (!event.detail.shouldSwap || !target.matches(".step-list")) return;
    const pane = target.closest(".pane-scroll");
    target.closest(".exercise-body").style.minHeight = `calc(100% + ${pane.scrollTop}px)`;
  });

  practice.addEventListener("htmx:afterSwap", event => {
    const target = event.detail.target;
    if (target === practice || target.matches(".step-list")) restore();
  });

  // A tall form or a previous attempt can put the compact verdict above the
  // visible area. Keep that lost space offscreen, above the exercise, so the
  // verdict starts below the sticky attempt counter without scrolling the pane.
  function keepVerdictVisible(grade) {
    const pane = grade.closest(".pane-scroll");
    const body = grade.closest(".exercise-body");
    const meta = grade.closest(".exercise-step").querySelector(".step-meta");
    const inset = getComputedStyle(meta).position === "sticky"
      ? Math.max(meta.offsetHeight, parseFloat(getComputedStyle(pane).scrollPaddingTop)) : 0;
    const extra = Math.ceil(pane.getBoundingClientRect().top + inset - grade.getBoundingClientRect().top);
    if (extra > 0) {
      const reserved = parseFloat(body.style.paddingTop) || 0;
      body.style.paddingTop = `${reserved + extra}px`;
    }
  }

  // Retire that space before the student reaches it. Move the scroll origin
  // by exactly the same distance so the content under the pointer stays put.
  practice.addEventListener("scroll", event => {
    const pane = event.target;
    if (!pane.matches(".pane-scroll")) return;
    const body = pane.querySelector(".exercise-body");
    if (!body) return;
    const space = parseFloat(body.style.paddingTop);
    if (!space || pane.scrollTop > space + parseFloat(getComputedStyle(pane).paddingTop)) return;
    const position = pane.scrollTop;
    body.style.paddingTop = "";
    body.style.minHeight = "";
    pane.scrollTop = position - space;
  }, true);

  practice.addEventListener("htmx:afterSettle", event => {
    const target = event.detail.target;
    if (!target.matches(".step-list, .answer-error")) return;
    const submitted = target.querySelector("[data-submitted]");
    const focus = target.matches(".answer-error") ? target :
      submitted?.querySelector(".solution-confirmed") || submitted?.querySelector(".grade");
    if (!focus) return;
    if (focus.matches(".grade")) keepVerdictVisible(focus);
    if (document.activeElement !== document.body && !target.contains(document.activeElement)) return;
    if (!focus.getClientRects().length || getComputedStyle(focus).visibility === "hidden") return;
    focus.focus({preventScroll: true});
  });
  for (const name of ["htmx:sendError", "htmx:responseError", "htmx:timeout"]) {
    practice.addEventListener(name, event => {
      const alert = event.target.querySelector(".answer-error");
      if (alert) alert.textContent = "Не удалось получить результат. Проверь соединение и обнови страницу.";
    });
  }
  restore();
})();
