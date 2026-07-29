#!/usr/bin/env python3
"""Build martial-talents-data.json from translation MD and English PDF extracts."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path(__file__).resolve().parent

PDFS = [
    ROOT / "BLACK PUDDING PRESS - The First 101 - Martial Talents 2024 (Hotfixed).pdf",
    ROOT / "BLACK PUDDING PRESS - The Second 100 - Martial Talents 2024.pdf",
    ROOT / "BLACK PUDDING PRESS - The Final Foray! - Martial Talents 2024.pdf",
]
EN_SOURCES = [
    ROOT / "martial_talents_extracted.txt",
    ROOT / "BLACK PUDDING PRESS - The Second 100 - Martial Talents 2024_extracted.txt",
    ROOT / "BLACK PUDDING PRESS - The Final Foray! - Martial Talents 2024_extracted.txt",
]
JA_MD = ROOT / "BLACK PUDDING PRESS - The First 101 - Martial Talents 2024 (Hotfixed) - 日本語訳.md"

CLASS_ORDER = ["barbarian", "fighter", "monk", "rogue"]
CLASS_LABELS = {
    "barbarian": "バーバリアン",
    "fighter": "ファイター",
    "monk": "モンク",
    "rogue": "ローグ",
}


def norm_name(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\ufffdfs", "'s")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_en_blocks(path: Path) -> dict[str, dict]:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"!\[\]\.\(\{ \{.*?\n", "", text, flags=re.DOTALL)
    pattern = r"\n([^\n]+)\n(\d+(?:st|nd|rd|th)-level[^\n]+)\n"
    parts = re.split(pattern, text)
    out: dict[str, dict] = {}
    i = 1
    while i < len(parts) - 2:
        name = norm_name(parts[i])
        level_line = parts[i + 1].strip()
        body = parts[i + 2].strip()
        body = re.sub(r"\s*\d+\s*$", "", body, flags=re.M)
        if len(name) < 100 and "level" in level_line.lower():
            out[name] = {"levelLine": level_line, "bodyEn": body}
        i += 3
    return out


def parse_level(level_line: str) -> int:
    m = re.search(r"(\d+)(?:st|nd|rd|th)-level", level_line, re.I)
    return int(m.group(1)) if m else 0


def parse_pillars(level_line: str) -> list[str]:
    pillars = []
    ll = level_line.lower()
    if "combat" in ll:
        pillars.append("combat")
    if "utility" in ll:
        pillars.append("utility")
    if "social" in ll:
        pillars.append("social")
    return pillars or ["other"]


def parse_save_options(text: str) -> list[str]:
    m = re.search(
        r"(Strength|Dexterity|Wisdom|Constitution|Intelligence|Charisma)"
        r"(?:\s*\|\s*(Strength|Dexterity|Wisdom|Constitution|Intelligence|Charisma))*",
        text,
    )
    if not m:
        return []
    opts = re.findall(
        r"(Strength|Dexterity|Wisdom|Constitution|Intelligence|Charisma)", text[:120]
    )
    seen = []
    for o in opts:
        key = o.lower()[:3]
        if key not in seen:
            seen.append(key)
    return seen


def extract_wheelhouse() -> dict[str, list[str]]:
    try:
        import fitz  # type: ignore
    except ImportError:
        return {}

    def get_talent_icons(page):
        blocks = page.get_text("dict")["blocks"]
        lines = []
        for b in blocks:
            if b.get("type") != 0:
                continue
            for line in b["lines"]:
                t = "".join(s["text"] for s in line["spans"]).strip()
                lines.append((t, line["bbox"]))
        out = []
        for idx, (t, bb) in enumerate(lines):
            if not re.match(r"^\d+(?:st|nd|rd|th)-level", t, re.I):
                continue
            name = None
            for j in range(idx - 1, max(-1, idx - 12), -1):
                prev = lines[j][0]
                if not prev or "TALENTS" in prev or prev.startswith("!"):
                    continue
                if re.match(
                    r"^(Strength|Dexterity|Wisdom|Constitution|Intelligence|Charisma)\s*\|",
                    prev,
                ):
                    continue
                if re.match(r"^[A-Z0-9]", prev) and len(prev) < 80 and "level" not in prev.lower():
                    name = norm_name(prev)
                    break
            if not name:
                continue
            cy = (bb[1] + bb[3]) / 2
            icons = []
            for img in page.get_images(full=True):
                xref = img[0]
                for rect in page.get_image_rects(xref):
                    if rect.width < 3 or rect.width > 45:
                        continue
                    if rect.height < 3 or rect.height > 45:
                        continue
                    ic_y = (rect.y0 + rect.y1) / 2
                    if abs(ic_y - cy) < 22 and rect.x0 < bb[2]:
                        icons.append((rect.x0, xref))
            icons = sorted(set(icons))
            if icons:
                out.append((name, [x for _, x in icons]))
        return out

    pos_xrefs = [Counter() for _ in range(4)]
    all_icons: list[tuple[str, list[int]]] = []
    for path in PDFS:
        if not path.exists():
            continue
        doc = fitz.open(path)
        for pno in range(doc.page_count):
            for name, icons in get_talent_icons(doc[pno]):
                all_icons.append((name, icons))
                for i, xref in enumerate(icons[:4]):
                    pos_xrefs[i][xref] += 1

    xref_to_class: dict[int, str] = {}
    for i in range(4):
        if pos_xrefs[i]:
            xref = pos_xrefs[i].most_common(1)[0][0]
            xref_to_class[xref] = CLASS_ORDER[i]

    wheelhouse: dict[str, list[str]] = {}
    for name, icons in all_icons:
        cls: list[str] = []
        for i, xref in enumerate(icons[:4]):
            c = xref_to_class.get(xref) or CLASS_ORDER[i]
            if c not in cls:
                cls.append(c)
        if cls:
            wheelhouse[name] = cls
    return wheelhouse


def parse_ja_talents() -> list[dict]:
    md = JA_MD.read_text(encoding="utf-8")
    current_vol = 1
    talents: list[dict] = []
    body_lines: list[str] = []
    current: dict | None = None

    def flush():
        nonlocal current, body_lines
        if current:
            current["bodyJa"] = "\n".join(body_lines).strip()
            talents.append(current)
        current = None
        body_lines = []

    for line in md.splitlines():
        if line.startswith("## 第") and "巻" in line:
            flush()
            if "第1巻" in line:
                current_vol = 1
            elif "第2巻" in line:
                current_vol = 2
            elif "第3巻" in line:
                current_vol = 3
            continue
        m = re.match(r"^### (.+?)／(.+)$", line)
        if m:
            flush()
            current = {
                "id": norm_name(m.group(1)).lower().replace("'", "").replace(" ", "-"),
                "nameEn": norm_name(m.group(1)),
                "nameJa": m.group(2).strip(),
                "vol": current_vol,
                "meta": "",
                "bodyJa": "",
            }
            continue
        if current is None:
            continue
        if line.startswith("**") and "レベル" in line:
            current["meta"] = line.strip("*")
            continue
        if line.strip() == "---":
            flush()
            continue
        if line.startswith("#"):
            continue
        if current and line.strip():
            body_lines.append(line)
    flush()
    return talents


def slugify(title: str) -> str:
    s = re.sub(r"[（(].*?[）)]", "", title)
    s = re.sub(r"[^\w\u3040-\u30ff\u4e00-\u9fff]+", "-", s, flags=re.UNICODE)
    return s.strip("-").lower() or "section"


def parse_ja_rules() -> list[dict]:
    """Extract core rules chapters (everything before the talent volumes)."""
    md = JA_MD.read_text(encoding="utf-8")
    # Rules end when the first volume talent list begins
    cut = re.search(r"^## 第\d+巻", md, re.M)
    rules_md = md[: cut.start()] if cut else md

    sections: list[dict] = []
    current: dict | None = None
    body: list[str] = []

    def flush():
        nonlocal current, body
        if current:
            current["body"] = "\n".join(body).strip()
            sections.append(current)
        current = None
        body = []

    for line in rules_md.splitlines():
        if line.startswith("# ") and not line.startswith("## "):
            continue  # document title
        m2 = re.match(r"^## (.+)$", line)
        m3 = re.match(r"^### (.+)$", line)
        if m2:
            flush()
            title = m2.group(1).strip()
            current = {"id": slugify(title), "level": 2, "title": title, "body": ""}
            continue
        if m3:
            flush()
            title = m3.group(1).strip()
            current = {"id": slugify(title), "level": 3, "title": title, "body": ""}
            continue
        if current is None:
            # preamble before first ## — fold into intro if present later
            continue
        if line.strip() == "---":
            continue
        body.append(line)
    flush()
    return sections


def fuzzy_en_lookup(name: str, en_map: dict) -> dict | None:
    if name in en_map:
        return en_map[name]
    low = name.lower()
    for k, v in en_map.items():
        if k.lower() == low:
            return v
    return None


def fuzzy_wheelhouse(name: str, wheelhouse: dict) -> list[str]:
    if name in wheelhouse:
        return wheelhouse[name]
    n = norm_name(name).lower()
    for k, v in wheelhouse.items():
        if norm_name(k).lower() == n:
            return v
    return []


def main():
    en_map: dict[str, dict] = {}
    for src in EN_SOURCES:
        if src.exists():
            en_map.update(parse_en_blocks(src))

    wheelhouse = extract_wheelhouse()
    ja_talents = parse_ja_talents()
    rules = parse_ja_rules()

    records = []
    for t in ja_talents:
        en = fuzzy_en_lookup(t["nameEn"], en_map) or {}
        level_line = en.get("levelLine", t.get("meta", ""))
        level = parse_level(level_line)
        pillars = parse_pillars(level_line)
        concentration = "concentration" in level_line.lower() or "集中" in t.get("meta", "")
        save_opts = parse_save_options(en.get("bodyEn", "") + "\n" + t.get("meta", ""))
        classes = fuzzy_wheelhouse(t["nameEn"], wheelhouse)

        records.append(
            {
                "id": t["id"],
                "nameEn": t["nameEn"],
                "nameJa": t["nameJa"],
                "vol": t["vol"],
                "level": level,
                "levelLine": level_line,
                "pillars": pillars,
                "concentration": concentration,
                "saveOptions": save_opts,
                "classes": classes,
                "bodyJa": t["bodyJa"],
                "bodyEn": en.get("bodyEn", ""),
            }
        )

    records.sort(key=lambda r: (r["level"], r["nameEn"].lower()))

    data = {
        "version": "7.2",
        "count": len(records),
        "classes": [{"id": c, "label": CLASS_LABELS[c]} for c in CLASS_ORDER],
        "pillars": [
            {"id": "combat", "label": "戦闘"},
            {"id": "utility", "label": "汎用"},
            {"id": "social", "label": "社交"},
        ],
        "rules": rules,
        "talents": records,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (OUT_DIR / "martial-talents-data.json").write_text(json_text, encoding="utf-8")

    index_path = OUT_DIR / "index.html"
    standalone_path = OUT_DIR / "standalone.html"
    if index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        placeholder = '<script id="embedded-data" type="application/json"></script>'
        embedded = f'<script id="embedded-data" type="application/json">{json_text}</script>'
        # str.replace — re.sub would interpret \\n in JSON as newlines
        html = html.replace(placeholder, embedded, 1)
        standalone_path.write_text(html, encoding="utf-8")

    mapped = sum(1 for r in records if r["classes"])
    print(f"Wrote {len(records)} talents, wheelhouse mapped: {mapped}")
    if standalone_path.exists():
        print(f"Wrote standalone.html ({standalone_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
