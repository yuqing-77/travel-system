#!/usr/bin/env python3
"""
fix_vehicles.py
重新分配边的交通工具，使其符合逻辑。
规则：
  - 距离 < 100m（建筑物之间）→ 步行
  - 距离 100~500m（校内道路）→ 步行,自行车
  - 距离 > 500m（校区之间/主干道）→ 步行,自行车,电瓶车
  - 公交站之间 → 加入 公交
  - 地铁站之间 → 加入 地铁
  - 所有边都可以打车（出租车）

同时增加公交线路和地铁线路的边。
"""

import sqlite3
import math
import random

DB_PATH = "travel_system.db"

# 沙河大学城区域坐标
CENTER_LNG, CENTER_LAT = 116.28, 40.16


def haversine(lng1, lat1, lng2, lat2):
    R = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fix_vehicle_assignment(conn):
    """根据距离重新分配交通工具"""
    cur = conn.cursor()
    cur.execute("""
        SELECT e.id, e.source_node_id, e.target_node_id, e.distance_meters,
               n1.name, n1.type, n2.name, n2.type
        FROM edges e
        JOIN nodes n1 ON e.source_node_id = n1.id
        JOIN nodes n2 ON e.target_node_id = n2.id
    """)
    edges = cur.fetchall()

    updated = 0
    for eid, src, tgt, dist, name1, type1, name2, type2 in edges:
        # 判断道路类型
        is_indoor = (type1 in ("洗手间",) and type2 in ("洗手间",)) or dist < 30
        is_campus_short = dist < 100
        is_campus_medium = 100 <= dist < 500
        is_long = dist >= 500

        # 判断是否涉及公交/地铁站
        has_bus = type1 == "公交站" or type2 == "公交站"
        has_subway = type1 == "地铁站" or type2 == "地铁站"

        # 构建交通工具列表
        vehicles = ["步行"]

        if not is_indoor:
            vehicles.append("自行车")

        if is_long or is_campus_medium:
            if "电瓶车" not in vehicles:
                vehicles.append("电瓶车")

        if has_bus:
            if "公交" not in vehicles:
                vehicles.append("公交")

        if has_subway:
            if "地铁" not in vehicles:
                vehicles.append("地铁")

        # 出租车理论上哪都能打到（距离 > 200m 的边）
        if dist > 200:
            if "出租车" not in vehicles:
                vehicles.append("出租车")

        vehicles_str = ",".join(vehicles)

        cur.execute("UPDATE edges SET vehicles = ? WHERE id = ?", (vehicles_str, eid))
        updated += 1

    conn.commit()
    print(f"  更新了 {updated} 条边的交通工具")


def add_transit_edges(conn):
    """添加公交线路和地铁线路的边"""
    cur = conn.cursor()

    # 获取公交站和地铁站
    cur.execute("SELECT id, name, type, lng, lat FROM nodes WHERE type = '公交站'")
    bus_stops = cur.fetchall()
    cur.execute("SELECT id, name, type, lng, lat FROM nodes WHERE type = '地铁站'")
    subway_stops = cur.fetchall()

    # 已有边集合
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    existing = set()
    for src, tgt in cur.fetchall():
        existing.add((min(src, tgt), max(src, tgt)))

    new_edges = 0

    # === 公交线路：将相邻公交站连接起来 ===
    # 按距离排序，连接最近的 2-3 个公交站
    for i, (bid1, bname1, _, blng1, blat1) in enumerate(bus_stops):
        dists = []
        for j, (bid2, bname2, _, blng2, blat2) in enumerate(bus_stops):
            if i == j:
                continue
            d = haversine(blng1, blat1, blng2, blat2)
            dists.append((d, bid2))
        dists.sort()

        # 连接最近的 2 个
        for d, bid2 in dists[:2]:
            a, b = (min(bid1, bid2), max(bid1, bid2))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.3, 0.8), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, "步行,公交,出租车"),
                )
                existing.add((a, b))
                new_edges += 1

    # === 地铁线路：将地铁站连接起来 ===
    for i, (sid1, sname1, _, slng1, slat1) in enumerate(subway_stops):
        dists = []
        for j, (sid2, sname2, _, slng2, slat2) in enumerate(subway_stops):
            if i == j:
                continue
            d = haversine(slng1, slat1, slng2, slat2)
            dists.append((d, sid2))
        dists.sort()

        # 连接最近的 1-2 个地铁站
        for d, sid2 in dists[:2]:
            a, b = (min(sid1, sid2), max(sid1, sid2))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.4, 0.9), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, "步行,地铁,出租车"),
                )
                existing.add((a, b))
                new_edges += 1

    # === 公交站连接附近的教学楼/宿舍等（模拟公交站点覆盖） ===
    cur.execute("SELECT id, name, type, lng, lat FROM nodes WHERE type IN ('教学楼', '宿舍', '餐厅', '图书馆')")
    nearby_nodes = cur.fetchall()

    for bid, bname, _, blng, blat in bus_stops:
        # 找公交站附近 500m 内的节点
        dists = []
        for nid, nname, ntype, nlng, nlat in nearby_nodes:
            d = haversine(blng, blat, nlng, nlat)
            if 0 < d < 500:
                dists.append((d, nid))
        dists.sort()

        # 连接最近的 3 个
        for d, nid in dists[:3]:
            a, b = (min(bid, nid), max(bid, nid))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.3, 0.7), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, "步行,公交,出租车"),
                )
                existing.add((a, b))
                new_edges += 1

    # === 地铁站连接附近的节点（模拟地铁站辐射） ===
    cur.execute("SELECT id, name, type, lng, lat FROM nodes")
    all_nodes = cur.fetchall()

    for sid, sname, _, slng, slat in subway_stops:
        dists = []
        for nid, nname, ntype, nlng, nlat in all_nodes:
            if ntype == "地铁站":
                continue
            d = haversine(slng, slat, nlng, nlat)
            if 0 < d < 800:
                dists.append((d, nid, nname))
        dists.sort()

        # 连接最近的 5 个
        for d, nid, nname in dists[:5]:
            a, b = (min(sid, nid), max(sid, nid))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.3, 0.7), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, "步行,地铁,出租车"),
                )
                existing.add((a, b))
                new_edges += 1

    conn.commit()
    print(f"  新增 {new_edges} 条公交/地铁线路边")


def print_vehicle_stats(conn):
    """打印交通工具统计"""
    cur = conn.cursor()

    cur.execute('SELECT vehicles, COUNT(*) as cnt FROM edges GROUP BY vehicles ORDER BY cnt DESC')
    print("\n  更新后的交通工具分布:")
    for v, c in cur.fetchall():
        print(f"    {v}: {c} 条")

    # 各交通工具覆盖统计
    print("\n  各交通工具可到达的边数:")
    for vehicle in ["步行", "自行车", "电瓶车", "公交", "地铁", "出租车"]:
        cur.execute('SELECT COUNT(*) FROM edges WHERE vehicles LIKE ?', (f'%{vehicle}%',))
        cnt = cur.fetchone()[0]
        print(f"    {vehicle}: {cnt} 条")

    cur.execute('SELECT COUNT(*) FROM edges')
    total = cur.fetchone()[0]
    print(f"\n  边总数: {total}")


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    print("=" * 60)
    print("  修正交通工具分配")
    print("=" * 60)

    # 第一步：根据距离重新分配
    print(f"\n--- 第一步：根据距离重新分配交通工具 ---")
    fix_vehicle_assignment(conn)

    # 第二步：添加公交/地铁线路
    print(f"\n--- 第二步：添加公交/地铁线路 ---")
    add_transit_edges(conn)

    # 统计
    print(f"\n--- 最终统计 ---")
    print_vehicle_stats(conn)

    conn.close()
    print("\n完成！")


if __name__ == "__main__":
    main()
