import html
import json
import re
from collections import defaultdict
from pathlib import Path

PERMALINK = "ryanase"

# ---------------------------------------------------------
# Co-first / Co-corresponding を [DOI] の後に太字で表示するルール
# キー：論文タイトルの一部、雑誌名の一部、または DOI（大文字・小文字やHTMLタグは自動無視）
# 値："co-first", "co-corresponding" の組み合わせ
# ※上から順に判定されます
# ---------------------------------------------------------
RROLE_NOTES = {
    "discovery of essential": ["co-corresponding"],
    "kinetoplastid-insect adhesion proteins": ["co-first"],
    "ark1 regulates spindle formation": ["co-first"],
    "identification of a conserved": ["co-first"],
    "journal of biological chemistry": ["co-first"],
    "j. biol. chem.": ["co-first"],
    "j biol chem": ["co-first"],
    "journal of protistology": ["co-first"],
    "j. protistol.": ["co-first"],
    "j protistol": ["co-first"],
}

ALLOWED_TAGS = {
    "i": "i",
    "em": "em",
    "italic": "i",
    "sub": "sub",
    "sup": "sup",
    "b": "b",
    "strong": "strong",
}


def sanitize_rich_text(text):
    text = str(text).replace("\n", " ").strip()
    escaped = html.escape(text)

    def restore_tag(match):
        slash = match.group(1)
        tag = match.group(2).lower()
        mapped = ALLOWED_TAGS.get(tag)
        return f"<{slash}{mapped}>" if mapped else match.group(0)

    return re.sub(
        r"&lt;(/?)(i|em|italic|sub|sup|b|strong)(?:\s[^&]*)?&gt;",
        restore_tag,
        escaped,
        flags=re.IGNORECASE,
    )


def normalize_for_match(text):
    """照合用にHTMLタグ・改行・連続空白を除去して小文字化する"""
    unescaped = html.unescape(str(text))
    no_tags = re.sub(r"<[^>]+>", "", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip().lower()


def find_jsonl_files():
    base = Path(".")
    files = sorted(base.glob("*.jsonl"))
    if not files:
        raise FileNotFoundError(
            "フォルダ内に .jsonl ファイルが見つかりません。"
            "researchmapからエクスポートした .jsonl ファイルをこのフォルダに置いてください。"
        )
    return files


def pick_lang(val, order=("en", "ja")):
    if isinstance(val, dict):
        for lang in order:
            if val.get(lang):
                return val[lang]
        for v in val.values():
            if v:
                return v
        return ""
    return val or ""


def load_papers_from_jsonl():
    papers = []
    for path in find_jsonl_files():
        print(f"読み込み中: {path.name}")
        with path.open("r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)

                if "merge" in obj and isinstance(obj["merge"], dict):
                    meta = obj.get("insert") or obj.get("update") or {}
                    rec_type = meta.get("type", "")
                    if rec_type and rec_type != "published_papers":
                        continue
                    paper = obj["merge"]
                else:
                    rec_type = obj.get("@type") or obj.get("type") or ""
                    if rec_type and rec_type != "published_papers":
                        continue
                    paper = obj

                if not paper.get("paper_title"):
                    continue
                if paper.get("display") == "closed":
                    continue
                papers.append(paper)
    return papers


def is_yanase(name):
    return "yanase" in name.lower() or "梁瀬" in name


def extract_author_names(authors_field):
    author_list = pick_lang(authors_field)
    if not isinstance(author_list, list):
        raw = str(author_list).replace("\n", " ").strip()
        return [raw] if raw else []
    names = []
    for a in author_list:
        name = a.get("name", "") if isinstance(a, dict) else str(a)
        name = name.replace("\n", " ").strip()
        if name:
            names.append(name)
    return names


def format_authors(author_names):
    formatted = []
    for name in author_names:
        escaped = html.escape(name)
        if is_yanase(name):
            formatted.append(f"<strong>{escaped}</strong>")
        else:
            formatted.append(escaped)
    return ", ".join(formatted)


def get_doi_or_url(item):
    ids = item.get("identifiers") or {}
    dois = ids.get("doi") or []
    if dois:
        doi = str(dois[0]).strip()
        if doi.startswith("http"):
            return doi, "DOI"
        return f"https://doi.org/{doi}", "DOI"
    for link in item.get("see_also") or []:
        href = link.get("@id", "")
        if href.startswith("http"):
            label = "DOI" if "doi.org" in href else "Link"
            return href, label
    return "", ""


def format_role_note(raw_title, raw_journal, href):
    target_text = normalize_for_match(f"{raw_title} {raw_journal} {href}")
    matched = []
    for key, roles in ROLE_NOTES.items():
        if normalize_for_match(key) in target_text:
            matched = roles
            break

    has_cofirst = "co-first" in matched
    has_cocorr = "co-corresponding" in matched

    if has_cofirst and has_cocorr:
        text = "Co-first & co-corresponding author"
    elif has_cofirst:
        text = "Co-first author"
    elif has_cocorr:
        text = "Co-corresponding author"
    else:
        return "", ""

    return f' <span class="pub-role-note"><strong>({text})</strong></span>', text


def main():
    papers = load_papers_from_jsonl()
    papers.sort(key=lambda x: str(x.get("publication_date") or ""), reverse=True)

    by_year = defaultdict(list)
    for p in papers:
        date_str = str(p.get("publication_date") or "")
        year = date_str[:4] if len(date_str) >= 4 and date_str[:4].isdigit() else "Other"
        by_year[year].append(p)

    years = sorted([y for y in by_year if y != "Other"], reverse=True)
    if "Other" in by_year:
        years.append("Other")

    lines = [
        "---",
        'title: "Publications"',
        "---",
        "",
        f"A complete list is also available on [Google Scholar](https://scholar.google.com/citations?user=kIX6LIMAAAAJ&hl=en), [ORCID](https://orcid.org/0000-0001-9419-398X), and [researchmap](https://researchmap.jp/{PERMALINK}).",
        "",
    ]

    matched_log = []

    for year in years:
        lines.append(f"## {year}")
        lines.append("")
        for p in by_year[year]:
            raw_title = str(pick_lang(p.get("paper_title"))).replace("\n", " ").strip()
            title = sanitize_rich_text(raw_title)
            if not title:
                continue

            author_names = extract_author_names(p.get("authors"))
            authors = format_authors(author_names)
            raw_journal = str(pick_lang(p.get("publication_name"))).replace("\n", " ").strip()
            journal = sanitize_rich_text(raw_journal)

            vol = str(p.get("volume") or "").strip()
            num = str(p.get("number") or "").strip()
            sp = str(p.get("starting_page") or "").strip()
            ep = str(p.get("ending_page") or "").strip()

            bib_parts = []
            if journal:
                bib_parts.append(f"<em>{journal}</em>")
            if vol:
                vol_str = f"{html.escape(vol)}({html.escape(num)})" if num else html.escape(vol)
                bib_parts.append(vol_str)
            if sp and ep and sp != ep:
                bib_parts.append(f"{html.escape(sp)}–{html.escape(ep)}")
            elif sp:
                bib_parts.append(html.escape(sp))
            if year != "Other":
                bib_parts.append(year)

            bib_text = ", ".join(bib_parts)
            href, label = get_doi_or_url(p)
            link_html = (
                f' <a href="{html.escape(href)}" target="_blank" rel="noopener">[{label}]</a>'
                if href else ""
            )
            role_note_html, role_label = format_role_note(raw_title, raw_journal, href)
            if role_label:
                matched_log.append(f"  - [{role_label}] {normalize_for_match(raw_title)[:70]} ({raw_journal})")

            lines.append('<div class="pub-item">')
            lines.append(f'<div class="pub-title">{title}</div>')
            if authors:
                lines.append(f'<div class="pub-authors">{authors}</div>')
            lines.append(f'<div class="pub-journal">{bib_text}{link_html}{role_note_html}</div>')
            lines.append("</div>")
            lines.append("")

    Path("publications.qmd").write_text("\n".join(lines), encoding="utf-8")
    print(f"完了：{len(papers)}件の論文を publications.qmd に書き込みました。")
    if matched_log:
        print("役割表記を付与した論文：")
        for row in matched_log:
            print(row)


if __name__ == "__main__":
    main()