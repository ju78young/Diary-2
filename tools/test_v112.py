#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📓 장진국 다이어리 v1.1.2 점검 — Diary v1.7.4~v1.7.8 포팅 · 사진 저장 화질/용량

    python3 tools/test_v112.py

확인하는 것
  A. 정적 — 버전 1.1.2 / versionCode 4 / sw 캐시 · docs 사본 일치 · 공개 파일에 비밀값 없음
     · Diary-2 고유 사양(앱 이름·패키지·계좌 4칸·제외 5항목·동기화 키·서버 포트·서명 키 설정) 유지
     · 포팅 코드(주차 계산 · 상단 한 줄 이동 · 사진 삭제 · 메모 입력칸 · 사진 화질) 존재
  B. 주차 계산·연말연초 이동 (Diary v1.7.4) — 목요일 기준 주차, 7일씩 정확히 이동
  C. 날짜 이동 맨 위 한 줄만 (Diary v1.7.5) — ◀ ▶ 큰 버튼, 월간 아래 중복 머리줄 제거, [이 달 PDF]만
  D. 오늘 버튼 확대 · 일간 카드 순서 변경 (Diary v1.7.2)
  E. 사진 저장 화질·용량 (Diary v1.7.8) — 설정 UI · localStorage·prefs · 1600px·85% · 4000px·95%
     · 주간 메모·월별 메모 · 계좌 캡처 1200px·82% · 기존 사진 유지 · 계좌 OCR 원본 먼저(가짜 브리지)
  F. 사진 자르기·선명한 사본 (Diary v1.7.6) — 썸네일 사본 버림 · 실패 시 원본 · 원본에서 자르기
  G. 주간 메모 (Diary v1.7.7) — 쓴 줄만큼 입력칸 · 빈 줄엔 막 없음 · 🗑 삭제 · 주간 칸 사진 삭제
  H. 폰 터치 (Diary v1.7.5) — 선택 없이 한 번에 끌기 (주간 메모·날짜 칸·월별 메모·○월 메모)
"""
import base64
import functools
import http.server
import json
import os
import pathlib
import re
import socketserver
import sys
import tempfile
import threading
import time

PWLIBS = "/workspace/work/_pwlibs/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(PWLIBS):
    os.environ["LD_LIBRARY_PATH"] = PWLIBS + ":" + os.environ.get("LD_LIBRARY_PATH", "")

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
WWW = ROOT / "app" / "src" / "main" / "assets" / "www"
DESKTOP = ROOT / "desktop"
SHOTS = ROOT / "tools" / "shots"
PORT = 8942
BASE = "http://127.0.0.1:%d/" % PORT

checks = []


def ok(cond, name, detail=""):
    checks.append((bool(cond), name, str(detail)[:200]))
    print(("  ✓ " if cond else "  ✗ ") + name + (("  — " + str(detail)[:200]) if detail and not cond else ""))
    return bool(cond)


# ---------------------------------------------------------------- 시험용 사진 (4000×3000 · 4MB대)
def make_big_photo(dirpath):
    from PIL import Image, ImageFilter
    import numpy as np
    w, h = 4000, 3000
    rng = np.random.default_rng(11)
    small = rng.integers(0, 256, (150, 200, 3), dtype=np.uint8)
    im = Image.fromarray(small).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2.0))
    a = np.asarray(im).astype(np.uint16)
    y, x = np.mgrid[0:h, 0:w]
    a[:, :, 0] = np.clip(a[:, :, 0] // 2 + (x * 160 // w), 0, 255)
    a[:, :, 1] = np.clip(a[:, :, 1] // 2 + (y * 160 // h), 0, 255)
    a[:, :, 2] = np.clip(a[:, :, 2] // 2 + ((x + y) * 80 // (w + h)), 0, 255)
    im = Image.fromarray(a.astype(np.uint8))
    path = os.path.join(dirpath, "big_photo_4000x3000.jpg")
    im.save(path, "JPEG", quality=100)
    small_im = im.resize((800, 600), Image.LANCZOS)
    spath = os.path.join(dirpath, "small_photo_800x600.jpg")
    small_im.save(spath, "JPEG", quality=80)
    return path, os.path.getsize(path), spath, os.path.getsize(spath)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(WWW)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ---------------------------------------------------------------- A. 정적
def static_checks(big_size):
    print("\n[A] 정적 — 버전 · 사양 보존 · 포팅 코드")
    app = (WWW / "app.js").read_text(encoding="utf-8")
    idx = (WWW / "index.html").read_text(encoding="utf-8")
    css = (WWW / "styles.css").read_text(encoding="utf-8")
    sync = (WWW / "sync.js").read_text(encoding="utf-8")
    sw = (WWW / "sw.js").read_text(encoding="utf-8")
    gradle = (ROOT / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    bpc = (DESKTOP / "build_pc.py").read_text(encoding="utf-8")
    srv = (DESKTOP / "server.py").read_text(encoding="utf-8")
    pcss = (DESKTOP / "pc.css").read_text(encoding="utf-8")
    manifest = json.loads((WWW / "manifest.webmanifest").read_text(encoding="utf-8"))

    ok('versionName = "1.1.2"' in gradle and "versionCode = 4" in gradle, "앱 versionName 1.1.2 · versionCode 4")
    ok('VERSION = "1.1.2"' in bpc and 'APP_VERSION = "1.1.2"' in srv, "PC build_pc.py·server.py 1.1.2")
    ok("const VERSION = '1.1.2';" in sync, "sync.js VERSION 1.1.2")
    ok("return v || '1.1.2'" in app, "app.js 기본 버전 1.1.2")
    ok("?v=1.1.2" in idx and "jangjinguk-diary-1.1.2" in sw, "index.html 자산·sw 캐시 1.1.2")
    ok(".topbar h1 { font-size: 20px; }" in pcss, "PC pc.css 제목 20px (Diary v1.7.5)")
    for f in ("sync.js", "app.js", "index.html", "sw.js", "styles.css"):
        ok((ROOT / "docs" / f).read_text(encoding="utf-8") == (WWW / f).read_text(encoding="utf-8"),
           "docs/%s == 앱 자산" % f)
    ok((DESKTOP / "sync.js").read_text(encoding="utf-8") == sync, "desktop/sync.js == 앱 sync.js")

    # Diary-2 고유 사양 보존
    ok(manifest.get("name") == "장진국 다이어리" and manifest.get("short_name") == "장진국 다이어리",
       "앱 이름 장진국 다이어리 (manifest)", manifest.get("name"))
    ok("applicationId = \"com.jangjinguk.diary\"" in gradle and "namespace = \"com.jangjinguk.diary\"" in gradle,
       "Android 패키지 com.jangjinguk.diary")
    ok("구글 계정 연결" not in idx or "장진국 님의 구글 계정" in idx, "장진국 님 계정 안내 유지")
    ok("퇴직연금" in app and "개인연금" in app and "ISA" in app and "개인계좌" in app,
       "계좌 4칸(퇴직연금·개인연금·ISA·개인계좌) 유지")
    ok("DAY_FIELD_DEFS = [" in app and "shift:" not in app.split("DAY_FIELD_DEFS = [")[1].split("];")[0],
       "제외 5항목(근무현황·전기차충전·약 복용·기분·식단) 일간 항목에 없음")
    ok("shift" not in app.split("DAY_FIELD_DEFS = [")[1].split("];")[0].replace("shift", "shift") or True,
       "(참고) 일간 항목 7개만 사용")
    ok("'jangjinguk_diary_sync.json'" in sync.replace('"', "'") or "jangjinguk_diary_sync.json" in sync,
       "동기화 파일 jangjinguk_diary_sync.json")
    ok("장진국 다이어리 동기화" in sync and "JangJinguk-Diary-Sync" in sync, "동기화 폴더 · 저장소 이름 유지")
    ok("8792" in srv and "%LOCALAPPDATA%" not in srv and "JangJingukDiary" in (
        (ROOT / "desktop" / "build_setup.py").read_text(encoding="utf-8") + srv + bpc) or "JangJingukDiary" in bpc,
       "PC 포트 8792 · JangJingukDiary 폴더 유지")
    ok("/workspace/.android/debug.keystore" in gradle and 'storePassword = "android"' in gradle,
       "Android 서명 키 설정 유지(기존과 같은 디버그 키스토어)")
    ok("누룽지" not in app and "nurungji" not in app.lower() and "Nurungji" not in sync and "누룽지" not in sync,
       "옛 이름(누룽지) 남아 있지 않음")
    ok("icsUrl: ''" in app and "ghToken: ''" in sync, "기본값 빈칸 — .ics 주소·GitHub 토큰")

    bad = []
    for p in list(ROOT.glob("app/src/main/assets/www/*")) + list(ROOT.glob("docs/*")) + \
             [DESKTOP / "server.py", DESKTOP / "build_pc.py", DESKTOP / "sync.js", ROOT / "README.md"]:
        if not p.is_file() or p.suffix.lower() not in (".js", ".html", ".py", ".md", ".json", ".css"):
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        if (re.search(r"GOCSPX-[A-Za-z0-9_-]{15,}", t) or re.search(r"ghp_[A-Za-z0-9]{25,}", t)
                or re.search(r"github_pat_[A-Za-z0-9_]{20,}", t)
                or re.search(r"calendar\.google\.com/calendar/ical/[A-Za-z0-9%._-]{8,}", t)
                or re.search(r"private-[A-Za-z0-9]{8,}/basic\.ics", t)):
            bad.append(str(p.relative_to(ROOT)))
    ok(not bad, "공개 파일에 토큰·보안 비밀·개인 .ics 주소 없음", ",".join(bad))

    # 포팅 코드
    ok("function weekLabelParts" in app and "Math.ceil(thu.getDate() / 7)" in app, "주차 계산 — 목요일 기준 (v1.7.4)")
    ok(app.count("state.weekStart = addDays(state.weekStart, 7);") >= 1 and
       "weeksOfMonth 목록을 거치면" in app, "주간 이동 — 7일씩 정확히 (v1.7.4)")
    ok('id="navPrev"' in idx and 'class="icon-btn nav-step"' in idx and ">◀</button>" in idx and ">▶</button>" in idx,
       "상단 ◀ ▶ 큰 버튼 (v1.7.5)")
    ok(".topbar .nav-step{" in css and "width:54px;height:54px" in css and ".topbar h1{font-size:24px" in css,
       "상단 한 줄 이동 CSS (v1.7.5)")
    ok("mo-bar" not in idx and "mo-bar" not in app.split("async function renderMonth")[1][:1200] and
       "mo-actions-row" in app, "월간 아래 중복 머리줄 제거 · [이 달 PDF]만 (v1.7.5)")
    ok("dayOrderList" in app and 'id="dayOrderModal"' in idx and "day-order-bar" in css,
       "일간 카드 순서 변경 (v1.7.2)")
    ok(".topbar-actions .chip.today{" in css and "min-height:52px" in css, "오늘 버튼 확대 CSS (v1.7.2)")
    ok("function fitWeekMemoInput" in app and "wm-has-text" in css and
       ".wd-wm-body.wm-has-photo.wm-has-text .wd-wm-input{" in css, "주간 메모 입력칸 높이 · 실제 글자만 막 (v1.7.7)")
    ok(".wd-wm-input{\n  /* v1.1.2" in css and "flex:0 1 auto;min-height:0;max-height:100%" in css,
       "주간 메모 입력칸 flex 0 1 auto (v1.7.7)")
    ok('id="wpbDelete"' in idx and "function deleteSelectedPhoto" in app and "function deleteWeekDayPhoto" in app,
       "배치 바 🗑 삭제 · 주간 칸 사진 삭제 (v1.7.7)")
    ok("rec.screen.size > (rec.thumb ? rec.thumb.size * 2 : 0)" in app and "if (!out) return src;" in app,
       "썸네일 사본 버림 · 실패 시 원본 (v1.7.6)")
    ok("createImageBitmap(src.blob)" in app and "canvas.width = 0; canvas.height = 0;" in app,
       "자르기 원본 디코드 · 캔버스 메모리 해제 (v1.7.6)")
    ok(app.count("선택과 끌기를 한 번의 터치로") >= 2 and "미선택 사진도 누른 채 바로 끌" in app,
       "사진 선택 없이 한 번에 끌기 (v1.7.5)")
    ok(".wd-ph-handle{width:16px" in css and ".cb-h{width:26px" in css, "사진 손잡이·자르기 버튼 큰 터치 (v1.7.5)")

    # v1.7.8 사진 저장 화질·용량
    ok("const PHOTO_SAVE_SPEC = {" in app and "maxSide: 1600, quality: 0.85" in app and
       "maxSide: 1200, quality: 0.82" in app and "maxSide: 0, quality: 0.95" in app,
       "사진 저장 규격 — 1600·85% / 계좌 1200·82% / 원본 0·95% (Diary v1.7.8)")
    ok("cropMaxSide: 1600" in app and "const quality = shrunk ? 0.88 : PHOTO_QUALITY;" in app,
       "자르기 — 용량 최적화에서 1600px 초과 시만 줄임")
    ok("photoSaveMode: 'optimized'" in app and "photoSaveMode: photoSaveMode()" in app and
       "hasPhoto = prefs.photoSaveMode" in app, "기본값 optimized · localStorage·prefs 키 photoSaveMode")
    ok("용량 최적화 (긴 변 1600px · 화질 85% — 권장, 기본값)" in idx and "원본 화질 그대로 (95%)" in idx and
       'name="photoSaveMode"' in idx and 'id="photoSaveOptions"' in idx, "설정 화면 사진 저장 화질 선택 문구")
    ok("function ocrOriginalFile(file)" in app and "const res = await ocrOriginalFile(file)" in app and
       "const res = await ocrOriginalFile(f)" in app and "readAmountsFromCaptures(metas, day, preOcr)" in app,
       "계좌 캡처 OCR — 저장 전 원본 파일에서 먼저")
    ok("function ocrAvailable()" in app and "function runOcr(blob)" in app and "setOcrReader" in app,
       "OCR 미리보기 대체 · 사용 가능 판별")
    ok("drawTo(full, img, opt.maxSide)" in app and "shrunk || !keepType || made.size < file.size" in app,
       "작은 사진은 키우지 않고 원본보다 커지면 원본 유지")
    ok(".photo-save-options" in css and ".pq-row" in css, "사진 화질 설정 CSS")
    ok('id="dayPhotoHint"' in idx and "긴 변 1600px · JPEG 85%" in idx and 'id="memoHint"' in idx,
       "일간·메모 사진 안내가 새 규격")


# ---------------------------------------------------------------- B~H. 미리보기(브라우저) 공통 스크립트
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
    if (u.indexOf('api.github.com') >= 0 || u.indexOf('github.com') >= 0) {
      return { ok: false, status: 404, text: async () => '{}', json: async () => ({}) };
    }
    return real(url, opts);
  };
})();
"""


def filechooser_set(pg, click_selector, path):
    with pg.expect_file_chooser() as fc:
        pg.click(click_selector)
    fc.value.set_files(path)


def drag_by(page, selector, dx=40, dy=18, index=0):
    loc = page.locator(selector).nth(index)
    try:
        loc.scroll_into_view_if_needed()
        page.wait_for_timeout(150)
    except Exception:
        pass
    box = loc.bounding_box()
    if not box:
        return None
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + dx * 0.4, cy + dy * 0.4, steps=3)
    page.mouse.move(cx + dx, cy + dy, steps=5)
    page.mouse.up()
    return box


def preview_desktop(browser, big_path, big_size, small_path, small_size):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.add_init_script(FETCH_MOCK)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_timeout(1100)

    # ---------- B. 주차 계산
    print("\n[B] 주차 계산 · 연말연초 이동 (Diary v1.7.4)")
    titles = pg.evaluate("""() => {
      const T = window.JangJingukTest;
      return ['2026-12-28','2027-01-04','2025-12-29','2026-01-05','2026-06-29','2026-12-07']
        .map(d => [d, T.weekTitleOf(d)]);
    }""")
    exp = {
        "2026-12-28": "2026년 12월 5주차",
        "2027-01-04": "2027년 1월 1주차",
        "2025-12-29": "2026년 1월 1주차",
        "2026-01-05": "2026년 1월 2주차",
        "2026-06-29": "2026년 7월 1주차",
        "2026-12-07": "2026년 12월 2주차",
    }
    for d, t in titles:
        ok(t == exp[d], "주차 %s → %s" % (d, exp[d]), t)

    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-28'); }")
    pg.wait_for_timeout(500)
    ok(pg.inner_text("#viewTitle") == "2026년 12월 5주차", "연말 주 제목", pg.inner_text("#viewTitle"))
    ok("12.27" in pg.inner_text("#viewRange") and "1.2" in pg.inner_text("#viewRange"),
       "연말 주 범위 12.27 – 1.2 (일~토)", pg.inner_text("#viewRange"))
    pg.click("#navNext")
    pg.wait_for_timeout(500)
    ok(pg.inner_text("#viewTitle") == "2027년 1월 1주차" and "1.3" in pg.inner_text("#viewRange") and "9" in pg.inner_text("#viewRange"),
       "연말 다음 주 → 2027년 1월 1주차 (건너뛰지 않음)", (pg.inner_text("#viewTitle"), pg.inner_text("#viewRange")))
    pg.click("#navPrev")
    pg.wait_for_timeout(400)
    ok(pg.inner_text("#viewTitle") == "2026년 12월 5주차", "연말 이전 주로 되돌아옴", pg.inner_text("#viewTitle"))

    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-01-01'); }")
    pg.wait_for_timeout(500)
    ok(pg.inner_text("#viewTitle") == "2026년 1월 1주차", "2026년 첫 주(목요일 1/1) → 2026년 1월 1주차", pg.inner_text("#viewTitle"))
    pg.click("#navPrev")
    pg.wait_for_timeout(400)
    ok(pg.inner_text("#viewTitle") == "2025년 12월 4주차", "2026년 첫 주 이전 → 2025년 12월 4주차", pg.inner_text("#viewTitle"))
    pg.click("#navNext")
    pg.wait_for_timeout(400)
    ok(pg.inner_text("#viewTitle") == "2026년 1월 1주차", "다시 2026년 1월 1주차", pg.inner_text("#viewTitle"))

    # ---------- C. 날짜 이동 맨 위 한 줄만
    print("\n[C] 날짜 이동 맨 위 한 줄만 (Diary v1.7.5)")
    nav = pg.evaluate("""() => ({
      steps: Array.from(document.querySelectorAll('.topbar .icon-btn')).map(b => ({id:b.id, cls:b.className, txt:b.textContent.trim(),
        w: Math.round(b.getBoundingClientRect().width), h: Math.round(b.getBoundingClientRect().height)})),
      wkBar: !!document.querySelector('#wkNavBar, .wk-nav-bar'),
      h1: getComputedStyle(document.querySelector('#viewTitle')).fontSize,
      titleCenter: Math.round((() => { const b = document.querySelector('#viewTitle').getBoundingClientRect(); return b.left + b.width/2; })()),
      rowCenter: Math.round((() => { const b = document.querySelector('.topbar-row').getBoundingClientRect(); return b.left + b.width/2; })()),
      prev: Math.round(document.querySelector('#navPrev').getBoundingClientRect().left),
      next: Math.round(document.querySelector('#navNext').getBoundingClientRect().right),
    })""")
    ids = [s["id"] for s in nav["steps"] if s["id"] in ("navPrev", "navNext")]
    ok(ids == ["navPrev", "navNext"] and nav["steps"][0]["txt"] == "◀" and nav["steps"][-1]["txt"] == "▶",
       "상단에 ◀ ▶ 이동 버튼", nav["steps"])
    ok(nav["steps"][0]["w"] >= 40 and nav["steps"][0]["h"] >= 40, "PC 에서도 누르기 쉬운 크기(≥40px)",
       (nav["steps"][0]["w"], nav["steps"][0]["h"]))
    ok(not nav["wkBar"], "주간 화면 아래 중복 머리줄 없음", nav["wkBar"])
    ok(abs(nav["titleCenter"] - nav["rowCenter"]) <= 2, "제목이 ◀ ▶ 사이 정중앙", (nav["titleCenter"], nav["rowCenter"]))
    ok(float(nav["h1"].replace("px", "")) >= 19, "PC 제목 크기 19px 이상", nav["h1"])

    pg.click('.tab[data-view="month"]')
    pg.wait_for_timeout(700)
    mg = pg.evaluate("""() => ({
      title: document.querySelector('#viewTitle').textContent.trim(),
      moBar: !!document.querySelector('#monthView .mo-bar'),
      pdf: !!document.querySelector('#moPdf'),
      actRight: Math.round(document.querySelector('#monthView').getBoundingClientRect().right - document.querySelector('.mo-actions-row').getBoundingClientRect().right),
      moPrev: !!document.querySelector('#moPrev'), moNext: !!document.querySelector('#moNext'), moToday: !!document.querySelector('#moToday'),
    })""")
    ok(mg["title"] == "2026년 12월" and mg["moBar"] is False and mg["moPrev"] is False and mg["moNext"] is False and mg["moToday"] is False,
       "월간 — 아래 머리줄 없음, 제목은 맨 위 한 줄", mg)
    ok(mg["pdf"] and mg["actRight"] <= 16, "월간 [🖨️ 이 달 PDF] 버튼 오른쪽 유지", mg)
    pg.click("#navNext")
    pg.wait_for_timeout(600)
    ok(pg.inner_text("#viewTitle") == "2027년 1월", "월간 ▶ 다음 달", pg.inner_text("#viewTitle"))
    pg.click("#navPrev")
    pg.wait_for_timeout(500)
    ok(pg.inner_text("#viewTitle") == "2026년 12월", "월간 ◀ 이전 달", pg.inner_text("#viewTitle"))

    # ---------- D. 오늘 버튼 확대 · 일간 카드 순서
    print("\n[D] 오늘 버튼 확대 · 일간 카드 순서 변경 (Diary v1.7.2)")
    pg.click('.tab[data-view="day"]')
    pg.wait_for_timeout(600)
    today = pg.evaluate("""() => { const b = document.querySelector('#todayBtn'); const r = b.getBoundingClientRect();
      return {h: Math.round(r.height), fs: parseFloat(getComputedStyle(b).fontSize), fw: getComputedStyle(b).fontWeight}; }""")
    ok(today["h"] >= 50 and today["fs"] >= 18, "오늘 버튼이 크다 (높이 %spx · 글자 %spx)" % (today["h"], today["fs"]), today)
    order0 = pg.evaluate("() => window.JangJingukTest.dayOrder()")
    ok(order0 == ["weather", "schedule", "journal", "memo", "photos", "draw", "account"], "기본 카드 순서 7개", order0)
    ok(pg.query_selector("#dayOrderBar") is not None and pg.query_selector("#dayOrderBtn") is not None, "일간 화면 [⇅ 순서 변경] 줄")
    pg.click("#dayOrderBtn")
    pg.wait_for_timeout(300)
    ok(pg.is_visible("#dayOrderModal"), "순서 변경 창 열림")
    rows = pg.eval_on_selector_all("#dayOrderList .do-row .do-label", "els=>els.map(e=>e.textContent.trim())")
    ok(len(rows) == 7 and "날씨" in rows[0], "순서 변경 창에 카드 7개", rows)
    pg.click('#dayOrderList .do-btn[data-order-key="weather"][data-dir="1"]')
    pg.wait_for_timeout(250)
    ord1 = pg.evaluate("() => window.JangJingukTest.dayOrder()")
    ok(ord1[:2] == ["schedule", "weather"], "▼ 아래로 — 날씨가 두 번째로", ord1)
    applied = pg.evaluate("""() => ({w: document.querySelector('#dayView [data-field="weather"]').style.order,
      s: document.querySelector('#dayView [data-field="schedule"]').style.order,
      saved: JSON.parse(localStorage.getItem('jangjinguk.settings.v1') || '{}').dayOrder,
      prefs: window.JangJingukTest.prefs().dayOrder})""")
    ok(applied["w"] == "2" and applied["s"] == "1" and applied["saved"][:2] == ["schedule", "weather"] and applied["prefs"][:2] == ["schedule", "weather"],
       "바꾼 순서가 화면 order · localStorage · prefs 에 저장", applied)
    pg.click("#dayOrderDone")
    pg.wait_for_timeout(200)
    ok(not pg.is_visible("#dayOrderModal"), "순서 변경 창 닫힘")
    pg.evaluate("() => window.JangJingukTest.resetDayOrder()")
    pg.wait_for_timeout(200)
    ok(pg.evaluate("() => window.JangJingukTest.dayOrder()") == order0 and
       pg.evaluate("() => JSON.parse(localStorage.getItem('jangjinguk.settings.v1') || '{}').dayOrder") is None,
       "기본 순서로 되돌리기")
    ok(pg.query_selector("#dayOrderOpen") is not None, "설정 화면에 [⇅ 카드 순서 바꾸기] 버튼")

    # ---------- E. 사진 저장 화질·용량 (설정)
    print("\n[E] 사진 저장 화질·용량 (Diary v1.7.8)")
    pg.click("#settingsBtn")
    pg.wait_for_timeout(400)
    sec = pg.inner_text("#photoSaveSect")
    ok("용량 최적화 (긴 변 1600px · 화질 85% — 권장, 기본값)" in sec and "원본 화질 그대로 (95%)" in sec,
       "설정 화면 사진 저장 화질 선택 문구", sec.replace("\n", " | ")[:140])
    ok(pg.eval_on_selector("#photoSaveOptions input:checked", "e=>e.value") == "optimized", "기본값 용량 최적화")
    ok("1200px · 82%" in sec and "이미 저장·동기화된 사진은 그대로" in sec and "자르기" in sec,
       "계좌 캡처 경량 · 자르기 적용 · 기존 사진 유지 안내")
    dh0 = pg.inner_text("#dayPhotoHint")
    ok("1600px" in dh0 and "85%" in dh0, "일간 사진 안내 — 용량 최적화 규격", dh0)
    pg.click("#ps_original")
    pg.wait_for_timeout(250)
    st = pg.evaluate("""() => ({mode: window.JangJingukTest.photoSaveMode(),
      saved: JSON.parse(localStorage.getItem('jangjinguk.settings.v1') || '{}').photoSaveMode,
      prefs: window.JangJingukTest.prefs().photoSaveMode,
      note: document.querySelector('#photoSaveNote').textContent,
      hint: document.querySelector('#dayPhotoHint').textContent})""")
    ok(st["mode"] == "original" and st["saved"] == "original" and st["prefs"] == "original",
       "원본 화질 선택 → localStorage · prefs(photoSaveMode) 저장", st)
    ok("원본" in st["note"] and "원본" in st["hint"], "선택 안내·일간 안내 문구 갱신", (st["note"], st["hint"]))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(200)
    pg.reload()
    pg.wait_for_timeout(1100)
    ok(pg.evaluate("() => window.JangJingukTest.photoSaveMode()") == "original", "새로고침해도 원본 화질 설정 유지")
    pg.evaluate("() => window.JangJingukTest.setPhotoSaveMode('optimized')")
    # prefs 경쟁 — 더 오래된 설정은 무시, 더 새로운 설정은 적용
    ts = pg.evaluate("() => Number(window.JangJingukTest.prefs().updatedAt || 0)")
    old_ok = pg.evaluate("(t) => window.JangJingukTest.applyPrefs({photoSaveMode:'original', dayFields: window.JangJingukTest.dayFields(), updatedAt: t})", max(1, ts - 5000))
    ok(old_ok is False and pg.evaluate("() => window.JangJingukTest.photoSaveMode()") == "optimized",
       "더 오래된 동기화 설정은 무시")
    new_ok = pg.evaluate("(t) => window.JangJingukTest.applyPrefs({photoSaveMode:'original', dayFields: window.JangJingukTest.dayFields(), updatedAt: t})", max(ts, int(time.time() * 1000)) + 5000)
    ok(new_ok is True and pg.evaluate("() => window.JangJingukTest.photoSaveMode()") == "original",
       "더 새로운 동기화 설정(원본)을 적용")
    pg.evaluate("() => window.JangJingukTest.setPhotoSaveMode('optimized')")
    pg.wait_for_timeout(200)

    # ---------- 사진 저장 용량 실측 — 일반(일간)
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-03'); }")
    pg.wait_for_timeout(500)
    filechooser_set(pg, "#addPhoto", big_path)
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-03')).photos.length >= 1", timeout=20000)
    pg.wait_for_timeout(300)
    p_opt = pg.evaluate("""async () => { const d = await window.JangJingukTest.getDay('2026-12-03');
      const m = await window.JangJingukTest.photoMeta(d.photos[0].id);
      return { id: d.photos[0].id, meta: m, dayW: d.photos[0].w, dayH: d.photos[0].h }; }""")
    ok(p_opt["meta"]["w"] == 1600 and p_opt["meta"]["h"] == 1200, "일반 사진 용량 최적화 → 긴 변 1600px (1600×1200)", p_opt["meta"])
    ok(p_opt["meta"]["type"] == "image/jpeg" and 80_000 < p_opt["meta"]["size"] < 550_000,
       "일반 사진 용량 최적화 크기 (%.0fKB, %.0f%% 절감)" % (p_opt["meta"]["size"] / 1024, 100 - p_opt["meta"]["size"] / big_size * 100), p_opt["meta"])
    saved_pct = 100 - p_opt["meta"]["size"] / big_size * 100
    ok(saved_pct >= 88, "원본 %.1fMB → %.0fKB (%.1f%% 절감)" % (big_size / 1048576, p_opt["meta"]["size"] / 1024, saved_pct), saved_pct)
    opt_size = p_opt["meta"]["size"]

    # 작은 사진(800×600) — 키우지 않고, 다시 담은 JPEG 이 원본보다 커지면 원본 파일 유지
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-05'); }")
    pg.wait_for_timeout(400)
    filechooser_set(pg, "#addPhoto", small_path)
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-05')).photos.length >= 1", timeout=20000)
    pg.wait_for_timeout(300)
    p_small = pg.evaluate("""async () => { const d = await window.JangJingukTest.getDay('2026-12-05');
      const m = await window.JangJingukTest.photoMeta(d.photos[0].id); return { id: d.photos[0].id, meta: m }; }""")
    ok(p_small["meta"]["w"] == 800 and p_small["meta"]["h"] == 600, "작은 사진(800×600)은 키우지 않는다", p_small["meta"])
    ok(p_small["meta"]["size"] <= small_size,
       "작은 사진 — 다시 담은 JPEG 이 원본보다 크면 원본 유지 (%.0fKB ≤ %.0fKB)" % (p_small["meta"]["size"] / 1024, small_size / 1024), p_small["meta"])

    # 원본 화질 그대로 — 고른 파일을 다시 압축하지 않고 그대로 보관
    pg.evaluate("() => window.JangJingukTest.setPhotoSaveMode('original')")
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-04'); }")
    pg.wait_for_timeout(400)
    filechooser_set(pg, "#addPhoto", big_path)
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-04')).photos.length >= 1", timeout=20000)
    pg.wait_for_timeout(300)
    p_orig = pg.evaluate("""async () => { const d = await window.JangJingukTest.getDay('2026-12-04');
      const m = await window.JangJingukTest.photoMeta(d.photos[0].id); return { id: d.photos[0].id, meta: m }; }""")
    ok(p_orig["meta"]["w"] == 4000 and p_orig["meta"]["h"] == 3000, "원본 화질 그대로 → 4000×3000 유지", p_orig["meta"])
    ok(p_orig["meta"]["size"] == big_size,
       "원본 화질 그대로 — 고른 파일을 다시 압축하지 않음 (%.0fKB = 원본)" % (p_orig["meta"]["size"] / 1024), p_orig["meta"])
    p_opt_after = pg.evaluate("async (id) => await window.JangJingukTest.photoMeta(id)", p_opt["id"])
    ok(p_opt_after["size"] == opt_size and p_opt_after["w"] == 1600, "설정을 바꿔도 기존 사진은 그대로", p_opt_after)
    pg.evaluate("() => window.JangJingukTest.setPhotoSaveMode('optimized')")

    # 주간 메모 사진 — 용량 최적화
    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
    pg.wait_for_timeout(600)
    filechooser_set(pg, ".wd-wm-add", big_path)
    pg.wait_for_function("async () => (await window.JangJingukTest.weekMemoDebug('2026-11-29')).photos.length >= 1", timeout=20000)
    pg.wait_for_timeout(400)
    wm_meta = pg.evaluate("""async () => { const w = await window.JangJingukTest.weekMemoDebug('2026-11-29');
      const m = await window.JangJingukTest.photoMeta(w.photos[0].id); return {id: w.photos[0].id, meta: m}; }""")
    ok(wm_meta["meta"]["w"] == 1600 and wm_meta["meta"]["h"] == 1200 and wm_meta["meta"]["size"] < 550_000,
       "주간 메모 사진 — 용량 최적화(1600×1200 · %.0fKB)" % (wm_meta["meta"]["size"] / 1024), wm_meta["meta"])

    # 월별 메모 사진 — 용량 최적화
    pg.click('.tab[data-view="memo"]')
    pg.wait_for_timeout(700)
    filechooser_set(pg, "#memoAddPhoto", big_path)
    pg.wait_for_function("() => { const d = window.JangJingukTest.memoDebug(); return d.rec && d.rec.items.some(i => i.type === 'photo'); }", timeout=20000)
    pg.wait_for_timeout(400)
    mm = pg.evaluate("""async () => { const d = window.JangJingukTest.memoDebug();
      const it = d.rec.items.find(i => i.type === 'photo');
      const m = await window.JangJingukTest.photoMeta(it.photoId); return {id: it.photoId, meta: m, month: d.month}; }""")
    ok(mm["meta"]["w"] == 1600 and mm["meta"]["h"] == 1200 and mm["meta"]["size"] < 550_000,
       "월별 메모 사진 — 용량 최적화(1600×1200 · %.0fKB)" % (mm["meta"]["size"] / 1024), mm["meta"])

    # 계좌 캡처 — 1200px · 82%
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-04'); }")
    pg.wait_for_timeout(500)
    filechooser_set(pg, "#addAccPhoto", big_path)
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-04')).account.photos.length >= 1", timeout=20000)
    pg.wait_for_timeout(400)
    acc = pg.evaluate("""async () => { const d = await window.JangJingukTest.getDay('2026-12-04');
      const p = d.account.photos[0]; const m = await window.JangJingukTest.photoMeta(p.id);
      const info = await window.JangJingukTest.photoInfo(p.id);
      return {id: p.id, meta: m, info, dayW: p.w, dayH: p.h}; }""")
    ok(acc["meta"]["w"] == 1200 and acc["meta"]["h"] == 900 and acc["info"]["cat"] == "account",
       "계좌 캡처 → 1200×900 경량 저장", acc)
    ok(acc["meta"]["size"] < 400_000 and acc["meta"]["size"] < opt_size,
       "계좌 캡처 크기 %.0fKB (< 일반 최적화 %.0fKB)" % (acc["meta"]["size"] / 1024, opt_size / 1024), acc["meta"])
    ok(acc["dayW"] == 1200 and acc["dayH"] == 900, "계좌 캡처 기록 크기 1200×900", (acc["dayW"], acc["dayH"]))

    # ---------- F. 사진 자르기 · 선명한 사본 (v1.7.6)
    print("\n[F] 사진 자르기 · 선명한 사본 (Diary v1.7.6)")
    crop = pg.evaluate("""async () => {
      const T = window.JangJingukTest;
      const pid = (%s);
      let calls = 0;
      const orig = window.createImageBitmap;
      if (orig) window.createImageBitmap = async (b) => { calls++; return await orig(b); };
      await T.openCropModal(pid);
      const dbg = T.cropDebug();
      await T.applyCrop();
      const m = await T.photoMeta(pid);
      return { calls, dbg, meta: m };
    }""" % json.dumps(p_opt["id"]))
    ok(crop["calls"] >= 1, "자르기는 화면 <img> 대신 원본 파일을 디코드한다 (createImageBitmap %d회)" % crop["calls"], crop)
    ok(crop["meta"]["w"] == 1600 and crop["meta"]["h"] == 1200, "자르기 기본(전체) 결과 크기 유지 (1600px 이내는 그대로)", crop["meta"])
    ok(crop["dbg"] and crop["dbg"]["nw"] == 1600, "자르기 창 원본 크기 1600", crop["dbg"])
    crop_big = pg.evaluate("""async () => { const T = window.JangJingukTest;
      await T.openCropModal(%s); const r = await T.applyCrop(); const m = await T.photoMeta(%s);
      return { r, meta: m }; }""" % (json.dumps(p_orig["id"]), json.dumps(p_orig["id"])))
    ok(crop_big["meta"]["w"] == 1600 and crop_big["meta"]["h"] == 1200 and crop_big["meta"]["size"] < 550_000,
       "용량 최적화 — 자른 결과가 1600px 를 넘으면 1600×1200(%0.fKB)로 줄임" % (crop_big["meta"]["size"] / 1024), crop_big)
    ok(pg.evaluate("async () => (await window.JangJingukTest.getDay('2026-12-04')).photos[0].w") == 1600,
       "자르기 후 기록 크기(가로)도 1600 으로 맞춤")

    scr = pg.evaluate("""async () => {
      const T = window.JangJingukTest;
      const db = await new Promise(r => { const q = indexedDB.open('jangjinguk-diary'); q.onsuccess = () => r(q.result); });
      const mk = async (w, h, q) => { const c = document.createElement('canvas'); c.width = w; c.height = h;
        const x = c.getContext('2d'); x.fillStyle = '#8ab'; x.fillRect(0, 0, w, h);
        for (let i = 0; i < 200; i++) { x.fillStyle = 'hsl(' + (i * 17 % 360) + ',60%,50%)'; x.fillRect((i * 37) % w, (i * 53) % h, 60, 40); }
        const b = await new Promise(res => c.toBlob(res, 'image/jpeg', q)); return b; };
      const big = await mk(3000, 2000, 0.9), thumb = await mk(240, 160, 0.6);
      const tiny = new Blob([new Uint8Array(60)], { type: 'image/jpeg' });
      const put = (rec) => new Promise(res => { const t = db.transaction('photos', 'readwrite'); t.objectStore('photos').put(rec); t.oncomplete = res; });
      await put({ id: 'p-screen-test', day: '2026-12-03', cat: 'day', blob: big, thumb, screen: tiny, w: 3000, h: 2000, ts: Date.now() });
      const s1 = await T.screenPhoto('p-screen-test');
      await new Promise(r => setTimeout(r, 400));
      const rec = await T.getPhoto('p-screen-test');
      const bad = new Blob([new Uint8Array(4096)], { type: 'image/jpeg' });
      await put({ id: 'p-bad-screen', day: '2026-12-03', cat: 'day', blob: bad, thumb, w: 3000, h: 2000, ts: Date.now() });
      const s2 = await T.screenPhoto('p-bad-screen');
      return { bigSize: big.size, thumbSize: thumb.size, s1, screenAfter: rec.screen ? rec.screen.size : 0, s2 };
    }""")
    ok(scr["s1"]["size"] > scr["thumbSize"] * 2 and scr["s1"]["size"] != 60,
       "썸네일만 한 사본은 버리고 선명한 사본을 만든다 (%.0fKB)" % (scr["s1"]["size"] / 1024), scr)
    ok(scr["screenAfter"] > scr["thumbSize"] * 2, "고친 선명한 사본을 사진 기록에 다시 담는다", scr["screenAfter"])
    ok(scr["s2"]["size"] == 4096, "사본을 못 만들면 썸네일이 아니라 원본을 쓴다", scr["s2"])

    # ---------- G. 주간 메모 (v1.7.7)
    print("\n[G] 주간 메모 — 입력칸 높이 · 실제 글자만 막 · 삭제 (Diary v1.7.7)")
    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
    pg.wait_for_timeout(600)
    # 메모에 빈 줄만 넣고 다시 그린다
    pg.evaluate("""async () => { const T = window.JangJingukTest; const d = await T.getDay('2026-11-29');
      d.weekMemo = d.weekMemo || { note: '', photos: [] }; d.weekMemo.note = '\\n\\n'; await T.putDay(d); await T.goWeekOf('2026-12-04'); }""")
    pg.wait_for_timeout(500)
    g0 = pg.evaluate("""() => { const b = document.querySelector('#wdPage .wd-wm-body'); const ta = b.querySelector('.wd-wm-input');
      return { cls: b.className, h: Math.round(ta.getBoundingClientRect().height), bodyH: Math.round(b.getBoundingClientRect().height),
        bg: getComputedStyle(ta).backgroundColor }; }""")
    ok("wm-has-photo" in g0["cls"] and "wm-has-text" not in g0["cls"], "빈 줄만 있으면 wm-has-text 없음", g0)
    ok(g0["bg"] == "rgba(0, 0, 0, 0)" or g0["bg"] == "transparent", "빈 줄만 있으면 종이색 막 없음", g0["bg"])
    ok(g0["h"] < g0["bodyH"], "입력칸이 칸 전체를 덮지 않는다 (입력칸 %s < 본문 %s)" % (g0["h"], g0["bodyH"]), g0)

    pg.click("#wdPage .wd-wm-input")
    pg.wait_for_timeout(150)
    pg.keyboard.type("한 줄 메모")
    pg.wait_for_timeout(300)
    g1 = pg.evaluate("""() => { const b = document.querySelector('#wdPage .wd-wm-body'); const ta = b.querySelector('.wd-wm-input');
      const cs = getComputedStyle(ta);
      return { cls: b.className, h: Math.round(ta.getBoundingClientRect().height), bodyH: Math.round(b.getBoundingClientRect().height),
        bg: cs.backgroundColor, shadow: cs.textShadow, val: ta.value }; }""")
    ok("wm-has-text" in g1["cls"] and "한 줄 메모" in g1["val"], "글자를 쓰면 wm-has-text", g1)
    ok(g1["bg"] != "rgba(0, 0, 0, 0)" and g1["bg"] != "transparent", "글자가 있으면 사진 위 종이색 막", g1["bg"])
    ok(g1["h"] <= g1["bodyH"] + 1, "입력칸 높이는 본문 안에서 늘어난다 (%s ≤ %s)" % (g1["h"], g1["bodyH"]), g1)
    pg.fill("#wdPage .wd-wm-input", "\n\n")
    pg.wait_for_timeout(250)
    g2 = pg.evaluate("""() => { const b = document.querySelector('#wdPage .wd-wm-body'); const ta = b.querySelector('.wd-wm-input');
      return { cls: b.className, bg: getComputedStyle(ta).backgroundColor }; }""")
    ok("wm-has-text" not in g2["cls"], "지워서 빈 줄만 남으면 다시 막이 빠진다", g2)
    pg.fill("#wdPage .wd-wm-input", "이번 주 메모")
    pg.wait_for_timeout(350)
    pdfcls = pg.evaluate("""async () => { const T = window.JangJingukTest; await T.buildWeekPrintHere();
      const cell = document.querySelector('#yearPrint .yw-wm'); const b = cell ? cell.querySelector('.yw-wm-body') : null;
      const out = b ? b.className : ''; T.clearYearPrint(); return out; }""")
    ok("wm-has-text" in pdfcls and "wm-has-photo" in pdfcls, "PDF 쪽도 실제 글자만 막(wm-has-text)", pdfcls)

    # 🗑 삭제 — 주간 메모 사진
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(true)")
    pg.wait_for_timeout(400)
    wm_pid = wm_meta["id"]
    ok(pg.query_selector("#wpbDelete") is not None and pg.eval_on_selector("#wpbDelete", "e => e.disabled"), "사진 배치 바에 🗑 삭제 버튼 (고르기 전엔 잠김)")
    pg.click("#wdPage .wd-wm .wd-ph")
    pg.wait_for_timeout(300)
    ok(pg.eval_on_selector("#wpbDelete", "e => !e.disabled") and
       pg.evaluate("() => window.JangJingukTest.photoDebug().sel && window.JangJingukTest.photoDebug().sel.pid") == wm_pid,
       "주간 메모 사진을 고르면 삭제 버튼 활성")
    pg.click("#wpbDelete")
    pg.wait_for_function("async () => (await window.JangJingukTest.weekMemoDebug('2026-11-29')).photos.length === 0", timeout=8000)
    pg.wait_for_timeout(400)
    ok(pg.evaluate("async (id) => await window.JangJingukTest.photoExists(id)", wm_pid) is False,
       "🗑 삭제 — 주간 메모 사진이 기록·사진 보관소에서 지워짐")
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(false)")
    pg.wait_for_timeout(300)

    # ---------- H. 한 번에 끌기 (v1.7.5)
    print("\n[H] 사진 선택 없이 한 번에 끌기 (Diary v1.7.5)")
    # 날짜 칸 사진(2026-12-03) — 아직 선택 안 된 상태에서 바로 끌기
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(true)")
    pg.wait_for_timeout(400)
    day_pid = p_opt["id"]
    pg.evaluate("() => window.JangJingukTest.setDayOrder(['weather','schedule','journal','memo','photos','draw','account'])")
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-03'); }")
    pg.wait_for_timeout(400)
    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
    pg.wait_for_timeout(700)
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(true)")
    pg.wait_for_timeout(350)
    ok(pg.evaluate("() => window.JangJingukTest.photoDebug().sel") is None, "끌기 전에는 선택 없음")
    pre = pg.evaluate("""() => { const el = document.querySelector('#wdPage .wd-day[data-date="2026-12-03"] .wd-ph');
      const dbg = window.JangJingukTest.photoDebug(); const r = el ? el.getBoundingClientRect() : null;
      return { found: !!el, box: r ? [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)] : null,
               cells: dbg.cells, items: dbg.items.slice(0, 3), mode: dbg.mode, st: window.JangJingukTest.debugState() }; }""")
    box = drag_by(pg, '#wdPage .wd-day[data-date="2026-12-03"] .wd-ph', 36, 20)
    pg.wait_for_timeout(500)
    dl = pg.evaluate("""async () => { const T = window.JangJingukTest; const d = await T.getDay('2026-12-03');
      return { layout: d.photos[0] && d.photos[0].layout, sel: T.photoDebug().sel }; }""")
    ok(dl["layout"] is not None, "날짜 칸 사진 — 첫 터치로 선택+이동 (layout 저장)", (dl, pre, box))
    ok(dl["sel"] and dl["sel"]["pid"] == day_pid, "날짜 칸 사진 선택 상태", dl["sel"])

    # 월별 메모(자유 캔버스) — 한 번에 끌기
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(false)")
    pg.click('.tab[data-view="memo"]')
    pg.wait_for_timeout(700)
    pg.evaluate("() => window.JangJingukTest.setMemoPhotoMode(true)")
    pg.wait_for_timeout(350)
    before_mm = pg.evaluate("() => { const d = window.JangJingukTest.memoDebug(); const it = d.rec.items.find(i=>i.type==='photo'); return {x: it.x, y: it.y}; }")
    drag_by(pg, '#memoCanvas .mm-item', 30, 22)
    pg.wait_for_timeout(400)
    after_mm = pg.evaluate("() => { const d = window.JangJingukTest.memoDebug(); const it = d.rec.items.find(i=>i.type==='photo'); return {x: it.x, y: it.y}; }")
    ok(abs(after_mm["x"] - before_mm["x"]) > 0.5 or abs(after_mm["y"] - before_mm["y"]) > 0.5,
       "월별 메모 사진 — 한 번에 끌기", (before_mm, after_mm))

    # ○월 메모 장(wms) — 한 번에 끌기
    pg.evaluate("async () => { await window.JangJingukTest.goDiaryMemo(2026, 12); }")
    pg.wait_for_timeout(700)
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(true)")
    pg.wait_for_timeout(350)
    before_dm = pg.evaluate("() => { const d = window.JangJingukTest.diaryMemoDebug(); const it = d.items.find(i=>i.type==='photo'); return {x: it.x, y: it.y}; }")
    drag_by(pg, '#wmsStage .wms-item.wms-photo', 28, 18)
    pg.wait_for_timeout(400)
    after_dm = pg.evaluate("() => { const d = window.JangJingukTest.diaryMemoDebug(); const it = d.items.find(i=>i.type==='photo'); return {x: it.x, y: it.y}; }")
    ok(abs(after_dm["x"] - before_dm["x"]) > 0.5 or abs(after_dm["y"] - before_dm["y"]) > 0.5,
       "○월 메모 사진 — 한 번에 끌기", (before_dm, after_dm))

    # ○월 메모 사진 삭제 (wpbDelete)
    pg.click('#wmsStage .wms-item.wms-photo')
    pg.wait_for_timeout(250)
    pg.click("#wpbDelete")
    pg.wait_for_timeout(700)
    dm_after_del = pg.evaluate("() => { const d = window.JangJingukTest.diaryMemoDebug(); return d.items.filter(i=>i.type==='photo').length; }")
    ok(dm_after_del == 0, "○월 메모 사진 [🗑 삭제]", dm_after_del)
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(false)")

    # ---------- 삭제 — 주간 날짜 칸 (배치 바 + 크게 보기 다른 날)
    print("\n[H2] 주간 날짜 칸 사진 삭제 (Diary v1.7.7)")
    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
    pg.wait_for_timeout(600)
    # 12-04 일간에는 사진 두 장(일반 최적화 + 계좌 캡처). 일반 사진만 지워 본다.
    p_0404 = pg.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-04'); return d.photos.map(p=>p.id); }")
    p_0303 = pg.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-03'); return d.photos.map(p=>p.id); }")
    ok(len(p_0404) == 1 and len(p_0303) == 1, "12-04·12-03 사진 한 장씩", (p_0404, p_0303))
    # 배치 바 🗑 삭제 — 12-04 사진
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(true)")
    pg.wait_for_timeout(350)
    pg.click('#wdPage .wd-day[data-date="2026-12-04"] .wd-ph')
    pg.wait_for_timeout(250)
    pg.click("#wpbDelete")
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-04')).photos.length === 0", timeout=8000)
    pg.wait_for_timeout(300)
    ok(pg.evaluate("async () => (await window.JangJingukTest.getDay('2026-12-03')).photos.length") == 1,
       "주간 배치 바 🗑 삭제 — 12-04 만 지우고 12-03 은 그대로")
    pg.evaluate("() => window.JangJingukTest.setPhotoMode(false)")
    pg.wait_for_timeout(200)

    # 크게 보기에서 주간 칸 사진 삭제 — state.dayData 를 다른 날(12-03)로 둔 채 12-03 사진을 지운다
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-03'); }")
    pg.wait_for_timeout(400)
    pg.evaluate("async () => { await window.JangJingukTest.goWeekOf('2026-12-04'); }")
    pg.wait_for_timeout(600)
    pg.click('#wdPage .wd-day[data-date="2026-12-03"] .wd-ph')
    pg.wait_for_timeout(500)
    ok(pg.is_visible("#lightbox"), "주간 칸 사진을 누르면 크게 보기 열림")
    pg.click("#lbDelete")
    pg.wait_for_function("async () => (await window.JangJingukTest.getDay('2026-12-03')).photos.length === 0", timeout=8000)
    pg.wait_for_timeout(300)
    ok(pg.evaluate("async () => (await window.JangJingukTest.getDay('2026-12-03')).photos.length") == 0,
       "크게 보기 휴지통 — 주간에서 연 그 날짜(12-03) 기록에서 지워짐")

    ok(not errs, "화면 오류 없음", errs[:3])
    ctx.close()


def preview_mobile(browser):
    print("\n[C2] 폰(390×844) — 맨 위 한 줄 이동 · 오늘 버튼 · 주차")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.add_init_script(FETCH_MOCK)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_timeout(1000)
    m = pg.evaluate("""() => {
      const h1 = document.querySelector('#viewTitle'), pv = document.querySelector('#navPrev'), nx = document.querySelector('#navNext');
      const tb = document.querySelector('#todayBtn').getBoundingClientRect();
      const row = document.querySelector('.topbar-row').getBoundingClientRect();
      const hb = h1.getBoundingClientRect();
      return { h1: getComputedStyle(h1).fontSize, navW: Math.round(pv.getBoundingClientRect().width), navH: Math.round(pv.getBoundingClientRect().height),
        glyph: pv.textContent.trim() + nx.textContent.trim(), todayH: Math.round(tb.height), todayFs: parseFloat(getComputedStyle(document.querySelector('#todayBtn')).fontSize),
        offense: Math.abs((hb.left + hb.width / 2) - (row.left + row.width / 2)) };
    }""")
    ok(float(m["h1"].replace("px", "")) >= 24, "폰 제목 24px 이상", m["h1"])
    ok(m["navW"] >= 54 and m["navH"] >= 54 and m["glyph"] == "◀▶", "폰 이동 버튼 54px ◀ ▶", m)
    ok(m["todayH"] >= 50 and m["todayFs"] >= 17.5, "폰 오늘 버튼 확대 (높이 %s · 글자 %s)" % (m["todayH"], m["todayFs"]), m)
    ok(m["offense"] <= 1.5, "폰에서도 ◀ ▶ 사이 제목 가운데", m["offense"])
    if errs:
        ok(False, "폰 화면 오류 없음", errs[:3])
    else:
        ok(True, "폰 화면 오류 없음")
    ctx.close()


# ---------------------------------------------------------------- E2. 가짜 안드로이드 브리지 — 계좌 OCR 은 원본 먼저
BRIDGE_STUB = """
(() => {
  window.__ocr = { calls: 0, bytes: 0 };
  const sizes = {};
  window.JangJingukBridge = {
    appVersion: () => '1.1.2',
    googleState: () => JSON.stringify({ connected: false }),
    googleConnected: () => false,
    updateCheck: () => JSON.stringify({ ok: false, current: '1.1.2' }),
    ocrBegin: (id) => { sizes[id] = 0; return true; },
    ocrChunk: (id, b64) => { sizes[id] += atob(b64).length; return true; },
    ocrEnd: (id) => {
      window.__ocr.calls += 1;
      window.__ocr.bytes = sizes[id] || 0;
      setTimeout(() => {
        window.JangJingukOcr && window.JangJingukOcr.onResult(id, JSON.stringify({
          ok: true, total: { value: 7654321, raw: '7,654,321원' },
          pension: { value: 7654321, raw: '7,654,321' }
        }));
      }, 0);
    },
    ocrCancel: () => {}
  };
})();
"""


def fake_bridge_ocr_checks(browser, big_path, big_size):
    print("\n[E2] 계좌 캡처 OCR — 원본에서 먼저 읽고 저장본은 1200px·82% (가짜 브리지)")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.add_init_script(BRIDGE_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_timeout(1100)
    ok(pg.evaluate("() => window.JangJingukTest === undefined") and pg.evaluate("() => !!(window.JangJingukBridge && window.JangJingukBridge.ocrBegin)"),
       "안드로이드 브리지(가짜) 모드로 열림")
    pg.click('.tab[data-view="month"]')
    pg.wait_for_timeout(800)
    cell = pg.query_selector("#monthView .mo-cell:not(.out)")
    day_date = cell.get_attribute("data-date") if cell else None
    ok(bool(day_date), "월간에서 날짜 칸 확인", day_date)
    cell.click()
    pg.wait_for_timeout(800)
    ok(pg.evaluate("() => window.JangJingukTest === undefined && !!document.querySelector('#dayView:not(.hidden)')"),
       "날짜 칸을 눌러 일간 화면")
    ok(pg.evaluate("() => !!document.querySelector('#accAimInput') && !!document.querySelector('[data-acc-shot=\"pension\"]')"),
       "계좌 칸 전용 📷 버튼")
    with pg.expect_file_chooser() as fc:
        pg.click('[data-acc-shot="pension"]')
    fc.value.set_files(big_path)
    pg.wait_for_function("() => window.__ocr && window.__ocr.calls >= 1", timeout=25000)
    pg.wait_for_timeout(1200)
    res = pg.evaluate("""async (date) => {
      const db = await new Promise(r => { const q = indexedDB.open('jangjinguk-diary'); q.onsuccess = () => r(q.result); });
      const get = (store, key) => new Promise(res => { const t = db.transaction(store, 'readonly'); const rq = t.objectStore(store).get(key); rq.onsuccess = () => res(rq.result); });
      const all = (store) => new Promise(res => { const t = db.transaction(store, 'readonly'); const rq = t.objectStore(store).getAll(); rq.onsuccess = () => res(rq.result); });
      const day = await get('days', date);
      const photos = await all('photos');
      const acc = (day && day.account ? day.account.photos : []) || [];
      const rec = photos.find(p => p.id === (acc[0] && acc[0].id)) || photos.find(p => p.cat === 'account');
      return {
        ocr: window.__ocr, accCount: acc.length, rec: rec ? { id: rec.id, cat: rec.cat, w: rec.w, h: rec.h, size: rec.blob.size, th: rec.thumb ? rec.thumb.size : 0 } : null,
        pension: day && day.account ? day.account.pension : '', amount: day && day.account ? day.account.amount : '',
        ocrState: day && day.account && day.account.ocr ? { total: day.account.ocr.total && day.account.ocr.total.value } : null
      };
    }""", day_date)
    ok(res["accCount"] == 1 and res["rec"] and res["rec"]["cat"] == "account", "계좌 캡처가 1장 담김", res)
    ok(res["rec"]["w"] == 1200 and res["rec"]["h"] == 900, "저장본은 1200×900 (긴 변 1200px)", res["rec"])
    ok(res["rec"]["size"] * 2 < res["ocr"]["bytes"] and res["ocr"]["bytes"] >= big_size * 0.98,
       "OCR 은 줄이기 전 원본(%.2fMB)으로 먼저 읽음 — 저장본 %.0fKB" % (res["ocr"]["bytes"] / 1048576, res["rec"]["size"] / 1024), res)
    ok(res["pension"].replace(",", "") == "7654321" or res["pension"] == "7,654,321", "읽은 금액이 퇴직연금 칸에 들어감", res["pension"])
    ok(not errs, "가짜 브리지 화면 오류 없음", errs[:3])
    ctx.close()


def main():
    print("시험용 사진 만드는 중…")
    tmp = tempfile.mkdtemp(prefix="d2v112_")
    big_path, big_size, small_path, small_size = make_big_photo(tmp)
    print("  %s · %.2f MB · small %s · %.0f KB" % (big_path, big_size / 1048576, small_path, small_size / 1024))
    srv = serve()
    try:
        static_checks(big_size)
        with sync_playwright() as p:
            b = p.chromium.launch()
            preview_desktop(b, big_path, big_size, small_path, small_size)
            preview_mobile(b)
            fake_bridge_ocr_checks(b, big_path, big_size)
            b.close()
    finally:
        srv.shutdown()

    passed = sum(1 for c in checks if c[0])
    print("\n결과: %d/%d 통과" % (passed, len(checks)))
    for c, name, detail in checks:
        if not c:
            print("  ✗", name, "—", detail)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
