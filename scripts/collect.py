# 사업자 브리핑에 쓸 원자료(지원사업 공고·네이버 많이 본 뉴스·오늘 일진)를 모아 data/YYYY-MM-DD.json으로 저장하는 스크립트
# GitHub Actions에서 매일 새벽에 실행한다. 사용: python scripts/collect.py [YYYY-MM-DD]
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}
# [하우그로우] 정부지원사업 공고 마감 캘린더(공개). 종일 일정의 시작 날짜가 마감일이다.
ICS_URL = ("https://calendar.google.com/calendar/ical/"
           "c_3625e87541f8b885fa48a9e85d4dda73ceec994c2fdc4d5443a989fd891bb51c%40group.calendar.google.com/public/basic.ics")
RANK_URL = "https://news.naver.com/main/ranking/popularDay.naver"
PRESS = ["연합뉴스", "KBS", "SBS", "MBC", "JTBC", "YTN", "조선일보", "중앙일보", "동아일보", "한겨레", "경향신문",
         "한국일보", "한국경제", "매일경제", "머니투데이", "서울경제", "이데일리", "파이낸셜뉴스", "뉴시스", "뉴스1", "연합뉴스TV"]
PERSONAL = re.compile(r"어촌\s*정착|귀농|귀어|영화제|축제|관광객|여행사")
# 머리 명화 그림 2주(월~금 10칸) 요일표. 2026-12-07(월)이 1주차 월요일. 브리핑은 영업일에만 만든다.
PAINTING_ANCHOR = date(2026, 12, 7)
PAINTINGS = [  # (파일 이름, 주제)
    ("03-sunrise", "희망·새 출발"), ("02-seed", "시작·성장"), ("01-mountain-path", "끈기·꾸준함"),
    ("04-wave", "도전·용기"), ("05-shooting-star", "행운·소망"),
    ("06-lighthouse", "방향·믿음"), ("09-geese", "동행·협력"), ("07-plum", "위기 극복·인내"),
    ("10-crane", "꿈·도약"), ("08-harvest", "결실·보람"),
]


def get(url):
    # 네이버는 접속 위치에 따라 EUC-KR로 응답하므로 응답의 문자 집합을 따라 디코딩한다.
    req = urllib.request.Request(url, headers={**UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw, charset = r.read(), r.headers.get_content_charset()
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4000], re.I)
        charset = m.group(1).decode() if m else None
    for enc in [charset, "utf-8", "cp949"]:
        if not enc:
            continue
        try:
            return raw.decode("cp949" if enc.lower() in ("euc-kr", "ks_c_5601-1987") else enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def parse_ics(text):
    text = re.sub(r"\r?\n[ \t]", "", text)  # 접힌 줄 펴기
    events = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        ev = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            ev[key.split(";")[0]] = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").strip()
        events.append(ev)
    return events


def grants(today):
    out = {"new": [], "closing": [], "newPersonal": [], "newRegisteredOn": None}
    week = today + timedelta(days=7)
    for ev in parse_ics(get(ICS_URL)):
        ds = ev.get("DTSTART", "")
        if not re.fullmatch(r"\d{8}", ds):  # 특강 같은 시간 일정은 공고가 아니다
            continue
        deadline = datetime.strptime(ds, "%Y%m%d").date()
        if deadline < today:
            continue
        created = None
        if ev.get("CREATED"):
            created = datetime.strptime(ev["CREATED"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(KST).date()
        desc = ev.get("DESCRIPTION", "")
        lines = [l.strip() for l in desc.splitlines() if l.strip()]
        url = next((l for l in lines if l.startswith("http")), None)
        info = next((l for l in lines if not l.startswith("http")), "")
        org, _, amount = info.partition(" · ")
        item = {"title": ev.get("SUMMARY", ""), "deadline": deadline.isoformat(), "dday": (deadline - today).days,
                "org": org or None, "amount": amount or None, "url": url,
                "registered": created.isoformat() if created else None}
        personal = bool(PERSONAL.search(item["title"]))
        if created and (today - created).days <= 7:
            (out["newPersonal"] if personal else out["new"]).append(item)
        if deadline <= week and not personal:
            out["closing"].append(item)
    for k in ("new", "closing", "newPersonal"):
        out[k].sort(key=lambda x: (x["deadline"], x["title"]))
    regs = sorted({x["registered"] for x in out["new"] if x["registered"]})
    out["newRegisteredOn"] = regs[-1] if regs else None
    return out


def naver_ranking(day):
    html = get(RANK_URL + "?date=" + day.strftime("%Y%m%d"))
    rows = []
    for box in html.split('class="rankingnews_box"')[1:]:
        m = re.search(r'rankingnews_name">([^<]+)<', box)
        press = m.group(1).strip() if m else ""
        if press not in PRESS:
            continue
        for rank, a in enumerate(re.findall(r'<a href="(https://n\.news\.naver\.com/article/[^"?]+)[^"]*"[^>]*class="list_title[^"]*"[^>]*>([^<]+)<', box)[:5], 1):
            rows.append({"press": press, "rank": rank, "title": a[1].strip(), "url": a[0]})
    return rows


def ilgin(day):
    n = (10 + (day - date(1900, 1, 1)).days) % 60
    gan, ji = "갑을병정무기경신임계", "자축인묘진사오미신유술해"
    gan_h, ji_h = "甲乙丙丁戊己庚辛壬癸", "子丑寅卯辰巳午未申酉戌亥"
    return {"ko": gan[n % 10] + ji[n % 12], "hanja": gan_h[n % 10] + ji_h[n % 12], "branch": ji[n % 12]}


def day_off(day):
    # 주말·공휴일(data/holidays.json)·임시공휴일(data/holidays-extra.txt)이면 그 이름을, 영업일이면 None을 돌려준다.
    if day.weekday() >= 5:
        return "주말"
    iso = day.isoformat()
    hol = json.loads((ROOT / "data" / "holidays.json").read_text(encoding="utf-8"))["holidays"]
    if iso in hol:
        return hol[iso]
    for line in (ROOT / "data" / "holidays-extra.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith(iso):
            return line[len(iso):].strip() or "휴무일"
    return None


def painting(day):
    week = ((day - PAINTING_ANCHOR).days // 7) % 2  # 0 = 1주차, 1 = 2주차
    slot = week * 5 + min(day.weekday(), 4)  # 토·일은 금요일 칸
    name, theme = PAINTINGS[slot]
    return {"file": name, "theme": theme, "week": week + 1, "slot": slot + 1}


def main():
    today = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.now(KST).date()
    off = day_off(today)
    if off:
        print(json.dumps({"skip": today.isoformat(), "reason": off}, ensure_ascii=True))
        return
    data = {"date": today.isoformat(), "weekday": "월화수목금토일"[today.weekday()],
            "collectedAt": datetime.now(KST).isoformat(timespec="minutes"), "ilgin": ilgin(today), "painting": painting(today), "errors": []}
    try:
        data["grants"] = grants(today)
    except Exception as e:
        data["grants"] = None
        data["errors"].append(f"grants: {e}")
    data["naverRanking"] = {}
    for label, d in (("today", today), ("yesterday", today - timedelta(days=1))):
        try:
            data["naverRanking"][label] = naver_ranking(d)
        except Exception as e:
            data["naverRanking"][label] = []
            data["errors"].append(f"naver {label}: {e}")
    path = ROOT / "data" / f"{today.isoformat()}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    g = data["grants"] or {}
    print(json.dumps({"file": path.name, "new": len(g.get("new", [])), "closing": len(g.get("closing", [])),
                      "rankToday": len(data["naverRanking"]["today"]), "rankYesterday": len(data["naverRanking"]["yesterday"]),
                      "errors": data["errors"]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
