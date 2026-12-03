import requests
import json
import re

def fetch_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    try:
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code == 200:
            return parse_html(response.text)
    except Exception as e:
        print("Помилка завантаження:", e)
    return generate_default_schedule()

def parse_html(html_text):
    schedule = {}
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    
    # Очищаємо текст від зайвих пробілів для легшого пошуку
    clean_text = ' '.join(html_text.split())
    
    for q in queues:
        # Шукаємо блок, що відповідає черзі
        pattern = re.escape(q) + r'[^.]*?\.(.*?)(?=\d\.\d|\Z)'
        match = re.search(pattern, clean_text)
        if match:
            content = match.group(1)
            schedule[q] = extract_intervals(content)
        else:
            schedule[q] = [{"time": "00:00 - 24:00", "status": "on"}]
            
    return schedule

def extract_intervals(text):
    if re.search(r'не планується|відсутні|без обмежень', text, re.IGNORECASE):
        return [{"time": "00:00 - 24:00", "status": "on"}]
        
    time_pattern = re.compile(r'(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})')
    times = time_pattern.findall(text)
    
    if not times:
        return [{"time": "00:00 - 24:00", "status": "off"}]

    intervals = []
    last_end = "00:00"
    
    for start, end in times:
        if start > last_end:
            intervals.append({"time": f"{last_end} - {start}", "status": "on"})
        intervals.append({"time": f"{start} - {end}", "status": "off"})
        last_end = end
        
    if last_end < "24:00":
        intervals.append({"time": f"{last_end} - 24:00", "status": "on"})
        
    return intervals

def generate_default_schedule():
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    return {q: [{"time": "00:00 - 24:00", "status": "on"}] for q in queues}

if __name__ == '__main__':
    data = fetch_schedule()
    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
