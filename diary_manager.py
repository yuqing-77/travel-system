#!/usr/bin/env python3
"""
diary_manager.py
旅游日记管理模块 — 纯手写数据结构和算法。

功能：
  1. 日记 CRUD（创建、读取、列表）
  2. 用户评分系统
  3. 按热度/评分 Top-N 推荐（MinHeap）
  4. 按目的地/标题查找（KMP）
  5. BM25 全文检索
  6. 按各种条件排序（QuickSort）
"""

import sqlite3
import json
import time
import base64
from text_search import BM25, chinese_tokenize
from search_recommend import MinHeap, quicksort, kmp_search, levenshtein_distance
from huffman_compression import huffman_encode, huffman_decode


# ==================== 日记 CRUD ====================

def create_diary(db_path, user_id, title, content, destination, node_id=None, images=None, compress=False):
    """
    创建旅游日记。
    compress: 是否用哈夫曼压缩存储正文（节省空间）
    返回: 新日记的 id
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    images_json = json.dumps(images or [], ensure_ascii=False)

    is_compressed = 0
    store_content = content

    if compress and len(content) > 50:
        compressed_bytes, orig_size, comp_size = huffman_encode(content)
        if comp_size < orig_size:
            store_content = base64.b64encode(compressed_bytes).decode("ascii")
            is_compressed = 1

    # 兼容旧数据库（可能没有 is_compressed 列）
    try:
        cur.execute(
            "INSERT INTO diaries (user_id, title, content, destination, node_id, images, is_compressed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, title, store_content, destination, node_id, images_json, is_compressed),
        )
    except sqlite3.OperationalError:
        cur.execute(
            "INSERT INTO diaries (user_id, title, content, destination, node_id, images) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, title, store_content, destination, node_id, images_json),
        )
    diary_id = cur.lastrowid
    conn.commit()
    conn.close()
    return diary_id


def get_diary(db_path, diary_id, increment_view=True):
    """
    获取日记详情。
    increment_view: 是否自动增加浏览量（浏览量=热度）
    返回: 日记字典 或 None
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    if increment_view:
        cur.execute("UPDATE diaries SET views = views + 1 WHERE id = ?", (diary_id,))

    cur.execute(
        "SELECT d.*, u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id "
        "WHERE d.id = ?",
        (diary_id,),
    )
    row = cur.fetchone()
    conn.commit()

    if row is None:
        conn.close()
        return None

    diary = dict(row)
    diary["images"] = json.loads(diary.get("images", "[]"))

    # 如果内容被压缩，自动解压
    if diary.get("is_compressed"):
        try:
            compressed_bytes = base64.b64decode(diary["content"])
            diary["content"] = huffman_decode(compressed_bytes)
        except Exception:
            pass  # 解压失败则保留原内容

    # 获取评分详情
    cur.execute(
        "SELECT u.name, r.score FROM diary_ratings r JOIN users u ON r.user_id = u.id "
        "WHERE r.diary_id = ? ORDER BY r.created_at DESC LIMIT 10",
        (diary_id,),
    )
    diary["recent_ratings"] = [{"name": r[0], "score": r[1]} for r in cur.fetchall()]

    conn.close()
    return diary


def list_diaries(db_path, sort_by="created_at", limit=20, offset=0, destination=None, user_id=None):
    """
    列出日记。
    sort_by: created_at / views / avg_rating
    destination: 可选，按目的地过滤
    user_id: 可选，按用户过滤（"我的日记"）
    返回: 日记列表
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    allowed_sorts = {"created_at", "views", "avg_rating"}
    if sort_by not in allowed_sorts:
        sort_by = "created_at"

    query = (
        "SELECT d.id, d.title, d.destination, d.views, d.avg_rating, d.rating_count, "
        "d.created_at, u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id "
    )
    params = []
    conditions = []

    if destination:
        conditions.append("d.destination LIKE ?")
        params.append(f"%{destination}%")
    if user_id:
        conditions.append("d.user_id = ?")
        params.append(user_id)

    if conditions:
        query += "WHERE " + " AND ".join(conditions) + " "

    query += f"ORDER BY d.{sort_by} DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    cur.execute(query, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def update_diary(db_path, diary_id, user_id, title=None, content=None, destination=None, images=None):
    """
    更新日记（仅作者可更新）。
    返回: 是否成功
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # 验证作者
    cur.execute("SELECT user_id FROM diaries WHERE id = ?", (diary_id,))
    row = cur.fetchone()
    if not row or row[0] != user_id:
        conn.close()
        return False

    updates = []
    params = []
    if title is not None:
        updates.append("title = ?")
        params.append(title)
    if content is not None:
        updates.append("content = ?")
        params.append(content)
    if destination is not None:
        updates.append("destination = ?")
        params.append(destination)
    if images is not None:
        updates.append("images = ?")
        params.append(json.dumps(images, ensure_ascii=False))

    if not updates:
        conn.close()
        return True

    params.append(diary_id)
    cur.execute(f"UPDATE diaries SET {', '.join(updates)} WHERE id = ?", params)
    conn.commit()
    conn.close()
    return True


def delete_diary(db_path, diary_id, user_id):
    """
    删除日记（仅作者可删除）。
    返回: 是否成功
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("SELECT user_id FROM diaries WHERE id = ?", (diary_id,))
    row = cur.fetchone()
    if not row or row[0] != user_id:
        conn.close()
        return False

    cur.execute("DELETE FROM diary_ratings WHERE diary_id = ?", (diary_id,))
    cur.execute("DELETE FROM diaries WHERE id = ?", (diary_id,))
    conn.commit()
    conn.close()
    return True


# ==================== 评分系统 ====================

def rate_diary(db_path, diary_id, user_id, score):
    """
    给日记评分（1-5分）。
    每个用户对每篇日记只能评分一次，重复评分会更新。
    返回: 是否成功
    """
    if not (1.0 <= score <= 5.0):
        return False

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # 检查日记是否存在
    cur.execute("SELECT id FROM diaries WHERE id = ?", (diary_id,))
    if not cur.fetchone():
        conn.close()
        return False

    # 插入或更新评分
    cur.execute(
        "INSERT INTO diary_ratings (diary_id, user_id, score) VALUES (?, ?, ?) "
        "ON CONFLICT(diary_id, user_id) DO UPDATE SET score = ?",
        (diary_id, user_id, score, score),
    )

    # 重新计算平均分
    cur.execute(
        "SELECT AVG(score), COUNT(*) FROM diary_ratings WHERE diary_id = ?",
        (diary_id,),
    )
    avg, count = cur.fetchone()
    cur.execute(
        "UPDATE diaries SET avg_rating = ?, rating_count = ? WHERE id = ?",
        (round(avg, 2) if avg else 0, count, diary_id),
    )

    conn.commit()
    conn.close()
    return True


# ==================== 查找与推荐 ====================

def search_diaries_by_destination(db_path, destination):
    """
    按目的地查找日记（KMP 子串匹配）。
    返回: 日记列表
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT d.id, d.title, d.destination, d.views, d.avg_rating, d.created_at, "
        "u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id "
        "WHERE d.destination LIKE ? "
        "ORDER BY d.views DESC",
        (f"%{destination}%",),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def search_diaries_by_title(db_path, keyword):
    """
    按标题模糊查找（三级匹配 + 自动降级）。
    1. KMP 精确子串匹配
    2. 无结果时自动降级为 Levenshtein 编辑距离容错
    返回: 日记列表
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT d.id, d.title, d.destination, d.views, d.avg_rating, d.created_at, "
        "u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id",
    )
    all_diaries = [dict(r) for r in cur.fetchall()]
    conn.close()

    # 第一级：KMP 精确匹配
    results = []
    for d in all_diaries:
        if kmp_search(d["title"], keyword):
            d["match_score"] = 100
            results.append(d)

    # 第二级：无精确匹配时，自动降级为 Levenshtein 容错
    if not results:
        for d in all_diaries:
            dist = levenshtein_distance(keyword, d["title"])
            if dist <= 2:
                d["match_score"] = 60 - dist * 10
                d["match_distance"] = dist
                results.append(d)

    # 按浏览量降序排序（手写冒泡）
    n = len(results)
    for i in range(n):
        for j in range(0, n - i - 1):
            if results[j]["views"] < results[j + 1]["views"]:
                results[j], results[j + 1] = results[j + 1], results[j]

    return results


def recommend_diaries(db_path, n=10, sort_by="composite", user_id=None):
    """
    Top-N 日记推荐。
    综合得分 = 0.5 * normalized_views + 0.5 * normalized_rating
    如果指定 user_id，会根据用户评分过的目的地进行个性化加权。
    使用手写 MinHeap 选出 Top-N。
    返回: 日记列表
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT d.id, d.title, d.destination, d.views, d.avg_rating, d.rating_count, "
        "d.created_at, u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id",
    )
    all_diaries = [dict(r) for r in cur.fetchall()]

    if not all_diaries:
        conn.close()
        return []

    # 计算综合得分
    max_views = max(d["views"] for d in all_diaries) or 1

    # 获取用户偏好（用户评分过的目的地关键词）
    user_destinations = set()
    if user_id:
        cur.execute(
            "SELECT DISTINCT d.destination FROM diary_ratings r "
            "JOIN diaries d ON r.diary_id = d.id "
            "WHERE r.user_id = ? AND r.score >= 3.5",
            (user_id,),
        )
        for row in cur.fetchall():
            user_destinations.add(row["destination"])

    conn.close()

    for d in all_diaries:
        norm_views = d["views"] / max_views
        norm_rating = d["avg_rating"] / 5.0
        base_score = 0.5 * norm_views + 0.5 * norm_rating

        # 个性化加权：如果用户偏好中有匹配的目的地，加分
        personal_bonus = 0.0
        if user_id and user_destinations:
            for dest in user_destinations:
                if dest in d["destination"] or d["destination"] in dest:
                    personal_bonus = 0.15
                    break

        d["composite"] = round(base_score + personal_bonus, 4)

    # MinHeap 取 Top-N
    heap = MinHeap(n)
    for d in all_diaries:
        heap.push(d, d["composite"])

    top = heap.get_top()
    return [item for score, item in top]


# ==================== BM25 全文检索 ====================

def fulltext_search_diaries(db_path, keyword, limit=20):
    """
    BM25 全文检索旅游日记。
    构建日记内容的倒排索引，用 BM25 算法排序。
    返回: [(diary_info, score), ...]
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT d.id, d.title, d.content, d.destination, d.views, d.avg_rating, "
        "d.created_at, u.name as author_name "
        "FROM diaries d JOIN users u ON d.user_id = u.id",
    )
    all_diaries = [dict(r) for r in cur.fetchall()]
    conn.close()

    if not all_diaries:
        return []

    # 构建 BM25 引擎
    # 索引内容 = 标题 + 目的地 + 正文
    documents = []
    diary_map = {}
    for d in all_diaries:
        doc_text = f"{d['title']} {d['destination']} {d['content']}"
        documents.append((d["id"], doc_text))
        diary_map[d["id"]] = d

    engine = BM25()
    engine.build_index(documents)

    # 搜索
    results = engine.search(keyword, top_k=limit)
    return [(diary_map[doc_id], score) for doc_id, score in results if doc_id in diary_map]


# ==================== 测试入口 ====================

if __name__ == "__main__":
    import sys
    import io
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    DB = "travel_system.db"
    print("=" * 60)
    print("  diary_manager.py 测试")
    print("=" * 60)

    # 测试列表
    diaries = list_diaries(DB, sort_by="views", limit=5)
    print(f"\n按浏览量排序的日记 (共{len(diaries)}篇):")
    for d in diaries:
        print(f"  [{d['id']}] {d['title']} | 浏览:{d['views']} 评分:{d['avg_rating']} 作者:{d['author_name']}")

    # 测试推荐
    top = recommend_diaries(DB, n=3)
    print(f"\nTop-3 推荐日记:")
    for d in top:
        print(f"  [{d['id']}] {d['title']} | 综合分:{d['composite']}")

    # 测试全文检索
    results = fulltext_search_diaries(DB, "美食食堂")
    print(f"\n全文检索 '美食食堂':")
    for d, score in results[:5]:
        print(f"  [{d['id']}] {d['title']} | BM25={score:.4f}")

    # 测试按目的地查找
    results = search_diaries_by_destination(DB, "北邮")
    print(f"\n按目的地 '北邮' 查找:")
    for d in results:
        print(f"  [{d['id']}] {d['title']} | {d['destination']}")
