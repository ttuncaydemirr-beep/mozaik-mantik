#!/usr/bin/env python3
"""Simge C'den (design/icon-gm1426-c.svg) Android simge dosyalarını üretir.

Üretilenler:
  app/android/app/src/main/res/mipmap-*/ic_launcher_foreground.png   uyarlanır simge ön katman (saydam)
  app/android/app/src/main/res/mipmap-*/ic_launcher_background.png   uyarlanır simge arka katman (firuze geçiş)
  app/android/app/src/main/res/mipmap-*/ic_launcher_monochrome.png   tek renk (Android 13+ temalı simge)
  app/android/app/src/main/res/mipmap-*/ic_launcher.png, ic_launcher_round.png   eski Android (7.x) simgeleri
  design/icon-c-foreground.svg, icon-c-background.svg, icon-c-monochrome.svg   düzenlenebilir kaynaklar
  design/play-store-icon-512.png   Play mağaza simgesi (512x512, saydamsız)
  design/icon-c-onizleme.png       maske ve boyut önizlemesi

Güvenli alan: uyarlanır simgede 108 dp tuvalin ortasındaki 66 dp çaplı daire. Ön katmandaki
her görünür piksel bu dairenin içinde kalacak şekilde ölçeklenir ve betik bunu ölçerek doğrular.
Çalıştırma: python3 design/_tools/build_icon_c.py   (gerekenler: rsvg-convert, Pillow, numpy)
"""
import io
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "design"
RES = ROOT / "app/android/app/src/main/res"
SRC = DESIGN / "icon-gm1426-c.svg"

DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
SAFE_DP = 66.0      # güvenli daire çapı
CANVAS_DP = 108.0   # uyarlanır simge tuvali
SAFE_MARGIN = 0.97  # dairenin %97'sine kadar kullan (kenarda pay)


def render(svg_text, size):
    png = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)],
                         input=svg_text.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


svg = SRC.read_text(encoding="utf-8")
head, rest = svg.split("</defs>", 1)
defs = head[head.index("<defs>"):] + "</defs>"
open_tag = head[:head.index("<defs>")]
open_tag = re.sub(r"<title>.*?</title>", "", open_tag)
bg_rect = '<rect width="512" height="512" fill="url(#g)"/>'
assert bg_rect in rest, "arka plan dikdörtgeni bulunamadı"
content = rest.replace(bg_rect, "", 1).rsplit("</svg>", 1)[0]


def wrap(body):
    return f"{open_tag}{defs}{body}</svg>"


# 1) İçeriğin ölçüsü (özgün ölçekte, arka plansız)
base = np.asarray(render(wrap(content), 512))[:, :, 3]
ys, xs = np.nonzero(base > 24)
cx, cy = (xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2
r0 = np.sqrt((xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2).max()
safe_r = SAFE_DP / 2 / CANVAS_DP * 512 * SAFE_MARGIN
k = safe_r / r0
fg_body = f'<g transform="translate(256 256) scale({k:.5f}) translate({-cx:.2f} {-cy:.2f})">{content}</g>'
fg_svg = wrap(fg_body)
bg_svg = wrap(bg_rect)

# 2) Tek renk: çini zeminleri dolu, lale boşluk; gölge, kenar ışığı ve koyu yuva kalkar
mono = content
mono = re.sub(r'<rect [^>]*fill="#062C2A"[^>]*/>', "", mono)          # gölgeler
mono = re.sub(r'<rect [^>]*fill="#C9B391"[^>]*/>', "", mono)          # çini kalınlığı
mono = re.sub(r'<rect [^>]*fill="#0A3835"[^>]*/>', "", mono)          # koyu yuva
mono = re.sub(r'<rect [^>]*stroke="#fff"[^>]*/>', "", mono)           # kenar ışığı
mono = mono.replace('stroke="#6FD0C8"', 'stroke="#FFFFFF"').replace('opacity=".9"', "")
mono = mono.replace('fill="url(#s)"', 'fill="#FFFFFF"')
for c in ("#3FA56B", "#2F8F5B", "#E8604C", "#F59C84", "#C93A2C", "#8E1B16", "#FFE3C2"):
    mono = mono.replace(f'fill="{c}"', 'fill="#000000"').replace(f'stroke="{c}"', 'stroke="#000000"')
mono_svg = wrap(f'<g transform="translate(256 256) scale({k:.5f}) translate({-cx:.2f} {-cy:.2f})">{mono}</g>')


def to_mono(img):
    a = np.asarray(img).astype(np.float32)
    lum = (0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]) / 255.0
    alpha = (a[:, :, 3] / 255.0) * lum
    out = np.zeros_like(a)
    out[:, :, :3] = 255
    out[:, :, 3] = np.clip(alpha * 255 + 0.5, 0, 255)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def mask(size, shape):
    ss = 4
    m = Image.new("L", (size * ss, size * ss), 0)
    d = ImageDraw.Draw(m)
    if shape == "circle":
        d.ellipse([0, 0, size * ss - 1, size * ss - 1], fill=255)
    elif shape == "squircle":
        d.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], radius=int(size * ss * 0.32), fill=255)
    else:  # rounded square
        d.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], radius=int(size * ss * 0.18), fill=255)
    return m.resize((size, size), Image.LANCZOS)


def adaptive(size, shape, fg=None, bg=None):
    """Başlatıcının göreceği hali: 108 dp tuvalin ortadaki 72 dp'si, maskeyle."""
    full = int(round(size * CANVAS_DP / 72))
    bg = bg or render(bg_svg, full)
    fg = fg or render(fg_svg, full)
    comp = Image.alpha_composite(bg, fg)
    off = (full - size) // 2
    comp = comp.crop((off, off, off + size, off + size))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(comp, (0, 0), mask(size, shape))
    return out


# 3) Güvenli alan doğrulaması (en büyük boyutta)
check = np.asarray(render(fg_svg, 1080))[:, :, 3]
ys, xs = np.nonzero(check > 24)
rmax_dp = np.sqrt((xs + 0.5 - 540) ** 2 + (ys + 0.5 - 540) ** 2).max() / 1080 * CANVAS_DP
print(f"ölçek k={k:.4f}; en uzak görünür piksel merkezden {rmax_dp:.2f} dp (sınır {SAFE_DP / 2:.1f} dp)")
if rmax_dp > SAFE_DP / 2:
    sys.exit("HATA: ön katman güvenli alanın dışına taşıyor")

# 4) Dosyalar
(DESIGN / "icon-c-foreground.svg").write_text(fg_svg, encoding="utf-8")
(DESIGN / "icon-c-background.svg").write_text(bg_svg, encoding="utf-8")
(DESIGN / "icon-c-monochrome.svg").write_text(mono_svg, encoding="utf-8")

for name, d in DENSITIES.items():
    folder = RES / f"mipmap-{name}"
    folder.mkdir(parents=True, exist_ok=True)
    px = int(round(CANVAS_DP * d))
    render(fg_svg, px).save(folder / "ic_launcher_foreground.png")
    render(bg_svg, px).convert("RGB").save(folder / "ic_launcher_background.png")
    to_mono(render(mono_svg, px)).save(folder / "ic_launcher_monochrome.png")
    legacy = int(round(48 * d))
    adaptive(legacy, "rounded").save(folder / "ic_launcher.png")
    adaptive(legacy, "circle").save(folder / "ic_launcher_round.png")

anydpi = RES / "mipmap-anydpi-v26"
anydpi.mkdir(parents=True, exist_ok=True)
xml = """<?xml version="1.0" encoding="utf-8"?>
<!-- Simge C (CEO kararı, GM-1716). Kaynak: design/icon-gm1426-c.svg; üretim: design/_tools/build_icon_c.py -->
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@mipmap/ic_launcher_background" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
    <monochrome android:drawable="@mipmap/ic_launcher_monochrome" />
</adaptive-icon>
"""
(anydpi / "ic_launcher.xml").write_text(xml, encoding="utf-8")
(anydpi / "ic_launcher_round.xml").write_text(xml, encoding="utf-8")

# Play mağaza simgesi: onaylanan C kompozisyonu, tam alan, saydamsız
render(svg, 512).convert("RGB").save(DESIGN / "play-store-icon-512.png")

# 5) Önizleme sayfası
S = 192
cells = [("Daire", adaptive(S, "circle")), ("Yuvarlak köşe", adaptive(S, "squircle")),
         ("Eski Android", adaptive(S, "rounded"))]
tint_bg, tint_fg = (0xE6, 0xF2, 0xEF, 255), (0x0F, 0x4C, 0x49, 255)
m = to_mono(render(mono_svg, int(S * CANVAS_DP / 72)))
off = (m.width - S) // 2
m = m.crop((off, off, off + S, off + S))
themed = Image.new("RGBA", (S, S), tint_bg)
themed.paste(Image.new("RGBA", (S, S), tint_fg), (0, 0), m)
tm = Image.new("RGBA", (S, S), (0, 0, 0, 0))
tm.paste(themed, (0, 0), mask(S, "circle"))
cells.append(("Tek renk (temalı)", tm))
small = adaptive(48, "circle")
cells.append(("48 px", small))

W = 40 + len(cells) * (S + 40)
sheet = Image.new("RGB", (W, S + 110), (250, 247, 240))
draw = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype(str(DESIGN / "fonts" / "Onest-VF.ttf"), 20)
except OSError:
    font = ImageFont.load_default()
x = 40
for label, im in cells:
    y = 30 + (S - im.height) // 2
    sheet.paste(im, (x + (S - im.width) // 2, y), im)
    draw.text((x, S + 55), label, fill=(40, 40, 40), font=font)
    x += S + 40
sheet.save(DESIGN / "icon-c-onizleme.png")
print("tamam")
