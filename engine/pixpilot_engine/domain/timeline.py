"""时间线分段：按拍摄时间相邻间隔把照片切成若干时段（纯 EXIF 算法）。

相邻两张拍摄时间间隔超过 gap 阈值即开新段。婚礼/活动场景可借此把
接亲、仪式、合影、宴席等环节自动分开，便于按环节浏览与逐段选片。
每段推选综合分最高的一张作代表。
"""

from __future__ import annotations

from .clustering import parse_epoch


def segment_photos(rows: list, gap_seconds: int) -> list:
    """rows: list[dict]，含 id/filename/shot_at/thumb_ok/total，已按 shot_at 升序。"""
    segments: list = []
    last_t = None
    for r in rows:
        t = parse_epoch(r["shot_at"])
        if not segments or (t is not None and last_t is not None and t - last_t > gap_seconds):
            segments.append(
                {
                    "start": r["shot_at"],
                    "end": r["shot_at"],
                    "members": [],
                    "rep_photo_id": r["id"],
                    "_rep_total": r.get("total") or 0.0,
                }
            )
        seg = segments[-1]
        seg["members"].append(
            {
                "id": r["id"],
                "filename": r["filename"],
                "thumb_ok": r["thumb_ok"],
                "total": r["total"],
            }
        )
        seg["end"] = r["shot_at"]
        rt = r.get("total") or 0.0
        if rt > seg["_rep_total"]:
            seg["_rep_total"] = rt
            seg["rep_photo_id"] = r["id"]
        if t is not None:
            last_t = t

    for i, seg in enumerate(segments):
        seg["index"] = i + 1
        seg["count"] = len(seg["members"])
        seg.pop("_rep_total", None)
    return segments
