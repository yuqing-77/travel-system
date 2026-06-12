#!/usr/bin/env python3
"""
indoor_navigation.py
室内导航模块 — 纯手写数据结构和算法。

功能：
  1. 建筑物室内楼层图数据结构
  2. 室内 Dijkstra 寻路（大门→电梯→楼层→房间）
  3. 支持多楼层、电梯、楼梯导航

简化方案：
  为几栋代表性教学楼生成室内拓扑图。
  每栋楼包含：entrance（大门）、elevator（电梯）、stairs（楼梯）、
  各楼层走廊（floor_N_corridor）、房间（floor_N_room_XXX）
"""

import heapq
from collections import defaultdict


# ==================== 室内节点和边的定义 ====================

# 室内节点类型
NODE_ENTRANCE = "entrance"      # 大门
NODE_ELEVATOR = "elevator"      # 电梯
NODE_STAIRS = "stairs"          # 楼梯
NODE_CORRIDOR = "corridor"      # 走廊
NODE_ROOM = "room"              # 房间


class IndoorNode:
    """室内节点"""
    def __init__(self, node_id, name, node_type, floor=0):
        self.id = node_id
        self.name = name
        self.type = node_type
        self.floor = floor  # 楼层，0=地面层

    def __repr__(self):
        return f"IndoorNode({self.id}, {self.name}, floor={self.floor})"


class IndoorEdge:
    """室内边"""
    def __init__(self, from_id, to_id, distance, edge_type="walk"):
        self.from_id = from_id
        self.to_id = to_id
        self.distance = distance  # 米
        self.edge_type = edge_type  # walk / elevator / stairs


class IndoorGraph:
    """
    建筑物室内图。
    存储节点和邻接表，支持 Dijkstra 寻路。
    """

    def __init__(self, building_name):
        self.building_name = building_name
        self.nodes = {}           # node_id -> IndoorNode
        self.adj = defaultdict(list)  # node_id -> [(neighbor_id, distance, edge_type), ...]
        self._next_id = 0

    def add_node(self, name, node_type, floor=0):
        """添加节点，返回节点ID"""
        nid = self._next_id
        self._next_id += 1
        self.nodes[nid] = IndoorNode(nid, name, node_type, floor)
        return nid

    def add_edge(self, from_id, to_id, distance, edge_type="walk"):
        """添加双向边"""
        self.adj[from_id].append((to_id, distance, edge_type))
        self.adj[to_id].append((from_id, distance, edge_type))

    def find_path(self, start_id, end_id):
        """
        Dijkstra 寻路。
        返回: (path_node_ids, total_distance, path_details)
        """
        if start_id not in self.nodes or end_id not in self.nodes:
            return None, float("inf"), []

        dist = {start_id: 0.0}
        prev = {start_id: None}
        prev_edge_type = {start_id: None}
        visited = set()
        pq = [(0.0, start_id)]

        while pq:
            cur_dist, u = heapq.heappop(pq)
            if u in visited:
                continue
            visited.add(u)
            if u == end_id:
                break

            for v, edge_dist, edge_type in self.adj.get(u, []):
                if v in visited:
                    continue
                new_dist = cur_dist + edge_dist
                if v not in dist or new_dist < dist[v]:
                    dist[v] = new_dist
                    prev[v] = u
                    prev_edge_type[v] = edge_type
                    heapq.heappush(pq, (new_dist, v))

        if end_id not in dist:
            return None, float("inf"), []

        # 回溯路径
        path = []
        details = []
        cur = end_id
        while cur is not None:
            path.append(cur)
            if prev[cur] is not None:
                details.append({
                    "from": prev[cur],
                    "to": cur,
                    "edge_type": prev_edge_type[cur],
                    "from_name": self.nodes[prev[cur]].name,
                    "to_name": self.nodes[cur].name,
                    "from_floor": self.nodes[prev[cur]].floor,
                    "to_floor": self.nodes[cur].floor,
                })
            cur = prev[cur]
        path.reverse()
        details.reverse()

        return path, round(dist[end_id], 2), details

    def find_room(self, room_keyword):
        """按关键词查找房间"""
        results = []
        for nid, node in self.nodes.items():
            if node.type == NODE_ROOM and room_keyword in node.name:
                results.append((nid, node.name, node.floor))
        return results

    def get_rooms_by_floor(self, floor):
        """获取指定楼层的所有房间"""
        return [
            (nid, node.name)
            for nid, node in self.nodes.items()
            if node.floor == floor and node.type == NODE_ROOM
        ]

    def get_floors(self):
        """获取所有楼层号"""
        return sorted(set(node.floor for node in self.nodes.values()))


# ==================== 建筑物生成器 ====================

def create_teaching_building(name, floors=4, rooms_per_floor=8):
    """
    生成标准教学楼室内图。
    每层有：走廊、楼梯、电梯、若干教室/房间。
    """
    g = IndoorGraph(name)

    # 地面层：大门
    entrance = g.add_node(f"{name}大门", NODE_ENTRANCE, floor=0)

    # 电梯（通所有楼层）
    elevator = g.add_node(f"{name}电梯", NODE_ELEVATOR, floor=0)

    # 楼梯（通所有楼层）
    stairs = g.add_node(f"{name}楼梯", NODE_STAIRS, floor=0)

    # 大门到电梯和楼梯
    g.add_edge(entrance, elevator, 5, "walk")
    g.add_edge(entrance, stairs, 8, "walk")

    prev_floor_elevator = elevator
    prev_floor_stairs = stairs

    for floor in range(1, floors + 1):
        # 该层走廊
        corridor = g.add_node(f"{floor}F走廊", NODE_CORRIDOR, floor=floor)

        # 电梯在该层的停靠点
        floor_elevator = g.add_node(f"{floor}F电梯口", NODE_ELEVATOR, floor=floor)
        g.add_edge(prev_floor_elevator, floor_elevator, 3.5, "elevator")

        # 楼梯在该层的出口
        floor_stairs = g.add_node(f"{floor}F楼梯口", NODE_STAIRS, floor=floor)
        g.add_edge(prev_floor_stairs, floor_stairs, 3.5, "stairs")

        # 电梯/楼梯到走廊
        g.add_edge(floor_elevator, corridor, 3, "walk")
        g.add_edge(floor_stairs, corridor, 5, "walk")

        # 走廊两侧的房间
        for r in range(1, rooms_per_floor + 1):
            room_num = floor * 100 + r
            room_name = f"{room_num}室"
            room = g.add_node(room_name, NODE_ROOM, floor=floor)
            # 房间在走廊两侧，距离 3-8 米
            dist = 3 + (r % 3) * 2.5
            g.add_edge(corridor, room, dist, "walk")

        prev_floor_elevator = floor_elevator
        prev_floor_stairs = floor_stairs

    return g


def create_library_building(name="图书馆", floors=5):
    """
    生成图书馆室内图。
    每层有阅览室、自习室、书库等。
    """
    g = IndoorGraph(name)

    entrance = g.add_node(f"{name}大门", NODE_ENTRANCE, floor=0)
    elevator = g.add_node(f"{name}电梯", NODE_ELEVATOR, floor=0)
    stairs = g.add_node(f"{name}楼梯", NODE_STAIRS, floor=0)

    g.add_edge(entrance, elevator, 6, "walk")
    g.add_edge(entrance, stairs, 10, "walk")

    prev_elevator = elevator
    prev_stairs = stairs

    room_configs = {
        1: [("总服务台", 2), ("新书展示区", 5), ("电子阅览室", 12)],
        2: [("第一阅览室", 8), ("第二阅览室", 8), ("自习室A", 15)],
        3: [("社科书库", 10), ("科技书库", 10), ("自习室B", 15)],
        4: [("期刊阅览室", 8), ("多媒体室", 12), ("研讨室1", 6), ("研讨室2", 6)],
        5: [("特藏室", 10), ("古籍室", 10), ("报告厅", 20)],
    }

    for floor in range(1, floors + 1):
        corridor = g.add_node(f"{floor}F走廊", NODE_CORRIDOR, floor=floor)

        floor_elevator = g.add_node(f"{floor}F电梯口", NODE_ELEVATOR, floor=floor)
        g.add_edge(prev_elevator, floor_elevator, 4, "elevator")

        floor_stairs = g.add_node(f"{floor}F楼梯口", NODE_STAIRS, floor=floor)
        g.add_edge(prev_stairs, floor_stairs, 4, "stairs")

        g.add_edge(floor_elevator, corridor, 4, "walk")
        g.add_edge(floor_stairs, corridor, 6, "walk")

        rooms = room_configs.get(floor, [(f"通用阅览室", 10)])
        for i, (room_name, dist) in enumerate(rooms):
            full_name = f"{floor}F{room_name}"
            room = g.add_node(full_name, NODE_ROOM, floor=floor)
            g.add_edge(corridor, room, dist, "walk")

        prev_elevator = floor_elevator
        prev_stairs = floor_stairs

    return g


# ==================== 预置建筑物 ====================

BUILDINGS = {}


def init_buildings():
    """初始化预置建筑物室内图"""
    global BUILDINGS

    # 教学楼
    BUILDINGS["教学楼A"] = create_teaching_building("教学楼A", floors=4, rooms_per_floor=8)
    BUILDINGS["教学楼B"] = create_teaching_building("教学楼B", floors=5, rooms_per_floor=10)
    BUILDINGS["教学楼C"] = create_teaching_building("教学楼C", floors=3, rooms_per_floor=6)

    # 图书馆
    BUILDINGS["图书馆"] = create_library_building("图书馆", floors=5)

    # 体育馆（特殊结构）
    g = IndoorGraph("体育馆")
    entrance = g.add_node("体育馆大门", NODE_ENTRANCE, floor=0)
    lobby = g.add_node("体育馆大厅", NODE_CORRIDOR, floor=0)
    g.add_edge(entrance, lobby, 10, "walk")

    gym1 = g.add_node("篮球场", NODE_ROOM, floor=0)
    gym2 = g.add_node("羽毛球场", NODE_ROOM, floor=0)
    gym3 = g.add_node("游泳馆", NODE_ROOM, floor=0)
    gym4 = g.add_node("健身房", NODE_ROOM, floor=1)
    stairs = g.add_node("体育馆楼梯", NODE_STAIRS, floor=0)
    stairs2 = g.add_node("体育馆楼梯2F", NODE_STAIRS, floor=1)

    g.add_edge(lobby, gym1, 15, "walk")
    g.add_edge(lobby, gym2, 20, "walk")
    g.add_edge(lobby, gym3, 25, "walk")
    g.add_edge(lobby, stairs, 8, "walk")
    g.add_edge(stairs, stairs2, 4, "stairs")
    g.add_edge(stairs2, gym4, 10, "walk")

    BUILDINGS["体育馆"] = g

    # 食堂
    g = IndoorGraph("食堂")
    entrance = g.add_node("食堂大门", NODE_ENTRANCE, floor=0)
    lobby = g.add_node("食堂一楼大厅", NODE_CORRIDOR, floor=0)
    g.add_edge(entrance, lobby, 5, "walk")

    w1 = g.add_node("一楼窗口1-中式快餐", NODE_ROOM, floor=0)
    w2 = g.add_node("一楼窗口2-面食", NODE_ROOM, floor=0)
    w3 = g.add_node("一楼窗口3-麻辣烫", NODE_ROOM, floor=0)
    stairs = g.add_node("食堂楼梯", NODE_STAIRS, floor=0)
    stairs2 = g.add_node("食堂楼梯2F", NODE_STAIRS, floor=1)

    g.add_edge(lobby, w1, 8, "walk")
    g.add_edge(lobby, w2, 12, "walk")
    g.add_edge(lobby, w3, 15, "walk")
    g.add_edge(lobby, stairs, 6, "walk")
    g.add_edge(stairs, stairs2, 4, "stairs")

    lobby2 = g.add_node("食堂二楼大厅", NODE_CORRIDOR, floor=1)
    g.add_edge(stairs2, lobby2, 3, "walk")

    w4 = g.add_node("二楼窗口1-小炒", NODE_ROOM, floor=1)
    w5 = g.add_node("二楼窗口2-烧烤", NODE_ROOM, floor=1)
    w6 = g.add_node("二楼窗口3-西餐", NODE_ROOM, floor=1)

    g.add_edge(lobby2, w4, 8, "walk")
    g.add_edge(lobby2, w5, 12, "walk")
    g.add_edge(lobby2, w6, 16, "walk")

    BUILDINGS["食堂"] = g


# 初始化
init_buildings()


# ==================== 便捷函数 ====================

def get_building_list():
    """获取所有可导航的建筑物列表"""
    return [
        {
            "name": name,
            "node_count": len(g.nodes),
            "floors": g.get_floors(),
            "room_count": sum(1 for n in g.nodes.values() if n.type == NODE_ROOM),
        }
        for name, g in BUILDINGS.items()
    ]


def get_building_rooms(building_name):
    """获取建筑物的所有房间（按楼层分组）"""
    g = BUILDINGS.get(building_name)
    if not g:
        return {}

    rooms_by_floor = {}
    for floor in g.get_floors():
        rooms = g.get_rooms_by_floor(floor)
        if rooms:
            rooms_by_floor[floor] = [{"id": nid, "name": name} for nid, name in rooms]
    return rooms_by_floor


def indoor_route(building_name, start_keyword, end_keyword):
    """
    室内导航。
    start_keyword: 起点关键词（如 "大门", "301"）
    end_keyword: 终点关键词（如 "205", "电梯"）
    返回: 路径详情
    """
    g = BUILDINGS.get(building_name)
    if not g:
        return {"error": f"建筑物 '{building_name}' 不存在"}

    # 查找起点
    start_nodes = []
    end_nodes = []

    for nid, node in g.nodes.items():
        if start_keyword in node.name or start_keyword == node.type:
            start_nodes.append((nid, node.name))
        if end_keyword in node.name or end_keyword == node.type:
            end_nodes.append((nid, node.name))

    if not start_nodes:
        return {"error": f"未找到起点: {start_keyword}"}
    if not end_nodes:
        return {"error": f"未找到终点: {end_keyword}"}

    # 取第一个匹配
    start_id, start_name = start_nodes[0]
    end_id, end_name = end_nodes[0]

    # 如果有多个匹配，尝试找精确匹配
    for nid, name in start_nodes:
        if name == start_keyword:
            start_id, start_name = nid, name
            break
    for nid, name in end_nodes:
        if name == end_keyword:
            end_id, end_name = nid, name
            break

    path, distance, details = g.find_path(start_id, end_id)

    if path is None:
        return {"error": f"从 {start_name} 到 {end_name} 不可达"}

    # 构建路径描述
    path_names = [g.nodes[nid].name for nid in path]
    path_floors = [g.nodes[nid].floor for nid in path]

    # 生成导航指令
    instructions = []
    for d in details:
        if d["edge_type"] == "elevator":
            instructions.append(f"乘坐电梯从 {d['from_floor']}F 到 {d['to_floor']}F")
        elif d["edge_type"] == "stairs":
            instructions.append(f"走楼梯从 {d['from_floor']}F 到 {d['to_floor']}F")
        else:
            instructions.append(f"步行前往 {d['to_name']}")

    return {
        "building": building_name,
        "start": start_name,
        "end": end_name,
        "distance_meters": distance,
        "node_count": len(path),
        "path": [{"name": n, "floor": f} for n, f in zip(path_names, path_floors)],
        "instructions": instructions,
        "details": details,
    }


# ==================== 测试入口 ====================

if __name__ == "__main__":
    import sys
    import io
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    print("=" * 60)
    print("  indoor_navigation.py 室内导航模块测试")
    print("=" * 60)

    # 列出建筑物
    buildings = get_building_list()
    print(f"\n可导航建筑物 ({len(buildings)} 栋):")
    for b in buildings:
        print(f"  {b['name']} | {b['room_count']} 个房间 | 楼层: {b['floors']}")

    # 测试教学楼A导航
    print(f"\n--- 教学楼A: 大门 → 305室 ---")
    result = indoor_route("教学楼A", "大门", "305")
    if "error" not in result:
        print(f"  距离: {result['distance_meters']}m")
        print(f"  路径节点数: {result['node_count']}")
        print(f"  导航指令:")
        for inst in result["instructions"]:
            print(f"    → {inst}")
    else:
        print(f"  {result['error']}")

    # 测试图书馆导航
    print(f"\n--- 图书馆: 大门 → 3F科技书库 ---")
    result = indoor_route("图书馆", "大门", "3F科技书库")
    if "error" not in result:
        print(f"  距离: {result['distance_meters']}m")
        print(f"  导航指令:")
        for inst in result["instructions"]:
            print(f"    → {inst}")

    # 测试食堂导航
    print(f"\n--- 食堂: 大门 → 二楼窗口1-小炒 ---")
    result = indoor_route("食堂", "大门", "二楼窗口1-小炒")
    if "error" not in result:
        print(f"  距离: {result['distance_meters']}m")
        print(f"  导航指令:")
        for inst in result["instructions"]:
            print(f"    → {inst}")

    # 测试体育馆
    print(f"\n--- 体育馆: 大门 → 健身房 ---")
    result = indoor_route("体育馆", "大门", "健身房")
    if "error" not in result:
        print(f"  距离: {result['distance_meters']}m")
        print(f"  导航指令:")
        for inst in result["instructions"]:
            print(f"    → {inst}")

    # 查找房间
    print(f"\n--- 教学楼B 查找 '20' 号房间 ---")
    g = BUILDINGS["教学楼B"]
    rooms = g.find_room("20")
    for nid, name, floor in rooms:
        print(f"  {name} (楼层 {floor})")
