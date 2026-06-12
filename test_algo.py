#!/usr/bin/env python3
"""
test_algo.py
测试 graph_algorithms.py 中的三个核心算法。
"""

import sys
import io
import sqlite3
import time

# 修复 Windows 控制台编码问题
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from graph_algorithms import (
    AdjacencyListGraph,
    dijkstra_shortest_distance,
    tsp_multi_point,
    dijkstra_shortest_time,
    format_path,
)

DB_PATH = "travel_system.db"


def find_node_of_type(graph, node_type, keyword="", exclude_ids=None):
    """从图中查找指定类型的节点，可选关键词过滤"""
    exclude_ids = exclude_ids or set()
    candidates = []
    for nid, info in graph.nodes.items():
        if info["type"] == node_type and nid not in exclude_ids:
            if not keyword or keyword in info["name"]:
                candidates.append((nid, info["name"]))
    return candidates


def print_separator(title):
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print(f"{'=' * 70}")


def test_dijkstra_distance(graph):
    """测试 1：Dijkstra 最短距离"""
    print_separator("测试 1：Dijkstra 最短距离寻路")

    # 找一个教学楼 -> 宿舍
    buildings = find_node_of_type(graph, "教学楼", "沙河")
    dorms = find_node_of_type(graph, "宿舍", "沙河")

    for i, (b_id, b_name) in enumerate(buildings[:3]):
        tgt_id, tgt_name = dorms[i % len(dorms)] if dorms else (None, None)
        if tgt_id is None:
            continue
        path, dist = dijkstra_shortest_distance(graph, b_id, tgt_id)
        if path:
            print(f"\n  [{i+1}] {b_name} -> {tgt_name}")
            print(f"      距离: {dist:.2f} 米")
            print(f"      途径节点数: {len(path)}")
            print(f"      前3个节点: {' -> '.join(graph.nodes[p]['name'] for p in path[:3])}")
            print(f"      后3个节点: {' -> '.join(graph.nodes[p]['name'] for p in path[-3:])}")

    # 教学楼 -> 餐厅
    restaurants = find_node_of_type(graph, "餐厅", "沙河")
    if restaurants and buildings:
        b_id, b_name = buildings[0]
        r_id, r_name = restaurants[0]
        path, dist = dijkstra_shortest_distance(graph, b_id, r_id)
        if path:
            print(f"\n  [教学楼->餐厅] {b_name} -> {r_name}")
            print(f"      距离: {dist:.2f} 米")
            print(f"      途径节点数: {len(path)}")


def test_tsp(graph):
    """测试 2：TSP 多点规划"""
    print_separator("测试 2：TSP 多点规划")

    # 场景：从北邮沙河校区出发，访问教学楼、食堂、宿舍、超市
    start_candidates = find_node_of_type(graph, "教学楼", "北京邮电大学沙河")
    if not start_candidates:
        start_candidates = find_node_of_type(graph, "教学楼", "沙河")[:1]

    if not start_candidates:
        print("  无可用起点")
        return

    start_id, start_name = start_candidates[0]

    # 选取必经点：宿舍、餐厅、体育馆、超市
    targets = []
    target_info = []
    already_in = {start_id}

    dorm = find_node_of_type(graph, "宿舍", "沙河")
    if dorm:
        targets.append(dorm[0][0])
        target_info.append(dorm[0][1])
        already_in.add(dorm[0][0])

    restaurant = find_node_of_type(graph, "餐厅", "沙河")
    if restaurant:
        for rid, rname in restaurant:
            if rid not in already_in:
                targets.append(rid)
                target_info.append(rname)
                already_in.add(rid)
                break

    gym = find_node_of_type(graph, "体育馆", "沙河")
    if gym:
        for gid, gname in gym:
            if gid not in already_in:
                targets.append(gid)
                target_info.append(gname)
                already_in.add(gid)
                break

    supermarket = find_node_of_type(graph, "超市")
    if supermarket:
        for sid, sname in supermarket:
            if sid not in already_in:
                targets.append(sid)
                target_info.append(sname)
                already_in.add(sid)
                break

    if len(targets) < 2:
        print("  目标点不足，跳过 TSP 测试")
        return

    print(f"\n  起点: {start_name}")
    print(f"  必经点 ({len(targets)} 个):")
    for tname in target_info:
        print(f"    - {tname}")

    # DP 精确求解
    t0 = time.time()
    route, total_dist, names = tsp_multi_point(graph, start_id, targets, use_dp=True)
    elapsed = time.time() - t0

    if route:
        print(f"\n  [DP 精确解] 耗时: {elapsed:.3f}s")
        print(f"  总距离: {total_dist:.2f} 米")
        print(f"  路线节点数: {len(route)}")
        print(f"  访问顺序（关键节点）:")
        visited_types = set()
        seen = set()
        for nid in route:
            if nid in seen:
                continue
            if nid == start_id or nid in targets:
                seen.add(nid)
                n = graph.nodes[nid]
                print(f"    -> {n['name']} ({n['type']})")
    else:
        print("  [DP] 未能找到可行路线")


def test_shortest_time(graph):
    """测试 3：多策略最短时间 Dijkstra"""
    print_separator("测试 3：多策略最短时间 Dijkstra")

    buildings = find_node_of_type(graph, "教学楼", "沙河")
    dorms = find_node_of_type(graph, "宿舍", "沙河")

    if not buildings or not dorms:
        print("  无可用测试节点")
        return

    start_id, start_name = buildings[0]
    end_id, end_name = dorms[0]

    print(f"\n  路线: {start_name} -> {end_name}")

    strategies = [
        (None, "自动选择最快工具"),
        ("步行", "仅步行"),
        ("自行车", "仅自行车"),
    ]

    for pref, label in strategies:
        path, total_time, vehicle_choices = dijkstra_shortest_time(
            graph, start_id, end_id, preferred_vehicle=pref
        )
        if path:
            # 计算路径总物理距离
            total_dist = sum(vc["distance"] for vc in vehicle_choices)
            print(f"\n  [{label}]")
            print(f"    总时间: {total_time:.2f} 分钟")
            print(f"    总距离: {total_dist:.2f} 米")
            print(f"    途径节点数: {len(path)}")
            # 展示前几段边的工具选择
            print(f"    前3段边工具选择:")
            for vc in vehicle_choices[:3]:
                print(f"      {graph.nodes[vc['from_node']]['name'][:20]} -> "
                      f"{graph.nodes[vc['to_node']]['name'][:20]}: "
                      f"{vc['distance']}m, 拥挤度={vc['crowd']}, "
                      f"选择={vc['chosen_vehicle']}, 耗时={vc['time_minutes']}min")
        else:
            print(f"\n  [{label}] 无可用路径（该交通方式无法连通这两个节点）")

    # 对比：纯步行 vs 自动选择
    print(f"\n  --- 策略对比 ---")
    _, walk_time, _ = dijkstra_shortest_time(graph, start_id, end_id, preferred_vehicle="步行")
    _, auto_time, _ = dijkstra_shortest_time(graph, start_id, end_id, preferred_vehicle=None)
    if walk_time < float("inf") and auto_time < float("inf"):
        print(f"  纯步行时间: {walk_time:.2f} 分钟")
        print(f"  自动选择时间: {auto_time:.2f} 分钟")
        if walk_time > 0:
            print(f"  自动选择节省: {((walk_time - auto_time) / walk_time * 100):.1f}%")


def main():
    print("=" * 70)
    print("  graph_algorithms.py 算法测试")
    print("=" * 70)

    print(f"\n加载数据库: {DB_PATH} ...")
    t0 = time.time()
    graph = AdjacencyListGraph(DB_PATH)
    load_time = time.time() - t0
    print(f"加载完成: {graph.node_count()} 个节点, {graph.edge_count()} 条边 (耗时 {load_time:.2f}s)")

    test_dijkstra_distance(graph)
    test_tsp(graph)
    test_shortest_time(graph)

    print(f"\n{'=' * 70}")
    print("  所有测试完成")
    print(f"{'=' * 70}\n")


if __name__ == "__main__":
    main()
