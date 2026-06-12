#!/usr/bin/env python3
"""
test_search.py
测试 search_recommend.py 的 Top-N 推荐、附近查询和模糊搜索。
"""

import sys
import io
import time

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from graph_algorithms import AdjacencyListGraph
from search_recommend import (
    MinHeap,
    quicksort,
    kmp_search,
    levenshtein_distance,
    top_n_recommend,
    nearby_search,
    fuzzy_search,
    haversine_distance,
)

DB_PATH = "travel_system.db"


def print_sep(title):
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print(f"{'=' * 70}")


def test_minheap():
    """测试手写 MinHeap 基本功能和容量限制"""
    print_sep("0. MinHeap 数据结构验证")

    heap = MinHeap(5)
    test_data = [(3, "C"), (1, "A"), (5, "E"), (2, "B"), (4, "D"),
                 (7, "G"), (6, "F"), (0, "Zero")]
    for score, item in test_data:
        heap.push(item, score)
        # MinHeap(5) 只保留最大的 5 个

    top = heap.get_top()
    print(f"  输入: {[(s,i) for s,i in test_data]}")
    print(f"  Top-5 (应包含 A,B,C,D,E 或最高分的 5 个):")
    for score, item in top:
        print(f"    {item}: {score}")


def test_quicksort():
    """测试手写 QuickSort"""
    print_sep("0b. QuickSort 验证")

    data = [(1, 4200), (2, 120), (3, 9300), (4, 2500), (5, 500)]
    sorted_data = quicksort(data, key_fn=lambda x: x[1])
    print(f"  原始: {[d[1] for d in data]}")
    print(f"  排序后: {[d[1] for d in sorted_data]}")


def test_kmp():
    """测试手写 KMP"""
    print_sep("0c. KMP 字符串匹配验证")

    cases = [
        ("北京邮电大学沙河校区", "沙河"),
        ("北京航空航天大学沙河校区东区食堂", "食堂"),
        ("hello world", "world"),
        ("aaaaab", "aaab"),
    ]
    for text, pattern in cases:
        matches = kmp_search(text, pattern)
        print(f"  '{pattern}' in '{text}': {matches} (位置)")


def test_levenshtein():
    """测试手写 Levenshtein 距离"""
    print_sep("0d. Levenshtein 编辑距离验证")

    cases = [
        ("kitten", "sitting"),
        ("沙河", "沙河校区"),
        ("北邮", "北京邮电大学"),
        ("hello", "hello"),
        ("abc", "xyz"),
    ]
    for s1, s2 in cases:
        dist = levenshtein_distance(s1, s2)
        print(f"  d('{s1}', '{s2}') = {dist}")


def test_top_n(graph):
    """测试 1：Top-N 推荐"""
    print_sep("测试 1：Top-10 综合推荐（手写 MinHeap）")

    t0 = time.time()
    top10 = top_n_recommend(graph, n=10)
    elapsed = time.time() - t0

    print(f"  算法耗时: {elapsed:.4f}s")
    print(f"  {'排名':<5} {'节点名称':<40} {'类型':<8} {'综合分':<8} {'热度':<8} {'评分':<8}")
    print(f"  {'-'*5} {'-'*40} {'-'*8} {'-'*8} {'-'*8} {'-'*8}")
    for rank, (nid, name, ntype, comp, hot, rat) in enumerate(top10, 1):
        print(f"  {rank:<5} {name[:38]:<40} {ntype:<8} {comp:<8.4f} {hot:<8.4f} {rat:<8.4f}")

    # 按类型过滤：Top-5 餐厅
    print(f"\n  --- Top-5 餐厅（类型过滤）---")
    top5_restaurant = top_n_recommend(graph, n=5, type_filter="餐厅")
    for rank, (nid, name, ntype, comp, hot, rat) in enumerate(top5_restaurant, 1):
        print(f"  {rank}. {name[:50]} 综合={comp:.4f} 热度={hot:.4f} 评分={rat:.4f}")

    # Top-5 教学楼
    print(f"\n  --- Top-5 教学楼（类型过滤）---")
    top5_building = top_n_recommend(graph, n=5, type_filter="教学楼")
    for rank, (nid, name, ntype, comp, hot, rat) in enumerate(top5_building, 1):
        print(f"  {rank}. {name[:50]} 综合={comp:.4f} 热度={hot:.4f} 评分={rat:.4f}")


def test_nearby(graph):
    """测试 2：附近场所查询（手写 QuickSort）"""
    print_sep("测试 2：附近场所查询（手写 QuickSort 按距离排序）")

    # 找北邮沙河校区的一个宿舍节点
    dorm_nodes = []
    for nid, info in graph.nodes.items():
        if info["type"] == "宿舍" and "北邮" in info["name"]:
            dorm_nodes.append((nid, info["name"], info["lng"], info["lat"]))
    if not dorm_nodes:
        dorm_nodes = []
        for nid, info in graph.nodes.items():
            if info["type"] == "宿舍" and "沙河" in info["name"]:
                dorm_nodes.append((nid, info["name"], info["lng"], info["lat"]))

    # 教学楼节点
    building_nodes = []
    for nid, info in graph.nodes.items():
        if info["type"] == "教学楼" and "沙河" in info["name"]:
            building_nodes.append((nid, info["name"], info["lng"], info["lat"]))

    if dorm_nodes:
        dorm_id, dorm_name, dorm_lng, dorm_lat = dorm_nodes[0]
        print(f"\n  起点: {dorm_name}")

        # 测试 1: 从宿舍找最近 5 个餐厅
        t0 = time.time()
        nearby_restaurants = nearby_search(graph, dorm_id, "餐厅", limit=5)
        elapsed = time.time() - t0

        print(f"\n  [宿舍附近最近 5 个餐厅] (QuickSort 耗时: {elapsed:.4f}s)")
        for i, (nid, name, dist) in enumerate(nearby_restaurants, 1):
            print(f"    {i}. {name[:45]:<45} {dist:>8.1f}m")

        # 测试 2: 从宿舍找最近 5 个教学楼
        nearby_buildings = nearby_search(graph, dorm_id, "教学楼", limit=5)
        print(f"\n  [宿舍附近最近 5 个教学楼]")
        for i, (nid, name, dist) in enumerate(nearby_buildings, 1):
            print(f"    {i}. {name[:45]:<45} {dist:>8.1f}m")

        # 测试 3: 从宿舍找最近洗手间
        nearby_toilets = nearby_search(graph, dorm_id, "洗手间", limit=5)
        if nearby_toilets:
            print(f"\n  [宿舍附近最近洗手间]")
            for i, (nid, name, dist) in enumerate(nearby_toilets, 1):
                print(f"    {i}. {name[:45]:<45} {dist:>8.1f}m")
        else:
            print(f"\n  [宿舍附近洗手间] 无结果")

    # 测试 4: 从教学楼找最近超市
    if building_nodes:
        b_id, b_name, b_lng, b_lat = building_nodes[0]
        print(f"\n  起点: {b_name}")
        nearby_markets = nearby_search(graph, b_id, "超市", limit=5)
        print(f"\n  [教学楼附近最近 5 个超市]")
        for i, (nid, name, dist) in enumerate(nearby_markets, 1):
            print(f"    {i}. {name[:45]:<45} {dist:>8.1f}m")


def test_fuzzy(graph):
    """测试 3：模糊查询（KMP + Levenshtein）"""
    print_sep("测试 3：模糊查询")

    # KMP 子串匹配
    keywords = ["沙河", "北邮", "食堂", "咖啡", "超市"]
    for kw in keywords:
        t0 = time.time()
        results = fuzzy_search(graph, kw, method="kmp", max_results=5)
        elapsed = time.time() - t0
        print(f"\n  [KMP] 关键词 '{kw}' 匹配 {len(results)} 个 (耗时 {elapsed:.4f}s):")
        for i, (nid, name, ntype, match_count) in enumerate(results, 1):
            print(f"    {i}. [{ntype}] {name[:45]}")

    # Levenshtein 模糊匹配
    fuzzy_queries = ["北邮食堂", "沙河超市", "学生公寓"]
    for kw in fuzzy_queries:
        t0 = time.time()
        results = fuzzy_search(graph, kw, method="levenshtein", max_results=5)
        elapsed = time.time() - t0
        print(f"\n  [Levenshtein] 模糊查询 '{kw}' 匹配 {len(results)} 个 (耗时 {elapsed:.4f}s):")
        for i, (nid, name, ntype, dist) in enumerate(results, 1):
            print(f"    {i}. [{ntype}] {name[:45]} (编辑距离={dist})")


def test_algorithm_performance(graph):
    """算法性能对比展示"""
    print_sep("算法性能小结")

    print(f"\n  数据库规模: {graph.node_count()} 节点, {graph.edge_count()} 边")
    print(f"  所有算法均纯手写，零内置 sort/sorted/heapq 依赖。")

    # MinHeap 验证
    print(f"\n  手写数据结构清单:")
    print(f"    MinHeap(K)       — 固定容量最小堆，用于 Top-N 选择")
    print(f"    QuickSort        — 三数取中快速排序，O(n log n)")
    print(f"    KMP              — 子串匹配，O(n + m)")
    print(f"    Levenshtein DP   — 编辑距离，O(m * n) 滚动数组优化")


def main():
    print("=" * 70)
    print("  search_recommend.py 查找与推荐模块测试")
    print("=" * 70)

    # 先验证基础数据结构
    test_minheap()
    test_quicksort()
    test_kmp()
    test_levenshtein()

    # 加载数据库
    print_sep("加载数据库")
    t0 = time.time()
    graph = AdjacencyListGraph(DB_PATH)
    print(f"  加载完成: {graph.node_count()} 节点, {graph.edge_count()} 边 (耗时 {time.time() - t0:.2f}s)")

    # 核心功能测试
    test_top_n(graph)
    test_nearby(graph)
    test_fuzzy(graph)
    test_algorithm_performance(graph)

    print(f"\n{'=' * 70}")
    print("  所有测试完成")
    print(f"{'=' * 70}\n")


if __name__ == "__main__":
    main()
