// Hand-built charts in HTML and SVG: no chart library, and theme colours come from CSS.
import { $, $$, NAMES, countTo, esc, num, plural } from './ui.js';

const ORDER = ['positive', 'neutral', 'negative'];

export function renderSpectrum(root, summary) {
  if (!root.children.length) {
    root.innerHTML = ORDER.map((label) =>
      `<div class="seg ${label} gone"><span class="long"></span><span class="short"></span></div>`).join('');
    void root.offsetWidth; // so the first widths animate too
  }
  for (const label of ORDER) {
    const segment = $(`.seg.${label}`, root);
    const item = summary.find((s) => s.label === label);
    const count = item?.count ?? 0;
    segment.style.flexGrow = count;
    segment.classList.toggle('gone', !count);
    if (!count) continue;
    segment.dataset.tip = `${item.percent}% ${NAMES[label]}\n${plural(count, 'review')}`;
    $('.long', segment).textContent = `${item.percent}% ${NAMES[label]}`;
    $('.short', segment).textContent = `${item.percent}%`;
  }
}

export function renderKpis(root, summary) {
  const layout = summary.map((s) => s.label).join();
  if (root.dataset.layout !== layout) {
    root.dataset.layout = layout;
    root.innerHTML = summary.map((s) => `<article class="kpi ${s.label}"><h3>${NAMES[s.label]}</h3>
      <p class="kpi-value">0%</p><p class="kpi-sub">0 reviews</p></article>`).join('');
  }
  summary.forEach((s, i) => {
    countTo($('.kpi-value', root.children[i]), s.percent, '%');
    countTo($('.kpi-sub', root.children[i]), s.count, ' reviews');
  });
}

export function renderPhrases(root, items, kind, onPick) {
  if (!items.length) {
    root.innerHTML = '<p class="hint">No phrase is repeated in these reviews yet.</p>';
    return;
  }
  const most = Math.max(...items.map((item) => item.count));
  root.innerHTML = items.map((item, i) => `
    <button class="phrase ${kind}" style="--i:${i}; --w:${(item.count / most) * 100}%" data-phrase="${esc(item.phrase)}">
      <span class="phrase-name">${esc(item.phrase)}</span>
      <span class="phrase-track"><i></i></span>
      <span class="phrase-count">${num(item.count)}</span>
    </button>`).join('');
  $$('button', root).forEach((b) => { b.onclick = () => onPick(b.dataset.phrase, kind); });
}

const niceMax = (value) => {
  const unit = 10 ** Math.max(0, Math.floor(Math.log10(value)) - 1);
  return Math.ceil(value / (4 * unit)) * 4 * unit;
};

// Bars: reviews per month (left axis). Line: percent positive (right axis).
export function renderTrend(root, months, marked, animate) {
  const width = root.clientWidth || 720;
  const height = 270;
  const [left, right, top, bottom] = [40, 42, 14, 26];
  const inner = height - top - bottom;
  const most = niceMax(Math.max(1, ...months.map((m) => m.reviews)));
  const step = (width - left - right) / months.length;
  const x = (i) => left + step * (i + 0.5);
  const yVolume = (v) => top + inner * (1 - v / most);
  const yShare = (p) => top + inner * (1 - p / 100);
  const bar = Math.max(1.5, Math.min(30, step * 0.64));

  const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => {
    const y = top + inner * (1 - f);
    return `<line class="grid-line" x1="${left}" x2="${width - right}" y1="${y}" y2="${y}"/>
      <text x="${left - 8}" y="${y + 4}" text-anchor="end">${num(most * f)}</text>
      <text x="${width - right + 8}" y="${y + 4}">${f * 100}%</text>`;
  }).join('');

  const bars = months.map((m, i) => (m.reviews ? `<rect class="vol" x="${x(i) - bar / 2}"
    y="${yVolume(m.reviews)}" width="${bar}" height="${top + inner - yVolume(m.reviews)}"
    rx="${Math.min(4, bar / 3)}" style="animation-delay:${Math.min(i * 14, 500)}ms"/>` : '')).join('');

  // Months with very few reviews are drawn hollow and not joined to the line
  const line = months.map((m, i) => [m, i]).filter(([m]) => m.reviews && !m.thin)
    .map(([m, i], n) => `${n ? 'L' : 'M'}${x(i)},${yShare(m.positive_pct)}`).join('');
  const radius = months.length > 48 ? 2.5 : 3.5;
  const dots = months.map((m, i) => (m.reviews ? `<circle class="pt ${m.thin ? 'thin' : ''}"
    cx="${x(i)}" cy="${yShare(m.positive_pct)}" r="${radius}"/>` : '')).join('');

  const at = months.findIndex((m) => m.month === marked);
  const wide = Math.max(step, 8);
  const band = at < 0 ? '' : `<rect class="mark-band" x="${x(at) - wide / 2}" y="${top}" width="${wide}" height="${inner}" rx="4"/>`;
  const ring = at < 0 ? '' : `<circle class="mark-ring" cx="${x(at)}" cy="${yShare(months[at].positive_pct)}" r="7"/>`;

  const every = Math.ceil(60 / step);
  const years = Math.ceil(44 / (step * 12));
  const axis = months.map((m, i) => {
    let text = i % every ? '' : m.label;
    if (months.length > 24) {
      const year = Number(m.month.slice(0, 4));
      text = m.month.endsWith('-01') && year % years === 0 ? year : '';
    }
    return text ? `<text x="${x(i)}" y="${height - 6}" text-anchor="middle">${text}</text>` : '';
  }).join('');

  const hits = months.map((m, i) => {
    const tip = m.reviews
      ? `${m.label}\n${plural(m.reviews, 'review')}\n${m.positive_pct}% positive\n${num(m.negative)} negative`
      : `${m.label}\nNo reviews`;
    const focusable = m.reviews && months.length <= 36 ? 'tabindex="0" role="button"' : '';
    return `<rect class="hit" x="${x(i) - step / 2}" y="${top}" width="${step}" height="${inner}"
      data-month="${m.month}" data-tip="${tip}" aria-label="${m.label}" ${focusable}/>`;
  }).join('');

  root.innerHTML = `<svg class="${animate ? 'animate' : ''}" viewBox="0 0 ${width} ${height}" height="${height}">
    ${grid}${band}${bars}<path class="line" pathLength="1" d="${line}"/>${dots}${ring}${axis}${hits}</svg>`;
}

const parts = (name, counts, total) => Object.entries(counts).filter(([, count]) => count)
  .map(([label, count]) => `<i class="${label}" style="flex:${count}"
    data-tip="${esc(name)}\n${NAMES[label]}: ${num(count)} (${Math.round((count * 100) / total)}%)"></i>`).join('');

export function renderProducts(root, items, picked, onPick) {
  const most = items[0]?.total || 1;
  root.innerHTML = items.map((item, i) => `
    <button class="prod ${picked.includes(item.name) ? 'picked' : ''}" data-name="${esc(item.name)}" aria-pressed="${picked.includes(item.name)}">
      <span class="prod-name" data-tip="${esc(item.name)}">${esc(item.name)}</span>
      <span><span class="prod-bar" style="width:${(item.total / most) * 100}%; --i:${Math.min(i, 12)}">${parts(item.name, item.counts, item.total)}</span></span>
      <span class="prod-total">${num(item.total)}</span>
    </button>`).join('');
  $$('button', root).forEach((b) => { b.onclick = () => onPick(b.dataset.name); });
}

const short = (name) => (name.length > 40 ? `${name.slice(0, 39)}…` : name);

export function renderCompare(grid, verdict, sides, onPhrase) {
  const chips = (items, kind, product) => (items.length
    ? `<div class="chips">${items.map((i) => `<button class="chip ${kind}" data-phrase="${esc(i.phrase)}"
        data-kind="${kind}" data-product="${esc(product)}">${esc(i.phrase)}<b>${num(i.count)}</b></button>`).join('')}</div>`
    : '<p class="hint">Nothing repeated yet.</p>');

  grid.innerHTML = sides.map((side) => `
    <article class="side">
      <h4 data-tip="${esc(side.name)}">${esc(side.name)}</h4>
      <p class="hint">${plural(side.total, 'review')}</p>
      <div class="mini-bar">${side.summary.filter((s) => s.count).map((s) => `<i class="${s.label}" style="flex:${s.count}"></i>`).join('')}</div>
      <ul>${side.summary.map((s) => `<li class="${s.label}"><b>${s.percent}%</b>${NAMES[s.label]}</li>`).join('')}</ul>
      <h5>Top praise</h5>${chips(side.praise, 'positive', side.name)}
      <h5>Top complaints</h5>${chips(side.complaints, 'negative', side.name)}
    </article>`).join('');
  $$('.chip', grid).forEach((c) => { c.onclick = () => onPhrase(c.dataset.phrase, c.dataset.kind, c.dataset.product); });

  const [a, b] = sides;
  const bad = (side) => side.summary.find((s) => s.label === 'negative').percent;
  const gap = bad(a) - bad(b);
  if (!a.total || !b.total) verdict.textContent = 'One of these products has no reviews in this view.';
  else if (!gap) verdict.textContent = 'Both have the same share of negative reviews.';
  else verdict.textContent = `${short((gap > 0 ? a : b).name)} has ${plural(Math.abs(gap), 'point')} more negative reviews than ${short((gap > 0 ? b : a).name)}.`;
}
