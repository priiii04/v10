# OTT Competitor Intelligence Radar V9

V9 is a correctness and performance pass on V8. Same two-column layout; the
underlying data handling changed in four places.

## What changed from V8

1. **No more fabricated Trends comparisons.** V8 split 7 competitors into two
   Google Trends requests (5-term limit) and rescaled the second batch to
   match the first using a mean-ratio heuristic. That produces numbers that
   *look* like one consistent 0–100 index but aren't — Google Trends
   normalizes each request independently, so a ratio between two
   independently-normalized batches isn't a valid conversion factor. V9 drops
   this entirely: you pick up to 5 competitors, they're all pulled in **one**
   request, and every number on the chart is honestly comparable because it
   came from the same call.

2. **Parallel fetching.** News RSS pulls (~12 feeds) and autocomplete pulls
   (~17 queries) ran fully sequentially in V8, which is most of why the app
   felt slow to load. V9 fans these out with a thread pool since they're
   independent, blocking HTTP calls.

3. **Fixed 7-day granularity bug.** Google Trends' `now 7-d` timeframe returns
   hourly data. V8's "current visibility" ranking averaged the last 3 raw
   rows, which meant the last 3 *hours* for a 7-day view. V9 resamples to
   daily means first.

4. **Manual refresh + transparency panel.** A "🔄 Refresh data now" button
   clears all caches on demand instead of waiting out the TTL. An "About this
   data & its limits" expander documents exactly what each panel measures and
   where Google's unofficial endpoints can rate-limit you.

## Left column: Search & Customer Intelligence
- Top Customer Query Signal
- Dominant Search Intent
- User Keywords & Trends
- App-specific or market/generic keyword view
- Customer Search Themes
- Search Opportunities

Google autocomplete is used only for current user-query signals. It is not
presented as historical trend data or search volume.

## Right column: News & Media Intelligence
- Most Featured Competitor
- Top Media Source
- Most Featured Competitors ranking
- News Source Intelligence
- Competitor News table
- Clickable article links

## Full-width graph
- OTT Search Visibility Trend
- Google Trends relative search-interest index, pulled in a single request
  for whichever up-to-5 competitors you select
- Time is on the X-axis
- Tamil Nadu / India
- Past 7 / 30 / 90 days
- No autocomplete-score fallback, no cross-request rescaling, no fabricated
  values

If Google Trends rate-limits the request, V9 shows a clear unavailable
message instead of a misleading graph.

## Bottom tools
- Market Reach / touchpoint evidence
- News Article Explorer

## Deploy
Upload:
- app.py
- requirements.txt
- README.md

Main Streamlit path: `app.py`

No GitHub Actions workflow is required.
