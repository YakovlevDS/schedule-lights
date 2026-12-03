import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime, timedelta

QUEUES = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2",
          "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]

MONTHS_UK = [
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"
]

URL = "https://www.zoe.com.ua/outage/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "uk-UA,uk;q=0.9,ru;q=0.8",
}


def unknown_schedule():
    """Графік, коли дані недоступні — НЕ вважаємо, що світло є."""
    return {q: [{"time": "00:00 - 24:00", "status": "unknown"}] for q in QUEUES}


def unknown_structure(missing_tomorrow=True):
    return {
        "today": unknown_schedule(),
        "tomorrow": unknown_schedule(),
        "tomorrow_missing": missing_tomorrow,
        "data_available": False,
        "updated_at": datetime.utcnow().isoformat() + "Z",
    }


def fetch_schedule():
    try:
        response = requests.get(URL, headers=HEADERS, timeout=20)
        response.raise_for_status()
        response.encoding = "utf-8"
        return parse_html(response.text)
    except Exception as e:
        print(f"Помилка загрузки: {e}")
        return unknown_structure()


def parse_html(html_text):
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "header", "footer", "nav"]):
        tag.decompose()

    # Спочатку шукаємо статті/блоки контенту
    articles = soup.find_all(
        ["article", "div"],
        class_=re.compile(r"post|entry-content|news|content", re.I),
    )

    blocks = []
    for block in articles:
        text = block.get_text(separator=" ", strip=True)
        if "1.1" in text and "2.1" in text and text not in blocks:
            blocks.append(text)
            if len(blocks) >= 2:
                break

    if not blocks:
        text_all = soup.get_text(separator=" ", strip=True)
        if "1.1" in text_all:
            blocks = [text_all]

    if not blocks:
        return unknown_structure()

    tomorrow_day = (datetime.now() + timedelta(days=1)).day
    tomorrow_pattern = re.compile(
        rf"\b0?{tomorrow_day}\s+(?:{'|'.join(MONTHS_UK)}|\.\d{{2}})",
        re.IGNORECASE,
    )

    today_text = ""
    tomorrow_text = ""
    tomorrow_missing = True

    if len(blocks) >= 2:
        # Якщо перший блок — про завтра, міняємо місцями
        if tomorrow_pattern.search(blocks[0]):
            tomorrow_text, today_text = blocks[0], blocks[1]
        else:
            today_text, tomorrow_text = blocks[0], blocks[1]
        tomorrow_missing = False
    else:
        if tomorrow_pattern.search(blocks[0]):
            tomorrow_text = blocks[0]
            tomorrow_missing = False
        else:
            today_text = blocks[0]

    return {
        "today": extract_queues_from_text(today_text) if today_text else unknown_schedule(),
        "tomorrow": extract_queues_from_text(tomorrow_text) if tomorrow_text else unknown_schedule(),
        "tomorrow_missing": tomorrow_missing,
        "data_available": bool(today_text or tomorrow_text),
        "updated_at": datetime.utcnow().isoformat() + "Z",
    }


def extract_queues_from_text(raw_text):
    if not raw_text:
        return unknown_schedule()

    text = re.sub(r"\s+", " ", raw_text)
    # Уніфікуємо тире
    for dash in ["–", "—", "−", "‒", "―"]:
        text = text.replace(dash, "-")

    # Знаходимо позиції всіх черг у тексті
    positions = []
    for q in QUEUES:
        m = re.search(rf"(?<!\d){re.escape(q)}(?!\d)", text)
        if m:
            positions.append((m.start(), q))

    positions.sort()

    schedule = {q: unknown_schedule()[q] for q in QUEUES}

    for i, (start, q) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
        chunk = text[start:end]
        # Прибираємо саму назву черги на початку
        chunk = re.sub(rf"^\s*{re.escape(q)}\s*[:\-]?\s*", "", chunk)
        schedule[q] = extract_intervals(chunk)

    return schedule


def extract_intervals(text):
    if not text:
        return [{"time": "00:00 - 24:00", "status": "unknown"}]

    lower = text.lower()

    # Явно сказано, що відключень не буде
    if re.search(r"не планується|відсутні|без обмежень|не застосовуються", lower):
        return [{"time": "00:00 - 24:00", "status": "on"}]

    # Явно сказано, що буде відключення весь день
    if re.search(r"цілодобово|весь день|24 години", lower):
        return [{"time": "00:00 - 24:00", "status": "off"}]

    time_pattern = re.compile(
        r"(\d{1,2}:\d{2})\s*(?:-|до)\s*(\d{1,2}:\d{2})",
        re.IGNORECASE,
    )
    raw_times = time_pattern.findall(text)

    if not raw_times:
        return [{"time": "00:00 - 24:00", "status": "unknown"}]

    times = [(s.zfill(5), e.zfill(5)) for s, e in raw_times]
    times.sort(key=lambda x: x[0])

    intervals = []
    last_end = "00:00"

    for start, end in times:
        if start > last_end:
            intervals.append({"time": f"{last_end} - {start}", "status": "on"})
        intervals.append({"time": f"{start} - {end}", "status": "off"})
        if end > last_end:
            last_end = end

    if last_end < "24:00" and last_end != "00:00":
        intervals.append({"time": f"{last_end} - 24:00", "status": "on"})

    return intervals


if __name__ == "__main__":
    data = fetch_schedule()
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("schedule.json оновлено")
