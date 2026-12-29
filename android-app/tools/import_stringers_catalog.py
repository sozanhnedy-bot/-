#!/usr/bin/env python3
"""Build the app's searchable skill catalog from Stringers' published JSON + README.

This imports metadata only. It does not install, execute, or fetch third-party Skill content.
"""
import argparse
import gzip
import html
import json
import re
from pathlib import Path


def cells(line):
    return [part.strip() for part in line.strip().strip("|").split("|")]


def clean_markdown(value):
    value = html.unescape(value).replace("<br>", " ").replace("<br/>", " ")
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"<[^>]+>", "", value)
    value = value.replace("**", "").replace("`", "")
    return " ".join(value.split()).strip()


def parse_readme(path):
    records = {}
    header = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            header = None
            continue
        row = cells(line)
        if row and row[0].lower() == "name" and "Preview" in row:
            header = row
            continue
        if not header or len(row) != len(header):
            continue
        if all(re.fullmatch(r":?-{2,}:?", cell or "-") for cell in row):
            continue
        col = dict(zip(header, row))
        preview = col.get("Preview", "")
        match = re.search(r"https?://[^)\s]+", preview)
        preview_url = match.group(0) if match else ""
        slug_match = re.search(r"#(?:compare|s)=([^&\s)]+)", preview_url or preview)
        if not slug_match:
            continue
        slug = slug_match.group(1)
        name_cell = col.get("Name", "")
        repo_match = re.search(r"\[([^\]]+)\]\((https?://github\.com/[^)]+)\)", name_cell)
        if not repo_match:
            continue
        record = records.setdefault(slug, {})
        record["name"] = clean_markdown(repo_match.group(1)).lstrip("⭐ ")
        record["repository_url"] = repo_match.group(2).rstrip("/")
        record["preview_url"] = preview_url
        if "Tested takeaway" in col:
            record["summary"] = clean_markdown(col["Tested takeaway"])
        if "Category" in col:
            record["category_source"] = clean_markdown(col["Category"])
        if "Stars" in col:
            raw_stars = col["Stars"].strip().lower().replace(",", "")
            stars_match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(k)?", raw_stars)
            if stars_match:
                value = float(stars_match.group(1)) * (1000 if stars_match.group(2) else 1)
                record["stars"] = int(value)
        for reason_key in ("Why it was excluded", "Why excluded"):
            if reason_key in col:
                record["exclusion_reason"] = clean_markdown(col[reason_key])
        if "License" in col:
            license_name = clean_markdown(col["License"])
            if license_name and license_name not in {"—", "-", "Unknown", "unknown", "N/A"}:
                record["license"] = license_name
                record["license_verified"] = True
    return records


def app_category(code, fallback=""):
    key = (code or "").lower()
    if "3d" in key or "webgl" in key or "blender" in key:
        return "3D وWebGL"
    if "video" in key or "film" in key or "remotion" in key:
        return "فيديو وموشن"
    if "diagram" in key or "infographic" in key:
        return "مخططات ومعلومات"
    if any(token in key for token in ("brand", "poster", "graphic", "ppt", "slide", "visual")):
        return "جرافيك وعروض"
    if "motion" in key or "scroll" in key or "anim" in key:
        return "موشن"
    if "ui" in key or "web" in key:
        return "واجهات وويب"
    if fallback:
        if any(token in fallback.lower() for token in ("video", "motion")):
            return "فيديو وموشن"
        if any(token in fallback.lower() for token in ("3d", "webgl")):
            return "3D وWebGL"
        if any(token in fallback.lower() for token in ("graphic", "ppt", "brand")):
            return "جرافيك وعروض"
        if "ui" in fallback.lower() or "web" in fallback.lower():
            return "واجهات وويب"
    return "تصميم"


def build(catalog_path, readme_path, existing_path):
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    descriptions = parse_readme(readme_path)
    old = {}
    with gzip.open(existing_path, "rt", encoding="utf-8") as source:
        for line in source:
            try:
                item = json.loads(line)
                old[item["id"]] = item
            except (json.JSONDecodeError, KeyError):
                continue

    result = []
    catalog_items = catalog["skills"]
    for slug, meta in catalog_items.items():
        detail = descriptions.get(slug, {})
        previous = old.get(slug, {})
        status = meta.get("status", "usable")
        repo_url = detail.get("repository_url") or previous.get("repo", "")
        if not repo_url and "/" in slug:
            repo_url = "https://github.com/" + slug
        license_name = detail.get("license") or previous.get("lic") or "غير مذكور في الكتالوج"
        license_verified = bool(detail.get("license_verified"))
        license_source = "Stringers README" if license_verified else (
            "الفهرس المحلي السابق؛ لم يُراجع في README" if previous.get("lic") else "غير مذكور"
        )
        category_code = meta.get("category", "")
        name = detail.get("name") or previous.get("name") or slug.replace("-", " ").title()
        item = {
            "id": slug,
            "name": name,
            "name_ar": previous.get("name_ar") or name,
            "cat": app_category(category_code, detail.get("category_source", "")),
            "cat_source": category_code,
            "when": previous.get("when", ""),
            "when_en": previous.get("when_en", ""),
            "steps": [],
            "mode": "prompt",
            "lic": license_name,
            "license_verified": license_verified,
            "license_source": license_source,
            "ok": 0 if status == "excluded" else 1,
            "status": status,
            "repo": repo_url,
            "source_url": repo_url,
            "preview_url": detail.get("preview_url") or f"https://stringers.io/en/skills/#compare={slug}",
            "summary": detail.get("summary", detail.get("exclusion_reason", "")),
            "exclusion_reason": detail.get("exclusion_reason", ""),
            "stars": detail.get("stars", 0),
            "first_seen": meta.get("first_seen", ""),
            "source": "Stringers"
        }
        result.append(item)

    for slug, previous in old.items():
        if slug in catalog_items:
            continue
        name = previous.get("name", slug)
        repo = previous.get("repo", "")
        result.append({
            "id": slug,
            "name": name,
            "name_ar": previous.get("name_ar") or name,
            "cat": previous.get("cat", "مهارات سابقة"),
            "cat_source": "legacy-local",
            "when": previous.get("when", ""),
            "when_en": previous.get("when_en", ""),
            "steps": [],
            "mode": "prompt",
            "lic": previous.get("lic", "غير مذكور"),
            "license_verified": bool(previous.get("lic")),
            "license_source": "الفهرس المحلي السابق؛ لم يُراجع في README" if previous.get("lic") else "غير مذكور",
            "ok": 1,
            "status": "legacy",
            "repo": repo,
            "source_url": f"https://github.com/{repo}" if repo else "",
            "preview_url": "",
            "summary": "",
            "exclusion_reason": "",
            "stars": 0,
            "first_seen": "",
            "source": "الفهرس المحلي السابق"
        })

    return result, catalog.get("stats", {})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True, help="Stringers data/catalog.json")
    parser.add_argument("--readme", required=True, help="Stringers repository README.md")
    parser.add_argument("--existing", required=True, help="Existing skills-manifest.jsonl.gz")
    parser.add_argument("--output", required=True, help="Output gzip JSONL path")
    args = parser.parse_args()
    entries, stats = build(args.catalog, args.readme, args.existing)
    with Path(args.output).open("wb") as raw_output:
        with gzip.GzipFile(fileobj=raw_output, mode="wb", mtime=0) as zipped:
            for entry in entries:
                line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
                zipped.write(line.encode("utf-8"))
    print(json.dumps({"output_count": len(entries), "stringers_stats": stats,
                      "readme_rows": len(parse_readme(args.readme))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
