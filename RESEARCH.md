# Folio 0.3 — research, news and local AI

Folio now has **News** and **Reports**. It stores original source links, attributed excerpts, local AI results, saved reports, diary entries, and a durable report calendar. All output is facts, source assertions and reasoning, with no order execution or buy/sell calls.

## What actually works

- Official Massive company-news adapter, using your private key saved in Settings (or the service environment `MASSIVE_API_KEY`). Publisher metadata updates **hourly**; it is not a real-time wire. Confirmed active tickers are checked on an hourly cycle, sharing one global 13-second request gate with prices. The first full sweep can take tens of minutes. Up to 1,000 items per ticker request; a further-page indicator is disclosed as partial coverage. It retains excerpts/links rather than scraping full articles.
- Connected official RSS/Atom releases, plus configurable topic feeds for market, AI/industry, policy and geopolitical reports, polled about every five minutes. Actual latency also includes the publisher, network, queue and computer uptime.
- A local analysis queue for news excerpts, important SEC filings and supplied documents. Cached by model, worker and exact evidence; no duplicate inference for identical requests. Automatic analysis adds up to 12 unprocessed recent company excerpts or important filings each cycle (from the latest 1,000 stored candidates); large backlogs are not guaranteed immediate coverage.
- PDF text extraction (optional `pypdf` dependency), text paste, and complete section-by-section processing of accepted documents. Up to 5 MB / 100 pages / 120,000 characters. Scanned PDFs require OCR elsewhere. Sections are 6,000 characters; this is **not a complete cross-document synthesis**.
- Model output separates exact source quotes, AI reasoning and uncertainty. For single excerpts, generation can select from actual source sentences and permitted IDs. Quote text and source IDs are also validated; generated links and detected trade recommendations are rejected. Sources are untrusted data and never grant the model tools or command execution. These checks do not establish that a source is true or an inference is correct.
- Saved report source ledgers, changed-source counts, manual report generation, editable times, coverage radar, diary entries and a chat outbox.
- A PC/Mac worker protocol, supporting one primary monitor and an optional private worker on the other computer. Your clients keep one shared portfolio/report database.
- A read-only Reflexio bridge checks the separate research API on local port 8766, lists recent runs, and displays accepted reports inside Folio. It never submits work or uses Reflexio's live-provider credentials. Configure Reflexio's local API endpoint to 8766 before expecting a connection.

### Your configured sources and tracking

Your local database has 81 verified active instruments, two sold records and three unresolved names/listings. Core/tactical roles are explicitly dated October 10; no current quantities or purchase costs were inferred. The SEC identity you supplied is saved privately. Live checks succeeded for 65 eligible corporate issuers/closed-end funds. ETF trust registrations are not treated as underlying-company filings. Eleven official company feeds are connected, covering NVDA, SMCI, META, RDDT, BE, AMD, INTC, MSFT, Alphabet AI via GGLL, Oracle investor relations and Meta's newsroom. Google AI Blog posts for GGLL and Meta Newsroom posts are stored as research news for local analysis, but do not each create a company-event alert; GGLL items are labeled as Alphabet underlying-company news, not fund announcements. Federal Reserve, BEA and EIA topic feeds add official macro/energy excerpts. Free publisher RSS searches cover verified tracked company names/distinctive tickers and AI, semiconductors, data centers, power and infrastructure topics. Headlines are linked to their source and assigned to a ticker only when the headline or excerpt clearly names it; publisher RSS may be delayed or incomplete. No free source here is a complete real-time news wire.

**News → Market themes** groups linked evidence from the latest seven days into semiconductor supply, AI infrastructure, energy, rates/economy, earnings/corporate actions, policy and geopolitical/supply-chain topics. Each theme shows distinct tracked tickers explicitly named in the matched items when available. This is transparent keyword grouping: counts measure what connected feeds published, not independent confirmation, sentiment, importance or market impact. Broad publisher headlines remain research context and do not create ticker alerts just because an article mentions a company. Exact company-name word boundaries help prevent false matches such as “Intel” inside “intelligence.”

Important filings can be analyzed from their original SEC document. Hidden inline-XBRL metadata is removed. The current automatic filing analysis uses selected narrative paragraphs up to 12,000 characters, preferring Management Discussion where available and excluding flattened table rows, labels that limited scope, and retains a bounded source document. It is not a full-filing review. User uploads have the separate section-processing path described above. Invalid model output gets at most one validation repair; an unvalidated result is never published. Small local models can still fail or produce weak reasoning.

The **Financials** screen also offers a one-click earnings review over up to four stored quarterly periods of SEC CompanyFacts: revenue, operating income, net income, diluted EPS, operating cash flow, and capital expenditures when reported. Each fact keeps its own XBRL tag, period, form, filing date, and original filing link. The AI may compare only the supplied like metrics and dated periods; it must call out missing inputs, and cannot imply analyst expectations, guidance, price reaction, or causality. This is a focused review of standardized facts, not a full filing or earnings-call analysis.

## Report calendar

The calendar includes your 15 requested items and the sentiment tracker. All times use **Settings → Timezone**, initially America/New_York. Earnings, technical tracking, notable alerts, and SEC radar follow your stated weekdays. X scans use 10:00, 14:00 and 18:00 and never notify directly.

You delegated the missing time choices. All **16 calendars are enabled** in your configured database: quarterly earnings on **January/April/July/October 28 at 19:30**, and sentiment on **Saturday at 11:30**. Both are editable. The October recap is an in-season snapshot, not a claim that all companies have reported; late reporters appear in later reports. Institutional review uses the requested reporting months and day 16 at 19:30. It still requires confirmation that the relevant 13F deadline has passed; extensions, holidays and complete holdings cannot be inferred from a calendar date. Enabled calendars do not imply complete live source coverage.

Scheduled slot IDs persist across restarts and DST. Activation does not backfill earlier slots. A service restart catches up only today's slots after activation, so several days offline do not create a notification flood. Weekday schedules are not exchange-holiday calendars. Data timestamps remain visible on holidays and delayed-data days.

A report can be `partial` or `blocked`; this is different from complete data coverage. Missing inputs never become “nothing notable happened.” Earnings/analyst/options/Trends/13F/politics/geopolitics reports need the stated source evidence. Free daily bars may still be dated the previous trading session at your report's scheduled time. The tracker always names its closing-data date. Topic feeds can be connected in Reports → AI & connections; an Add Federal Reserve shortcut is included. The app also syncs the BEA economic-release schedule and Federal Reserve FOMC meeting dates into Events and provides a macro-calendar alert rule. These connected schedules improve forward macro coverage but do not constitute a complete economic calendar; the BLS schedule currently returns HTTP 403 to this monitor, and official FOMC dates do not include a policy announcement time.

Trends reports are alerts only: imported readings need both relative indices in the same comparison context. The initial threshold is **20 index points plus 50% relative change** (a rise from zero needs at least 20 points). No notification is created for an empty Trends report. This threshold is currently changed in source, not the UI.

## PC and Mac AI

### Standard setup on either computer

1. Choose a local model sized for the computer. This Mac has 8 GB of memory and now runs the official [Qwen3 4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) Q4_K_M file (2.50 GB) with an 8,192-token context. Qwen publishes the model under Apache-2.0. This 4B model produced a source-cited Folio analysis in 45 seconds in one test; speed and quality vary with the source and workload. The 1.7B local model remains available as a smaller fallback.
2. Run a local inference server bound to loopback. Avoid cloud-backed model names; runtime/model licenses are separate from Folio.
3. Run Folio's main Python service on the same computer. In Reports → AI & connections, choose **This computer**, check installed models, select the model and enable analysis. Optionally enable automatic recent-news analysis.
4. Enabling analysis does not connect news sources. Add your data key and company feeds independently.

### Portable runtime already tested on this Mac

A portable llama.cpp runtime and both Qwen3 local models are in this task's `work/ollama` folder. The 4B GGUF checksum was verified against the official Qwen Hugging Face file metadata. They run on loopback without installing a system model application. These model files and runtime are separate from the source ZIP and desktop installer.

Use **Start Folio with Local AI.command** in the top-level outputs folder on this Mac. It starts the loopback AI runtime and monitor if needed, prefers Qwen3 4B, falls back to 1.7B if that model file is absent, then opens Folio. It uses `FOLIO_LOCAL_ENGINE=llamacpp`. Standard Ollama installations leave that variable unset. The runtime and both model files consume about 4.5 GB on disk; do not move this task folder without updating the launcher.

The observed Qwen3 4B test took about 45 seconds to analyze one publisher excerpt on this Mac. This is one measurement, not a throughput guarantee or assurance of research accuracy. A report with many sections can take several minutes. The UI stays responsive while analysis runs.

### Use the other computer as a private worker

Keep **one main monitor**, normally the always-on Windows Mini PC. On the Mac or other PC, install/copy Folio's backend and start its local AI runtime, then:

```text
FOLIO_WORKER_TOKEN=<a unique random secret of at least 32 characters>
python -m backend.research.worker
```

Use your shell's normal environment-variable syntax; on PowerShell use `$env:FOLIO_WORKER_TOKEN = '...'`. Never publish or paste the real token in chat. The worker binds to `127.0.0.1:11435` and only supports authenticated model discovery and source-grounded analysis. It does not execute tools. Set `FOLIO_LOCAL_ENGINE=llamacpp` on a portable worker; leave it unset for Ollama.

Expose this worker only through private [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve), preferably a **separate private HTTPS port/service hostname** from the monitor. Folio's remote-node validator currently permits HTTPS port 443 on a `.ts.net` hostname; use a separate device hostname, not an additional URL path. Never enable Funnel/public exposure for this worker.

On the primary monitor, configure worker discovery before starting it:

```json
[{"id":"mac","name":"Mac local AI","url":"https://your-mac.your-tailnet.ts.net","token_env":"FOLIO_MAC_WORKER_TOKEN"}]
```

Store that JSON in the `FOLIO_AI_NODES` environment variable and put the matching worker secret in `FOLIO_MAC_WORKER_TOKEN`. Reverse the names for a PC worker. Tokens never appear in the frontend's worker list. Save the selected worker, check its models, then enable analysis. The monitor uses one selected worker at a time; automatic failover/load balancing and Windows hardware validation are not implemented.

The Windows setup cannot be installed remotely from this session because the PC is not connected here. Its worker must remain awake and reachable for analysis to run. If it is offline, jobs fail visibly and can be retried; no cloud fallback occurs.

## Chat delivery — pending external integration

Your requested destination is **Folio and Daily briefing setup**. Completed in-app reports enter a durable chat outbox. “Copy for chat,” Markdown export and the saved conversation link are implemented. Copying changes status to `copied_unconfirmed`, never `delivered`; unattended chat delivery still needs a supported bridge.

**Automatic delivery into your existing ChatGPT conversation is not connected.** No supported unattended conversation-message endpoint is configured for this local app. The available chat inventory did not identify the exact destination; your chat link is still needed. Existing chat schedules are unchanged, so Folio does not silently duplicate them. No paid OpenAI API or hidden browser automation is used.

A future authorized companion can fetch reports from authenticated `GET /api/research`, retrieve `GET /api/research/report/<id>`, send through a supported chat tool, and record an actual provider receipt. This build does not claim that bridge or receipt verification is complete. Keep using your existing chat schedules until that connection is verified.

## External source imports

Reports → AI & connections accepts a JSON object. Imports are marked manual, with original dates/links. They do not activate a live feed or prove completeness. Maximum 100 ordinary items or 300 X posts per request; request body limit 200 KB.

General shape:

```json
{"kind":"macro","items":[{"title":"Release title","symbol":"","source":"Original publisher","url":"https://example.com/original-release","published_at":"2026-10-18T12:00:00Z","text":"Exact source text or your attributed extract."}]}
```

Allowed ordinary kinds: `macro`, `policy`, `geopolitics`, `trends`, `options`, `analysts`, `13f`, `expectations`, `history`, `earnings`. Each item needs title, text, public HTTPS original source and a non-future timestamp. Optional symbol limits coverage to an active confirmed name; omit for broader market evidence. These are source assertions, not independently verified claims.

Additional required context:

| Kind | Fields |
|---|---|
| trends | `geography`, `window`, `comparison`, numeric `current` and `previous` indices, 0–100 |
| options | positive `strike`, ISO `expiry` date, `unusual_basis` describing the comparison/data method |
| analysts | `firm`, `action`, `as_of` |
| 13f | `period`, `deadline_confirmed: true`, `coverage` explaining completeness/limitations |
| earnings | `period` |
| expectations | `period`, `metric`, `consensus_as_of` |

X example:

```json
{"kind":"x","timeline":"following","posts":[{"handle":"source_handle","url":"https://x.com/source_handle/status/123456789","published_at":"2026-10-18T12:00:00Z","text":"Original source post text.","media_types":[],"symbol":"NVDA"}]}
```

The user supplying an export must attest that it came from Following; a JSON label cannot independently verify timeline origin. The importer enforces that label, an exact handle-matched source URL, publication time within 20 hours, and no video/animated GIF/unknown media types. An empty media array means text-only; use `photo` or `image` for image posts. Posts deduplicate by original status ID. Source handles and links appear in the digest ledger. No For You or video content is fetched.

Official continuous X access is metered; it is **not promised free**. Plugin discovery found no verified Following-reader integration in the returned results; more may exist in the [plugin directory](https://chatgpt.com/plugins). Google Trends' official API has access requirements. Both remain clearly disconnected until permitted access is available. Options flow, analyst changes, consensus earnings and complete 13F ownership likewise need suitable evidence/data rights.

## Research boundaries

This release does not claim comprehensive daily news, a complete long-form X synthesis, consensus-vs-actual calculations without inputs, institution-by-institution 13F aggregation, a numerical combined sentiment model, or automatic thesis evaluation. Reports are useful source-grounded drafts, with a source ledger and a bounded AI pass over up to 24 items / 24,000 characters; omitted context is disclosed. No feature is claimed to outperform every other investing app.

Distinctive tools already added: ownership-prioritized news filters, a visible coverage radar, exact-quote/citation checks, changed-source counts, a dated diary, section-level document provenance, cached local analysis, and honest delivery status.

Primary references: [Massive news](https://massive.com/docs/rest/stocks/news), [Ollama local chat](https://docs.ollama.com/api/chat), [Ollama privacy/local-only mode](https://docs.ollama.com/faq), [X pricing](https://docs.x.com/x-api/getting-started/pricing), [Google Trends API announcement](https://developers.google.com/search/blog/2025/07/trends-api).
