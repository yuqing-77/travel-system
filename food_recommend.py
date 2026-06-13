#!/usr/bin/env python3
"""
food_recommend.py
美食推荐模块 — 纯手写数据结构和算法。

功能：
  1. 美食 Top-N 推荐（MinHeap，支持菜系过滤）
  2. 附近美食查询（基于图最短路径距离）
  3. 美食模糊搜索（KMP / Levenshtein）
  4. 按热度/评价/距离排序（QuickSort）
"""

import sqlite3
import math
from search_recommend import MinHeap, quicksort, kmp_search, levenshtein_distance
from graph_algorithms import dijkstra_shortest_distance


# ==================== 美食 Top-N 推荐 ====================

def food_top_n(db_path, n=10, cuisine=None, node_id=None, graph=None):
    """
    Top-N 美食推荐。
    用手写 MinHeap 选出综合得分最高的前 N 道美食。
    - cuisine: 可选，按菜系过滤
    - node_id: 可选，如果指定则按距离排序（需要 graph）
    - graph: AdjacencyListGraph 实例，用于计算图距离

    返回: [(food_id, name, cuisine, price, composite, hotness, rating, venue_name, distance), ...]
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    query = (
        "SELECT f.id, f.name, f.cuisine, f.price, f.hotness, f.rating, "
        "f.node_id, n.name as venue_name "
        "FROM foods f JOIN nodes n ON f.node_id = n.id "
    )
    params = []
    if cuisine:
        query += "WHERE f.cuisine = ? "
        params.append(cuisine)
    query += "ORDER BY f.hotness DESC"
    cur.execute(query, params)
    all_foods = [dict(r) for r in cur.fetchall()]
    conn.close()

    if not all_foods:
        return []

    # 计算综合得分: 0.5 * hotness + 0.3 * rating + 0.2 * (1 - normalized_distance)
    max_price = max(f["price"] for f in all_foods) or 1

    # 如果指定了 node_id，计算图距离
    if node_id and graph:
        for f in all_foods:
            path, dist = dijkstra_shortest_distance(graph, node_id, f["node_id"])
            f["distance"] = dist if dist < float("inf") else 99999
        max_dist = max((f["distance"] for f in all_foods), default=1) or 1
    else:
        for f in all_foods:
            f["distance"] = 0
        max_dist = 1

    for f in all_foods:
        norm_dist = 1.0 - (f["distance"] / max_dist) if max_dist > 0 else 1.0
        f["composite"] = round(
            0.5 * f["hotness"] + 0.3 * f["rating"] + 0.2 * norm_dist, 4
        )

    # MinHeap 取 Top-N
    heap = MinHeap(n)
    for f in all_foods:
        heap.push(f, f["composite"])

    top = heap.get_top()
    return [item for score, item in top]


# ==================== 附近美食查询 ====================

def food_nearby(db_path, graph, node_id, limit=10):
    """
    查询某节点附近的美食，按图上最短路径距离排序。
    使用 Dijkstra 计算真实图距离，QuickSort 排序。
    返回: [(food_id, name, cuisine, price, hotness, rating, venue_name, distance), ...]
    """
    if node_id not in graph.nodes:
        return []

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT f.id, f.name, f.cuisine, f.price, f.hotness, f.rating, "
        "f.node_id, n.name as venue_name "
        "FROM foods f JOIN nodes n ON f.node_id = n.id",
    )
    all_foods = [dict(r) for r in cur.fetchall()]
    conn.close()

    if not all_foods:
        return []

    # 去重餐厅节点，只计算一次距离
    venue_distances = {}
    for f in all_foods:
        vid = f["node_id"]
        if vid not in venue_distances:
            path, dist = dijkstra_shortest_distance(graph, node_id, vid)
            venue_distances[vid] = dist if dist < float("inf") else 99999

    for f in all_foods:
        f["distance"] = venue_distances.get(f["node_id"], 99999)

    # 手写 QuickSort 按距离升序
    sorted_foods = quicksort(all_foods, key_fn=lambda x: x["distance"])
    return sorted_foods[:limit]


# ==================== 美食模糊搜索 ====================

def food_fuzzy_search(db_path, keyword, method="kmp", max_results=20):
    """
    美食模糊搜索（三级匹配 + 自动降级）。
    搜索范围：美食名称、菜系、餐厅名称。
    - method='kmp': 先 KMP 子串匹配，无结果时自动降级为 Levenshtein 容错
    - method='levenshtein': 编辑距离
    返回: [(food_id, name, cuisine, price, venue_name, match_field), ...]
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT f.id, f.name, f.cuisine, f.price, f.hotness, f.rating, "
        "f.node_id, n.name as venue_name "
        "FROM foods f JOIN nodes n ON f.node_id = n.id",
    )
    all_foods = [dict(r) for r in cur.fetchall()]
    conn.close()

    results = []

    if method == "kmp":
        # 第一级：KMP 精确子串匹配
        for f in all_foods:
            match_field = None
            if kmp_search(f["name"], keyword):
                match_field = "name"
            elif kmp_search(f["cuisine"], keyword):
                match_field = "cuisine"
            elif kmp_search(f["venue_name"], keyword):
                match_field = "venue"
            if match_field:
                f["match_field"] = match_field
                f["match_score"] = 100
                results.append(f)

        # 第二级：无精确匹配时，自动降级为 Levenshtein 容错
        if not results:
            for f in all_foods:
                d_name = levenshtein_distance(keyword, f["name"])
                d_cuisine = levenshtein_distance(keyword, f["cuisine"])
                d_venue = levenshtein_distance(keyword, f["venue_name"])
                min_dist = min(d_name, d_cuisine, d_venue)
                # 容忍编辑距离 ≤ 2
                if min_dist <= 2:
                    if min_dist == d_name:
                        f["match_field"] = "name"
                    elif min_dist == d_cuisine:
                        f["match_field"] = "cuisine"
                    else:
                        f["match_field"] = "venue"
                    f["match_distance"] = min_dist
                    f["match_score"] = 60 - min_dist * 10
                    results.append(f)

        # 排序：精确匹配按名称长度升序，容错匹配按编辑距离升序
        n = len(results)
        for i in range(n):
            for j in range(0, n - i - 1):
                if results[j].get("match_distance", 0) > results[j + 1].get("match_distance", 0):
                    results[j], results[j + 1] = results[j + 1], results[j]

    elif method == "levenshtein":
        for f in all_foods:
            d_name = levenshtein_distance(keyword, f["name"])
            d_cuisine = levenshtein_distance(keyword, f["cuisine"])
            d_venue = levenshtein_distance(keyword, f["venue_name"])
            min_dist = min(d_name, d_cuisine, d_venue)
            threshold = max(len(keyword), max(len(f["name"]), len(f["cuisine"]))) // 2
            if min_dist <= threshold:
                f["match_distance"] = min_dist
                if min_dist == d_name:
                    f["match_field"] = "name"
                elif min_dist == d_cuisine:
                    f["match_field"] = "cuisine"
                else:
                    f["match_field"] = "venue"
                results.append(f)
        # 按编辑距离升序
        n = len(results)
        for i in range(n):
            for j in range(0, n - i - 1):
                if results[j].get("match_distance", 999) > results[j + 1].get("match_distance", 999):
                    results[j], results[j + 1] = results[j + 1], results[j]

    return results[:max_results]


# ==================== 获取菜系列表 ====================

def get_cuisines(db_path):
    """获取所有菜系列表"""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT cuisine FROM foods ORDER BY cuisine")
    cuisines = [r[0] for r in cur.fetchall()]
    conn.close()
    return cuisines


# ==================== 测试入口 ====================

if __name__ == "__main__":
    import sys
    import io
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    from graph_algorithms import AdjacencyListGraph

    DB = "travel_system.db"
    print("=" * 60)
    print("  food_recommend.py 美食推荐模块测试")
    print("=" * 60)

    graph = AdjacencyListGraph(DB)

    # 测试 Top-N
    top = food_top_n(DB, n=5)
    print(f"\nTop-5 美食推荐:")
    for f in top:
        print(f"  {f['name']} | {f['cuisine']} | ¥{f['price']:.0f} | "
              f"热度={f['hotness']:.3f} 评分={f['rating']:.3f} | {f['venue_name']}")

    # 测试按菜系过滤
    top_sichuan = food_top_n(DB, n=5, cuisine="川菜")
    print(f"\nTop-5 川菜:")
    for f in top_sichuan:
        print(f"  {f['name']} | ¥{f['price']:.0f} | {f['venue_name']}")

    # 测试菜系列表
    cuisines = get_cuisines(DB)
    print(f"\n所有菜系: {cuisines}")

    # 测试模糊搜索
    results = food_fuzzy_search(DB, "红烧", method="kmp")
    print(f"\nKMP搜索 '红烧':")
    for f in results[:5]:
        print(f"  {f['name']} | {f['cuisine']} | 匹配字段={f['match_field']}")

    # 测试附近美食
    # 找一个北邮节点
    bupt_node = None
    for nid, info in graph.nodes.items():
        if "北京邮电大学沙河校区" == info["name"]:
            bupt_node = nid
            break

    if bupt_node:
        nearby = food_nearby(DB, graph, bupt_node, limit=5)
        print(f"\n北邮沙河校区附近美食 (图距离):")
        for f in nearby:
            print(f"  {f['name']} | {f['cuisine']} | {f['distance']:.0f}m | {f['venue_name']}")
