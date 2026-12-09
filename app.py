"""Book Roulette: click a button, get a random free public-domain book.

Books come from Project Gutenberg. A random book is chosen through the
Gutendex API (https://gutendex.com), a free JSON index of the Gutenberg
catalog. If Gutendex is unreachable, the app falls back to picking a random
Gutenberg ebook number and fetching it straight from gutenberg.org.
"""

import os
import random
import re
import threading

import requests
from flask import Flask, Response, abort, redirect, render_template, send_from_directory

app = Flask(__name__, static_url_path="/static")

# Public address of the site, used for link previews (Open Graph tags), which
# need absolute URLs.
SITE_URL = os.environ.get("SITE_URL", "https://bookroulette.onrender.com").rstrip("/")


@app.context_processor
def _site_url():
    return {"site_url": SITE_URL}

GUTENDEX_URL = os.environ.get("GUTENDEX_URL", "https://gutendex.com/books/")
GUTENBERG_URL = "https://www.gutenberg.org"
PAGE_SIZE = 32  # Gutendex returns 32 books per page
# Highest ebook number used by the fallback picker. Gutenberg passed 75,000
# titles in 2025; nearly every number below this is a real book.
MAX_EBOOK_ID = int(os.environ.get("MAX_EBOOK_ID", "75000"))
TIMEOUT = 20
HEADERS = {"User-Agent": "BookRoulette/2.0 (+https://github.com/jbrandes/BookRoulette)"}

# Only public-domain English books that have a plain-text version.
BOOK_FILTERS = {"copyright": "false", "languages": "en", "mime_type": "text/plain"}


# One shared session keeps connections to Gutendex and Gutenberg open between
# requests, which saves a TLS handshake on every spin.
_session = requests.Session()
_session.headers.update(HEADERS)


def _get(url, **kwargs):
    resp = _session.get(url, timeout=TIMEOUT, **kwargs)
    resp.raise_for_status()
    return resp


def _book_from_gutendex(data):
    authors = ", ".join(a["name"] for a in data.get("authors", [])) or "Unknown author"
    return {"id": data["id"], "title": data["title"], "author": authors}


# Gutendex is free but slow (often several seconds per request), so we never
# make a visitor wait on it if we can help it: books from random catalog pages
# are kept in a small in-memory pool, and the pool is refilled in the
# background before it runs out. The catalog size is cached too.
POOL_LOW_WATER = 16
_pool = []
_pool_lock = threading.Lock()
_refilling = threading.Event()
_catalog_count = None


def _fetch_random_page():
    """Return the books on one random Gutendex catalog page."""
    global _catalog_count
    if _catalog_count is None:
        _catalog_count = _get(GUTENDEX_URL, params=BOOK_FILTERS).json()["count"]
    page = random.randint(1, max(1, -(-_catalog_count // PAGE_SIZE)))
    results = _get(GUTENDEX_URL, params={**BOOK_FILTERS, "page": page}).json()["results"]
    return [_book_from_gutendex(b) for b in results]


def _refill_pool():
    try:
        books = _fetch_random_page()
        with _pool_lock:
            _pool.extend(books)
    except (requests.RequestException, KeyError, ValueError) as exc:
        app.logger.warning("Could not refill book pool from Gutendex: %s", exc)
    finally:
        _refilling.clear()


def _refill_in_background():
    if not _refilling.is_set():
        _refilling.set()
        threading.Thread(target=_refill_pool, daemon=True).start()


def _take_from_pool():
    with _pool_lock:
        book = _pool.pop(random.randrange(len(_pool))) if _pool else None
        low = len(_pool) < POOL_LOW_WATER
    if low:
        _refill_in_background()
    return book


def random_book():
    """Return {'id', 'title', 'author'} for a random public-domain book."""
    book = _take_from_pool()
    if book:
        return book
    # Pool is empty (first spin after a restart): fetch a page right now.
    try:
        books = _fetch_random_page()
        if books:
            random.shuffle(books)
            with _pool_lock:
                _pool.extend(books[1:])
            return books[0]
    except (requests.RequestException, KeyError, ValueError) as exc:
        app.logger.warning("Gutendex unavailable, falling back to gutenberg.org: %s", exc)

    # Fallback: guess random ebook numbers until one has a text file.
    for _ in range(10):
        book_id = random.randint(1, MAX_EBOOK_ID)
        try:
            text = fetch_text(book_id)
        except requests.RequestException:
            continue
        return {"id": book_id, **_metadata_from_text(text)}
    abort(503, "Could not reach Project Gutenberg. Please try again in a minute.")


def text_url(book_id):
    return f"{GUTENBERG_URL}/cache/epub/{book_id}/pg{book_id}.txt"


def epub_url(book_id):
    return f"{GUTENBERG_URL}/ebooks/{book_id}.epub3.images"


def fetch_text(book_id):
    resp = _get(text_url(book_id))
    resp.encoding = "utf-8"
    return resp.text


def _metadata_from_text(text):
    head = text[:5000]
    title = re.search(r"^Title:\s*(.+)$", head, re.M)
    author = re.search(r"^Author:\s*(.+)$", head, re.M)
    return {
        "title": title.group(1).strip() if title else "Untitled",
        "author": author.group(1).strip() if author else "Unknown author",
    }


def strip_headers(text):
    """Remove Project Gutenberg's license header and footer, keeping the book."""
    start = re.search(r"^\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG.*$", text, re.M | re.I)
    end = re.search(r"^\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG.*$", text, re.M | re.I)
    body = text[start.end() if start else 0 : end.start() if end else len(text)]
    return body.strip()


def _filename(book):
    slug = re.sub(r"[^A-Za-z0-9]+", "_", book["title"]).strip("_")[:60] or "book"
    return f"{slug}_{book['id']}"


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(app.root_path, "static"), "favicon.ico", mimetype="image/vnd.microsoft.icon"
    )


@app.route("/download", methods=["POST"])
def download():
    """Download a random book as a plain-text file."""
    book = random_book()
    text = strip_headers(fetch_text(book["id"]))
    return Response(
        text,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_filename(book)}.txt"'},
    )


@app.route("/epub", methods=["POST"])
def epub():
    """Download a random book as an EPUB."""
    book = random_book()
    resp = _get(epub_url(book["id"]))
    return Response(
        resp.content,
        mimetype="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{_filename(book)}.epub"'},
    )


@app.route("/tab", methods=["POST"])
def tab():
    """Read a random book in the browser."""
    book = random_book()
    return redirect(f"/read/{book['id']}", code=303)


@app.route("/read/<int:book_id>")
def read(book_id):
    """Read a specific book in the browser (gives each roll a shareable link)."""
    try:
        text = fetch_text(book_id)
    except requests.RequestException:
        abort(404)
    return render_template(
        "BookRoulette.html",
        book=strip_headers(text),
        epub=epub_url(book_id),
        source=f"{GUTENBERG_URL}/ebooks/{book_id}",
        **_metadata_from_text(text),
    )


# Start filling the pool as soon as the app boots, so the first spin is fast too.
_refill_in_background()

if __name__ == "__main__":
    app.run(debug=True)
