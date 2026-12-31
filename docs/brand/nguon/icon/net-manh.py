import asyncio
import os
import pathlib

from PIL import Image
from playwright.async_api import async_playwright

OUT = pathlib.Path(__file__).resolve().parents[4] / "packages/mobile/assets/icons"
SIDE = 144


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.environ.get("CHROME"))
        page = await browser.new_page(viewport={"width": SIDE, "height": SIDE}, device_scale_factor=4)
        for source in sorted((OUT / "svg").glob("*.svg")):
            name = source.stem
            target = OUT / "filled" / f"{name[:-3]}.png" if name.endswith("-on") else OUT / f"{name}.png"
            drawing = source.read_text().replace("<svg ", f'<svg width="{SIDE}" height="{SIDE}" ', 1)
            await page.set_content(f"<style>*{{margin:0}}svg{{display:block}}</style>{drawing}")
            await page.screenshot(path=target, omit_background=True)
            alpha = Image.open(target).convert("RGBA").getchannel("A").resize((SIDE, SIDE), Image.BOX)
            Image.merge("LA", (Image.new("L", alpha.size, 0), alpha)).save(target, optimize=True)
        await browser.close()


asyncio.run(main())
