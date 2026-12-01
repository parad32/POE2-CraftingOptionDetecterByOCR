"""GitHub Releases 기반 업데이트.

1. https://api.github.com/repos/<repo>/releases/latest 조회 (인증 없음, 개인정보 전송 없음)
2. 태그(vX.Y.Z)를 현재 버전과 비교
3. 설치파일(POE2CraftMacro-Setup-X.Y.Z.exe)과 해시 파일(…exe.sha256)을 내려받아 SHA256 확인
4. 설치파일을 화면 없이 실행 → 설치가 끝나면 설치파일이 프로그램을 다시 실행
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from poe2macro import GITHUB_REPO, __version__

log = logging.getLogger(__name__)

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
USER_AGENT = f"POE2CraftMacro-Updater/{__version__}"
SETUP_RE = re.compile(r"^POE2CraftMacro-Setup-[\w.\-]+\.exe$")
TIMEOUT_S = 10
CHUNK = 64 * 1024
NOTES_MARKER = "<!-- changelog -->"  # 릴리즈 본문에서 이 줄 아래만 앱 알림에 표시 (release.ps1 이 넣음)
INSTALLER_ARGS =["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str  # "1.2.0"
    tag: str  # "v1.2.0"
    notes: str  # 릴리즈 본문 (Markdown)
    page_url: str
    setup_name: str
    setup_url: str
    setup_size: int
    sha256_url: str | None


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' / '1.2' → (1, 2, 3) / (1, 2, 0). 숫자가 아닌 꼬리(-beta 등)는 무시."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    if not m:
        raise ValueError(f"버전 형식이 아님: {text!r}")
    parts = [int(p) for p in m.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(latest: str, current: str = __version__) -> bool:
    try:
        return parse_version(latest) > parse_version(current)
    except ValueError:
        return False


def parse_release(data: dict) -> Release | None:
    """GitHub API 응답 → Release. 설치파일이 없거나 초안/사전 릴리즈면 None."""
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name") or ""
    try:
        version = ".".join(str(p) for p in parse_version(tag))
    except ValueError:
        return None
    assets = {a.get("name", ""): a for a in data.get("assets", [])}
    setup = next((a for name, a in assets.items() if SETUP_RE.match(name)), None)
    if setup is None:
        return None
    sha = assets.get(setup["name"] + ".sha256")
    body = data.get("body") or ""
    if NOTES_MARKER in body:  # 릴리즈 페이지용 다운로드 안내는 빼고 변경 내역만
        body = body.split(NOTES_MARKER, 1)[1].strip()
    return Release(
        version=version,
        tag=tag,
        notes=body,
        page_url=data.get("html_url") or RELEASES_URL,
        setup_name=setup["name"],
        setup_url=setup["browser_download_url"],
        setup_size=int(setup.get("size") or 0),
        sha256_url=sha["browser_download_url"] if sha else None,
    )


def _open(url: str, accept: str = "application/octet-stream"):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    return urllib.request.urlopen(req, timeout=TIMEOUT_S)  # noqa: S310 - https 고정 주소


def fetch_latest() -> Release | None:
    try:
        with _open(API_URL, "application/vnd.github+json") as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # 아직 릴리즈가 하나도 없음
            return None
        raise UpdateError(f"업데이트 정보를 가져오지 못했습니다 (HTTP {exc.code})") from exc
    except Exception as exc:  # 네트워크·API 오류는 호출한 쪽에서 메시지로만 처리
        raise UpdateError(f"업데이트 정보를 가져오지 못했습니다: {exc}") from exc
    return parse_release(data)


def parse_sha256_file(text: str) -> str:
    """'<hex>  파일명' 또는 '<hex>' 형식에서 해시만 추출."""
    m = re.search(r"\b([0-9a-fA-F]{64})\b", text)
    if not m:
        raise UpdateError("해시 파일 형식이 올바르지 않습니다")
    return m.group(1).lower()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def download(release: Release, progress: Callable[[int, int], None] | None = None,
             cancel: threading.Event | None = None) -> Path:
    """설치파일을 임시 폴더에 받고 SHA256을 확인한 뒤 경로를 반환."""
    if not release.sha256_url:
        raise UpdateError("이 릴리즈에는 해시 파일(.sha256)이 없어 안전하게 설치할 수 없습니다")
    with _open(release.sha256_url) as resp:
        expected = parse_sha256_file(resp.read().decode("utf-8", "replace"))

    dest_dir = Path(tempfile.gettempdir()) / "POE2CraftMacro-update"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / release.setup_name
    part = dest.with_suffix(".part")
    h = hashlib.sha256()
    done = 0
    try:
        with _open(release.setup_url) as resp, open(part, "wb") as f:
            total = int(resp.headers.get("Content-Length") or release.setup_size or 0)
            while True:
                if cancel is not None and cancel.is_set():
                    raise UpdateError("다운로드를 취소했습니다")
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    except Exception as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"다운로드 실패: {exc}") from exc

    if h.hexdigest() != expected:
        part.unlink(missing_ok=True)
        raise UpdateError("받은 파일의 해시가 맞지 않습니다 (손상 또는 변조). 설치하지 않았습니다")
    part.replace(dest)
    return dest


def launch_installer(path: Path) -> None:
    """설치파일을 화면 없이 실행. 이 프로그램은 바로 종료해야 파일을 교체할 수 있다."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(path), *INSTALLER_ARGS], close_fds=True, creationflags=flags,
                     cwd=str(path.parent), env=os.environ.copy())
