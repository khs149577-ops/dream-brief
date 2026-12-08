#!/usr/bin/env bash
# 원자료 수집(collect.yml)을 push로 바로 깨우고 오늘 원자료가 올 때까지 최대 6분 기다리는 스크립트
# GitHub 예약(cron)은 몇 시간씩 늦거나 건너뛰지만, push로 시작하는 작업은 몇 초 안에 돈다.
cd "$(dirname "$0")/.." || exit 2
D=$(TZ=Asia/Seoul date +%F)
REQ=$(TZ=Asia/Seoul date +%FT%H:%M)
git pull -q --rebase origin main
echo "$REQ" > data/collect-request.txt
git add data/collect-request.txt
git commit -qm "수집 요청 $D"
for i in 1 2 3; do
  git push -q origin HEAD:main && break
  sleep 3
  git pull -q --rebase origin main
done
for i in $(seq 1 36); do
  git fetch -q origin main
  GOT=$(git show "origin/main:data/$D.json" 2>/dev/null | grep -m1 -oE '"collectedAt": "[^"]{16}' | cut -d'"' -f4)
  if [[ -n "$GOT" && ! "$GOT" < "$REQ" ]]; then
    git pull -q --rebase origin main
    echo "OK data/$D.json ($GOT 수집)"
    exit 0
  fi
  sleep 10
done
git pull -q --rebase origin main
if [ -f "data/$D.json" ]; then echo "OLD data/$D.json (새 수집은 안 왔고, 앞서 모은 오늘 원자료가 있음)"; exit 0; fi
echo "NONE 오늘 원자료 없음. 가장 최근: $(ls data/20*.json | tail -1)"
exit 1
