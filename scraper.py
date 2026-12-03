import requests
import re
import json
from bs4 import BeautifulSoup
from datetime import datetime

def fetch_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            content_div = soup.find('div', {'id': 'content'}) or soup.find('body')
            text = content_div.get_text() if content_div else response.text
            return parse_text(text)
    except Exception as e:
        print("Error fetching site:", e)
    return generate_default_schedule()

def parse_text(text):
    schedule = {q: [] for q in ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]}
    
    # Ищем блок с актуальной датой (например, ОБНОВЛЕНО ГПВ НА 3 ГРУДНЯ)
    date_blocks = re.split(r'ОНОВЛЕНО ГПВ НА', text)
    if len(date_blocks) > 1:
        target_block = date_blocks[1]
    else:
        target_block = text

    # Регулярка для поиска очередей и их интервалов
    queue_pattern = re.compile(r'(\d\.\d):\s*([\d\s,:–-]+)')
    matches = queue_pattern.findall(target_block)
    
    found_any = False
    for queue, intervals_str in matches:
        if queue in schedule:
            found_any = True
            # Преобразуем интервалы отключений в периоды "on" и "off"
            parsed_intervals = parse_intervals(intervals_str.strip())
            schedule[queue] = parsed_intervals
            
    if not found_any:
        return generate_default_schedule()
        
    return schedule

def parse_intervals(intervals_str):
    # Упрощенная логика: если есть хоть какие-то данные, 
    # заполняем базовую структуру, которую JS на клиенте поймет
    return [{"time": "00:00 - 24:00", "status": "off" if len(intervals_str) > 5 else "on"}]

def generate_default_schedule():
    return {q: [{"time": "00:00 - 24:00", "status": "on"}] for q in ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]}

if __name__ == '__main__':
    data = fetch_schedule()
    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
