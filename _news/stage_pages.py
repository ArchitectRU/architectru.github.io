import argparse
import json
import re
from html import escape
from pathlib import Path
from shutil import copy2, copytree

SITE = "https://architectru.github.io"
GUIDE_LINK = re.compile(r"""(?P<prefix>(?<![\w-])href\s*=\s*)(?P<quote>["'])(?P<url>.*?)(?P=quote)""")
GUIDE_TAB = re.compile(r"""(?P<prefix>\blocation\.href\s*=\s*)(?P<quote>['"])(?P<url>[\w-]+\.html)(?P=quote)""")


def redirect(path, route):
    target = SITE + route
    path.write_text(
        f'<!doctype html><html lang="ru"><meta charset="utf-8">'
        f'<title>Architect RU</title><link rel="canonical" href="{escape(target)}">'
        f'<script>location.replace({json.dumps(target)} + location.search + location.hash)</script>'
        f'<noscript><meta http-equiv="refresh" content="0;url={escape(target)}"></noscript>'
        f'<p>Страница переехала. <a href="{escape(target)}">Открыть на Architect RU</a></p></html>\n',
        encoding="utf-8",
    )


def canonical(html, route, head_start=""):
    return html.replace("<head>", f'<head>{head_start}<link rel="canonical" href="{SITE}{route}">', 1)


def guide_navigation(homepage):
    header = re.search(r"<header>(.*?)</header>", homepage, re.S)[1]

    def site_href(match):
        url = match["url"]
        if url.startswith(("https://", "/")):
            return match[0]
        if url == "guide/":
            return 'href="/guide/" aria-current="true"'
        return f'href="/{url.removeprefix("./")}"'

    links = GUIDE_LINK.sub(site_href, header).replace('class="wrap bar"', 'class="bar"', 1)
    return f'<div class="guide-site-header" role="banner">{links}</div>'


def stage(output, legacy):
    output.mkdir()
    for name in ("index.html", "news.css", "site-nav.css", "site.js", ".nojekyll"):
        copy2(name, output / name)
    for name in ("patches", "coupons", "media", "guide", "img"):
        copytree(name, output / name)

    translated_pages = []
    for section in ("news", "events"):
        if (Path(section) / "index.html").is_file():
            copytree(section, output / section)
            translated_pages.extend((output / section).rglob("index.html"))

    guide_header = "" if legacy else guide_navigation((output / "index.html").read_text(encoding="utf-8"))
    guides = output / "guide"
    filenames = sorted(path for path in guides.glob("*.html") if path.name != "index.html")
    guide_links = {path.name: path.stem.removeprefix("guide-") + "/" for path in filenames}
    guide_destinations = {"index.html": "./", **guide_links}
    for path in (output / "index.html", *output.glob("patches/*/index.html"),
                 output / "coupons/index.html", guides / "index.html", *filenames, *translated_pages):
        if path.name in guide_links:
            route = "/guide/" + guide_links[path.name]
        else:
            parent = path.parent.relative_to(output).as_posix()
            route = "/" if parent == "." else f"/{parent}/"

        if legacy:
            redirect(path, route)
            continue

        html = path.read_text(encoding="utf-8")
        head_start = ""
        if path.parent == guides:
            def replace_guide_link(match):
                url = match["url"]
                page, suffix = re.fullmatch(r"([^?#]*)(.*)", url).groups()
                if url.startswith("#"):
                    target = route + url
                else:
                    target = guide_destinations.get(page.removeprefix("./"), page) + suffix
                return f'{match["prefix"]}{match["quote"]}{target}{match["quote"]}'

            html = GUIDE_LINK.sub(replace_guide_link, html)
            html = GUIDE_TAB.sub(replace_guide_link, html)
            head_start = '<link rel="stylesheet" href="/site-nav.css"><script defer src="/site.js"></script>'
            html = html.replace("<body>", f"<body>{guide_header}", 1)
            if path.name in guide_links:
                head_start = '<base href="../">' + head_start
                redirect(path, route)
                path = guides / guide_links[path.name] / "index.html"
                path.parent.mkdir()

        path.write_text(canonical(html, route, head_start), encoding="utf-8")

    if not legacy:
        search_index = guides / "search-index.json"
        entries = json.loads(search_index.read_text(encoding="utf-8"))
        for entry in entries:
            entry["f"] = guide_links.get(entry["f"], entry["f"])
        search_index.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")

        search = guides / "search.js"
        js = search.read_text(encoding="utf-8")
        js = js.replace("history.replaceState(null, '', url);",
                        "history.replaceState(null, '', location.pathname + url);")
        search.write_text(js, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage Architect RU for GitHub Pages")
    parser.add_argument("output", type=Path)
    parser.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    stage(args.output, args.legacy)
