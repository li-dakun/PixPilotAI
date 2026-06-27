"""引擎入口：python -m pixpilot_engine --port <p> --data-dir <dir>

由 Electron 主进程 spawn。仅监听 127.0.0.1。
"""

from __future__ import annotations

import argparse
import os
import threading
import time
from pathlib import Path

from .app import create_app
from .config import APP_NAME, Settings
from .context import build_context
from .domain.scanning import HAS_HEIF, HAS_RAWPY


def _exit_orphan() -> None:
    print("[engine] 父进程已退出，引擎自动结束以释放内存", flush=True)
    os._exit(0)


def _parent_alive(parent_pid: int) -> bool:
    """探测父进程是否存活——绝不向其发送可能终止它的信号。

    Windows 上 `os.kill(pid, 0)` 实为 TerminateProcess(pid, 0)，会**杀死父进程**；
    因此 Windows 走 OpenProcess + WaitForSingleObject 只读探测；POSIX 用 getppid + kill(0)。"""
    if os.name == "nt":
        import ctypes

        SYNCHRONIZE = 0x00100000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(parent_pid))
        if not handle:
            return False  # 无法打开 → 父进程已不在
        try:
            # WAIT_OBJECT_0 (0) = 已收到信号（进程已退出）；WAIT_TIMEOUT (0x102) = 仍在运行
            return kernel32.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel32.CloseHandle(handle)
    if os.getppid() != parent_pid:  # 已被 init/launchd 收养 → 父进程没了
        return False
    try:
        os.kill(parent_pid, 0)  # POSIX：信号 0 仅探测存活，不真正发信号
        return True
    except OSError:
        return False


def _watch_parent(parent_pid: int) -> None:
    """父进程（Electron 主进程）一旦消失就自杀，避免成为吃内存的孤儿进程。

    这是孤儿回收的最后一道防线：Electron 被强杀（dev 热重启、崩溃）时来不及发清理
    信号，子进程会被 launchd 收养（getppid()==1）。完全不依赖收到任何信号。

    macOS 下可用 kqueue NOTE_EXIT 时用于更快感知退出，但绝不无限阻塞：
    每 2 秒仍强制校验一次 PPID / parent PID。这样即使 kqueue 注册或系统事件在
    某些开发重启路径下没有唤醒，也不会留下高内存孤儿进程。
    """
    kq = None
    try:
        import select

        kq = select.kqueue()
        ev = select.kevent(
            parent_pid,
            filter=select.KQ_FILTER_PROC,
            flags=select.KQ_EV_ADD | select.KQ_EV_ENABLE,
            fflags=select.KQ_NOTE_EXIT,
        )
        # 注册即生效；若父进程此刻已不在，control 会抛 ProcessLookupError。
        kq.control([ev], 0, 0)
    except ProcessLookupError:
        _exit_orphan()
        return
    except (AttributeError, OSError):
        kq = None  # kqueue 不可用 → 轮询兜底

    while True:
        if not _parent_alive(parent_pid):
            _exit_orphan()
        if kq is not None:
            try:
                if kq.control(None, 1, 2):
                    _exit_orphan()
            except OSError:
                # kqueue 自身异常时继续走轮询，不让看门狗线程提前死亡。
                kq = None
            continue
        time.sleep(2)


def main() -> None:
    ap = argparse.ArgumentParser(prog="pixpilot_engine")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--bundled-models", default=None, help="打包内置模型根目录（只读，缺模型时回退）")
    ap.add_argument("--parent-pid", type=int, default=None, help="父进程 PID，消失则自动退出")
    args = ap.parse_args()

    if args.parent_pid:
        threading.Thread(target=_watch_parent, args=(args.parent_pid,), daemon=True).start()

    settings = Settings(
        data_dir=Path(args.data_dir),
        port=args.port,
        bundled_models=Path(args.bundled_models) if args.bundled_models else None,
    )
    build_context(settings)
    app = create_app()

    import uvicorn

    print(
        f"[engine] {APP_NAME} listening on 127.0.0.1:{args.port} " f"rawpy={HAS_RAWPY} heif={HAS_HEIF}",
        flush=True,
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
