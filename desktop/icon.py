from PIL import Image, ImageDraw

im = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(im)
d.rounded_rectangle((0, 0, 255, 255), 58, fill="#161524")
for x, y, c in [(42, 93, "#7251ff"), (88, 56, "#c6baff")]:
    d.rounded_rectangle((x, y, x + 126, y + 110), 50, outline=c, width=26)
im.save(
    "desktop/icons/icon.ico", sizes=[(i, i) for i in [16, 24, 32, 48, 64, 128, 256]]
)
im.save("desktop/icons/icon.png")
