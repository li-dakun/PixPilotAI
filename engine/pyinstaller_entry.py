"""PyInstaller 冻结入口：等价于 `python -m pixpilot_engine`。

打包成独立可执行文件 `pixpilot-engine`，用户机器无需安装 Python。
参数与 __main__ 完全一致（--port / --data-dir / --bundled-models）。
"""

from __future__ import annotations

import multiprocessing

from pixpilot_engine.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # 冻结后子进程安全（uvicorn / onnxruntime 线程池）
    main()
