import requests
import json
import re
from bs4 import BeautifulSoup

def fetch_schedule():
    # Приклад використання телеграм-каналу Обленерго
    url = "https://t.me/s/zoe_official"
    try:
        response = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'})
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            messages = soup.find_all('div', class_='tgme_widget_message_text')
            if messages:
                latest_text = messages[-1].get_text()
                return parse_text(latest_text)
    except Exception as e:
        print(f"Error fetching data: {e}")
    return generate_default_schedule()

def parse_text(text):
    schedule = {}
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    
    for q in queues:
        pattern = rf"(?:Черга|Черги|Група)\s*{q}.*?(?:відключення|не буде|буде):?\s*(([0-9]{2}:[0-9]{2}\s*-\s*[0-9]{2}:[0-9]{2})(?:,?\s*[0-9]{2}:[0-9]{2}\s*-\s*[0-9]{2}:[0-9]{2})*)"
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            intervals_str = match.group(1)
            schedule[q] = parse_intervals(intervals_str, off=True)
        else:
            schedule[q] = [{"time": "00:00 - 24:00", "status": "on"}]
    return schedule

def parse_intervals(intervals_str, off=True):
    half_hours = set()
    matches = re.findall(r'([0-9]{2}:[0-9]{2})\s*-\s*([0-9]{2}:[0-9]{2})', intervals_str)
    for start, end in matches:
        sh, sm = map(int, start.split(':'))
        eh, em = map(int, end.split(':'))
        start_min = sh * 60 + sm
        end_min = eh * 60 + em
        if end_min <= start_min:
            end_min += 24 * 60
        for m in range(start_min, end_min, 30):
            half_hours.add(m % (24 * 60))

    active_slots = []
    for hr in range(24):
        for minute in [0, 30]:
            m = hr * 60 + minute
            is_off = m in half_hours
            status = 'off' if is_off else 'on'
            
            slot_start = f"{hr:02d}:{minute:02d}"
            next_m = m + 30
            next_hr = (next_m // 60) % 24
            next_min = next_m % 60
            slot_end = f"{next_hr:02d}:{next_min:02d}"
            
            if active_slots and active_slots[-1]['status'] == status:
                active_slots[-1]['time'] = f"{active_slots[-1]['time'].split(' - ')[0]} - {slot_end}"
            else:
                active_slots.append({"time": f"{slot_start} - {slot_end}", "status": status})
                
    return active_slots

def generate_default_schedule():
    queues = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    return {q: [{"time": "00:00 - 24:00", "status": "on"}] for q in queues}

if __name__ == "__main__":
    final_schedule = fetch_schedule()
    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(final_schedule, f, ensure_ascii=False, indent=2)
