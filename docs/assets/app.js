import { detectLanguage, sortDatesDesc } from './site-utils.js';

const I18N = {
  'pt-PT': {
    subtitle: 'Últimos preços de vinho de retalhistas em Portugal',
    dateLabel: 'Data',
    statsTitle: 'Estatísticas por categoria',
    winesTitle: 'Vinhos monitorizados',
    products: 'Produtos',
    priced: 'Com preço',
    min: 'Mínimo',
    max: 'Máximo',
    category: 'Categoria',
    avg: 'Médio',
    retailer: 'Retalhista',
    brand: 'Marca',
    product: 'Produto',
    price: 'Preço',
    noPrice: 'Sem preço',
    denied: 'Acesso recusado. Este conteúdo é apenas para maiores de idade legal.',
    reports: 'Relatórios'
  },
  'en-GB': {
    subtitle: 'Latest wine prices from Portuguese retailers',
    dateLabel: 'Date',
    statsTitle: 'Category statistics',
    winesTitle: 'Tracked wines',
    products: 'Products',
    priced: 'Priced',
    min: 'Min',
    max: 'Max',
    category: 'Category',
    avg: 'Avg',
    retailer: 'Retailer',
    brand: 'Brand',
    product: 'Product',
    price: 'Price',
    noPrice: 'No price',
    denied: 'Access denied. This content is for legal-age visitors only.',
    reports: 'Reports'
  }
};

function fmtPrice(value) {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' }).format(value);
}

async function fetchJSON(path) {
  const response = await fetch(path, { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function renderCards(summary, i18n) {
  const items = [
    [i18n.products, summary.total_products],
    [i18n.priced, summary.priced_products],
    [i18n.min, fmtPrice(summary.min_price_eur)],
    [i18n.max, fmtPrice(summary.max_price_eur)],
  ];
  const cards = document.getElementById('summary-cards');
  cards.innerHTML = items
    .map(([label, value]) => `<article class="card"><strong>${label}:</strong> ${value}</article>`)
    .join('');
}

function renderCategoryTable(stats, i18n) {
  const table = document.getElementById('category-table');
  const head = `<thead><tr><th>${i18n.category}</th><th>${i18n.products}</th><th>${i18n.min}</th><th>${i18n.avg}</th><th>${i18n.max}</th></tr></thead>`;
  const body = `<tbody>${stats
    .map((row) => `<tr><td>${row.category ?? '—'}</td><td>${row.count_products}</td><td>${fmtPrice(row.min_price_eur)}</td><td>${fmtPrice(row.avg_price_eur)}</td><td>${fmtPrice(row.max_price_eur)}</td></tr>`)
    .join('')}</tbody>`;
  table.innerHTML = head + body;
}

function renderWineTable(rows, i18n) {
  const table = document.getElementById('wines-table');
  const head = `<thead><tr><th>${i18n.product}</th><th>${i18n.brand}</th><th>${i18n.category}</th><th>${i18n.retailer}</th><th>${i18n.price}</th></tr></thead>`;
  const body = `<tbody>${rows
    .map((row) => `<tr><td>${row.product_name ?? '—'}</td><td>${row.brand ?? '—'}</td><td>${row.category ?? '—'}</td><td>${row.retailer ?? '—'}</td><td>${row.price_eur == null ? i18n.noPrice : fmtPrice(row.price_eur)}</td></tr>`)
    .join('')}</tbody>`;
  table.innerHTML = head + body;
}

async function loadAndRender(entry, i18n) {
  const payload = await fetchJSON(`./data/${entry.data_file.replace('./', '')}`);
  renderCards(payload.summary, i18n);
  renderCategoryTable(payload.category_stats || [], i18n);
  renderWineTable(payload.rows || [], i18n);

  document.getElementById('report-pt').href = `./data/${entry.report_pt.replace('./', '')}`;
  document.getElementById('report-en').href = `./data/${entry.report_en.replace('./', '')}`;
}

async function init() {
  const browserLang = detectLanguage(navigator.languages || [navigator.language || 'en-GB']);
  const i18n = I18N[browserLang] || I18N['en-GB'];

  document.getElementById('subtitle').textContent = i18n.subtitle;
  document.getElementById('date-label').textContent = i18n.dateLabel;
  document.getElementById('stats-title').textContent = i18n.statsTitle;
  document.getElementById('wines-title').textContent = i18n.winesTitle;

  const index = await fetchJSON('./data/index.json');
  const dates = sortDatesDesc(index.dates.map((x) => x.date));
  const options = index.dates.sort((a, b) => b.date.localeCompare(a.date));
  const select = document.getElementById('date-select');
  select.innerHTML = options.map((entry) => `<option value="${entry.date}">${entry.date}</option>`).join('');

  async function renderSelected() {
    const selectedDate = select.value || dates[0];
    const entry = options.find((x) => x.date === selectedDate);
    if (!entry) return;
    await loadAndRender(entry, i18n);
  }

  select.addEventListener('change', () => {
    renderSelected().catch((error) => {
      console.error(error);
    });
  });

  await renderSelected();
}

function setupAgeGate() {
  const gate = document.getElementById('age-gate');
  const app = document.getElementById('app');
  const yes = document.getElementById('age-yes');
  const no = document.getElementById('age-no');

  yes.addEventListener('click', () => {
    gate.classList.add('hidden');
    app.classList.remove('hidden');
    init().catch((err) => {
      console.error(err);
    });
  });

  no.addEventListener('click', () => {
    document.body.innerHTML = '<main style="min-height:100vh;display:grid;place-items:center;font-family:Arial,sans-serif;padding:2rem;text-align:center">Access denied. This website is restricted to visitors of legal drinking age.</main>';
    try {
      window.close();
    } catch (error) {
      console.error(error);
    }
  });
}

setupAgeGate();
