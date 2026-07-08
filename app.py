import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus

import feedparser
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from pytrends.request import TrendReq

st.set_page_config(
    page_title="OTT Competitor Intelligence V9",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
.block-container {padding-top: 1.2rem; max-width: 1550px;}
div[data-testid="stMetric"] {
    border: 1px solid rgba(128,128,128,.22);
    padding: 15px;
    border-radius: 16px;
}
div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 18px;}
.small-note {color:#7d8590;font-size:.88rem;}
</style>
""", unsafe_allow_html=True)

APPS = {
    "JioHotstar": ["JioHotstar", "Jio Hotstar"],
    "Prime Video": ["Prime Video India", "Amazon Prime Video India"],
    "Netflix": ["Netflix India"],
    "SonyLIV": ["SonyLIV", "Sony LIV"],
    "ZEE5": ["ZEE5"],
    "Sun NXT": ["Sun NXT", "SunNXT"],
    "Aha": ["Aha OTT", "Aha Video"],
}
APP_NAMES = list(APPS)

TREND_TERMS = {
    "JioHotstar": "JioHotstar",
    "Prime Video": "Prime Video",
    "Netflix": "Netflix",
    "SonyLIV": "SonyLIV",
    "ZEE5": "ZEE5",
    "Sun NXT": "Sun NXT",
    "Aha": "Aha OTT",
}

SEARCH_SEEDS = [
    "ott app", "tamil ott", "tamil movies ott", "new tamil ott release",
    "watch tamil movies", "tamil web series", "ott subscription",
    "live cricket streaming", "tamil serial app", "new movies online",
]

MAX_TREND_TERMS = 5  # hard Google Trends limit per request


def intent(q):
    q = str(q).lower()
    if any(x in q for x in ["free", "price", "plan", "cost"]):
        return "Price"
    if any(x in q for x in ["subscription", "subscribe", "membership"]):
        return "Purchase"
    if any(x in q for x in ["live", "ipl", "cricket", "sports"]):
        return "Sports / Live"
    if any(x in q for x in ["login", "app", "tv", "download"]):
        return "Navigation / Device"
    if any(x in q for x in ["not working", "error", "cancel", "problem"]):
        return "Support"
    return "Content / Discovery"


def news_theme(text):
    t = str(text).lower()
    rules = {
        "Sports": ["ipl", "cricket", "match", "sports"],
        "Partnership": ["partner", "bundle", "tie-up", "collaboration"],
        "Pricing": ["price", "subscription", "free", "discount", "plan"],
        "Technology": ["technology", "platform", " app ", " ai "],
        "Financial": ["revenue", "profit", "loss", "earnings"],
        "Leadership": ["ceo", "chief", "appoint", "leadership"],
        "Marketing": ["campaign", "influencer", "advertising", "marketing"],
        "Content Launch": ["launch", "series", "film", "movie", "show", "original", "release", "trailer"],
    }
    for label, words in rules.items():
        if any(word in f" {t} " for word in words):
            return label
    return "General / PR"


def touchpoint(text):
    t = str(text).lower()
    rules = {
        "Telecom / Recharge": ["airtel", "recharge", "telecom", "prepaid", "postpaid"],
        "Sports / Live Events": ["ipl", "cricket", "match", "sports", "tournament"],
        "YouTube / Video": ["youtube", "trailer", "teaser"],
        "Instagram / Social": ["instagram", "social media", "reel", "facebook"],
        "Smart TV / CTV": ["smart tv", "android tv", "connected tv", "tv app"],
        "Device / OEM": ["fire tv", "chromecast", "apple tv", "samsung", "lg tv"],
        "Creator / Influencer": ["influencer", "creator", "brand ambassador"],
        "Partnership / Bundle": ["partnership", "partnered", "bundle", "tie-up", "collaboration"],
        "App / Mobile": ["play store", "app store", "mobile app"],
    }
    for label, words in rules.items():
        if any(word in t for word in words):
            return label
    return "News / PR"


def _fetch_one_feed(app, term, days):
    """Fetch a single (app, term) Google News RSS feed. Runs inside a worker thread."""
    q = quote_plus(f'"{term}" when:{days}d')
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    feed = feedparser.parse(url)
    rows = []
    for item in feed.entries:
        source = item.get("source", {})
        source_name = (
            source.get("title", "Unknown")
            if isinstance(source, dict)
            else getattr(source, "title", "Unknown")
        )
        rows.append({
            "competitor": app,
            "headline": item.get("title", ""),
            "source": source_name,
            "published": item.get("published", ""),
            "news_link": item.get("link", ""),
        })
    return rows


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_news(days=90):
    jobs = [(app, term) for app, terms in APPS.items() for term in terms]
    rows = []
    # These are independent, blocking HTTP calls to Google News RSS — running them
    # concurrently cuts wall-clock time roughly by the worker count instead of
    # summing every feed's latency serially.
    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        futures = {pool.submit(_fetch_one_feed, app, term, days): (app, term) for app, term in jobs}
        for future in as_completed(futures):
            try:
                rows.extend(future.result())
            except Exception:
                continue  # one feed failing shouldn't blank the whole dataset

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["published"] = pd.to_datetime(df["published"], errors="coerce", utc=True)
    return (
        df.dropna(subset=["published"])
        .drop_duplicates(["competitor", "headline"])
        .sort_values("published", ascending=False)
        .reset_index(drop=True)
    )


@st.cache_data(ttl=21600, show_spinner=False)
def google_suggestions(query, market):
    queries = [query]
    if market == "Tamil Nadu":
        queries.extend([f"{query} tamil", f"{query} tamil nadu"])

    output = []
    for q in queries:
        try:
            response = requests.get(
                "https://suggestqueries.google.com/complete/search",
                params={"client": "firefox", "q": q, "gl": "in", "hl": "en"},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=15,
            )
            response.raise_for_status()
            payload = response.json()
            output.extend(payload[1] if len(payload) > 1 else [])
        except Exception:
            pass

    return list(dict.fromkeys(str(x).strip() for x in output if str(x).strip()))


@st.cache_data(ttl=21600, show_spinner=False)
def load_keywords(market):
    jobs = [("App", app) for app in APP_NAMES] + [("Seed", seed) for seed in SEARCH_SEEDS]
    rows = []
    # Same rationale as fetch_news: these are independent outbound requests to
    # Google's suggest endpoint, so fan them out instead of awaiting one at a time.
    with ThreadPoolExecutor(max_workers=min(10, len(jobs))) as pool:
        futures = {pool.submit(google_suggestions, query, market): (kind, query) for kind, query in jobs}
        for future in as_completed(futures):
            kind, query = futures[future]
            try:
                suggestions = future.result()
            except Exception:
                suggestions = []
            app_label = query if kind == "App" else "Market / Generic"
            for s in suggestions:
                rows.append({"App": app_label, "User Search Keyword": s, "Intent": intent(s)})

    if not rows:
        return pd.DataFrame(columns=["App", "User Search Keyword", "Intent"])

    return pd.DataFrame(rows).drop_duplicates().reset_index(drop=True)


@st.cache_data(ttl=21600, show_spinner=False)
def load_trends(market, period, apps):
    """
    Fetch Google Trends interest-over-time for the given competitors.

    IMPORTANT: `apps` must be <= 5 (Google Trends' hard limit per request) and
    every value returned comes from ONE SINGLE request. Earlier versions of this
    app split competitors across two separate requests and rescaled the second
    batch to match the first using a mean-ratio heuristic. That produces numbers
    that *look* like one consistent 0-100 index but aren't -- Google Trends
    normalizes each request independently to its own peak, so a ratio between
    two independently-normalized batches is not a valid conversion factor. This
    version refuses to do that: it only ever shows competitors that were pulled
    together, so every number on the chart is directly, honestly comparable.
    """
    if len(apps) > MAX_TREND_TERMS:
        raise ValueError(f"Google Trends supports at most {MAX_TREND_TERMS} terms per request")

    geo = "IN-TN" if market == "Tamil Nadu" else "IN"
    timeframe = {
        "Past 7 Days": "now 7-d",
        "Past 30 Days": "today 1-m",
        "Past 90 Days": "today 3-m",
    }[period]

    terms = [TREND_TERMS[a] for a in apps]
    pytrends = TrendReq(
        hl="en-IN",
        tz=-330,
        timeout=(10, 30),
        retries=2,
        backoff_factor=1.0,
    )
    pytrends.build_payload(terms, cat=0, timeframe=timeframe, geo=geo, gprop="")
    frame = pytrends.interest_over_time()
    if frame.empty:
        raise ValueError("Google Trends returned an empty dataset")

    frame = frame.drop(columns=["isPartial"], errors="ignore")
    frame = frame.rename(columns={TREND_TERMS[a]: a for a in apps})
    frame = frame.reset_index().rename(columns={"date": "Date"})

    # "now 7-d" comes back at hourly granularity. Averaging the last few raw
    # rows in that case means averaging the last few hours, not "today" -- so
    # collapse to daily means for a meaningful "current" snapshot.
    if period == "Past 7 Days":
        frame = frame.set_index("Date").resample("D").mean().reset_index()

    return frame[["Date"] + list(apps)]


st.title("📡 OTT Competitor Intelligence Radar V9")
st.caption(
    "Customer search intelligence and competitor media intelligence are separated. "
    "Measured Google Trends data is never stitched from separate requests or rescaled to fake a shared axis."
)

filter_box = st.container(border=True)
with filter_box:
    f1, f2, f3 = st.columns([1, 1, 0.6])
    market = f1.selectbox("Market", ["Tamil Nadu", "India"])
    period = f2.selectbox("Analysis period", ["Past 7 Days", "Past 30 Days", "Past 90 Days"], index=1)
    refresh = f3.button("🔄 Refresh data now", use_container_width=True)

if refresh:
    fetch_news.clear()
    google_suggestions.clear()
    load_keywords.clear()
    load_trends.clear()
    st.toast("Cleared cached data — refetching now.")

days = {"Past 7 Days": 7, "Past 30 Days": 30, "Past 90 Days": 90}[period]

with st.spinner("Fetching competitor news…"):
    news = fetch_news(90)

if news.empty:
    period_news = pd.DataFrame(columns=["competitor", "headline", "source", "published", "news_link"])
else:
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    period_news = news[news["published"] >= cutoff].copy()
    period_news["News Theme"] = period_news["headline"].apply(news_theme)
    period_news["Touchpoint"] = period_news["headline"].apply(touchpoint)

with st.spinner("Fetching live search-query signals…"):
    keywords = load_keywords(market)

left, right = st.columns(2)

with left:
    st.subheader("🔎 Search & Customer Intelligence")

    search_top = (
        keywords["User Search Keyword"].value_counts().index[0]
        if not keywords.empty else "No query signal"
    )
    intent_top = (
        keywords["Intent"].value_counts().index[0]
        if not keywords.empty else "No intent signal"
    )

    k1, k2 = st.columns(2)
    k1.metric("Top Customer Query Signal", search_top)
    k2.metric("Dominant Search Intent", intent_top)

    with st.container(border=True):
        st.markdown("### User Keywords & Trends")
        st.caption(
            "Current Google autocomplete query signals. These are real suggestions, "
            "but are not search volume or historical Google Trends values."
        )
        selected_app = st.selectbox(
            "Keyword view",
            ["All OTT Apps", "Market / Generic"] + APP_NAMES,
            key="keyword_view",
        )

        if selected_app == "All OTT Apps":
            keyword_view = keywords[keywords["App"] != "Market / Generic"].copy()
        else:
            keyword_view = keywords[keywords["App"] == selected_app].copy()

        st.dataframe(
            keyword_view,
            use_container_width=True,
            hide_index=True,
            height=390,
        )

    with st.container(border=True):
        st.markdown("### Customer Search Themes")
        if keyword_view.empty:
            st.info("No current suggestion signals returned.")
        else:
            themes = (
                keyword_view.groupby("Intent")
                .agg(
                    Queries_Found=("User Search Keyword", "nunique"),
                    Example=("User Search Keyword", "first"),
                )
                .reset_index()
                .sort_values("Queries_Found", ascending=False)
            )
            themes.columns = ["Search Theme", "Queries Found", "Example"]
            st.dataframe(themes, use_container_width=True, hide_index=True, height=270)

    with st.container(border=True):
        st.markdown("### Search Opportunities")
        if keyword_view.empty:
            st.info("No search opportunities available.")
        else:
            opportunities = keyword_view[
                keyword_view["Intent"].isin(["Content / Discovery", "Price", "Sports / Live"])
            ].copy()
            opportunity_map = {
                "Content / Discovery": "Content / SEO opportunity",
                "Price": "Pricing / offer opportunity",
                "Sports / Live": "Live-content opportunity",
            }
            opportunities["Opportunity"] = opportunities["Intent"].map(opportunity_map)
            opportunities = opportunities[
                ["User Search Keyword", "App", "Intent", "Opportunity"]
            ]
            st.dataframe(
                opportunities,
                use_container_width=True,
                hide_index=True,
                height=320,
            )

with right:
    st.subheader("📰 News & Media Intelligence")

    most_featured = (
        period_news["competitor"].value_counts().idxmax()
        if not period_news.empty else "No news"
    )
    top_source = (
        period_news["source"].value_counts().idxmax()
        if not period_news.empty else "No news"
    )

    n1, n2 = st.columns(2)
    n1.metric("Most Featured Competitor", most_featured)
    n2.metric("Top Media Source", top_source)

    with st.container(border=True):
        st.markdown("### Most Featured Competitors")
        if period_news.empty:
            st.info("No competitor news in the selected period.")
        else:
            ranking = (
                period_news.groupby("competitor")
                .agg(
                    News_Features=("headline", "size"),
                    Unique_Sources=("source", "nunique"),
                )
                .reset_index()
                .sort_values("News_Features", ascending=False)
                .reset_index(drop=True)
            )
            ranking.insert(0, "Rank", range(1, len(ranking) + 1))
            ranking.columns = ["Rank", "Competitor", "News Features", "Unique Sources"]
            st.dataframe(ranking, use_container_width=True, hide_index=True, height=290)

    with st.container(border=True):
        st.markdown("### News Source Intelligence")
        if period_news.empty:
            st.info("No source intelligence available.")
        else:
            source_table = (
                period_news.groupby(["competitor", "source"])
                .agg(
                    Features=("headline", "size"),
                    Latest_Feature=("published", "max"),
                )
                .reset_index()
                .sort_values("Features", ascending=False)
            )
            source_table.columns = [
                "Competitor", "News Source", "Features", "Latest Feature"
            ]
            st.dataframe(
                source_table,
                use_container_width=True,
                hide_index=True,
                height=350,
            )

    with st.container(border=True):
        st.markdown("### Competitor News")
        if period_news.empty:
            st.info("No news available.")
        else:
            news_table = period_news[
                ["competitor", "headline", "source", "News Theme", "published", "news_link"]
            ].copy()
            news_table.columns = [
                "Competitor", "Headline", "Source", "Theme", "Published", "Link"
            ]
            st.dataframe(
                news_table,
                use_container_width=True,
                hide_index=True,
                height=430,
                column_config={
                    "Link": st.column_config.LinkColumn("Link", display_text="View article")
                },
            )

st.divider()

with st.container(border=True):
    st.subheader(f"📈 OTT Search Visibility Trend — {market}")
    st.caption(
        "Google Trends relative search-interest index. The X-axis is time. "
        "Values are 0-100 within a single request, so they're only meaningful relative to "
        "each other in the same chart — not as absolute search volume."
    )

    default_selection = ["ZEE5"] + [a for a in APP_NAMES if a != "ZEE5"][:4]
    chosen_apps = st.multiselect(
        f"Competitors to compare (max {MAX_TREND_TERMS} — Google Trends' own limit per request)",
        APP_NAMES,
        default=default_selection,
    )

    if len(chosen_apps) > MAX_TREND_TERMS:
        st.warning(
            f"Google Trends allows at most {MAX_TREND_TERMS} terms in one request. "
            f"Showing the first {MAX_TREND_TERMS} selected: {', '.join(chosen_apps[:MAX_TREND_TERMS])}."
        )
        chosen_apps = chosen_apps[:MAX_TREND_TERMS]

    if len(chosen_apps) < 2:
        st.info("Select at least 2 competitors to compare search visibility.")
    else:
        try:
            trends = load_trends(market, period, tuple(chosen_apps))
            long = trends.melt(
                id_vars="Date",
                value_vars=chosen_apps,
                var_name="OTT App",
                value_name="Search Visibility Index",
            )
            fig = px.line(
                long,
                x="Date",
                y="Search Visibility Index",
                color="OTT App",
            )
            fig.update_layout(
                height=570,
                hovermode="x unified",
                xaxis_title="Date",
                yaxis_title="Search Visibility Index (0–100, this request only)",
                legend_title="OTT App",
            )
            st.plotly_chart(fig, use_container_width=True)

            current = trends[chosen_apps].tail(3).mean().sort_values(ascending=False)
            visibility_table = current.rename("Current Visibility Index").reset_index()
            visibility_table.columns = ["OTT App", "Current Visibility Index"]
            visibility_table.insert(0, "Rank", range(1, len(visibility_table) + 1))

            st.markdown("### Current Search Visibility Ranking")
            st.dataframe(
                visibility_table,
                use_container_width=True,
                hide_index=True,
                height=min(300, 60 + 40 * len(visibility_table)),
            )

        except Exception as exc:
            st.warning(
                "Google Trends did not return a usable dataset for this request — most likely "
                "a temporary rate limit on Google's unofficial Trends endpoint. "
                "V9 does not substitute autocomplete scores or fabricated values. "
                "Try again in a minute, or use 🔄 Refresh data now. "
                "The search-keyword and news intelligence sections above remain live."
            )
            with st.expander("Technical status"):
                st.code(type(exc).__name__)

with st.expander("ℹ️ About this data & its limits"):
    st.markdown("""
- **News intelligence** comes from Google News RSS search results per competitor name and fetched in parallel; headline links route through Google News' own redirect URL, which then lands on the publisher's article.
- **Search-query signals** come from live Google autocomplete suggestions — these are today's suggestion strings, not historical search volume or a ranked keyword list.
- **Search Visibility Trend** comes from a single Google Trends request for whichever competitors you select above (max 5, Google's own limit). Every value in a given chart comes from that same request, so the lines are directly comparable to each other. This version never combines numbers pulled from two separate requests — doing so would require guessing a conversion factor between two independently-normalized scales, which produces numbers that look precise but aren't real.
- Google Trends and Google's autocomplete/suggest endpoint are unofficial, undocumented services. They can rate-limit or temporarily block automated requests — if a section goes unavailable, that's usually why. Use 🔄 Refresh data now to force a retry once caches expire, rather than assuming there's genuinely no data.
""")

st.divider()

tab1, tab2 = st.tabs(["🎯 Market Reach", "🔗 News Article Explorer"])

with tab1:
    if period_news.empty:
        st.info("No market-reach evidence available.")
    else:
        reach = period_news[
            ["competitor", "Touchpoint", "headline", "source", "news_link"]
        ].copy()
        reach.columns = [
            "Competitor", "Touchpoint", "Featured / Evidence", "Source", "Evidence Link"
        ]
        st.dataframe(
            reach,
            use_container_width=True,
            hide_index=True,
            height=560,
            column_config={
                "Evidence Link": st.column_config.LinkColumn(
                    "Evidence Link", display_text="View evidence"
                )
            },
        )

with tab2:
    a, b = st.columns(2)
    selected_competitor = a.selectbox("Competitor", APP_NAMES, key="article_comp")
    sources = sorted(
        period_news[period_news["competitor"] == selected_competitor]["source"].unique()
    ) if not period_news.empty else []

    if sources:
        selected_source = b.selectbox("News source", sources)
        articles = period_news[
            (period_news["competitor"] == selected_competitor)
            & (period_news["source"] == selected_source)
        ][["headline", "published", "News Theme", "news_link"]].copy()
        articles.columns = ["Headline", "Published", "Theme", "Link"]
        st.dataframe(
            articles,
            use_container_width=True,
            hide_index=True,
            height=500,
            column_config={
                "Link": st.column_config.LinkColumn("Link", display_text="View article")
            },
        )
    else:
        st.info("No articles for this competitor in the selected period.")
