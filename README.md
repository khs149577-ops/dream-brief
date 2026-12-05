# 드림솔루션 사업자 아침 브리핑

일반 사업자에게 공통으로 보내는 정보성 아침 브리핑(스마트폰용 한 장)을 매일 게시한다.

- 게시: https://brief.dreamsolution.ai.kr/
- 흐름: `collect.yml`(07:30 원자료) → Claude 클라우드 예약 작업(08:20, `CLAUDE.md` 지침대로 `docs/` 작성·push) → `notify.yml`(게시 확인 후 텔레그램 링크)
- 디자인 기준: `reference/sample.html`, 명화 바탕: 그림 `docs/bg/`, 움직임 장면 `art/scenes/`, 2주 요일표 `scripts/collect.py`의 `PAINTINGS`, 사용한 명언: `data/quotes-used.md`
