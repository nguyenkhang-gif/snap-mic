# Sinh 3 phương án icon (SVG 1024) + tấm so sánh sheet.svg
def tile(bg, body):
    return f'<rect x="100" y="100" width="824" height="824" rx="186" fill="{bg}"/>{body}'

def chevron(x, y, d, color, w=44):
    return f'<path d="M{x-70} {y} L{x} {y+d} L{x+70} {y}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'

icons = {
    # A: hai đầu ngón kẹp lại, mũi tên lên/xuống
    "a-pinch": tile("#1C1B19",
        '<g stroke="#F4EFE6" stroke-width="120" stroke-linecap="round" fill="none">'
        '<path d="M250 372 Q390 392 462 478"/><path d="M250 652 Q390 632 462 546"/></g>'
        '<circle cx="486" cy="512" r="58" fill="#E8733D"/>'
        + chevron(704, 402, -88, "#E8733D") + chevron(704, 622, 88, "#E8733D")),
    # B: khung xương bàn tay giống lúc nhận diện
    "b-skeleton": tile("#F4EFE6",
        '<g stroke="#1C1B19" stroke-width="34" stroke-linecap="round" stroke-linejoin="round" fill="none">'
        '<path d="M392 790 L300 650 L318 520 L470 420"/><path d="M392 790 L430 560 L560 330 L500 392"/></g>'
        '<g fill="#1C1B19"><circle cx="392" cy="790" r="42"/><circle cx="300" cy="650" r="34"/><circle cx="318" cy="520" r="34"/>'
        '<circle cx="430" cy="560" r="34"/><circle cx="560" cy="330" r="34"/></g>'
        '<circle cx="486" cy="412" r="66" fill="#E8733D"/>'
        + chevron(726, 450, -80, "#1C1B19", 40) + chevron(726, 610, 80, "#1C1B19", 40)),
    # C: thanh cuộn được kẹp ở giữa
    "c-thumb": tile("#2F6B55",
        '<rect x="442" y="210" width="140" height="604" rx="70" fill="#24523F"/>'
        '<rect x="442" y="392" width="140" height="240" rx="70" fill="#F4EFE6"/>'
        '<circle cx="360" cy="512" r="74" fill="#F2B84B"/><circle cx="664" cy="512" r="74" fill="#F2B84B"/>'
        + chevron(512, 312, -52, "#F4EFE6", 34) + chevron(512, 712, 52, "#F4EFE6", 34)),
}
svg = lambda w, h, b: f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{b}</svg>'
sheet = '<rect width="1500" height="700" fill="#9A9A96"/>'
for i, (name, body) in enumerate(icons.items()):
    open(f"{name}.svg", "w").write(svg(1024, 1024, body))
    x = i * 500
    sheet += f'<g transform="translate({x+20} 0) scale(0.45)">{body}</g>'
    sheet += f'<g transform="translate({x+150} 480) scale(0.125)">{body}</g><g transform="translate({x+310} 512) scale(0.0625)">{body}</g>'
    sheet += f'<text x="{x+250}" y="660" font-family="Helvetica" font-size="48" text-anchor="middle" fill="#111">{"ABC"[i]}</text>'
open("sheet.svg", "w").write(svg(1500, 700, sheet))
