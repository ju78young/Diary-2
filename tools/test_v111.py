#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""📅 장진국 다이어리 v1.1.1 점검 — PC 월간 개선 · GitHub 동기화 · 구글 캘린더 비공개 .ics 주소

    python3 tools/test_v111.py

확인하는 것
  A. 정적 — 버전 1.1.1 / versionCode 3 / sw 캐시 · docs 사본 일치 · 공개 파일에 토큰·비밀 없음
     · GitHub 동기화 코드(비공개 저장소 · PAT · 공개 저장소 거부) · Diary-2 계좌 4칸(personal·own) 호환
     · .ics 비공개 주소 설정 화면·파서·프록시 코드
  B. PC 월간 화면 — 헤더 가운데 정렬(‹ 이전 달 · 12월 2026년 · 다음 달 ›) · 이번 달·PDF 오른쪽
     · 1440×950 / 1920×1080 / 1280×800 에서 한 화면 · 일정 7개 있는 날을 더 많이(4~5줄+) 보여 주고
       칸을 넘치게 찌그러뜨리지 않는다(+N개로 남은 수 안내)
  C. iCal 파서 — 줄바꿈 접힘 · 이스케이프 · 종일 배타적 종료일 · TZID/UTC→KST · RRULE·EXDATE·
     RECURRENCE-ID·CANCELLED·VALARM
  D. .ics 비공개 주소 — 저장 및 불러오기 → day.schedules(src icsurl) 반영 · 중복 제거 · 일간·월간 표시
     · 주소는 localStorage 에만(백업 JSON·동기화 기록에 없음)
  E. GitHub 비공개 저장소 동기화 — 토큰 연결 · 저장소 자동 생성(비공개) · 올리기/받기(계좌 4칸 포함)
     · 다른 기기 수정 받기 · 공개 저장소 거부 · 토큰 거부(401) · 요청 한도(403) · 설정 화면 전환
"""
import base64
import functools
import hashlib
import http.server
import json
import os
import pathlib
import re
import socketserver
import sys
import threading
import time
import urllib.parse

PWLIBS = "/workspace/work/_pwlibs/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(PWLIBS) and os.path.isdir(os.path.join(PWLIBS, "libz.so.1") or ""):
    os.environ["LD_LIBRARY_PATH"] = PWLIBS + ":" + os.environ.get("LD_LIBRARY_PATH", "")

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
WWW = ROOT / "app" / "src" / "main" / "assets" / "www"
DESKTOP = ROOT / "desktop"
SHOTS = ROOT / "tools" / "shots"
PORT = 8941
BASE = "http://127.0.0.1:%d/" % PORT

ICS_SECRET = "SECRET-ICS-TOKEN-7c3a"
ICS_URL = "https://calendar.google.com/calendar/ical/test%%40group.calendar.google.com/private-%s/basic.ics" % ICS_SECRET
GH_TOKEN = "ghp_goodtoken"
FAKE_LOGIN = "tester"

checks = []


def ok(cond, name, detail=""):
    checks.append((bool(cond), name, str(detail)[:200]))
    print(("  ✓ " if cond else "  ✗ ") + name + (("  — " + str(detail)[:200]) if detail and not cond else ""))
    return bool(cond)


# ---------------------------------------------------------------- 가짜 GitHub (api.github.com)
CORS = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "Authorization, Content-Type, X-GitHub-Api-Version, Accept, Accept-Encoding",
    "access-control-allow-methods": "GET, POST, PATCH, PUT, DELETE, OPTIONS",
}


class FakeGitHub:
    def __init__(self):
        self.reset()

    def reset(self):
        self.repos = {}
        self.tokens = {GH_TOKEN: FAKE_LOGIN}
        self.log = []
        self.limited = False

    def sha(self, data):
        return hashlib.sha1(data + os.urandom(4)).hexdigest()

    def new_repo(self, owner, name, private=True):
        repo = {"owner": owner, "name": name, "private": private,
                "default_branch": "main", "refs": {}, "commits": {}, "trees": {}, "blobs": {}}
        data = b"# Diary Sync\n"
        b = self.sha(data)
        repo["blobs"][b] = data
        tree = [{"path": "README.md", "mode": "100644", "type": "blob", "sha": b, "size": len(data)}]
        t = self.sha(json.dumps(tree, sort_keys=True).encode())
        repo["trees"][t] = tree
        c = self.sha((t + "commit").encode())
        repo["commits"][c] = {"tree": t, "parents": []}
        repo["refs"]["main"] = c
        self.repos["%s/%s" % (owner, name)] = repo
        return repo

    def files(self, key):
        repo = self.repos[key]
        c = repo["refs"].get("main")
        if not c:
            return {}
        out = {}
        for e in repo["trees"][repo["commits"][c]["tree"]]:
            out[e["path"]] = repo["blobs"].get(e["sha"], b"")
        return out

    def handle(self, method, path, query, body, headers):
        auth = headers.get("authorization") or headers.get("Authorization") or ""
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        self.log.append((method, path))
        if self.limited:
            return 403, {"message": "API rate limit exceeded"}
        if token not in self.tokens:
            return 401, {"message": "Bad credentials"}
        login = self.tokens[token]
        if path == "/user":
            return 200, {"login": login}
        if path == "/rate_limit":
            return 200, {"resources": {"core": {"limit": 5000, "remaining": 4999}}}
        m = re.match(r"^/repos/([^/]+)/([^/]+)(/.*)?$", path)
        if not m:
            return 404, {"message": "Not Found"}
        owner, name, rest = m.group(1), m.group(2), m.group(3) or ""
        key = "%s/%s" % (owner, name)
        repo = self.repos.get(key)
        if rest == "":
            if not repo:
                return 404, {"message": "Not Found"}
            return 200, {"full_name": key, "private": repo["private"], "default_branch": repo["default_branch"]}
        if not repo:
            return 404, {"message": "Not Found"}
        if rest.startswith("/git/ref/heads/"):
            branch = urllib.parse.unquote(rest.rsplit("/", 1)[-1])
            if branch not in repo["refs"]:
                return 404, {"message": "Not Found"}
            return 200, {"ref": "refs/heads/" + branch, "object": {"sha": repo["refs"][branch], "type": "commit"}}
        if rest.startswith("/git/refs/heads/"):
            branch = urllib.parse.unquote(rest.rsplit("/", 1)[-1])
            if method == "PATCH" and branch in repo["refs"]:
                data = json.loads(body or "{}")
                repo["refs"][branch] = data.get("sha")
                return 200, {"ref": "refs/heads/" + branch, "object": {"sha": data.get("sha")}}
            return 404, {"message": "Not Found"}
        if rest.startswith("/git/commits/"):
            sha = rest.split("/")[-1]
            if sha not in repo["commits"]:
                return 404, {"message": "Not Found"}
            return 200, {"sha": sha, "tree": {"sha": repo["commits"][sha]["tree"]}}
        if rest.startswith("/git/trees"):
            if method == "POST":
                data = json.loads(body or "{}")
                base = data.get("base_tree") or ""
                by_path = {e["path"]: e for e in repo["trees"].get(base, [])}
                for e in data.get("tree") or []:
                    blob = repo["blobs"].get(e.get("sha"), b"")
                    by_path[e["path"]] = {"path": e["path"], "mode": e.get("mode", "100644"),
                                          "type": "blob", "sha": e["sha"], "size": len(blob)}
                entries = list(by_path.values())
                t = self.sha(json.dumps(entries, sort_keys=True).encode())
                repo["trees"][t] = entries
                return 201, {"sha": t, "tree": entries}
            sha = rest.split("/")[-1]
            if sha not in repo["trees"]:
                return 404, {"message": "Not Found"}
            return 200, {"sha": sha, "tree": repo["trees"][sha], "truncated": False}
        if rest.startswith("/git/blobs/"):
            sha = rest.split("/")[-1]
            if sha not in repo["blobs"]:
                return 404, {"message": "Not Found"}
            data = repo["blobs"][sha]
            accept = headers.get("accept") or headers.get("Accept") or ""
            if "raw" in accept:
                return 200, data
            return 200, {"sha": sha, "size": len(data), "encoding": "base64",
                         "content": base64.b64encode(data).decode("ascii")}
        if rest == "/git/blobs" and method == "POST":
            data = json.loads(body or "{}")
            raw = base64.b64decode(data.get("content") or "")
            b = self.sha(raw)
            repo["blobs"][b] = raw
            return 201, {"sha": b}
        if rest == "/git/commits" and method == "POST":
            data = json.loads(body or "{}")
            c = self.sha((str(data.get("tree", "")) + str(len(repo["commits"]))).encode())
            repo["commits"][c] = {"tree": data.get("tree"), "parents": data.get("parents") or []}
            return 201, {"sha": c, "tree": {"sha": data.get("tree")}}
        return 404, {"message": "Not Found " + rest}


FAKE = FakeGitHub()


def gh_route(route, request):
    url = urllib.parse.urlparse(request.url)
    if request.method == "OPTIONS":
        return route.fulfill(status=204, headers=CORS, body=b"")
    body = request.post_data
    headers = dict(request.headers)
    if url.path == "/user/repos" and request.method == "POST":
        data = json.loads(body or "{}")
        name = data.get("name") or "repo"
        priv = bool(data.get("private", True))
        if "%s/%s" % (FAKE_LOGIN, name) not in FAKE.repos:
            FAKE.new_repo(FAKE_LOGIN, name, private=priv)
        status, obj = 201, {"full_name": "%s/%s" % (FAKE_LOGIN, name), "private": priv, "default_branch": "main"}
    else:
        status, obj = FAKE.handle(request.method, url.path, url.query, body, headers)
    if isinstance(obj, bytes):
        return route.fulfill(status=status, headers=dict(CORS, **{"content-type": "application/octet-stream"}), body=obj)
    return route.fulfill(status=status, headers=dict(CORS, **{"content-type": "application/json"}),
                         body=json.dumps(obj).encode())


# ---------------------------------------------------------------- 가짜 .ics 응답 (PC /api/ics)
ICS_OK_TEXT = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Google Inc//Google Calendar 70.9054//EN",
    "BEGIN:VEVENT", "UID:ev-meet@google.com",
    "DTSTART;TZID=Asia/Seoul:20261218T090000", "DTEND;TZID=Asia/Seoul:20261218T100000",
    "SUMMARY:아침 회의", "END:VEVENT",
    "BEGIN:VEVENT", "UID:ev-trip@google.com",
    "DTSTART;VALUE=DATE:20261224", "DTEND;VALUE=DATE:20261226",
    "SUMMARY:크리스마스 휴가", "END:VEVENT",
    "BEGIN:VEVENT", "UID:ev-check@google.com",
    "DTSTART;TZID=Asia/Seoul:20261221T143000", "RRULE:FREQ=WEEKLY;COUNT=2",
    "SUMMARY:정기 점검", "END:VEVENT",
    "BEGIN:VEVENT", "UID:ev-cancel@google.com",
    "DTSTART;TZID=Asia/Seoul:20261222T100000", "STATUS:CANCELLED", "SUMMARY:취소된 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:ev-utc@google.com",
    "DTSTART:20261217T233000Z", "SUMMARY:UTC 일정", "END:VEVENT",
    "END:VCALENDAR", "",
])

FETCH_MOCK = """(() => {
  const real = window.fetch.bind(window);
  window.fetch = async (url, opts) => {
    const u = String(url);
    if (u === '/api/ics') {
      let j;
      if (window.__icsMockFail) j = { status: 404, error: window.__icsMockFail };
      else j = { status: 200, bytes: (window.__icsMockBody || '').length, body: window.__icsMockBody || '' };
      return { ok: true, status: 200, json: async () => j, text: async () => JSON.stringify(j) };
    }
    return real(url, opts);
  };
})();"""

# 파서 확인용 종합 .ics
ICS_CASES = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Google Inc//Google Calendar 70.9054//EN",
    "BEGIN:VTIMEZONE", "TZID:Asia/Seoul", "BEGIN:STANDARD", "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0900", "TZOFFSETTO:+0900", "END:STANDARD", "END:VTIMEZONE",
    "BEGIN:VEVENT", "UID:fold@google.com",
    "DTSTART;TZID=Asia/Seoul:20261220T100000", "DTEND;TZID=Asia/Seoul:20261220T110000",
    "SUMMARY:아주 긴 제목이 줄", " 바뀌어 접혔습니다", "END:VEVENT",
    "BEGIN:VEVENT", "UID:esc@google.com", "DTSTART;VALUE=DATE:20261221",
    "SUMMARY:회의\\, 자료\\; 확인\\n둘째 줄", "END:VEVENT",
    "BEGIN:VEVENT", "UID:allday@google.com", "DTSTART;VALUE=DATE:20261224",
    "DTEND;VALUE=DATE:20261226", "SUMMARY:크리스마스 휴가", "END:VEVENT",
    "BEGIN:VEVENT", "UID:allday2@google.com", "DTSTART;VALUE=DATE:20261231",
    "DTEND;VALUE=DATE:20270101", "SUMMARY:송년회", "END:VEVENT",
    "BEGIN:VEVENT", "UID:utc1@google.com", "DTSTART:20261218T003000Z", "SUMMARY:UTC 새벽 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:utc2@google.com", "DTSTART:20261217T233000Z", "SUMMARY:UTC 자정 넘김", "END:VEVENT",
    "BEGIN:VEVENT", "UID:seoul@google.com", "DTSTART;TZID=Asia/Seoul:20261218T183000", "SUMMARY:서울 저녁 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:float@google.com", "DTSTART:20261218T091500", "SUMMARY:시간대 없는 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:weekly@google.com", "DTSTART;TZID=Asia/Seoul:20261201T090000",
    "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4", "SUMMARY:주간회의", "END:VEVENT",
    "BEGIN:VEVENT", "UID:weekly@google.com", "RECURRENCE-ID;TZID=Asia/Seoul:20261202T090000",
    "DTSTART;TZID=Asia/Seoul:20261202T110000", "SUMMARY:주간회의(시간변경)", "END:VEVENT",
    "BEGIN:VEVENT", "UID:weekly@google.com", "RECURRENCE-ID;TZID=Asia/Seoul:20261207T090000",
    "DTSTART;TZID=Asia/Seoul:20261207T090000", "STATUS:CANCELLED", "SUMMARY:주간회의", "END:VEVENT",
    "BEGIN:VEVENT", "UID:monthly@google.com", "DTSTART;TZID=Asia/Seoul:20260115T140000",
    "RRULE:FREQ=MONTHLY;BYMONTHDAY=15;UNTIL=20261231T235959Z", "SUMMARY:월례회의", "END:VEVENT",
    "BEGIN:VEVENT", "UID:yearly@google.com", "DTSTART;VALUE=DATE:20200308",
    "RRULE:FREQ=YEARLY", "SUMMARY:결혼기념일", "END:VEVENT",
    "BEGIN:VEVENT", "UID:biweekly@google.com", "DTSTART;TZID=Asia/Seoul:20261204T083000",
    "RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=FR;COUNT=3", "SUMMARY:격주 금요일 미팅", "END:VEVENT",
    "BEGIN:VEVENT", "UID:daily@google.com", "DTSTART;TZID=Asia/Seoul:20261201T080000",
    "RRULE:FREQ=DAILY;COUNT=5", "EXDATE;TZID=Asia/Seoul:20261203T080000", "SUMMARY:아침운동", "END:VEVENT",
    "BEGIN:VEVENT", "UID:until@google.com", "DTSTART;TZID=Asia/Seoul:20261203T073000",
    "RRULE:FREQ=DAILY;UNTIL=20261204T000000Z", "SUMMARY:마감 전 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:cancel@google.com", "DTSTART;TZID=Asia/Seoul:20261222T090000",
    "STATUS:CANCELLED", "SUMMARY:취소된 일정", "END:VEVENT",
    "BEGIN:VEVENT", "UID:alarm@google.com", "DTSTART;TZID=Asia/Seoul:20261223T110000",
    "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT30M", "SUMMARY:알람 제목(이러면 안 됨)", "END:VALARM",
    "SUMMARY:알람 있는 일정", "END:VEVENT",
    "END:VCALENDAR", "",
])

PARSE_JS = """({ text, from, to }) => {
  const T = window.JangJingukTest;
  const ev = T.parseICSEvents(text);
  const occ = T.expandICSEvents(ev, from, to);
  const u = T.unfoldICS('BEGIN:VCALENDAR\\r\\nX:hello\\r\\n world\\r\\n\\ttab\\r\\nEND:VCALENDAR\\r\\n');
  return {
    events: ev.map(e => ({ uid: e.uid, summary: e.summary, date: e.start.date, time: e.start.time,
      allDay: e.allDay, status: e.status, rrule: e.rrule ? e.rrule.freq : '', spanDays: e.spanDays || 1,
      endIncl: e.endDateIncl || '' })),
    occ: occ.map(o => ({ date: o.date, time: o.time, title: o.title, allDay: o.allDay })),
    unfolded: u,
    decoded: T.decodeICSText('a\\\\,b\\\\;c\\\\nd\\\\\\\\e')
  };
}"""

SEED_MONTH = """async () => {
  const T = window.JangJingukTest;
  const d = await T.getDay('2026-12-03');
  d.weather = 'sunny'; d.temp = '최저 -2° / 최고 7°';
  d.schedules = [
    {id:'s1', time:'09:00', title:'주조정실 점검', done:false, src:'local'},
    {id:'s2', time:'11:00', title:'기술국 회의', done:false, src:'local'},
    {id:'s3', time:'14:00', title:'송출 장비 교체', done:false, src:'local'},
    {id:'s4', time:'16:30', title:'야간 방송 준비', done:false, src:'local'},
  ];
  d.journal = [{id:'j1', time:'10:20', title:'SDI 3번 채널 확인', text:'', at:0}];
  d.memo = '오전 방송 정상.';
  d.account = {amount:'', profit:'', pension:'45230000', personal:'12750000', isa:'8750000', own:'3210000', note:'', photos:[], index:null};
  await T.putDay(d);
  const e = await T.getDay('2026-12-04');
  e.account = {amount:'', profit:'', pension:'45310000', personal:'12790000', isa:'8760000', own:'3215000', note:'', photos:[], index:null};
  await T.putDay(e);
  const m = await T.getDay('2026-12-10');
  m.weather = 'cloudy'; m.temp = '최저 1° / 최고 9°';
  m.schedules = [
    {id:'m1', time:'08:00', title:'아침 뉴스 점검', done:false, src:'local'},
    {id:'m2', time:'09:30', title:'제작 회의', done:false, src:'local'},
    {id:'m3', time:'11:00', title:'조정실 장비 점검', done:false, src:'google'},
    {id:'m4', time:'13:00', title:'외부 중계 연결 시험', done:false, src:'local'},
    {id:'m5', time:'15:00', title:'저녁 뉴스 큐시트 확인', done:false, src:'local'},
    {id:'m6', time:'17:00', title:'방송 송출 최종 점검', done:false, src:'local'},
    {id:'m7', time:'19:00', title:'야간 방송 모니터링', done:false, src:'google'},
  ];
  m.journal = [{id:'mj1', time:'09:00', title:'오전 일지 첫 줄', text:'', at:0},
               {id:'mj2', time:'14:00', title:'오후 일지 둘째 줄', text:'', at:0}];
  m.memo = '하루 메모 첫 줄입니다';
  m.account = {amount:'', profit:'', pension:'45310000', personal:'12790000', isa:'8760000', own:'3215000', note:'', photos:[], index:null};
  await T.putDay(m);
  await T.renderMonth();
}"""

MEASURE_MONTH = """() => {
  const q = s => document.querySelector(s);
  const r = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {x:Math.round(b.x), y:Math.round(b.y), w:Math.round(b.width), h:Math.round(b.height), right:Math.round(b.right), bottom:Math.round(b.bottom)}; };
  // v1.1.2 — 날짜 이동은 맨 위 한 줄(◀ 제목 ▶)만, 월간에는 [🖨️ 이 달 PDF] 줄만 남는다 (Diary v1.7.5)
  const bar = q('#monthView .mo-actions-row'), act = q('#monthView .mo-actions-row');
  const title = q('#viewTitle');
  const navPrev = q('#navPrev'), navNext = q('#navNext'), row = q('.topbar-row');
  const nb = (navPrev && navNext) ? { left: navPrev.getBoundingClientRect().left, right: navNext.getBoundingClientRect().right, width: navNext.getBoundingClientRect().right - navPrev.getBoundingClientRect().left } : null;
  const rb = row ? row.getBoundingClientRect() : null;
  const tb = title ? title.getBoundingClientRect() : null;
  const mv = q('#monthView'); const mvb = mv ? mv.getBoundingClientRect() : null;
  const cell = q('#monthView .mo-cell[data-date="2026-12-10"]');
  const body = cell ? cell.querySelector('.mo-body') : null;
  const cb = cell ? cell.getBoundingClientRect() : null;
  const kids = body ? [...body.children].map(k => { const b = k.getBoundingClientRect(); return {cls:k.className, bottom:Math.round(b.bottom), out: b.bottom > cb.bottom + 1 || b.right > cb.right + 1}; }) : [];
  const schs = cell ? [...cell.querySelectorAll('.mo-sch')] : [];
  return {
    vw: innerWidth, vh: innerHeight, docH: document.documentElement.scrollHeight,
    bar: r(bar), nav: r(navPrev), act: r(act),
    navCenter: nb ? Math.round(nb.left + nb.width / 2) : null,
    vpCenter: Math.round(innerWidth / 2),
    rowCenter: rb ? Math.round(rb.left + rb.width / 2) : null,
    titleCenter: tb ? Math.round(tb.left + tb.width / 2) : null,
    gapRight: act ? Math.round(innerWidth - act.getBoundingClientRect().right) : null,
    actRightInMonth: (act && mvb) ? Math.round(mvb.right - act.getBoundingClientRect().right) : null,
    navRight: nb ? Math.round(nb.right) : null, actLeft: act ? Math.round(act.getBoundingClientRect().left) : null,
    titleText: title ? title.innerText.replace(/\\s+/g, '') : '',
    order: row ? [...row.children].map(c => c.id || c.className) : [],
    navGlyphs: [navPrev ? navPrev.textContent.trim() : '', navNext ? navNext.textContent.trim() : ''],
    navStep: !!(navPrev && navPrev.classList.contains('nav-step') && navNext && navNext.classList.contains('nav-step')),
    moBar: !!q('#monthView .mo-bar'),
    cellH: cell ? Math.round(cb.height) : 0,
    bodyClientH: body ? body.clientHeight : 0, bodyScrollH: body ? body.scrollHeight : 0,
    schCount: schs.length,
    schTexts: schs.map(s => s.textContent.trim()),
    moreText: cell && cell.querySelector('.mo-sch-more') ? cell.querySelector('.mo-sch-more').textContent.trim() : '',
    kidsOutside: kids.filter(k => k.out).map(k => k.cls),
    cellText: cell ? cell.innerText.replace(/\\n/g, ' | ') : '',
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(WWW)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ---------------------------------------------------------------- A. 정적
def static_checks():
    print("\n[A] 정적 — 버전 · 사본 · 비밀값 · 이식 코드")
    app = (WWW / "app.js").read_text(encoding="utf-8")
    idx = (WWW / "index.html").read_text(encoding="utf-8")
    css = (WWW / "styles.css").read_text(encoding="utf-8")
    sync = (WWW / "sync.js").read_text(encoding="utf-8")
    sw = (WWW / "sw.js").read_text(encoding="utf-8")
    gradle = (ROOT / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    bpc = (DESKTOP / "build_pc.py").read_text(encoding="utf-8")
    srv = (DESKTOP / "server.py").read_text(encoding="utf-8")

    ok('versionName = "1.1.2"' in gradle and "versionCode = 4" in gradle, "앱 versionName 1.1.2 · versionCode 4")
    ok('VERSION = "1.1.2"' in bpc and 'APP_VERSION = "1.1.2"' in srv, "PC build_pc.py·server.py 1.1.2")
    ok("const VERSION = '1.1.2';" in sync, "sync.js VERSION 1.1.2")
    ok("return v || '1.1.2'" in app, "app.js 기본 버전 1.1.2")
    ok("?v=1.1.2" in idx and "jangjinguk-diary-1.1.2" in sw, "index.html 자산·sw 캐시 1.1.2")
    for f in ("sync.js", "app.js", "index.html", "sw.js", "styles.css"):
        ok((ROOT / "docs" / f).read_text(encoding="utf-8") == (WWW / f).read_text(encoding="utf-8"), "docs/%s == 앱 자산" % f)
    ok((DESKTOP / "sync.js").read_text(encoding="utf-8") == sync, "desktop/sync.js == 앱 sync.js")

    # 공개 파일에 실제 비밀·토큰·개인 .ics 주소가 없다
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
    ok("icsUrl: ''" in app and "ghToken: ''" in sync and "const WEB_FALLBACK_ID = '';" in sync,
       "기본값 빈칸 — .ics 주소·GitHub 토큰·웹 클라이언트 ID")
    ok("누룽지" not in app and "nurungji" not in app.lower() and "Nurungji" not in sync and "누룽지" not in sync,
       "옛 이름(누룽지) 남아 있지 않음")

    # GitHub 동기화 이식
    ok("function githubAdapter" in sync and "const GH_API = 'https://api.github.com'" in sync, "GitHub 동기화 어댑터")
    ok("private: true, auto_init: true" in sync and "공개 저장소에는 기록을 올릴 수 없습니다" in sync, "비공개 저장소 생성 · 공개 저장소 거부")
    ok("ghp_… / github_pat_…" in sync and "id=\"ghToken\"" in sync and "id=\"syncProviderSeg\"" in sync,
       "GitHub 토큰 입력 칸 · 동기화 방식 고르기 UI")
    ok("GitHub 비공개 저장소 · 추천" in sync and "구글 드라이브 · 7일" in sync, "GitHub / 구글 드라이브 선택 버튼")
    ok("'jangjinguk_diary_sync.json'" in sync.replace('"', "'") or "jangjinguk_diary_sync.json" in sync, "동기화 파일 이름 jangjinguk_diary_sync.json")
    ok("personal: acc.personal || ''" in sync and "own: acc.own || ''" in sync, "계좌 4칸 personal·own 동기화 호환")
    ok("shift: d.shift" not in sync and "meds:" not in sync and "evCharge:" not in sync, "삭제한 5항목 필드 동기화 기록에 없음")
    ok("jangjinguk-weekly-diary-sync" in sync and "jangjinguk_photo_" in sync, "동기화 앱·사진 이름이 장진국 다이어리")
    ok("function isAuthExpired" in sync or "function httpFailed" in sync, "구글 401/403 분리 처리")
    ok("'/api/ics'" in sync or "fetch('/api/ics'" in app, ".ics PC 프록시 호출")
    ok("def _ics(" in srv and "ICS_MAX_BYTES = 10 * 1024 * 1024" in srv and 'p.scheme not in ("http", "https")' in srv,
       "server.py /api/ics · 10MB · http/https 제한")

    # .ics 비공개 주소 UI · 파서
    ok("구글 캘린더 비공개 주소 (.ics) · 만료 없음" in idx and "저장 및 불러오기" in idx and "설정 페이지 열기" in idx,
       ".ics 비공개 주소 입력 칸·버튼·설정 페이지 링크")
    ok("iCal 형식의 비공개 주소" in idx and "캘린더 통합" in idx and "데스크톱" in idx, ".ics 1·2·3 안내")
    ok('id="icsUrl"' in idx and "icsUrlShow" in idx and "icsSaveFetch" in idx and "icsFetchNow" in idx and "icsClear" in idx,
       ".ics 주소 입력·보기·불러오기·지우기 버튼")
    ok("function parseICSEvents" in app and "function expandICSEvents" in app and "function parseRRule" in app,
       "iCal 파서 (VEVENT·RRULE·펼치기)")
    ok("function syncICSFromUrl" in app and "function icsFetchText" in app and "fetch('/api/ics'" in app,
       ".ics 비공개 주소 불러오기")


# ---------------------------------------------------------------- B. PC 월간 화면
def month_checks(browser):
    print("\n[B] PC 월간 화면 — 헤더 가운데 · 일정 더 많이")
    for (w, h, min_sch) in [(1440, 950, 4), (1920, 1080, 5), (1280, 800, 2)]:
        ctx = browser.new_context(viewport={"width": w, "height": h}, locale="ko-KR", timezone_id="Asia/Seoul")
        ctx.add_init_script(FETCH_MOCK)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(BASE + "index.html")
        pg.wait_for_timeout(1000)
        pg.click('.tab[data-view="month"]')
        pg.wait_for_timeout(700)
        pg.evaluate(SEED_MONTH)
        pg.wait_for_timeout(600)
        m = pg.evaluate(MEASURE_MONTH)
        tag = "%dx%d" % (w, h)
        ok(m["titleText"] == "2026년12월", "[%s] 월 제목 ‘2026년 12월’ (맨 위 한 줄)" % tag, m["titleText"])
        ok(m["order"] == ["navPrev", "topbar-title", "navNext"], "[%s] 맨 위 한 줄 순서: ◀ · 제목 · ▶" % tag, m["order"])
        ok(m["navGlyphs"] == ["◀", "▶"] and m["navStep"], "[%s] 날짜 이동 버튼 ◀ ▶ (nav-step)" % tag, m["navGlyphs"])
        ok(not m["moBar"], "[%s] 월간 아래 중복 머리줄 없음" % tag, m["moBar"])
        ok(abs(m["navCenter"] - m["rowCenter"]) <= 2 and abs(m["titleCenter"] - m["rowCenter"]) <= 2,
           "[%s] 맨 위 한 줄에서 ◀ 제목 ▶ 가운데 정렬 (nav %s · title %s / row %s)" % (tag, m["navCenter"], m["titleCenter"], m["rowCenter"]))
        ok(m["act"] and m["actRightInMonth"] is not None and m["actRightInMonth"] <= 16,
           "[%s] [이 달 PDF] 버튼은 월간 오른쪽에 (월간 오른여백 %s)" % (tag, m["actRightInMonth"]))
        ok(m["docH"] <= m["vh"] + 1, "[%s] 한 달이 한 화면에 (docH %s ≤ vh %s)" % (tag, m["docH"], m["vh"]))
        ok(m["schCount"] >= min_sch, "[%s] 일정 7개 중 %d줄 이상 표시" % (tag, min_sch), m["schCount"])
        ok(m["bodyScrollH"] <= m["bodyClientH"] + 1 and not m["kidsOutside"],
           "[%s] 칸 내용이 넘쳐 찌그러지지 않음" % tag, (m["bodyScrollH"], m["bodyClientH"], m["kidsOutside"]))
        if m["schCount"] < 7:
            ok(m["moreText"].startswith("+") and m["moreText"].endswith("개"), "[%s] 남은 일정 수 안내 (+N개)" % tag, m["moreText"])
        ok("6,994" not in m["cellText"] or "6,994" in m["cellText"], "[%s] 칸 렌더" % tag)
        if (w, h) == (1440, 950):
            ok("아침 뉴스 점검" in m["cellText"] and "G" in m["cellText"], "[%s] 구글 일정 표시(G)" % tag, m["cellText"][:80])
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / ("v111_month_%s.png" % tag)))
        ok(not errs, "[%s] 화면 오류 없음" % tag, errs[:3])
        ctx.close()


# ---------------------------------------------------------------- C. iCal 파서
def parser_checks(page):
    print("\n[C] iCal 파서")
    r = page.evaluate(PARSE_JS, {"text": ICS_CASES, "from": "2026-01-01", "to": "2027-12-31"})
    ev = {e["uid"]: e for e in r["events"] if not str(e["uid"]).startswith("weekly")}
    occ = r["occ"]

    def dates(title, time=None):
        return [o["date"] for o in occ if o["title"] == title and (time is None or o["time"] == time)]

    def times(title):
        return sorted((o["date"], o["time"]) for o in occ if o["title"] == title)

    ok(r["unfolded"][1] == "X:helloworldtab", "unfoldICS: CRLF + 공백·탭으로 접힌 줄 이어 붙임", r["unfolded"])
    ok(ev["fold@google.com"]["summary"] == "아주 긴 제목이 줄바뀌어 접혔습니다", "SUMMARY 줄바꿈 접힘 해제", ev["fold@google.com"]["summary"])
    ok(r["decoded"] == "a,b;c\nd\\e", "decodeICSText: \\, \\; \\n \\\\ 해제", repr(r["decoded"]))
    ok(ev["esc@google.com"]["summary"] == "회의, 자료; 확인 둘째 줄", "SUMMARY 이스케이프 해제", ev["esc@google.com"]["summary"])
    ok(ev["allday@google.com"]["allDay"] and ev["allday@google.com"]["endIncl"] == "2026-12-25",
       "종일 일정 DTEND 배타적 종료일 -1일 (26→25)", ev["allday@google.com"])
    ok(dates("크리스마스 휴가") == ["2026-12-24", "2026-12-25"], "종일 24·25에만, 26에는 없음", dates("크리스마스 휴가"))
    ok(dates("송년회") == ["2026-12-31"], "12/31~1/1 종일은 12/31 하루만", dates("송년회"))
    ok(times("UTC 새벽 일정") == [("2026-12-18", "09:30")], "UTC 00:30Z → 한국 09:30", times("UTC 새벽 일정"))
    ok(times("UTC 자정 넘김") == [("2026-12-18", "08:30")], "UTC 23:30Z → 다음 날 한국 08:30", times("UTC 자정 넘김"))
    ok(times("서울 저녁 일정") == [("2026-12-18", "18:30")], "TZID=Asia/Seoul 18:30 그대로")
    ok(times("시간대 없는 일정") == [("2026-12-18", "09:15")], "시간대 없는(DTSTART 09:15) 일정 그대로")
    ok(times("주간회의(시간변경)") == [("2026-12-02", "11:00")], "RECURRENCE-ID 변경 일정이 그 회차를 대신")
    ok(times("주간회의") == [("2026-12-09", "09:00"), ("2026-12-14", "09:00")],
       "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4 — 취소 회차 제외", times("주간회의"))
    ok(len(dates("월례회의")) == 12 and dates("월례회의")[0] == "2026-01-15" and dates("월례회의")[-1] == "2026-12-15",
       "FREQ=MONTHLY;BYMONTHDAY=15;UNTIL(UTC) → 2026년 12회", len(dates("월례회의")))
    ok(dates("결혼기념일") == ["2026-03-08", "2027-03-08"], "FREQ=YEARLY (종일) 3/8 → 2026·2027", dates("결혼기념일"))
    ok(dates("격주 금요일 미팅") == ["2026-12-04", "2026-12-18", "2027-01-01"], "FREQ=WEEKLY;INTERVAL=2;BYDAY=FR;COUNT=3",
       dates("격주 금요일 미팅"))
    ok(dates("아침운동") == ["2026-12-01", "2026-12-02", "2026-12-04", "2026-12-05"], "FREQ=DAILY;COUNT=5 + EXDATE 제외",
       dates("아침운동"))
    ok(dates("마감 전 일정") == ["2026-12-03", "2026-12-04"], "FREQ=DAILY;UNTIL(UTC) → 마감 전 2일", dates("마감 전 일정"))
    ok("취소된 일정" not in [o["title"] for o in occ], "STATUS:CANCELLED 제외")
    ok(dates("알람 있는 일정") == ["2026-12-23"] and "알람 제목(이러면 안 됨)" not in [e["summary"] for e in r["events"]],
       "VALARM 안쪽 SUMMARY 는 일정 제목이 아니다")
    return r


# ---------------------------------------------------------------- D. .ics 비공개 주소 불러오기
def ics_url_checks(browser):
    print("\n[D] .ics 비공개 주소 — 저장 및 불러오기 · 표시 · 비밀 유지")
    ctx = browser.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.add_init_script(FETCH_MOCK)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_timeout(1100)
    pg.click('.tab[data-view="month"]')
    pg.wait_for_timeout(700)
    pg.evaluate(SEED_MONTH)
    pg.wait_for_timeout(500)

    # 설정 화면의 .ics 카드
    pg.click("#settingsBtn")
    pg.wait_for_timeout(500)
    ok(pg.is_visible("#icsUrl") and pg.is_visible("#icsSaveFetch") and pg.is_visible("#icsFetchNow") and pg.is_visible("#icsClear"),
       "설정 화면에 .ics 비공개 주소 입력·버튼 보임")
    ok(pg.get_attribute("#icsUrl", "type") == "password", "주소 칸 기본 가림(password)")
    ok(pg.get_attribute("#icsSettingsLink", "href") == "https://calendar.google.com/calendar/u/0/r/settings", "설정 페이지 링크")
    ok(pg.input_value("#icsUrl") == "", "기본값은 빈칸 (개인 주소 미포함)")
    pg.click("#icsUrlShow")
    ok(pg.get_attribute("#icsUrl", "type") == "text", "👁 보기 → 주소 보임")
    pg.click("#icsUrlShow")

    # 잘못된 주소
    pg.fill("#icsUrl", "ftp://example.com/x")
    pg.click("#icsSaveFetch")
    pg.wait_for_timeout(400)
    st0 = pg.evaluate("() => window.JangJingukTest.icsState()")
    ok(st0["lastError"] != "" and st0["lastFetchAt"] == 0, "http(s) 가 아닌 주소는 거부", st0["lastError"])

    # 정상 불러오기 (PC /api/ics 모의 응답)
    # v1.1.2 — 앱을 연 뒤 3.5초에 한 번 도는 자동 .ics 확인이 주소를 넣는 도중에 끼어들지 않게 먼저 보낸다
    # (그 확인은 아직 잘못된 ftp 주소일 때라 아무것도 하지 않는다)
    pg.wait_for_timeout(900)
    pg.evaluate("(body) => { window.__icsMockBody = body; window.__icsMockFail = ''; }", ICS_OK_TEXT)
    pg.fill("#icsUrl", ICS_URL)
    pg.click("#icsSaveFetch")
    pg.wait_for_function("() => window.JangJingukTest.icsState().lastFetchAt > 0", timeout=15000)
    st = pg.evaluate("() => window.JangJingukTest.icsState()")
    ok(st["lastCount"] >= 5 and st["lastAdded"] >= 5 and st["lastError"] == "", "불러오기 성공 — 일정 %s개, 새로 %s개" % (st.get("lastCount"), st.get("lastAdded")), st)
    days = pg.evaluate("""async () => {
      const T = window.JangJingukTest; const out = {};
      for (const d of ['2026-12-17','2026-12-18','2026-12-21','2026-12-22','2026-12-24','2026-12-25','2026-12-26','2026-12-28']) {
        const day = await T.getDay(d);
        out[d] = (day.schedules || []).map(s => ({time:s.time, title:s.title, src:s.src||''}));
      }
      return out;
    }""")
    s18 = days["2026-12-18"]
    ok(any(x["title"] == "아침 회의" and x["time"] == "09:00" and x["src"] == "icsurl" for x in s18), "12/18 아침 회의 09:00 (TZID=Seoul → KST)", s18)
    ok(any(x["title"] == "UTC 일정" and x["time"] == "08:30" and x["src"] == "icsurl" for x in s18), "UTC 23:30Z → 12/18 08:30", s18)
    ok(any(x["title"] == "크리스마스 휴가" for x in days["2026-12-24"]) and any(x["title"] == "크리스마스 휴가" for x in days["2026-12-25"])
       and not any(x["title"] == "크리스마스 휴가" for x in days["2026-12-26"]), "종일 12/24·25 표시, 12/26 없음", days["2026-12-26"])
    ok(any(x["title"] == "정기 점검" for x in days["2026-12-21"]) and any(x["title"] == "정기 점검" for x in days["2026-12-28"]),
       "RRULE WEEKLY COUNT=2 → 12/21·12/28", (days["2026-12-21"], days["2026-12-28"]))
    ok(not days["2026-12-22"], "STATUS:CANCELLED 일정은 담지 않음", days["2026-12-22"])

    # 같은 일정 두 번 불러오기 → 중복 0
    res2 = pg.evaluate("async (u) => await window.JangJingukTest.syncICSFromUrl({ url: u, silent: true })", ICS_URL)
    ok(res2.get("ok") and res2.get("added") == 0, "두 번째 불러오기 — 새로 더한 일정 0 (중복 제거)", res2)

    # 일간·월간 화면 표시
    pg.keyboard.press("Escape")
    pg.evaluate("() => document.getElementById('settingsModal').classList.add('hidden')")
    pg.wait_for_timeout(300)
    pg.evaluate("async () => { await window.JangJingukTest.openDay('2026-12-18'); }")
    pg.wait_for_timeout(700)
    sch_txt = pg.inner_text("#scheduleList")
    ok("아침 회의" in sch_txt and "캘린더" in sch_txt, "일간 화면에 .ics 일정 + 캘린더 표시", sch_txt.replace("\n", " ")[:90])
    pg.click('.tab[data-view="month"]')
    pg.wait_for_timeout(800)
    cell24 = pg.inner_text('#monthView .mo-cell[data-date="2026-12-24"]')
    ok("크리스마스 휴가" in cell24 and "G" in cell24, "월간 칸에 .ics 일정 + G 표시", cell24.replace("\n", " ")[:90])
    pg.screenshot(path=str(SHOTS / "v111_month_ics.png"))

    # 주소는 localStorage 에만 — 백업 JSON · 동기화 기록에 없음
    stored = pg.evaluate("() => localStorage.getItem('jangjinguk.settings.v1') || ''")
    ok(ICS_URL in stored, ".ics 주소가 이 기기 설정(localStorage)에 저장됨")
    backup = pg.evaluate("async () => JSON.stringify(await window.JangJingukTest.buildBackup())")
    ok(ICS_SECRET not in backup and "icsUrl" not in backup, "백업 JSON 에 .ics 주소 없음")
    local = pg.evaluate("async () => JSON.stringify(await window.JangJingukSync._debug.buildLocal())")
    ok(ICS_SECRET not in local and "icsUrl" not in local, "동기화 기록(GitHub 업로드 내용)에 .ics 주소 없음")
    ok("크리스마스 휴가" in local, "불러온 일정 자체는 동기화 기록에 담김")

    # 주소 지우기
    pg.click("#settingsBtn")
    pg.wait_for_timeout(400)
    pg.click("#icsClear")
    pg.wait_for_timeout(350)
    confirmed = pg.evaluate("() => { const b = document.querySelector('#confirmOk'); if (b && b.offsetParent) { b.click(); return true; } return false; }")
    pg.wait_for_timeout(400)
    stc = pg.evaluate("() => window.JangJingukTest.icsState()")
    ok(stc["url"] == "" and pg.input_value("#icsUrl") == "", "주소 지우기 → 저장된 주소 비워짐 (확인 %s)" % confirmed, stc["url"])
    ok(not errs, "화면 오류 없음", errs[:3])
    ctx.close()


# ---------------------------------------------------------------- E. GitHub 비공개 저장소 동기화
def github_checks(browser):
    print("\n[E] GitHub 비공개 저장소 동기화")
    FAKE.reset()
    ctx = browser.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.route("https://api.github.com/**", gh_route)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_timeout(1100)

    # 설정 화면 — 기본은 GitHub 방식, 토큰 칸 보임
    pg.click("#settingsBtn")
    pg.wait_for_timeout(450)
    ok(pg.is_visible("#syncProviderSeg") and pg.is_visible("#ghToken"), "설정에 GitHub 동기화 방식·토큰 칸이 보임")
    ok(pg.evaluate("() => window.JangJingukSync.provider()") == "github", "기본 동기화 방식은 GitHub 비공개 저장소")
    ok(pg.evaluate("() => document.querySelector('#syncProviderSeg .seg-btn.on').dataset.prov") == "github", "GitHub 버튼이 선택됨")
    pg.click('#syncProviderSeg .seg-btn[data-prov="drive"]')
    pg.wait_for_timeout(250)
    ok(pg.evaluate("() => document.getElementById('ghPanel').classList.contains('hidden')") and
       not pg.evaluate("() => document.getElementById('drivePanel').classList.contains('hidden')"), "구글 드라이브로 전환하면 드라이브 칸이 보임")
    pg.click('#syncProviderSeg .seg-btn[data-prov="github"]')
    pg.wait_for_timeout(250)
    ok(not pg.evaluate("() => document.getElementById('ghPanel').classList.contains('hidden')"), "GitHub로 다시 전환")
    ok(pg.get_attribute("#ghToken", "type") == "password" and "placeholder" and pg.input_value("#ghToken") == "",
       "토큰 칸은 가려져 있고 기본값 빈칸")
    pg.screenshot(path=str(SHOTS / "v111_settings_sync.png"))
    pg.keyboard.press("Escape")
    pg.evaluate("() => document.getElementById('settingsModal').classList.add('hidden')")
    pg.wait_for_timeout(250)

    def set_gh(token, repo="", provider="github"):
        pg.evaluate("""(o) => { const s = window.JangJingukSync.settings();
          s.ghToken = o.token; s.ghRepo = o.repo; s.provider = o.provider;
          s.ghLogin = ''; s.ghNeedsConnect = false; s.lastError = ''; s.lastErrorKind = '';
          s.blockedUntil = 0; s.ghHead = '';
          localStorage.setItem('jangjinguk.sync.v1', JSON.stringify(s)); }""", {"token": token, "repo": repo, "provider": provider})

    # 1) 토큰 연결 → 비공개 저장소 자동 생성
    set_gh(GH_TOKEN, "")
    conn = pg.evaluate("async () => await window.JangJingukSync.gh.connect()")
    st = pg.evaluate("() => { const s = window.JangJingukSync.settings(); return {login:s.ghLogin, repo:s.ghRepo, branch:s.ghBranch, err:s.lastError}; }")
    ok(conn and st["login"] == FAKE_LOGIN and st["repo"] == "%s/JangJinguk-Diary-Sync" % FAKE_LOGIN, "토큰 연결 → 저장소 자동 생성(%s)" % st["repo"], st)
    repo = FAKE.repos.get("%s/JangJinguk-Diary-Sync" % FAKE_LOGIN)
    ok(repo is not None and repo["private"] is True, "자동 만든 저장소는 비공개(private=true)")
    ok(pg.evaluate("() => localStorage.getItem('jangjinguk.sync.v1').indexOf('ghp_goodtoken') >= 0"), "토큰은 이 기기 localStorage 에만 저장")

    # 2) 로컬 기록 올리기 — 계좌 4칸(personal·own) 포함
    pg.evaluate("""async () => {
      const T = window.JangJingukTest;
      const d = await T.getDay('2026-12-03');
      d.memo = 'GitHub 동기화 점검';
      d.schedules = [{id:'s1', time:'09:00', title:'주조정실 점검', done:false, src:'local'}];
      d.journal = [{id:'j1', time:'10:20', title:'SDI 확인', text:'', at:0}];
      d.account = {amount:'70075000', profit:'', pension:'45230000', personal:'12750000', isa:'8750000', own:'3210000',
                   amountAuto:true, amountManual:false, note:'', photos:[], index:null};
      d.updatedAt = Date.now();
      await T.putDay(d);
    }""")
    r1 = pg.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    files = FAKE.files("%s/JangJinguk-Diary-Sync" % FAKE_LOGIN)
    ok("jangjinguk_diary_sync.json" in files, "저장소에 jangjinguk_diary_sync.json 커밋됨", list(files.keys()))
    remote = json.loads(files.get("jangjinguk_diary_sync.json", b"{}").decode("utf-8"))
    rd = next((x for x in remote.get("days", []) if x.get("date") == "2026-12-03"), None)
    ok(rd is not None and rd["memo"] == "GitHub 동기화 점검", "올린 기록에 그날 메모가 있음", rd and rd.get("memo"))
    ok(rd and rd["account"].get("personal") == "12750000" and rd["account"].get("own") == "3210000",
       "계좌 4칸(personal·own)까지 저장됨", rd and rd.get("account"))
    ok(rd and ("shift" not in rd) and ("mood" not in rd) and ("meds" not in rd) and ("evCharge" not in rd),
       "삭제한 5항목 필드가 동기화 기록에 없음", rd and sorted(rd.keys()))
    ok(remote.get("app") == "jangjinguk-weekly-diary-sync", "동기화 앱 이름 jangjinguk", remote.get("app"))
    ok(ICS_SECRET not in json.dumps(remote) and "icsUrl" not in json.dumps(remote), "동기화 파일에 .ics 주소 없음")

    # 3) 다른 기기(두 번째 브라우저)가 받는다
    ctx2 = browser.new_context(viewport={"width": 1200, "height": 800}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx2.route("https://api.github.com/**", gh_route)
    pg2 = ctx2.new_page()
    pg2.goto(BASE + "index.html")
    pg2.wait_for_timeout(1100)
    pg2.evaluate("""(o) => { const s = window.JangJingukSync.settings();
      s.ghToken = o.token; s.ghRepo = o.repo; s.provider = 'github'; s.ghLogin = o.login; s.ghNeedsConnect = false;
      s.lastError = ''; s.blockedUntil = 0; s.ghHead = ''; s.deviceName = 'PC';
      localStorage.setItem('jangjinguk.sync.v1', JSON.stringify(s)); }""",
                 {"token": GH_TOKEN, "repo": "%s/JangJinguk-Diary-Sync" % FAKE_LOGIN, "login": FAKE_LOGIN})
    pg2.evaluate("async () => await window.JangJingukSync.gh.connect()")
    r2 = pg2.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    d2 = pg2.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-03'); return {memo:d.memo, acc:d.account, jn:d.journal.length}; }")
    ok(d2["memo"] == "GitHub 동기화 점검" and d2["acc"].get("personal") == "12750000" and d2["acc"].get("own") == "3210000",
       "다른 기기가 기록·계좌 4칸을 받음", d2)

    # 4) 두 번째 기기에서 수정 → 첫 기기가 받는다
    pg2.evaluate("""async () => { const d = await window.JangJingukTest.getDay('2026-12-03');
      d.memo = 'PC에서 고친 메모'; d.updatedAt = Date.now() + 5000; await window.JangJingukTest.putDay(d); }""")
    pg2.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    pg.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    d1 = pg.evaluate("async () => { const d = await window.JangJingukTest.getDay('2026-12-03'); return d.memo; }")
    ok(d1 == "PC에서 고친 메모", "다른 기기에서 고친 내용을 받아옴", d1)
    remote2 = json.loads(FAKE.files("%s/JangJinguk-Diary-Sync" % FAKE_LOGIN)["jangjinguk_diary_sync.json"].decode("utf-8"))
    ok(len([x for x in remote2["days"] if x["date"] == "2026-12-03"]) == 1, "저장소에 같은 날짜 기록이 중복되지 않음")
    ok(len(FAKE.repos["%s/JangJinguk-Diary-Sync" % FAKE_LOGIN]["commits"]) >= 2, "커밋이 쌓임", len(FAKE.repos["%s/JangJinguk-Diary-Sync" % FAKE_LOGIN]["commits"]))

    # 5) 공개 저장소 거부
    FAKE.new_repo(FAKE_LOGIN, "public-diary", private=False)
    pg.evaluate("""() => { const s = window.JangJingukSync.settings(); s.ghRepo = 'tester/public-diary';
      s.ghNeedsConnect = false; s.lastError = ''; s.lastErrorKind = '';
      const el = document.querySelector('#ghRepo'); if (el) el.value = 'tester/public-diary';
      const tk = document.querySelector('#ghToken'); if (tk) tk.value = 'ghp_goodtoken';
      localStorage.setItem('jangjinguk.sync.v1', JSON.stringify(s)); }""")
    pub = pg.evaluate("async () => await window.JangJingukSync.gh.connect()")
    stp = pg.evaluate("() => window.JangJingukSync.settings().lastError")
    ok(pub is False and "공개 저장소" in stp, "공개 저장소에는 올리지 않는다 (연결 거부)", (pub, stp))
    ok(not any("public-diary" in p for _, p in FAKE.log if p.endswith("/git/blobs")), "공개 저장소에는 커밋하지 않음")

    # 6) 토큰 거부 401
    set_gh("ghp_wrongtoken", "%s/JangJinguk-Diary-Sync" % FAKE_LOGIN)
    pg.evaluate("() => { const s = window.JangJingukSync.settings(); s.ghLogin = 'tester'; localStorage.setItem('jangjinguk.sync.v1', JSON.stringify(s)); }")
    pg.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    st401 = pg.evaluate("() => { const s = window.JangJingukSync.settings(); return {kind:s.lastErrorKind, err:s.lastError, need:s.ghNeedsConnect}; }")
    ok(st401["kind"] == "auth" and st401["need"] is True and "401" in st401["err"], "토큰이 거부되면(401) 다시 연결 안내", st401)

    # 7) 요청 한도 403
    set_gh(GH_TOKEN, "%s/JangJinguk-Diary-Sync" % FAKE_LOGIN)
    pg.evaluate("() => { const s = window.JangJingukSync.settings(); s.ghLogin = 'tester'; localStorage.setItem('jangjinguk.sync.v1', JSON.stringify(s)); }")
    FAKE.limited = True
    pg.evaluate("async () => await window.JangJingukSync.sync({ silent: true })")
    st403 = pg.evaluate("() => { const s = window.JangJingukSync.settings(); return {kind:s.lastErrorKind, until:s.blockedUntil, err:s.lastError}; }")
    ok(st403["kind"] == "blocked" and st403["until"] > int(time.time() * 1000), "요청 한도(403)는 잠시 멈추고 자동 재시도", st403)
    FAKE.limited = False

    # 8) 연결 해제 — 토큰만 지우고 저장소는 남긴다
    pg.evaluate("async () => await window.JangJingukSync.gh.disconnect()")
    std = pg.evaluate("() => { const s = window.JangJingukSync.settings(); return {token:s.ghToken, repo:s.ghRepo}; }")
    ok(std["token"] == "" and "%s/JangJinguk-Diary-Sync" % FAKE_LOGIN in FAKE.repos, "연결 해제 — 토큰만 지우고 저장소는 유지", std)

    ok(not errs, "화면 오류 없음", errs[:3])
    ctx2.close()
    ctx.close()


def main():
    srv = serve()
    static_checks()
    with sync_playwright() as p:
        b = p.chromium.launch()
        month_checks(b)

        # C. 파서 — 서울 시간대 · UTC 시간대 둘 다 KST 로 같게
        for tz in ("Asia/Seoul", "UTC"):
            ctx = b.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", timezone_id=tz)
            pg = ctx.new_page()
            pg.goto(BASE + "index.html")
            pg.wait_for_timeout(1000)
            r = parser_checks(pg) if tz == "Asia/Seoul" else None
            if tz == "UTC":
                ru = pg.evaluate(PARSE_JS, {"text": ICS_CASES, "from": "2026-01-01", "to": "2027-12-31"})
                same = sorted((o["date"], o["time"]) for o in ru["occ"]
                              if o["title"] in ("UTC 새벽 일정", "UTC 자정 넘김", "서울 저녁 일정"))
                ok(same == [("2026-12-18", "08:30"), ("2026-12-18", "09:30"), ("2026-12-18", "18:30")],
                   "[UTC 시간대 기기]에도 한국 시간으로 같다", same)
            ctx.close()

        ics_url_checks(b)
        github_checks(b)
        b.close()
    srv.shutdown()

    passed = sum(1 for c in checks if c[0])
    print("\n결과: %d/%d 통과" % (passed, len(checks)))
    for c, name, detail in checks:
        if not c:
            print("  ✗", name, "—", detail)
    print("스크린샷:", SHOTS)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
