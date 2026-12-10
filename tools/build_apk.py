#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""안드로이드 APK 빌드 (v1.0.0)

    python3 tools/build_apk.py --client-id 0000-xxxx.apps.googleusercontent.com --out /workspace/work/_dist

하는 일
  1. 저장소의 app/ 을 임시 폴더로 복사한다 (저장소는 건드리지 않는다)
  2. app.js 의 BUILT_CLIENT_ID · sync.js 의 BAKED 에 데스크톱 OAuth 클라이언트 ID 를 박는다
     — 보안 비밀(GOCSPX-…)은 절대 넣지 않는다 (PKCE 만 쓴다)
  3. gradle assembleDebug 로 APK 를 만들고 JangJinguk-Diary-v<버전>.apk 로 이름을 바꿔 둔다

환경: JAVA_HOME(JDK 17) · ANDROID_HOME(SDK) · gradle 8.5
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_WORK = pathlib.Path("/workspace/work/_apk_build")
GRADLE = "/workspace/.android-tools/gradle-8.5/bin/gradle"
JAVA_HOME = "/workspace/.android-tools/jdk-17.0.21.1+2"
SDK = "/workspace/.android-tools/sdk"


def version_of():
    text = (ROOT / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    m = re.search(r'versionName\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "1.0.0"


def prepare(work, client_id):
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for name in ("app", "build.gradle.kts", "settings.gradle.kts", "gradle.properties"):
        src = ROOT / name
        dst = work / name
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("build", ".gradle"))
        else:
            shutil.copy2(src, dst)
    (work / "local.properties").write_text("sdk.dir=%s\n" % SDK, encoding="utf-8")
    # app.js · sync.js 패치
    appjs = work / "app" / "src" / "main" / "assets" / "www" / "app.js"
    text = appjs.read_text(encoding="utf-8")
    appjs.write_text(re.sub(r"(?m)^(\s*)const BUILT_CLIENT_ID = '[^']*';",
                            "\\1const BUILT_CLIENT_ID = '%s';" % (client_id or ""), text, count=1), encoding="utf-8")
    sync = work / "app" / "src" / "main" / "assets" / "www" / "sync.js"
    stext = sync.read_text(encoding="utf-8")
    stext = re.sub(r"let BAKED = \{ clientId: '[^']*', clientSecret: '[^']*' \};",
                   "let BAKED = { clientId: '%s', clientSecret: '' };" % (client_id or ""), stext, count=1)
    sync.write_text(stext, encoding="utf-8")
    return work


def build(work, out, client_id):
    env = dict(os.environ)
    env["JAVA_HOME"] = JAVA_HOME
    env["ANDROID_HOME"] = SDK
    env["PATH"] = JAVA_HOME + "/bin:" + env.get("PATH", "")
    r = subprocess.run([GRADLE, "--no-daemon", "assembleDebug"], cwd=str(work), env=env,
                       capture_output=True, text=True)
    tail = (r.stdout or "")[-1200:] + (r.stderr or "")[-800:]
    if r.returncode != 0:
        print(tail)
        sys.exit("APK 빌드 실패")
    apk = next((work / "app" / "build" / "outputs" / "apk" / "debug").glob("*.apk"))
    out.mkdir(parents=True, exist_ok=True)
    ver = version_of()
    target = out / ("JangJinguk-Diary-v%s.apk" % ver)
    shutil.copy2(apk, target)
    print("APK : %s (%.1f MB)" % (target, target.stat().st_size / 1048576))
    # 클라이언트 ID 가 실제로 박혔는지 다시 읽어 확인한다
    check = (work / "app" / "src" / "main" / "assets" / "www" / "app.js").read_text(encoding="utf-8")
    m = re.search(r"const BUILT_CLIENT_ID = '([^']*)';", check)
    print("빌드에 박은 클라이언트 ID:", "있음" if (m and m.group(1)) else "없음")
    if "GOCSPX-" in json.dumps({"x": check}) or "GOCSPX-" in (work / "app" / "src" / "main" / "assets" / "www" / "sync.js").read_text(encoding="utf-8"):
        sys.exit("보안 비밀이 들어갔습니다 — 중단")
    return target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-id", default="")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--work", default=str(DEFAULT_WORK))
    a = ap.parse_args()
    work = prepare(pathlib.Path(a.work), a.client_id)
    build(work, pathlib.Path(a.out), a.client_id)


if __name__ == "__main__":
    main()
