import hashlib

import pytest

from poe2macro import updater
from poe2macro.updater import (
    Release, UpdateError, is_newer, parse_release, parse_sha256_file, parse_version, sha256_of,
)


def api_json(tag="v1.2.0", assets=None, **extra):
    if assets is None:
        assets = [
            {"name": f"POE2CraftMacro-Setup-{tag[1:]}.exe", "size": 100,
             "browser_download_url": "https://example.invalid/setup.exe"},
            {"name": f"POE2CraftMacro-Setup-{tag[1:]}.exe.sha256", "size": 90,
             "browser_download_url": "https://example.invalid/setup.exe.sha256"},
        ]
    data = {"tag_name": tag, "body": "## 변경\n- 테스트", "html_url": "https://example.invalid/r", "assets": assets}
    data.update(extra)
    return data


@pytest.mark.parametrize("text,expected", [
    ("v1.2.3", (1, 2, 3)), ("1.2", (1, 2, 0)), ("v2", (2, 0, 0)), ("v1.10.0-beta", (1, 10, 0)),
])
def test_parse_version(text, expected):
    assert parse_version(text) == expected


def test_parse_version_invalid():
    with pytest.raises(ValueError):
        parse_version("latest")


def test_is_newer():
    assert is_newer("v1.1.1", "1.1.0")
    assert is_newer("1.10.0", "1.9.9")  # 문자열 비교가 아닌 숫자 비교
    assert not is_newer("v1.1.0", "1.1.0")
    assert not is_newer("v1.0.9", "1.1.0")
    assert not is_newer("garbage", "1.0.0")


def test_parse_release_ok():
    r = parse_release(api_json())
    assert r == Release("1.2.0", "v1.2.0", "## 변경\n- 테스트", "https://example.invalid/r",
                        "POE2CraftMacro-Setup-1.2.0.exe", "https://example.invalid/setup.exe", 100,
                        "https://example.invalid/setup.exe.sha256")


def test_parse_release_strips_download_header():
    data = api_json()
    data["body"] = "### 다운로드\nSetup.exe 하나만 받으세요\n\n---\n<!-- changelog -->\n**새 기능**\n- A"
    assert parse_release(data).notes == "**새 기능**\n- A"


def test_parse_release_skips_draft_prerelease_and_missing_setup():
    assert parse_release(api_json(draft=True)) is None
    assert parse_release(api_json(prerelease=True)) is None
    assert parse_release(api_json(assets=[{"name": "readme.txt", "browser_download_url": "x"}])) is None
    assert parse_release(api_json(tag="nightly")) is None


def test_parse_release_without_sha():
    data = api_json()
    data["assets"] = data["assets"][:1]
    assert parse_release(data).sha256_url is None


def test_parse_sha256_file():
    digest = "a" * 64
    assert parse_sha256_file(f"{digest}  POE2CraftMacro-Setup-1.2.0.exe\n") == digest
    assert parse_sha256_file(digest.upper()) == digest
    with pytest.raises(UpdateError):
        parse_sha256_file("not a hash")


def test_sha256_of(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"hello" * 1000)
    assert sha256_of(p) == hashlib.sha256(b"hello" * 1000).hexdigest()


class FakeResp:
    def __init__(self, data: bytes):
        self.data, self.pos = data, 0
        self.headers = {"Content-Length": str(len(data))}

    def read(self, n=-1):
        if n < 0:
            n = len(self.data)
        chunk = self.data[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch_download(monkeypatch, tmp_path, payload: bytes, digest: str):
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))

    def fake_open(url, accept="application/octet-stream"):
        return FakeResp(digest.encode() if url.endswith(".sha256") else payload)

    monkeypatch.setattr(updater, "_open", fake_open)


def test_download_verifies_hash(monkeypatch, tmp_path):
    payload = b"installer-bytes" * 5000
    _patch_download(monkeypatch, tmp_path, payload, hashlib.sha256(payload).hexdigest() + "  x.exe")
    seen = []
    path = updater.download(parse_release(api_json()), progress=lambda d, t: seen.append((d, t)))
    assert path.read_bytes() == payload
    assert seen[-1] == (len(payload), len(payload))


def test_download_rejects_bad_hash(monkeypatch, tmp_path):
    _patch_download(monkeypatch, tmp_path, b"tampered", "0" * 64)
    with pytest.raises(UpdateError, match="해시"):
        updater.download(parse_release(api_json()))
    assert not list((tmp_path / "POE2CraftMacro-update").glob("*.exe"))


def test_download_requires_sha_asset():
    data = api_json()
    data["assets"] = data["assets"][:1]
    with pytest.raises(UpdateError, match="해시 파일"):
        updater.download(parse_release(data))
