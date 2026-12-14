"""One render at a time, forever."""
import asyncio
import logging

from . import health, hygiene, remote, style
from . import config, deliver, pipeline, progress, store

log = logging.getLogger(__name__)

TICK = 6
STATUS_EVERY = 25


class Worker:
    def __init__(self, bot):
        self.bot = bot
        self.task = None
        self.current = None

    def start(self):
        store.init()
        requeued = store.requeue_stale()
        if requeued:
            log.info("requeued after restart: %s", requeued)
        self.task = asyncio.create_task(self._loop())

    async def _loop(self):
        while True:
            health.beat()
            job = store.next_queued()
            if not job:
                # an idle runner is when the stock is cheapest to refill
                try:
                    from . import stock as _stock

                    _stock.replenish()
                except Exception:
                    log.debug("replenish skipped", exc_info=True)
                await asyncio.sleep(TICK)
                continue
            try:
                await self._run(job)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("job %s failed", job.get("id"))
                await asyncio.sleep(2)

    async def _ask_approval(self, job, prep):
        """Send the stills with their lines and wait for his go."""
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto

        media = []
        for path, line in zip(prep.get("stills", []), prep.get("lines", [])):
            try:
                with open(path, "rb") as fh:
                    media.append(InputMediaPhoto(fh.read(), caption=line))
            except Exception:
                continue
        sent = []
        if media:
            try:
                sent = await self.bot.send_media_group(chat_id=job["chat_id"], media=media)
            except Exception:
                log.exception("stills could not be sent")
        prep["stills_msgs"] = [m.message_id for m in (sent or [])]
        from . import progress as _progress

        wait = _progress.human_eta(prep.get("estimate"))
        text = style.stills_gate(wait or "ساعة", prep.get("frames", 0))
        note = await self.bot.send_message(
            chat_id=job["chat_id"], text=text,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("ابدأ الرندر", callback_data="go:%d" % job["id"], style="success"),
                InlineKeyboardButton("رجوع للتعديل", callback_data="no:%d" % job["id"], style="danger"),
            ]]),
        )
        store.set_awaiting(job["id"], prep, note_id=note.message_id)

    async def _send_remote(self, job, mode, prep=None):
        """Hand the job to the runner and tell him the honest wait."""
        import json as _json

        times = []
        proj = job.get("out_dir")
        if prep:
            times = prep.get("times") or []
            proj = prep.get("proj") or proj
        elif job.get("prep"):
            try:
                times = (_json.loads(job["prep"]) or {}).get("times") or []
            except Exception:
                times = []
        if not proj:
            # the row was read before this run recorded its folder, so the dict can be
            # stale; the folder is the same one _run just made, never nothing
            proj = str(config.WORK_DIR / ("job-%04d-%s" % (job["id"], job["idea"])))
            log.info("job %s: no project in the job dict, using %s", job["id"], proj)
        hand = dict(job)
        hand["times"] = times
        hand["out_dir"] = proj
        try:
            await remote.start(self.bot, hand, proj, mode)
        except Exception as exc:
            log.exception("dispatch failed for job %s", job["id"])
            store.finish(job["id"], error="تعذّر إرسال الفيلم إلى الخادم: %s" % exc)
            from . import points as _points

            back = _points.refund(dict(job))
            from . import broadcast

            broadcast.film_failed(job["seconds"], back)
            await self.bot.send_message(
                chat_id=job["chat_id"],
                text=style.remote_failed(refunded=_points.word(back) if back else ""))
            # the reason is in the log above; the chat got the Arabic line only
            return
        await self.bot.send_message(chat_id=job["chat_id"], text=remote.eta_text())

    async def _run(self, job):
        self.current = job["id"]
        out_dir = config.WORK_DIR / ("job-%04d-%s" % (job["id"], job["idea"]))
        store.mark_running(job["id"], out_dir)
        store.step(job["id"], "التجهيز", 1)
        opening = progress.progress_text({"percent": 1, "stage": "التجهيز"})
        if job.get("note_id"):
            try:
                await self.bot.edit_message_text(
                    chat_id=job["chat_id"], message_id=job["note_id"], text=opening
                )
                note_id = job["note_id"]
            except Exception:
                note = await self.bot.send_message(chat_id=job["chat_id"], text=opening)
                note_id = note.message_id
        else:
            note = await self.bot.send_message(chat_id=job["chat_id"], text=opening)
            note_id = note.message_id
        loop = asyncio.get_running_loop()
        stop = asyncio.Event()
        state = {"percent": 1, "stage": "التجهيز", "eta": None}
        seen = {"percent": 0}

        async def ticker():
            last = ""
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), timeout=STATUS_EVERY)
                except asyncio.TimeoutError:
                    pass
                if stop.is_set():
                    break
                # the bar never goes backwards, even if a stage reports a lower number
                seen["percent"] = max(seen["percent"], int(state["percent"] or 0))
                text = progress.progress_text(
                    {"percent": seen["percent"], "stage": state["stage"], "eta": state["eta"]}
                )
                if text == last:
                    continue
                last = text
                try:
                    await self.bot.edit_message_text(
                        chat_id=job["chat_id"], message_id=note_id, text=text
                    )
                except Exception:
                    pass

        tick = asyncio.create_task(ticker())

        def notify(text, percent, eta=None):
            store.step(job["id"], text, percent)
            state["stage"], state["percent"], state["eta"] = text, percent, eta

        try:
            is_stock = False
            try:
                from . import stock as _stock

                is_stock = _stock.is_stock_job(job["id"])
            except Exception:
                log.debug("stock check failed for job %s", job["id"], exc_info=True)
            if job.get("phase") == "render" and remote.enabled():
                # the runner draws the frames; nothing is rendered here
                stop.set()
                await tick
                await self._send_remote(job, "film")
                self.current = None
                return
            if job.get("phase") == "render":
                result = await loop.run_in_executor(None, lambda: pipeline.render_job(job, notify))
            else:
                prep = await loop.run_in_executor(
                    None, lambda: pipeline.prepare_job(job, notify, stills=not remote.enabled()))
                if remote.enabled():
                    stop.set()
                    await tick
                    if is_stock:
                        # nobody approves a stock film: one run, film mode, no gate
                        log.info("stock: job %s goes straight to the film", job["id"])
                        await self._send_remote(job, "film", prep)
                    else:
                        await self._send_remote(job, "stills", prep)
                    self.current = None
                    return
                stop.set()
                await tick
                await self._ask_approval(job, prep)
                self.current = None
                return
        except Exception as exc:
            stop.set()
            await tick
            store.finish(job["id"], error=str(exc)[:1500])
            from . import points as _points

            back = _points.refund(dict(job))
            from . import broadcast

            broadcast.film_failed(job["seconds"], back)
            log.exception("job %s failed", job["id"])
            await self.bot.send_message(
                chat_id=job["chat_id"],
                text=style.film_failed(_points.word(back) if back else ""),
            )
            self.current = None
            return

        stop.set()
        await tick
        store.finish(
            job["id"], video=result["video"], sheet=result.get("sheet"), meta=result["meta"]
        )
        try:
            from . import broadcast

            broadcast.film(job["seconds"])
        except Exception:
            log.debug("channel post skipped", exc_info=True)
        try:
            from . import stock as _stock

            if _stock.is_stock_job(job["id"]):
                _stock.add(job, result.get("video") or "")
        except Exception:
            log.warning("could not add job %s to the stock", job["id"], exc_info=True)
        try:
            await deliver.send_result(self.bot, job, result)
            # the film is in the chat now: the progress line has done its job
            await hygiene.drop(self.bot, job["chat_id"], note_id)
            try:
                from . import points as _points

                who = job.get("user_id") or job["chat_id"]
                if not _points.is_owner(who):
                    await self.bot.send_message(
                        chat_id=job["chat_id"],
                        text=style.delivered_note(_points.balance_line(who).split(":", 1)[-1].strip()))
            except Exception:
                log.debug("balance line skipped", exc_info=True)
        except Exception as exc:
            log.exception("delivery failed for job %s", job["id"])
            await self.bot.send_message(
                chat_id=job["chat_id"],
                text="الفيديو جاهز، لكن تعذّر إرساله إلى تيليكرام الآن.\n"
                     "جرّب مرة أخرى بعد قليل.",
            )
        self.current = None
