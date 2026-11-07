import os

import qrcode
from PIL import Image, ImageDraw, ImageFont

# Your public Vercel address (no slash at the end)
BASE_URL = "https://smart-mtaa-git-main-mercy-maraba.vercel.app"

# USSD code for feature phones (Africa's Talking sandbox code for now)
USSD_CODE = "*384*5742#"

OUTPUT_DIR = "qr_codes"

ASSETS = [
    ("NBI-WTR-KLM01", "Kilimani, Lenana Road Valve"),
    ("NBI-PWR-KLM02", "Kilimani, Dennis Pritt Transformer"),
    ("NBI-WTR-WST01", "Westlands, Woodvale Grove Pipeline"),
    ("NBI-PWR-WST02", "Westlands, Muthithi Road Substation"),
    ("NBI-SAN-CBD01", "CBD, Moi Avenue Public Skip"),
    ("NBI-LGT-CBD02", "CBD, Kenyatta Avenue Streetlight"),
    ("NBI-SWR-KLM03", "Kilimani, Argwings Kodhek Road Manhole"),
    ("NBI-RD-WST03", "Westlands, Waiyaki Way Road Point"),
]

GREEN = (5, 150, 105)
LIGHT_GREEN = (167, 243, 208)
DARK = (31, 41, 55)
GREY = (107, 114, 128)

FONT_PATHS = [
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
]

W, H = 900, 1500
QR_SIZE = 640


def load_font(size, bold=False):
    for path in FONT_PATHS:
        if os.path.exists(path):
            try:
                if path.endswith(".ttc"):
                    return ImageFont.truetype(path, size, index=1 if bold else 0)
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def fit_font(draw, text, max_width, start_size, bold=False):
    size = start_size
    while size > 18:
        font = load_font(size, bold)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return load_font(18, bold)


def centered(draw, text, y, font, fill):
    width = draw.textlength(text, font=font)
    draw.text(((W - width) / 2, y), text, font=font, fill=fill)


def make_card(asset_id, name):
    url = BASE_URL + "/report.html?asset=" + asset_id
    short_code = asset_id.split("-")[2]

    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=12,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_img = qr_img.resize((QR_SIZE, QR_SIZE), Image.NEAREST)

    card = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(card)

    # Header band
    draw.rectangle([0, 0, W, 170], fill=GREEN)
    centered(draw, "Smart-Mtaa", 40, load_font(88, bold=True), "white")

    # Instructions in English and Kiswahili
    centered(draw, "Scan to report", 215, load_font(64, bold=True), DARK)
    centered(draw, "Skani kuripoti", 295, load_font(54, bold=True), GREEN)

    # QR code
    card.paste(qr_img, ((W - QR_SIZE) // 2, 390))

    # Asset details
    name_font = fit_font(draw, name, W - 100, 42, bold=True)
    centered(draw, name, 1070, name_font, DARK)
    centered(draw, asset_id, 1130, load_font(40), GREY)

    # USSD band for feature phones
    draw.rectangle([40, 1200, W - 40, 1405], fill=DARK)
    centered(draw, "No smartphone?  Huna simu janja?", 1218, load_font(36, bold=True), "white")
    centered(draw, "Dial / Piga " + USSD_CODE, 1272, load_font(56, bold=True), LIGHT_GREEN)
    code_line = "Code / Nambari: " + short_code
    code_font = fit_font(draw, code_line, W - 140, 40, bold=True)
    centered(draw, code_line, 1348, code_font, "white")
    safety = "Fire or danger? Call 999 / 112 first.  Moto? Piga 999 / 112."
    safety_font = fit_font(draw, safety, W - 100, 30, bold=True)
    centered(draw, safety, 1432, safety_font, (185, 28, 28))

    # Thin border
    draw.rectangle([8, 8, W - 8, H - 8], outline=(209, 213, 219), width=4)

    return card, url


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for asset_id, name in ASSETS:
        card, url = make_card(asset_id, name)
        path = os.path.join(OUTPUT_DIR, asset_id + ".png")
        card.save(path)
        print("Saved " + path + " -> " + url)


if __name__ == "__main__":
    main()