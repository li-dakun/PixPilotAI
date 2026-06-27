"""LAION 美学回归头（真实可跑的小模型，跑在 CLIP image embedding 之上）。

这是「审美」槽位接入的真实深度模型：CLIP 视觉编码器已在本地运行，本模块在其
L2 归一化的 image embedding 上再跑一个很小的线性/MLP 回归头，输出 AVA 风格的美学评分，
比 CLIP 零样本「好/坏锚点相似度差」更贴近人类审美打分，且 CPU 上零额外依赖即可推理。

权重「放入即启用」（与 ViT-L/14 同思路，避免捆绑无法验证的直链）：
  - 把权重放到 <models>/aesthetic/aesthetic_mlp.npz（本模块约定的 numpy 格式），或
  - 放官方 .pth（torch 存在时自动解析 state_dict 里的 Linear 层）。
维度自动识别：B/32 → 512 维线性头；L/14 → 768 维多层 MLP。与当前 CLIP 维度不匹配时，
适配器自动回退到 CLIP 零样本审美（仍是真实推理），绝不伪造结果。

npz 约定：w0,b0,w1,b1,... 为各 Linear 层（行=out, 列=in，与 torch nn.Linear.weight 同布局），
可选 scale/offset 把原始输出线性映射到 0~100（默认 scale=10, offset=0，对应 AVA 1~10 → 10~100）。
官方 improved-aesthetic-predictor 各 Linear 间无激活函数，本实现按此顺序串联即可。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np


class AestheticMLP:
    """一串 Linear 层（无激活，与官方实现一致），在 CLIP embedding 上回归美学分。"""

    def __init__(self, layers: list[tuple[np.ndarray, np.ndarray]], scale: float = 10.0, offset: float = 0.0):
        # layers: [(W[out,in], b[out]), ...]
        self.layers = [(np.asarray(w, dtype=np.float32), np.asarray(b, dtype=np.float32)) for w, b in layers]
        self.in_dim = int(self.layers[0][0].shape[1]) if self.layers else 0
        self.scale = float(scale)
        self.offset = float(offset)

    def raw(self, emb: np.ndarray) -> float:
        x = np.asarray(emb, dtype=np.float32).reshape(-1)
        for w, b in self.layers:
            x = w @ x + b
        return float(x.reshape(-1)[0])

    def score(self, emb: np.ndarray) -> float:
        """映射到 0~100 的美学分。"""
        v = self.raw(emb) * self.scale + self.offset
        return float(np.clip(v, 0.0, 100.0))


def _layers_from_state_dict(state: dict) -> list[tuple[np.ndarray, np.ndarray]]:
    """从 torch state_dict（或同构 dict）里按出现顺序抽取 Linear 层的 weight/bias。"""
    weights: dict[str, np.ndarray] = {}
    for k, v in state.items():
        arr = v.detach().cpu().numpy() if hasattr(v, "detach") else np.asarray(v)
        weights[k] = arr.astype(np.float32)
    # 配对 *.weight 与 *.bias，按权重键的自然顺序（Sequential 命名带递增索引）
    w_keys = sorted((k for k in weights if k.endswith(".weight")), key=_layer_sort_key)
    layers = []
    for wk in w_keys:
        w = weights[wk]
        if w.ndim != 2:  # 跳过非 Linear（如 LayerNorm）
            continue
        bk = wk[: -len(".weight")] + ".bias"
        b = weights.get(bk)
        if b is None:
            b = np.zeros(w.shape[0], dtype=np.float32)
        layers.append((w, b))
    return layers


def _layer_sort_key(key: str):
    """把 'layers.3.weight' 里的数字抽出来排序，保证层顺序正确。"""
    import re

    nums = [int(n) for n in re.findall(r"\d+", key)]
    return (nums, key)


def load_aesthetic_mlp(path: Path) -> AestheticMLP | None:
    """加载美学回归头；失败返回 None（调用方回退 CLIP 零样本审美）。"""
    path = Path(path)
    if not path.exists():
        return None
    try:
        if path.suffix == ".npz":
            data = np.load(path, allow_pickle=False)
            keys = data.files
            idx = 0
            layers = []
            while f"w{idx}" in keys:
                w = data[f"w{idx}"]
                b = data[f"b{idx}"] if f"b{idx}" in keys else np.zeros(w.shape[0], dtype=np.float32)
                layers.append((w, b))
                idx += 1
            if not layers:
                return None
            scale = float(data["scale"]) if "scale" in keys else 10.0
            offset = float(data["offset"]) if "offset" in keys else 0.0
            return AestheticMLP(layers, scale=scale, offset=offset)
        if path.suffix in (".pt", ".pth"):
            import torch  # 仅在确有 .pth 时才需要 torch

            state = torch.load(str(path), map_location="cpu")
            if hasattr(state, "state_dict"):
                state = state.state_dict()
            if not isinstance(state, dict):
                return None
            layers = _layers_from_state_dict(state)
            return AestheticMLP(layers) if layers else None
    except Exception as e:  # noqa: BLE001
        print(f"[aesthetic] 美学回归头加载失败，回退 CLIP 零样本: {e}", flush=True)
        return None
    return None
