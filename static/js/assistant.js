(() => {
  "use strict";

  // Django sends one JSON string per SSE event. A network chunk can split a
  // Cyrillic character, a delimiter or contain several events at once.
  async function readReply(response, onDelta) {
    if (response.status === 400 && response.headers.get("Content-Type")?.includes("application/json")) {
      return {error: (await response.json()).error};
    }
    if (!response.ok || !response.headers.get("Content-Type")?.startsWith("text/event-stream")) {
      throw new Error();
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    try {
      while (true) {
        const {value, done} = await reader.read();
        if (done) throw new Error();
        buffer += value;
        let end;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const [event, data] = buffer.slice(0, end).split("\n");
          buffer = buffer.slice(end + 2);
          const text = JSON.parse(data.slice("data: ".length));
          if (event === "event: done") return {html: text};
          if (event === "event: error") return {error: text};
          if (event === "event: delta") onDelta(text);
        }
      }
    } finally {
      reader.cancel().catch(() => {});
    }
  }

  function movablePanel(panel, phone) {
    const heading = panel.querySelector(".chat-heading");
    const grip = heading.querySelector(".chat-grip");
    let drag;

    // Measure from the bottom left so expanding grows up and to the right.
    // CSS bounds both offsets, including when the viewport changes.
    function position() {
      const rect = panel.getBoundingClientRect();
      return {left: rect.left, bottom: document.documentElement.clientHeight - rect.bottom};
    }
    function move(left, bottom) {
      panel.style.setProperty("--chat-left", left + "px");
      panel.style.setProperty("--chat-bottom", bottom + "px");
    }
    heading.addEventListener("pointerdown", event => {
      if (phone.matches || !event.isPrimary || event.button !== 0 || event.target.closest("button")) return;
      event.preventDefault();
      heading.setPointerCapture(event.pointerId);
      drag = {id: event.pointerId, x: event.clientX, y: event.clientY, ...position()};
      heading.classList.add("dragging");
    });
    heading.addEventListener("pointermove", event => {
      if (drag?.id !== event.pointerId) return;
      move(drag.left + event.clientX - drag.x, drag.bottom + drag.y - event.clientY);
    });
    // The browser releases pointer capture on both pointerup and pointercancel.
    heading.addEventListener("lostpointercapture", event => {
      if (drag?.id !== event.pointerId) return;
      drag = null;
      heading.classList.remove("dragging");
    });
    grip.addEventListener("keydown", event => {
      const {left, bottom} = position();
      const step = event.shiftKey ? 64 : 16;
      switch (event.key) {
        case "ArrowLeft": move(left - step, bottom); break;
        case "ArrowRight": move(left + step, bottom); break;
        case "ArrowUp": move(left, bottom + step); break;
        case "ArrowDown": move(left, bottom - step); break;
        case "Home": move(0, 0); break;
        default: return;
      }
      event.preventDefault();
    });
  }

  function setup(chat) {
    const panel = chat.closest("dialog");
    const log = chat.querySelector(".chat-log");
    const welcome = chat.querySelector(".chat-welcome");
    const form = chat.querySelector("form");
    const field = form.elements.text;
    const send = form.querySelector('[type="submit"]');
    const error = form.querySelector('[role="alert"]');
    const bottom = () => { log.scrollTop = log.scrollHeight; };
    const nearBottom = () => log.scrollHeight - log.clientHeight - log.scrollTop < 48;
    const update = () => { send.disabled = field.readOnly || field.disabled || !field.value.trim(); };
    const typeset = () => log.dispatchEvent(new CustomEvent("chat:render", {bubbles: true}));

    if (panel) {
      const phone = matchMedia("(max-width: 767.98px)");
      const expand = chat.querySelector("[data-expand]");
      const opener = document.querySelector('[aria-controls="section-assistant"]');
      movablePanel(panel, phone);
      function show() {
        if (phone.matches) panel.showModal();
        else panel.show();
      }
      function close() {
        panel.close();
        opener.focus({preventScroll: true});
      }
      function syncExercise() {
        if (field.readOnly || field.disabled || (field.value && !/^Упражнение \d+: $/.test(field.value))) return;
        const title = document.querySelector('.reader[data-pane="practice"] #practice [data-exercise]');
        field.value = title ? "Упражнение " + title.dataset.exercise + ": " : "";
        update();
      }
      opener.addEventListener("click", () => {
        show();
        bottom();
        syncExercise();
        field.focus({preventScroll: true});
      });
      document.addEventListener("htmx:afterSwap", event => {
        if (panel.open && event.detail.target.id === "practice") syncExercise();
      });
      phone.addEventListener("change", () => {
        if (!panel.open) return;
        panel.close();
        show();
      });
      expand.addEventListener("click", () => {
        const pinned = nearBottom();
        const large = panel.classList.toggle("expanded");
        expand.setAttribute("aria-pressed", large);
        expand.textContent = large ? "Уменьшить" : "Развернуть";
        if (pinned) bottom();
      });
      chat.querySelector("[data-fold]").addEventListener("click", close);
      document.addEventListener("keydown", event => {
        if (event.key === "Escape" && panel.open && !document.querySelector(".section-drawer[open]")) {
          event.preventDefault();
          close();
        }
      });
    } else {
      window.addEventListener("load", bottom, {once: true});
    }

    if (field.disabled) return;
    function edit() {
      if (!error.hidden) {
        saveSent(null);
        error.hidden = true;
      }
      update();
    }
    field.addEventListener("input", edit);
    welcome.addEventListener("click", event => {
      const example = event.target.closest("button");
      if (!example || field.readOnly) return;
      field.value = example.textContent;
      field.focus();
      edit();
    });
    field.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        if (!send.disabled) form.requestSubmit();
      }
    });
    log.addEventListener("click", async event => {
      const button = event.target.closest("[data-before]");
      if (!button) return;
      button.disabled = true;
      try {
        const url = new URL(form.action);
        url.searchParams.set("before", button.dataset.before);
        const response = await fetch(url);
        if (!response.ok || response.redirected) throw new Error();
        const html = await response.text();
        const offset = log.scrollHeight - log.scrollTop;
        button.insertAdjacentHTML("beforebegin", html);
        button.remove();
        typeset();
        log.scrollTop = log.scrollHeight - offset;
      } catch {
        button.textContent = "Не удалось загрузить. Повторить";
        button.disabled = false;
      }
    });

    let active;
    let timer;
    let generation = 0;
    const interrupted = "Ответ прервался. Попробуй отправить вопрос ещё раз.";
    const latest = () => log.querySelector("article[data-message-id]:last-of-type")?.dataset.messageId || "0";
    // A failed request leaves neither a reservation nor a message on the server.
    // Keep its question in this tab for manual retry, scoped to this student and chat.
    const marker = "chat-sent:" + chat.dataset.student + ":" + form.action;
    let sent;
    function saveSent(draft) {
      sent = draft;
      try {
        if (sent) sessionStorage.setItem(marker, JSON.stringify(sent));
        else sessionStorage.removeItem(marker);
      } catch { /* Storage is optional. */ }
    }

    function showPending(question) {
      active?.pending.remove();
      field.readOnly = true;
      update();
      error.hidden = true;
      welcome.hidden = true;
      log.hidden = false;
      const pending = document.createElement("div");
      pending.className = "chat-pending";
      const asked = document.createElement("div");
      asked.className = "chat-message chat-message--user";
      asked.textContent = question;
      const reply = document.createElement("div");
      reply.className = "chat-message chat-message--assistant";
      reply.textContent = "Думаю…";
      pending.append(asked, reply);
      log.append(pending);
      active = {question, pending, reply};
      bottom();
    }

    function appendMessages(html) {
      const pinned = nearBottom();
      welcome.hidden = true;
      log.hidden = false;
      // Only server-rendered, sanitised messages are HTML. Keep any pending bubble last.
      if (active) active.pending.insertAdjacentHTML("beforebegin", html);
      else log.insertAdjacentHTML("beforeend", html);
      typeset();
      if (pinned) bottom();
    }

    function finish(failure) {
      active?.pending.remove();
      active = null;
      log.hidden = !log.childElementCount;
      welcome.hidden = !log.hidden;
      if (sent) {
        field.value = sent.question;
        saveSent({...sent, time: 0});
        error.textContent = failure || interrupted;
        error.hidden = false;
      }
      field.readOnly = false;
      update();
    }

    // A new document cannot reattach to the original stream. Look up only
    // newer messages in this conversation until its reservation is released.
    async function recover(version, retries = 0) {
      const url = new URL(form.action);
      url.searchParams.set("after", latest());
      if (sent?.id) url.searchParams.set("submission_id", sent.id);
      let data;
      try {
        const response = await fetch(url);
        if (!response.ok || response.redirected) throw new Error();
        data = await response.json();
      } catch {
        if (version !== generation) return;
        if (retries < 3) {
          timer = setTimeout(() => recover(version, retries + 1), 1000);
        } else {
          finish();
        }
        return;
      }
      if (version !== generation) return;
      // The cursor tracks shared history. Only this tab's submission ID confirms its draft.
      if (data.html) appendMessages(data.html);
      if (data.completed && sent) {
        saveSent(null);
        field.value = "";
        error.hidden = true;
      }
      if (data.pending) {
        if (active?.question !== data.pending) showPending(data.pending);
        if (data.busy && sent) field.value = sent.question;
        timer = setTimeout(() => recover(version), 900);
      } else if (sent && Date.now() - sent.time < 3000) {
        // A very fast return can beat the POST to the database.
        timer = setTimeout(() => recover(version), 400);
      } else {
        finish();
      }
    }

    function resume(persisted) {
      try { sent = JSON.parse(sessionStorage.getItem(marker)); } catch { /* Storage is optional. */ }
      // The completed exchange may already be in the server-rendered history.
      if (sent) {
        const questions = log.querySelectorAll("article[data-submission-id]");
        const saved = Array.from(questions).some(item => item.dataset.submissionId === sent.id);
        if (saved || typeof sent.question !== "string") saveSent(null);
      }
      const question = (!persisted && chat.dataset.question) || sent?.question;
      if (question && !active) showPending(question);
      if (active || persisted) recover(generation);
    }

    window.addEventListener("pagehide", () => {
      generation++;
      clearTimeout(timer);
    });
    window.addEventListener("pageshow", event => {
      if (event.persisted) resume(true);
    });
    resume(false);

    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (field.readOnly || !field.value.trim()) return;
      const question = field.value;
      const body = new FormData(form);
      if (panel) {
        // A shortcut draft can outlive an exercise swap. Match its displayed
        // position to the stable number in the current navigation.
        const number = question.match(/^Упражнение (\d+): /)?.[1];
        const tile = number && document.querySelectorAll(".exercise-tiles a")[Number(number) - 1];
        const current = document.querySelector("#practice [data-problem]:not([data-pending])");
        if (tile) body.set("problem", tile.dataset.exerciseNumber);
        else if (current) body.set("problem", current.dataset.problem);
      }
      clearTimeout(timer);
      const version = ++generation;
      const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
        byte => byte.toString(16).padStart(2, "0")).join("");
      body.set("submission_id", id);
      saveSent({id, question, time: Date.now()});
      field.value = "";
      showPending(question);
      let partial = "";
      try {
        const response = await fetch(form.action, {
          method: "POST", body, keepalive: true, headers: {Accept: "text/event-stream"},
        });
        const result = await readReply(response, delta => {
          if (version !== generation) return;
          const pinned = nearBottom();
          partial += delta;
          active.reply.textContent = partial;
          if (pinned) bottom();
        });
        if (version !== generation) return;
        if (result.html) {
          appendMessages(result.html);
          saveSent(null);
        }
        finish(result.error);
      } catch {
        if (version === generation) recover(version);
      }
    });
  }

  document.querySelectorAll("[data-chat]").forEach(setup);
})();
