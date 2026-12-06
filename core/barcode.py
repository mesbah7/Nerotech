"""Code 128 barcode as inline SVG (no external libraries, works offline)."""

# Element widths (bar, space, bar, ...) for symbols 0..106; 106 is the stop symbol.
PATTERNS = (
    "212222",     "222122",     "222221",     "121223",     "121322",     "131222",     "122213",     "122312",
    "132212",     "221213",     "221312",     "231212",     "112232",     "122132",     "122231",     "113222",
    "123122",     "123221",     "223211",     "221132",     "221231",     "213212",     "223112",     "312131",
    "311222",     "321122",     "321221",     "312212",     "322112",     "322211",     "212123",     "212321",
    "232121",     "111323",     "131123",     "131321",     "112313",     "132113",     "132311",     "211313",
    "231113",     "231311",     "112133",     "112331",     "132131",     "113123",     "113321",     "133121",
    "313121",     "211331",     "231131",     "213113",     "213311",     "213131",     "311123",     "311321",
    "331121",     "312113",     "312311",     "332111",     "314111",     "221411",     "431111",     "111224",
    "111422",     "121124",     "121421",     "141122",     "141221",     "112214",     "112412",     "122114",
    "122411",     "142112",     "142211",     "241211",     "221114",     "413111",     "241112",     "134111",
    "111242",     "121142",     "121241",     "114212",     "124112",     "124211",     "411212",     "421112",
    "421211",     "212141",     "214121",     "412121",     "111143",     "111341",     "131141",     "114113",
    "114311",     "411113",     "411311",     "113141",     "114131",     "311141",     "411131",     "211412",
    "211214",     "211232",     "2331112",
)
START_B, START_C = 104, 105
QUIET = 10  # quiet zone, in modules, on each side


def encode_values(text):
    """Symbol values (start, data, checksum, stop) or None if the text can't be encoded."""
    if not text or any(not 32 <= ord(ch) <= 126 for ch in text):
        return None
    if text.isdigit() and len(text) >= 4 and len(text) % 2 == 0:
        start, data = START_C, [int(text[i:i + 2]) for i in range(0, len(text), 2)]
    else:
        start, data = START_B, [ord(ch) - 32 for ch in text]
    checksum = (start + sum(v * i for i, v in enumerate(data, 1))) % 103
    return [start, *data, checksum, 106]


def barcode_svg(text, height_mm=10.0, max_width_mm=44.0, module_mm=0.33):
    """SVG markup for `text`, or None. Only numbers are written into the markup."""
    values = encode_values(text)
    if values is None:
        return None
    widths = [int(d) for v in values for d in PATTERNS[v]]
    total = sum(widths) + 2 * QUIET
    width_mm = min(max_width_mm, total * module_mm)
    bars, x = [], QUIET
    for i, w in enumerate(widths):
        if i % 2 == 0:  # even elements are bars
            bars.append(f'<rect x="{x}" y="0" width="{w}" height="1"/>')
        x += w
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} 1" preserveAspectRatio="none" '
            f'style="width:{width_mm:.2f}mm;height:{height_mm:.2f}mm" fill="#000" shape-rendering="crispEdges" '
            f'role="img" aria-label="barcode">{"".join(bars)}</svg>')
