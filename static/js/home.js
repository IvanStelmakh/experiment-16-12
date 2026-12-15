(() => {
  // Project a fixed mathematical surface onto the cover. The drawing is decorative.
  function drawSurface(canvas) {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.strokeStyle = getComputedStyle(canvas).color;
    ctx.lineWidth = 1.6;

    function point(i, j) {
      const x = (i - j) * 0.46;
      const y = (i + j) / 2;
      const z = 0.34 * Math.cos(3.55 * i + 1.25 * j) + 0.17 * Math.sin(3.4 * j) - 0.2 * i;
      ctx.lineTo(canvas.width * (0.51 + x * 0.69), canvas.height * (0.56 + 0.31 * y - 0.52 * z - 0.18 * x));
    }

    ctx.globalAlpha = 0.84;
    for (let j = -30; j <= 30; j++) {
      ctx.beginPath();
      for (let i = -30; i <= 30; i++) point(i / 30, j / 30);
      ctx.stroke();
    }
    ctx.globalAlpha = 0.48;
    for (let i = -30; i <= 30; i += 2) {
      ctx.beginPath();
      for (let j = -30; j <= 30; j++) point(i / 30, j / 30);
      ctx.stroke();
    }
  }

  document.querySelectorAll(".course-surface").forEach(drawSurface);
  const intro = document.querySelector(".course-intro");
  if (!intro) return;
  const summary = intro.querySelector("summary");
  const body = intro.querySelector(".course-intro__body");
  const form = intro.querySelector("form");
  const close = intro.querySelector("[data-intro-close]");

  function fold() {
    // On a phone the summary may be several screens above the button.
    summary.focus({preventScroll: true});
    summary.scrollIntoView({block: "center"});
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || !body.animate) {
      intro.open = false;
      return;
    }
    const animation = body.animate(
      [
        {height: body.offsetHeight + "px", opacity: 1, overflow: "hidden"},
        {height: 0, paddingTop: 0, opacity: 0, overflow: "hidden"},
      ],
      {duration: 300, easing: "ease-in-out"}
    );
    animation.onfinish = () => { intro.open = false; };
  }

  close.hidden = !!form;
  close.addEventListener("click", fold);
  if (!form) return;
  form.addEventListener("htmx:afterRequest", event => {
    if (event.detail.xhr.status !== 204) {
      form.querySelector('[role="alert"]').hidden = false;
      return;
    }
    form.hidden = true;
    close.hidden = false;
    fold();
  });
})();
