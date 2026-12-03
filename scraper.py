import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime, timedelta

def fetch_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept-Language': 'uk-UA,uk;q=0.9,ru;q=0.8'
    }
    
    # Вкажіть тут IP та порт проксі-сервера в Україні
    proxies = {
        'http': 'http://ВАШ_УКРАЇНСЬКИЙ_IP:ПОРТ',
        'https': 'http://ВАШ_УКРАЇНСЬКИЙ_IP:ПОРТ'
    }
    
    try:
        # Додано використання проксі та збільшено тайм-аут до 30 секунд
        response = requests.get(url, headers=headers, proxies=proxies, timeout=30)
        response.raise_for_status()
        response.encoding = 'utf-8'
        return parse_html(response.text)
    except Exception as e:
        print(f"Помилка завантаження через проксі: {e}")
        return generate_default_schedule_structure()

# ... решта функцій parse_html та extract_queues_from_text залишаються без змін ...

def generate_default_schedule_structure():
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    def_q = [{"time": "00:00 - 24:00", "status": "on"}]
    return {
        "today": {q: def_q for q in queues},
        "tomorrow": {q: def_q for q in queues},
        "tomorrow_missing": True
    }

def parse_html(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    for tag in soup(['script', 'style', 'header', 'footer', 'nav']):
        tag.decompose()

    articles = soup.find_all(['article', 'div'], class_=re.compile(r'post|entry-content|news|content', re.I))
    
    schedule_blocks = []
    for block in articles:
        text = block.get_text(separator=' ', strip=True)
        if '1.1' in text and '2.1' in text and text not in schedule_blocks:
            schedule_blocks.append(text)
            if len(schedule_blocks) >= 2:
                break

    if not schedule_blocks:
        text_all = soup.get_text(separator=' ', strip=True)
        schedule_blocks = [text_all] if ('1.1' in text_all) else []

    if not schedule_blocks:
        return generate_default_schedule_structure()

    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    tomorrow_day = str((datetime.now() + timedelta(days=1)).day)
    
    today_text = schedule_blocks[0]
    tomorrow_text = ""
    tomorrow_missing = True

    if len(schedule_blocks) >= 2:
        if re.search(rf'\b0?{tomorrow_day}\s+(?:грудня|січня|лютого|березня|квітня|травня|червня|липня|серпня|вересня|жовтня|листопада|\.\d{{2}})', schedule_blocks[0], re.I):
            tomorrow_text = schedule_blocks[0]
            today_text = schedule_blocks[1]
            tomorrow_missing = False
        else:
            today_text = schedule_blocks[0]
            tomorrow_text = schedule_blocks[1]
            tomorrow_missing = False
    else:
        if re.search(rf'\b0?{tomorrow_day}\s+(?:грудня|січня|лютого|березня|квітня|травня|червня|липня|серпня|вересня|жовтня|листопада|\.\d{{2}})', schedule_blocks[0], re.I):
            tomorrow_text = schedule_blocks[0]
            today_text = ""
            tomorrow_missing = False

    return {
        "today": extract_queues_from_text(today_text, queues),
        "tomorrow": extract_queues_from_text(tomorrow_text, queues) if not tomorrow_missing else generate_default_queues(queues),
        "tomorrow_missing": tomorrow_missing
    }

def generate_default_queues(queues):
    return {q: [{"time": "00:00 - 24:00", "status": "on"}] for q in queues}

def extract_queues_from_text(raw_text, queues):
    if not raw_text:
        return generate_default_queues(queues)

    clean_text = re.sub(r'\s+', ' ', raw_text)
    clean_text = clean_text.replace('–', '-').replace('—', '-').replace('−', '-')

    schedule = {}
    for i, q in enumerate(queues):
        next_q = queues[i + 1] if i + 1 < len(queues) else r'(?:У разі|За розпорядженням|Актуальну|Слідкуйте|$)'
        pattern = rf'(?:Черга\s*)?{re.escape(q)}\s*[:\-–]?\s*(.*?)(?=(?:Черга\s*)?{next_q})'
        match = re.search(pattern, clean_text, re.IGNORECASE)
        
        if match:
            schedule[q] = extract_intervals(match.group(1))
        else:
            schedule[q] = [{"time": "00:00 - 24:00", "status": "on"}]

    return schedule

def extract_intervals(text):
    if re.search(r'не планується|відсутні|без обмежень|не застосовуються', text, re.IGNORECASE):
        return [{"time": "00:00 - 24:00", "status": "on"}]

    time_pattern = re.compile(r'(?:з\s*)?(\d{1,2}:\d{2})\s*(?:-|до)\s*(\d{1,2}:\d{2})', re.IGNORECASE)
    raw_times = time_pattern.findall(text)

    if not raw_times:
        return [{"time": "00:00 - 24:00", "status": "on"}]

    times = [(start.zfill(5), end.zfill(5)) for start, end in raw_times]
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

if __name__ == '__main__':
    data = fetch_schedule()
    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
