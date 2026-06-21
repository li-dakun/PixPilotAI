"""相似聚类与分组路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..context import AppContext
from ..domain.clustering import cluster_photos
from ..domain.quality import classify
from .deps import context_dep
from .schemas import ClusterRequest

router = APIRouter()


@router.post("/cluster")
def run_cluster(req: ClusterRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    scanner = ctx.scanner
    rows = scanner.db.photos_for_clustering(req.root)
    groups, grouped = cluster_photos(rows, req.window_seconds, req.threshold)
    scanner.db.replace_groups(req.root, groups)

    rep_ids = {g["rep_photo_id"] for g in groups}
    grouped_ids = {pid for g in groups for pid, _ in g["members"]}
    statuses = []
    fav_ids = []
    for r in scanner.db.photos_with_scores(req.root):
        if r["total"] is None:
            continue  # 无评分（损坏/解码失败）保持 none
        st = classify(r, r["id"] in grouped_ids, r["id"] in rep_ids)
        statuses.append((st, r["id"]))
        if float(r["total"] or 0) >= 90.0:
            fav_ids.append(r["id"])
    scanner.db.update_statuses(statuses)
    if fav_ids:
        scanner.db.set_favorite(fav_ids, True)

    counts = scanner.db.status_counts(req.root)
    total = scanner.db.count_photos(req.root)
    print(
        f"[cluster] root={req.root} 组={len(groups)} 入组={grouped} "
        f"精选={counts.get('pick', 0)} 待定={counts.get('maybe', 0)} 废片={counts.get('reject', 0)}",
        flush=True,
    )
    return {
        "groups": len(groups),
        "grouped_photos": grouped,
        "ungrouped": total - grouped,
        "total": total,
        "pick": counts.get("pick", 0),
        "maybe": counts.get("maybe", 0),
        "reject": counts.get("reject", 0),
    }


@router.get("/groups")
def groups(root: str, ctx: AppContext = Depends(context_dep)) -> dict:
    return {"groups": ctx.scanner.db.list_groups(root), "total": ctx.scanner.db.count_photos(root)}
