"""相似 / 连拍聚类：感知哈希汉明距离 + 拍摄时间窗口 + 并查集。

策略（骨架阶段，纯 CPU 无额外依赖）：
1. 照片按拍摄时间升序排列；
2. 滑动时间窗口内两两比较 dHash 汉明距离，≤ 阈值则并入同组；
3. 组内选「综合质量分最高」的一张为代表（同分看清晰度），成员按综合分降序排名。
   接入构图美学、人脸质量后，total 会纳入更多维度（见 quality.py）。
"""

from __future__ import annotations

import time


def parse_epoch(s: str | None) -> float | None:
    if not s:
        return None
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return time.mktime(time.strptime(s, fmt))
        except ValueError:
            continue
    return None


def hamming_hex(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def cluster_photos(rows: list, window_seconds: int, threshold: int, max_neighbors: int = 96):
    """rows: list[dict]，含 id / shot_at / phash，已按 shot_at 升序。

    返回 (groups, grouped_count)。groups 中 members 为 [(photo_id, rank), ...]。
    """
    n = len(rows)
    if n == 0:
        return [], 0

    epochs = [parse_epoch(r["shot_at"]) or 0.0 for r in rows]
    hashes = [r["phash"] for r in rows]
    uf = UnionFind(n)

    for i in range(n):
        ti = epochs[i]
        hi = hashes[i]
        compared = 0
        for j in range(i + 1, n):
            if epochs[j] - ti > window_seconds:
                break  # 已超时间窗，后续只会更远
            if compared >= max_neighbors:
                break
            compared += 1
            if hamming_hex(hi, hashes[j]) <= threshold:
                uf.union(i, j)

    components: dict = {}
    for i in range(n):
        components.setdefault(uf.find(i), []).append(i)

    groups = []
    grouped = 0
    for members in components.values():
        if len(members) < 2:
            continue
        grouped += len(members)

        best = max(
            members,
            key=lambda m: (
                rows[m].get("total") or 0.0,
                rows[m].get("sharpness") or 0.0,
                -rows[m]["id"],
            ),
        )
        ordered = sorted(
            members,
            key=lambda m: (
                0 if m == best else 1,
                -(rows[m].get("total") or 0.0),
                rows[m]["id"],
            ),
        )
        member_ids = [(rows[m]["id"], rank) for rank, m in enumerate(ordered)]
        es = [epochs[m] for m in members if epochs[m]]
        span = int(max(es) - min(es)) if es else 0

        groups.append(
            {
                "kind": "similar",
                "rep_photo_id": rows[best]["id"],
                "size": len(members),
                "shot_at": rows[best]["shot_at"],
                "span_seconds": span,
                "members": member_ids,
            }
        )

    groups.sort(key=lambda g: g["shot_at"] or "")
    return groups, grouped
