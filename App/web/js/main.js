// Page state and wiring: upload, analyze, then redraw when a control changes.
import { api, params, post } from './api.js';
import { renderCompare, renderKpis, renderPhrases, renderProducts, renderSpectrum, renderTrend } from './charts.js';
import { createDrawer } from './drawer.js';
import { createGame } from './game.js';
import { $, $$, NAMES, countTo, esc, initSpotlight, initTheme, initTooltip, num, plural, reviewCard } from './ui.js';

const state = {
  dataset: null, // the uploaded file
  data: null,    // what the dashboard shows now
  polar: false,
  query: '',
  picked: [],    // the two products being compared
  live: null,    // probabilities of the last tested review
};
const ticket = { view: 0, compare: 0, live: 0 }; // ignore answers that arrive late
const drawer = createDrawer();
const game = createGame();
const view = () => ({ polar: state.polar, q: state.query });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const setStatus = (text) => { $('#status').textContent = text; };
function showError(message) {
  $('#banner').textContent = message;
  $('#banner').hidden = !message;
  if (message) window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function watchModel() {
  try {
    const { model } = await api('/api/status');
    const dot = $('#model-dot');
    dot.className = `dot ${model.state}`;
    dot.dataset.tip = { ready: 'Model ready', error: 'Model problem' }[model.state] || 'Loading the model';
    if (model.state === 'error') return showError(model.message);
    if (model.state === 'ready') return;
  } catch { /* try again */ }
  setTimeout(watchModel, 1500);
}

// ---------- Upload and column mapping ----------

function fillSelect(select, columns, chosen, optional) {
  select.innerHTML = (optional ? '<option value="">None</option>' : '')
    + columns.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
  select.value = chosen ?? '';
  select.disabled = false;
}

function setDataset(dataset, bytes) {
  state.dataset = dataset;
  const size = !bytes ? '' : bytes < 1048576 ? `, ${Math.ceil(bytes / 1024)} KB` : `, ${(bytes / 1048576).toFixed(1)} MB`;
  $('#file-name').textContent = dataset.name;
  $('#file-meta').textContent = `${plural(dataset.rows, 'row')}${size}. Drop another to replace.`;
  fillSelect($('#col-text'), dataset.columns, dataset.guess.text, false);
  fillSelect($('#col-date'), dataset.columns, dataset.guess.date, true);
  fillSelect($('#col-product'), dataset.columns, dataset.guess.product, true);
  $('#analyze').disabled = false;
  setStatus(`${plural(dataset.rows, 'row')} loaded`);
}

function clearResults() {
  ticket.view += 1;
  Object.assign(state, { data: null, picked: [], query: '' });
  $('#search').value = '';
  $('#search').disabled = true;
  $('#results').hidden = true;
  $('#empty').hidden = false;
  drawer.close();
  document.documentElement.style.removeProperty('--mood');
}

async function upload(file) {
  if (!file) return;
  if (!/\.(csv|xlsx)$/i.test(file.name)) return showError('Upload a .csv or .xlsx file.');
  if (file.size > 50 * 1048576) return showError('The file is larger than 50 MB. Split it and upload one part.');
  showError('');
  setStatus('Reading file…');
  try {
    const dataset = await api(`/api/upload?${params({ name: file.name })}`, { method: 'POST', body: file });
    clearResults();
    setDataset(dataset, file.size);
  } catch (error) {
    showError(error.message);
    setStatus(state.dataset ? `${plural(state.dataset.rows, 'row')} loaded` : 'No file loaded');
  }
}

// ---------- Analyze, loading screen ----------

let hideTimer;

function setBar(done, total) {
  $('#load-done').textContent = num(done);
  $('#load-total').textContent = num(total);
  $('#load-bar').style.transform = `scaleX(${total ? done / total : 0})`;
}

const timeLeft = (seconds) => (seconds == null ? 'Estimating time left'
  : seconds < 90 ? `About ${Math.max(1, Math.round(seconds))} seconds left`
    : `About ${Math.round(seconds / 60)} minutes left`);

function hideLoading() {
  $('#loading').classList.add('leaving');
  $('#analyze').disabled = !state.dataset;
  hideTimer = setTimeout(() => { $('#loading').hidden = true; }, 450);
}

async function followProgress() {
  const card = $('#load-card');
  clearTimeout(hideTimer);
  $('#loading').hidden = false;
  $('#loading').classList.remove('leaving');
  $('#analyze').disabled = true;
  card.classList.remove('with-game');
  $('#load-view').hidden = true;
  Object.assign($('#load-cancel'), { hidden: false, disabled: false, textContent: 'Cancel' });
  game.newWait();
  setBar(0, 0);
  const reveal = setTimeout(() => card.classList.add('with-game'), 1200); // quick files skip the game
  try {
    let progress = await api('/api/progress');
    while (progress.state === 'running') {
      $('#load-stage').textContent = progress.stage;
      setBar(progress.done, progress.total);
      $('#load-eta').textContent = timeLeft(progress.eta);
      await sleep(400);
      progress = await api('/api/progress');
    }
    if (progress.state === 'error') throw new Error(progress.error);
    if (progress.state === 'done') await finish(progress);
  } finally {
    clearTimeout(reveal);
    hideLoading();
  }
}

async function finish({ done, total }) {
  setBar(done, total);
  $('#load-stage').textContent = 'Your dashboard is ready';
  $('#load-eta').textContent = '';
  $('#load-cancel').hidden = true;
  watchModel(); // updates the status dot if the model has only just loaded
  if (game.played) { // do not cut off someone who is mid-game
    const button = $('#load-view');
    button.hidden = false;
    button.scrollIntoView({ block: 'nearest' });
    await Promise.race([new Promise((resolve) => { button.onclick = resolve; }), sleep(4000)]);
  } else {
    await sleep(450);
  }
  await refresh(true);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function analyze() {
  showError('');
  drawer.close();
  try {
    await post('/api/analyze', {
      text_col: $('#col-text').value,
      date_col: $('#col-date').value || null,
      product_col: $('#col-product').value || null,
      limit: Number($('#limit').value) || null,
    });
    await followProgress();
  } catch (error) {
    showError(error.message);
  }
}

// ---------- Dashboard ----------

async function refresh(first = false) {
  const mine = ++ticket.view;
  try {
    const data = await api(`/api/dashboard?${params(view())}`);
    if (mine !== ticket.view) return;
    state.data = data;
    render(data, first);
  } catch (error) {
    if (mine === ticket.view) showError(error.message);
  }
}

function render(data, first) {
  const results = $('#results');
  $('#empty').hidden = true;
  results.hidden = false;
  results.classList.remove('reveal');
  if (first) { void results.offsetWidth; results.classList.add('reveal'); }
  $('#search').disabled = false;
  setStatus(`${plural(data.total_all, 'review')} analyzed${data.skipped ? `, ${plural(data.skipped, 'empty row')} skipped` : ''}`);

  // The background light follows the mood of the reviews
  const share = Object.fromEntries(data.summary.map((s) => [s.label, s.percent]));
  const mood = share.positive >= share.negative + 10 ? 'var(--pos)'
    : share.negative >= share.positive + 10 ? 'var(--neg)' : 'var(--accent)';
  document.documentElement.style.setProperty('--mood', mood);

  $('#filter').hidden = !data.query;
  $('#filter-text').textContent = `${num(data.total)} of ${num(data.total_all)} reviews mention “${data.query}”. Everything below shows only those.`;
  $('#verdict-title').textContent = data.verdict.title;
  $('#verdict-text').textContent = data.verdict.text;
  renderSpectrum($('#spectrum'), data.summary);
  renderKpis($('#kpis'), data.summary);

  $('#matches').hidden = !data.matches?.total;
  $('#match-list').innerHTML = data.matches ? data.matches.items.map(reviewCard).join('') : '';

  renderPhrases($('#praise'), data.praise, 'positive', openPhrase);
  renderPhrases($('#complaints'), data.complaints, 'negative', openPhrase);
  drawTrend(true);
  drawProducts();

  $('#dl-csv').href = `/api/export.csv?${params(view())}`;
  $('#dl-report').href = `/api/report.html?${params(view())}`;
}

function openPhrase(phrase, label, product = '') {
  const kind = label === 'positive' ? 'praise' : 'complaint';
  drawer.open({
    title: `“${phrase}”`,
    describe: (n) => `${plural(n, `different ${kind} review`)}${product ? ` for ${product}` : ''}`,
    filter: { ...view(), phrase, label, product },
  });
}

let trendWidth = 0;

function drawTrend(animate) {
  const trend = state.data?.trend;
  $('#trend-panel').hidden = !trend;
  if (!trend) return;
  const callout = $('#anomaly');
  callout.hidden = !trend.anomaly;
  if (trend.anomaly) {
    callout.textContent = trend.anomaly.headline;
    callout.dataset.tip = `${trend.anomaly.detail}.\nClick to see that month's complaints.`;
    callout.onclick = () => openMonth(trend.anomaly.month);
  }
  if (!trend.months.length) {
    $('#trend').innerHTML = '';
    $('#trend-note').textContent = 'No readable dates in these reviews.';
    return;
  }
  trendWidth = $('#trend').clientWidth;
  renderTrend($('#trend'), trend.months, trend.anomaly?.month, animate);
  $('#trend-note').textContent = [
    trend.anomaly ? `${trend.anomaly.detail}.` : '',
    trend.months.some((m) => m.reviews && m.thin) ? 'Hollow points have too few reviews to join the line.' : '',
    trend.undated ? `${plural(trend.undated, 'review')} without a readable date left out.` : '',
    'Click a month to see its complaints.',
  ].filter(Boolean).join(' ');
}

async function openMonth(month) {
  const label = state.data.trend.months.find((m) => m.month === month)?.label ?? month;
  try {
    const info = await api(`/api/month?${params({ ...view(), month })}`);
    drawer.open({
      title: `Complaints in ${label}`,
      describe: (n) => `${plural(n, 'different negative review')}, from ${plural(info.reviews, 'review')} that month`,
      filter: { ...view(), month, label: 'negative' },
      chips: info.complaints.map((c) => `<button class="chip negative" data-phrase="${esc(c.phrase)}">${esc(c.phrase)}<b>${num(c.count)}</b></button>`).join(''),
    });
    $$('#drawer-chips .chip').forEach((chip) => {
      chip.onclick = () => drawer.open({
        title: `“${chip.dataset.phrase}” in ${label}`,
        describe: (n) => plural(n, 'different complaint review'),
        filter: { ...view(), month, label: 'negative', phrase: chip.dataset.phrase },
      });
    });
  } catch (error) {
    showError(error.message);
  }
}

// ---------- Products ----------

function drawProducts() {
  const products = state.data?.products;
  $('#product-panel').hidden = !products;
  if (!products) return;
  const names = products.items.map((p) => p.name);
  // Keep the chosen pair while it exists, otherwise fill with the busiest products
  state.picked = state.picked.filter((name) => names.includes(name));
  for (const name of names) {
    if (state.picked.length < 2 && !state.picked.includes(name)) state.picked.push(name);
  }
  $('#worst').innerHTML = products.worst
    ? `Needs attention: <b>${esc(products.worst.name)}</b>, ${products.worst.percent}% negative`
    : plural(products.count, 'product');
  renderProducts($('#products'), products.items, state.picked, pickProduct);
  $('#compare').hidden = names.length < 2;
  if (names.length < 2) return;
  const options = names.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join('');
  $('#cmp-a').innerHTML = options;
  $('#cmp-b').innerHTML = options;
  showPicked();
}

function pickProduct(name) {
  if (state.picked.includes(name)) return;
  state.picked = [state.picked[1] ?? state.picked[0], name]; // keeps the last two clicked
  showPicked();
}

async function showPicked() {
  $$('.prod').forEach((row) => {
    const on = state.picked.includes(row.dataset.name);
    row.classList.toggle('picked', on);
    row.setAttribute('aria-pressed', on);
  });
  [$('#cmp-a').value, $('#cmp-b').value] = state.picked;
  const [a, b] = state.picked;
  const mine = ++ticket.compare;
  try {
    const sides = await api(`/api/compare?${params({ ...view(), a, b })}`);
    if (mine === ticket.compare) renderCompare($('#compare-grid'), $('#compare-verdict'), sides, openPhrase);
  } catch (error) {
    showError(error.message);
  }
}

// ---------- Live single test ----------

function drawGauge() {
  const r = state.live;
  let shares = { positive: r?.p_positive ?? 0, neutral: r?.p_neutral ?? 0, negative: r?.p_negative ?? 0 };
  if (state.polar) {
    const pair = shares.positive + shares.negative || 1;
    shares = { positive: shares.positive / pair, negative: shares.negative / pair };
  }
  $$('.g-row').forEach((row) => {
    const label = row.classList[1];
    row.hidden = !(label in shares);
    $('i', row).style.transform = `scaleX(${shares[label] ?? 0})`;
    countTo($('b', row), Math.round((shares[label] ?? 0) * 100), '%');
  });
  if (!r) {
    $('#live-verdict').textContent = 'Type a sentence to see how the model reads it.';
    return;
  }
  const [label] = Object.entries(shares).sort((a, b) => b[1] - a[1])[0];
  $('#live-verdict').innerHTML = `Reads as <b class="${label}">${NAMES[label].toLowerCase()}</b>`;
}

async function testReview() {
  const text = $('#live').value.trim();
  const mine = ++ticket.live;
  if (text.length < 2) {
    state.live = null;
    return drawGauge();
  }
  $('#live-verdict').textContent = 'Reading…';
  try {
    const result = await post('/api/predict', { text });
    if (mine !== ticket.live) return;
    state.live = result;
    drawGauge();
  } catch (error) {
    if (mine === ticket.live) $('#live-verdict').textContent = error.message;
  }
}

// ---------- Events ----------

function debounce(action, wait) {
  let timer;
  return () => { clearTimeout(timer); timer = setTimeout(action, wait); };
}

function search(text) {
  $('#search').value = text;
  state.query = text.trim();
  drawer.close();
  refresh();
}

function bindEvents() {
  const drop = $('#drop');
  const input = $('#file');
  input.onchange = () => { upload(input.files[0]); input.value = ''; };
  drop.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); }
  });
  for (const type of ['dragenter', 'dragover']) drop.addEventListener(type, () => drop.classList.add('over'));
  for (const type of ['dragleave', 'drop']) drop.addEventListener(type, () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => upload(e.dataTransfer.files[0]));
  // A file dropped beside the box must not replace the page
  for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());

  $('#analyze').onclick = analyze;
  $('#load-cancel').onclick = (e) => {
    Object.assign(e.target, { disabled: true, textContent: 'Cancelling…' });
    post('/api/cancel').catch((error) => showError(error.message));
  };
  $$('#col-text, #col-date, #col-product, #limit').forEach((select) => {
    select.onchange = () => { if (state.data) setStatus('Settings changed. Analyze again to update.'); };
  });
  $('#polar').onchange = (e) => {
    state.polar = e.target.checked;
    drawer.close();
    drawGauge();
    if (state.data) refresh();
  };
  $('#search').oninput = debounce(() => search($('#search').value), 250);
  $('#filter-clear').onclick = () => search('');
  $('#all-matches').onclick = () => drawer.open({
    title: `“${state.query}”`,
    describe: (n) => plural(n, 'different review'),
    filter: view(),
  });
  $('#cmp-a').onchange = $('#cmp-b').onchange = () => {
    state.picked = [$('#cmp-a').value, $('#cmp-b').value];
    showPicked();
  };
  $('#trend').onclick = (e) => { if (e.target.dataset.month) openMonth(e.target.dataset.month); };
  $('#trend').onkeydown = (e) => { if (e.key === 'Enter' && e.target.dataset.month) openMonth(e.target.dataset.month); };
  $('#live').oninput = debounce(testReview, 450);
  document.addEventListener('keydown', (e) => {
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (e.key === '/' && !typing && !$('#search').disabled) { e.preventDefault(); $('#search').focus(); }
  });
  new ResizeObserver(() => {
    const width = $('#trend').clientWidth;
    if (width && Math.abs(width - trendWidth) > 4) drawTrend(false);
  }).observe($('#trend'));
}

async function init() {
  initTheme($('#theme'));
  initTooltip($('#tooltip'));
  initSpotlight();
  $('#polar').checked = false;
  bindEvents();
  new ResizeObserver(([entry]) => entry.target.style.setProperty('--rail-height', `${entry.target.offsetHeight}px`))
    .observe($('.rail'));
  drawGauge();
  watchModel();
  // A page reload keeps the file and results the server already has
  try {
    const status = await api('/api/status');
    if (status.dataset) setDataset(status.dataset);
    if (status.busy) await followProgress();
    else if (status.analysis) await refresh(true);
  } catch (error) {
    showError(error.message);
  }
}

init();
