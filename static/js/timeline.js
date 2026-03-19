// Timeline feed functionality

let currentOffset = 0;
const PAGE_SIZE = 30;
let autoRefreshTimer = null;
let selectedCompany = null;
let selectedSentiment = null;
let hideAI = false;
let searchQuery = '';
let searchDebounceTimer = null;

function getSentimentDotStyle(sentiment) {
    if (sentiment === null || sentiment === undefined) return 'background:#9ca3af';
    if (sentiment > 0.2) return 'background:#059669';
    if (sentiment < -0.2) return 'background:#dc2626';
    return 'background:#9ca3af';
}

function getSentimentColor(sentiment) {
    if (sentiment === null || sentiment === undefined) return 'gray';
    if (sentiment > 0.2) return 'emerald';
    if (sentiment < -0.2) return 'red';
    return 'gray';
}

function getSentimentLabel(sentiment) {
    if (sentiment === null || sentiment === undefined) return 'Unrated';
    if (sentiment > 0.5) return 'Very Positive';
    if (sentiment > 0.2) return 'Positive';
    if (sentiment < -0.5) return 'Very Negative';
    if (sentiment < -0.2) return 'Negative';
    return 'Neutral';
}

function timeAgo(dateStr) {
    if (!dateStr) return '';
    const diff = Date.now() - new Date(dateStr).getTime();
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return 'just now';
    if (mins < 60) return `${mins}m ago`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `${hours}h ago`;
    const days = Math.floor(hours / 24);
    return `${days}d ago`;
}

function categoryStyle(category) {
    const styles = {
        earnings: 'color:#92400e;background:#fef3c7',
        regulatory: 'color:#6b21a8;background:#f3e8ff',
        'M&A': 'color:#1e40af;background:#dbeafe',
        partnership: 'color:#0e7490;background:#cffafe',
        product: 'color:#065f46;background:#d1fae5',
        legal: 'color:#991b1b;background:#fee2e2',
        market: 'color:#374151;background:#f3f4f6',
        management: 'color:#9a3412;background:#ffedd5',
        other: 'color:#374151;background:#f3f4f6',
    };
    return styles[category] || styles['other'];
}

function renderTimelineItem(item) {
    const sentiment = item.analysis?.sentiment;
    const category = item.analysis?.category;
    const isAlert = item.analysis?.is_alert;
    const isAI = item.analysis?.is_ai_generated;
    const impact = item.analysis?.impact_score;
    const sourceType = item.analysis?.source_type;
    const companies = item.companies || [];

    return `
        <article class="timeline-item bg-white border border-gray-200 rounded-xl p-5 hover:shadow-md transition-shadow" data-id="${item.id}">
            <div class="flex items-start gap-4">
                <!-- Sentiment indicator -->
                <div class="flex-shrink-0 mt-1">
                    <div class="w-2.5 h-2.5 rounded-full" style="${getSentimentDotStyle(sentiment)}"></div>
                </div>

                <div class="flex-1 min-w-0">
                    <!-- Title row -->
                    <div class="flex items-start justify-between gap-3">
                        <a href="${item.url}" target="_blank" class="text-gray-900 font-medium text-sm hover:text-amber-600 leading-snug line-clamp-2">${item.title}</a>
                        ${isAlert ? '<span class="flex-shrink-0 bg-red-100 text-red-700 text-xs px-2 py-0.5 rounded-full font-medium">Alert</span>' : ''}
                    </div>

                    <!-- Meta row -->
                    <div class="flex flex-wrap items-center gap-x-2 gap-y-1 mt-2 text-xs text-gray-600">
                        <span class="font-semibold text-gray-700">${item.source || 'Unknown'}</span>
                        <span class="text-gray-400">&middot;</span>
                        <span>${timeAgo(item.published_at)}</span>
                        ${category ? `<span class="text-gray-400">&middot;</span><span style="${categoryStyle(category)};padding:2px 6px;border-radius:4px;font-size:11px">${category}</span>` : ''}
                        ${sourceType ? `<span class="text-gray-400">&middot;</span><span>${sourceType.replace('_', ' ')}</span>` : ''}
                        ${impact ? `<span class="text-gray-400">&middot;</span><span class="font-medium">Impact ${impact}/5</span>` : ''}
                        ${isAI ? '<span class="text-gray-400">&middot;</span><span style="color:#9a3412;background:#ffedd5;padding:2px 6px;border-radius:4px;font-size:11px">AI content</span>' : ''}
                    </div>

                    <!-- Companies -->
                    ${companies.length > 0 ? `
                        <div class="flex flex-wrap gap-1.5 mt-2.5">
                            ${companies.map(c => `<span class="bg-gray-100 text-gray-700 text-xs px-2 py-0.5 rounded-md font-medium">${c.ticker}</span>`).join('')}
                        </div>
                    ` : ''}

                    <!-- Snippet preview -->
                    ${item.snippet ? `<p class="text-gray-600 text-xs mt-2 line-clamp-2 leading-relaxed">${item.snippet}</p>` : ''}
                </div>
            </div>
        </article>
    `;
}

async function loadTimeline(append = false) {
    if (!append) currentOffset = 0;

    let url = `/api/timeline?limit=${PAGE_SIZE}&offset=${currentOffset}`;
    if (selectedCompany) url += `&company_id=${selectedCompany}`;

    const response = await fetch(url);
    let items = await response.json();

    // Client-side filters
    if (selectedSentiment === 'positive') items = items.filter(i => (i.analysis?.sentiment ?? 0) > 0.2);
    if (selectedSentiment === 'negative') items = items.filter(i => (i.analysis?.sentiment ?? 0) < -0.2);
    if (selectedSentiment === 'neutral') items = items.filter(i => {
        const s = i.analysis?.sentiment;
        return s !== null && s !== undefined && s >= -0.2 && s <= 0.2;
    });
    if (hideAI) items = items.filter(i => !i.analysis?.is_ai_generated);

    const container = document.getElementById('timeline-feed');
    if (!container) return;

    if (!append) {
        if (items.length === 0) {
            container.innerHTML = '<div class="text-gray-400 text-sm py-12 text-center">No articles yet. Data will appear after the first news fetch.</div>';
            return;
        }
        container.innerHTML = items.map(renderTimelineItem).join('');
    } else {
        container.insertAdjacentHTML('beforeend', items.map(renderTimelineItem).join(''));
    }

    // Show/hide load more
    const loadMoreBtn = document.getElementById('load-more');
    if (loadMoreBtn) {
        loadMoreBtn.style.display = items.length < PAGE_SIZE ? 'none' : 'block';
    }
}

async function loadMore() {
    currentOffset += PAGE_SIZE;
    await loadTimeline(true);
}

async function loadCompanySidebar() {
    const response = await fetch('/api/companies');
    const companies = await response.json();
    const select = document.getElementById('company-filter');
    if (!select) return;

    companies.forEach(c => {
        const opt = document.createElement('option');
        opt.value = c.id;
        opt.textContent = `${c.name} (${c.ticker})`;
        select.appendChild(opt);
    });

    // Also render sidebar company list
    const sidebar = document.getElementById('company-sidebar-list');
    if (!sidebar) return;

    sidebar.innerHTML = companies.map(c => {
        const changeClass = (c.change_pct ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600';
        const changeSign = (c.change_pct ?? 0) >= 0 ? '+' : '';
        return `
            <a href="/company/${c.id}" class="flex items-center justify-between py-2.5 px-3 rounded-lg hover:bg-gray-100 transition-colors">
                <div>
                    <span class="text-gray-900 text-sm font-medium">${c.ticker}</span>
                    <span class="text-gray-500 text-xs ml-1">${c.name}</span>
                </div>
                <div class="text-right">
                    ${c.price ? `
                        <div class="text-gray-900 text-sm font-mono">${c.currency || '€'}${c.price.toFixed(2)}</div>
                        <div class="${changeClass} text-xs font-mono">${changeSign}${(c.change_pct ?? 0).toFixed(2)}%</div>
                    ` : '<span class="text-gray-400 text-xs">—</span>'}
                </div>
            </a>
        `;
    }).join('');
}

async function searchArticles(query) {
    searchQuery = query;
    const clearBtn = document.getElementById('search-clear');
    if (clearBtn) clearBtn.classList.toggle('hidden', !query);

    if (!query || query.length < 2) {
        if (!query) loadTimeline();
        return;
    }

    const response = await fetch(`/api/search?q=${encodeURIComponent(query)}&limit=30`);
    let items = await response.json();

    // Apply client-side filters to search results too
    if (selectedSentiment === 'positive') items = items.filter(i => (i.analysis?.sentiment ?? 0) > 0.2);
    if (selectedSentiment === 'negative') items = items.filter(i => (i.analysis?.sentiment ?? 0) < -0.2);
    if (selectedSentiment === 'neutral') items = items.filter(i => {
        const s = i.analysis?.sentiment;
        return s !== null && s !== undefined && s >= -0.2 && s <= 0.2;
    });
    if (hideAI) items = items.filter(i => !i.analysis?.is_ai_generated);

    const container = document.getElementById('timeline-feed');
    if (!container) return;

    if (items.length === 0) {
        container.innerHTML = '<div class="text-gray-400 text-sm py-12 text-center">No articles found for your search.</div>';
    } else {
        container.innerHTML = items.map(renderTimelineItem).join('');
    }

    const loadMoreBtn = document.getElementById('load-more');
    if (loadMoreBtn) loadMoreBtn.style.display = 'none';
}

function clearSearch() {
    const input = document.getElementById('search-input');
    if (input) input.value = '';
    searchQuery = '';
    const clearBtn = document.getElementById('search-clear');
    if (clearBtn) clearBtn.classList.add('hidden');
    loadTimeline();
}

function setupFilters() {
    const companyFilter = document.getElementById('company-filter');
    if (companyFilter) {
        companyFilter.addEventListener('change', (e) => {
            selectedCompany = e.target.value || null;
            loadTimeline();
        });
    }

    const sentimentFilter = document.getElementById('sentiment-filter');
    if (sentimentFilter) {
        sentimentFilter.addEventListener('change', (e) => {
            selectedSentiment = e.target.value || null;
            loadTimeline();
        });
    }

    const aiToggle = document.getElementById('hide-ai-toggle');
    if (aiToggle) {
        aiToggle.addEventListener('change', (e) => {
            hideAI = e.target.checked;
            if (searchQuery) searchArticles(searchQuery);
            else loadTimeline();
        });
    }

    const searchInput = document.getElementById('search-input');
    if (searchInput) {
        searchInput.addEventListener('input', (e) => {
            clearTimeout(searchDebounceTimer);
            const val = e.target.value.trim();
            searchDebounceTimer = setTimeout(() => {
                if (val) searchArticles(val);
                else clearSearch();
            }, 300);
        });
    }
}

function startAutoRefresh() {
    autoRefreshTimer = setInterval(() => {
        loadTimeline();
        loadLastRefresh();
    }, 30000);
}

async function loadLastRefresh() {
    try {
        const res = await fetch('/api/last-refresh');
        const data = await res.json();
        const el = document.getElementById('last-refresh');
        if (!el) return;

        const parts = [];
        if (data.last_news) parts.push(`News: ${new Date(data.last_news).toLocaleString()}`);
        if (data.last_stock) parts.push(`Stocks: ${new Date(data.last_stock).toLocaleString()}`);
        if (parts.length > 0) {
            el.textContent = `Last updated — ${parts.join(' · ')}`;
        }
    } catch (e) {}
}

// Init
document.addEventListener('DOMContentLoaded', () => {
    loadTimeline();
    loadCompanySidebar();
    loadLastRefresh();
    setupFilters();
    startAutoRefresh();
});
