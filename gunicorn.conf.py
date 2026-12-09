# Gunicorn settings, read automatically when gunicorn starts in this folder.
#
# Fetching a book from Project Gutenberg can take several seconds. With
# gunicorn's default single synchronous worker, one visitor waiting on a book
# blocks everyone else, so the site seems frozen as soon as two people use it.
# Threads let one process serve many visitors at once while they wait, and
# keep a single shared book pool (app.py) within the free plan's 512 MB.
import os

worker_class = "gthread"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "16"))
timeout = 120
bind = "0.0.0.0:" + os.environ.get("PORT", "10000")
