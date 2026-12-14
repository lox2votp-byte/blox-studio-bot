"""Generate the two beds the films use, from noise, so nothing is licensed.

    python scripts/gen_sfx.py            # writes sfx/hum.mp3 and sfx/wind.mp3

Both are plain noise shaped by a filter: hum is low room tone, wind is band-passed noise
with a slow swell so it breathes instead of hissing. They are generated rather than
downloaded because every free library wants an attribution or forbids commercial use.
The seeds are fixed, so the same command always writes the same file.
"""
import subprocess
import sys
from pathlib import Path

SFX = Path(__file__).resolve().parent.parent / "sfx"

BEDS = {
    # name: (noise source, filter chain, what it is)
    "hum.mp3": ("anoisesrc=color=brown:duration=30:sample_rate=48000:seed=7:amplitude=0.85",
                "highpass=f=32,lowpass=f=170",
                "low room tone for interiors"),
    "wind.mp3": ("anoisesrc=color=pink:duration=30:sample_rate=48000:seed=11:amplitude=0.85",
                 "highpass=f=140,lowpass=f=1700,tremolo=f=0.11:d=0.85",
                 "windy coast and open ground"),
}


def main():
    SFX.mkdir(parents=True, exist_ok=True)
    for name, (src, chain, what) in BEDS.items():
        out = SFX / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src,
                        "-af", chain, "-c:a", "libmp3lame", "-b:a", "128k", str(out)],
                       check=True)
        print("%-10s %6d bytes  %s" % (name, out.stat().st_size, what))
    return 0


if __name__ == "__main__":
    sys.exit(main())
