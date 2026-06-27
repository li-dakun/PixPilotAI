"""运行期配置：应用标识、端口、本地数据目录布局。

本地存储优先：所有数据（SQLite、缩略图、预览、修图结果、模型）都落在 data_dir 下。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

APP_NAME = "PixPilotAI"
ENGINE_TITLE = "PixPilotAI Engine"
# 注意：DB 文件名保持 photomind.db 以兼容已存在的本地库（改名不丢数据）。
DB_FILENAME = "photomind.db"


@dataclass
class Settings:
    """引擎运行设置。data_dir 由 Electron 主进程通过 --data-dir 传入。"""

    data_dir: Path
    port: int = 8765
    # 打包内置模型根目录（只读）：开发期为 apps/desktop/resources/models，打包后为 resourcesPath/models。
    # 用户数据目录缺模型时回退到这里，使随安装包分发的模型开箱即用。
    bundled_models: Path | None = None

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"
