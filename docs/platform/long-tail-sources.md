# Long-tail buyer sources: register and pilot results (8 December 2026)

This register ranks sources by how likely they are to produce **real buyers**: businesses asking for outside help with automation, integrations, AI or custom software.

**Ranking:** 1 = start here. The ranking follows measured results where a source was tested, and judgement where it wasn't.

**Status:**
- **TESTED**: the source was read through a permitted method and the numbers are measured.
- **NOT TESTED**: there was no permitted access with current tools. The cell says what access would need.
- **BLOCKED**: the site refuses automated access, and that block is respected.

**Categories:**
- **Buyer**: explicitly asks for outside help.
- **Problem**: a business describes a solvable problem but asks for no provider.
- **Historical**: an older request. It needs fresh confirmation before any approach.

**Pilot counts** for each tested source are listed in this order: posts examined → real buyers / problem signals / historical. "Contact" means a usable permitted contact route. "FP" means false positives the filter let through.

| # | Source | Access method (permitted) | Status | Pilot result (examined → buyers / problems / historical) | Notes |
|---|---|---|---|---|---|
| 1 | ERPNext/Frappe forum, Jobs (discuss.frappe.io) | Discourse public JSON | TESTED | 51 topics since 1 Sep → 2 buyers / 0 / 1 historical | Dubai trading co. (UAE VAT, Tally migration; DM invited), 3-hotel group Makkah (payroll, ZKTeco). Rest are job seekers. **Added to the watch.** |
| 2 | n8n community, Jobs and questions | Discourse JSON | TESTED (ongoing) | About 1 buyer a week; most threads close fast, and the post invites a private message | Already watched every 3 h |
| 3 | Make community, Hire Help / Hire a Pro | Discourse JSON | TESTED (ongoing) | About 1 buyer a week; Hire a Pro is mostly sellers | Watched |
| 4 | Shopify community, merchant boards | Discourse JSON | TESTED | 129 topics in 14 days → 0 buyers / 7 problems | Owners; contact by helpful public reply only (community rules) |
| 5 | Bubble forum, Jobs | Discourse JSON | TESTED (ongoing) | Low volume, mostly sellers | Watched |
| 6 | Codeur (FR) | Public project list | TESTED (ongoing) | About 5 genuine projects a week | Marketplace; account needed |
| 7 | PeoplePerHour | Public lists | TESTED (ongoing) | About 3 genuine projects a week | Marketplace; account needed |
| 8 | UiPath forum, Job board | Discourse JSON | TESTED | 0 fresh in 4 days | Watched; mostly staff roles |
| 9 | Airtable community, Jobs board | Gainsight page | TESTED | 0 in the last 10 days | Watched |
| 10 | Stack Exchange: Software Recommendations | Official API (CC BY-SA) | TESTED | 11 (12 months) → 0 / 2 problems (ETL migration, form-filling) | Asks for software, not providers; reply only with a genuine answer |
| 11 | Bluesky | Official AppView API | TESTED (filters fixed) | 420 posts (14 days) → 0 / ~2 weak problems; 81 passed the filter (FP 79) | Dominated by vendors; 7-day pilot continues |
| 12 | GitHub issues ("willing / happy to pay") | Official REST search | TESTED | 149 → 0 / 0 | Mostly founders' willingness-to-pay surveys and vendor outreach |
| 13 | Hacker News (stories and comments) | Official Algolia API | TESTED | 200 → 0 / 0 (job ads, CVs, discussion) | Also 0 in Nov's freelancer thread |
| 14 | Lemmy (lemmy.world federation) | Official API | TESTED | 78 → 0 / 0 (news, reposted Reddit content) | Not worth repeating |
| 15 | Stack Exchange: Web Apps, Money, Freelancing | Official API | TESTED | 18 → 0 / 0 | Consumer questions |
| 16 | Mastodon hashtags | Official API | TESTED | 120 → 0 / 0 | Promotion |
| 17 | Invoice Ninja forum | Discourse JSON | TESTED | 25 → 0 / 0 (no hiring category) | |
| 18 | Baserow, NocoDB, Fibery communities | Discourse JSON | TESTED | 36 → 0 / 0 | Product support only |
| 19 | Ghost forum (Marketplace) | Discourse JSON | TESTED | 50 → 0 / 0 | Publishers; occasional paid theme work |
| 20 | Mautic forum | Discourse JSON | TESTED | 22 → 0 / 0 | |
| 21 | Wappler community, Jobs | Discourse JSON | TESTED | 8 → 0 / 0 | |
| 22 | Coda community | — | BLOCKED by environment policy | NOT TESTED | Host refused by the network proxy |
| 23 | Adalo, Dolibarr, Kimai forums | — | NOT TESTED | Connection or TLS errors at test time | Retry |
| 24 | Reddit (r/smallbusiness, r/Entrepreneur, r/Bookkeeping, r/msp, r/ecommerce…) | Official Data API with Reddit's written commercial approval | NOT TESTED | Needs owner application. Claude's search refuses reddit.com. | Probably the richest source of owner requests |
| 25 | Facebook groups (small business, landlords, e-commerce, local business) | Owner's own account and memberships (manual) | NOT TESTED | No API (Groups API retired 2024) | Manual; notification e-mails could feed intake |
| 26 | LinkedIn posts | Owner's account / Sales Navigator alerts (manual) | NOT TESTED | No third-party post search | Manual |
| 27 | Threads | Official keyword-search API after Meta App Review | NOT TESTED | Needs a Meta developer app and review | Free |
| 28 | YouTube comments on automation / Xero / Zapier tutorials | Official Data API (free key) | NOT TESTED | Needs a free Google API key from the owner | Comments often say "can someone set this up for me" |
| 29 | Disqus-powered blogs | Disqus API (free key, account) | NOT TESTED | Needs a Disqus account and API key | |
| 30 | WordPress blog comments (accounting, CRM, property, retail tutorials) | WP REST API `/wp-json/wp/v2/comments` on each blog, where robots permit | NOT TESTED | Each blog host must be allowed separately; target list needed | Good for historical problem signals |
| 31 | X | Official API (pay per read) | NOT TESTED | Paid; needs approval | |
| 32 | Instagram | Hashtag search after App Review (30 a week) | NOT TESTED | Low expected yield | |
| 33 | Indie Hackers | — | BLOCKED (403 to automated requests) | NOT TESTED | |
| 34 | UK Business Forums | — | BLOCKED (bot challenge) | NOT TESTED | High-value UK owners; manual only |
| 35 | Zapier community, Hire a Pro | — | BLOCKED ("Access Denied") | NOT TESTED | Manual only |
| 36 | HubSpot community | — | BLOCKED (403) | NOT TESTED | |
| 37 | Xero Central / QuickBooks Community | Search snippets only | NOT TESTED | Platform communities without an open API | |
| 38 | AccountingWEB Any Answers (UK) | Search snippets only | NOT TESTED | Accountants discussing practice automation | Partner channel |
| 39 | Property118 / LandlordZone / Property Tribes (UK) | Search snippets only | NOT TESTED | Landlords with admin problems | |
| 40 | Amazon / Etsy seller forums | Search snippets only | NOT TESTED | Sellers with stock and order problems | |
| 41 | Quora | — | NOT TESTED | No API; terms forbid scraping | |
| 42 | Product Hunt discussions | Official GraphQL API (free token) | NOT TESTED | Needs a token | Founders, rarely buyers |
| 43 | Google Workspace / Apps Script community | Search snippets | NOT TESTED | | |
| 44 | Microsoft Power Platform community | Search snippets | NOT TESTED | Owners stuck with Power Automate | |
| 45 | Odoo forum | Odoo website (check robots) | NOT TESTED | ERP users like ERPNext's | Next to test |
| 46 | WooCommerce / WordPress.org support forums | bbPress (robots permit) | NOT TESTED | The rules forbid hiring requests; problems only | |
| 47 | Local chamber-of-commerce and BNI member boards | Membership | NOT TESTED | Manual / networking | |
| 48 | Discord / Slack communities (no-code, e-commerce, founders) | Membership; the platforms forbid scraping | NOT TESTED | Manual | |
| 49 | Gumtree / Craigslist "services wanted" | Site terms forbid scraping | NOT TESTED | Manual | |
| 50 | Older Discourse threads (Make, n8n, Bubble, Frappe) still unanswered | Same Discourse JSON, older pages | TESTED partly | Historical signals only; need fresh confirmation | |

## What the pilot shows
- **Where buyers actually appear:** niche communities attached to a specific business tool, such as Frappe/ERPNext, n8n and Make. There, a business that has already chosen a platform asks for an implementer. These produce few posts, but they're real and often directly contactable. UAE and KSA businesses show up on ERPNext.
- **Where they don't:** general social and tech venues (Bluesky, Hacker News, Lemmy, Mastodon, GitHub). These are dominated by vendors, job seekers and discussion.
- **Not yet tested:** the highest-potential owner communities (Reddit, Facebook groups, LinkedIn, UK Business Forums) need owner accounts, approvals or manual work. They're NOT TESTED, not zero.

## Next permitted sources to test
Odoo forum, older pages of the ERPNext and Shopify boards (historical signals), and a targeted list of WordPress tutorial blogs with open comment APIs. YouTube comments follow once a free API key exists.
