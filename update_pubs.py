import html
import json
from collections import defaultdict
from pathlib import Path

PERMALINK = "ryanase"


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

                # researchmap標準エクスポート形式: {"insert": {"type": "published_papers", ...}, "merge": {...}}
                if "merge" in obj and isinstance(obj["merge"], dict):
                    meta = obj.get("insert") or obj.get("update") or {}
                    rec_type = meta.get("type", "")
                    if rec_type and rec_type != "published_papers":
                        continue
                    paper = obj["merge"]
                else:
                    # 直接レコードが並ぶ形式にも対応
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


def format_authors(authors_field):
    author_list = pick_lang(authors_field)
    if not isinstance(author_list, list):
        return html.escape(str(author_list).replace("\n", " ").strip())
    formatted = []
    for a in author_list:
        name = a.get("name", "") if isinstance(a, dict) else str(a)
        name = name.replace("\n", " ").strip()
        if not name:
            continue
        escaped = html.escape(name)
        if "yanase" in name.lower() or "梁瀬" in name:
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
        f"A complete and up-to-date list is available on [researchmap](https://researchmap.jp/{PERMALINK}).",
        "",
    ]

    for year in years:
        lines.append(f"## {year}")
        lines.append("")
        for p in by_year[year]:
            title = html.escape(
                str(pick_lang(p.get("paper_title"))).replace("\n", " ").strip()
            )
            if not title:
                continue
            authors = format_authors(p.get("authors"))
            journal = html.escape(
                str(pick_lang(p.get("publication_name"))).replace("\n", " ").strip()
            )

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

            lines.append('<div class="pub-item">')
            lines.append(f'<div class="pub-title">{title}</div>')
            if authors:
                lines.append(f'<div class="pub-authors">{authors}</div>')
            lines.append(f'<div class="pub-journal">{bib_text}{link_html}</div>')
            lines.append("</div>")
            lines.append("")

    Path("publications.qmd").write_text("\n".join(lines), encoding="utf-8")
    print(f"完了：{len(papers)}件の論文を publications.qmd に書き込みました。")


if __name__ == "__main__":
    main()