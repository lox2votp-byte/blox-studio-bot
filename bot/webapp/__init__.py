"""The web front for BLOX STUDIO: a thread inside the bot's own process.

    from .webapp import start
    start(app)          # app is the running telegram Application

It shares the bot's database (points, codes, jobs) and its Telegram token, so the
site is the same product as the bot, not a second one.
"""
import logging
import threading

from .. import config
from . import db, settings, tg

log = logging.getLogger(__name__)

_server = None
_thread = None
_pump = None


def start(app=None, loop=None):
    """Start the HTTP server and the preparation pump. Safe to call once."""
    global _server, _thread, _pump
    if not settings.ENABLED:
        log.info("web: disabled by WEB_ENABLED")
        return None
    from .. import store

    store.init()          # the bot's own tables (jobs, points, codes): one database
    db.init()
    if app is not None:
        tg.attach(app, loop)

    from . import render, routes

    if _pump is None:
        _pump = render.start_pump()

    if _server is not None:
        return _server

    from http.server import ThreadingHTTPServer

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    _server = Server((settings.HOST, settings.PORT), routes.Handler)
    _thread = threading.Thread(target=_server.serve_forever, name="web", daemon=True)
    _thread.start()
    log.info("web: listening on http://%s:%s%s", settings.HOST, settings.PORT,
             (" as " + settings.BASE_URL) if settings.BASE_URL else "")
    return _server


def stop():
    global _server
    if _server is not None:
        try:
            _server.shutdown()
        except Exception:
            pass
        _server = None


def main():
    """Run the site alone, without Telegram: for local work on the pages."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    start(None, None)
    log.info("web: standalone on port %s, root %s", settings.PORT, config.ROOT)
    threading.Event().wait()


if __name__ == "__main__":
    main()
