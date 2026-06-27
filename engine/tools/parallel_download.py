"""多连接分块下载器：绕过镜像「单连接限速 + 易断」，用并行 Range 请求拉大文件。

要点（修正早期把 gzip 解码后的字节写错偏移导致文件损坏的问题）：
  - 先解析重定向得到直链，所有 Range 请求打直链；
  - 强制 Accept-Encoding: identity，禁止 gzip（否则解码字节数 != Range 长度，错位损坏）；
  - 仅接受 206，并校验每段实际写入字节数；
  - 全部完成后用 HF 公布的 sha256 校验，不符即报错。
"""

from __future__ import annotations

import hashlib
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

CHUNK = 16 * 1024 * 1024
WORKERS = 16
_lock = threading.Lock()
_H = {"User-Agent": "PixPilotAI/dl", "Accept-Encoding": "identity"}


def resolve(url: str) -> tuple[str, int]:
    r = requests.head(url, allow_redirects=True, timeout=30, headers=_H)
    r.raise_for_status()
    return r.url, int(r.headers["content-length"])


def fetch_range(url: str, dest: Path, start: int, end: int) -> None:
    want = end - start + 1
    headers = {**_H, "Range": f"bytes={start}-{end}"}
    last = ""
    for _ in range(10):
        try:
            with requests.get(url, headers=headers, stream=True, timeout=60, allow_redirects=False) as r:
                if r.status_code != 206:  # 必须是分段响应，否则会写整文件 → 损坏
                    last = f"status {r.status_code}"
                    continue
                buf = bytearray()
                for block in r.iter_content(chunk_size=1024 * 256):
                    if block:
                        buf += block
                if len(buf) != want:
                    last = f"len {len(buf)} != {want}"
                    continue
                with open(dest, "r+b") as f:
                    f.seek(start)
                    f.write(buf)
                return
        except Exception as e:  # noqa: BLE001
            last = repr(e)
    raise RuntimeError(f"段 {start}-{end} 失败: {last}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def download(url: str, dest: Path, expect_sha: str | None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    direct, size = resolve(url)
    if dest.exists() and dest.stat().st_size == size and (not expect_sha or sha256(dest) == expect_sha):
        print(f"[dl] 已完整且校验通过: {dest.name}", flush=True)
        return
    with open(dest, "wb") as f:
        f.truncate(size)
    ranges = [(s, min(s + CHUNK, size) - 1) for s in range(0, size, CHUNK)]
    done = [0]
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(fetch_range, direct, dest, s, e) for s, e in ranges]
        for fut in as_completed(futs):
            fut.result()
            with _lock:
                done[0] += 1
                print(f"\r[dl] {dest.name}: {done[0]}/{len(ranges)} 段", end="", flush=True)
    print(flush=True)
    if expect_sha:
        got = sha256(dest)
        if got != expect_sha:
            raise RuntimeError(f"{dest.name} sha256 不符: {got} != {expect_sha}")
        print(f"[dl] 完成并校验通过 {dest.name}", flush=True)


def main() -> int:
    base = os.environ.get(
        "L14_BASE", "https://hf-mirror.com/immich-app/ViT-L-14__openai/resolve/main"
    )
    models = Path(os.path.expanduser("~/Library/Application Support/PhotoMind AI/data/models/clip_l14"))
    jobs = [
        (
            f"{base}/textual/model.onnx",
            models / "clip_text.onnx",
            "9fbe72ea8d36c2effaccedcf7249e3729ad0d9b4af6604b433ecdd0105663c9c",
        ),
        (
            f"{base}/visual/model.onnx",
            models / "clip_visual.onnx",
            "2b02d572f59c509f4b97b9c54a868453cca1a652cd5d60e1d51d0052f055cb8c",
        ),
    ]
    for url, dest, sha in jobs:
        print(f"[dl] -> {dest}", flush=True)
        download(url, dest, sha)
    print("[dl] ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
