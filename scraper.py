import requests
import json
import re
from datetime import datetime
from bs4 import BeautifulSoup

def parse_schedule():
    url = "https://www.zoe.com.ua/outage/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
    except Exception as e:
        print(f"Помилка запиту до сайту: {e}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')
    content_div = soup.find('div', id='content') or soup.find('main') or soup.body
    text_content = content_div.text if content_div else response.text

    current_day_str = datetime.now().strftime("%d").lstrip('0')
    current_month_str = datetime.now().strftime("%B").lower()
    
    months_ua = {
        'january': 'січня', 'february': 'лютого', 'march': 'березня',
        'april': 'квітня', 'may': 'травня', 'june': 'червня',
        'july': 'липня', 'august': 'серпня', 'september': 'вересня',
        'october': 'жовтня', 'november': 'листопада', 'december': 'грудня'
    }
    ua_month = months_ua.get(current_month_str, '')

    pattern = re.compile(rf"ОНОВЛЕНО ГПВ НА.*?{current_day_str}.*?{ua_month}.*?Години відсутності електропостачання.*?\n(.*?)(?=\n##|\Z)", re.S | re.I)
    match = pattern.search(text_content)
    
    if not match:
        pattern_fallback = re.compile(rf"{current_day_str}.*?{ua_month}.*?ДІЯТИМУТЬ ГПВ.*?Години відсутності електропостачання.*?\n(.*?)(?=\n##|\Z)", re.S | re.I)
        match = pattern_fallback.search(text_content)

    schedule_parsed = {}
    if match:
        schedule_text = match.group(1).replace('\n', ' ')
        queue_pattern = re.compile(r'(\d\.\d):\s*([\d\s,:–-]+(?:(?!\d\.\d:|\Z).)*)')
        queue_matches = queue_pattern.findall(schedule_text)
        
        for q, times_str in queue_matches:
            cleaned_str = times_str.strip().replace('–', '-')
            intervals = [i.strip() for i in cleaned_str.split(',') if i.strip()]
            
            day_slots = []
            covers_full_day = False
            
            for interval in intervals:
                if '-' in interval:
                    parts = interval.split('-')
                    if len(parts) == 2:
                        start_t = parts[0].strip()
                        end_t = parts[1].strip()
                        day_slots.append({"time": f"{start_t} - {end_t}", "status": "off"})
                        if start_t in ["00:00", "00:30"] and end_t in ["23:30", "24:00"]:
                            covers_full_day = True

            if not day_slots or not covers_full_day:
                fallback_slots = []
                if not covers_full_day:
                    covered_minutes = [False] * 1440
                    for interval in intervals:
                        if '-' in interval:
                            parts = interval.split('-')
                            if len(parts) == 2:
                                s_h, s_m = map(int, parts[0].strip().split(':'))
                                e_h, e_m = map(int, parts[1].strip().split(':'))
                                s_min = s_h * 60 + s_m
                                e_min = e_h * 60 + e_m
                                for m in range(s_min, min(e_min, 1440)):
                                    covered_minutes[m] = True
                    
                    last_status = "on"
                    start_time = 0
                    for m in range(1440):
                        status = "off" if covered_minutes[m] else "on"
                        if status != last_status:
                            end_time = m
                            sh = f"{start_time//60:02d}:{start_time%60:02d}"
                            eh = f"{end_time//60:02d}:{end_time%60:02d}"
                            fallback_slots.append({"time": f"{sh} - {eh}", "status": last_status})
                            start_time = m
                            last_status = status
                    
                    sh = f"{start_time//60:02d}:{start_time%60:02d}"
                    fallback_slots.append({"time": f"{sh} - 24:00", "status": last_status})
                day_slots = fallback_slots

            schedule_parsed[q] = day_slots
    else:
        print("Не вдалося знайти актуальний графік для сьогоднішнього дня.")

    queues_list = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
    final_today = {}
    for q in queues_list:
        final_today[q] = schedule_parsed.get(q, [{"time": "00:00 - 24:00", "status": "on"}])

    output_data = {
        "today": final_today,
        "tomorrow": final_today,
        "tomorrow_missing": False
    }

    with open('schedule.json', 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=4)
    print("schedule.json успішно оновлено.")

if __name__ == "__main__":
    parse_schedule()
