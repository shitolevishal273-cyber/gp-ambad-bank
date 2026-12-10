(() => {
  const rotator = document.querySelector('[data-ad-rotator]');
  if (!rotator) return;
  const slides = [...rotator.querySelectorAll('[data-ad-slide]')];
  const dots = [...rotator.querySelectorAll('[data-ad-dot]')];
  const previous = rotator.querySelector('[data-ad-prev]');
  const next = rotator.querySelector('[data-ad-next]');
  const personProp = rotator.querySelector('[data-person-prop]');
  const personSymbol = rotator.querySelector('[data-person-symbol]');
  const personLabel = rotator.querySelector('[data-person-label]');
  if (slides.length < 2) return;
  let active = 0, carouselTimer = null, propTimer = null, propIndex = 0;
  const props = [
    { symbol: '₹', label: 'SMART BANKING', kind: 'cash' },
    { symbol: '▱', label: 'YOUR LAPTOP', kind: 'laptop' },
    { symbol: '▯', label: 'MOBILE BANKING', kind: 'phone' }
  ];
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
  const changeProp = () => {
    if (!personProp || !personSymbol || !personLabel) return;
    const item = props[propIndex % props.length];
    personProp.className = 'person-prop prop-' + item.kind;
    personSymbol.textContent = item.symbol;
    personLabel.textContent = item.label;
    personProp.setAttribute('aria-label', item.label);
    propIndex += 1;
  };
  const stop = () => {
    if (carouselTimer) window.clearInterval(carouselTimer);
    if (propTimer) window.clearInterval(propTimer);
    carouselTimer = null; propTimer = null;
  };
  const start = () => {
    stop();
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    carouselTimer = window.setInterval(() => show(active + 1), 1000);
    propTimer = window.setInterval(changeProp, 1000);
  };
  dots.forEach((dot, i) => dot.addEventListener('click', () => show(i)));
  previous?.addEventListener('click', () => show(active - 1));
  next?.addEventListener('click', () => show(active + 1));
  rotator.addEventListener('mouseenter', stop);
  rotator.addEventListener('mouseleave', start);
  rotator.addEventListener('focusin', stop);
  rotator.addEventListener('focusout', (event) => { if (!rotator.contains(event.relatedTarget)) start(); });
  document.addEventListener('visibilitychange', () => document.hidden ? stop() : start());
  changeProp(); show(0); start();
})();
