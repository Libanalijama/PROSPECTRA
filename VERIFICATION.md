# Verification

## Baseline and local workflow

The six original prototype tests passed before implementation. The 29 release checks cover review decisions, competing role and employer claims, duplicate and repeat scans, suppression, unsafe URLs, formula-safe export, SQLite restart, backup restore, Firecrawl Local isolation, Codex fallback, and project CSV scope.

The browser test followed the sample directory to Northline Studios, opened an offline source, accepted the company, scanned the official fixture pages, accepted company routes and a named email, rejected another finding, and shortlisted both accepted records. It stopped and relaunched the local service, confirmed the shortlist persisted, and downloaded a CSV containing the original URLs. It also checked private/demo isolation and a 740-pixel window.

Private input evaluation was read-only and temporary on this Mac. The Working leads sheet previewed 2,868 rows with all existing holds preserved. The aggregate pilot CSV previewed 100 rows. The field-level CSV previewed 72, including nine excluded for prior rejection. These files remain on the Mac.

## Live checks

On 2 December 2026, the built-in scanner reached four of five tested UK company sites. Counts below are unique candidates per company and channel. A company route includes a listed business inbox, office number or contact form.

| Official source | Company inboxes | Company phones | Forms | Named work emails | Direct business phones |
| --- | ---: | ---: | ---: | ---: | ---: |
| [A Productions](https://aproductions.co.uk/contact/) | 1 | 0 | 0 | 0 | 0 |
| [Aspect](https://www.aspectfilmandvideo.co.uk/contact) | 2 | 2 | 1 | 0 | 0 |
| [WONKY Films](https://wonkyfilms.com/contact/) | 0 | 1 | 1 | 0 | 0 |
| [The Rascal Film Company](https://www.rascalfilm.com/contact) | 1 | 0 | 0 | 2 | 0 |
| [Mad Cow Films](https://madcowfilms.co.uk/contact) | — | — | — | — | — |

Mad Cow Films returned HTML when the scanner requested robots.txt, so the scanner stopped there. A manual check of the official contact pages supported the returned company routes and named emails. The site sample was small, and no direct business phone was returned. The counts measure published evidence, with delivery and permission to use unassessed. This earlier build recognised UK phone formats.

The [AnimStudios directory](https://animstudios.org/) returned 40 distinct websites for a United Kingdom query, the release’s result cap. Verify each official website in review before using its contacts.

## Firecrawl Local and lead research

Firecrawl Local 0.1.1 read additional page copies for A Productions, Aspect and The Rascal Film Company on this Mac. Their unique contact counts matched the built-in reader. Mad Cow Films remained blocked before the supplemental reader was called.

For a Bristol animation scheduling brief, the Apple model generated search terms on-device. The research run used the animation directory and official company sites to stage four companies and four role candidates. The four individual roles had public evidence and no individual contact routes in that run. [A Productions](https://aproductions.co.uk/about/) · [Aardman](https://www.aardman.com/) · [Rumpus Animation](https://rumpusanimation.com/) · [Wildseed Studios](https://wildseedstudios.com/)

The packaged browser workflow submitted a product brief, confirmed Apple on-device planning and Firecrawl Local page reads, opened ranked source evidence, and accepted a result into SQLite. The native macOS bundle also launched successfully with the packaged service.

## Buyer fit and repeated observations

A regression test supplies a marketing platform brief with CRM, newsletters and funnels. It verifies that the app infers agency buyers and specific decision-making roles, checks workflow evidence, ignores a general request for any buying signal, and excludes a UK video studio with a marketing-related testimonial.

The live packaged workflow accepted a marketing software brief and a UK location, with industry and roles left blank. It staged Digital FRK, Digital Media Team, UK Marketing Service and AAZZ Agency, with operating evidence on their official sites. The four were company-level opportunities for review. The branded brief used built-in buyer inference. A separate animation software brief verified that the on-device model inferred industries and roles from the product description. A live WONKY Films rescan displayed a single phone route and kept the separate source observations. [Digital FRK](https://digitalfrk.com/) · [Digital Media Team](https://www.digitalmediateam.co.uk/services/email-crm) · [UK Marketing Service](https://ukmarketingservice.com/marketing-automation/) · [AAZZ Agency](https://aazzagency.co.uk/services/digital-marketing-services/marketing-automation) · [WONKY Films](https://wonkyfilms.com/contact/)

## Web discovery and run-specific review

The 1.1.0 keyless Firecrawl CLI run for a public UK marketing software test used three searches, found 45 distinct candidate sites including guide entries, and scanned 20. That run staged 11 companies and two named people. It found three unique company inboxes, one department inbox, seven company phones and 13 form URLs across the matches. Neither of the two named people had an individually attributable email address or direct number in their read pages.

The 1.1.0 review table was checked with synthetic records from two runs and an earlier ungrouped record. Each run and the earlier finding were selectable after restart.

## Projects and Codex CLI in 1.2.0

The signed ARM64 archive was extracted and verified. Its native Mac app opened an isolated SQLite workspace through WebKit. An in-place schema 3 upgrade preserved older search memberships. Two named projects and a group of earlier findings opened as separate tables through the packaged service. The newer project defaulted to published contact routes and exposed the remaining findings under Other findings. An accepted finding stayed in its project after restart, with its sources and review status in the CSV. Separate downloads contained only their selected project’s rows. Renaming persisted after restart, and the layout remained within a 740-pixel window. A separate packaged demo replay verified the shortlist export and private/demo isolation.

The packaged workflow opened an older Fetch & Funnel finding without a contact and ran **Research contacts** before accepting it. The rescan recognised the published US business phone on official pages and included its source URLs in the project CSV. The official contact page lists a Boston address. No email was verified in this scan. [Fetch & Funnel team](https://www.fetchfunnel.com/team/) · [Fetch & Funnel contact](https://www.fetchfunnel.com/contact/)

An authenticated Codex CLI 0.172.0 planning probe used GPT-6.2 Sol. The packaged UI also used the signed-in CLI to create a buyer profile from a synthetic CRM and marketing automation brief. The automated fallback test confirms that failures use the local planner and report the change in the job panel.

In that run, Firecrawl completed three public queries and PROSPECTRA checked 10 of 22 candidate sites. Five companies met the criteria. AAZZ Agency provided a published department inbox and Digital FRK provided a published company phone. The other three remained available as company findings. The run produced no named contacts. [AAZZ Agency](https://aazzagency.co.uk/services/digital-marketing-services/marketing-automation) · [Digital FRK](https://digitalfrk.com/)

## Project titles in 1.2.1

Thirty automated tests passed. The packaged service derived titles from buyer, location and product criteria. An isolated upgrade of an existing SQLite workspace replaced the clipped title, preserved the project membership and exported the same result count. Custom project names still take priority, and the version 4 backup format is supported.

## Office phone labels in 1.2.2

All 32 automated tests passed. An ARM64 build was extracted and signature-checked. In the packaged app, a live website scan with Firecrawl Local read Impression’s contact page, displayed Nottingham, London and Manchester next to their respective office numbers, linked the rows to the official evidence, and exported the mappings in the project CSV. The test suite also checks shortlist export, backup restore and leaving the office blank when the source does not establish the association. [Impression contact page](https://www.impressiondigital.com/get-in-touch/)

## Outreach workflow in 1.3.0

All 36 automated tests passed. They cover testimonial attribution, geographic evidence, company deduplication, named route ownership, project export scope, CSV reimport, and the direct Firecrawl Search API path without the optional CLI.

On an isolated copy of an existing project, the default CSV contained 15 outreach rows. Rich Clicks appeared once through its company inbox, and the four misattributed testimonial rows were excluded from the project and both exports. A fresh scan confirmed the company inbox and excluded the four testimonial roles. Impression’s Nottingham, London and Manchester office labels were verified again. [Rich Clicks](https://www.richclicks.co.uk/) · [Impression](https://www.impressiondigital.com/get-in-touch/)

A packaged run used Codex CLI to plan a UK CRM and marketing automation search. With Firecrawl Local disabled, three cloud queries found 22 candidate sites. Ten were checked. The result contained one outreach lead, AAZZ Agency, and three research findings. The browser workflow reviewed the evidence, accepted and shortlisted the lead, restarted the service, and verified both the project CSV and shortlist exports. A separate synthetic demo covered named contact evidence and private/demo isolation. The ARM64 archive passed signature and extraction checks, and the native app opened an isolated local workspace. [AAZZ Agency](https://aazzagency.co.uk/services/digital-marketing-services/marketing-automation)

## Broad research in 1.4.0

Forty automated tests passed. A simulated broad search checked 300 distinct websites across multiple query batches. Tests also cover geographic query variations, keeping completed results when Firecrawl stops, the account-key request header, and preserving a project’s title and review decisions across checkpoints and a restart.

A live UK social-media-agency search used Codex to plan and Firecrawl to discover public company sites. It saved project results while the scan was still running. The search checked 40 sites and found 12 outreach leads before Firecrawl declined the next keyless search. A direct follow-up returned HTTP 429. An optional account key uses Firecrawl’s supported search endpoint. Authenticated search was verified with a mock request, and no live account credentials were used. [Firecrawl Search](https://docs.firecrawl.dev/features/search)

The packaged app then checked all 88 websites from a licensed UK animation directory search. It recorded 55 outreach leads and 56 research findings. Twelve sites yielded no readable pages. The reviewer opened a checkpoint before the run finished, exported the final results, accepted and shortlisted a lead, restarted the service, and verified the source links in both CSVs. The separate synthetic demo also passed on the packaged build, and the ARM64 archive passed extraction and signature checks. [AnimStudios directory](https://animstudios.org/)

## Codex web discovery in 1.4.1

All 43 automated tests passed. They cover the UK guide fallback when no Firecrawl search completes and reject Codex-suggested sites without matching live search results. The extracted Apple Silicon build passed signature checks. The packaged browser test verified that the job panel identifies partial results and the project identifies their guide source. Choosing Codex retains the brief and location. On an isolated copy of the reported project, AAZZ Agency showed one primary email source in the table and its company email ahead of expandable enquiry forms in Review. The packaged demo still passed company and named contact review, shortlist and CSV export after restart.

A live run used Codex web search on the reported UK CRM and funnels brief without a Firecrawl API key. It checked 100 company sites and found 19 companies with source-backed company or department contact details. Codex discovery found 18 of those companies, and the built-in guide contributed one. The run recorded 12 other findings and verified no direct channels for named people.

## Finder launch and buyer criteria in 1.4.2

Finder supplied a system-only executable path, so the installed npm Codex CLI could not start Node.js. Reproducing the failure and adding the package directories restored the existing ChatGPT login. All 44 automated tests passed, including the Finder executable path and separate source requirements for inferred industry and geography. The extracted Apple Silicon archive passed signature checks.

The packaged service ran under Finder's executable path in an isolated workspace. Codex planned the UK trades brief without a supplied industry and performed 12 live search queries. The app checked 20 sites, found six companies with published outreach routes, and left one other finding for research. The browser opened the sourced outreach table and downloaded its CSV.

## Named decision-makers and AI page review in 1.4.3

All 80 automated tests passed, including the decision-maker and AI page review fixtures. The Apple Silicon archive passed extraction and signature checks. Its bundled Python imported the app, page reviewer, and decision-maker finder. The packaged demo completed contact review and CSV export after restart. An isolated copy of an existing workspace opened with the same projects, review items, and leads.
