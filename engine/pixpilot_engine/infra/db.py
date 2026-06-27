"""SQLite 本地持久化层（infra）：照片/相薄/评分/分组。

从原 sidecar/scanner.py 拆出（Database 类 + SCHEMA），属基础设施层，不依赖上层。
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

# 单次扫描/查询的行上限（被 domain.scanning 与 api 复用，在此单一来源）
MAX_SCAN_FILES = 50000

SCHEMA = """
CREATE TABLE IF NOT EXISTS albums (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  path TEXT UNIQUE NOT NULL,
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS photos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  path TEXT UNIQUE NOT NULL,
  filename TEXT NOT NULL,
  ext TEXT NOT NULL,
  size INTEGER NOT NULL,
  width INTEGER,
  height INTEGER,
  shot_at TEXT,
  camera TEXT,
  phash TEXT,
  exif_json TEXT,
  album_id INTEGER,
  category TEXT,
  favorite INTEGER NOT NULL DEFAULT 0,
  like_prob REAL,
  thumb_path TEXT,
  thumb_ok INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'none',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_photos_path ON photos(path);
CREATE INDEX IF NOT EXISTS idx_photos_album ON photos(album_id);

CREATE TABLE IF NOT EXISTS scores (
  photo_id INTEGER PRIMARY KEY,
  sharpness REAL,
  exposure REAL,
  total REAL,
  detail_json TEXT
);

CREATE TABLE IF NOT EXISTS groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  root TEXT NOT NULL,
  kind TEXT NOT NULL,
  rep_photo_id INTEGER NOT NULL,
  size INTEGER NOT NULL,
  shot_at TEXT,
  span_seconds INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_groups_root ON groups(root);

CREATE TABLE IF NOT EXISTS group_members (
  group_id INTEGER NOT NULL,
  photo_id INTEGER NOT NULL,
  rank INTEGER NOT NULL,
  PRIMARY KEY (group_id, photo_id)
);
CREATE INDEX IF NOT EXISTS idx_gm_photo ON group_members(photo_id);
"""


class Database:
    def __init__(self, db_path: Path):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA temp_store=MEMORY")
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._reconcile_orphan_albums()
        self._conn.commit()

    def _reconcile_orphan_albums(self) -> None:
        """自我修复孤儿照片：album_id 为空 / 指向已不存在的相薄时，照片会从相薄列表与徽标里消失，
        但所有按 path LIKE 的统计（总数/状态/分类/网格）仍计入 → 各处照片数量不一致。
        这里按其原 album_id 分组，用组内路径的公共目录重建相薄并回填 album_id，使相薄徽标与实际内容一致。"""
        valid = {r["id"] for r in self._conn.execute("SELECT id FROM albums").fetchall()}
        rows = self._conn.execute("SELECT id, path, album_id FROM photos").fetchall()
        groups: dict = {}
        for r in rows:
            aid = r["album_id"]
            if aid is None or aid not in valid:
                groups.setdefault(aid, []).append((int(r["id"]), r["path"]))
        if not groups:
            return
        repaired = 0
        rebuilt = 0
        for items in groups.values():
            try:
                dirs = [os.path.dirname(p) for p in (p for _, p in items) if p]
                if not dirs:
                    continue
                root = os.path.commonpath(dirs) if len(dirs) > 1 else dirs[0]
                name = os.path.basename(root.rstrip(os.sep)) or root
                existing = self._conn.execute(
                    "SELECT id FROM albums WHERE path = ?", (root,)
                ).fetchone()
                new_id = (
                    int(existing["id"])
                    if existing
                    else int(
                        self._conn.execute(
                            "INSERT INTO albums (name, path, created_at) VALUES (?, ?, ?)",
                            (name, root, time.time()),
                        ).lastrowid
                    )
                )
                self._conn.executemany(
                    "UPDATE photos SET album_id = ? WHERE id = ?",
                    [(new_id, pid) for pid, _ in items],
                )
                repaired += len(items)
                rebuilt += 1
            except Exception as e:  # noqa: BLE001 — 修复失败也不能拖垮启动
                print(f"[db] 跳过一组孤儿照片（无法重建相薄）：{e}", flush=True)
        if repaired:
            print(f"[db] 修复孤儿照片相薄归属：{repaired} 张 → {rebuilt} 个相薄", flush=True)

    def _migrate(self) -> None:
        cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(photos)").fetchall()}
        if "category" not in cols:
            self._conn.execute("ALTER TABLE photos ADD COLUMN category TEXT")
        if "like_prob" not in cols:
            self._conn.execute("ALTER TABLE photos ADD COLUMN like_prob REAL")
        if "locked" not in cols:
            # 用户手动改过状态的照片锁定，自动聚类不再覆盖（保护人工修正 / 自我修复）
            self._conn.execute("ALTER TABLE photos ADD COLUMN locked INTEGER NOT NULL DEFAULT 0")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_category ON photos(category)")
        score_cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(scores)").fetchall()}
        if "detail_json" not in score_cols:
            self._conn.execute("ALTER TABLE scores ADD COLUMN detail_json TEXT")

    @staticmethod
    def _like(root: str) -> str:
        return root.rstrip(os.sep) + os.sep + "%"

    def has_path(self, path: str) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM photos WHERE path = ?", (path,)).fetchone()
        return row is not None

    def get_or_create_album(self, path: str) -> int:
        """每个导入文件夹对应一个相薄（名 = 文件夹名，记录导入时间）。"""
        name = os.path.basename(path.rstrip(os.sep)) or path
        with self._lock:
            row = self._conn.execute("SELECT id FROM albums WHERE path = ?", (path,)).fetchone()
            if row:
                return int(row["id"])
            cur = self._conn.execute(
                "INSERT INTO albums (name, path, created_at) VALUES (?, ?, ?)",
                (name, path, time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def list_albums(self) -> list:
        with self._lock:
            rows = self._conn.execute(
                """SELECT a.id, a.name, a.path, a.created_at,
                          COUNT(p.id) AS photo_count,
                          COALESCE(SUM(CASE WHEN p.status='pick' THEN 1 ELSE 0 END), 0) AS pick_count,
                          COALESCE(SUM(p.favorite), 0) AS fav_count
                   FROM albums a LEFT JOIN photos p ON p.album_id = a.id
                   GROUP BY a.id ORDER BY a.created_at DESC""",
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_album(self, album_id: int) -> dict:
        with self._lock:
            album = self._conn.execute("SELECT * FROM albums WHERE id = ?", (album_id,)).fetchone()
            if not album:
                return {"deleted": False, "photo_count": 0, "thumbs": []}
            # 该相薄的照片，外加「物理位于该文件夹但 album_id 悬空/为空」的孤儿照片一并清除——
            # 否则删除后重新导入时，这些残留行会被扫描的 path 命中而跳过（has_path），导致用旧缓存不更新。
            photos = self._conn.execute(
                """SELECT id, thumb_path FROM photos
                   WHERE album_id = :aid
                      OR (path LIKE :like
                          AND (album_id IS NULL OR album_id NOT IN (SELECT id FROM albums)))""",
                {"aid": album_id, "like": self._like(album["path"])},
            ).fetchall()
            photo_ids = [int(p["id"]) for p in photos]
            group_ids = self._conn.execute(
                "SELECT id FROM groups WHERE root = ?", (album["path"],)
            ).fetchall()
            if group_ids:
                self._conn.executemany(
                    "DELETE FROM group_members WHERE group_id = ?",
                    [(int(g["id"]),) for g in group_ids],
                )
            if photo_ids:
                self._conn.executemany(
                    "DELETE FROM group_members WHERE photo_id = ?",
                    [(pid,) for pid in photo_ids],
                )
                self._conn.executemany(
                    "DELETE FROM scores WHERE photo_id = ?",
                    [(pid,) for pid in photo_ids],
                )
                self._conn.executemany(
                    "DELETE FROM photos WHERE id = ?",
                    [(pid,) for pid in photo_ids],
                )
            self._conn.execute("DELETE FROM groups WHERE root = ?", (album["path"],))
            self._conn.execute("DELETE FROM albums WHERE id = ?", (album_id,))
            self._conn.commit()
        return {
            "deleted": True,
            "photo_count": len(photo_ids),
            "path": album["path"],
            "thumbs": [p["thumb_path"] for p in photos if p["thumb_path"]],
        }

    def prune_album_missing_paths(self, album_id: int, root: str, present_paths: set[str]) -> dict:
        """Remove database rows for photos no longer present in the imported folder.

        Incremental re-import must reflect additions, replacements and deletions from disk.
        Keeping stale rows is what makes album counts, picker counts and the grid drift apart.
        """
        with self._lock:
            rows = self._conn.execute(
                """SELECT id, path, thumb_path FROM photos
                   WHERE album_id = ? OR path LIKE ?""",
                (album_id, self._like(root)),
            ).fetchall()
            stale = [r for r in rows if r["id"] is not None and r["path"] not in present_paths]
            if not stale:
                return {"deleted": 0, "thumbs": []}
            photo_ids = [int(r["id"]) for r in stale]
            group_ids = self._conn.execute(
                "SELECT id FROM groups WHERE root = ?", (root,)
            ).fetchall()
            if group_ids:
                self._conn.executemany(
                    "DELETE FROM group_members WHERE group_id = ?",
                    [(int(g["id"]),) for g in group_ids],
                )
            self._conn.executemany(
                "DELETE FROM group_members WHERE photo_id = ?",
                [(pid,) for pid in photo_ids],
            )
            self._conn.executemany(
                "DELETE FROM scores WHERE photo_id = ?",
                [(pid,) for pid in photo_ids],
            )
            self._conn.executemany(
                "DELETE FROM photos WHERE id = ?",
                [(pid,) for pid in photo_ids],
            )
            self._conn.execute("DELETE FROM groups WHERE root = ?", (root,))
            self._conn.commit()
        return {
            "deleted": len(photo_ids),
            "thumbs": [r["thumb_path"] for r in stale if r["thumb_path"]],
        }

    def delete_photos(self, ids: list) -> dict:
        """删除指定照片的所有数据库记录，返回其原图与缩略图磁盘路径，供上层物理删除。"""
        if not ids:
            return {"deleted": 0, "paths": [], "thumbs": []}
        with self._lock:
            placeholders = ",".join("?" for _ in ids)
            rows = self._conn.execute(
                f"SELECT id, path, thumb_path FROM photos WHERE id IN ({placeholders})",
                list(ids),
            ).fetchall()
            if not rows:
                return {"deleted": 0, "paths": [], "thumbs": []}
            photo_ids = [int(r["id"]) for r in rows]
            self._conn.executemany(
                "DELETE FROM group_members WHERE photo_id = ?", [(pid,) for pid in photo_ids]
            )
            self._conn.executemany(
                "DELETE FROM scores WHERE photo_id = ?", [(pid,) for pid in photo_ids]
            )
            self._conn.executemany(
                "DELETE FROM photos WHERE id = ?", [(pid,) for pid in photo_ids]
            )
            self._conn.commit()
        return {
            "deleted": len(photo_ids),
            "paths": [r["path"] for r in rows if r["path"]],
            "thumbs": [r["thumb_path"] for r in rows if r["thumb_path"]],
        }

    def set_favorite(self, ids: list, fav: bool) -> None:
        with self._lock:
            self._conn.executemany(
                "UPDATE photos SET favorite = ? WHERE id = ?",
                [(1 if fav else 0, i) for i in ids],
            )
            self._conn.commit()

    def insert_photo(self, score: dict | None = None, **f) -> int:
        with self._lock:
            self._upsert_photo_fields(f)
            row = self._conn.execute("SELECT id FROM photos WHERE path = ?", (f["path"],)).fetchone()
            photo_id = int(row["id"])
            self._write_score(photo_id, score)
            self._conn.commit()
        return photo_id

    def _upsert_photo_fields(self, f: dict) -> None:
        # 路径已存在则「更新」而非忽略：重新导入时刷新分析结果（元数据/缩略图/分类），
        # 不再沿用旧缓存。保留用户的人工标记（收藏/选片状态/锁定/偏好度）。
        self._conn.execute(
            """INSERT INTO photos
               (path, filename, ext, size, width, height, shot_at, camera,
                phash, exif_json, album_id, category, thumb_path, thumb_ok, created_at)
               VALUES (:path, :filename, :ext, :size, :width, :height, :shot_at,
                       :camera, :phash, :exif_json, :album_id, :category, :thumb_path,
                       :thumb_ok, :created_at)
               ON CONFLICT(path) DO UPDATE SET
                   filename=excluded.filename, ext=excluded.ext, size=excluded.size,
                   width=excluded.width, height=excluded.height, shot_at=excluded.shot_at,
                   camera=excluded.camera, phash=excluded.phash, exif_json=excluded.exif_json,
                   album_id=excluded.album_id, category=excluded.category,
                   thumb_path=excluded.thumb_path, thumb_ok=excluded.thumb_ok""",
            f,
        )

    def _write_score(self, photo_id: int, score: dict | None) -> None:
        if score is not None:
            self._conn.execute(
                """INSERT OR REPLACE INTO scores
                   (photo_id, sharpness, exposure, total, detail_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    photo_id,
                    score["sharpness"],
                    score["exposure"],
                    score["total"],
                    json.dumps(score, ensure_ascii=False),
                ),
            )
        else:
            self._conn.execute("DELETE FROM scores WHERE photo_id = ?", (photo_id,))

    def upsert_photos(self, items: list[dict]) -> int:
        if not items:
            return 0
        with self._lock:
            for item in items:
                self._upsert_photo_fields(item["photo"])
            paths = [item["photo"]["path"] for item in items]
            placeholders = ",".join("?" for _ in paths)
            rows = self._conn.execute(
                f"SELECT id, path FROM photos WHERE path IN ({placeholders})",
                paths,
            ).fetchall()
            ids_by_path = {r["path"]: int(r["id"]) for r in rows}
            for item in items:
                photo_id = ids_by_path.get(item["photo"]["path"])
                if photo_id is not None:
                    self._write_score(photo_id, item.get("score"))
            self._conn.commit()
        return len(items)

    @staticmethod
    def _attach_score_summary(row: dict) -> dict:
        detail = None
        raw = row.pop("detail_json", None)
        if raw:
            try:
                detail = json.loads(raw)
            except Exception:
                detail = None
        problems = detail.get("problems", []) if isinstance(detail, dict) else []
        composition = detail.get("composition", {}) if isinstance(detail, dict) else {}
        aesthetic = detail.get("aesthetic", {}) if isinstance(detail, dict) else {}
        row["grade"] = detail.get("grade") if isinstance(detail, dict) else None
        row["composition"] = composition.get("score") if isinstance(composition, dict) else None
        row["aesthetic"] = aesthetic.get("score") if isinstance(aesthetic, dict) else None
        row["problem_count"] = len(problems) if isinstance(problems, list) else 0
        row["problem_types"] = (
            [p.get("type") for p in problems if isinstance(p, dict) and p.get("type")][:12]
            if isinstance(problems, list)
            else []
        )
        row["problem_groups"] = (
            [p.get("group") for p in problems if isinstance(p, dict) and p.get("group")][:12]
            if isinstance(problems, list)
            else []
        )
        row["problem_labels"] = (
            [p.get("label") for p in problems if isinstance(p, dict) and p.get("label")][:5]
            if isinstance(problems, list)
            else []
        )
        return row

    def list_photos(self, root: str, after_id: int, limit: int, order: str) -> list:
        cols = """p.*, s.sharpness, s.exposure, s.total, s.detail_json"""
        with self._lock:
            if order == "shot":
                rows = self._conn.execute(
                    f"""SELECT {cols} FROM photos p LEFT JOIN scores s ON s.photo_id = p.id
                        WHERE p.path LIKE ?
                        ORDER BY COALESCE(p.shot_at, '9999'), p.filename LIMIT ?""",
                    (self._like(root), limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"""SELECT {cols} FROM photos p LEFT JOIN scores s ON s.photo_id = p.id
                        WHERE p.path LIKE ? AND p.id > ?
                        ORDER BY p.id LIMIT ?""",
                    (self._like(root), after_id, limit),
                ).fetchall()
        return [self._attach_score_summary(dict(r)) for r in rows]

    def photos_for_category_refresh(
        self, root: str | None = None, limit: int = MAX_SCAN_FILES, overwrite: bool = False
    ) -> list:
        where = []
        params: list = []
        if root is not None:
            where.append("path LIKE ?")
            params.append(self._like(root))
        if not overwrite:
            where.append("(category IS NULL OR category = '')")
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"""SELECT id, path, ext FROM photos
                    {clause}
                    ORDER BY id LIMIT ?""",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def update_category(self, photo_id: int, category: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE photos SET category = ? WHERE id = ?", (category, photo_id))
            self._conn.commit()

    def update_metadata(
        self,
        photo_id: int,
        *,
        camera: str | None = None,
        shot_at: str | None = None,
        exif_json: str | None = None,
        width: int | None = None,
        height: int | None = None,
    ) -> None:
        updates = []
        params: list = []
        if camera:
            updates.append("camera = ?")
            params.append(camera)
        if shot_at:
            updates.append("shot_at = ?")
            params.append(shot_at)
        if exif_json:
            updates.append("exif_json = ?")
            params.append(exif_json)
        if width:
            updates.append("width = ?")
            params.append(width)
        if height:
            updates.append("height = ?")
            params.append(height)
        if not updates:
            return
        params.append(photo_id)
        with self._lock:
            self._conn.execute(f"UPDATE photos SET {', '.join(updates)} WHERE id = ?", params)
            self._conn.commit()

    def get_photo(self, photo_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return dict(row) if row else None

    def get_photo_detail(self, photo_id: int) -> dict | None:
        """单张完整详情：基本信息 + 评分 + 解析后的 EXIF + 所属分组。"""
        with self._lock:
            row = self._conn.execute(
                """SELECT p.*, s.sharpness, s.exposure, s.total, s.detail_json,
                          a.name AS album_name
                   FROM photos p
                   LEFT JOIN scores s ON s.photo_id = p.id
                   LEFT JOIN albums a ON a.id = p.album_id
                   WHERE p.id = ?""",
                (photo_id,),
            ).fetchone()
            if not row:
                return None
            grow = self._conn.execute(
                """SELECT g.id AS group_id, g.size, g.rep_photo_id, gm.rank
                   FROM group_members gm JOIN groups g ON g.id = gm.group_id
                   WHERE gm.photo_id = ?""",
                (photo_id,),
            ).fetchone()
        d = dict(row)
        d["exif"] = json.loads(d["exif_json"]) if d.get("exif_json") else {}
        d["scores"] = json.loads(d["detail_json"]) if d.get("detail_json") else None
        d.pop("exif_json", None)
        d.pop("detail_json", None)
        d.pop("thumb_path", None)
        d["group"] = dict(grow) if grow else None
        return d

    def photos_for_rescore(self, root: str) -> list:
        with self._lock:
            rows = self._conn.execute(
                """SELECT id, path, ext, thumb_path, category, exif_json FROM photos
                   WHERE path LIKE ? AND thumb_ok = 1""",
                (self._like(root),),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_score(self, photo_id: int, score: dict) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO scores
                   (photo_id, sharpness, exposure, total, detail_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    photo_id,
                    score["sharpness"],
                    score["exposure"],
                    score["total"],
                    json.dumps(score, ensure_ascii=False),
                ),
            )
            self._conn.commit()

    def preference_samples(self, root: str | None = None) -> list:
        """训练样本：有评分详情且有用户行为的照片。收藏/精选=正，废弃=负。
        root=None 时取全部相薄（全局「你的审美」模型，跨相薄累积、重新导入不丢）。"""
        where = "p.path LIKE ?" if root else "1=1"
        params = (self._like(root),) if root else ()
        with self._lock:
            rows = self._conn.execute(
                f"""SELECT p.id, p.favorite, p.status, p.category, s.detail_json
                   FROM photos p JOIN scores s ON s.photo_id = p.id
                   WHERE {where} AND s.detail_json IS NOT NULL
                     AND (p.favorite = 1 OR p.status IN ('pick', 'reject'))""",
                params,
            ).fetchall()
        out = []
        for r in rows:
            label = 1 if (r["favorite"] == 1 or r["status"] == "pick") else 0
            detail = json.loads(r["detail_json"])
            detail["category"] = r["category"]
            weight = 1.0
            if r["favorite"] == 1:
                weight += 0.35
            if r["status"] == "pick":
                weight += 0.2
            if r["status"] == "reject":
                weight += 0.25
            out.append({"id": r["id"], "detail": detail, "label": label, "weight": weight})
        return out

    def photos_with_detail(self, root: str | None = None) -> list:
        where = "p.path LIKE ?" if root else "1=1"
        params = (self._like(root),) if root else ()
        with self._lock:
            rows = self._conn.execute(
                f"""SELECT p.id, p.category, s.detail_json FROM photos p JOIN scores s ON s.photo_id = p.id
                   WHERE {where} AND s.detail_json IS NOT NULL""",
                params,
            ).fetchall()
        out = []
        for r in rows:
            detail = json.loads(r["detail_json"])
            detail["category"] = r["category"]
            out.append({"id": r["id"], "detail": detail})
        return out

    def update_like_probs(self, pairs: list) -> None:
        """pairs: [(like_prob, photo_id), ...] 批量写回喜欢概率。"""
        with self._lock:
            self._conn.executemany("UPDATE photos SET like_prob = ? WHERE id = ?", pairs)
            self._conn.commit()

    def update_score_totals(self, items: list) -> None:
        """items: [(total, detail_json, photo_id), ...] 批量改写综合分与评分详情（自定义权重重算用）。"""
        with self._lock:
            self._conn.executemany("UPDATE scores SET total = ?, detail_json = ? WHERE photo_id = ?", items)
            self._conn.commit()

    def count_photos(self, root: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM photos WHERE path LIKE ?", (self._like(root),)
            ).fetchone()
        return int(row["n"])

    def status_counts(self, root: str) -> dict:
        with self._lock:
            rows = self._conn.execute(
                "SELECT status, COUNT(*) AS n FROM photos WHERE path LIKE ? GROUP BY status",
                (self._like(root),),
            ).fetchall()
        return {r["status"]: r["n"] for r in rows}

    def photos_for_clustering(self, root: str) -> list:
        """有感知哈希的照片（带评分），按拍摄时间升序，供聚类与代表选择。"""
        with self._lock:
            rows = self._conn.execute(
                """SELECT p.id, p.shot_at, p.phash, p.filename, p.thumb_ok,
                          s.total, s.sharpness
                   FROM photos p LEFT JOIN scores s ON s.photo_id = p.id
                   WHERE p.path LIKE ? AND p.phash IS NOT NULL
                   ORDER BY COALESCE(p.shot_at, '9999'), p.id""",
                (self._like(root),),
            ).fetchall()
        return [dict(r) for r in rows]

    def photos_for_timeline(self, root: str) -> list:
        """按拍摄时间升序的照片（带综合分），供时间线分段。"""
        with self._lock:
            rows = self._conn.execute(
                """SELECT p.id, p.filename, p.shot_at, p.thumb_ok, s.total
                   FROM photos p LEFT JOIN scores s ON s.photo_id = p.id
                   WHERE p.path LIKE ?
                   ORDER BY COALESCE(p.shot_at, '9999'), p.id""",
                (self._like(root),),
            ).fetchall()
        return [dict(r) for r in rows]

    def photos_with_scores(self, root: str) -> list:
        with self._lock:
            rows = self._conn.execute(
                """SELECT p.id, s.sharpness, s.exposure, s.total
                   FROM photos p LEFT JOIN scores s ON s.photo_id = p.id
                   WHERE p.path LIKE ?""",
                (self._like(root),),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_statuses(self, pairs: list, manual: bool = False) -> None:
        """pairs: list[(status, photo_id)]，批量写回三档分类。
        manual=True（用户手动改）→ 同时锁定该照片（none 解锁），自动聚类不再覆盖；
        manual=False（自动聚类）→ 只更新未锁定的照片，保护用户的人工修正。"""
        with self._lock:
            if manual:
                self._conn.executemany(
                    "UPDATE photos SET status = ?, locked = ? WHERE id = ?",
                    [(st, 0 if st == "none" else 1, pid) for st, pid in pairs],
                )
            else:
                self._conn.executemany("UPDATE photos SET status = ? WHERE id = ? AND locked = 0", pairs)
            self._conn.commit()

    def replace_groups(self, root: str, groups: list) -> None:
        with self._lock:
            old = self._conn.execute("SELECT id FROM groups WHERE root = ?", (root,)).fetchall()
            if old:
                self._conn.executemany(
                    "DELETE FROM group_members WHERE group_id = ?",
                    [(r["id"],) for r in old],
                )
            self._conn.execute("DELETE FROM groups WHERE root = ?", (root,))
            for g in groups:
                cur = self._conn.execute(
                    """INSERT INTO groups
                       (root, kind, rep_photo_id, size, shot_at, span_seconds, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        root,
                        g["kind"],
                        g["rep_photo_id"],
                        g["size"],
                        g["shot_at"],
                        g["span_seconds"],
                        time.time(),
                    ),
                )
                gid = cur.lastrowid
                self._conn.executemany(
                    "INSERT INTO group_members (group_id, photo_id, rank) VALUES (?, ?, ?)",
                    [(gid, pid, rank) for pid, rank in g["members"]],
                )
            self._conn.commit()

    def list_groups(self, root: str) -> list:
        with self._lock:
            grows = self._conn.execute(
                """SELECT * FROM groups WHERE root = ?
                   ORDER BY size DESC, COALESCE(shot_at, '9999')""",
                (root,),
            ).fetchall()
            result = []
            for g in grows:
                mrows = self._conn.execute(
                    """SELECT p.id, p.filename, p.thumb_ok, p.status, gm.rank, s.total
                       FROM group_members gm
                       JOIN photos p ON p.id = gm.photo_id
                       LEFT JOIN scores s ON s.photo_id = p.id
                       WHERE gm.group_id = ? ORDER BY gm.rank""",
                    (g["id"],),
                ).fetchall()
                result.append(
                    {
                        "id": g["id"],
                        "kind": g["kind"],
                        "rep_photo_id": g["rep_photo_id"],
                        "size": g["size"],
                        "shot_at": g["shot_at"],
                        "span_seconds": g["span_seconds"],
                        "members": [dict(m) for m in mrows],
                    }
                )
        return result
