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


# 최신 정책자금 뉴스: 정책자금 매칭 보드(briefing/lib.php)와 같은 방식. 구글 뉴스 RSS(키 불필요)에서 전 영업일부터의 기사 제목을 모은다.
NEWS_QUERIES = ["정책자금", "신용보증기금 보증", "기술보증기금", "중진공 정책자금", "소상공인 지원사업",
                "소상공인시장진흥공단", "중소벤처기업부 지원사업", "창업지원사업 공고"]
NEWS_PICK = {
    "자금·대출": ["정책자금", "융자", "대출", "보증", "금융지원", "금융 지원", "이차보전", "이자", "금리", "저리", "경영안정자금",
               "운전자금", "시설자금", "긴급자금", "자금 지원", "자금지원", "유동성"],
    "무상지원": ["지원금", "보조금", "무상", "바우처", "사업화", "출연", "창업패키지", "지원사업", "구축지원", "장려금", "사업비"],
}
NEWS_SKIP = re.compile(r"포럼|세미나|표창|장관상|수상|이사장|내정|후보|면담|취임|사기|횡령|검거|구속|전기요금|부고|인사\]")
NEWS_ACT = re.compile(r"확대|공급|신설|출시|신청|접수|모집|공고|개시|시행|협약|지원|억")
COLUMN = re.compile(r"^\[[^\]]*의 [^\]]*\]|칼럼|기고|사설|오피니언")  # 개인 칼럼·사설은 고객용에 맞지 않는다
BIZ = re.compile(r"소상공인|중소|中企|창업|벤처|자영업|사업자|정책자금|지원사업")  # 보충용 일반 기사는 사업자 관련만
FOREIGN = re.compile(r"\.vn\b|laodong|vnexpress|haber|vietnam|tuoitre|baomoi", re.I)  # 해외 매체


def news_type(title):
    for t, kws in NEWS_PICK.items():
        if any(k in title for k in kws):
            return t
    return None


def news_words(title):
    # 같은 소식 판별용 낱말 모음(두 글자 이상 한글·영문·숫자 덩어리)
    return set(re.findall(r"[가-힣A-Za-z0-9]{2,}", title))


def news_money(title):
    # 금액 낱말(430억원·2조3725억 등)을 '430억'처럼 맞춰 모은다. 같은 금액에 같은 기관이면 같은 소식이다.
    return {re.sub(r"[,\s]", "", m) for m in re.findall(r"\d[\d,]*(?:\.\d+)?\s*(?:조\s*\d[\d,]*\s*억|조|억|만)", title)}


def same_story(a, b):
    if len(a["_w"] & b["_w"]) / max(1, min(len(a["_w"]), len(b["_w"]))) >= 0.4:
        return True
    # 금액이 같고 앞머리 낱말(기관·회사 이름)이 같으면 같은 소식
    return bool(a["_m"] & b["_m"]) and bool(a["_head"] & b["_w"] or b["_head"] & a["_w"])


def fund_news(today, limit=10):
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    from urllib.parse import quote, urlparse
    # 전 영업일부터 모은다(월요일이면 금요일부터, 연휴 다음 날이면 연휴 전날부터)
    cut = today - timedelta(days=1)
    while day_off(cut):
        cut -= timedelta(days=1)
    spans = sorted({1, (today - cut).days + 1})  # 최근 1일 검색을 함께 돌려 최신 기사가 묻히지 않게 한다
    seen, rows, errs = set(), [], 0
    for q in NEWS_QUERIES:
        for span in spans:
            try:
                root = ET.fromstring(get("https://news.google.com/rss/search?q=" + quote(q + f" when:{span}d") + "&hl=ko&gl=KR&ceid=KR:ko"))
            except Exception:
                errs += 1
                continue
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                src = (it.findtext("source") or "").strip()
                if src and title.endswith(" - " + src):
                    title = title[: -len(src) - 3].strip()
                if src.startswith("http"):
                    src = urlparse(src).netloc.removeprefix("www.")
                key = re.sub(r"\s+", "", title)[:30]
                if not title or key in seen or FOREIGN.search(src) or COLUMN.search(title) or NEWS_SKIP.search(title):
                    continue
                seen.add(key)
                try:
                    ts = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
                except Exception:
                    continue
                if ts.date() < cut:
                    continue
                t = news_type(title)
                if not t and not BIZ.search(title):
                    continue
                rows.append({"title": title, "url": it.findtext("link"), "source": src, "time": ts.strftime("%m/%d %H:%M"),
                             "type": t or "정책", "_score": (2 if NEWS_ACT.search(title) else 1) if t else 0,
                             "_ts": ts.isoformat(), "_w": news_words(title), "_m": news_money(title),
                             "_head": set(re.findall(r"[가-힣A-Za-z0-9]{2,}", title)[:1])})
    if not rows and errs:
        raise RuntimeError("뉴스 수집 실패")
    # 자금·대출·무상지원 기사를 먼저(바로 활용할 소식이 위), 같은 점수는 최신순. 같은 소식을 여러 매체가 실었으면 하나만 둔다.
    rows.sort(key=lambda r: (r["_score"], r["_ts"]), reverse=True)
    items = []
    for r in rows:
        if any(same_story(r, k) for k in items):
            continue
        items.append(r)
        if len(items) == limit:
            break
    for r in items:
        for k in ("_score", "_ts", "_w", "_m", "_head"):
            r.pop(k)
    return {"collected": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "since": cut.isoformat(), "found": len(rows), "items": items}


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
    try:
        data["fundNews"] = fund_news(today)
    except Exception as e:
        data["fundNews"] = None
        data["errors"].append(f"fundNews: {e}")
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
