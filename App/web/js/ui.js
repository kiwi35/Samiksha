// Shared helpers: formatting, count-up, tooltip, hover light and theme switch.
export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
export const calm = matchMedia('(prefers-reduced-motion: reduce)');
export const NAMES = { positive: 'Positive', neutral: 'Neutral', negative: 'Negative' };
export const num = (value) => Number(value).toLocaleString('en-US');
export const plural = (count, word) => `${num(count)} ${word}${count === 1 ? '' : 's'}`;
export const esc = (value) => String(value).replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Count from the number shown now to the new one
export function countTo(element, value, suffix = '') {
  const from = element._value ?? 0;
  element._value = value;
  cancelAnimationFrame(element._frame);
  if (calm.matches || from === value) {
    element.textContent = num(value) + suffix;
    return;
  }
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(1, Math.max(0, (now - start) / 800));
    element.textContent = num(Math.round(from + (value - from) * (1 - (1 - t) ** 3))) + suffix;
    if (t < 1) element._frame = requestAnimationFrame(step);
  };
  element._frame = requestAnimationFrame(step);
}

export const reviewCard = (review, index = 0) => `
  <article class="review ${review.label}" style="--i:${index}">
    <p>${review.parts.map(([text, hit]) => (hit ? `<mark>${esc(text)}</mark>` : esc(text))).join('')}</p>
    <footer><b>${NAMES[review.label]} ${Math.round(review.score * 100)}%</b>
      ${review.product ? `<span>${esc(review.product)}</span>` : ''}
      ${review.date ? `<span>${esc(review.date)}</span>` : ''}</footer>
  </article>`;

// One tooltip for every element with a data-tip attribute
export function initTooltip(tip) {
  const hide = () => tip.classList.remove('on');
  const show = (target, x, y) => {
    tip.textContent = target.dataset.tip;
    tip.classList.add('on');
    const { offsetWidth: width, offsetHeight: height } = tip;
    const left = Math.min(innerWidth - width - 8, Math.max(8, x - width / 2));
    const top = y - height - 14 > 8 ? y - height - 14 : y + 18;
    tip.style.transform = `translate(${left}px, ${top}px)`;
  };
  document.addEventListener('pointermove', (event) => {
    const target = event.target.closest?.('[data-tip]');
    if (target) show(target, event.clientX, event.clientY); else hide();
  }, { passive: true });
  document.addEventListener('focusin', (event) => {
    const target = event.target.closest?.('[data-tip]');
    if (!target || !target.matches(':focus-visible')) return;
    const box = target.getBoundingClientRect();
    show(target, box.x + box.width / 2, box.y);
  });
  for (const type of ['focusout', 'scroll', 'pointerdown']) document.addEventListener(type, hide, true);
}

export function initSpotlight() {
  document.addEventListener('pointermove', (event) => {
    const card = event.target.closest?.('.panel, .kpi');
    if (!card) return;
    const box = card.getBoundingClientRect();
    card.style.setProperty('--mx', `${event.clientX - box.x}px`);
    card.style.setProperty('--my', `${event.clientY - box.y}px`);
  }, { passive: true });
}

export function initTheme(button) {
  const root = document.documentElement;
  const flip = () => {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('theme', root.dataset.theme); } catch { /* private window */ }
  };
  button.addEventListener('click', () => {
    if (!document.startViewTransition || calm.matches) return flip();
    const box = button.getBoundingClientRect();
    const x = box.x + box.width / 2;
    const y = box.y + box.height / 2;
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    document.startViewTransition(flip).ready.then(() => root.animate(
      { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 700, easing: 'cubic-bezier(.22,1,.36,1)', pseudoElement: '::view-transition-new(root)' },
    ));
  });
}
