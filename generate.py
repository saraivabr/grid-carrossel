"""
Grid de Carrosséis para Instagram
==================================
Gera 3 posts (grid 3x1) onde cada post é um carrossel com múltiplos slides.
- Slide 1: Capa panorâmica gerada via Gemini (ratio 9:4, cortada em 3 de 3:4)
- Slides 2+: Conteúdo textual gerado via Pillow

Formato final: 1080x1440 (3:4) — máximo espaço no feed do Instagram.

Uso:
    export GEMINI_API_KEY=sua_chave_aqui
    python generate.py --tema recomecar --output ./output
"""

import argparse
import json
import os
import sys
import textwrap
import io
import time
from pathlib import Path

from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

# ─── CONFIG ────────────────────────────────────────────────────

W, H = 1080, 1440  # 3:4 per slide

# Design tokens
BG = (10, 10, 18)
WHITE = (255, 255, 255)
GRAY = (160, 160, 170)
DARK_CARD = (20, 20, 30)

# ─── FONT LOADING ─────────────────────────────────────────────

# Try system fonts in order of preference
FONT_PATHS = {
    "darwin": {
        "condensed_extrabold": ("/System/Library/Fonts/Supplemental/Futura.ttc", 4),
        "bold": ("/System/Library/Fonts/Supplemental/Futura.ttc", 2),
        "condensed_medium": ("/System/Library/Fonts/Supplemental/Futura.ttc", 3),
        "regular": ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
        "condensed_bold": ("/System/Library/Fonts/HelveticaNeue.ttc", 4),
    },
    "linux": {
        "condensed_extrabold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
        "bold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
        "condensed_medium": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
        "regular": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
        "condensed_bold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    },
}

import platform
_os = "darwin" if platform.system() == "Darwin" else "linux"
_fp = FONT_PATHS[_os]


def _font(key, size):
    path, idx = _fp[key]
    return ImageFont.truetype(path, size, index=idx)


FONT_HUGE = _font("condensed_extrabold", 120)
FONT_HERO = _font("condensed_extrabold", 96)
FONT_BIG = _font("condensed_extrabold", 72)
FONT_MED = _font("bold", 56)
FONT_BODY = _font("regular", 44)
FONT_SMALL = _font("regular", 36)
FONT_TAG = _font("condensed_medium", 32)
FONT_ACCENT = _font("condensed_bold", 48)


# ─── DRAWING HELPERS ───────────────────────────────────────────

def new_slide():
    return Image.new('RGB', (W, H), BG)


def draw_text_centered(draw, text, y, font, fill=WHITE, max_width=900):
    lines = []
    for raw_line in text.split('\n'):
        words = raw_line.split()
        current = ""
        for word in words:
            test = f"{current} {word}".strip()
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] > max_width and current:
                lines.append(current)
                current = word
            else:
                current = test
        if current:
            lines.append(current)

    cy = y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(((W - tw) / 2, cy), line, font=font, fill=fill)
        cy += th + 12
    return cy


def draw_gold_line(draw, y, accent, width=600):
    x0 = (W - width) // 2
    draw.rectangle([x0, y, x0 + width, y + 3], fill=accent)


def draw_verse_card(draw, y, text, reference, accent):
    margin, padding = 80, 40
    card_w = W - 2 * margin
    lines = textwrap.wrap(text, width=32)
    line_h = 52
    card_h = padding * 2 + len(lines) * line_h + 50

    draw.rounded_rectangle([margin, y, margin + card_w, y + card_h], radius=20, fill=DARK_CARD)
    draw.rectangle([margin, y + 20, margin + 4, y + card_h - 20], fill=accent)

    ty = y + padding
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=FONT_BODY)
        tw = bbox[2] - bbox[0]
        draw.text(((W - tw) / 2, ty), line, font=FONT_BODY, fill=WHITE)
        ty += line_h

    ty += 10
    bbox = draw.textbbox((0, 0), reference, font=FONT_SMALL)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, ty), reference, font=FONT_SMALL, fill=accent)
    return y + card_h


def draw_tag(draw, y, text, accent):
    bbox = draw.textbbox((0, 0), text, font=FONT_TAG)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = 20, 10
    x0 = (W - tw - 2 * px) // 2
    draw.rounded_rectangle([x0, y, x0 + tw + 2 * px, y + th + 2 * py], radius=12, fill=DARK_CARD)
    draw.text((x0 + px, y + py), text, font=FONT_TAG, fill=accent)
    return y + th + 2 * py + 20


def draw_footer(draw, brand):
    bbox = draw.textbbox((0, 0), brand, font=FONT_TAG)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, H - 80), brand, font=FONT_TAG, fill=GRAY)


# ─── TEMA SYSTEM ───────────────────────────────────────────────

def load_tema(path):
    """Load a tema JSON file"""
    with open(path) as f:
        return json.load(f)


# ─── GEMINI COVER GENERATION ──────────────────────────────────

def generate_cover(tema, ref_photos, api_keys):
    """Generate 9:4 panoramic cover via Gemini, return 3 panels of 3:4"""
    prompt = tema["gemini_prompt"]

    # Load reference photos
    refs = []
    for label, photo_path in ref_photos:
        data = Path(photo_path).read_bytes()
        mime = "image/jpeg" if photo_path.endswith((".jpg", ".jpeg")) else "image/png"
        refs.append((label, types.Part.from_bytes(data=data, mime_type=mime)))

    for idx, key in enumerate(api_keys):
        try:
            print(f"  Gemini key {idx+1}...")
            client = genai.Client(api_key=key)

            contents = [types.Part.from_text(text="Reference photos of the SAME person:")]
            for label, part in refs:
                contents.append(types.Part.from_text(text=f"{label}:"))
                contents.append(part)
            contents.append(types.Part.from_text(text=prompt))

            resp = client.models.generate_content(
                model='gemini-3.1-flash-image-preview',
                contents=contents,
                config=types.GenerateContentConfig(response_modalities=['TEXT', 'IMAGE'])
            )

            for part in resp.candidates[0].content.parts:
                if part.inline_data:
                    img = Image.open(io.BytesIO(part.inline_data.data))
                    w, h = img.size
                    print(f"  Original: {w}x{h} (ratio {w/h:.2f})")

                    # Cut into 3 equal strips, force 3:4 per panel
                    pw = w // 3
                    target_h = int(pw * 4 / 3)

                    panels = []
                    for i in range(3):
                        strip = img.crop((i * pw, 0, (i + 1) * pw, h))
                        if h >= target_h:
                            top = (h - target_h) // 2
                            strip = strip.crop((0, top, pw, top + target_h))
                        else:
                            strip = strip.resize((pw, target_h), Image.LANCZOS)
                        panel = strip.resize((W, H), Image.LANCZOS)
                        panels.append(panel)
                        print(f"  Panel {3-i}: {W}x{H} (3:4)")

                    return img, panels

            print("  No image returned, trying next key...")
        except Exception as e:
            print(f"  Key {idx+1} failed: {e}")
        time.sleep(5)

    return None, None


# ─── SLIDE BUILDERS ────────────────────────────────────────────

def build_slides_from_tema(tema):
    """Build all carousel slides from tema definition"""
    accent = tuple(tema["accent_color"])
    brand = tema.get("brand", "")
    all_posts = {}

    for post_key, post_def in tema["posts"].items():
        slides = []
        for slide_def in post_def["slides"]:
            img = new_slide()
            d = ImageDraw.Draw(img)
            y = 160

            for block in slide_def["blocks"]:
                btype = block["type"]

                if btype == "tag":
                    y = draw_tag(d, y, block["text"], accent)
                    y += block.get("margin", 40)

                elif btype == "heading":
                    color = accent if block.get("accent") else WHITE
                    font = {"huge": FONT_HUGE, "big": FONT_BIG, "med": FONT_MED, "hero": FONT_HERO}[block.get("size", "big")]
                    y = draw_text_centered(d, block["text"], y, font, color)
                    y += block.get("margin", 30)

                elif btype == "body":
                    color = GRAY if block.get("muted") else WHITE
                    y = draw_text_centered(d, block["text"], y, FONT_BODY, color)
                    y += block.get("margin", 30)

                elif btype == "line":
                    draw_gold_line(d, y, accent, block.get("width", 600))
                    y += block.get("margin", 50)

                elif btype == "verse":
                    y = draw_verse_card(d, y, block["text"], block["ref"], accent)
                    y += block.get("margin", 40)

                elif btype == "small":
                    color = GRAY if block.get("muted") else WHITE
                    y = draw_text_centered(d, block["text"], y, FONT_SMALL, color)
                    y += block.get("margin", 20)

            if brand:
                draw_footer(d, brand)
            slides.append(img)

        all_posts[post_key] = slides

    return all_posts


# ─── MAIN ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Grid de Carrosséis para Instagram")
    parser.add_argument("--tema", required=True, help="Path to tema JSON file")
    parser.add_argument("--output", default="./output", help="Output directory")
    parser.add_argument("--refs", nargs="*", help="Reference photos: 'LABEL:path' pairs")
    parser.add_argument("--keys", help="Comma-separated Gemini API keys (or set GEMINI_API_KEYS env)")
    args = parser.parse_args()

    # Load tema
    tema = load_tema(args.tema)
    print(f"Tema: {tema['name']}")
    print(f"Accent: {tema['accent_color']}")

    # Output dir
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    # API keys
    keys = []
    if args.keys:
        keys = args.keys.split(",")
    elif os.environ.get("GEMINI_API_KEYS"):
        keys = os.environ["GEMINI_API_KEYS"].split(",")
    elif os.environ.get("GEMINI_API_KEY"):
        keys = [os.environ["GEMINI_API_KEY"]]

    if not keys:
        print("ERRO: Defina GEMINI_API_KEY ou GEMINI_API_KEYS ou use --keys")
        sys.exit(1)

    # Reference photos
    ref_photos = []
    if args.refs:
        for r in args.refs:
            label, path = r.split(":", 1)
            ref_photos.append((label, path))

    # Step 1: Generate cover
    print(f"\n[1/2] Gerando capa panorâmica via Gemini...")
    original, panels = generate_cover(tema, ref_photos, keys)

    if not panels:
        print("ERRO: Falha ao gerar capa.")
        sys.exit(1)

    # Save original panoramic
    original.save(out / f"{tema['slug']}-original.png")

    # Step 2: Build carousel slides
    print(f"\n[2/2] Gerando slides dos carrosséis...")
    all_posts = build_slides_from_tema(tema)

    # Combine: cover (slide 1) + content slides
    post_map = {"post3": panels[0], "post2": panels[1], "post1": panels[2]}

    for post_key in ["post3", "post2", "post1"]:
        cover = post_map[post_key]
        content_slides = all_posts.get(post_key, [])
        full_carousel = [cover] + content_slides

        print(f"\n  {post_key}: {len(full_carousel)} slides")
        for i, slide in enumerate(full_carousel):
            fname = f"{tema['slug']}-{post_key}-slide{i+1}.png"
            slide.save(out / fname)
            print(f"    {fname}")

    total = sum(1 + len(all_posts.get(k, [])) for k in ["post3", "post2", "post1"])
    print(f"\n{'='*50}")
    print(f"  DONE! {total} slides em {out}/")
    print(f"  Upload: post3 → post2 → post1 (cada como carrossel)")
    print(f"{'='*50}")


if __name__ == '__main__':
    main()
