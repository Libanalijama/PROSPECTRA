# PROSPECTRA

A local-first macOS workspace for discovering companies, reviewing published business contacts and exporting a shortlist with sources.

## Open the Mac app

Extract the release ZIP and double-click **PROSPECTRA.app** on an Apple Silicon Mac. The app includes Python and SQLite. The local build uses an ad hoc signature. Apple Developer ID signing and notarization are required for the intended wider customer distribution.

From source, run `./Start\ PROSPECTRA.command` on a Mac with Python 3.10 or later. The source launcher opens the local app in your browser. Run `python3 app.py --port 0` to use a free port.

1. Choose **Open demo** in Discover. The synthetic directory stages Northline Studios.
2. Choose **Open project**, open Northline Studios, and accept the directory finding. The source link opens an offline copy.
3. In the company drawer choose **Scan website**. Accept the company inbox and office number. Review Rowan Vale’s named work email and the team’s published roles.
4. Save the company or person to the shortlist. Quit and reopen the app, choose **Open demo**, then choose **Export** on the shortlist. The CSV includes source URLs, observed dates, evidence fields and dated role claims.

For live research, choose **Company website**, the **UK source guide**, a permitted trade directory, or the optional **UK register**. The guide is a small starting set. In **Directory**, **Use the animation directory** searches the public AnimStudios.org dataset for company names, sites and locations. Attribution travels with staged records. [AnimStudios.org and its dataset licence](https://animstudios.org/)

## Research leads from a product brief

In **Discover → Lead research**, describe what you sell, optionally specify a location, and choose your discovery source and website budget. Research can check up to 300 candidate sites. Broader web runs use bigger result batches and alternate buyer terms, services and regions such as UK cities when the location is UK-wide. The project saves each batch so you can open **View results so far** and export as the search runs. The website budget is the maximum attempted. Findings with a source-backed email or phone enter the outreach list. If the web provider stops early, the project retains the partial results and reports why.

Open **Search options** for a more specific industry, buyer role or buying signal, a permitted trade directory or a different planner. **Buyer profile** in the job panel shows the search criteria. To use your Firecrawl account quota, enter its API key in **Search options** for that run or set `PROSPECTRA_FIRECRAWL_API_KEY` in the environment. The app passes the key to Firecrawl's HTTPS search endpoint and omits it from projects, backups and logs. UK guide and directory searches use their own candidate sources. [Firecrawl Search](https://docs.firecrawl.dev/features/search)

**On this Mac** is the default planner. On compatible Macs it uses Apple Intelligence to suggest search phrases and role synonyms. Supported marketing-platform briefs also have a built-in buyer profile. If the local model is unavailable, other briefs may need explicit criteria. Firecrawl receives the general market terms and geography needed for web discovery. Fit points come from source evidence. Editorial and tutorial pages do not establish buyer fit. Entered location and sector require supporting evidence.

To use your existing ChatGPT sign-in, install a current Codex CLI and run `codex login` if `codex login status` shows you're signed out. Reopen PROSPECTRA and choose **Discovery source → Web search with Codex** to use its live search. This sends market keywords and public domains already checked in that run. PROSPECTRA reads the resulting company sites to verify fit and contact evidence. Separately, choose **Search options → Research planner → Codex CLI via ChatGPT** if you want Codex to interpret the full product brief. The job panel reports the planner used. Saved contacts and the workspace database stay on the Mac. [Codex CLI](https://developers.openai.com/codex/cli) · [Using Codex with a ChatGPT plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)

Firecrawl web discovery uses Firecrawl Cloud. The app can call the search API directly without Firecrawl Local. The optional CLI adds a supplemental local page reader. The Mac app checks company fit, recognises published UK and North American company phone formats and preserves each source. [Firecrawl Local](https://docs.firecrawl.dev/quickstarts/firecrawl-local)

## Find decision-makers

Lead research finds named people for every company that fits your brief, using free public sources:

- **Company websites** for team pages and published work emails and numbers.
- **Companies House** for the active directors of the registered company. The register name must match the company's web address, so a shared trading name never pulls in another company's directors. Set `PROSPECTRA_COMPANIES_HOUSE_KEY` to use the official API instead of the public register pages.
- **Deep web search** through your Codex sign-in, for founders, directors and heads of marketing or sales, plus any work email or business number, including mobiles, published for business contact. A name, email or number is kept only when it appears in a returned search result. Personal social media, people-search sites and contact-data vendors are never used.

**Read each website with AI** (on by default when Codex CLI is signed in) sends the text of pages PROSPECTRA already read, up to about 9,000 characters per company with team and about pages first, to Codex in batches of four. It fetches nothing new. Codex decides whether each company fits the brief and lists the staff named on its pages. A company the keyword check rejected is accepted only when Codex quotes a sentence, found word for word on that company's pages, for every required criterion; a location quote must name the place you asked for. A staff name and job title count only when both appear on the cited page, and clients, testimonial authors and people at other companies are excluded. Matches found this way show **AI page review** in the fit mode and in the run summary. If Codex fails, the run continues with the keyword check alone.

When a named person has no published work email, PROSPECTRA predicts one from the company's own address pattern and asks the company's mail server whether the mailbox exists. No message is sent. **Verified** means the server confirmed that mailbox and rejected a made-up one. **Company pattern** follows a published colleague's address. **Best guess** uses the most common UK formats. A domain that accepts every address cannot confirm a mailbox.

Projects open on **People to contact**. The outreach CSV lists the person, predicted or published email, its confidence, mobile and direct numbers, and the source of each. Screen UK numbers against the TPS and CTPS registers before any marketing call; the `tps_status` column marks them as not checked.

## Firecrawl Local

The built-in reader works immediately. To enable the free optional reader, install Firecrawl Local independently with `cargo install --locked firecrawl-local --version 0.1.1`. The Mac app recognises the standard Cargo and Homebrew locations. A standalone binary can also live in `~/Library/Application Support/PROSPECTRA/Tools/firecrawl-local`. Source users can point `PROSPECTRA_FIRECRAWL_BIN` at an absolute executable path. Reopen the app and choose **Built-in + Firecrawl Local** when scanning a company website.

PROSPECTRA checks the URL and its robots and published access rules before running Firecrawl on a page. A combined scan allows up to five built-in page reads and three supplemental reads. For reading pages, the subprocess uses public-only mode and disables Firecrawl Cloud. PROSPECTRA passes the approved public URL and reads the returned markup locally. If the second reader fails, the built-in evidence is available. The binary is separate from the Mac release. [Firecrawl Local documentation](https://docs.firecrawl.dev/quickstarts/firecrawl-local) · [Firecrawl repository licence](https://github.com/firecrawl/firecrawl/blob/main/LICENSE)

## Open a search project

Every completed search or website scan opens as its own project. Lead research uses the buyer profile and location to create a short title, such as **UK Marketing Agencies · CRM & Funnels**. You can enter a custom project name before searching or rename it afterward. Use **Projects** to return to previous searches. **Earlier findings** holds records created before run history was available.

Lead research and website scans open on **Outreach leads**. Company emails and office numbers have a business source. A named lead needs a source for the role and a published work email or direct phone tied to the person. **Research only** contains findings such as a decision-maker without a direct route, an enquiry form or an organisation with no published phone or email. The project table shows a source for each email or phone where one is available. Open **Review** for additional observations and enquiry forms, and use **Research contacts** for a focused website scan. Accept a finding to add it to your lead workspace. Accepted results remain in their original project.

Use **Download outreach CSV** for one row per contactable company or named contact, with phone, email and their sources up front. The `company_phone_offices` column pairs office labels with their numbers. The export marks pending and accepted rows and excludes rejected findings and suppressed contact values. Choose **Research only** or **All findings** to download the full research CSV. Both files are UTF-8 and work in Excel or Numbers. Shortlist export is available separately.

## Your workspace

The Mac app keeps the private workspace and demo in separate SQLite files under `~/Library/Application Support/PROSPECTRA/`. It uses a local loopback connection and a per-launch session. Use **Settings** to download a local JSON backup, restore it, or suppress contact values across searches, imports and exports. The legacy prototype JSON backup can be staged for review.

Export an Excel sheet to UTF-8 CSV before importing. The first row should contain the field names. The import recognises columns from the PROSPECTRA Working leads sheet and the pilot’s `lead_results.csv` and `source_evidence.csv`. Preview potential duplicates and restrictions before staging. Existing restrictions apply at import and export. Bare supplied direct numbers are retained as unconfirmed. Public collection can record source association and date. Deliverability and permission to use a value remain separate fields.

The optional Companies House connector takes its REST API key in the current form or from `PROSPECTRA_COMPANIES_HOUSE_KEY`. It returns legal entities. Confirm the official website before scanning.

## Build and verify

```sh
python3 -m unittest discover -v
node --check web/app.js
scripts/build_mac.sh dist
```

Building the app requires Apple Silicon and Xcode command-line tools with the macOS 26 SDK or later. The script downloads a SHA-256-pinned standalone Python and adds the upstream runtime notices. A previously downloaded copy can be supplied through `PROSPECTRA_PYTHON_ARCHIVE`.

See [Verification](VERIFICATION.md) for live checks and [Architecture](ARCHITECTURE.md) for storage and hosted migration notes.
