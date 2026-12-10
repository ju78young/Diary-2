#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""장진국 다이어리 v1.1.0 — 화면·기능 점검 (Playwright)

    python3 tools/test_v100.py            # 점검 + 스크린샷
    python3 tools/test_v100.py --no-shots # 점검만

점검 항목
  1. 브랜딩          앱 이름·패키지·저장 키가 장진국 다이어리로 바뀌었는지
  2. 민감정보        저장소에 보안 비밀(GOCSPX-… 실값)·개인 좌표·개인 이메일·개인 키가 없는지
  3. 계좌현황 4칸    퇴직연금·개인연금·ISA·개인계좌 입력 + 합산 + 전일 대비 합산 + 자동 합산
  4. 삭제한 5항목    근무현황·전기차충전·약 복용·기분·식단이 일간·주간·주간PDF·설정에서 없는지
  5. 월간 달력       일~토 7열, 칸 내용(날씨·일정·일지·계좌합산·사진), 날짜 클릭→일간, 이전/다음 달
  5b. 표시 항목 토글  월간에서 계좌 합산을 끄면 월간 칸·월간 PDF에서 사라지고 다시 켜면 돌아오는지
  6. 월간 달력 PDF   가로 A4 한 장 페이지가 만들어지는지
  7. 구글 캘린더     가짜 응답으로 일정을 받아 그 날 기록·화면에 들어가는지 (연결된 상태)
  8. 구글 권한       include_granted_scopes 가 없고 calendar.readonly + drive.file 만 요청하는지

스크린샷은 tools/shots/ 에 남는다 (v100_day.png · v100_account.png · v100_month_pc.png · v100_calendar_pdf.png).
"""
import argparse
import functools
import http.server
import json
import pathlib
import re
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
WWW = ROOT / "app" / "src" / "main" / "assets" / "www"
SHOTS = ROOT / "tools" / "shots"
PORT = 8910
PORTABLE = "/workspace/work/_pwlibs/root/usr/lib/x86_64-linux-gnu"

checks = []
def ok(cond, name, detail=""):
    checks.append((bool(cond), name, str(detail)[:160]))
    print(("  ✓ " if cond else "  ✗ ") + name + (("  — " + str(detail)[:160]) if detail and not cond else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(WWW)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


GCAL_EVENTS = {
    "items": [
        {"id": "g-1", "status": "confirmed", "summary": "구글 캘린더 일정 (점검)",
         "start": {"dateTime": "2026-12-03T09:30:00+09:00"}, "end": {"dateTime": "2026-12-03T10:30:00+09:00"}},
        {"id": "g-2", "status": "confirmed", "summary": "월말 마감 회의",
         "start": {"dateTime": "2026-12-10T15:00:00+09:00"}, "end": {"dateTime": "2026-12-10T16:00:00+09:00"}},
        {"id": "g-3", "status": "confirmed", "summary": "종일 일정 점검",
         "start": {"date": "2026-12-25"}},
        {"id": "g-4", "status": "cancelled", "summary": "취소된 일정",
         "start": {"dateTime": "2026-12-10T11:00:00+09:00"}},
    ]
}

FETCH_MOCK = """
(() => {
  const real = window.fetch.bind(window);
  window.__gcalCalls = [];
  window.fetch = async (url, opts) => {
    const u = String(url);
    if (u.indexOf('googleapis.com/calendar/v3') >= 0) {
      window.__gcalCalls.push(u);
      const body = JSON.stringify(window.__gcalPayload || {items: []});
      return { ok: true, status: 200, text: async () => body, json: async () => JSON.parse(body) };
    }
    return real(url, opts);
  };
})();
"""


def source_checks():
    print("\n[1] 브랜딩 · [2] 민감정보")
    app = (WWW / "app.js").read_text(encoding="utf-8")
    idx = (WWW / "index.html").read_text(encoding="utf-8")
    man = (WWW / "manifest.webmanifest").read_text(encoding="utf-8")
    gradle = (ROOT / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    server = (ROOT / "desktop" / "server.py").read_text(encoding="utf-8")
    ok("장진국 다이어리" in idx and "장진국 다이어리" in man, "앱 이름이 ‘장진국 다이어리’ (index·manifest)")
    ok('com.jangjinguk.diary' in gradle and 'com.jangjinguk.diary' in
       (ROOT / "app" / "src" / "main" / "java" / "com" / "jangjinguk" / "diary" / "MainActivity.kt").read_text(encoding="utf-8"),
       "패키지 com.jangjinguk.diary")
    ok("jangjinguk-diary" in app and "jangjinguk.settings.v1" in app, "저장 키가 jangjinguk 으로 분리")
    ok("장진국_다이어리_백업.json" in app, "백업 파일 이름 분리")
    sync = (WWW / "sync.js").read_text(encoding="utf-8")
    ok("장진국 다이어리 동기화" in sync and "jangjinguk_diary_sync.json" in sync and "jangjinguk_photo_" in sync,
       "드라이브 동기화 폴더·파일 이름 분리")
    ok("JangJinguk-Diary-PC-Setup" in (ROOT / "desktop" / "build_setup.py").read_text(encoding="utf-8")
       or "JangJinguk-Diary-PC-Setup" in (ROOT / "desktop" / "build_pc.py").read_text(encoding="utf-8")
       or "JangJinguk-Diary-PC-Setup" in (ROOT / "desktop" / "updater.py").read_text(encoding="utf-8"),
       "PC 설치 파일 이름 JangJinguk-Diary-PC-Setup")
    ok("누룽지" not in app and "nurungji" not in app.lower() and "누룽지" not in idx, "옛 이름(누룽지·nurungji)이 화면 소스에 없음")
    ok("8792" in server, "PC 판 포트가 8792 (기존 다이어리와 충돌 없음)")

    secret_rx = re.compile(r"GOCSPX-[A-Za-z0-9_\-]{8,}")
    hits = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".js", ".html", ".css", ".json", ".py", ".kt", ".kts", ".md", ".xml", ".webmanifest"):
            continue
        if any(x in p.parts for x in (".git", "build", "dist")):
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if secret_rx.search(txt):
            hits.append(str(p.relative_to(ROOT)))
    ok(not hits, "구글 보안 비밀(GOCSPX- 실값) 0건", hits)
    ok("ju78young@gmail" not in app + idx + sync, "개인 이메일 없음")
    ok("35.5554" not in app and "129.3290" not in app and "37.5665" in app, "개인 좌표 없음 · 기본 좌표는 서울")
    begin_key = [str(p) for p in ROOT.rglob("*") if p.is_file() and p.suffix in (".pem", ".key", ".jks", ".keystore")]
    ok(not begin_key, "개인 키 파일 없음", begin_key)
    ok("include_granted_scopes" not in app and "include_granted_scopes" not in sync.replace(
        "include_granted_scopes 는 넣지 않는다", ""), "include_granted_scopes 를 요청하지 않음")
    ok("calendar.readonly" in app and "drive.file" in app, "권한은 calendar.readonly + drive.file")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-shots", action="store_true")
    args = ap.parse_args()
    SHOTS.mkdir(parents=True, exist_ok=True)
    source_checks()
    srv = serve()
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 950})
        ctx.add_init_script(FETCH_MOCK)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" and "404" not in m.text else None)
        pg.goto(f"http://127.0.0.1:{PORT}/index.html")
        pg.wait_for_timeout(1200)

        print("\n[3] 일간 · 계좌현황 4칸 + 합산")
        ok(pg.title().startswith("장진국 다이어리"), "창 제목이 장진국 다이어리", pg.title())
        tabs = pg.eval_on_selector_all(".tab", "els=>els.map(e=>e.textContent.trim())")
        ok(tabs == ["일간", "주간", "월간", "월별 메모"], "탭이 일간·주간·월간·월별 메모", tabs)
        pg.evaluate("""async () => {
          const T = window.JangJingukTest;
          const d = await T.getDay('2026-12-03');
          d.weather = 'sunny'; d.temp = '최저 -2° / 최고 7°';
          d.schedules = [{id:'s1', time:'09:00', title:'주조정실 점검', done:false, src:'local'}];
          d.journal = [{id:'j1', time:'10:20', title:'SDI 3번 채널 확인', text:'', at:0}];
          d.memo = '오전 방송 정상.';
          d.account = {amount:'', profit:'', pension:'45230000', personal:'12750000', isa:'8750000', own:'3210000', note:'', photos:[], index:null};
          await T.putDay(d);
          const e = await T.getDay('2026-12-04');
          e.account = {amount:'', profit:'', pension:'45310000', personal:'12790000', isa:'8760000', own:'3215000', note:'', photos:[], index:null};
          await T.putDay(e);
          await T.openDay('2026-12-04');
        }""")
        pg.wait_for_timeout(900)
        ids = pg.eval_on_selector_all("#accountCard .acc-row input[type=text]", "els=>els.map(e=>e.id)")
        ok(ids == ["acc_pension", "acc_personal", "acc_isa", "acc_own", "accAmount"], "입력칸 4개 + 합산", ids)
        strip = pg.eval_on_selector_all("#accStrip .acc-cell .acc-k", "els=>els.map(e=>e.textContent.trim())")
        ok(len(strip) == 4 and "퇴직연금" in strip[0] and "개인연금" in strip[1] and "ISA" in strip[2] and "개인계좌" in strip[3],
           "한 줄 4칸(퇴직연금·개인연금·ISA·개인계좌)", strip)
        ok(pg.inner_text("#accTotalSum") == "70,075,000원", "네 칸 합산 금액", pg.inner_text("#accTotalSum"))
        ok("전일 대비" in pg.inner_text("#accTotalSub") and "135,000" in pg.inner_text("#accTotalSub"),
           "전일 대비 합산(12/03 기록 기준)", pg.inner_text("#accTotalSub"))
        ok(pg.input_value("#accAmount") == "70,075,000", "합산 칸이 자동으로 채워짐", pg.input_value("#accAmount"))
        # 직접 입력 → 자동 합산
        pg.fill("#acc_own", "4,000,000")
        pg.wait_for_timeout(900)
        ok(pg.input_value("#accAmount") == "70,860,000", "칸을 고치면 합산이 다시 계산", pg.input_value("#accAmount"))
        # 셋째 날(첫 기록)과 빈 날
        pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-05'); }")
        pg.wait_for_timeout(500)
        ok(pg.inner_text("#accTotalSum") == "—", "네 칸이 비면 합산은 —")
        if not args.no_shots:
            pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-04'); }")
            pg.wait_for_timeout(700)
            card = pg.query_selector("#accountCard")
            if card:
                card.scroll_into_view_if_needed()
                pg.wait_for_timeout(250)
                card.screenshot(path=str(SHOTS / "v100_account.png"))
            pg.screenshot(path=str(SHOTS / "v100_day.png"))

        print("\n[4] 삭제한 5개 항목 (근무현황·전기차충전·약 복용·기분·식단)")
        fields = pg.eval_on_selector_all("#dayView [data-field]", "els=>els.map(e=>e.dataset.field)")
        ok(all(f not in fields for f in ("shift", "ev", "meds", "mood", "meals")), "일간 카드에 없음", fields)
        day_txt = pg.inner_text("#dayView")
        bad_words = [w for w in ("근무현황", "전기차", "약 복용", "기분", "식단") if w in day_txt]
        ok(not bad_words, "일간 화면 글자에 없음", bad_words)
        pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
        pg.wait_for_timeout(900)
        week_txt = pg.inner_text("#wdPage")
        bad_week = [w for w in ("근무현황", "오전근무", "전기차", "약 복용", "기분", "식단", "점심", "저녁") if w in week_txt]
        ok(not bad_week, "주간 종이에 없음", bad_week)
        paper = pg.evaluate("""async () => {
          const T = window.JangJingukTest;
          const r = await T.buildWeekPrintHere();
          const el = document.getElementById('yearPrint');
          el.style.cssText = 'display:block;position:absolute;left:-20000px;top:0';
          const txt = el.innerText;
          const accq = el.querySelectorAll('.accq').length;
          const cells = el.querySelectorAll('.accq-c').length;
          const total = el.querySelectorAll('.accq-total').length;
          T.clearYearPrint();
          return { pages: r.pages, txt, accq, cells, total };
        }""")
        bad_pdf = [w for w in ("근무현황", "전기차", "약 복용", "기분", "식단") if w in paper["txt"]]
        ok(not bad_pdf, "주간 PDF 에 없음", bad_pdf)
        ok(paper["accq"] >= 2 and paper["cells"] >= paper["accq"] * 4, "주간 PDF 날짜 칸에 4칸 카드", (paper["accq"], paper["cells"]))
        flat = paper["txt"].replace(" ", "").replace("\n", "")
        ok("7,008만" in flat or "70,075,000" in flat or "합산" in flat, "주간 PDF 에 합산 금액", flat[flat.find("12.03") if "12.03" in flat else 0:][:80])
        pg.click("#settingsBtn")
        pg.wait_for_timeout(400)
        st = pg.inner_text("#settingsModal")
        bad_set = [w for w in ("근무현황", "전기차", "약 복용", "기분", "식단", "개장일") if w in st]
        ok(not bad_set, "설정 화면 항목에 없음", bad_set)
        ok("개인연금" in st and "개인계좌" in st, "설정의 계좌 안내가 4칸")
        pg.keyboard.press("Escape")
        pg.evaluate("() => document.getElementById('settingsModal').classList.add('hidden')")

        print("\n[5] 월간 달력")
        pg.click('.tab[data-view="month"]')
        pg.wait_for_timeout(800)
        cells = pg.eval_on_selector_all("#monthView .mo-cell", "els=>els.map(e=>e.dataset.date)")
        ok(len(cells) % 7 == 0 and len(cells) >= 28, "7열 달력 칸 수", len(cells))
        ok(pg.inner_text("#viewTitle") == "2026년 12월", "이번 달 제목", pg.inner_text("#viewTitle"))
        d3 = pg.inner_text('#monthView .mo-cell[data-date="2026-12-03"]')
        ok("주조정실 점검" in d3 and "SDI 3번" in d3, "칸에 일정·일지가 보인다", d3.replace("\n", " ")[:80])
        ok("6,994만" in d3 or "6,994" in d3, "칸에 계좌 4칸 합산", d3.replace("\n", " ")[:80])
        ok("☀️" in d3, "칸에 날씨 아이콘", d3.replace("\n", " ")[:60])
        d4 = pg.inner_text('#monthView .mo-cell[data-date="2026-12-04"]')
        ok("▲+" in d4 or "▼-" in d4, "칸에 전일 대비 합산", d4.replace("\n", " ")[:80])
        grid_cols = pg.evaluate("() => getComputedStyle(document.querySelector('.mo-grid')).gridTemplateColumns.split(' ').length")
        ok(grid_cols == 7, "PC 화면에서 7열", grid_cols)
        if not args.no_shots:
            pg.screenshot(path=str(SHOTS / "v100_month_pc.png"))
        pg.click('#monthView .mo-next') if pg.query_selector('#monthView .mo-next') else pg.click("#moNext")
        pg.wait_for_timeout(600)
        ok(pg.inner_text("#viewTitle") == "2027년 1월", "다음 달로 이동", pg.inner_text("#viewTitle"))
        pg.click("#moPrev")
        pg.wait_for_timeout(500)
        pg.click("#navNext")          # 상단 화살표도 같은 달 이동을 따른다
        pg.wait_for_timeout(500)
        ok(pg.inner_text("#viewTitle") == "2027년 1월", "상단 › 화살표로도 다음 달", pg.inner_text("#viewTitle"))
        pg.click("#navPrev")
        pg.wait_for_timeout(500)
        ok(pg.inner_text("#viewTitle") == "2026년 12월", "상단 ‹ 화살표로 이전 달", pg.inner_text("#viewTitle"))
        pg.click('#monthView .mo-cell[data-date="2026-12-04"]')
        pg.wait_for_timeout(700)
        ok(pg.evaluate("window.JangJingukTest.debugState().view") == "day" and
           pg.evaluate("window.JangJingukTest.debugState().day") == "2026-12-04", "칸을 누르면 그날 일간으로")
        # 사진 썸네일 — 1×1 PNG 한 장 붙여 확인
        pg.evaluate("""async () => {
          const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='), c => c.charCodeAt(0));
          const blob = new Blob([png], {type:'image/png'});
          const day = await window.JangJingukTest.getDay('2026-12-04');
          day.photos.push({ id: 'ph-test', w: 1, h: 1, ts: Date.now() });
          await window.JangJingukTest.putDay(day);
          const db = await new Promise(r => { const q = indexedDB.open('jangjinguk-diary'); q.onsuccess = () => r(q.result); });
          await new Promise(r => { const t = db.transaction('photos','readwrite'); t.objectStore('photos').put({id:'ph-test', day:'2026-12-04', blob, thumb: blob, w:1, h:1, ts:Date.now()}); t.oncomplete = r; });
          await window.JangJingukTest.renderMonth();
        }""")
        pg.wait_for_timeout(900)
        ok(pg.eval_on_selector_all('#monthView .mo-ph img', "els=>els.length") >= 1, "칸에 사진 썸네일")

        print("\n[5b] 월간 표시 항목 켜기/끄기 (계좌 합산)")
        pg.click('.tab[data-view="month"]')
        pg.wait_for_timeout(700)
        ok(pg.eval_on_selector_all('#monthView .mo-cell[data-date="2026-12-04"] .mo-acc', "els=>els.length") == 1,
           "끄기 전 월간 칸에 계좌 합산", pg.inner_text('#monthView .mo-cell[data-date="2026-12-04"]'))
        pg.click("#settingsBtn")
        pg.wait_for_timeout(400)
        pg.uncheck("#df_account")
        pg.wait_for_timeout(900)
        pg.keyboard.press("Escape")
        pg.evaluate("() => document.getElementById('settingsModal').classList.add('hidden')")
        pg.wait_for_timeout(400)
        ok(pg.eval_on_selector_all('#monthView .mo-cell[data-date="2026-12-04"] .mo-acc', "els=>els.length") == 0,
           "계좌를 끄면 월간 칸에서 합산이 사라짐", pg.inner_text('#monthView .mo-cell[data-date="2026-12-04"]'))
        pdf_off = pg.evaluate("""async () => {
          const T = window.JangJingukTest;
          const page = await T.buildMonthCalPage(2026, 12, 1600);
          const acc = page.querySelectorAll('.yw-acc').length;
          T.clearYearPrint();
          return { acc };
        }""")
        ok(pdf_off["acc"] == 0, "계좌를 끄면 월간 PDF에서도 합산이 사라짐", pdf_off)
        pg.click("#settingsBtn")
        pg.wait_for_timeout(400)
        pg.check("#df_account")
        pg.wait_for_timeout(900)
        pg.keyboard.press("Escape")
        pg.evaluate("() => document.getElementById('settingsModal').classList.add('hidden')")
        pg.wait_for_timeout(400)
        ok(pg.eval_on_selector_all('#monthView .mo-cell[data-date="2026-12-04"] .mo-acc', "els=>els.length") == 1,
           "다시 켜면 월간 칸에 합산이 돌아옴", pg.inner_text('#monthView .mo-cell[data-date="2026-12-04"]'))

        print("\n[6] 월간 달력 PDF (가로 A4 한 장)")
        pdf = pg.evaluate("""async () => {
          const T = window.JangJingukTest;
          const page = await T.buildMonthCalPage(2026, 12, 1600);
          const host = document.getElementById('yearPrint');
          host.innerHTML = ''; host.classList.remove('hidden');
          document.body.classList.add('year-mode');
          host.style.cssText = 'display:block;position:absolute;left:-20000px;top:0';
          host.appendChild(page);
          const cells = page.querySelectorAll('.yw-cal-cell').length;
          const txt = page.innerText;
          const w = page.getBoundingClientRect().width, h = page.getBoundingClientRect().height;
          await new Promise(r => setTimeout(r, 400));
          return { cells, txt, w: Math.round(w), h: Math.round(h) };
        }""")
        ok(pdf["cells"] >= 28, "달력 칸이 종이에 들어감", pdf["cells"])
        ok("주조정실 점검" in pdf["txt"], "종이에 일정이 찍힘")
        ok(pdf["w"] > pdf["h"] and pdf["w"] > 900, "가로 A4 한 장 크기", (pdf["w"], pdf["h"]))
        if not args.no_shots:
            pg.evaluate("() => { const el = document.getElementById('yearPrint'); el.style.cssText = 'display:block;position:fixed;left:0;top:0;transform:scale(0.62);transform-origin:top left;z-index:9999;background:#fff'; }")
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(SHOTS / "v100_calendar_pdf.png"))
        pg.evaluate("() => { window.JangJingukTest.clearYearPrint(); }")

        print("\n[7] 구글 캘린더 모의 연동")
        pg.evaluate("""async (payload) => {
          window.__gcalPayload = payload;
          window.JangJingukTest.mockGoogle(true);
          const s = JSON.parse(localStorage.getItem('jangjinguk.settings.v1') || '{}');
          s.calClientId = 'test-client.apps.googleusercontent.com';
          s.driveClientId = 'test-client.apps.googleusercontent.com';
          s.googlePkce = true; s.googleNative = false; s.googleEmail = 'jangjinguk@example.com';
          localStorage.setItem('jangjinguk.settings.v1', JSON.stringify(s));
        }""", GCAL_EVENTS)
        pg.reload()
        pg.wait_for_timeout(1400)
        pg.evaluate("() => { window.__gcalPayload = %s; window.JangJingukTest.mockGoogle(true); }" % json.dumps(GCAL_EVENTS))
        got = pg.evaluate("async () => { const T = window.JangJingukTest; return await T.syncCalendarRange(new Date(2026,11,1), new Date(2026,11,31), {silent:true}); }")
        ok(got and got["added"] >= 3, "가짜 캘린더 응답에서 일정 3건 추가", got)
        ok(len(pg.evaluate("window.__gcalCalls")) >= 1, "calendar/v3/events 를 불렀다")
        day = pg.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-10'); return d.schedules.map(s => ({t:s.time, title:s.title, src:s.src})); }")
        ok(any(x["title"].startswith("월말 마감") and x["src"] == "google" for x in day), "그 날 기록에 구글 일정이 담김", day)
        ok(not any(x["title"] == "취소된 일정" for x in day), "취소된 일정은 담지 않음", day)
        pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-10'); }")
        pg.wait_for_timeout(700)
        sch = pg.inner_text("#scheduleList")
        ok("월말 마감 회의" in sch and "캘린더" in sch, "일간 화면에 구글 일정이 보인다", sch.replace("\n", " ")[:80])
        pg.click('.tab[data-view="month"]')
        pg.wait_for_timeout(700)
        m10 = pg.inner_text('#monthView .mo-cell[data-date="2026-12-10"]')
        ok("월말 마감" in m10 and "G" in m10, "월간 달력에도 구글 일정 표시", m10.replace("\n", " ")[:80])
        if not args.no_shots:
            pg.screenshot(path=str(SHOTS / "v100_month_gcal.png"))
        # 직접 넣은 일정은 그대로
        ok(pg.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-03'); return d.schedules.some(s => s.src === 'local' && s.title === '주조정실 점검'); }"),
           "다이어리에서 직접 넣은 일정은 그대로")

        ok(not errors, "화면 오류 없음", errors[:4])
        b.close()
    srv.shutdown()

    passed = sum(1 for c in checks if c[0])
    print("\n결과: %d/%d 통과" % (passed, len(checks)))
    for c, name, detail in checks:
        if not c:
            print("  ✗", name, "—", detail)
    if not args.no_shots:
        print("스크린샷:", SHOTS)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
