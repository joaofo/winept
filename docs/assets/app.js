import { detectLanguage, sortDatesDesc } from './site-utils.js';

const I18N = {
  'pt-PT': {
    subtitle: 'Últimos preços de vinho de retalhistas em Portugal',
    dateLabel: 'Data',
    statsTitle: 'Estatísticas por categoria',
    winesTitle: 'Vinhos monitorizados',
    searchLabel: 'Pesquisar produto',
    searchPlaceholder: 'Escreva para procurar por nome, marca, região ou retalhista',
    showing: 'A mostrar {shown} de {total} produtos',
    products: 'Produtos',
    priced: 'Com preço',
    min: 'Mínimo',
    max: 'Máximo',
    category: 'Categoria',
    avg: 'Médio',
    retailer: 'Retalhista',
    brand: 'Marca',
    product: 'Produto',
    region: 'Região / Terroir',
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
    searchLabel: 'Search product',
    searchPlaceholder: 'Type to search by name, brand, region, or retailer',
    showing: 'Showing {shown} of {total} products',
    products: 'Products',
    priced: 'Priced',
    min: 'Min',
    max: 'Max',
    category: 'Category',
    avg: 'Avg',
    retailer: 'Retailer',
    brand: 'Brand',
    product: 'Product',
    region: 'Region / Terroir',
    price: 'Price',
    noPrice: 'No price',
    denied: 'Access denied. This content is for legal-age visitors only.',
    reports: 'Reports'
  }
};

const REGION_PATTERNS = [
  [/pen[ií]nsula de set[úu]bal/i, 'Península de Setúbal'],
  [/vinho verde/i, 'Vinho Verde'],
  [/douro/i, 'Douro'],
  [/d[aã]o/i, 'Dão'],
  [/alentejo/i, 'Alentejo'],
  [/tejo/i, 'Tejo'],
  [/bairrada/i, 'Bairrada'],
  [/lisboa/i, 'Lisboa'],
  [/set[úu]bal/i, 'Setúbal'],
  [/tr[aá]s[- ]os[- ]montes/i, 'Trás-os-Montes'],
  [/beira interior/i, 'Beira Interior'],
  [/algarve/i, 'Algarve'],
  [/madeira/i, 'Madeira'],
  [/porto/i, 'Porto'],
  [/rioja/i, 'Rioja'],
  [/bordeaux/i, 'Bordeaux'],
  [/(?:burgundy|borgonha)/i, 'Burgundy'],
  [/champagne/i, 'Champagne'],
];

const CATEGORY_COLUMNS = [
  { key: 'category', i18nKey: 'category', type: 'text', defaultDir: 'asc' },
  { key: 'count_products', i18nKey: 'products', type: 'number', defaultDir: 'desc' },
  { key: 'min_price_eur', i18nKey: 'min', type: 'number', defaultDir: 'desc' },
  { key: 'avg_price_eur', i18nKey: 'avg', type: 'number', defaultDir: 'desc' },
  { key: 'max_price_eur', i18nKey: 'max', type: 'number', defaultDir: 'desc' },
];

const WINE_COLUMNS = [
  { key: 'product_name', i18nKey: 'product', type: 'text', defaultDir: 'asc' },
  { key: 'brand', i18nKey: 'brand', type: 'text', defaultDir: 'asc' },
  { key: 'regiao', i18nKey: 'region', type: 'text', defaultDir: 'asc' },
  { key: 'category', i18nKey: 'category', type: 'text', defaultDir: 'asc' },
  { key: 'retailer', i18nKey: 'retailer', type: 'text', defaultDir: 'asc' },
  { key: 'price_eur', i18nKey: 'price', type: 'number', defaultDir: 'desc' },
];

const STATE = {
  rows: [],
  categoryStats: [],
  searchTerm: '',
  wineSort: { key: 'price_eur', dir: 'desc' },
  categorySort: { key: 'count_products', dir: 'desc' },
};

let interactionsBound = false;

function fmtPrice(value) {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' }).format(value);
}

function escapeHTML(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function normalizeText(value) {
  if (value === null || value === undefined) return null;
  const cleaned = String(value).replace(/\s+/g, ' ').trim();
  return cleaned || null;
}

function inferRegion(row) {
  const explicit = normalizeText(row.regiao || row.region || row.terroir);
  if (explicit) return explicit;

  const source = [row.product_name, row.category].map((part) => normalizeText(part) || '').join(' ');
  for (const [pattern, label] of REGION_PATTERNS) {
    if (pattern.test(source)) return label;
  }
  return null;
}

function enrichRows(rows = []) {
  return rows.map((row) => ({
    ...row,
    regiao: inferRegion(row),
  }));
}

function getColumn(columns, key) {
  return columns.find((column) => column.key === key);
}

function toggleSort(currentSort, key, columns) {
  if (currentSort.key === key) {
    return { key, dir: currentSort.dir === 'asc' ? 'desc' : 'asc' };
  }

  const column = getColumn(columns, key);
  return { key, dir: column?.defaultDir || (column?.type === 'number' ? 'desc' : 'asc') };
}

function compareValues(a, b, type, dir) {
  let comparison = 0;

  if (type === 'number') {
    const aNum = Number.isFinite(Number(a)) ? Number(a) : null;
    const bNum = Number.isFinite(Number(b)) ? Number(b) : null;

    if (aNum === null && bNum === null) comparison = 0;
    else if (aNum === null) comparison = 1;
    else if (bNum === null) comparison = -1;
    else comparison = aNum - bNum;
  } else {
    const aText = String(a ?? '').toLocaleLowerCase();
    const bText = String(b ?? '').toLocaleLowerCase();
    comparison = aText.localeCompare(bText, undefined, { sensitivity: 'base' });
  }

  return dir === 'desc' ? -comparison : comparison;
}

function sortRows(rows, sort, columns) {
  const column = getColumn(columns, sort.key) || { type: 'text' };

  return [...rows].sort((left, right) => {
    const primary = compareValues(left?.[sort.key], right?.[sort.key], column.type, sort.dir);
    if (primary !== 0) return primary;

    const leftName = String(left?.product_name ?? '');
    const rightName = String(right?.product_name ?? '');
    return leftName.localeCompare(rightName, undefined, { sensitivity: 'base' });
  });
}

function buildSortableHead(columns, i18n, sort, tableName) {
  const cells = columns
    .map((column) => {
      const isActive = sort.key === column.key;
      const ariaSort = isActive ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none';
      const indicator = isActive ? (sort.dir === 'asc' ? '▲' : '▼') : '↕';
      const label = i18n[column.i18nKey] || column.key;

      return `<th><button type="button" class="sort-btn" data-sort-table="${tableName}" data-sort-key="${column.key}" aria-sort="${ariaSort}"><span>${escapeHTML(label)}</span><span class="sort-indicator">${indicator}</span></button></th>`;
    })
    .join('');

  return `<thead><tr>${cells}</tr></thead>`;
}

function filterWineRows(rows, term) {
  const needle = normalizeText(term)?.toLocaleLowerCase();
  if (!needle) return rows;

  return rows.filter((row) => {
    const haystack = [row.product_name, row.brand, row.regiao, row.category, row.retailer]
      .map((item) => normalizeText(item) || '')
      .join(' ')
      .toLocaleLowerCase();

    return haystack.includes(needle);
  });
}

function updateResultsCount(i18n, shown, total) {
  const target = document.getElementById('results-count');
  target.textContent = i18n.showing.replace('{shown}', String(shown)).replace('{total}', String(total));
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
    .map(([label, value]) => `<article class="card"><strong>${escapeHTML(label)}:</strong> ${escapeHTML(value)}</article>`)
    .join('');
}

function renderCategoryTable(i18n) {
  const table = document.getElementById('category-table');
  const sorted = sortRows(STATE.categoryStats, STATE.categorySort, CATEGORY_COLUMNS);

  const head = buildSortableHead(CATEGORY_COLUMNS, i18n, STATE.categorySort, 'category');
  const body = `<tbody>${sorted
    .map(
      (row) => `<tr><td>${escapeHTML(row.category ?? '—')}</td><td>${row.count_products ?? 0}</td><td>${fmtPrice(row.min_price_eur)}</td><td>${fmtPrice(row.avg_price_eur)}</td><td>${fmtPrice(row.max_price_eur)}</td></tr>`,
    )
    .join('')}</tbody>`;

  table.innerHTML = head + body;
}

function renderWineTable(i18n) {
  const table = document.getElementById('wines-table');
  const filtered = filterWineRows(STATE.rows, STATE.searchTerm);
  const sorted = sortRows(filtered, STATE.wineSort, WINE_COLUMNS);

  updateResultsCount(i18n, sorted.length, STATE.rows.length);

  const head = buildSortableHead(WINE_COLUMNS, i18n, STATE.wineSort, 'wines');
  const body = `<tbody>${sorted
    .map(
      (row) => `<tr><td>${escapeHTML(row.product_name ?? '—')}</td><td>${escapeHTML(row.brand ?? '—')}</td><td>${escapeHTML(row.regiao ?? '—')}</td><td>${escapeHTML(row.category ?? '—')}</td><td>${escapeHTML(row.retailer ?? '—')}</td><td>${row.price_eur == null ? escapeHTML(i18n.noPrice) : fmtPrice(row.price_eur)}</td></tr>`,
    )
    .join('')}</tbody>`;

  table.innerHTML = head + body;
}

function bindInteractions(i18n) {
  if (interactionsBound) return;
  interactionsBound = true;

  const searchInput = document.getElementById('product-search');
  searchInput.addEventListener('input', () => {
    STATE.searchTerm = searchInput.value || '';
    renderWineTable(i18n);
  });

  document.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-sort-table][data-sort-key]');
    if (!button) return;

    const tableName = button.dataset.sortTable;
    const key = button.dataset.sortKey;

    if (tableName === 'wines') {
      STATE.wineSort = toggleSort(STATE.wineSort, key, WINE_COLUMNS);
      renderWineTable(i18n);
      return;
    }

    if (tableName === 'category') {
      STATE.categorySort = toggleSort(STATE.categorySort, key, CATEGORY_COLUMNS);
      renderCategoryTable(i18n);
    }
  });
}

async function fetchJSON(path) {
  const response = await fetch(path, { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function loadAndRender(entry, i18n) {
  const payload = await fetchJSON(`./data/${entry.data_file.replace('./', '')}`);
  STATE.categoryStats = payload.category_stats || [];
  STATE.rows = enrichRows(payload.rows || []);

  renderCards(payload.summary, i18n);
  renderCategoryTable(i18n);
  renderWineTable(i18n);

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
  document.getElementById('search-label').textContent = i18n.searchLabel;
  document.getElementById('product-search').placeholder = i18n.searchPlaceholder;

  bindInteractions(i18n);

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
