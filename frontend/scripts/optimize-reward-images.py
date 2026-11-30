"""Rebuild responsive copies without overwriting the original reward artwork."""
from pathlib import Path
from PIL import Image, ImageOps

public = Path(__file__).resolve().parents[1] / 'public'
output = public / 'rewards'
output.mkdir(exist_ok=True)
for filename in ('paper.jpg', 'load20.png', 'drinks.png', 'pen.png', 'snacks.png', '10_pesos.png', 'shore-coin.png'):
    with Image.open(public / filename) as original:
        original = ImageOps.exif_transpose(original).convert('RGBA')
        for size in ((96,) if filename == 'shore-coin.png' else (160, 320, 640)):
            image = original.copy()
            image.thumbnail((size, size), Image.Resampling.LANCZOS)
            target = output / f'{Path(filename).stem}-{size}.webp'
            image.save(target, format='WEBP', quality=88, method=6)
            print(f'{target.name}: {target.stat().st_size} bytes')
