(() => {
  const rotator = document.querySelector('[data-ad-rotator]');
  if (!rotator) return;
  const slides = [...rotator.querySelectorAll('[data-ad-slide]')];
  const dots = [...rotator.querySelectorAll('[data-ad-dot]')];
  const previous = rotator.querySelector('[data-ad-prev]');
  const next = rotator.querySelector('[data-ad-next]');
  if (slides.length < 2) return;
  let active = 0;
  let timer = null;
  const show = (index) => {
    active = (index + slides.length) % slides.length;
    slides.forEach((slide, i) => {
      slide.classList.toggle('is-active', i === active);
      slide.setAttribute('aria-hidden', i === active ? 'false' : 'true');
    });
    dots.forEach((dot, i) => {
      dot.classList.toggle('is-active', i === active);
      dot.setAttribute('aria-pressed', i === active ? 'true' : 'false');
    });
  };
  const stop = () => { if (timer) window.clearInterval(timer); timer = null; };
  const start = () => { stop(); if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) timer = window.setInterval(() => show(active + 1), 5200); };
  dots.forEach((dot, i) => dot.addEventListener('click', () => { show(i); start(); }));
  previous?.addEventListener('click', () => { show(active - 1); start(); });
  next?.addEventListener('click', () => { show(active + 1); start(); });
  rotator.addEventListener('mouseenter', stop);
  rotator.addEventListener('mouseleave', start);
  rotator.addEventListener('focusin', stop);
  rotator.addEventListener('focusout', start);
  document.addEventListener('visibilitychange', () => document.hidden ? stop() : start());
  show(0); start();
})();
