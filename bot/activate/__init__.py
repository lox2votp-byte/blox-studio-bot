"""Run the activation bot beside the film bot, in its own thread and its own loop.

Two bots, two tokens, one process: the free box runs one app, so a second process is
a second thing to keep alive. This thread owns its event loop and starts the updater
by hand, which is what avoids the signal handlers `run_polling` wants and cannot get
outside the main thread.
"""
import asyncio
import logging
import threading

from telegram import Update

from ..webapp import db, settings

log = logging.getLogger(__name__)

_thread = None
_state = {"app": None, "loop": None, "stop": None}


def running():
    return _state["app"] is not None


def username():
    app = _state["app"]
    try:
        return app.bot.username
    except Exception:
        return None


def start():
    """Start the activation bot if its token is in the environment."""
    global _thread
    if _thread is not None:
        return _thread
    from . import app as module

    application = module.build()
    if application is None:
        log.info("activation bot: no ACTIVATION_BOT_TOKEN, not started")
        return None

    stop = asyncio.Event()
    _state["app"] = application
    _state["stop"] = stop

    async def serve():
        await application.initialize()
        me = application.bot
        try:
            db.set_setting("activation_bot_username", me.username or "")
            log.info("activation bot up as @%s", me.username)
        except Exception:
            log.debug("could not store the activation bot username", exc_info=True)
        await application.start()
        await application.updater.start_polling(allowed_updates=Update.ALL_TYPES)
        try:
            await stop.wait()
        finally:
            await application.updater.stop()
            await application.stop()
            await application.shutdown()

    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _state["loop"] = loop
        try:
            loop.run_until_complete(serve())
        except Exception:
            log.exception("activation bot stopped")
        finally:
            loop.close()
            _state["app"] = None

    _thread = threading.Thread(target=run, name="activation-bot", daemon=True)
    _thread.start()
    return _thread


def stop():
    stop_event = _state.get("stop")
    loop = _state.get("loop")
    if stop_event is not None and loop is not None:
        loop.call_soon_threadsafe(stop_event.set)


def main():
    """`python -m bot.activate`: the activation bot alone, for local work."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from .. import store

    store.init()
    db.init()
    thread = start()
    if thread is None:
        raise SystemExit("ACTIVATION_BOT_TOKEN is empty")
    thread.join()


if __name__ == "__main__":
    main()
