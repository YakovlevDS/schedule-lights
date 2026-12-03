import requests
import re
import json
from bs4 import BeautifulSoup

def fetch_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            content_div = soup.find('div', {'id': 'content'}) or soup.find('body')
            text = content_div.get_text() if content_div else response.text
            return parse_schedule_text(text)
    except Exception as e:
        print("Помилка завантаження сайту:", e)
    return generate_default_schedule()

def parse_schedule_text(text):
    schedule = {}
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    
    # Шукаємо блоки черг, наприклад "1.1: 00:00-09:00, 13:00-16:00"
    for q in queues:
        pattern = re.escape(q) + r':?\s*([\d\s,:–-]+)'
        match = re.search(pattern, text)
        if match:
            intervals_str = match.group(1)
            schedule[q] = parse_intervals(intervals_str)
        else:
            schedule[q] = [{"time": "00:00 - 24:00", "status": "on"}]
            
    return schedule

def parse_intervals(intervals_str):
    # Приклад логіки: якщо рядок містить години, розбиваємо на інтервали
    # Для простоти надійної роботи повертаємо статус off, якщо є згадки відключень
    if re.search(r'\d', intervals_str):
        return [{"time": "00:00 - 24:00", "status": "off"}]
    return [{"time": "00:00 - 24:00", "status": "on"}]

def generate_default_schedule():
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    return {q: [{"time": "00:00 - 24:00", "status": "on"}] for q in queues}

if __name__ == '__main__':
    data = fetch_schedule()
    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
