from __future__ import annotations

import argparse
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen

from markdown_it import MarkdownIt
from markdown_it.token import Token

SOURCE = Path(__file__).resolve().parent
SITE = SOURCE.parent
BASE = "https://architectgb.drimage.com"
UPDATES = "/en/news/update"
OFFICIAL = SOURCE / "official.json"
ESC = html.escape
SECTIONS = {"news": "Новости", "events": "Ивенты"}
SITE_LINKS = {"news": False, "events": False}

def get(path):
    request = Request(BASE + path, headers={"User-Agent": "ArchitectRU-News/1.0", "Accept-Language": "en"})
    with urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8", errors="replace")

def clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()

def refresh(existing):
    first_page = get(UPDATES)
    last = re.search(r'aria-label="Last page"[^>]+onclick="pageMove\((\d+)\);?"', first_page)
    page_count = int(last[1]) if last else 1
    found = {}
    for number in range(1, page_count + 1):
        page = first_page if number == 1 else get(f"{UPDATES}?pg={number}")
        for post_id, (path, label) in patch_links(page).items():
            if post_id in found:
                continue
            previous = existing.get(post_id)
            if previous:
                published = previous["date"]
            else:
                detail = get(path)
                stamp = re.search(r'class="user_info_time">\s*(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})', detail)
                if not stamp:
                    raise ValueError(f"Не найдена дата официального патча {post_id}")
                published = date(*map(int, stamp.groups())).isoformat()
            found[post_id] = {"date": published, "official_title": label}
    if not found:
        raise ValueError("Официальная лента не вернула ни одного патча")
    return existing | found

def patch_links(page):
    found = {}
    for block in re.findall(r'<li class="post_item[^"]*">(.*?)</li>', page, re.S):
        link = re.search(r'href="(/en/news/update/(\d+))"', block)
        title = re.search(r'<span class="text">(.*?)</span>', block, re.S)
        if not (link and title):
            continue
        label = clean(title[1])
        if not re.match(r"^\d{1,2}/\d{1,2}\s+Update Notice\b", label, re.I):
            continue
        path, post_id = link.groups()
        found[post_id] = (path, label)
    return found

def localized_link(href, routes):
    if not href.startswith(("/", "https://", "http://")):
        return href
    parsed = urlsplit(urljoin(BASE, href))
    if parsed.hostname not in {"architectgb.drimage.com", "architect.drimage.com"} or parsed.fragment:
        return href
    path = re.sub(r"^/(?:webview/)?(?:en|th|id|zh-cn|zh-tw)(?=/)", "", parsed.path, flags=re.I)
    path = path.rstrip("/")
    match = re.fullmatch(r"/news/[^/]+/(\d+)", path) or re.fullmatch(
        r"/event/event/(?:ing|end)/view/(\d+)", path
    )
    if match:
        target = routes.get(match[1])
        return "../../" + target if target else href

    params = parse_qs(parsed.query)
    if path == "/info/guide":
        guide_id = params.get("bpIdx", [""])[0]
        if not guide_id and not parsed.query:
            return "../../guide/"
        if re.fullmatch(r"[0-9]+", guide_id) and (SITE / "guide" / f"guide-{guide_id}.html").is_file():
            return f"../../guide/{guide_id}/"
    if path == "/info/probability":
        kind = params.get("type", [""])[0]
        subkey = params.get("subKey", [""])[0].lower()
        if not parsed.query:
            return "../../guide/probability/"
        if re.fullmatch(r"[0-9]+", kind) and re.fullmatch(r"[a-z0-9_]+", subkey):
            slug = f"probability-{kind}-{subkey}"
            if (SITE / "guide" / f"{slug}.html").is_file():
                return f"../../guide/{slug}/"
    return href


def article(post_id, patch, routes):
    localized_images = patch.get("localized_images", {})
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    md.renderer.rules["text"] = lambda tokens, i, *_: re.sub(
        r"&lt;br\s*/?&gt;", "<br>", ESC(tokens[i].content), flags=re.I
    )
    def render_link(tokens, i, options, env):
        token = tokens[i]
        href = token.attrGet("href")
        if href:
            token.attrSet("href", localized_link(href, routes))
        return md.renderer.renderToken(tokens, i, options, env)

    md.renderer.rules["link_open"] = render_link
    md.renderer.rules["table_open"] = lambda *_: '<div class="table-scroll" tabindex="0"><table>\n'
    md.renderer.rules["table_close"] = lambda *_: '</table></div>\n'
    tokens = md.parse((SOURCE / f"{post_id}.md").read_text(encoding="utf-8-sig"))
    contents = []
    output = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.type == "heading_open":
            label = tokens[i + 1].content.lstrip("■ ").strip()
            if token.tag == "h1" and label == "Telegraph":
                i += 3
                continue
            if token.tag in ("h2", "h3"):
                anchor = f"section-{len(contents) + 1}"
                token.attrSet("id", anchor)
                contents.append((token.tag, anchor, label))
        if token.type == "paragraph_open" and i + 2 < len(tokens):
            inline = tokens[i + 1]
            children = inline.children or []
            if len(children) == 1 and children[0].type == "image":
                picture = children[0]
                original = picture.attrGet("src")
                alt = picture.content
                localized = localized_images.get(original)
                src = localized or patch.get("images", {}).get(original, original)
                if src.startswith("media/"):
                    src = "../../" + src
                caption = ESC(alt)
                if localized:
                    caption += f' · <a href="{ESC(original)}">Оригинал</a>'
                figure = Token("html_block", "", 0)
                figure.content = (f'<figure><a href="{ESC(src if localized else original)}" aria-label="Открыть изображение: {ESC(alt)}">'
                                  f'<img src="{ESC(src)}" alt="{ESC(alt)}" loading="lazy" decoding="async"></a>'
                                  f'<figcaption>{caption}</figcaption></figure>\n')
                output.append(figure)
                i += 3
                continue
        output.append(token)
        i += 1
    toc = "".join(f'<li class="{tag}"><a href="#{anchor}">{ESC(title)}</a></li>'
                  for tag, anchor, title in contents)
    return md.renderer.render(output, md.options, {}), toc

def layout(title, body, prefix=""):
    extra = "".join(f'<a href="{prefix}{name}/">{label}</a>'
                    for name, label in SECTIONS.items() if SITE_LINKS[name])
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ESC(title)} · Architect RU</title><link rel="stylesheet" href="{prefix}news.css">
<script defer src="{prefix}site.js"></script></head>
<body><a class="skip" href="#main">К содержанию</a>
<header><div class="wrap bar"><a class="brand" href="{prefix or './'}">ARCHITECT<span>RU</span></a>
<nav aria-label="Навигация"><a href="{prefix or './'}">Патчи</a>{extra}<a href="{prefix}coupons/">Промокоды</a><a href="{prefix}guide/">Гайд</a>
<a href="https://boosty.to/littlegodyo">Русификатор</a></nav></div></header>
{body}
<footer class="wrap">Фанатский сайт Architect: Land of Exiles · Оригинальные материалы DRIMAGE</footer></body></html>
"""

def card(post_id, patch, translated):
    cover = patch.get("cover")
    visual = f'<img src="{ESC(cover)}" alt="" width="1280" height="720">' if cover else ""
    status = "Перевод готов" if translated else "Официальное объявление"
    summary = f'<p>{ESC(patch["summary"])}</p>' if patch.get("summary") else ""
    return (f'<article class="card"><a href="patches/{post_id}/">{visual}'
            f'<div><p class="meta">{patch["date"]} · {status}</p>'
            f'<h2>{ESC(patch["title"])}</h2>{summary}'
            '<span class="read">Читать патч →</span></div></a></article>')

def checked_media(path):
    if not isinstance(path, str) or not path.startswith("media/"):
        raise ValueError(f"Expected local media path: {path}")
    if not (SITE / path).resolve().is_relative_to((SITE / "media").resolve()):
        raise ValueError(f"Invalid media path: {path}")
    if not (SITE / path).is_file():
        raise ValueError(f"Missing media: {path}")


EVENT_CARD_ART = {
    "raffle": "7381", "winter": "7371", "exchange": "7373", "attendance": "7386",
    "arena": "7337", "tower": "7335", "hunt": "7267", "craft": "7336",
    "clan": "7374", "mission": "7300", "general": "7277",
}
EVENT_CARD_THEMES = (
    ("raffle", r"розыгрыш|лотере|raffle|gift draw"),
    ("arena", r"арен|arena|поле боя|battleground"),
    ("tower", r"башн\w* гигант|tower of giants|giants. tower"),
    ("exchange", r"обмен|лавк|магазин|exchange|wagon|shop"),
    ("winter", r"рождеств|снеж|зимн|christmas|snow|winter"),
    ("attendance", r"за вход|календар|attendance|log[ -]?in|check[ -]?in"),
    ("craft", r"кузне|изготовлен|крафт|craft|smith"),
    ("clan", r"клан|гильди|clan|guild"),
    ("hunt", r"охот|зачистк|монстр|hunt|monster"),
    ("mission", r"задани|мисси|mission|quest"),
)


def event_card_cover(post_id, post):
    custom = f"media/event-cards/{post_id}.webp"
    if (SITE / custom).is_file():
        return custom
    theme = post.get("card_theme")
    if theme is None:
        for field in ("title", "summary"):
            title = post.get(field, "").casefold()
            theme = next((name for name, pattern in EVENT_CARD_THEMES
                          if re.search(pattern, title)), None)
            if theme:
                break
    theme = theme or "general"
    if theme not in EVENT_CARD_ART:
        raise ValueError(f"Unknown card_theme for {post_id}: {theme}")
    cover = f"media/event-cards/{EVENT_CARD_ART[theme]}.webp"
    checked_media(cover)
    return cover


def event_schedule(post):
    def timestamp(key):
        value = post.get(key)
        if not value:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            raise ValueError(f"{key} must include the official time zone: {value}")
        return parsed

    start, end = timestamp("starts_at"), timestamp("ends_at") or timestamp("archive_after")
    if start and end and start >= end:
        raise ValueError(f"Event starts at or after its end: {post['title']}")
    return start, end


def event_status(start, end, now):
    if end and now >= end:
        return "Завершён"
    if start and now < start:
        return "Скоро"
    return "Идёт" if end else "Срок не подтверждён"


def event_metadata(post, start, end, now):
    moscow = timezone(timedelta(hours=3))
    start_attr = f' data-event-start="{start.isoformat()}"' if start else ""
    end_attr = f' data-event-end="{end.isoformat()}"' if end else ""
    open_attr = ' data-event-open' if post.get("open_ended") else ""
    status = event_status(start, end, now)
    if status == "Срок не подтверждён" and open_attr:
        status = "Идёт"
    if status == "Идёт" and end and end - now <= timedelta(days=3):
        status = "Скоро закончится"
    start_day = start.astimezone(moscow).date() if start else date.fromisoformat(post["date"])
    start_label = f'<time datetime="{start_day.isoformat()}">{start_day:%d.%m.%Y}</time>'
    if post.get("archive_after") and not post.get("ends_at"):
        end_label = ESC(post["end_label"])
        end_attr += f' data-event-end-label="{end_label}"'
    elif end:
        display = end.astimezone(moscow)
        end_label = f'<time datetime="{end.isoformat()}">{display:%d.%m.%Y}, {display:%H:%M} МСК</time>'
    else:
        end_label = ESC(post.get("end_label", "До отдельного объявления"))
    urgent_attr = ' data-urgent' if status == "Скоро закончится" else ""
    return (f'<p class="event-period" data-event-schedule{start_attr}{end_attr}{open_attr}>'
            f'<span class="event-status" data-event-status{urgent_attr}>{status}</span>'
            f'<span class="event-dates">С {start_label} <span aria-hidden="true">→</span> {end_label}</span></p>')


NEWS_CARD_THEMES = (
    (r"ограничени.{0,15}аккаунт|обрабатывает данные|политик.{0,15}конфиденциальност", "Объявление", "7277"),
    (r"mycard|оплат", "Оплата", "6361"),
    (r"подбор серверов.*бездны", "Поле боя Бездны", "7267"),
    (r"пол[ея] боя бездны|бездна|бездны", "Поле боя Бездны", "7372"),
    (r"техработ|техобслуживан|обновление сервер", "Техработы", "6354"),
    (r"товары|магазин|лавка", "Магазин", "7373"),
    (r"билет|восстановлен|100 дням", "Награды", "7374"),
)
FEATURED_NEWS = {"Поле боя Бездны", "Магазин", "Награды"}


def news_card(post_id, post, category, art, style):
    image = ""
    if style != "notice":
        dedicated = f"media/news-cards/{post_id}.webp"
        high_priority = ' fetchpriority="high"' if style == "main-story" else ""
        loading = ' loading="lazy" decoding="async"' if style == "row" else ""
        if (SITE / dedicated).is_file():
            image = f'<img src="../{dedicated}" alt=""{loading}{high_priority}>'
        else:
            small = f"media/news-cards/theme/{art}-640.webp"
            large = f"media/news-cards/theme/{art}-1120.webp"
            checked_media(small)
            checked_media(large)
            sizes = "(max-width: 720px) 100vw, 680px" if style == "main-story" else "420px"
            image = (f'<img src="../{small}" srcset="../{small} 640w, ../{large} 1120w"'
                     f' sizes="{sizes}" alt=""{loading}{high_priority}>')
    heading = "h2" if style == "main-story" else "h3"
    published = date.fromisoformat(post["date"])
    return (f'<article class="{style}"><a href="{post_id}/">{image}<div class="copy">'
            f'<p class="meta"><span>{category}</span><time datetime="{published.isoformat()}">{published:%d.%m.%Y}</time></p>'
            f'<{heading}>{ESC(post["title"])}</{heading}>'
            f'<p class="summary">{ESC(post.get("summary", ""))}</p></div></a></article>')


def news_archive(cards):
    featured, regular, notices = [], [], []
    for post_id, post in cards:
        title = post["title"].casefold()
        category, art = next(((label, asset) for pattern, label, asset in NEWS_CARD_THEMES
                              if re.search(pattern, title)), ("Новость", "7277"))
        if category == "Объявление":
            notices.append(news_card(post_id, post, category, art, "notice"))
        elif category in FEATURED_NEWS and len(featured) < 3:
            style = "side-story" if featured else "main-story"
            featured.append(news_card(post_id, post, category, art, style))
        else:
            regular.append(news_card(post_id, post, category, art, "row"))
    sections = []
    if featured:
        side = f'<div class="lead-side">{"".join(featured[1:])}</div>' if len(featured) > 1 else ""
        sections.append(f'<div class="lead">{featured[0]}{side}</div>')
    if regular:
        sections.append(f'<section class="feed"><h2>Последние новости</h2>{"".join(regular)}</section>')
    if notices:
        sections.append(f'<details><summary>Объявления издателя ({len(notices)})</summary>{"".join(notices)}</details>')
    return "".join(sections)


def build_section(section, label, entries, routes):
    if not entries:
        return
    cards = []
    other_cards = []
    ongoing = []
    scheduled_cards = []
    now = datetime.now(timezone.utc)
    for post_id, post in sorted(entries.items(), key=lambda entry: (entry[1]["date"], entry[0]), reverse=True):
        if not post_id.isascii() or not post_id.isdigit():
            raise ValueError(f"Invalid post ID: {post_id}")
        original = post["source"]
        source_pattern = (r"https://architectgb\.drimage\.com/en/news/[a-z_]+/"
                          if section == "news" else
                          r"https://architectgb\.drimage\.com/en/event/event/(?:ing|end)/view/")
        if not re.fullmatch(source_pattern + post_id, original):
            raise ValueError(f"Invalid source URL for {post_id}: {original}")
        stamp = date.fromisoformat(post["date"]).strftime("%d.%m.%Y")
        status = ""
        if section == "events":
            start, end = event_schedule(post)
            status = event_metadata(post, start, end, now)
        reviewed = post["reviewed_images"]
        localized = post.get("localized_images", {})
        images = post.get("images", {})
        markdown = (SOURCE / f"{post_id}.md").read_text(encoding="utf-8-sig")
        nodes = MarkdownIt("commonmark").enable("table").parse(markdown)
        sources = set()
        for index, node in enumerate(nodes):
            children = node.children or []
            pictures = [child for child in children if child.type == "image"]
            if pictures:
                if len(children) != 1 or index == 0 or nodes[index - 1].type != "paragraph_open":
                    raise ValueError(f"Image must be in its own paragraph for {post_id}")
                sources.add(pictures[0].attrGet("src"))
        if sources - set(reviewed):
            raise ValueError(f"Images missing review for {post_id}: {sources - set(reviewed)}")
        for source in reviewed:
            checked_media(localized.get(source) or images.get(source))
        if post.get("cover"):
            checked_media(post["cover"])
            if post["cover"] not in (set(localized.values()) | set(images.values())):
                raise ValueError(f"Cover needs review for {post_id}")
        body, toc = article(post_id, post, routes)
        title = ESC(post["title"])
        summary = ESC(post.get("summary", ""))
        source_link = f'<p><a href="{ESC(original)}">Оригинал на сайте игры ↗</a></p>'
        aside = (f'<aside aria-label="Содержание"><details open><summary>Содержание</summary>'
                 f'<ol>{toc}</ol></details></aside>') if toc else ""
        article_html = (f'<main id="main" class="wrap article"><p><a href="../">← {label}</a></p>'
                        f'<p class="meta">{stamp}</p><h1>{title}</h1><p class="intro">{summary}</p>'
                        f'{status}{source_link}<div class="reading">{aside}<article class="story">{body}</article></div></main>')
        target = SITE / section / post_id / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(post["title"], article_html, "../../"), encoding="utf-8")
        if section == "events" and post.get("duplicate_of"):
            continue
        cover = f'<img src="../{ESC(post["cover"])}" alt="" width="1280" height="720">' if post.get("cover") else ""
        if section == "events":
            event_cover = event_card_cover(post_id, post)
            cover = f'<img src="../{event_cover}" alt="" loading="lazy" decoding="async">'
        meta_line = status or f'<p class="meta">{stamp}</p>'
        published = date.fromisoformat(post["date"])
        published_attr = f' data-event-published="{published.isoformat()}"' if section == "events" else ""
        card_html = (f'<article class="card"{published_attr}><a href="{post_id}/">{cover}<div>{meta_line}'
                     f'<h2>{title}</h2><p>{summary}</p><span class="read">Читать →</span></div></a></article>')
        if section != "events":
            cards.append((post_id, post))
        elif start and now < start:
            scheduled_cards.append(card_html)
        elif end and now < end:
            age = (now.astimezone(timezone(timedelta(hours=3))).date() - published).days
            new = 0 <= age < 7
            cards.append(((0, -published.toordinal(), end) if new else (1, 0, end), card_html))
        elif post.get("open_ended") and not end:
            ongoing.append(card_html)
        else:
            other_cards.append(card_html)
    heading = "Ивенты" if section == "events" else label
    page_class = " events-page" if section == "events" else " news-page"
    archive = f'<main id="main" class="wrap archive{page_class}"><div class="heading"><h1>{heading}</h1></div>'
    if section == "events":
        empty = " hidden" if cards else ""
        upcoming = "" if scheduled_cards else " hidden"
        active = "".join(card for _, card in sorted(cards, key=lambda item: item[0]))
        open_hidden = "" if ongoing else " hidden"
        others = "" if other_cards else " hidden"
        archive += (f'<section id="events-upcoming"{upcoming}><h2>Предстоящие</h2><div class="cards" id="events-scheduled">{"".join(scheduled_cards)}</div></section>'
                    f'<section id="events-new-section" hidden><h2>Новые</h2><div class="cards" id="events-new"></div></section>'
                    f'<section id="events-ending-section" hidden><h2>Скоро закончатся</h2><div class="cards" id="events-ending"></div></section>'
                    f'<section><h2>Также идут</h2><p id="events-empty"{empty}>Сейчас нет ивентов с фиксированной датой окончания.</p>'
                    f'<div class="cards" id="events-active">{active}</div></section>'
                    f'<section id="events-ongoing"{open_hidden}><h2>Без даты окончания</h2><div class="cards" id="events-open">{"".join(ongoing)}</div></section>'
                    f'<details id="events-other"{others}><summary>Архив и события с неполным расписанием</summary>'
                    f'<div class="cards" id="events-archive">{"".join(other_cards)}</div></details>')
    else:
        archive += news_archive(cards)
    archive += "</main>"
    (SITE / section / "index.html").write_text(layout(label, archive, "../"), encoding="utf-8")


def build(official, meta):
    routes = {post_id: f"patches/{post_id}/" for post_id in official if post_id in meta["patches"]}
    routes.update({post_id: f"{section}/{post_id}/" for section in SECTIONS for post_id in meta.get(section, {})})
    for section in SECTIONS:
        SITE_LINKS[section] = bool(meta.get(section))
    for section, label in SECTIONS.items():
        build_section(section, label, meta.get(section, {}), routes)
    patches = []
    for post_id, item in official.items():
        if not post_id.isascii() or not post_id.isdigit():
            raise ValueError(f"Некорректный ID патча: {post_id}")
        if post_id not in meta["patches"]:
            continue
        localized = meta["patches"][post_id]
        stamp = date.fromisoformat(item["date"])
        patches.append((post_id, {"title": f"Обновление от {stamp:%d.%m.%Y}", **localized,
                                  "date": stamp.strftime("%d.%m.%Y"), "sort": stamp,
                                  "official_title": item["official_title"]}))
    patches.sort(key=lambda pair: (pair[1]["sort"], int(pair[0])), reverse=True)
    links = []
    for post_id, patch in patches:
        source = f'{BASE}{UPDATES}/{post_id}'
        heading = (f'<p><a href="../../">← Все патчи</a></p><p class="meta">{patch["date"]}</p>'
                   f'<h1>{ESC(patch["title"])}</h1><p class="intro">{ESC(patch.get("summary", ""))}</p>'
                   f'<p><a href="{source}">Оригинал на сайте игры ↗</a></p>')
        content, toc = article(post_id, patch, routes)
        if toc:
            contents = (f'<aside aria-label="Содержание"><details open><summary>Содержание</summary>'
                        f'<ol>{toc}</ol></details></aside>')
        else:
            contents = ""
        heading += f'<div class="reading">{contents}<article class="story">{content}</article></div>'
        target = SITE / "patches" / post_id / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(patch["title"], f'<main id="main" class="wrap article">{heading}</main>', "../../"), encoding="utf-8")
        links.append(card(post_id, patch, True))
    for post_id in official.keys() - meta["patches"].keys():
        (SITE / "patches" / post_id / "index.html").unlink(missing_ok=True)
    index = ('<main id="main" class="wrap archive"><div class="heading"><h1>Обновления игры</h1></div>'
            f'<div class="cards">{"\n".join(links)}</div></main>')
    (SITE / "index.html").write_text(layout("Обновления игры", index), encoding="utf-8")
    coupons = SITE / "coupons"
    coupons.mkdir(exist_ok=True)
    content = (SOURCE / "coupons.html").read_text(encoding="utf-8")
    (coupons / "index.html").write_text(layout("Промокоды", content, "../"), encoding="utf-8")

def main():
    parser = argparse.ArgumentParser(description="Собрать архив патчей Architect RU")
    parser.add_argument("--refresh", action="store_true", help="свериться с официальной лентой")
    args = parser.parse_args()
    official = json.loads(OFFICIAL.read_text(encoding="utf-8"))
    meta = json.loads((SOURCE / "translations.json").read_text(encoding="utf-8"))
    if args.refresh:
        latest = refresh(official)
        if latest != official:
            OFFICIAL.write_text(json.dumps(latest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        official = latest
    build(official, meta)
    print(f"Готово: {len(official)} страниц патчей")

if __name__ == "__main__":
    main()
