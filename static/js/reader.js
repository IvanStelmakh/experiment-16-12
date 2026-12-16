(() => {
  const layout = document.querySelector(".reader-layout");
  if (!layout) return;
  const drawer = layout.querySelector(".section-drawer");
  const sections = layout.querySelector(".section-list");
  const toggle = layout.querySelector('[aria-controls="sections"]');
  const docked = matchMedia("(min-width: 768px)");
  let expanded = true;

  // Keep a single list of links. Only the phone drawer is modal.
  function arrangeSections() {
    if (docked.matches) {
      drawer.close();
      drawer.before(sections);
      toggle.removeAttribute("aria-haspopup");
      toggle.setAttribute("aria-expanded", expanded);
      sections.hidden = !expanded;
    } else {
      drawer.append(sections);
      toggle.setAttribute("aria-haspopup", "dialog");
      toggle.removeAttribute("aria-expanded");
      sections.hidden = false;
    }
  }
  arrangeSections();
  docked.addEventListener("change", arrangeSections);
  toggle.addEventListener("click", () => {
    if (!docked.matches) {
      drawer.showModal();
      return;
    }
    expanded = !expanded;
    toggle.setAttribute("aria-expanded", expanded);
    sections.hidden = !expanded;
  });
  drawer.addEventListener("click", event => {
    if (event.clientX > drawer.getBoundingClientRect().right) drawer.close();
  });

  const reader = document.querySelector(".reader");
  if (!reader) return;
  const practice = reader.querySelector("#practice");
  if (!practice) return;

  const wide = matchMedia("(min-width: 1024px)");
  const theory = reader.querySelector(".theory .pane-scroll");
  const current = () => practice.querySelector("[data-problem]").dataset;
  const pending = () => practice.querySelector("[data-pending]") !== null;
  const tabs = reader.querySelectorAll("[data-show]");
  const start = reader.querySelector("[data-start-practice]");
  const resume = reader.querySelector('.reader-end [data-show="practice"]');

  function track(pane, automatic) {
    const values = {automatic: automatic ? "1" : "0"};
    if (pane === "practice") {
      values.problem = current().problem;
      const deferred = practice.querySelector("[data-deferred-solution]");
      if (deferred && window.htmx) {
        // Fetch the solution with the view that actually displays it. The
        // direct exercise link remains usable if the request fails.
        htmx.ajax("POST", reader.dataset.track, {
          source: deferred, target: deferred.closest(".step-list"), values,
        }).catch(() => {});
        return;
      }
    }
    fetch(reader.dataset.track, {
      method: "POST", body: new URLSearchParams(values), keepalive: true,
      headers: {"X-CSRFToken": reader.dataset.csrf},
    });
  }

  function updateTabs(pane) {
    reader.dataset.pane = pane;
    for (const link of tabs) {
      if (link.dataset.show === "practice" && !pending()) link.href = current().url;
      if (link.dataset.show === pane) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    if (pending()) return;
    const active = practice.querySelector('[aria-current="page"]');
    const strip = active.parentElement;
    strip.scrollLeft = active.offsetLeft - strip.clientWidth / 2 + active.offsetWidth / 2;
  }

  function recordCompanion() {
    if (wide.matches && !pending()) {
      track(reader.dataset.pane === "practice" ? "theory" : "practice", true);
    }
  }

  // All exercise links share #practice via hx-sync. A newer tab or history
  // navigation must also supersede a request that hasn't swapped yet.
  function cancelExerciseRequest() {
    window.htmx?.trigger(practice, "htmx:abort");
  }

  // Keep the theory DOM in place on exercise changes. Store only navigation
  // state in history so course HTML never has to be cached in local storage.
  function remember() {
    const pane = practice.querySelector(".pane-scroll");
    // Temporary space used to keep a verdict visible is absent on a fresh page.
    const reserved = parseFloat(pane.querySelector(".exercise-body")?.style.paddingTop) || 0;
    history.replaceState({
      pane: reader.dataset.pane, problem: current().problem,
      theory: theory.scrollTop, practice: Math.max(0, pane.scrollTop - reserved),
    }, "");
  }

  const saved = history.state;
  updateTabs(reader.dataset.pane);
  if (saved?.pane && saved.problem === current().problem) {
    window.addEventListener("load", () => {
      theory.scrollTop = saved.theory;
      practice.querySelector(".pane-scroll").scrollTop = saved.practice;
    }, {once: true});
  } else {
    remember();
  }
  recordCompanion();
  wide.addEventListener("change", () => {
    updateTabs(reader.dataset.pane);
    recordCompanion();
  });

  start?.addEventListener("htmx:afterRequest", event => {
    if (event.detail.failed) start.querySelector("[role=alert]").hidden = false;
  });

  for (const link of tabs) {
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const pane = link.dataset.show;
      cancelExerciseRequest();
      if (pending()) {
        // The narrow-screen exercise tab only shows the reading hint until
        // the student uses the button. It is not an exercise view.
        if (pane !== reader.dataset.pane && pane === "theory") track("theory", false);
        updateTabs(pane);
        return;
      }
      if (pane !== reader.dataset.pane) {
        remember();
        updateTabs(pane);
        history.pushState({}, "", link.href);
        remember();
        track(pane, false);
      }
      if (link === resume) practice.querySelector(".pane-scroll").focus({preventScroll: true});
    });
  }

  practice.addEventListener("htmx:beforeSwap", event => {
    const target = event.detail.target;
    if (!event.detail.shouldSwap) return;
    const deferred = target !== practice && target.querySelector("[data-deferred-solution]");
    if (target !== practice && !deferred) return;
    if (new URL(event.detail.xhr.responseURL).pathname !== event.detail.pathInfo.requestPath) {
      event.detail.shouldSwap = false;
      // Sign-in must resume at the exercise URL. The tracking URL only accepts POST.
      location.assign(deferred ? deferred.href : event.detail.xhr.responseURL);
      return;
    }
    if (target === practice) remember();
  });
  practice.addEventListener("htmx:afterSwap", event => {
    if (event.detail.target.matches(".step-list")) {
      updateTabs(reader.dataset.pane);
      return;
    }
    if (event.detail.target !== practice) return;
    if (start) {
      start.hidden = true;
      resume.hidden = false;
    }
    updateTabs("practice");
    if (location.pathname !== current().url) history.pushState({}, "", current().url);
    remember();
    practice.querySelector("h3").focus({preventScroll: true});
  });

  window.addEventListener("popstate", event => {
    cancelExerciseRequest();
    const state = event.state;
    if (!state?.pane) return;
    if (state.problem !== current().problem) {
      location.reload();
      return;
    }
    // Both panes are still mounted. Their live offsets are newer than the
    // history snapshot, which is only needed after a full page load.
    updateTabs(state.pane);
    remember();
    track(state.pane, false);
  });
})();
