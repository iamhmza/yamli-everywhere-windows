from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def generate_ico():
    icon_path = Path(__file__).resolve().parent / "assets" / "app.ico"
    sizes = [16, 32, 48, 64, 128, 256]
    images = []

    for size in sizes:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Draw emerald gradient or rounded background
        draw.ellipse((1, 1, size - 2, size - 2), fill=(16, 185, 129, 255))

        # Inner subtle ring
        if size >= 32:
            draw.ellipse((3, 3, size - 4, size - 4), outline=(52, 211, 153, 200), width=max(1, size // 32))

        try:
            font_size = int(size * 0.58)
            font = ImageFont.truetype("segoeui.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()

        text = "ع"
        bbox = draw.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        x = (size - w) / 2 - bbox[0]
        y = (size - h) / 2 - bbox[1]
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
        images.append(img)

    images[-1].save(icon_path, format="ICO", sizes=[(s, s) for s in sizes], append_images=images[:-1])
    print("Generated app.ico at:", icon_path)


if __name__ == "__main__":
    generate_ico()
