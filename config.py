"""Company definitions and constants for Alychlo Intelligence Platform."""

PORTFOLIO_COMPANIES = [
    {
        "name": "Ahold Delhaize",
        "ticker": "AD.AS",
        "exchange": "Euronext Amsterdam",
        "sector": "Retail",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Ahold Delhaize,Ahold,Delhaize",
    },
    {
        "name": "ArcelorMittal",
        "ticker": "MT.AS",
        "exchange": "Euronext Amsterdam",
        "sector": "Steel & Mining",
        "is_public": True,
        "board_seat": False,
        "search_terms": "ArcelorMittal,Arcelor,Mittal",
    },
    {
        "name": "ASML",
        "ticker": "ASML.AS",
        "exchange": "Euronext Amsterdam",
        "sector": "Semiconductors",
        "is_public": True,
        "board_seat": False,
        "search_terms": "ASML",
    },
    {
        "name": "Compagnie des Alpes",
        "ticker": "CDA.PA",
        "exchange": "Euronext Paris",
        "sector": "Leisure & Tourism",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Compagnie des Alpes,CDA",
    },
    {
        "name": "D'Ieteren",
        "ticker": "DIE.BR",
        "exchange": "Euronext Brussels",
        "sector": "Automotive & Services",
        "is_public": True,
        "board_seat": False,
        "search_terms": "D'Ieteren,DIeteren,Belron",
    },
    {
        "name": "Exosens SAS",
        "ticker": "EXENS.PA",
        "exchange": "Euronext Paris",
        "sector": "Defense & Technology",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Exosens",
    },
    {
        "name": "Fagron",
        "ticker": "FAGR.BR",
        "exchange": "Euronext Brussels",
        "sector": "Pharmaceuticals",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Fagron",
    },
    {
        "name": "The Italian Sea Group",
        "ticker": "TISG.MI",
        "exchange": "Borsa Italiana",
        "sector": "Luxury Yachts",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Italian Sea Group,TISG",
    },
    {
        "name": "SOPHiA GENETICS",
        "ticker": "SOPH",
        "exchange": "Nasdaq",
        "sector": "Healthcare Technology",
        "is_public": True,
        "board_seat": False,
        "search_terms": "SOPHiA GENETICS,SOPHIA GENETICS",
    },
    {
        "name": "Hermès",
        "ticker": "RMS.PA",
        "exchange": "Euronext Paris",
        "sector": "Luxury Goods",
        "is_public": True,
        "board_seat": False,
        "search_terms": "Hermès,Hermes",
    },
]

# News fetch settings
NEWS_LANGUAGES = ["en", "nl", "fr"]
NEWS_FETCH_INTERVAL_MINUTES = 30
STOCK_FETCH_INTERVAL_MINUTES = 60

# AI settings
AI_MODEL = "claude-sonnet-4-20250514"
MAX_ARTICLES_PER_BATCH = 20

# Database
DATABASE_URL = "sqlite+aiosqlite:///./alychlo.db"
