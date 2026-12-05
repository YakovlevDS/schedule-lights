import requests
import json
import re
from datetime import datetime
from bs4 import BeautifulSoup

def parse_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
    except Exception as e:
        print(f"Помилка з'єднання: {e}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')
    text = soup.get_text(separator=' ')

    current_day = datetime.now().strftime("%-d") 
    months = {
        1:'січня', 2:'лютого', 3:'березня', 4:'квітня', 
        5:'травня', 6:'червня', 7:'липня', 8:'серпня', 
        9:'вересня', 10:'жовтня', 11:'листопада', 12:'грудня'
    }
    current_month = months[datetime.now().month]

    pattern = re.compile(rf"{current_day}\s+{current_month}.*?ГПВ.*?(?:Години відсутності.*?Черги|Години відсутності.*?1\.1:)(.*?)(?=\n\s*\n|\Z)", re.S | re.I)
    match = pattern.search(text)

    schedule = {}
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]

    if match:
        block = match.group(1)
        for q in queues:
            q_pattern = re.compile(rf"{re.escape(q)}:\s*([\d\s,:–-]+)")
            q_match = q_pattern.search(block)
            slots = []
            if q_match:
                ranges = q_match.group(1).replace('–', '-').split(',')
                for r in ranges:
                    if '-' in r:
                        parts = r.strip().split('-')
                        slots.append({"time": f"{parts[0].strip()} - {parts[1].strip()}", "status": "off"})
            schedule[q] = slots if slots else [{"time": "00:00 - 24:00", "status": "on"}]
    else:
        print("Не вдалося знайти блок з датою, встановлено значення за замовчуванням.")
        for q in queues:
            schedule[q] = [{"time": "00:00 - 24:00", "status": "on"}]

    output = {
        "today": schedule,
        "tomorrow": schedule,
        "tomorrow_missing": False
    }

    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=4)
    print("Файл schedule.json успішно оновлено.")

if __name__ == "__main__":
    parse_schedule()
