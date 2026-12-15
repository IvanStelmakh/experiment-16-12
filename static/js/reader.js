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
  const tabs = reader.querySelectorAll("[data-show]");

  function track(pane, automatic) {
    const body = new URLSearchParams({automatic: automatic ? "1" : "0"});
    if (pane === "practice") body.set("problem", current().problem);
    fetch(reader.dataset.track, {
      method: "POST", body, keepalive: true,
      headers: {"X-CSRFToken": reader.dataset.csrf},
    });
  }

  function updateTabs(pane) {
    reader.dataset.pane = pane;
    for (const link of tabs) {
      if (link.dataset.show === "practice") link.href = current().url;
      if (link.dataset.show === pane) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    const active = practice.querySelector('[aria-current="page"]');
    const strip = active.parentElement;
    strip.scrollLeft = active.offsetLeft - strip.clientWidth / 2 + active.offsetWidth / 2;
  }

  function recordCompanion() {
    if (wide.matches) track(reader.dataset.pane === "practice" ? "theory" : "practice", true);
  }

  // All exercise links share #practice via hx-sync. A newer tab or history
  // navigation must also supersede a request that hasn't swapped yet.
  function cancelExerciseRequest() {
    window.htmx?.trigger(practice, "htmx:abort");
  }

  // Keep the theory DOM in place on exercise changes. Store only navigation
  // state in history so course HTML never has to be cached in local storage.
  function remember() {
    history.replaceState({
      pane: reader.dataset.pane, problem: current().problem,
      theory: theory.scrollTop, practice: practice.querySelector(".pane-scroll").scrollTop,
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

  for (const link of tabs) {
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const pane = link.dataset.show;
      if (pane === reader.dataset.pane) return;
      cancelExerciseRequest();
      remember();
      updateTabs(pane);
      history.pushState({}, "", link.href);
      remember();
      track(pane, false);
    });
  }

  practice.addEventListener("htmx:beforeSwap", event => {
    if (event.detail.target !== practice || !event.detail.shouldSwap) return;
    if (new URL(event.detail.xhr.responseURL).pathname !== event.detail.pathInfo.requestPath) {
      event.detail.shouldSwap = false;
      location.assign(event.detail.xhr.responseURL);
      return;
    }
    remember();
  });
  practice.addEventListener("htmx:afterSwap", event => {
    if (event.detail.target !== practice) return;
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
