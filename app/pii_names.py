"""Phát hiện họ tên người Việt bằng luật nhẹ (issue #7).

Không dùng mô hình NER. Bốn luật: (1) từ xưng hô + từ viết hoa, (2) họ phổ biến
+ các từ viết hoa liền sau, (3) từ khóa kiểu "họ và tên:", (4) tên không dấu
viết thường kiểu "nguyen van a". Có danh sách loại trừ địa danh/cụm hay nhầm.
"""

from __future__ import annotations

import re
import unicodedata

from app.types import PIIEntity

_TOKEN = re.compile(r"\w+")

# Họ phổ biến (đã bỏ dấu, viết thường).
SURNAMES = frozenset(
    """
nguyen tran le pham hoang huynh phan vu vo dang bui do ho ngo duong ly dinh
trinh truong luong lam mai ha cao doan dao thai ninh quach
vuong ta diep luu kieu trieu nghiem au
""".split()
)

# Tập con ít gây nhầm, dùng cho luật tên không dấu viết thường.
LOWER_SURNAMES = frozenset(
    """
nguyen tran le pham hoang huynh phan vu vo bui ngo duong dinh trinh truong
luong doan
""".split()
)
MIDDLE_STRONG = frozenset({"van", "thi", "huu", "duc"})
STOP_AFTER = frozenset(
    {
        "la",
        "va",
        "cua",
        "de",
        "da",
        "se",
        "co",
        "khong",
        "o",
        "tai",
        "qua",
        "cho",
        "vao",
        "gui",
        "nop",
        "nhan",
        "dang",
        "vua",
        "xin",
        "can",
        "muon",
    }
)

NOT_NAME_TRIPLES = frozenset({("vuong", "quoc", "anh")})

# Chức danh/vai trò (đã bỏ dấu) đứng trước họ tên. Cần >= 2 từ viết hoa liền sau.
TITLES = frozenset(
    {
        ("khach", "hang"),
        ("giang", "vien"),
        ("ky", "su"),
        ("ky", "su", "truong"),
        ("truong", "phong"),
        ("pho", "phong"),
        ("truong", "nhom"),
        ("truong", "bo", "phan"),
        ("giam", "doc"),
        ("tong", "giam", "doc"),
        ("bac", "si"),
        ("luat", "su"),
        ("tien", "si"),
        ("giao", "su"),
        ("sinh", "vien"),
        ("hoc", "vien"),
        ("nhan", "vien"),
        ("quan", "ly"),
        ("dong", "chi"),
        ("chuyen", "gia"),
        ("chuyen", "gia", "tu", "van"),
    }
)
# Từ đầu của cụm viết hoa cho thấy đó là tên tổ chức/đơn vị, không phải người.
ORG_FIRST = frozenset(
    {
        "phong",
        "cong",
        "ty",
        "so",
        "bo",
        "ngan",
        "hang",
        "truong",
        "benh",
        "vien",
        "tap",
        "doan",
        "khoa",
        "chi",
        "nhanh",
        "trung",
        "tam",
        "uy",
        "ban",
        "hoi",
        "dai",
        "hoc",
        "hop",
        "tac",
        "xa",
        "quan",
        "dieu",
    }
)
# Từ đứng ngay trước một cụm viết hoa cho thấy đó là tên đường/phố.
STREET_WORDS = frozenset({"duong", "pho", "hem", "ngo", "ngach"})

HONORIFICS = frozenset({"anh", "chị", "ông", "bà", "cô", "chú", "bác", "em", "thầy"})
EN_HONORIFICS = frozenset({"mr", "mrs", "ms", "miss", "dr"})

# Cặp 2 từ đầu (đã bỏ dấu) KHÔNG phải tên người.
NOT_NAME_PAIRS = frozenset(
    {
        ("ha", "noi"),
        ("ha", "giang"),
        ("ha", "nam"),
        ("ha", "tinh"),
        ("ha", "long"),
        ("ha", "dong"),
        ("ho", "chi"),
        ("ba", "ria"),
        ("anh", "quoc"),
        ("co", "to"),
        ("ba", "na"),
        ("cao", "bang"),
        ("thai", "nguyen"),
        ("thai", "binh"),
        ("thai", "lan"),
        ("ninh", "binh"),
        ("lam", "dong"),
        ("hoang", "sa"),
        ("phan", "thiet"),
        ("do", "not"),
        ("do", "anything"),
        ("vuong", "quoc"),
        ("trieu", "tien"),
        ("au", "chau"),
    }
)

_TRIGGER = re.compile(
    r"(?<!\w)(?:ho va ten|ho ten|ten khach hang|ten nguoi nhan|nguoi nhan|"
    r"chu tai khoan|chu the)[ \t]*[:\-]?[ \t]*"
)


def _fold(text: str) -> str:
    """Bỏ dấu + viết thường, ĐỘ DÀI GIỮ NGUYÊN (mỗi ký tự -> đúng 1 ký tự)."""
    out = []
    for ch in text:
        base = "".join(
            c
            for c in unicodedata.normalize("NFD", ch)
            if unicodedata.category(c) != "Mn"
        )
        base = base.lower().replace("đ", "d")
        out.append(base[:1] or ch)
    return "".join(out)


fold = _fold


def _is_cap(tok: str) -> bool:
    return tok.isalpha() and tok[0].isupper() and (len(tok) == 1 or tok[1:].islower())


def _gap_ok(text: str, a_end: int, b_start: int, allow_dot: bool = False) -> bool:
    gap = text[a_end:b_start]
    if re.fullmatch(r"[ \t]+", gap):
        return True
    return allow_dot and re.fullmatch(r"\.[ \t]*", gap) is not None


def _cap_run(text: str, toks: list, i: int, max_n: int = 4) -> int:
    """Chỉ số (loại trừ) cuối của dãy từ viết hoa liền nhau bắt đầu tại i."""
    j = i
    while (
        j < len(toks)
        and j - i < max_n
        and _is_cap(toks[j][2])
        and (j == i or _gap_ok(text, toks[j - 1][1], toks[j][0]))
    ):
        j += 1
    return j


def find_name_entities(text: str) -> list[PIIEntity]:
    toks = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(text)]
    folded = [_fold(t[2]) for t in toks]
    spans: list[tuple[int, int]] = []

    def add(i: int, j: int) -> None:
        spans.append((toks[i][0], toks[j - 1][1]))

    # Luật 1: từ xưng hô + từ viết hoa.
    for i in range(len(toks) - 1):
        low = toks[i][2].lower()
        is_en = low in EN_HONORIFICS
        if low not in HONORIFICS and not is_en:
            continue
        n = i + 1
        if not _gap_ok(text, toks[i][1], toks[n][0], allow_dot=is_en):
            continue
        if (folded[i], folded[n]) in NOT_NAME_PAIRS:
            continue
        j = _cap_run(text, toks, n)
        if j > n:
            add(n, j)

    # Luật 2: họ phổ biến + từ viết hoa liền sau (tổng >= 2 từ).
    for i in range(len(toks) - 1):
        if not _is_cap(toks[i][2]) or folded[i] not in SURNAMES:
            continue
        if (folded[i], folded[i + 1]) in NOT_NAME_PAIRS:
            continue
        if tuple(folded[i : i + 3]) in NOT_NAME_TRIPLES:
            continue
        j = _cap_run(text, toks, i)
        if j - i >= 2:
            add(i, j)

    # Luật 3: từ khóa "họ và tên:" ... + >= 2 từ viết hoa.
    for m in _TRIGGER.finditer(_fold(text)):
        pos = m.end()
        k = next((x for x, t in enumerate(toks) if t[0] >= pos), None)
        if k is None or text[pos : toks[k][0]].strip():
            continue
        j = _cap_run(text, toks, k)
        if j - k >= 2:
            add(k, j)

    # Luật 5: chức danh/vai trò + >= 2 từ viết hoa (kể cả tên nước ngoài).
    for i in range(len(toks) - 2):
        for n in (4, 3, 2):
            if i + n >= len(toks) or tuple(folded[i : i + n]) not in TITLES:
                continue
            if not all(
                _gap_ok(text, toks[k][1], toks[k + 1][0]) for k in range(i, i + n - 1)
            ):
                continue
            st = i + n
            if not _gap_ok(text, toks[st - 1][1], toks[st][0]):
                continue
            if not _is_cap(toks[st][2]) or folded[st] in ORG_FIRST:
                continue
            j = _cap_run(text, toks, st)
            if j - st >= 2:
                add(st, j)
            break

    # Luật 4: tên không dấu kiểu "nguyen van a" (họ + văn/thị/hữu/đức + 1 từ).
    for i in range(len(toks) - 2):
        a, b, c = toks[i], toks[i + 1], toks[i + 2]
        if not (a[2].isascii() and b[2].isascii() and c[2].isascii()):
            continue
        if not (a[2].isalpha() and c[2].isalpha()):
            continue
        if folded[i] not in LOWER_SURNAMES or folded[i + 1] not in MIDDLE_STRONG:
            continue
        if folded[i + 2] in STOP_AFTER:
            continue
        if _gap_ok(text, a[1], b[0]) and _gap_ok(text, b[1], c[0]):
            end = i + 3
            if folded[i + 1] == "thi" and i + 3 < len(toks):
                d = toks[i + 3]
                if (
                    d[2].isascii()
                    and d[2].isalpha()
                    and folded[i + 3] not in STOP_AFTER
                    and _gap_ok(text, c[1], d[0])
                ):
                    end = i + 4
            add(i, end)

    # Bỏ cụm đứng ngay sau "đường/phố/hẻm/ngõ" (tên đường, không phải người).
    ftext = _fold(text)

    def _after_street(start: int) -> bool:
        m = re.search(r"(\w+)\W*$", ftext[:start])
        return bool(m) and m.group(1) in STREET_WORDS

    spans = [(a, b) for a, b in spans if not _after_street(a)]

    # Gộp: giữ khoảng dài nhất, bỏ phần chồng nhau.
    spans.sort(key=lambda x: (-(x[1] - x[0]), x[0]))
    kept: list[tuple[int, int]] = []
    for s, e in spans:
        if all(e <= ks or s >= ke for ks, ke in kept):
            kept.append((s, e))
    kept.sort()
    return [PIIEntity(type="NAME", text=text[s:e], start=s, end=e) for s, e in kept]
