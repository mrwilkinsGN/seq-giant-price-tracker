/* SEQ Giant & Liv Price Intelligence — Frontend Application */
(function () {
  'use strict';

  const INLINE_SIZE_ALIASES = {
    'xxs': 'XXS', '2xs': 'XXS',
    'xs': 'XS', 'x-small': 'XS', 'xsmall': 'XS',
    's': 'S', 'small': 'S',
    's/m': 'S/M',
    'm': 'M', 'med': 'M', 'medium': 'M',
    'ml': 'M/L', 'm/l': 'M/L', 'm-l': 'M/L',
    'l': 'L', 'lrg': 'L', 'large': 'L',
    'l/xl': 'L/XL',
    'xl': 'XL', 'x-large': 'XL', 'xlarge': 'XL',
    'xxl': 'XXL', '2xl': 'XXL',
    '12"': '12"', '16"': '16"', '20"': '20"', '24"': '24"', '26"': '26"',
  };

  const CATEGORIES = ['ALL', 'Road', 'Mountain', 'E-Bikes', 'Gravel & CX', 'City & Hybrid', 'Kids', 'Framesets'];

  const state = {
    data: null,
    stores: [],
    bikes: [],
    query: '',
    selectedSize: 'ALL',
    selectedBrand: 'ALL',
    selectedCategory: 'ALL',
    selectedYear: 'ALL',
    selectedStoreId: 'ALL',
    inStockOnly: true,
    undercutOnly: false,
    discountedOnly: false,
    sortBy: 'discount_desc',
    renderLimit: 80,
    filteredRows: [],
    effectiveSize: 'ALL',
  };

  const els = {
    lastUpdatedText: document.getElementById('lastUpdatedText'),
    toggleLeaderboardBtn: document.getElementById('toggleLeaderboardBtn'),
    leaderboardSection: document.getElementById('leaderboardSection'),
    globalKpis: document.getElementById('globalKpis'),
    storeCardsGrid: document.getElementById('storeCardsGrid'),
    searchInput: document.getElementById('searchInput'),
    shortcutHint: document.getElementById('shortcutHint'),
    clearSearchBtn: document.getElementById('clearSearchBtn'),
    inStockOnlyToggle: document.getElementById('inStockOnlyToggle'),
    undercutOnlyToggle: document.getElementById('undercutOnlyToggle'),
    discountedOnlyToggle: document.getElementById('discountedOnlyToggle'),
    sizePills: document.getElementById('sizePills'),
    brandFilterGroup: document.getElementById('brandFilterGroup'),
    categoryPills: document.getElementById('categoryPills'),
    yearSelect: document.getElementById('yearSelect'),
    sortSelect: document.getElementById('sortSelect'),
    resetFiltersBtn: document.getElementById('resetFiltersBtn'),
    resultsCount: document.getElementById('resultsCount'),
    matrixThead: document.getElementById('matrixThead'),
    matrixTbody: document.getElementById('matrixTbody'),
    loadMoreBar: document.getElementById('loadMoreBar'),
    loadMoreBtn: document.getElementById('loadMoreBtn'),
    exportCsvBtn: document.getElementById('exportCsvBtn'),
    bikeModal: document.getElementById('bikeModal'),
    closeModalBtn: document.getElementById('closeModalBtn'),
    modalBikeImg: document.getElementById('modalBikeImg'),
    modalBadges: document.getElementById('modalBadges'),
    modalTitle: document.getElementById('modalTitle'),
    modalRrp: document.getElementById('modalRrp'),
    modalBody: document.getElementById('modalBody'),
  };

  function fmtPrice(num) {
    if (num == null || Number.isNaN(num)) return '—';
    return '$' + Math.round(num).toLocaleString('en-AU');
  }

  function fmtPct(pct) {
    if (!pct || pct <= 0.05) return 'RRP';
    const val = Math.round(pct * 10) / 10;
    return `-${val % 1 === 0 ? val.toFixed(0) : val.toFixed(1)}%`;
  }

  function discountClass(pct) {
    if (!pct || pct <= 0.05) return 'disc-zero';
    if (pct >= 30) return 'disc-hot';
    if (pct >= 15) return 'disc-med';
    return 'disc-mild';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  /**
   * Parse search query: supports both model terms AND an optional trailing frame size
   * e.g. "TCR Advanced Pro 1 ML" or "Defy M/L" or "Reign Advanced XL"
   */
  function parseQueryAndInlineSize(rawQuery) {
    const trimmed = rawQuery.trim().replace(/\s+/g, ' ');
    if (!trimmed) {
      return { textTokens: [], inlineSize: null };
    }
    const parts = trimmed.split(' ');
    if (state.selectedSize === 'ALL' && parts.length >= 2) {
      const lastLow = parts[parts.length - 1].toLowerCase();
      const candidateSize = INLINE_SIZE_ALIASES[lastLow];
      if (candidateSize) {
        const prefixTokens = parts.slice(0, -1).map((t) => t.toLowerCase());
        const fullTokens = parts.map((t) => t.toLowerCase());

        // Check whether fullTokens already match any model title directly (e.g. while typing "Propel Advanced S")
        const matchesFullText = state.bikes.some((b) =>
          fullTokens.every((tok) => b._searchBlob.includes(tok))
        );
        const matchesPrefixWithSize = state.bikes.some(
          (b) =>
            prefixTokens.every((tok) => b._searchBlob.includes(tok)) &&
            b.sizes.includes(candidateSize)
        );

        const unambiguousSizes = new Set(['XXS', 'XS', 'M/L', 'XL', 'XXL', 'S/M', 'L/XL']);
        if (matchesPrefixWithSize && (unambiguousSizes.has(candidateSize) || !matchesFullText)) {
          return { textTokens: prefixTokens, inlineSize: candidateSize };
        }
      }
    }
    return {
      textTokens: parts.map((t) => t.toLowerCase()),
      inlineSize: null,
    };
  }

  /**
   * Compute dynamic view metrics for a bike given the active size filter & stock filter.
   */
  function evaluateBikeForView(bike, effectiveSize) {
    const storeCells = {};
    let lowestInStockPrice = Infinity;
    let lowestAnyPrice = Infinity;
    let maxInStockDiscount = 0;
    let maxAnyDiscount = 0;
    let inStockCount = 0;
    let listedCount = 0;

    for (const s of state.stores) {
      const sid = s.id;
      const st = bike.stores[sid];
      if (!st) continue;

      if (effectiveSize !== 'ALL') {
        const szObj = st.sizes ? st.sizes[effectiveSize] : null;
        if (!szObj) continue;
        listedCount++;
        if (szObj.inStock) {
          inStockCount++;
          if (szObj.price < lowestInStockPrice) lowestInStockPrice = szObj.price;
          if (szObj.discountPct > maxInStockDiscount) maxInStockDiscount = szObj.discountPct;
        }
        if (szObj.price < lowestAnyPrice) lowestAnyPrice = szObj.price;
        if (szObj.discountPct > maxAnyDiscount) maxAnyDiscount = szObj.discountPct;

        storeCells[sid] = {
          price: szObj.price,
          discountPct: szObj.discountPct,
          savings: Math.max(0, bike.rrp - szObj.price),
          inStock: szObj.inStock,
          priceVaries: false,
          url: szObj.url || st.url,
          note: st.note,
          stockSource: szObj.stockSource,
          inStockSizes: szObj.inStock ? [effectiveSize] : [],
          outOfStockSizes: szObj.inStock ? [] : [effectiveSize],
          colors: szObj.inStock ? szObj.inStockColors : szObj.colors,
        };
      } else {
        listedCount++;
        if (st.hasInStock) {
          inStockCount++;
          if (st.price < lowestInStockPrice) lowestInStockPrice = st.price;
          if (st.discountPct > maxInStockDiscount) maxInStockDiscount = st.discountPct;
        }
        if (st.price < lowestAnyPrice) lowestAnyPrice = st.price;
        if (st.discountPct > maxAnyDiscount) maxAnyDiscount = st.discountPct;

        storeCells[sid] = {
          price: st.price,
          discountPct: st.discountPct,
          savings: st.savings,
          inStock: st.hasInStock,
          priceVaries: st.priceVariesBySize,
          url: st.url,
          note: st.note,
          stockSource: '',
          inStockSizes: st.inStockSizes || [],
          outOfStockSizes: st.outOfStockSizes || [],
          colors: [],
        };
      }
    }

    const noosaCell = storeCells.noosa;
    const noosaRefPrice = noosaCell ? noosaCell.price : bike.rrp;
    let compBestInStockPrice = Infinity;
    for (const [sid, cell] of Object.entries(storeCells)) {
      if (sid !== 'noosa' && cell.inStock && cell.price < compBestInStockPrice) {
        compBestInStockPrice = cell.price;
      }
    }

    const undercutsNoosa =
      compBestInStockPrice < Infinity && compBestInStockPrice < noosaRefPrice - 1.0;

    const effectiveLowest =
      lowestInStockPrice < Infinity ? lowestInStockPrice : lowestAnyPrice;
    const effectiveMaxDisc =
      inStockCount > 0 ? maxInStockDiscount : maxAnyDiscount;
    const effectiveSavings =
      effectiveLowest < Infinity ? Math.max(0, bike.rrp - effectiveLowest) : 0;

    return {
      bike,
      storeCells,
      inStockCount,
      listedCount,
      lowestInStockPrice,
      effectiveLowest,
      effectiveMaxDisc,
      effectiveSavings,
      undercutsNoosa,
    };
  }

  function applyFiltersAndRender(resetLimit = true) {
    if (!state.data) return;
    if (resetLimit) state.renderLimit = 80;

    const { textTokens, inlineSize } = parseQueryAndInlineSize(state.query);
    const effectiveSize = state.selectedSize !== 'ALL' ? state.selectedSize : (inlineSize || 'ALL');
    state.effectiveSize = effectiveSize;

    const rows = [];

    for (const bike of state.bikes) {
      // Brand
      if (state.selectedBrand !== 'ALL' && bike.brand !== state.selectedBrand) continue;
      // Category
      if (state.selectedCategory !== 'ALL' && bike.category !== state.selectedCategory) continue;
      // Year
      if (state.selectedYear !== 'ALL') {
        if (state.selectedYear === 'OLDER') {
          if (!bike.year || bike.year > 2023) continue;
        } else if (String(bike.year || '') !== state.selectedYear) {
          continue;
        }
      }
      // Text search tokens
      if (textTokens.length > 0) {
        let matchAll = true;
        for (const tok of textTokens) {
          if (!bike._searchBlob.includes(tok)) {
            matchAll = false;
            break;
          }
        }
        if (!matchAll) continue;
      }

      // Size presence check
      if (effectiveSize !== 'ALL' && !bike.sizes.includes(effectiveSize)) continue;

      const row = evaluateBikeForView(bike, effectiveSize);
      if (row.listedCount === 0) continue;

      // Selected store filter (from clicking a store overview card)
      if (state.selectedStoreId !== 'ALL') {
        const sc = row.storeCells[state.selectedStoreId];
        if (!sc) continue;
        if (state.inStockOnly && !sc.inStock) continue;
      }

      // In-Stock Only toggle
      if (state.inStockOnly && row.inStockCount === 0) continue;

      // Undercutting Noosa toggle
      if (state.undercutOnly && !row.undercutsNoosa) continue;

      // Discounted Only toggle
      if (state.discountedOnly && row.effectiveMaxDisc <= 0.05) continue;

      rows.push(row);
    }

    // Sort rows
    rows.sort((a, b) => {
      switch (state.sortBy) {
        case 'discount_desc':
          if (Math.abs(b.effectiveMaxDisc - a.effectiveMaxDisc) > 0.05) {
            return b.effectiveMaxDisc - a.effectiveMaxDisc;
          }
          return b.inStockCount - a.inStockCount || b.bike.rrp - a.bike.rrp;
        case 'savings_desc':
          return b.effectiveSavings - a.effectiveSavings || b.effectiveMaxDisc - a.effectiveMaxDisc;
        case 'stores_desc':
          return b.inStockCount - a.inStockCount || b.effectiveMaxDisc - a.effectiveMaxDisc;
        case 'year_desc':
          return (b.bike.year || 0) - (a.bike.year || 0) || b.effectiveMaxDisc - a.effectiveMaxDisc;
        case 'price_asc':
          return a.effectiveLowest - b.effectiveLowest;
        case 'price_desc':
          return b.bike.rrp - a.bike.rrp;
        case 'name_asc':
          return a.bike.fullName.localeCompare(b.bike.fullName);
        default:
          return 0;
      }
    });

    state.filteredRows = rows;
    updateActiveFilterControls();
    renderResultsToolbar(inlineSize);
    renderMatrixRows();
  }

  function updateActiveFilterControls() {
    // Size buttons
    for (const btn of els.sizePills.querySelectorAll('.size-btn')) {
      btn.classList.toggle('active', btn.dataset.size === state.selectedSize);
    }
    // Brand buttons
    for (const btn of els.brandFilterGroup.querySelectorAll('.seg-btn')) {
      btn.classList.toggle('active', btn.dataset.brand === state.selectedBrand);
    }
    // Category buttons
    for (const btn of els.categoryPills.querySelectorAll('.cat-btn')) {
      btn.classList.toggle('active', btn.dataset.cat === state.selectedCategory);
    }
    // Store stat cards
    for (const card of els.storeCardsGrid.querySelectorAll('.store-stat-card')) {
      card.classList.toggle('active-store', card.dataset.store === state.selectedStoreId);
    }

    const hasCustomFilters =
      state.query.trim() !== '' ||
      state.selectedSize !== 'ALL' ||
      state.selectedBrand !== 'ALL' ||
      state.selectedCategory !== 'ALL' ||
      state.selectedYear !== 'ALL' ||
      state.selectedStoreId !== 'ALL' ||
      !state.inStockOnly ||
      state.undercutOnly ||
      state.discountedOnly;

    els.resetFiltersBtn.classList.toggle('hidden', !hasCustomFilters);
    els.clearSearchBtn.classList.toggle('hidden', state.query.length === 0);
    els.shortcutHint.classList.toggle('hidden', state.query.length > 0);
  }

  function renderResultsToolbar(inlineSize) {
    const total = state.filteredRows.length;
    const parts = [`Showing <strong>${total}</strong> Giant &amp; Liv bike model${total === 1 ? '' : 's'}`];
    if (state.effectiveSize !== 'ALL') {
      parts.push(
        `in size <strong>${escapeHtml(state.effectiveSize)}</strong>` +
          (inlineSize ? ' <em>(detected from search)</em>' : '')
      );
    }
    if (state.selectedStoreId !== 'ALL') {
      const stObj = state.stores.find((s) => s.id === state.selectedStoreId);
      if (stObj) parts.push(`at <strong>${escapeHtml(stObj.name)}</strong>`);
    }
    if (state.undercutOnly) {
      parts.push(`where a competitor is <strong>cheaper than Giant Noosa</strong>`);
    }
    els.resultsCount.innerHTML = parts.join(' ');
  }

  function renderTableHeader() {
    const ths = [
      `<th class="col-bike">Bike Model &amp; Official AU RRP</th>`,
    ];
    for (const s of state.stores) {
      const homeCls = s.isHome ? ' is-home' : '';
      const star = s.isHome ? ' ★' : '';
      ths.push(
        `<th class="col-store${homeCls}">` +
          `${escapeHtml(s.shortName)}${star}` +
          `<span class="th-store-sub">${escapeHtml(s.suburb)}</span>` +
        `</th>`
      );
    }
    els.matrixThead.innerHTML = `<tr>${ths.join('')}</tr>`;
  }

  function renderMatrixRows() {
    const rows = state.filteredRows;
    if (rows.length === 0) {
      const colSpan = state.stores.length + 1;
      els.matrixTbody.innerHTML =
        `<tr><td colspan="${colSpan}" class="empty-state">` +
        `<strong>No matching Giant or Liv bikes found.</strong><br/>` +
        `Try clearing the size filter, unchecking "In-Stock Only", or searching a broader model name.` +
        `</td></tr>`;
      els.loadMoreBar.classList.add('hidden');
      return;
    }

    const visible = rows.slice(0, state.renderLimit);
    const htmlRows = [];

    for (const row of visible) {
      const b = row.bike;
      const brandCls = b.brand === 'Liv' ? 'brand-liv' : 'brand-giant';
      const thumbHtml = b.image
        ? `<img class="bike-thumb" src="${escapeHtml(b.image)}" alt="${escapeHtml(b.fullName)}" loading="lazy" />`
        : `<div class="bike-thumb-placeholder">${escapeHtml(b.brand)}</div>`;

      const yearHtml = b.year ? `<span class="year-tag">${b.year}</span>` : '';

      let tds =
        `<td class="cell-bike" data-bike-id="${escapeHtml(b.id)}" title="Click to view full size-by-size matrix across all 8 stores">` +
          `<div class="bike-cell-inner">` +
            thumbHtml +
            `<div>` +
              `<div class="bike-meta-top">` +
                `<span class="brand-tag ${brandCls}">${escapeHtml(b.brand)}</span>` +
                yearHtml +
                `<span class="cat-tag">${escapeHtml(b.category)}</span>` +
              `</div>` +
              `<div class="bike-title">${escapeHtml(b.model)}</div>` +
              `<div class="bike-rrp-row">` +
                `<span>RRP <span class="rrp-val">${fmtPrice(b.rrp)}</span></span>` +
                `<span class="compare-sizes-hint">All Sizes ▸</span>` +
              `</div>` +
            `</div>` +
          `</div>` +
        `</td>`;

      for (const s of state.stores) {
        const sid = s.id;
        const homeCls = s.isHome ? ' is-home' : '';
        const cell = row.storeCells[sid];

        if (!cell) {
          tds += `<td class="cell-store cell-empty${homeCls}">—</td>`;
          continue;
        }

        // If user toggled "In-Stock Only" and this specific store is out of stock, show muted OOS notice
        const isLowestInStock =
          cell.inStock &&
          row.lowestInStockPrice < Infinity &&
          Math.abs(cell.price - row.lowestInStockPrice) < 1.0 &&
          row.effectiveMaxDisc > 0.05;

        const lowestCls = isLowestInStock ? ' is-lowest-instock' : '';
        const oosCls = !cell.inStock ? ' is-oos' : '';
        const dCls = discountClass(cell.discountPct);
        const variesPrefix = cell.priceVaries ? `<span class="price-varies-prefix">from</span>` : '';

        // Build size pills inside cell
        let sizeBadgesHtml = '';
        if (state.effectiveSize !== 'ALL') {
          if (cell.inStock) {
            const isSupplier = cell.stockSource === 'giant_au_supplier';
            const supTitle = isSupplier ? 'Giant AU Warehouse / Click & Collect stock' : 'In Stock at Store';
            const colorTxt = cell.colors && cell.colors.length ? ` · ${escapeHtml(cell.colors[0])}` : '';
            sizeBadgesHtml =
              `<div class="cell-sizes-wrap">` +
                `<span class="sz-tag sz-in sz-selected" title="${supTitle}">${escapeHtml(state.effectiveSize)} ✓</span>` +
                (colorTxt ? `<span class="savings-sub">${colorTxt}</span>` : '') +
              `</div>`;
          } else {
            sizeBadgesHtml = `<div class="oos-label">${escapeHtml(state.effectiveSize)} Sold Out</div>`;
          }
        } else {
          if (cell.inStockSizes.length > 0) {
            const badges = cell.inStockSizes.map((sz) => {
              return `<span class="sz-tag sz-in" title="Size ${escapeHtml(sz)} in stock">${escapeHtml(sz)}</span>`;
            });
            sizeBadgesHtml = `<div class="cell-sizes-wrap">${badges.join('')}</div>`;
          } else {
            sizeBadgesHtml = `<div class="oos-label">Sold Out</div>`;
          }
        }

        const savingsLine =
          cell.discountPct > 0.05
            ? `<div class="savings-sub">Save ${fmtPrice(cell.savings)}</div>`
            : '';

        const lowestBadge = isLowestInStock
          ? `<div class="lowest-tag">★ Lowest In-Stock</div>`
          : '';

        const noteBadge = cell.note
          ? `<div class="store-note-badge">${escapeHtml(cell.note)}</div>`
          : '';

        tds +=
          `<td class="cell-store${homeCls}${lowestCls}">` +
            `<a class="store-offer-link${oosCls}" href="${escapeHtml(cell.url)}" target="_blank" rel="noopener" title="Open ${escapeHtml(s.name)} listing in new tab">` +
              `<div class="price-top-line">` +
                `<span class="store-price">${variesPrefix}${fmtPrice(cell.price)}</span>` +
                `<span class="disc-pill ${dCls}">${fmtPct(cell.discountPct)}</span>` +
              `</div>` +
              savingsLine +
              lowestBadge +
              noteBadge +
              sizeBadgesHtml +
            `</a>` +
          `</td>`;
      }

      htmlRows.push(`<tr>${tds}</tr>`);
    }

    els.matrixTbody.innerHTML = htmlRows.join('');

    if (rows.length > state.renderLimit) {
      els.loadMoreBar.classList.remove('hidden');
      els.loadMoreBtn.textContent = `Show More Models (${rows.length - state.renderLimit} remaining)`;
    } else {
      els.loadMoreBar.classList.add('hidden');
    }
  }

  function renderStoreLeaderboard() {
    const d = state.data;
    els.globalKpis.innerHTML =
      `<span class="kpi-chip">Tracked Models: <strong>${d.totalModels}</strong></span>` +
      `<span class="kpi-chip">Discounted in SEQ: <strong>${d.totalDiscountedModels}</strong></span>` +
      `<span class="kpi-chip">Undercutting Noosa: <strong>${d.totalUndercuttingNoosa}</strong></span>`;

    const cards = state.stores.map((s) => {
      const homeCls = s.isHome ? ' is-home' : '';
      const hotCls = s.avgDiscountPct >= 18 ? ' hot' : '';
      return (
        `<button type="button" class="store-stat-card${homeCls}" data-store="${escapeHtml(s.id)}" title="Click to filter bikes stocked at ${escapeHtml(s.name)}">` +
          `<div class="sc-top">` +
            `<span class="sc-name">${escapeHtml(s.shortName)}${s.isHome ? ' ★' : ''}</span>` +
            `<span class="disc-pill ${discountClass(s.avgDiscountPct)}">${s.avgDiscountPct > 0 ? 'Avg -' + s.avgDiscountPct + '%' : 'RRP'}</span>` +
          `</div>` +
          `<div class="sc-suburb">${escapeHtml(s.suburb)} · ${s.inStockBikes} in stock</div>` +
          `<div class="sc-metrics">` +
            `<span>On Sale: <span class="sc-metric-val${hotCls}">${s.discountedInStockBikes}</span></span>` +
            `<span>Cheapest: <span class="sc-metric-val">${s.lowestPriceWins}</span></span>` +
          `</div>` +
        `</button>`
      );
    });
    els.storeCardsGrid.innerHTML = cards.join('');
  }

  function initFilterPills() {
    // Count bikes per size (in stock at >=1 store)
    const sizeCounts = {};
    for (const b of state.bikes) {
      for (const sz of b.inStockSizes) {
        sizeCounts[sz] = (sizeCounts[sz] || 0) + 1;
      }
    }

    const orderedSizes = (state.data.sizeOrder || []).filter((sz) => sizeCounts[sz] > 0);
    let sizeHtml = `<button type="button" class="size-btn active" data-size="ALL">All Sizes</button>`;
    for (const sz of orderedSizes) {
      sizeHtml +=
        `<button type="button" class="size-btn" data-size="${escapeHtml(sz)}">` +
          `${escapeHtml(sz)}<span class="sz-count">${sizeCounts[sz]}</span>` +
        `</button>`;
    }
    els.sizePills.innerHTML = sizeHtml;

    // Categories
    let catHtml = '';
    for (const cat of CATEGORIES) {
      const label = cat === 'ALL' ? 'All Categories' : cat;
      catHtml += `<button type="button" class="cat-btn${cat === 'ALL' ? ' active' : ''}" data-cat="${escapeHtml(cat)}">${escapeHtml(label)}</button>`;
    }
    els.categoryPills.innerHTML = catHtml;

    // Model Years
    const years = Array.from(new Set(state.bikes.map((b) => b.year).filter((y) => y && y >= 2024))).sort((a, b) => b - a);
    let yrOptions = `<option value="ALL">All Years</option>`;
    for (const y of years) {
      yrOptions += `<option value="${y}">${y}</option>`;
    }
    yrOptions += `<option value="OLDER">2023 &amp; Earlier</option>`;
    els.yearSelect.innerHTML = yrOptions;
  }

  function openBikeModal(bikeId) {
    const bike = state.bikes.find((b) => b.id === bikeId);
    if (!bike) return;

    if (bike.image) {
      els.modalBikeImg.src = bike.image;
      els.modalBikeImg.alt = bike.fullName;
      els.modalBikeImg.classList.remove('hidden');
    } else {
      els.modalBikeImg.classList.add('hidden');
    }

    const brandCls = bike.brand === 'Liv' ? 'brand-liv' : 'brand-giant';
    els.modalBadges.innerHTML =
      `<span class="brand-tag ${brandCls}">${escapeHtml(bike.brand)}</span> ` +
      (bike.year ? `<span class="year-tag">${bike.year}</span> ` : '') +
      `<span class="cat-tag">${escapeHtml(bike.category)}</span>`;

    els.modalTitle.textContent = bike.fullName;
    els.modalRrp.innerHTML =
      `Official Australian RRP: <strong>${fmtPrice(bike.rrp)}</strong> · ` +
      `Lowest SEQ In-Stock: <strong>${fmtPrice(bike.lowestPrice)}</strong> (${fmtPct(bike.maxDiscountPct)})`;

    // Build Size (rows) x 8 SEQ Stores (cols) breakdown table
    let thead = `<tr><th>Frame / Wheel Size</th>`;
    for (const s of state.stores) {
      thead += `<th class="${s.isHome ? 'is-home' : ''}">${escapeHtml(s.shortName)}${s.isHome ? ' ★' : ''}</th>`;
    }
    thead += `</tr>`;

    const bodyRows = [];
    for (const sz of bike.sizes) {
      // Find lowest in-stock price for this exact size
      let szLowest = Infinity;
      for (const s of state.stores) {
        const szEntry = bike.stores[s.id]?.sizes?.[sz];
        if (szEntry && szEntry.inStock && szEntry.price < szLowest) {
          szLowest = szEntry.price;
        }
      }

      let rowHtml = `<tr><td><strong>${escapeHtml(sz)}</strong></td>`;
      for (const s of state.stores) {
        const st = bike.stores[s.id];
        const szEntry = st?.sizes?.[sz];
        const homeCls = s.isHome ? 'is-home' : '';
        if (!szEntry) {
          rowHtml += `<td class="${homeCls}" style="color:#cbd5e1">—</td>`;
          continue;
        }
        const isBest = szEntry.inStock && szLowest < Infinity && Math.abs(szEntry.price - szLowest) < 1.0 && szEntry.discountPct > 0.05;
        const bgStyle = isBest ? 'background:#ecfdf5;' : '';
        const oosStyle = !szEntry.inStock ? 'opacity:0.48;' : '';
        const colors = (szEntry.inStock ? szEntry.inStockColors : szEntry.colors) || [];
        const colorLine = colors.length ? `<div class="savings-sub">${escapeHtml(colors.join(', '))}</div>` : '';
        const stockText = szEntry.inStock
          ? (szEntry.stockSource === 'giant_au_supplier' ? 'Giant AU Stock' : 'In Stock')
          : 'Sold Out';

        rowHtml +=
          `<td class="${homeCls}" style="${bgStyle}${oosStyle}">` +
            `<a class="store-offer-link" href="${escapeHtml(szEntry.url || st.url)}" target="_blank" rel="noopener">` +
              `<div class="price-top-line">` +
                `<span class="store-price">${fmtPrice(szEntry.price)}</span>` +
                `<span class="disc-pill ${discountClass(szEntry.discountPct)}">${fmtPct(szEntry.discountPct)}</span>` +
              `</div>` +
              `<div class="savings-sub">${stockText}</div>` +
              colorLine +
            `</a>` +
          `</td>`;
      }
      rowHtml += `</tr>`;
      bodyRows.push(rowHtml);
    }

    els.modalBody.innerHTML =
      `<div class="table-scroll">` +
        `<table class="modal-size-table">` +
          `<thead>${thead}</thead>` +
          `<tbody>${bodyRows.join('')}</tbody>` +
        `</table>` +
      `</div>`;

    els.bikeModal.classList.remove('hidden');
  }

  function closeModal() {
    els.bikeModal.classList.add('hidden');
  }

  function exportCurrentViewCsv() {
    if (!state.filteredRows.length) return;
    const headers = [
      'Year', 'Brand', 'Model', 'Category', 'Active Size Filter', 'Official RRP (AUD)',
      'Lowest In-Stock Price', 'Max % Off RRP',
    ];
    for (const s of state.stores) {
      headers.push(`${s.shortName} Price`, `${s.shortName} % Off`, `${s.shortName} In-Stock Sizes`);
    }

    const csvEscape = (val) => {
      const s = String(val ?? '');
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };

    const lines = [headers.map(csvEscape).join(',')];
    for (const row of state.filteredRows) {
      const b = row.bike;
      const line = [
        b.year || '',
        b.brand,
        b.model,
        b.category,
        state.effectiveSize,
        b.rrp,
        row.lowestInStockPrice < Infinity ? row.lowestInStockPrice : '',
        row.effectiveMaxDisc,
      ];
      for (const s of state.stores) {
        const c = row.storeCells[s.id];
        if (!c) {
          line.push('', '', '');
        } else {
          line.push(
            c.price,
            c.discountPct,
            c.inStockSizes.join(' / ') || (c.inStock ? 'In Stock' : 'Sold Out')
          );
        }
      }
      lines.push(line.map(csvEscape).join(','));
    }

    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const szSlug = state.effectiveSize === 'ALL' ? 'all-sizes' : `size-${state.effectiveSize.replace(/[^a-z0-9]/gi, '')}`;
    a.download = `seq-giant-prices-${szSlug}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function bindEvents() {
    els.searchInput.addEventListener('input', (e) => {
      state.query = e.target.value;
      applyFiltersAndRender(true);
    });

    els.clearSearchBtn.addEventListener('click', () => {
      state.query = '';
      els.searchInput.value = '';
      els.searchInput.focus();
      applyFiltersAndRender(true);
    });

    // Press '/' anywhere to jump immediately into bike search
    document.addEventListener('keydown', (e) => {
      if (e.key === '/' && document.activeElement !== els.searchInput && !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName)) {
        e.preventDefault();
        els.searchInput.focus();
        els.searchInput.select();
      } else if (e.key === 'Escape') {
        if (!els.bikeModal.classList.contains('hidden')) {
          closeModal();
        } else if (document.activeElement === els.searchInput && state.query) {
          state.query = '';
          els.searchInput.value = '';
          applyFiltersAndRender(true);
        }
      }
    });

    els.inStockOnlyToggle.addEventListener('change', (e) => {
      state.inStockOnly = e.target.checked;
      applyFiltersAndRender(true);
    });

    els.undercutOnlyToggle.addEventListener('change', (e) => {
      state.undercutOnly = e.target.checked;
      applyFiltersAndRender(true);
    });

    els.discountedOnlyToggle.addEventListener('change', (e) => {
      state.discountedOnly = e.target.checked;
      applyFiltersAndRender(true);
    });

    els.sizePills.addEventListener('click', (e) => {
      const btn = e.target.closest('.size-btn');
      if (!btn) return;
      const sz = btn.dataset.size;
      state.selectedSize = state.selectedSize === sz && sz !== 'ALL' ? 'ALL' : sz;
      applyFiltersAndRender(true);
    });

    els.brandFilterGroup.addEventListener('click', (e) => {
      const btn = e.target.closest('.seg-btn');
      if (!btn) return;
      state.selectedBrand = btn.dataset.brand;
      applyFiltersAndRender(true);
    });

    els.categoryPills.addEventListener('click', (e) => {
      const btn = e.target.closest('.cat-btn');
      if (!btn) return;
      state.selectedCategory = btn.dataset.cat;
      applyFiltersAndRender(true);
    });

    els.yearSelect.addEventListener('change', (e) => {
      state.selectedYear = e.target.value;
      applyFiltersAndRender(true);
    });

    els.sortSelect.addEventListener('change', (e) => {
      state.sortBy = e.target.value;
      applyFiltersAndRender(true);
    });

    els.storeCardsGrid.addEventListener('click', (e) => {
      const card = e.target.closest('.store-stat-card');
      if (!card) return;
      const sid = card.dataset.store;
      state.selectedStoreId = state.selectedStoreId === sid ? 'ALL' : sid;
      applyFiltersAndRender(true);
    });

    els.resetFiltersBtn.addEventListener('click', () => {
      state.query = '';
      els.searchInput.value = '';
      state.selectedSize = 'ALL';
      state.selectedBrand = 'ALL';
      state.selectedCategory = 'ALL';
      state.selectedYear = 'ALL';
      state.selectedStoreId = 'ALL';
      state.inStockOnly = true;
      state.undercutOnly = false;
      state.discountedOnly = false;
      els.inStockOnlyToggle.checked = true;
      els.undercutOnlyToggle.checked = false;
      els.discountedOnlyToggle.checked = false;
      els.yearSelect.value = 'ALL';
      applyFiltersAndRender(true);
    });

    els.loadMoreBtn.addEventListener('click', () => {
      state.renderLimit += 80;
      renderMatrixRows();
    });

    els.toggleLeaderboardBtn.addEventListener('click', () => {
      const hidden = els.leaderboardSection.classList.toggle('hidden');
      els.toggleLeaderboardBtn.setAttribute('aria-expanded', String(!hidden));
    });

    els.exportCsvBtn.addEventListener('click', exportCurrentViewCsv);

    els.matrixTbody.addEventListener('click', (e) => {
      const bikeCell = e.target.closest('.cell-bike');
      if (bikeCell && bikeCell.dataset.bikeId) {
        openBikeModal(bikeCell.dataset.bikeId);
      }
    });

    els.closeModalBtn.addEventListener('click', closeModal);
    els.bikeModal.addEventListener('click', (e) => {
      if (e.target === els.bikeModal) closeModal();
    });
  }

  async function init() {
    bindEvents();
    try {
      const resp = await fetch(`./data/bikes.json?t=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();

      state.data = data;
      state.stores = data.stores || [];
      state.bikes = (data.bikes || []).map((b) => ({
        ...b,
        _searchBlob: `${b.fullName} ${b.brand} ${b.model} ${b.year || ''} ${b.category} ${b.sizes.join(' ')}`.toLowerCase(),
      }));

      els.lastUpdatedText.textContent = `Updated ${data.generatedAtDisplay || data.generatedAt}`;

      renderStoreLeaderboard();
      renderTableHeader();
      initFilterPills();
      applyFiltersAndRender(true);
    } catch (err) {
      els.lastUpdatedText.textContent = 'Failed to load price feed';
      els.resultsCount.innerHTML = `<strong style="color:#b91c1c">Could not load data/bikes.json (${escapeHtml(err.message)}).</strong> Run <code>python scripts/fetch_prices.py</code> or open via HTTP server.`;
    }
  }

  init();
})();
