# Verification

## Baseline and local workflow

The six original prototype tests passed before implementation. The 25 release checks cover review decisions, competing role and employer claims, duplicate and repeat scans, suppression, unsafe URLs, formula-safe export, SQLite restart, backup restore, and Firecrawl Local isolation.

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

Mad Cow Films returned HTML when the scanner requested robots.txt, so the scanner stopped there. A manual check of the official contact pages supported the returned company routes and named emails. The site sample was small, and no direct business phone was returned. The counts measure published evidence, with delivery and permission to use unassessed. The scanner is conservative with unclear attributions, and its built-in phone recognition currently focuses on UK formatting.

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

The packaged review table was checked with synthetic records from two runs and an earlier ungrouped record. It showed only the latest run initially, with separate company and person contact cells. The older run and earlier finding were selectable after restart. The table also passed the 740-pixel window check.