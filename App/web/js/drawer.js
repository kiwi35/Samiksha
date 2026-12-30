// Slide-out panel that lists the real reviews behind a number.
import { api, params } from './api.js';
import { $, esc, reviewCard } from './ui.js';

export function createDrawer() {
  const drawer = $('#drawer');
  const scrim = $('#scrim');
  const list = $('#drawer-list');
  const more = $('#drawer-more');
  let current = null;
  let offset = 0;
  let ticket = 0;
  let opener = null;

  async function load() {
    const mine = ++ticket;
    more.disabled = true;
    try {
      const data = await api(`/api/reviews?${params({ ...current.filter, offset, limit: 5 })}`);
      if (mine !== ticket) return; // a newer request replaced this one
      list.insertAdjacentHTML('beforeend', data.items.map(reviewCard).join(''));
      offset += data.items.length;
      more.hidden = offset >= data.total;
      $('#drawer-sub').textContent = current.describe(data.total);
      if (!data.total) list.innerHTML = '<p class="hint">No reviews match.</p>';
    } catch (error) {
      list.innerHTML = `<p class="hint">${esc(error.message)}</p>`;
      more.hidden = true;
    }
    more.disabled = false;
  }

  function open({ title, describe, filter, chips = '' }) {
    if (!drawer.classList.contains('open')) opener = document.activeElement;
    current = { describe, filter };
    offset = 0;
    $('#drawer-title').textContent = title;
    $('#drawer-sub').textContent = 'Loading reviews…';
    $('#drawer-chips').innerHTML = chips;
    list.innerHTML = '';
    more.hidden = true;
    drawer.classList.add('open');
    scrim.classList.add('open');
    $('.drawer-body', drawer).scrollTop = 0;
    $('#drawer-close').focus({ preventScroll: true });
    load();
  }

  function close() {
    if (!drawer.classList.contains('open')) return;
    drawer.classList.remove('open');
    scrim.classList.remove('open');
    opener?.focus?.({ preventScroll: true });
  }

  more.onclick = load;
  scrim.onclick = close;
  $('#drawer-close').onclick = close;
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') close(); });
  return { open, close };
}
