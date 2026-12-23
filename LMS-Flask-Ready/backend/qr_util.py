# Pure-Python ISO QR Code SVG generator (no extra pip packages needed)
GF_EXP = [0] * 512
GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    GF_EXP[_i] = _x
    GF_LOG[_x] = _i
    _x = (_x << 1) ^ (0x11D if _x & 0x80 else 0)
for _i in range(255, 512):
    GF_EXP[_i] = GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    return 0 if (a == 0 or b == 0) else GF_EXP[GF_LOG[a] + GF_LOG[b]]


def _rs_encode(data: list, nsym: int) -> list:
    g = [1]
    for i in range(nsym):
        ng = [0] * (len(g) + 1)
        a = GF_EXP[i]
        for j, c in enumerate(g):
            ng[j] ^= c
            ng[j + 1] ^= _gf_mul(c, a)
        g = ng
    res = list(data) + [0] * nsym
    for i in range(len(data)):
        coef = res[i]
        if coef:
            for j in range(1, len(g)):
                res[i + j] ^= _gf_mul(g[j], coef)
    return res[len(data):]


VERSIONS_L = [
    (1, 26, 7, 1, []),
    (2, 44, 10, 1, [6, 18]),
    (3, 70, 15, 1, [6, 22]),
    (4, 100, 20, 1, [6, 26]),
    (5, 134, 26, 1, [6, 30]),
    (6, 172, 18, 2, [6, 34]),
]


def generate_qr_svg(text: str, box_size: int = 4) -> str:
    payload = text.encode("utf-8")
    for ver, total_cw, ecc_cw, blocks, align in VERSIONS_L:
        data_cw = total_cw - ecc_cw * blocks
        if len(payload) <= data_cw - 2:
            break
    else:
        return ""

    bits = [0, 1, 0, 0] + [(len(payload) >> b) & 1 for b in range(7, -1, -1)]
    for byte in payload:
        bits.extend((byte >> b) & 1 for b in range(7, -1, -1))
    bits.extend([0] * min(4, data_cw * 8 - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    cw = [int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    while len(cw) < data_cw:
        cw.append(pad[len(cw) % 2])

    blk_sz = data_cw // blocks
    dblks = [cw[i * blk_sz : (i + 1) * blk_sz] for i in range(blocks)]
    eblks = [_rs_encode(b, ecc_cw) for b in dblks]
    inter = [b[i] for i in range(blk_sz) for b in dblks] + [e[i] for i in range(ecc_cw) for e in eblks]

    size = 17 + 4 * ver
    grid = [[0] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def sm(r, c, v, f=True):
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = 1 if v else 0
            if f:
                func[r][c] = True

    for r0, c0 in [(0, 0), (0, size - 7), (size - 7, 0)]:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                sm(r0 + dr, c0 + dc, 0 <= dr <= 6 and 0 <= dc <= 6 and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)))
    for r in align:
        for c in align:
            if (r, c) not in ((6, 6), (6, size - 7), (size - 7, 6)):
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        sm(r + dr, c + dc, abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0))
    for i in range(8, size - 8):
        if not func[6][i]:
            sm(6, i, i % 2 == 0)
        if not func[i][6]:
            sm(i, 6, i % 2 == 0)
    sm(size - 8, 8, True)
    for i in range(9):
        if not func[8][i]:
            sm(8, i, False)
        if not func[i][8]:
            sm(i, 8, False)
    for i in range(8):
        sm(8, size - 1 - i, False)
        sm(size - 1 - i, 8, False)

    bstream = [(b >> k) & 1 for b in inter for k in range(7, -1, -1)]
    bi, up, col = 0, True, size - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(size - 1, -1, -1) if up else range(size)):
            for dc in (0, -1):
                c = col + dc
                if not func[r][c]:
                    grid[r][c] = bstream[bi] if bi < len(bstream) else 0
                    bi += 1
        up = not up
        col -= 2

    for r in range(size):
        for c in range(size):
            if not func[r][c] and (r + c) % 2 == 0:
                grid[r][c] ^= 1
    fbits = [(0x77C4 >> i) & 1 for i in range(14, -1, -1)]
    tl = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    for idx, (r, c) in enumerate(tl):
        grid[r][c] = fbits[idx]
    for i in range(8):
        grid[8][size - 1 - i] = fbits[14 - i]
    for i in range(7):
        grid[size - 7 + i][8] = fbits[6 - i]

    q = 4
    dim = (size + 2 * q) * box_size
    path_d = "".join(
        f"M{(c+q)*box_size} {(r+q)*box_size}h{box_size}v{box_size}h-{box_size}z"
        for r in range(size)
        for c in range(size)
        if grid[r][c]
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" viewBox="0 0 {dim} {dim}"><rect width="100%" height="100%" fill="#fff"/><path d="{path_d}" fill="#000"/></svg>'