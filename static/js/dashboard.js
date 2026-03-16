// Dashboard functionality

async function loadCompanies() {
    const response = await fetch('/api/companies');
    const companies = await response.json();
    renderCompanyCards(companies);
}

function getSentimentColor(sentiment) {
    if (sentiment === null || sentiment === undefined) return 'text-gray-500';
    if (sentiment > 0.2) return 'text-emerald-400';
    if (sentiment < -0.2) return 'text-red-400';
    return 'text-gray-500';
}

function getSentimentLabel(sentiment) {
    if (sentiment === null || sentiment === undefined) return 'No data';
    if (sentiment > 0.5) return 'Very Positive';
    if (sentiment > 0.2) return 'Positive';
    if (sentiment < -0.5) return 'Very Negative';
    if (sentiment < -0.2) return 'Negative';
    return 'Neutral';
}

function formatMarketCap(cap, currency) {
    const s = currency || '€';
    if (!cap) return '-';
    if (cap >= 1e12) return `${s}${(cap / 1e12).toFixed(1)}T`;
    if (cap >= 1e9) return `${s}${(cap / 1e9).toFixed(1)}B`;
    if (cap >= 1e6) return `${s}${(cap / 1e6).toFixed(0)}M`;
    return `${s}${cap.toLocaleString()}`;
}

function renderCompanyCards(companies) {
    const grid = document.getElementById('company-grid');
    if (!grid) return;

    grid.innerHTML = companies.map(c => `
        <a href="/company/${c.id}" class="company-card block bg-white border border-gray-200 rounded-xl p-5 hover:border-amber-300">
            <div class="flex items-start justify-between mb-3">
                <div>
                    <h3 class="text-gray-900 font-semibold text-sm">${c.name}</h3>
                    <span class="text-gray-500 text-xs">${c.ticker} · ${c.sector}</span>
                </div>
                ${c.alert_count > 0 ? `<span class="alert-badge bg-red-100 text-red-600 text-xs px-2 py-0.5 rounded-full">${c.alert_count} alert${c.alert_count > 1 ? 's' : ''}</span>` : ''}
            </div>

            <div class="flex items-end justify-between mb-3">
                <div>
                    ${c.price ? `
                        <span class="text-gray-900 text-lg font-mono">${c.currency || '€'}${c.price.toFixed(2)}</span>
                        <span class="text-xs ml-1 ${c.change_pct >= 0 ? 'text-emerald-600' : 'text-red-600'}">
                            ${c.change_pct >= 0 ? '+' : ''}${c.change_pct?.toFixed(2) ?? '-'}%
                        </span>
                    ` : '<span class="text-gray-500 text-sm">No price data</span>'}
                </div>
                <span class="text-gray-500 text-xs">${formatMarketCap(c.market_cap, c.currency)}</span>
            </div>

            <div class="flex items-center justify-between text-xs">
                <div class="flex items-center gap-1.5">
                    <span class="inline-block w-2 h-2 rounded-full ${getSentimentColor(c.avg_sentiment).replace('text-', 'bg-')}"></span>
                    <span class="${getSentimentColor(c.avg_sentiment)}">${getSentimentLabel(c.avg_sentiment)}</span>
                </div>
                <span class="text-gray-500">${c.article_count} article${c.article_count !== 1 ? 's' : ''}</span>
            </div>
        </a>
    `).join('');
}

// Load on page ready
document.addEventListener('DOMContentLoaded', loadCompanies);
