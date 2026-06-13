#!/usr/bin/env python3
"""
graph_algorithms.py
纯手写图数据结构和路径规划算法。
- 邻接表图
- Dijkstra 最短距离
- TSP 多点规划（DP 状态压缩 / 贪心近似）
- 多策略最短时间 Dijkstra（考虑交通工具和拥挤度）
"""

import sqlite3
import heapq
import math
from collections import defaultdict

# 理想速度（米/分钟）
SPEEDS = {
    "步行": 80,       # 5 km/h
    "自行车": 200,     # 12 km/h
    "电瓶车": 400,     # 24 km/h
    "公交": 300,       # 18 km/h（含停站）
    "地铁": 600,       # 36 km/h
    "出租车": 500,     # 30 km/h（含等红灯）
}

# 换乘等待时间（分钟）：使用该交通工具时额外增加的等待成本
TRANSFER_WAIT = {
    "步行": 0,
    "自行车": 0,
    "电瓶车": 0,
    "公交": 5,        # 平均等公交 5 分钟
    "地铁": 3,        # 平均等地铁 3 分钟
    "出租车": 2,      # 平均等出租 2 分钟
}


class AdjacencyListGraph:
    """从 SQLite 数据库构建的邻接表图"""

    def __init__(self, db_path="travel_system.db"):
        self.adj = defaultdict(list)        # node_id -> [(neighbor_id, edge_id, distance, crowd, vehicles_str), ...]
        self.nodes = {}                      # node_id -> {name, type, lng, lat}
        self._load(db_path)

    def _load(self, db_path):
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT id, name, type, lng, lat FROM nodes")
        for nid, name, ntype, lng, lat in cur.fetchall():
            self.nodes[nid] = {"name": name, "type": ntype, "lng": lng, "lat": lat}

        cur.execute("SELECT id, source_node_id, target_node_id, distance_meters, crowd_level, vehicles FROM edges")
        for eid, src, tgt, dist, crowd, vehicles in cur.fetchall():
            self.adj[src].append((tgt, eid, dist, crowd, vehicles))
            self.adj[tgt].append((src, eid, dist, crowd, vehicles))  # 无向图

        conn.close()

    def node_count(self):
        return len(self.nodes)

    def edge_count(self):
        return sum(len(v) for v in self.adj.values()) // 2

    def get_available_vehicles(self, node_a, node_b):
        """返回连接两节点的边上支持的交通工具集合"""
        for neighbor, eid, dist, crowd, vehicles_str in self.adj[node_a]:
            if neighbor == node_b:
                return set(v.strip() for v in vehicles_str.split(","))
        return set()

    def get_edge_speed(self, node_a, node_b):
        """返回该边上最快的可用交通工具的速度"""
        vehs = self.get_available_vehicles(node_a, node_b)
        max_speed = 0
        for v in vehs:
            if v in SPEEDS and SPEEDS[v] > max_speed:
                max_speed = SPEEDS[v]
        return max_speed if max_speed > 0 else SPEEDS["步行"]


# ==================== 算法 1：Dijkstra 最短距离 ====================

def dijkstra_shortest_distance(graph, start_id, end_id):
    """
    标准 Dijkstra 算法求最短物理距离路径。
    返回: (path_node_ids, total_distance_meters)
    不可达时返回 (None, float('inf'))
    """
    if start_id not in graph.nodes or end_id not in graph.nodes:
        return None, float("inf")

    dist = {start_id: 0.0}
    prev = {start_id: None}
    visited = set()
    pq = [(0.0, start_id)]

    while pq:
        cur_dist, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == end_id:
            break

        for v, eid, edge_dist, crowd, vehicles in graph.adj.get(u, []):
            if v in visited:
                continue
            new_dist = cur_dist + edge_dist
            if v not in dist or new_dist < dist[v]:
                dist[v] = new_dist
                prev[v] = u
                heapq.heappush(pq, (new_dist, v))

    if end_id not in dist or dist[end_id] == float("inf"):
        return None, float("inf")

    # 回溯路径
    path = []
    cur = end_id
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path, round(dist[end_id], 2)


# ==================== 算法 2：TSP 多点规划 ====================

def _all_pairs_shortest(graph, nodes_list):
    """计算节点列表中所有节点对的最短距离和路径"""
    n = len(nodes_list)
    dist_matrix = [[float("inf")] * n for _ in range(n)]
    path_matrix = [[None] * n for _ in range(n)]

    for i in range(n):
        for j in range(n):
            if i == j:
                dist_matrix[i][j] = 0
                path_matrix[i][j] = [nodes_list[i]]
            else:
                path, d = dijkstra_shortest_distance(graph, nodes_list[i], nodes_list[j])
                if path:
                    dist_matrix[i][j] = d
                    path_matrix[i][j] = path

    return dist_matrix, path_matrix


def tsp_dp(graph, start_id, targets, end_id=None):
    """
    DP 状态压缩求解 TSP（Held-Karp 算法）。
    给定起点、必经点列表和可选终点，返回访问所有必经点的最优路线。
    - end_id=None: 起点 → 必经点 → 回到起点（经典TSP）
    - end_id=指定: 起点 → 必经点 → 终点（单程路径）

    返回: (route_node_ids, total_distance, node_names)
    """
    if not targets:
        if end_id and end_id != start_id:
            path, d = dijkstra_shortest_distance(graph, start_id, end_id)
            if path:
                names = [graph.nodes[nid]["name"] for nid in path if nid in graph.nodes]
                return path, round(d, 2), names
            return None, float("inf"), []
        return [start_id], 0.0, [graph.nodes[start_id]["name"]]

    # nodes[0] = start, nodes[1..k] = waypoints
    nodes_list = [start_id] + list(targets)
    k = len(nodes_list)

    # 如果有终点，也加入距离矩阵计算
    all_nodes = nodes_list + ([end_id] if end_id is not None and end_id not in nodes_list else [])
    dist_matrix, path_matrix = _all_pairs_shortest(graph, all_nodes)

    # 检查可达性（起点/终点到各waypoint）
    for i in range(len(all_nodes)):
        for j in range(len(all_nodes)):
            if i != j and dist_matrix[i][j] == float("inf"):
                return None, float("inf"), []

    # DP[mask][i] = 从 0 出发，访问 mask 中的点，最后停在 i 的最短距离
    # 只优化 waypoints 的访问顺序（start 必须在 mask 中，终点不参与排列）
    full_mask = (1 << k) - 1
    dp = [[float("inf")] * k for _ in range(1 << k)]
    parent = [[-1] * k for _ in range(1 << k)]
    dp[1][0] = 0  # 只访问了起点

    for mask in range(1, 1 << k):
        if not (mask & 1):  # 起点必须在
            continue
        for u in range(k):
            if dp[mask][u] == float("inf"):
                continue
            if not (mask & (1 << u)):
                continue
            for v in range(k):
                if mask & (1 << v):
                    continue
                new_mask = mask | (1 << v)
                new_dist = dp[mask][u] + dist_matrix[u][v]
                if new_dist < dp[new_mask][v]:
                    dp[new_mask][v] = new_dist
                    parent[new_mask][v] = u

    # 收尾：到达终点（或回到起点）
    best_dist = float("inf")
    best_last = -1
    for u in range(1, k):
        if dp[full_mask][u] == float("inf"):
            continue
        if end_id is not None:
            # 从最后一个waypoint到终点
            end_idx = all_nodes.index(end_id) if end_id in all_nodes else -1
            if end_idx >= 0:
                total = dp[full_mask][u] + dist_matrix[u][end_idx]
            else:
                path_last, d_last = dijkstra_shortest_distance(graph, all_nodes[u], end_id)
                total = dp[full_mask][u] + (d_last if path_last else float("inf"))
        else:
            total = dp[full_mask][u] + dist_matrix[u][0]
        if total < best_dist:
            best_dist = total
            best_last = u

    if best_last == -1:
        return None, float("inf"), []

    # 回溯顺序
    order = []
    mask = full_mask
    cur = best_last
    while cur != -1:
        order.append(cur)
        prev = parent[mask][cur]
        mask ^= (1 << cur)
        cur = prev
    order.append(0)
    order.reverse()

    # 展开完整路径（包含中间节点）
    full_route = []
    for i in range(len(order) - 1):
        a, b = order[i], order[i + 1]
        segment = path_matrix[a][b]
        if segment:
            if full_route and segment[0] == full_route[-1]:
                full_route.extend(segment[1:])
            else:
                full_route.extend(segment)

    # 如果有终点，追加最后一段
    if end_id is not None:
        last_node = full_route[-1] if full_route else start_id
        end_idx = all_nodes.index(end_id) if end_id in all_nodes else -1
        last_waypoint_idx = order[-1] if order else 0
        if end_idx >= 0:
            segment = path_matrix[last_waypoint_idx][end_idx]
        else:
            segment, _ = dijkstra_shortest_distance(graph, last_node, end_id)
        if segment:
            if full_route and segment[0] == full_route[-1]:
                full_route.extend(segment[1:])
            else:
                full_route.extend(segment)

    names = [graph.nodes[nid]["name"] for nid in full_route if nid in graph.nodes]
    return full_route, round(best_dist, 2), names


def tsp_greedy(graph, start_id, targets, end_id=None):
    """
    贪心近似 TSP：从起点出发，每次去最近的未访问目标。
    - end_id=None: 最后返回起点
    - end_id=指定: 最后到达终点
    用于目标较多时的快速近似解。
    返回: (route_node_ids, total_distance, node_names)
    """
    if not targets:
        if end_id and end_id != start_id:
            path, d = dijkstra_shortest_distance(graph, start_id, end_id)
            if path:
                names = [graph.nodes[nid]["name"] for nid in path if nid in graph.nodes]
                return path, round(d, 2), names
            return None, float("inf"), []
        return [start_id], 0.0, [graph.nodes[start_id]["name"]]

    remaining = set(targets)
    current = start_id
    full_route = [current]
    total_dist = 0.0

    while remaining:
        best_next = None
        best_dist = float("inf")
        best_path = None
        for t in remaining:
            path, d = dijkstra_shortest_distance(graph, current, t)
            if path and d < best_dist:
                best_dist = d
                best_next = t
                best_path = path
        if best_next is None:
            return None, float("inf"), []
        if best_path:
            if full_route and best_path[0] == full_route[-1]:
                full_route.extend(best_path[1:])
            else:
                full_route.extend(best_path)
        total_dist += best_dist
        current = best_next
        remaining.remove(best_next)

    # 到达终点（或返回起点）
    dest = end_id if end_id is not None else start_id
    path_end, d_end = dijkstra_shortest_distance(graph, current, dest)
    if path_end:
        if path_end[0] == full_route[-1]:
            full_route.extend(path_end[1:])
        else:
            full_route.extend(path_end)
        total_dist += d_end

    names = [graph.nodes[nid]["name"] for nid in full_route if nid in graph.nodes]
    return full_route, round(total_dist, 2), names


def tsp_multi_point(graph, start_id, targets, end_id=None, use_dp=True):
    """
    TSP 多点规划入口。
    - end_id=None: 起点 → 必经点 → 回到起点
    - end_id=指定: 起点 → 必经点 → 终点
    - 总点数 <= 12 时使用 DP 精确求解
    - 超过 12 时自动降级为贪心
    """
    total_points = 1 + len(targets)
    if use_dp and total_points <= 12:
        return tsp_dp(graph, start_id, targets, end_id=end_id)
    else:
        return tsp_greedy(graph, start_id, targets, end_id=end_id)


# ==================== 算法 3：多策略最短时间 Dijkstra ====================

def _edge_time_weight(distance, crowd, vehicles_str, preferred_vehicle=None, prev_vehicle=None):
    """
    计算边的时间权重 = 换乘等待时间 + 距离 / (拥挤度 * 可用工具速度)
    - 若指定 preferred_vehicle，则只使用该工具的速度
    - 否则自动选择最快可用工具
    - prev_vehicle: 上一条边使用的交通工具，用于计算换乘等待时间
    """
    if preferred_vehicle:
        vehicle = preferred_vehicle
        speed = SPEEDS.get(vehicle, SPEEDS["步行"])
    else:
        available = set(v.strip() for v in vehicles_str.split(","))
        best_v = "步行"
        best_speed = SPEEDS["步行"]
        for v in available:
            s = SPEEDS.get(v, 0)
            if s > best_speed:
                best_speed = s
                best_v = v
        vehicle = best_v
        speed = best_speed

    # 换乘等待时间：切换交通工具时才需要等待
    wait_time = 0
    if prev_vehicle and vehicle != prev_vehicle:
        wait_time = TRANSFER_WAIT.get(vehicle, 0)

    effective_speed = crowd * speed
    if effective_speed < 1:
        effective_speed = 1
    return wait_time + distance / effective_speed


def _best_vehicle_for_edge(vehicles_str):
    """返回该边上最快的交通工具名称"""
    available = set(v.strip() for v in vehicles_str.split(","))
    best_v = "步行"
    best_speed = SPEEDS["步行"]
    for v in available:
        s = SPEEDS.get(v, 0)
        if s > best_speed:
            best_speed = s
            best_v = v
    return best_v


def dijkstra_shortest_time(graph, start_id, end_id, preferred_vehicle=None):
    """
    最短时间 Dijkstra（支持多交通工具混合 + 换乘等待时间）。
    边权重 = 换乘等待时间 + 距离 / (拥挤度 * 最快可用交通工具速度)
    如果指定 preferred_vehicle，则只使用支持该工具的边。

    返回: (path_node_ids, total_time_minutes, vehicle_choices)
      vehicle_choices: [{from_node, to_node, distance, crowd, chosen_vehicle, time_minutes, wait_time}, ...]
    """
    if start_id not in graph.nodes or end_id not in graph.nodes:
        return None, float("inf"), {}

    # dist[node] = 到达该节点的最短时间
    dist = {start_id: 0.0}
    prev = {start_id: None}
    # 记录到达每个节点时使用的交通工具（用于计算换乘等待）
    prev_vehicle = {start_id: None}
    visited = set()
    pq = [(0.0, start_id)]

    while pq:
        cur_time, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == end_id:
            break

        # 当前节点使用的交通工具（即到达该节点时的交通工具）
        u_vehicle = prev_vehicle.get(u, None)

        for v, eid, edge_dist, crowd, vehicles in graph.adj.get(u, []):
            if v in visited:
                continue
            # 如果指定了偏好交通工具，检查边是否支持
            if preferred_vehicle:
                avail = set(x.strip() for x in vehicles.split(","))
                if preferred_vehicle not in avail:
                    continue

            # 计算时间权重（含换乘等待）
            time_weight = _edge_time_weight(edge_dist, crowd, vehicles, preferred_vehicle, u_vehicle)
            new_time = cur_time + time_weight
            if v not in dist or new_time < dist[v]:
                dist[v] = new_time
                prev[v] = u
                # 记录到达 v 时使用的交通工具
                if preferred_vehicle:
                    prev_vehicle[v] = preferred_vehicle
                else:
                    prev_vehicle[v] = _best_vehicle_for_edge(vehicles)
                heapq.heappush(pq, (new_time, v))

    if end_id not in dist or dist[end_id] == float("inf"):
        return None, float("inf"), {}

    # 回溯路径
    path = []
    cur = end_id
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()

    # 收集每段使用的交通工具和换乘信息
    vehicle_choices = []
    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        for v, eid, edge_dist, crowd, vehicles in graph.adj.get(a, []):
            if v == b:
                best_v = preferred_vehicle if preferred_vehicle else _best_vehicle_for_edge(vehicles)
                # 计算换乘等待时间
                a_vehicle = prev_vehicle.get(a, None)
                wait = TRANSFER_WAIT.get(best_v, 0) if a_vehicle and best_v != a_vehicle else 0
                travel_time = edge_dist / (crowd * max(SPEEDS.get(best_v, 80), 1))
                vehicle_choices.append({
                    "from_node": a,
                    "to_node": b,
                    "distance": edge_dist,
                    "crowd": crowd,
                    "available_vehicles": vehicles,
                    "chosen_vehicle": best_v,
                    "wait_time": wait,
                    "travel_time": round(travel_time, 2),
                    "time_minutes": round(wait + travel_time, 2),
                })
                break

    total_minutes = round(dist[end_id], 2)
    return path, total_minutes, vehicle_choices


# ==================== 工具函数 ====================

def format_path(graph, path_ids):
    """将路径 ID 序列转为人类可读的节点名称列表"""
    result = []
    for nid in path_ids:
        if nid in graph.nodes:
            result.append(f"{graph.nodes[nid]['name']}({graph.nodes[nid]['type']})")
        else:
            result.append(f"Unknown({nid})")
    return result
