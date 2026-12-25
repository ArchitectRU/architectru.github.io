import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin

from build import BASE, SOURCE, clean, get

NEWS = "/en/news"
EVENTS = "/en/event/event/ing"
POST = re.compile(r'<li class="post_item[^"]*">(.*?)(?=<li class="post_item|\Z)', re.S)
DETAIL = re.compile(r'href="(/en/(?:news/[a-z_]+/|event/event/ing/view/)(\d+))"')
TITLE = re.compile(r'<span class="text">(.*?)</span>', re.S)
LAST = re.compile(r'aria-label="Last page"[^>]+onclick="pageMove\((\d+)\);?"')


class ArticleImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.found_article = False
        self.images = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            if self.depth or "detail_editor" in attrs.get("class", "").split():
                self.depth += 1
                self.found_article = True
        if self.depth and tag == "img":
            source = attrs.get("data-src") or attrs.get("src")
            if source:
                self.images.add(urljoin(BASE, source))

    def handle_endtag(self, tag):
        if self.depth and tag == "div":
            self.depth -= 1


def get_posts(section, paginate=False):
    first_page = get(section)
    last = LAST.search(first_page) if paginate else None
    pages = [first_page]
    if last:
        pages.extend(get(f"{section}?pg={number}") for number in range(2, int(last[1]) + 1))
    result = {}
    for page in pages:
        for block in POST.findall(page):
            detail, title = DETAIL.search(block), TITLE.search(block)
            if detail and title and detail[1].startswith(section + "/"):
                result[detail[2]] = (detail[1], clean(title[1]))
    if not result and not (paginate and 'class="no_data' in first_page):
        raise ValueError(f"No posts recognized in {section}")
    return result


def review_entry(post):
    path, title = post
    parser = ArticleImages()
    parser.feed(get(path))
    if not parser.found_article:
        raise ValueError(f"Article body missing: {path}")
    return path, title, sorted(parser.images)


def report():
    translations = json.loads((SOURCE / "translations.json").read_text(encoding="utf-8"))
    ready = set().union(*(translations.get(category, {}) for category in ("patches", "news", "events")))
    with ThreadPoolExecutor(max_workers=4) as pool:
        news = pool.submit(get_posts, NEWS)
        current_events = pool.submit(get_posts, EVENTS, True)
        sections = [("Новости · свежая лента", news.result()),
                    ("Ивенты · все действующие", current_events.result())]
        lines = ["# Очередь переводов Architect RU", ""]
        for heading, posts in sections:
            pending = [post for post_id, post in posts.items() if post_id not in ready]
            lines.extend([f"## {heading}", "",
                          f"Проверено: {len(posts)}. В очереди: {len(pending)}.", ""])
            if heading.startswith("Ивенты") and pending:
                lines.extend([
                    "Для публикации перенесите подтверждённые сроки из оригинала в `starts_at` и `ends_at` с часовым поясом.",
                    "Если событие бессрочное, укажите `open_ended: true`. Обложку из игровых артов подберёт сборка.", "",
                ])
            for path, title, images in pool.map(review_entry, pending):
                label = title.replace("[", "\\[").replace("]", "\\]").replace("\n", " ")
                lines.append(f"- [{label}]({BASE}{path}) · изображений в статье: {len(images)}")
                for number, image in enumerate(images, start=1):
                    lines.append(f"  - [Картинка {number}](<{image}>)")
            lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Собрать очередь новостей и ивентов для перевода")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(report(), encoding="utf-8")


if __name__ == "__main__":
    main()

