"""Rend la vidéo promotionnelle SAH-IA OCR.

    python render.py --stills 3,20,40      # images de contrôle (PNG) aux secondes données
    python render.py                       # vidéo complète -> SAH-IA_OCR_promo.mp4 (+ .srt)
"""
import argparse, json, pathlib, subprocess, sys
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"; OUT.mkdir(exist_ok=True)
FPS, SR = 25, 48000
LEAD_FIRST, LEAD, TAIL, END_HOLD = 0.8, 0.45, 0.55, 1.2


def duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))


def timeline():
    cfg = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
    t, scenes = 0.0, []
    for i, s in enumerate(cfg["scenes"]):
        mp3 = ROOT / "audio" / f"{s['id']}.mp3"
        d = duration(mp3)
        lead = LEAD_FIRST if i == 0 else LEAD
        last = i == len(cfg["scenes"]) - 1
        end = t + lead + d + (END_HOLD if last else TAIL)
        words = json.loads((ROOT / "audio" / f"{s['id']}.json").read_text(encoding="utf-8"))
        scenes.append({"id": s["id"], "start": round(t, 3), "end": round(end, 3), "voice": lead, "voice_abs": t + lead,
                       "audio": str(mp3), "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in words]})
        t = end
    return {"scenes": scenes, "total": round(t, 3)}


def open_page(p, tl):
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    page.add_init_script("window.TIMELINE = " + json.dumps({"scenes": [{k: s[k] for k in ("id", "start", "end", "voice", "words")} for s in tl["scenes"]], "total": tl["total"]}))
    page.goto((ROOT / "promo.html").as_uri(), wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(500)
    fonts = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight)")
    unresolved = page.evaluate("window.UNRESOLVED")
    print("polices chargées :", sorted(set(fonts)))
    if unresolved:
        print("REPÈRES NON TROUVÉS :", unresolved)
    return browser, page


def decode(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32)


def music(total, lift_at):
    """Nappe chaleureuse (la mineur) + pulsation légère à partir de la révélation du produit."""
    n = int(total * SR); t = np.arange(n) / SR
    out = np.zeros(n, dtype=np.float64)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [[45, 57, 60, 64], [41, 57, 60, 65], [48, 55, 60, 64], [43, 55, 59, 62]]  # Am F C G
    bar = 4.0
    for k in range(int(total / bar) + 2):
        c = chords[k % 4]; s0 = k * bar
        i0, i1 = int(max(0, s0 - 0.6) * SR), min(n, int((s0 + bar + 0.8) * SR))
        if i0 >= n: break
        tt = t[i0:i1] - s0
        env = np.clip((tt + 0.6) / 1.2, 0, 1) * np.clip((bar + 0.8 - tt) / 1.4, 0, 1)
        for m in c:
            f = hz(m)
            v = np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 1.003 * tt + 1) + 0.18 * np.sin(2 * np.pi * 2 * f * tt)
            out[i0:i1] += 0.05 * env * v
    # pulsation : arpège « pluck » en croches + kick doux, à 100 BPM
    beat = 60 / 100
    j = 0
    while True:
        s0 = lift_at + j * beat / 2
        if s0 > total - 2.5: break
        c = chords[int(s0 / bar) % 4]
        f = hz(c[1 + (j % 3)] + 12)
        i0 = int(s0 * SR); i1 = min(n, i0 + int(0.5 * SR)); tt = t[i0:i1] - s0
        out[i0:i1] += 0.035 * np.exp(-tt * 9) * np.sin(2 * np.pi * f * tt)
        if j % 2 == 0:
            ph = 2 * np.pi * (50 * tt + (120 - 50) / 18 * (1 - np.exp(-18 * tt)))
            out[i0:i1] += 0.16 * np.exp(-tt * 11) * np.sin(ph)
        j += 1
    fade = np.clip((total - t) / 3.0, 0, 1) * np.clip(t / 1.5, 0, 1)
    intro = 0.6 + 0.4 * np.clip((t - lift_at + 1) / 1.5, 0, 1)
    return out * fade * intro


def build_audio(tl):
    total = tl["total"]; n = int(total * SR)
    voice = np.zeros(n)
    for s in tl["scenes"]:
        v = decode(s["audio"]); i0 = int(s["voice_abs"] * SR)
        voice[i0:i0 + len(v)] += v[: max(0, n - i0)]
    s2 = next(s for s in tl["scenes"] if s["id"] == "s2_marque")
    lift = s2["voice_abs"] + next(w["start"] for w in s2["words"] if w["text"].lower().startswith("découvrez")) - 0.1
    mus = music(total, lift)
    # ducking : la musique baisse sous la voix
    env = np.convolve(np.abs(voice), np.ones(int(0.25 * SR)) / int(0.25 * SR), mode="same")
    env = env / (env.max() + 1e-9)
    gain = 1 - 0.6 * np.clip(env * 4, 0, 1)
    mix = 1.0 * voice + 0.55 * mus * gain
    mix = mix / (np.abs(mix).max() + 1e-9) * 0.9
    wav = OUT / "mix.wav"
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes()
    import wave
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    return wav


def write_srt(tl):
    def ts(x):
        h, r = divmod(x, 3600); m, s = divmod(r, 60)
        return f"{int(h):02}:{int(m):02}:{int(s):02},{int(round((s % 1) * 1000)) % 1000:03}"
    import re
    norm = lambda x: re.sub(r"[^\w]", "", x.lower())
    texts = {s["id"]: s["texte"] for s in json.loads((ROOT / "script.json").read_text(encoding="utf-8"))["scenes"]}
    # le texte affiché garde la ponctuation et l'adresse e-mail écrite normalement
    shown = {"s9_conclusion": lambda t: t.replace("contact, arobase, sahaza tiret group, point com", "contact@sahaza-group.com")}
    cues = []
    for s in tl["scenes"]:
        words, j, timed = s["words"], 0, []
        for tok in texts[s["id"]].split():
            target, start, end, acc = norm(tok), None, None, ""
            while j < len(words) and (not target or len(acc) < len(target)):
                start = words[j]["start"] if start is None else start
                end = words[j]["end"]; acc += norm(words[j]["text"]); j += 1
                if not target: break
            if start is None:
                start = end = timed[-1][2] if timed else 0
            timed.append((tok, start, end))
        chunk = []
        for k, (tok, a, b) in enumerate(timed):
            chunk.append((tok, a, b))
            text = " ".join(c[0] for c in chunk)
            nxt = timed[k + 1][0] if k + 1 < len(timed) else ""
            if k + 1 == len(timed) or tok.endswith((".", "?", "!", "…", ":")) or len(text) + len(nxt) > 42:
                cues.append([s["voice_abs"] + chunk[0][1], s["voice_abs"] + chunk[-1][2] + 0.2, text]); chunk = []
        if s["id"] in shown:
            for c in cues[-4:]:
                c[2] = c[2].replace("contact, arobase, sahaza tiret group, point com.", "contact@sahaza-group.com")
    for a, b in zip(cues, cues[1:]):
        a[1] = min(a[1], b[0] - 0.04)
    # recoller l'adresse si elle a été coupée entre deux sous-titres
    full = " ".join(c[2] for c in cues[-3:])
    if "contact," in full and "contact@" not in full:
        tail = cues[-3:]
        merged = shown["s9_conclusion"](" ".join(c[2] for c in tail))
        idx = merged.find("contact@")
        cues[-3:] = [[tail[0][0], tail[1][0] - 0.04, merged[:idx].strip()], [tail[1][0], tail[-1][1], merged[idx:].strip()]] if idx > 0 else [[tail[0][0], tail[-1][1], merged]]
    srt = "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))
    (ROOT / "SAH-IA_OCR_promo.srt").write_text(srt, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stills"); args = ap.parse_args()
    tl = timeline()
    (OUT / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"durée totale : {tl['total']:.1f} s")
    with sync_playwright() as p:
        browser, page = open_page(p, tl)
        if args.stills:
            for x in args.stills.split(","):
                page.evaluate(f"render({float(x)})")
                page.screenshot(path=str(OUT / f"still_{float(x):06.2f}.png"))
            browser.close(); return
        frames = int(tl["total"] * FPS)
        silent = OUT / "video.mp4"
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(silent)],
                              stdin=subprocess.PIPE)
        for i in range(frames):
            page.evaluate(f"render({i / FPS})")
            ff.stdin.write(page.screenshot(type="jpeg", quality=93))
            if i % 250 == 0:
                print(f"  image {i}/{frames}", flush=True)
        ff.stdin.close(); ff.wait(); browser.close()
    wav = build_audio(tl)
    # pas de sous-titres : retirés à la demande (le lecteur chargeait le .srt automatiquement)
    final = ROOT / "SAH-IA_OCR_promo.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                           "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
                           "-shortest", "-movflags", "+faststart", str(final)])
    print("OK ->", final, f"({duration(final):.1f} s)")


if __name__ == "__main__":
    sys.exit(main())
