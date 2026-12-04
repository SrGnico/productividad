"""Genera icono.ico para el .exe y el instalador."""
from PIL import Image, ImageDraw

img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, 248, 248), radius=56, fill=(32, 36, 44, 255))
d.ellipse((64, 64, 192, 192), fill=(46, 204, 113, 255))
img.save("icono.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icono.ico generado")
