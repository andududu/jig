"""The button 471 in the other colours Adafruit sells: its pages give all of them the same weight, switch, text and drawing (read on 1 January 2027).
python -m engine.props._button_colours writes their folders from 471's."""
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent / "button_adafruit_471"
COLOURS = {"473": ("red", "[0.84, 0.20, 0.18]"), "475": ("green", "[0.16, 0.62, 0.30]"), "476": ("blue", "[0.13, 0.38, 0.82]")}


def sheet(number):
    """product.toml of one colour: the clear one's, with its own number, page and colour."""
    colour, rgb = COLOURS[number]
    text = (HERE / "product.toml").read_text()

    def put(old, new):
        nonlocal text
        assert text.count(old) >= 1, old
        text = text.replace(old, new, 1)
    put('product = "Translucent arcade button, clear"', f'product = "Translucent arcade button, {colour}"')
    put('part_number = "471"', f'part_number = "{number}"')
    put('page = "https://www.adafruit.com/product/471"', f'page = "https://www.adafruit.com/product/{number}"')
    put('source = "Adafruit product 471, Technical Details and Adafruit CAD Parts"', f'source = "Adafruit product {number}, Technical Details; the shape from Adafruit CAD Parts, product 471"')
    put('source_url = "https://www.adafruit.com/product/471"', f'source_url = "https://www.adafruit.com/product/{number}"')
    put('date = "2026-12-30"', 'date = "2027-01-01"')
    put('built = "the maker\'s own file"', 'built = "the maker\'s own file for the clear one"')
    put("derived = [\n", f'derived = [\n  "Adafruit has a CAD file for the clear button (471) only. The {colour} one has the same weight, switch and drawing on its page, so it gets the same shape.",\n')
    text = re.sub(r"colour = \[0\.38, 0\.77, 0\.86\]", f"colour = {rgb}", text)
    return text


if __name__ == "__main__":
    for number in COLOURS:
        folder = HERE.parent / f"button_adafruit_{number}"
        folder.mkdir(exist_ok=True)
        (folder / "product.toml").write_text(sheet(number))
        for name in ("shape.npz", "LICENSE.txt"):
            shutil.copyfile(HERE / name, folder / name)
