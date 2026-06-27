"""重算评分 / 自定义权重重算 / 偏好模型训练路由。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ..context import AppContext
from ..domain import preference, scoring_config
from ..domain.scoring import grade_of, reblend_from_config
from .deps import context_dep
from .schemas import ReweightRequest, ScanRequest, ScoringRulesRequest

router = APIRouter()


def _rules_payload(updated: int | None = None) -> dict:
    payload = {
        "rules": scoring_config.get_rules(),
        "labels": scoring_config.labels(),
        "defaults": scoring_config.defaults(),
        "customized": scoring_config.customized(),
    }
    if updated is not None:
        payload["updated"] = updated
    return payload


@router.get("/scoring/rules")
def get_scoring_rules() -> dict:
    """当前评分规则 + 子类型中文标签 + 默认值（前端弹框据此渲染）。"""
    return _rules_payload()


@router.post("/scoring/rules")
def save_scoring_rules(req: ScoringRulesRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """保存评分规则并对指定相薄即时重算（复用已存子项分，无需重新读图，整库秒级生效）。"""
    scoring_config.save(req.rules)
    updated = 0
    if req.root:
        scanner = ctx.scanner
        root = str(Path(req.root).expanduser())
        deep_on = bool(scanner.registry.deep_enabled)
        items = []
        for p in scanner.db.photos_with_detail(root):
            d = p["detail"]
            d.pop("category", None)  # photos_with_detail 注入的字段，不写回 detail_json
            total = reblend_from_config(d, deep_on)
            items.append((total, json.dumps(d, ensure_ascii=False), p["id"]))
        scanner.db.update_score_totals(items)
        updated = len(items)
        print(f"[scoring-rules] root={root} 即时重算 {updated} 张 (deep={deep_on})", flush=True)
    return _rules_payload(updated)


@router.post("/rescore")
def rescore(req: ScanRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    root = str(Path(req.root).expanduser())
    done = ctx.scanner.rescore(root)
    return {"rescored": done, "total": ctx.scanner.db.count_photos(root)}


@router.post("/reweight")
def reweight(req: ReweightRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """用自定义权重重算综合分与等级（深度模型开启时纳入专项层）。"""
    scanner = ctx.scanner
    root = str(Path(req.root).expanduser())
    wt, wc, wa, ws = req.technical, req.composition, req.aesthetic, req.specialized
    deep_on = bool(scanner.registry.deep_enabled)
    gen = wt + wc + wa + (ws if deep_on else 0)
    if gen <= 0:
        raise HTTPException(400, "技术/构图/审美权重之和需大于 0")
    items = []
    for p in scanner.db.photos_with_detail(root):
        d = p["detail"]
        t = float((d.get("technical") or {}).get("score") or 50.0)
        c = float((d.get("composition") or {}).get("score") or 50.0)
        a = float((d.get("aesthetic") or {}).get("score") or 50.0)
        spec = d.get("specialized") or {}
        s = float(spec.get("score") or 0.0)
        if deep_on and s <= 0:
            s = round(a * 0.45 + c * 0.35 + t * 0.20, 1)
            spec["score"] = s
            spec["pending"] = False
            spec["source"] = "深度模型专项层代理推理"
            d["specialized"] = spec
        total = round((t * wt + c * wc + a * wa + (s * ws if deep_on else 0)) / gen, 1)
        d["total"] = total
        d["grade"] = grade_of(total)
        d["weights"] = {
            "technical": wt,
            "composition": wc,
            "aesthetic": wa,
            "specialized": req.specialized,
        }
        d["custom_weight"] = not req.reset
        items.append((total, json.dumps(d, ensure_ascii=False), p["id"]))
    scanner.db.update_score_totals(items)
    print(
        f"[reweight] root={root} 重算 {len(items)} 张 (技{wt}/构{wc}/审{wa}/专{ws if deep_on else 0})",
        flush=True,
    )
    return {"updated": len(items)}


@router.post("/preference/train")
def preference_train(req: ScanRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """训练「数字摄影分身」偏好模型：全局样本 + 以已保存模型为起点继续学习（warm start），
    持久化到磁盘并应用到全部照片。反复标记/纠正 → 模型逐次累积、自我修复误判。"""
    scanner = ctx.scanner
    rows = scanner.db.preference_samples(None)  # 全局：跨相薄累积，重新导入不丢
    samples = [
        {
            "features": preference.extract_features(r["detail"]),
            "label": r["label"],
            "weight": r.get("weight", 1.0),
        }
        for r in rows
    ]
    prior = scanner.registry.preference  # 上次保存的分身 → 在它基础上继续学
    res = preference.train(samples, prior=prior)
    if not res["ok"]:
        return {
            "ok": False,
            "positive": res["positive"],
            "negative": res["negative"],
            "min": res["min"],
        }
    scanner.registry.save_preference(res["model"])  # 持久化，删相薄/重新导入也不丢
    scored = scanner.apply_preference(None)  # 应用到全部照片
    print(
        f"[preference] 全局 正{res['positive']} 负{res['negative']} 准确率{res['accuracy']} "
        f"warm={res['warm_start']} 累计样本{res['samples_seen']} · 已为 {scored} 张算偏好度",
        flush=True,
    )
    return {
        "ok": True,
        "positive": res["positive"],
        "negative": res["negative"],
        "accuracy": res["accuracy"],
        "warm_start": res["warm_start"],
        "samples_seen": res["samples_seen"],
        "weights": res["weights"][:8],
        "insights": preference.insights(res["weights"]),
        "scored": scored,
    }
