"""Send the finished film back to the chat."""
import logging
from pathlib import Path

from . import style, checks, config

log = logging.getLogger(__name__)

CAPTION_LIMIT = 1024


def caption(job, result):
    meta = result["meta"]
    m = meta.get("measured", {})
    facts = "%.1f ثانية · 1080×1920 · %.1f ميغا · أدنى سطوع %.1f" % (
        m.get("seconds") or result["seconds"],
        m.get("mb") or 0.0,
        m.get("min_luma") or 0.0,
    )
    head = style.delivery(meta["title"], meta["description"], meta["hashtags"],
                          m.get("seconds") or result["seconds"]) + "\n" + facts
    if len(head) > CAPTION_LIMIT:
        head = head[: CAPTION_LIMIT - 3].rstrip() + "..."
    return head


async def send_site_film(bot, chat_id, video):
    """A film made on the site: upload it, nothing more.

    The site pulls it back by file id, so it only has to exist in Telegram. No notes,
    no balance line, no person-facing caption: a site film is watched on the site.
    """
    video = Path(video)
    size_mb = video.stat().st_size / (1024 * 1024)
    if size_mb > config.MAX_VIDEO_MB:
        small = video.with_name(video.stem + "_tg.mp4")
        checks.shrink(video, small, config.MAX_VIDEO_MB)
        video = small
    with open(video, "rb") as fh:
        return await bot.send_video(
            chat_id=int(chat_id), video=fh, supports_streaming=True,
            caption="فيلم جاهز من الموقع",
            width=1080, height=1920,
        )


async def send_result(bot, job, result):
    if not result.get("video"):
        sheet = result.get("sheet")
        if sheet and Path(sheet).exists():
            with open(sheet, "rb") as fh:
                await bot.send_photo(
                    chat_id=job["chat_id"], photo=fh,
                    caption="لقطة من كل مشهد. الرندر الحقيقي يتوقف هنا في وضع الاختبار.",
                )
        return
    video = Path(result["video"])
    size_mb = video.stat().st_size / (1024 * 1024)
    if size_mb > config.MAX_VIDEO_MB:
        small = video.with_name(video.stem + "_tg.mp4")
        checks.shrink(video, small, config.MAX_VIDEO_MB)
        video = small
    with open(video, "rb") as fh:
        sent = await bot.send_video(
            chat_id=job["chat_id"],
            video=fh,
            caption=caption(job, result),
            supports_streaming=True,
            width=1080,
            height=1920,
        )
    sheet = result.get("sheet")
    if sheet and Path(sheet).exists():
        with open(sheet, "rb") as fh:
            await bot.send_photo(
                chat_id=job["chat_id"],
                photo=fh,
                caption="لقطة من كل مشهد. إن أردت تغيير لقطة، اذكر رقمها.",
            )
    return sent
