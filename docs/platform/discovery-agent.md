# Daily discovery agent (scheduled Claude task)

A scheduled Claude task runs this procedure on the owner's **Claude subscription**. It uses no paid AI API and no paid search API. It finds **small, independently owned businesses, founders and startups that are actively asking for** AI automation, integration, chatbot or MVP help. It qualifies each lead and delivers it to the Solvant dashboard through `signal_engine.discovery.platform.agent_ingest`.

## Targets and exclusions

**In scope:** owners, founders, small teams and startups with an **immediate** need, such as:
- "looking for someone to automate…"
- "can anyone recommend an AI developer"
- "need help integrating…"
- "build an AI chatbot / MVP"
- "Make.com / n8n / Zapier specialist wanted"
- drowning in manual admin, when they are asking for help

**Always excluded:**
- government tenders and public or institutional procurement;
- large enterprises' formal sourcing;
- prospect lists;
- people or agencies **offering** services ("for hire", "I will…");
- job seekers;
- permanent-employment job ads;
- generic discussions with no request;
- vendor marketing pages;
- shared AI-chat links (ChatGPT, Claude, Gemini, Poe share URLs). An indexed share link can't be told apart from an accidentally exposed private conversation, and it usually contains personal data;
- posts older than 90 days.

## Permitted methods

| Platform | How the agent may use it |
|---|---|
| LinkedIn, Facebook, Instagram, X | **Search-engine results only** (WebSearch). Never fetch these pages, log in, or use their APIs. Store the URL, the title and a short quote of the request as shown in the result. |
| freelancermap.de, Codeur, PeoplePerHour, Airtable community Jobs Board | **Public listing pages** via `boards_reader`: a few page requests per run, within robots.txt, identifying User-Agent. Each listing is re-read automatically at ingest. Proposals happen in-platform, by a human. |
| Upwork, Malt, freelance.de, GULP, twago, Workana, freelance.nl | Search results only (freelance.nl disallows generic crawlers), plus the owner's alert e-mails if the forwarder is ever set up. |
| Freelancer.com API, TheirStack | **Inactive: the owner has chosen not to create these accounts.** Do not run `freelancer_feed` or `theirstack_feed`. The code stays for possible future use. |
| Business communities: AccountingWEB, Xero Central, QuickBooks, Sage; Property118, LandlordZone, Property Tribes; Amazon/eBay/Etsy seller forums; Square, Lightspeed, Toast; recruitment and professional-services communities; European founder forums | **Search results only.** Pages are not fetched. These leads arrive as snippets (at most priority B) for a human to verify. |
| Make, n8n and Zapier communities; Power Platform, HubSpot, Shopify and Airtable communities; Indie Hackers; UK Business Forums | Search results. Then read **the single public thread** (WebFetch) to confirm the request, its date and the business type. Read at most 25 pages per run and don't follow pagination or crawl. |
| GitHub issues and discussions | Search results, then read the public issue. |

Reddit and Threads block Anthropic's search crawler, so they aren't searched. Their posts reach the dashboard only through manual intake.

Volume limits per run: about 30 searches and 25 page reads. Never bypass a login, paywall, robots rule or rate limit.

## Forum watch (every 3 hours, 07:00 to 22:00 UK time)

Direct buyers on community forums matter most: you can answer them in public, with no marketplace account. Their threads close within hours (the n8n jobs board often closes a topic the same day), so a lightweight watch runs between daily runs. Keep it short and cheap: no web searches, no boards, no drafts. Run it from `poc/`, with the same `export` as the daily procedure.

1. Run `git pull --ff-only`, then `python -m signal_engine.discovery.platform.forum_reader watch --days 2 > out/agent/watch-YYYYMMDDHH.json`. This lists open, non-seller, non-employment topics from the hiring sections of:
   - Make (Hire Help and Hire a Pro), n8n, Bubble, WeWeb, Activepieces and Latenode;
   - the Shopify community job listings and the UiPath job board.

   It makes two listing requests per forum and opens each fresh topic once, with a 1.5-second delay between requests. Each topic carries a verified `contact` state:
   - `public_reply`: the thread is open.
   - `private_invited`: the poster explicitly invites a message or e-mail, and their public profile shows an active account. This stays valid after the thread closes.
   - `unverified`: there is an invitation, but the profile couldn't be read.
   - `none`: the thread is closed and nothing is invited. These are dropped.

   A forum domain alone is never proof of a route. The ingest and the source re-checks store this state on the lead.
2. Read each topic. Keep it only if a business or person asks an outside provider to deliver work Solvant does (automation, integrations, AI or chatbots, custom software). Drop sellers, staff vacancies, unpaid offers, product pitches and plain how-do-I questions. Also drop personal (non-business) requests, and any request to get round a platform's access controls, anti-bot measures or terms, such as residential proxies for logged-in browsing or scraping blocked sites, even when the poster offers to pay.
3. For each keeper, write a candidate with `kind: "customer"`, `buyer_status` and a complete `gate`, as in step 7 of the daily procedure. For `contact`, copy the topic's verified `contact.method`. Agencies looking for subcontractors get `kind: "partner"`.
4. Write `out/agent/candidates-YYYYMMDDHH.json` as `{"candidates": [...], "searches": []}`. Run `agent_ingest` on it with `--dry-run`, then again without it. Duplicates of earlier runs are merged automatically.
5. Final message, two lines at most: "Forum watch HH:MM — N new direct buyers", then each one's title and URL. Write "0 new direct buyers" when there are none; never pad the list.

## Procedure

Set this once for the commands below: `export SUPABASE_URL=https://dfnaevcsergsphiiodtm.supabase.co SUPABASE_PUBLISHABLE_KEY=sb_publishable_y4MeQOuV_ZyEppl39oRVVw_wK_fW8Pf`. Run the commands from `poc/`.

1. Run `git pull --ff-only`.
2. **Learn from results.** Run `python -m signal_engine.discovery.platform.feedback`. It ends with **today's search plan**: how many of today's ~20 searches each strategy gets. The plan follows each strategy's measured rate of qualified leads per search, and keeps one exploratory search for every strategy. Follow it. Within a strategy:
   - repeat and vary queries with `qualified > 0`, especially where `progressed_by_human` or `won` is above zero;
   - drop queries with `total ≥ 5` and `qualified = 0`;
   - treat `corrected_by_human` as a warning that you're mis-qualifying a pattern.
2a. **Re-check forum leads at the source.** Run `python -m signal_engine.discovery.platform.commercial forum-recheck`. It reads each qualified forum lead from the forum's own topic API and records it as open, closed (no longer accepting replies) or removed. Only open, recently confirmed leads count as "Ready to contact".
2b. **Re-check live board leads.** Run `python -m signal_engine.discovery.platform.boards_reader recheck --limit 40`. It re-reads each saved board lead that is still open and records what the board states today. A page that merely loads is never treated as verified. The statuses are:
   - `verified_open`: the title, posting date and open status are all confirmed by the source;
   - `verified_posted`: the title and date are confirmed, but the source doesn't state availability;
   - `reachable_unconfirmed`: the page loads, but nothing could be confirmed;
   - `closed` or `removed`: the next step becomes "no action" and the lead drops off the best-opportunities list;
   - `unreachable`: the page couldn't be loaded at check time.
3. **Public project boards (main volume).** Run `python -m signal_engine.discovery.platform.boards_reader latest --days 7 --out out/agent/boards-YYYYMMDD.json`. It reads freelancermap (end-customer projects; recruiter postings come out as `employment`), Codeur (open projects), PeoplePerHour (technology and AI lists) and the Airtable community Jobs Board. It already drops stale, closed, off-topic, seller and non-fit roles (teachers, sales, admin, SEO, design…). Read every remaining listing and add a `qualification` (intent, relevance, score, reason, service) plus `business.type` and `business.country` when stated. Lower the score of vague, very-low-budget or crowded (100+ offers) projects, and drop the clearly unsuitable. Keep `kind`, `board_listing` and `facts` unchanged. A PeoplePerHour list card shows the price converted into the viewer's currency (e.g. "$474" for "£363"), so the reader leaves `budget` empty and keeps the card price only as `facts.card_price_viewer_currency`; the buyer's own amount comes from the listing page when it is re-checked. Never report the card price as the budget.
3a. **Freelancer.com: PAUSED (2026-12-01).** Section 33 of Freelancer.com's User Agreement forbids "any robot, spider, scraper or other automated means to access the Website … including … our API … without our express written permission". Don't run `freelancer_feed`; the code refuses unless `FREELANCER_API_PERMITTED=1`. Board re-checks skip Freelancer leads too, so the owner checks existing ones by hand. Resume only once the owner holds written permission from Freelancer.com.
3b. **Marketplace access (checked 2026-11-30).** Don't build readers for these, and don't fetch their pages:
   - **Upwork** and **Freelancer.com web pages**: their terms forbid automated access, and Upwork's robots rules block job search and RSS. Upwork arrives only through alert e-mails (account-activation step 3) or the owner's own use of the official Upwork connector in Claude. Freelancer is paused (3a).
   - **Workana, Guru, Truelancer, Malt**, **UK Business Forums** and the **Zapier community** (returns "Access Denied" to automated requests): behind bot challenges (Cloudflare, Incapsula and similar), and a challenge must not be bypassed. Use search-result text only (step 6), and keep those leads in Review until the owner checks them.
   - **Hacker News "Seeking freelancer" thread**: readable via its official API, but in November 2026 all 19 posts were sellers and none were buyers. Don't spend searches on it.
   - **Social platforms (audit 8 Dec 2026).** None can be read automatically with our current tools except Bluesky (4b):
     - Reddit needs Reddit's written commercial approval;
     - Threads needs Meta App Review for keyword search;
     - X charges per read;
     - LinkedIn and Facebook offer no post-search API, and scraping is prohibited;
     - Instagram hashtag search needs a professional account plus App Review, and is limited to 30 hashtags a week;
     - YouTube needs a free API key from the owner's Google account.

     Claude's search tool refuses reddit.com and threads.net. Search-engine results for LinkedIn, Facebook, X, Instagram and YouTube returned only vendors and creators in the pilot. Never fetch these pages, and never work around a block. Social results are search snippets only and stay unverified.
4. **Forum feed: hiring posts from the last 7 days** (kept running, not expanded). Run `python -m signal_engine.discovery.platform.forum_reader latest --days 7`. It covers the hiring sections of Make (Hire Help and Hire a Pro), n8n, Bubble, WeWeb, Activepieces, Latenode, the Shopify community job listings and the UiPath job board, and already drops sellers, unpaid, commission-only and internship posts. Each topic has a `kind`: `project_or_partner` or `employment`. Read the remaining topics with `forum_reader thread <urls…>` (at most 25).
3c. **Availability and fit test (every lead, before it is reported as actionable).**
   - **Availability.** An open thread or a recent last-activity date is not proof that a project is unawarded. Each forum topic carries `poster_last_post` (the poster's own latest message) and `other_repliers` (competing replies).
     - If the poster hasn't posted for 14 days or more while others keep pitching, report the lead as **historical / availability unconfirmed**, never as current.
     - Quote any sign of an award ("hired", "found someone", "thanks all, sorted") and mark the lead closed.
   - **Fit.** Solvant delivers AI customer service (chatbots, WhatsApp), CRM and accounting integrations (HubSpot, Zoho, Pipedrive, Xero, QuickBooks), invoicing and data-entry automation, stock and order sync, booking automation and custom business workflows (n8n, Make, Zapier, APIs, light custom code).
     - Specialist work is labelled `irrelevant` with the reason "outside Solvant's verified capability". Examples: ERP functional consulting (ERPNext or Odoo finance and payroll configuration), regulated payroll, native mobile apps, game or hardware work.
     - Never rank specialist work as a Solvant opportunity.

4a. **Business-problem signals (direct prospects beyond hiring boards).** Run `python -m signal_engine.discovery.platform.forum_reader signals --days 7 > out/agent/signals-YYYYMMDD.json`. It reads merchant and operator problem sections: Shopify community (Accounting & Taxes, Flow, Apps, Retail/POS, Shipping, Data & Analytics, Ask & Offer, Plus, Productivity, AI, Discussion) and the Make and n8n question boards. Read every item:
   - **Explicit request for outside help** (`solicited`, or wording like "hire", "pay someone", "recommend a developer or agency"): apply the buyer gate. Use `genuine_buyer` or `potential_buyer`.
   - **A business describing its own operational problem**, such as manual invoicing, stock sync across channels, duplicate CRM records, missed enquiries, slow support or disconnected systems: record it as `buyer_status: "potential_buyer"` with `qualification.intent: "problem_only"`, `kind: "customer"`, and a gate whose `why` begins "Problem only, no purchase request:". Never mark it `genuine_buyer`.
   - **Drop** vendors fishing for feedback, app developers, sellers, and hobby or DIY learning questions.
   - **Contact etiquette.** Use the topic's verified `contact.method`, and respect each community's rules. On the Shopify community, replies must give useful guidance; "I can help, contact me" posts are removed, and private messages need mutual consent after public discussion. So the approach for a problem-only prospect is a genuinely helpful public answer, never a pitch.
4b. **Bluesky pilot (official API; measure for 7 days from 8 Dec 2026).** Run `python -m signal_engine.discovery.platform.bsky_reader latest --days 2 --out out/agent/bsky-YYYYMMDD.json`. It runs 20 short customer-language queries (English, German, French, Spanish, Dutch) on the official AppView API. It keeps posts with a business context, and drops adverts, links, guides and job posts. Read every candidate:
   - **ask** (an explicit request for outside help or recommendations): apply the buyer gate.
   - **problem** (a business describing its own problem): treat as in step 4a; it is never a confirmed buyer.
   - **Drop** vendors, marketing tips and content posts. The filter can't catch all of them.

   Contact is the post's verified `contact.method`: a public reply, or a message only when the author invites one. Never send unsolicited DMs. Pass the file to step 9 even when every candidate is dropped (write `"candidates": []` but keep its `searches`), so the feedback report measures Bluesky's yield. Stop the pilot if it still has 0 qualified leads after 7 days.
4c. **YouTube comments (official Data API v3).**
   1. Run `python -m signal_engine.discovery.platform.youtube_reader recheck` first. It re-reads stored comments, marks deleted ones removed and redacts any text not refreshed within 30 days, as YouTube's developer policies require.
   2. Then run `python -m signal_engine.discovery.platform.youtube_reader latest --days 30 --out out/agent/youtube-YYYYMMDD.json`. A run is capped at 1,500 quota units; a search costs 100 and reading a video's comments costs 1.
   3. The collector labels each comment `explicit_buyer`, `potential_buyer`, `vendor` or `hiring`. Confirm each with the buyer gate:
      - a commenter asking the creator or anyone to do the work for their business is a buyer;
      - a creator or agency advertising is `promotion`;
      - a job seeker is recruitment.
   4. Contact is a public reply to the comment from the owner's own YouTube account (YouTube has no private messages). Never store commenter names or channels.
   5. If the run prints NOT CONFIGURED, the API key network secret is missing. Report that, and never substitute other results.

4d. **Reddit and Facebook: manual import only (no authorised automated access).**
   - Reddit commercial use needs Reddit's written Data API approval, and the project has none. Facebook has no public post API for groups.
   - Never fetch, scrape or log into either.
   - The owner submits posts they find on the website's **Add leads** page: choose "Reddit Data API" or "Facebook Groups" as the source, then paste the URL, the date and the post text.
   - These records arrive as `user_submitted` in Review, and the Review-queue step qualifies them with the same buyer gate.

5. **Breadth: about 20 searches** using the `WebSearch` tool (`mode: standard`), allocated by today's search plan across the strategies in the search set below. Prefer results from the last 7 days and skip undated marketplace results. **Never search Reddit or Threads**: they block Anthropic's crawler, and the block must not be worked around.
   - **Log every search, including those that found nothing**, as `{"strategy": "<tag>", "query": "<text>", "lang": "en", "kept": <candidates kept from it>}`.
   - Tag each candidate's `query` the same way: `"<strategy>: <query text>"`.
   - This is how the feedback report learns which strategies work.
6. For each promising search result:
   - forum or GitHub thread: read it;
   - social, marketplace, project-board or business-community page: use only the result text (do not fetch it);
   - discard anything matching the exclusions.
7. **Buying-intent gate (mandatory).** A candidate reaches the owner's dashboard only as `"buyer_status": "genuine_buyer"` or `"potential_buyer"`, together with a complete `"gate"`:
   - `who`: who is asking (business type and name if stated);
   - `what`: what they need, in plain English;
   - `why`: one evidence-based sentence on why they may pay an outside provider;
   - `evidence`: the exact words from the post;
   - `contact`: the permitted route, e.g. "Reply in the public thread on the Make forum" or "Proposal on Codeur (account needed)";
   - `approach`: a short, personalised suggestion;
   - optionally `business: {name, website, country}`, only when stated.

   Statuses:
   - **genuine_buyer**: explicitly asks an outside company, freelancer, consultant or developer to deliver work Solvant provides (AI, automation, integrations, chatbots, custom software, workflows).
   - **potential_buyer**: a relevant problem or a request for recommendations, without clear purchasing intent.
   - Recruitment (`kind: "employment"`), agencies seeking subcontractors (`kind: "partner"`), self-promotion, out-of-scope services and unverifiable search results are never buyers. Mentioning AI, automation or developers is not evidence.
   - Without a complete gate, the record waits in Review. The database enforces this again, and the score never overrides it.
   - Existing leads are re-qualified with `python -m signal_engine.discovery.platform.commercial audit out/agent/audit-YYYYMMDD.json`, written as `[{"id", "status", "gate"}]`.
8. Qualify each candidate. Add `"kind"` to every candidate, and keep the kinds separate:
   - `customer`: a business wants work done for itself (outside a marketplace);
   - `marketplace`: a project posted on a freelance marketplace or project board (in-platform proposal only);
   - `partner`: an agency or platform wants a delivery partner;
   - `employment`: a salaried or staff role. These are kept, but in a separate pipeline.

   Then fill in intent, relevance, business type, score and reason as defined above.
   - Prefer independently owned businesses in the **UK, Europe and the UAE**. Record the country only when the post states it.
   - Never invent details.
   - Put the stated budget in `budget` exactly as written (e.g. "€2,000", "£25/hour"). Never estimate one.
**Qualify the Review queue automatically, every run.** This covers everything Run Discovery saved from the website, plus anything that arrived without a complete gate.
   1. Run `python -m signal_engine.discovery.platform.commercial review-queue --out out/agent/review-YYYYMMDD.json`.
   2. Read every record, opening the original only where the permitted-methods table allows.
   3. Write `[{"id", "status", "gate"}]` to `out/agent/audit-YYYYMMDD.json`, using the same statuses and gate rules as above.
   4. Run `python -m signal_engine.discovery.platform.commercial audit out/agent/audit-YYYYMMDD.json`.

   Records you cannot qualify stay in Review. Never promote a record without evidence; only the owner may override, and an override needs a written reason.
8. Write `out/agent/candidates-YYYYMMDD.json` as `{"candidates": [...], "searches": [...]}`. The folder is git-ignored; never commit it.
9. Run `python -m signal_engine.discovery.platform.agent_ingest out/agent/boards-YYYYMMDD.json out/agent/candidates-YYYYMMDD.json --dry-run`, check the counts, then run it again without `--dry-run`. The search log is saved at the same time.
   - **Automatic verification:** the ingest re-reads every forum and GitHub lead from the original publisher's official API. On success it stores the source's own title, date and text, marked "Verified (source API)". Posts that have been removed are rejected. No manual verification is needed for these.
   - Board listings are re-read from the board: closed listings are flagged and excluded, removed ones rejected.
   - **Ranking:** urgency, buying intent, suitability and realistic value.
     - Freshness: the last 7 days rank first; 8–30 days old is at most priority B; older is at most C.
     - Region: UK, Europe and UAE leads rank higher.
     - Urgency ("urgent", "ASAP", "this week", "deadline", and the DE/FR/ES/NL/IT equivalents) adds points.
     - Value: a stated budget of £1,000 or more, and more so £5,000 or more, adds points. Under £300 loses points, and under £100 loses a lot. Hourly rates are treated as a roughly 20-hour job.
     - Crowding: marketplace projects with 50 or more bids lose points.
   - **Pipelines stay separate:** customers → A (direct SME); marketplace → B; partners → C; employment → F.
   - The ingest token is injected by the session's network proxy. Never print it.
10. **Proposal drafts** for every live **priority A** lead that has a proposal route and no draft yet, plus strong B leads with a realistic chance of winning. Write them to `out/agent/drafts-YYYYMMDD.json` as `[{"url", "title", "body", "amount", "currency"}]`, then run `python -m signal_engine.discovery.platform.commercial drafts out/agent/drafts-YYYYMMDD.json`. Drafts are stored privately in the database and shown on the lead page. **They are never submitted automatically:** the owner edits and submits them on the platform, then clicks "I submitted this". Rules for each draft:
    - Use the listing's language. Keep it to 120–220 words.
    - Open with their actual problem, in their terms. Propose a concrete approach and deliverables, then a realistic timeline.
    - Give a price within the stated budget when one is stated, otherwise leave `amount` empty. End with 2–3 sharp questions that show understanding.
    - **Never** invent case studies, clients, numbers, certifications or reviews. Never include contact details, links or anything that moves contact off-platform.
    - Make no promises Solvant can't keep. Say "Solvant" and keep the voice factual.
11. Run `python -m signal_engine.discovery.platform.commercial report --limit 8` for the shortlist, funnel and the day's changes. The shortlist is ranked by a commercial score (technical fit, value, ease of the route, competition, confirmed open status, freshness), not by A/B/C, and includes priority C. Each lead shows its status (`confirmed open` by the board, `requirement stated` in a forum post, or `listing exists`) and review flags (heavily contested, low value, needs a marketplace account, legal/terms review). Budgets are always the buyer's own amount and currency: a currency conversion or estimate is never shown in its place, and "currency not stated" is written when the text has none.
12. **Final message: the daily commercial report**, short and commercial, never a technical log. Use this format:
    - **Funnel:** open opportunities → proposal possible → drafts ready → submitted → replies → meetings → won.
    - **Best opportunities today (up to 5):** for each, the title and original URL, buyer type and country, the buyer's own budget, offers so far, its status (confirmed open / requirement stated / listing exists), why Solvant can win, review flags, the exact next step and whether a draft is ready. Prefer leads reachable by a public reply or an invited contact over marketplace proposals that need a freelancer account.
    - **Changes since yesterday**, in separate lists: new buyers, updated leads, agency partnerships, employment signals, and leads that closed.
    - **Needs you:** only decisions or submissions the owner must make.
    - One line on discovery volume: boards and forums read, searches run, and leads kept.
13. Technical counts for the run log only: candidates; accepted; priority A, B and C; customer, marketplace, partner and employment counts; board counts per source; searches run per strategy and how many produced a kept candidate; how many were verified automatically; rejected and why; and which queries produced qualified leads.

**Measured yields (2026-11-19 experiments):**

| Strategy | Searches | Kept |
|---|---|---|
| Public project boards (reader) | 4 boards | 20 qualified projects from the last 7 days (Codeur 9, PeoplePerHour 7, freelancermap 3, Airtable 1) |
| Spanish searches (Workana) | 1 | Many open projects, mostly agencies wanting white-label partners (kind `partner`). Workana is search-only. |
| Accounting / property / Xero community searches | 3 | 0. Vendor pages and news. |
| DE / FR searches on freelance.de, GULP, Malt | 3 | 0. Freelancer profiles (sellers). |
| Social (LinkedIn, UAE) | 1 | 0. Seller profiles. |
| Shopify community job listings | 1 | Mostly agencies advertising; about one merchant request a month. |

Lesson: search engines index sellers far more than buyers. Business-community and multilingual searches work best when they target **project or request pages** (e.g. `workana.com/job`, `/projects/`, "Evaluando propuestas"), not general topics. Keep them exploratory: the plan will shift budget once the search log has data.

**Daily expectations:** quality over quota. The measured supply of explicit, fresh, public requests is a few per day. Don't fill the quota with weak signals, sellers or stale posts.

## Search set (rotate by feedback; about 20 per run)

The weight is on **ordinary businesses in plain business language**, not technical communities. Strategy tags (use exactly): `biz-ecommerce`, `biz-accounting`, `biz-property`, `biz-hospitality`, `biz-recruitment`, `biz-services`, `founder`, `social`, `board-search`, `tech-forum`, `github`, `de`, `fr`, `es`, `nl`, `it`, `uae`. The feedback plan allocates searches across them.

**Business communities, plain language** (`allowed_domains`: one group per query):
- E-commerce (community.shopify.com, sellercentral.amazon.co.uk, community.ebay.co.uk, community.etsy.com, wordpress.org): "recommend someone to connect" orders inventory; "need help automating" orders; "who can set up" stock sync
- Accounting and bookkeeping (accountingweb.co.uk, central.xero.com, quickbooks.intuit.com, community.sage.com): "can anyone recommend" automation practice; "pay someone to" integrate; "looking for a developer" Xero
- Property and lettings (property118.com, landlordzone.co.uk, propertytribes.com): "software to automate" tenant; "looking for someone to build"; "recommend a developer" letting agent
- Hospitality and retail (community.squareup.com, community.lightspeedhq.com, community.toasttab.com): "integration" bookings help wanted; "need someone to set up" automation
- Recruitment agencies (community.bullhorn.com, recruitmentjuice.com): "automate" candidate workflow recommend; "integration" ATS help
- Professional services and general small business (ukbusinessforums.co.uk, startups.co.uk, community.clio.com, community.hubspot.com, indiehackers.com): "recommend" automation consultant; "need someone to integrate"; "AI chatbot for my business"

**European markets, in the local language** (no `allowed_domains`, or the national boards and founder forums below):
- DE (freelancermap.de, freelance.de, gulp.de, gruenderszene.de): "suche Freelancer" Automatisierung; "Projekt" n8n OR Make Automatisierung; "Unterstützung gesucht" KI Chatbot; "Schnittstelle" Shopify Lexoffice OR DATEV
- FR (codeur.com, malt.fr, freelance-info.fr): "recherche freelance" automatisation; "besoin d'aide" intégration CRM; "projet" chatbot IA PME
- ES (workana.com/job, malt.es): "busco" experto automatización n8n; "agente IA" WhatsApp pyme proyecto; "necesito" integración CRM. Agency requests → kind `partner`.
- NL (planetfreelance.nl, malt.nl): "gezocht" automatisering freelancer; "hulp nodig" koppeling Exact OR Moneybird
- IT: "cerco sviluppatore" automazione; "cerco freelance" integrazione gestionale

Record the country (and language) only when the post states it. Quotes stay in the original language; write `reason` in English.

**Technical forums, help threads offering payment (low volume; keep to about 2 per run)** (`allowed_domains`: one of community.make.com, community.n8n.io, forum.bubble.io, community.openai.com):
- "willing to pay"
- "hire someone"

**Marketplaces and project boards, search result only** (`allowed_domains`: peopleperhour.com, upwork.com, malt.co.uk, freelancermap.de, codeur.com). Skip freelancer.com when its API feed is active. Keep only project or job pages, never seller listings:
- n8n project
- Make.com automation project
- AI chatbot integration project
- Zapier Xero
- (UK) peopleperhour automation

**GitHub** (`allowed_domains`: github.com):
- "looking for a contractor" automation
- "paid" "help wanted" integration
- "will pay" bot

**Social, search result only; low yield, keep to about 3 per run** (`allowed_domains`: linkedin.com, x.com, facebook.com, instagram.com):
- "looking for" n8n OR Make.com expert Dubai OR UAE
- "recommend" automation agency UK small business
- "suche" Automatisierung Freelancer
- "recherche" freelance automatisation

## Results in the dashboard

Each lead shows:
- the original URL and its source platform;
- the quoted evidence of intent;
- Claude's reason, kept as a separate "LLM" classification alongside the engine's rules;
- business details;
- the priority score and pipeline;
- the verification state:
  - **"Unverified (search result)"**: the page wasn't opened;
  - **"Unverified (page read by discovery agent)"**: the agent read the public thread;
  - **"Verified (source API)"**: re-read from the publisher's official API (forums, GitHub, Freelancer.com);
  - **"Licensed import"**: from the TheirStack job-data API (employment pipeline only).

Marketplace alert e-mails (Upwork, Freelancer, PeoplePerHour, Malt, freelancermap, Codeur) are delivered continuously by the e-mail forwarder (`integrations/email-alert-forwarder`). They appear in pipeline B without any action from the daily task.

A human opens the original and clicks **Mark as verified** before any outreach. Unverified search results are never priority A.
