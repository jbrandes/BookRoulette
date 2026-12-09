Book Roulette is a Python/Flask web app that hands you a random free public-domain book from Project Gutenberg. Click a button and you get a surprise book to:

**Try it live: https://bookroulette.onrender.com/** (free hosting, so the first visit after a quiet spell can take about a minute to wake up)


- **Spin & read now**: read it right in the page, with adjustable text size, sepia/light/dark themes and a reading progress bar (each roll gets its own shareable `/read/<id>` link)
- **Plain text**: save it as a plain-text file
- **EPUB**: save it as an EPUB for your e-reader

Random books are picked through the [Gutendex](https://gutendex.com) API, a free JSON index of the Gutenberg catalog, filtered to public-domain English books. If Gutendex is down, the app falls back to choosing a random Gutenberg ebook number and fetching it straight from gutenberg.org.

## Running it

```
pip install -r requirements.txt
flask --app app run           # development
gunicorn app:app              # production
```

Optional environment variables: `GUTENDEX_URL` (point at a self-hosted Gutendex) and `MAX_EBOOK_ID` (upper bound for the fallback picker).
