# PROSPECTRA

A local-first macOS workspace for discovering companies, reviewing published business contacts and exporting a shortlist with sources.

## Open the Mac app

Extract the release ZIP and double-click **PROSPECTRA.app** on an Apple Silicon Mac. The app includes Python and SQLite. The local build uses an ad hoc signature. Apple Developer ID signing and notarization are required for the intended wider customer distribution.

From source, run `./Start\ PROSPECTRA.command` on a Mac with Python 3.10 or later. The source launcher opens the local app in your browser. Run `python3 app.py --port 0` to use a free port.

1. Choose **Open demo** in Discover. The synthetic directory stages Northline Studios.
2. Choose **Open review queue**, open Northline Studios, and accept the directory finding. The source link opens an offline copy.
3. In the company drawer choose **Scan website**. Accept the company inbox and office number. Review Rowan Vale’s named work email and the team’s published roles.
4. Save the company or person to the shortlist. Quit and reopen the app, choose **Open demo**, then choose **Export** on the shortlist. The CSV includes source URLs, observed dates, evidence fields and dated role claims.

For live research, choose **Company website**, the **UK source guide**, a permitted trade directory, or the optional **UK register**. The guide is a small starting set. In **Directory**, **Use the animation directory** searches the public AnimStudios.org dataset for company names, sites and locations. Attribution travels with staged records. [AnimStudios.org and its dataset licence](https://animstudios.org/)

## Research leads from a product brief

In **Discover → Lead research**, describe what you sell and tell PROSPECTRA where to look. Open **Buyer profile** in the job panel to see the industries, roles and ways of working the agent used to find matches. Add an industry, buyer role or buying signal when you have a more specific target. An optional trade directory broadens the candidate set. Choose a website budget of 10, 20, or 40. With **Web search with Firecrawl**, the agent uses up to three web queries to find official sites, then reads candidate pages with the same source checks as a manual scan. The keyless service can rate-limit searches. The UK guide and permitted directories are available as an alternative.

On a Mac with Apple Intelligence available, the bundled planner uses the on-device Apple model to suggest search phrases and role synonyms. For supported marketing-platform briefs, the built-in buyer profile works even when the on-device model is unavailable. For other briefs, enter explicit criteria if the model is unavailable. The product brief stays on the Mac. Firecrawl receives only the general market terms and geography needed for web discovery. Public website requests and page processing run from the Mac. Fit points indicate which criteria had supporting evidence in the pages read. Explicit location and sector criteria require supporting evidence. Marketing-platform research checks for agencies that publish relevant services such as CRM automation or email campaigns. The review drawer shows each contact route once, with its observations grouped beneath it.

The open-source Firecrawl Local CLI supplies search and supplemental page reads to the app. Its search command uses Firecrawl Cloud. Firecrawl's separate hosted Agent API runs Spark 2. PROSPECTRA handles planning and qualification on the Mac. [Apple on-device model](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel) · [Firecrawl Agent API](https://docs.firecrawl.dev/features/agent)

## Firecrawl Local

The built-in reader works immediately. To enable the free optional reader, install Firecrawl Local independently with `cargo install --locked firecrawl-local --version 0.1.1`. The Mac app recognises the standard Cargo and Homebrew locations. A standalone binary can also live in `~/Library/Application Support/PROSPECTRA/Tools/firecrawl-local`. Source users can point `PROSPECTRA_FIRECRAWL_BIN` at an absolute executable path. Reopen the app and choose **Built-in + Firecrawl Local** when scanning a company website.

PROSPECTRA checks the URL and its robots and published access rules before running Firecrawl on a page. A combined scan allows up to five built-in page reads and three supplemental reads. For reading pages, the subprocess uses public-only mode and disables Firecrawl Cloud. PROSPECTRA passes the approved public URL and reads the returned markup locally. If the second reader fails, the built-in evidence is available. The binary is separate from the Mac release. [Firecrawl Local documentation](https://docs.firecrawl.dev/quickstarts/firecrawl-local) · [Firecrawl repository licence](https://github.com/firecrawl/firecrawl/blob/main/LICENSE)

## Review a research run

The review table opens on the latest run. Use **Search run** to open an older run or the **Earlier findings** from older releases. Use **Show** to select named people or rows with an email or phone. The table displays company and person separately, with labelled contact values and source links. Missing values are blank. Enquiry forms are linked from the Sources column. A new run does not erase earlier work.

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
