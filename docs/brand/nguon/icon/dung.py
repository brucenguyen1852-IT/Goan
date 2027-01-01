import asyncio
import base64
import functools
import http.server
import io
import os
import pathlib
import sys
import threading

import numpy as np
from PIL import Image, ImageFilter
from playwright.async_api import async_playwright

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[3] / "packages/mobile/assets/icons/3d"
SIDE, SAMPLES = 448, 120
OBJECTS = {
    "house": "home", "steering": "steering", "car": "car", "calendar": "calendar", "pin": "pickup", "place": "map-pin",
    "ticket": "ticket", "shield": "shield", "card": "credit-card", "gift": "gift", "medal": "medal-member", "medals": "medal-silver",
    "medalg": "medal", "medald": "medal-diamond", "carf": "car-front", "carb": "car-rear", "carl": "car-left", "carri": "car-right",
    "clock": "clock", "gauge": "gauge", "seat": "seat", "invite": "user-plus", "chat": "message-circle", "doc": "file-text",
    "search": "search", "star": "star-solid", "wallet": "wallet", "qr": "qr", "warn": "alert-triangle", "camera": "camera", "check": "check-circle",
    "party": "party", "charger": "charger", "bell": "bell", "key": "key",
}
SHRINK = {"steering": 0.84, "clock": 0.9, "gauge": 0.92, "check": 0.9, "qr": 0.92}
LARGE = {"steering", "medal", "medals", "medalg", "medald"}
FLAGS = ["--headless=new", "--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def pixels(url):
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGBA")).astype(float) / 255


def with_shadow(shot, name):
    c = pixels(shot[name])
    floor, empty = pixels(shot[name + "#f"])[..., :3].mean(-1), pixels(shot[name + "#e"])[..., :3].mean(-1)
    alpha = c[..., 3]
    shade = np.where(empty > 0.6, np.clip(1 - floor / np.maximum(empty, 0.05), 0, 1), 0)
    shade[: int(shade.shape[0] * 0.42)] = 0
    soft = Image.fromarray((shade * (alpha < 0.02) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(SIDE / 200))
    under = np.asarray(soft) / 255 * 0.62 * (1 - alpha)
    total = alpha + under
    rgb = (c[..., :3] * alpha[..., None] + np.array([0.03, 0.10, 0.22]) * under[..., None]) / np.maximum(total, 1e-4)[..., None]
    return Image.fromarray((np.clip(np.dstack([rgb, total]), 0, 1) * 255).astype("uint8"))


def export(image, name):
    side = 384 if name in LARGE else 288
    inner = round(side * SHRINK.get(name, 1))
    frame = Image.new("RGBA", (side, side))
    frame.paste(image.resize((inner, inner), Image.LANCZOS), ((side - inner) // 2, (side - inner) // 2))
    pixel = np.asarray(frame).astype(int)
    rgb = np.clip((pixel[..., :3] + 3) // 6 * 6, 0, 255) * (pixel[..., 3:] > 0)
    Image.fromarray(np.dstack([rgb, pixel[..., 3]]).astype("uint8")).save(OUT / f"{OBJECTS[name]}.png", optimize=True)


async def main(names):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=HERE))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.environ.get("CHROME"), headless=False, args=FLAGS)
        page = await browser.new_page(viewport={"width": 800, "height": 800})
        await page.goto(f"http://127.0.0.1:{server.server_port}/xuong.html?n={SIDE}&s={SAMPLES}&i={','.join(names)}")
        await page.wait_for_function("document.title=='done'", timeout=400000)
        problem = await page.evaluate("window.BAD")
        if problem:
            sys.exit(problem)
        shot = await page.evaluate("OUT")
        await browser.close()
    for name in names:
        export(with_shadow(shot, name), name)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(OBJECTS)))
