"""Génère la voix off scène par scène (edge-tts) et les sous-titres mot à mot."""
import asyncio, json, pathlib, sys
import edge_tts

ROOT = pathlib.Path(__file__).parent
cfg = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))

async def one(scene):
    comm = edge_tts.Communicate(scene["texte"], cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"], boundary="WordBoundary")
    out = ROOT / "audio" / f"{scene['id']}.mp3"
    subs = []
    with out.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("SentenceBoundary", "WordBoundary"):
                subs.append({"start": chunk["offset"] / 1e7, "end": (chunk["offset"] + chunk["duration"]) / 1e7, "text": chunk["text"]})
    (ROOT / "audio" / f"{scene['id']}.json").write_text(json.dumps(subs, ensure_ascii=False, indent=1), encoding="utf-8")

async def main():
    ids = sys.argv[1:]
    for s in cfg["scenes"]:
        if not ids or s["id"] in ids:
            await one(s)

asyncio.run(main())
