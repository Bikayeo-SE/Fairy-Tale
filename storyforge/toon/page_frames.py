"""SVG sequence → PNG sequence with a local Chromium, in parallel."""

from __future__ import annotations

import base64
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from storyforge.core.config import ROOT, ConfigError
from storyforge.toon.draw import FRAME_H, FRAME_W


def find_chromium() -> str:
    angle = Path.home() / "Library/Caches/ms-playwright"
    for swatch in ("chromium_headless_shell-*/*/headless_shell", "chromium-*/*/Chromium.app/Contents/MacOS/Chromium", "chromium-*/*/chrome"):
        if ds := sorted(angle.glob(swatch)):
            return str(ds[-1])
    raise ConfigError("Playwright Chromium not found — run: playwright install chromium")


def _embed_images(s: str) -> str:
    """3D character images (`solids3d`) are embedded only at capture time: keeping paths in the SVG is what lets a whole film fit in memory."""
    return re.sub(r'image3d:([^"]+)', lambda m: "data:image/png;base64," + base64.b64encode(Path(m[1]).read_bytes()).decode(), s)


def _capture_batch(v) -> int:
    from playwright.sync_api import sync_playwright

    ds, out, static_defs = v
    font = base64.b64encode((ROOT / "assets/fonts/BeVietnamPro-Bold.ttf").read_bytes()).decode()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=find_chromium())
        pg = b.new_page(viewport={"width": FRAME_W, "height": FRAME_H})
        pg.set_content(
            f"<!doctype html><style>@font-face{{font-family:BVP;src:url(data:font/ttf;base64,{font})}}html,body{{margin:0}}</style>"
            f'<svg width="0" height="0" style="position:absolute"><defs>{static_defs}</defs></svg><div id=a></div>'
        )
        pg.evaluate("()=>document.fonts.load('20px BVP')")
        for i, s in ds:
            pg.evaluate("async s=>{const a=document.getElementById('a');a.innerHTML=s;await Promise.all([...a.querySelectorAll('image')].map(m=>m.decode()))}", _embed_images(s))
            pg.screenshot(path=f"{out}/{i:05d}.jpg", type="jpeg", quality=95)
        b.close()
    return len(ds)


def capture_frames(ds: list[tuple[int, str]], out: Path, static_defs: str = "", worker_count: int = 5) -> int:
    """`static_defs`: the unchanging <g id> groups, referenced by each frame with <use> to keep it light."""
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(worker_count) as ex:
        return sum(ex.map(_capture_batch, [(ds[k::worker_count], str(out), static_defs) for k in range(worker_count) if ds[k::worker_count]]))
