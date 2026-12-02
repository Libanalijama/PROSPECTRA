"""Offline, fictional publications used by the same directory and website parsers as live URLs."""
from urllib.parse import urlsplit

DIRECTORY = "https://directory.prospectra.example/members"
SITE = "https://northline-studios.example/"
TEAM = SITE + "team"
CONTACT = SITE + "contact"

PAGES = {
    DIRECTORY: (
        "Independent Production Directory · Sample edition",
        '<h1>Production companies</h1><article><h2><a href="' + SITE + '">Northline Studios</a></h2>'
        '<p>Independent film and television production · Bristol, UK</p></article>',
    ),
    SITE: (
        "Northline Studios",
        '<h1>Northline Studios</h1><p>Independent film and television production in Bristol.</p>'
        '<a href="' + TEAM + '">Meet our team</a> · <a href="' + CONTACT + '">Contact the studio</a>',
    ),
    TEAM: (
        "Our team · Northline Studios",
        '<h1>Our team</h1><article><h2>Rowan Vale</h2><p>Executive Producer</p>'
        '<p>Rowan Vale · <a href="mailto:rowan.vale@northline-studios.example">rowan.vale@northline-studios.example</a></p></article>'
        '<article><h2>Ellis March</h2><p>Creative Director</p></article>',
    ),
    CONTACT: (
        "Contact · Northline Studios",
        '<h1>Contact our Bristol studio</h1><p>General enquiries</p>'
        '<p><a href="mailto:hello@northline-studios.example">hello@northline-studios.example</a></p>'
        '<p>London production office · <a href="tel:+442079460123">020 7946 0123</a></p>',
    ),
}


def document(url):
    entry = PAGES.get(url.rstrip("/") if url.rstrip("/") in PAGES else url)
    if not entry:
        return None
    title, body = entry
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>' + title
            + '</title><body><main>' + body + '</main><hr><small>PROSPECTRA fictional sample publication.'
            + ' Contact details are for demonstration only.</small></body></html>')


def is_fixture(url):
    return urlsplit(url).hostname in {"directory.prospectra.example", "northline-studios.example"}
