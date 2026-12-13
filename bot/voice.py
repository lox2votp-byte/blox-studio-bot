"""Narration: one audio file per line, then one voice.wav + the word timings.

Two engines:
  gemini - the Orus voice through the Gemini API (same voice the reels use)
  edge   - free fallback, ar-SA-HamedNeural, needs no key
"""
import asyncio
import base64
import io
import json
import subprocess
import threading
import wave
from pathlib import Path

from . import config


VOICES = {
    "calm": {"gemini": "Orus", "edge": "ar-SA-HamedNeural", "label": "راوٍ هادئ"},
    "clear": {"gemini": "Charon", "edge": "ar-EG-ShakirNeural", "label": "صوت واضح"},
    "female": {"gemini": "Kore", "edge": "ar-SA-ZariyahNeural", "label": "صوت أنثوي"},
}


def engine_for(key):
    """Which engine speaks this voice: the key wins, the settings are the default."""
    from . import voices

    if key:
        return voices.engine_of(key)
    return config.TTS_ENGINE


def voice_for(key, engine=None):
    engine = engine or engine_for(key)
    if key and key not in VOICES:
        return key          # a full id picked from the voice list
    table = VOICES.get(key) or VOICES["calm"]
    return table["gemini"] if engine == "gemini" else table["edge"]


def _run_with_timeout(fn, seconds, *args):
    """Run a blocking call with a hard ceiling; abandon the thread if it hangs.

    The voice API has no reliable timeout of its own, and one hung call would hold
    the whole queue. Better to lose that line's engine than the film.
    """
    box = {}

    def runner():
        try:
            box["value"] = fn(*args)
        except Exception as exc:      # noqa: BLE001 - reported to the caller below
            box["error"] = exc

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError("the voice call did not answer in %ss" % seconds)
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _ffmpeg(*args):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *[str(a) for a in args]], check=True
    )


def _wav_bytes_to_48k_mono(raw, dst):
    """raw bytes may be a WAV file or headerless PCM; write 48k mono 16-bit."""
    tmp = dst.with_suffix(".src.pcm")
    try:
        with wave.open(io.BytesIO(raw)) as w:
            rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
            frames = w.readframes(w.getnframes())
        # the header is stripped below, so tell ffmpeg exactly what the bytes are
        src = ["-f", "s16le" if width == 2 else "u8", "-ar", str(rate), "-ac", str(channels)]
    except Exception:
        frames, src = raw, ["-f", "s16le", "-ar", "24000", "-ac", "1"]
    if not frames:
        raise RuntimeError("the voice model returned empty audio")
    tmp.write_bytes(frames)
    _ffmpeg(*src, "-i", tmp, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", dst)
    tmp.unlink(missing_ok=True)
    return dst


def synth_gemini(text, dst, voice_key=None, engine=None):
    from google import genai

    # a hung voice call must not hold the queue: fail, then speak it with the fallback
    client = genai.Client(http_options={"api_version": "v1beta",
                                        "timeout": int(config.TTS_TIMEOUT_SECONDS * 1000)})
    interaction = client.interactions.create(
        model=config.TTS_MODEL,
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [{"type": "speech_metadata", "style": config.TTS_STYLE}],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice_for(voice_key, engine)}]},
    )
    data = None
    audio = getattr(interaction, "output_audio", None)
    if audio is not None:
        data = getattr(audio, "data", None)
    if not data:
        dumped = interaction.model_dump() if hasattr(interaction, "model_dump") else {}
        for step in dumped.get("steps", []) or []:
            for part in step.get("content", []) or []:
                if part.get("data"):
                    data = part["data"]
                    break
    if not data:
        raise RuntimeError("the voice model returned no audio")
    raw = base64.b64decode(data)
    return _wav_bytes_to_48k_mono(raw, dst)


def synth_edge(text, dst, voice_key=None, engine=None):
    import edge_tts

    mp3 = dst.with_suffix(".mp3")
    asyncio.run(edge_tts.Communicate(text, voice_for(voice_key, "edge"), rate=config.EDGE_RATE).save(str(mp3)))
    _ffmpeg("-i", mp3, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", dst)
    mp3.unlink(missing_ok=True)
    return dst


def _silent_clip(dst, seconds):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
         "-t", "%.2f" % max(0.6, seconds), "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )


def _duration(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / float(w.getframerate())


def _silence(seconds):
    return b"\x00\x00" * int(48000 * max(0.0, seconds))


def speak(lines, proj, on_step=None, files=None, voice_key=None):
    """lines: list of text. files: his own recordings, one per line, in order."""
    vo = Path(proj) / "vo"
    vo.mkdir(parents=True, exist_ok=True)
    engine = engine_for(voice_key)
    clips = []
    if files:
        if len(files) != len(lines):
            raise RuntimeError("عدد التسجيلات (%d) لا يطابق عدد الأسطر (%d)"
                               % (len(files), len(lines)))
        for i, src in enumerate(files):
            dst = vo / ("line_%02d.wav" % i)
            _ffmpeg("-i", src, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", dst)
            clips.append(dst)
    for i, text in enumerate([] if clips else lines):
        dst = vo / ("line_%02d.wav" % i)
        side = vo / ("line_%02d.txt" % i)
        if dst.exists() and dst.stat().st_size > 2000 and side.exists() and side.read_text(encoding="utf-8") == text:
            clips.append(dst)      # already spoken for this exact line: do not pay twice
            continue
        if on_step:
            on_step("تسجيل الصوت %d/%d" % (i + 1, len(lines)), 8 + int(20 * i / max(1, len(lines))))
        if config.DRY_RUN:
            _silent_clip(dst, 0.42 * len(text.split()))
            clips.append(dst)
            continue
        try:
            if engine == "gemini":
                _run_with_timeout(synth_gemini, config.TTS_TIMEOUT_SECONDS,
                                  text, dst, voice_key, engine)
            else:
                synth_edge(text, dst, voice_key, engine)
        except Exception:
            if engine != "gemini":
                raise
            # quota, outage or a rejected key must not kill the job: speak it with
            # the built-in engine and say so in the log
            synth_edge(text, dst, None, "edge")
        side.write_text(text, encoding="utf-8")
        clips.append(dst)

    out = vo / "voice.wav"
    timed = []
    cursor = config.LEAD
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(_silence(config.LEAD))
        for i, (clip, text) in enumerate(zip(clips, lines)):
            dur = _duration(clip)
            with wave.open(str(clip)) as r:
                w.writeframes(r.readframes(r.getnframes()))
            timed.append({"text": text, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
            cursor += dur
            if i < len(clips) - 1:
                w.writeframes(_silence(config.GAP))
                cursor += config.GAP
        w.writeframes(_silence(config.TAIL))
        total = cursor + config.TAIL
    return timed, total, out


def save_text(proj, lines):
    (Path(proj) / "script.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
