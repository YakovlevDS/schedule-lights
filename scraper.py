import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

URL = "https://www.zoe.com.ua/outage/"
OUT_FILE = "schedule.json"
DEBUG_FILE = "debug_page.html"
TZ = ZoneInfo("Europe/Kyiv")  # GitHub Actions работает в UTC, а дни нужны по Киеву

QUEUES = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2",
          "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]

MONTHS = {
    "січня": 1, "лютого": 2, "березня": 3, "квітня": 4, "травня": 5, "червня": 6,
    "липня": 7, "серпня": 8, "вересня": 9, "жовтня": 10, "листопада": 11, "грудня": 12,
}

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.7",
    "Cache-Control": "no-cache",
}

# Метка очереди: "Черга 1.1", "1.1:", "▪️ Черга 1.1 з 00:00 ..."
# (?<![\d.,]) и (?!\d) отсекают куски дат и времени вроде 21.11, 1.12, 2.2026
LABEL_RE = re.compile(
    r"(?<![\d.,:])(?:[Чч]ерга\s*|[Гг]рупа\s*|[Пп]ідчерга\s*)?([1-6]\.[12])(?!\d)"
    r"(?=[\s:\-.(]*(?:з\s+|із\s+)?(?:\d{1,2}:\d{2}|не\s|без\s|відсутн|відключ|електро|світл))"
)

TERMINATORS_RE = re.compile(
    r"У разі|За розпорядженням|Актуальну|Слідкуйте|Попереджаємо|Будь ласка|"
    r"Графік може|Просимо|Увага|Читайте також|Поділитися",
    re.IGNORECASE,
)

TIME_RANGE_RE = re.compile(
    r"(\d{1,2}):(\d{2})\s*(?:-|до|по)\s*(\d{1,2}):(\d{2})", re.IGNORECASE
)

DATE_RE = re.compile(
    r"(?<![\d.])(\d{1,2})\s+(" + "|".join(MONTHS) + r")(?:\s+(\d{4}))?"
    r"|(?<![\d.])(\d{1,2})\.(0[1-9]|1[0-2])(?:\.(\d{4}|\d{2}))?(?![\d:])",
    re.IGNORECASE,
)


# ───────────────────────── загрузка ─────────────────────────

def fetch(url, retries=3):
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            print(f"[fetch] {url} -> HTTP {r.status_code}, {len(r.content)} bytes "
                  f"(attempt {attempt})")
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r.text
        except requests.RequestException as e:
            print(f"[fetch] {url} -> ошибка: {e} (attempt {attempt})")
        time.sleep(3 * attempt)
    return None


# ───────────────────────── парсинг ─────────────────────────

def html_to_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer"]):
        tag.decompose()  # header НЕ удаляем: в нём часто стоит заголовок поста с датой
    text = soup.get_text(separator=" ", strip=True)
    text = text.replace("–", "-").replace("—", "-").replace("−", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text), soup


def pick_year(day, month, year_str, today):
    if year_str:
        y = int(year_str)
        return y + 2000 if y < 100 else y
    # без года: берём тот год, при котором дата ближе всего к сегодня (переход декабрь/январь)
    best = None
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if best is None or abs((d - today).days) < abs((best - today).days):
            best = d
    return best.year if best else today.year


def find_date(window, today):
    """Последняя дата, упомянутая в тексте перед блоком очередей."""
    found = None
    for m in DATE_RE.finditer(window):
        try:
            if m.group(2):
                day, month, ys = int(m.group(1)), MONTHS[m.group(2).lower()], m.group(3)
            else:
                day, month, ys = int(m.group(4)), int(m.group(5)), m.group(6)
            found = date(pick_year(day, month, ys, today), month, day)
        except (ValueError, KeyError):
            continue
    return found


def to_min(h, m):
    return int(h) * 60 + int(m)


def fmt(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def extract_intervals(segment):
    """Текст очереди -> список {'time': 'HH:MM - HH:MM', 'status': 'on'|'off'}."""
    off = []
    for h1, m1, h2, m2 in TIME_RANGE_RE.findall(segment):
        s, e = to_min(h1, m1), to_min(h2, m2)
        if not (0 <= s <= 1440 and 0 <= e <= 1440):
            continue
        if e == 0:                       # "21:00 - 00:00" -> до конца суток
            e = 1440
        if e > s:
            off.append((s, e))
        elif e < s:                      # "22:00 - 02:00" через полночь
            off.append((s, 1440))
            off.append((0, e))

    if not off:
        return [{"time": "00:00 - 24:00", "status": "on"}]

    off.sort()
    merged = [list(off[0])]
    for s, e in off[1:]:
        if s <= merged[-1][1]:           # пересекаются или стыкуются
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    result, cur = [], 0
    for s, e in merged:
        if s > cur:
            result.append({"time": f"{fmt(cur)} - {fmt(s)}", "status": "on"})
        result.append({"time": f"{fmt(s)} - {fmt(e)}", "status": "off"})
        cur = e
    if cur < 1440:
        result.append({"time": f"{fmt(cur)} - 24:00", "status": "on"})
    return result


def parse_blocks(flat_text, today):
    """Находит все блоки '1.1 ... 6.2' и определяет дату каждого."""
    labels = list(LABEL_RE.finditer(flat_text))

    # группируем: новый блок начинается, когда очередь повторяется
    groups, cur, seen = [], [], set()
    for m in labels:
        q = m.group(1)
        if q in seen:
            groups.append(cur)
            cur, seen = [], set()
        cur.append(m)
        seen.add(q)
    if cur:
        groups.append(cur)

    blocks, prev_end = [], 0
    for g in groups:
        if len(g) < 6:  # шум: упоминание пары очередей в тексте
            continue
        queues = {}
        for i, m in enumerate(g):
            end = g[i + 1].start() if i + 1 < len(g) else len(flat_text)
            seg = flat_text[m.end():end]
            t = TERMINATORS_RE.search(seg)
            if t:
                seg = seg[:t.start()]
            queues[m.group(1)] = extract_intervals(seg[:400])
        window = flat_text[max(prev_end, g[0].start() - 600):g[0].start()]
        blocks.append({"date": find_date(window, today), "queues": queues})
        prev_end = g[-1].end()
    return blocks


def full_queues(partial):
    return {q: partial.get(q, [{"time": "00:00 - 24:00", "status": "on"}]) for q in QUEUES}


def candidate_links(soup, base):
    host = urlparse(base).netloc
    urls = []
    for a in soup.find_all("a", href=True):
        label = a.get_text(" ", strip=True)
        if not re.search(r"графік|відключен|гпв", label, re.IGNORECASE):
            continue
        u = urljoin(base, a["href"])
        if urlparse(u).netloc == host and u.rstrip("/") != base.rstrip("/") and u not in urls:
            urls.append(u)
    return urls[:6]


def load_previous():
    try:
        with open(OUT_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def build(html, now=None, follow_links=True):
    now = now or datetime.now(TZ)
    today = now.date()
    tomorrow = today + timedelta(days=1)

    flat, soup = html_to_text(html)
    blocks = parse_blocks(flat, today)

    if not blocks and follow_links:
        for link in candidate_links(soup, URL):
            sub = fetch(link, retries=2)
            if sub:
                sub_flat, _ = html_to_text(sub)
                blocks += parse_blocks(sub_flat, today)
            if blocks:
                break

    print(f"[parse] блоков: {len(blocks)}, даты: {[str(b['date']) for b in blocks]}")
    if not blocks:
        return None

    dated = [b for b in blocks if b["date"]]
    if dated:
        today_b = next((b for b in dated if b["date"] == today), None)
        tomorrow_b = next((b for b in dated if b["date"] == tomorrow), None)
    else:  # дат на странице нет — как раньше: первый блок = сегодня, второй = завтра
        today_b = blocks[0]
        tomorrow_b = blocks[1] if len(blocks) > 1 else None

    # если сегодняшнего блока уже нет на сайте — берём то, что раньше было «завтра»
    prev = load_previous()
    prev_dates = prev.get("dates", {})
    today_q = tomorrow_q = None
    if today_b:
        today_q = today_b["queues"]
    elif prev_dates.get("today") == str(today):
        today_q = prev.get("today")
    elif prev_dates.get("tomorrow") == str(today):
        today_q = prev.get("tomorrow")

    if tomorrow_b:
        tomorrow_q = tomorrow_b["queues"]

    if today_q is None and tomorrow_q is None:
        print("[parse] на странице нет графиков ни на сегодня, ни на завтра")
        return None
    if today_q is None:
        print("[parse] ВНИМАНИЕ: графика на сегодня нет, ставлю «свет есть»")

    return {
        "today": full_queues(today_q or {}),
        "tomorrow": full_queues(tomorrow_q or {}),
        "tomorrow_missing": tomorrow_q is None,
        "dates": {"today": str(today), "tomorrow": str(tomorrow)},
    }


def main():
    if len(sys.argv) > 1:  # локальная проверка: python scraper.py page.html
        with open(sys.argv[1], encoding="utf-8") as f:
            html = f.read()
    else:
        html = fetch(URL)
        if html is None:
            print("Не удалось загрузить страницу. schedule.json НЕ изменён.")
            sys.exit(1)
        with open(DEBUG_FILE, "w", encoding="utf-8") as f:
            f.write(html)

    data = build(html)
    if data is None:
        print("Не удалось распознать графики. schedule.json НЕ изменён. "
              f"Смотри {DEBUG_FILE}.")
        sys.exit(1)

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("schedule.json обновлён")


if __name__ == "__main__":
    main()
