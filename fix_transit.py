#!/usr/bin/env python3
"""
fix_transit.py
修正公交/地铁模型：
  1. 从所有普通边上移除"公交""地铁"
  2. 公交站之间建立公交线路边（仅支持公交）
  3. 地铁站之间建立地铁线路边（仅支持地铁）
  4. 普通节点到站点的边只保留步行/自行车/电瓶车

路径算法会自动组合：步行到站 → 公交/地铁 → 步行到目的地
"""

import sqlite3
import math
import random

DB_PATH = "travel_system.db"


def haversine(lng1, lat1, lng2, lat2):
    R = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def step1_remove_transit_from_regular_edges(conn):
    """从所有边上移除公交和地铁，只保留步行类交通工具"""
    cur = conn.cursor()

    # 获取所有含公交/地铁的边
    cur.execute("""
        SELECT e.id, e.vehicles, n1.type, n2.type
        FROM edges e
        JOIN nodes n1 ON e.source_node_id = n1.id
        JOIN nodes n2 ON e.target_node_id = n2.id
        WHERE e.vehicles LIKE '%公交%' OR e.vehicles LIKE '%地铁%'
    """)
    edges = cur.fetchall()

    removed = 0
    for eid, vehicles, type1, type2 in edges:
        # 判断是否是两个站点之间的边
        both_bus = type1 == "公交站" and type2 == "公交站"
        both_subway = type1 == "地铁站" and type2 == "地铁站"

        if both_bus or both_subway:
            # 站点之间的边保留，后面会重新设置
            continue

        # 普通边：移除公交和地铁，重新按距离分配
        # 先获取距离
        cur.execute("SELECT distance_meters FROM edges WHERE id = ?", (eid,))
        dist = cur.fetchone()[0]

        # 按距离重新分配
        new_vehicles = ["步行"]
        if dist >= 30:
            new_vehicles.append("自行车")
        if dist >= 300:
            new_vehicles.append("电瓶车")
        if dist >= 200:
            new_vehicles.append("出租车")

        cur.execute("UPDATE edges SET vehicles = ? WHERE id = ?",
                    (",".join(new_vehicles), eid))
        removed += 1

    conn.commit()
    print(f"  从 {removed} 条普通边上移除了公交/地铁选项")


def step2_create_bus_routes(conn):
    """在公交站之间建立公交线路"""
    cur = conn.cursor()

    # 获取所有公交站
    cur.execute("SELECT id, name, lng, lat FROM nodes WHERE type = '公交站'")
    bus_stops = cur.fetchall()

    # 已有边
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    existing = set()
    for src, tgt in cur.fetchall():
        existing.add((min(src, tgt), max(src, tgt)))

    new_edges = 0
    random.seed(42)

    # 按距离连接相邻公交站，形成公交线路
    for i, (bid1, bname1, blng1, blat1) in enumerate(bus_stops):
        dists = []
        for j, (bid2, bname2, blng2, blat2) in enumerate(bus_stops):
            if i == j:
                continue
            d = haversine(blng1, blat1, blng2, blat2)
            dists.append((d, bid2, bname2))

        dists.sort()

        # 连接最近的 1-2 个站（模拟公交线路）
        for d, bid2, bname2 in dists[:2]:
            a, b = (min(bid1, bid2), max(bid1, bid2))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.3, 0.8), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, "公交"),
                )
                existing.add((a, b))
                new_edges += 1
                print(f"    公交线路: {bname1} <-> {bname2} ({d:.0f}m)")

    conn.commit()
    print(f"  新增 {new_edges} 条公交线路边")


def step3_create_subway_routes(conn):
    """在地铁站之间建立地铁线路"""
    cur = conn.cursor()

    cur.execute("SELECT id, name, lng, lat FROM nodes WHERE type = '地铁站'")
    subway_stops = cur.fetchall()

    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    existing = set()
    for src, tgt in cur.fetchall():
        existing.add((min(src, tgt), max(src, tgt)))

    new_edges = 0
    random.seed(43)

    # 地铁站之间按顺序连接（模拟地铁线路）
    for i in range(len(subway_stops) - 1):
        sid1, sname1, slng1, slat1 = subway_stops[i]
        sid2, sname2, slng2, slat2 = subway_stops[i + 1]
        d = haversine(slng1, slat1, slng2, slat2)

        a, b = (min(sid1, sid2), max(sid1, sid2))
        if (a, b) not in existing:
            crowd = round(random.uniform(0.4, 0.9), 2)
            cur.execute(
                "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                "VALUES (?, ?, ?, ?, ?)",
                (a, b, round(d, 2), crowd, "地铁"),
            )
            existing.add((a, b))
            new_edges += 1
            print(f"    地铁线路: {sname1} <-> {sname2} ({d:.0f}m)")

    # 如果有孤立的地铁站，也连接到最近的站
    for i, (sid1, sname1, slng1, slat1) in enumerate(subway_stops):
        # 检查该站是否有地铁边
        cur.execute("""
            SELECT COUNT(*) FROM edges
            WHERE (source_node_id = ? OR target_node_id = ?)
            AND vehicles = '地铁'
        """, (sid1, sid1))
        if cur.fetchone()[0] > 0:
            continue

        # 找最近的其他地铁站
        best_d = float("inf")
        best_sid = None
        best_name = None
        for j, (sid2, sname2, slng2, slat2) in enumerate(subway_stops):
            if i == j:
                continue
            d = haversine(slng1, slat1, slng2, slat2)
            if d < best_d:
                best_d = d
                best_sid = sid2
                best_name = sname2

        if best_sid:
            a, b = (min(sid1, best_sid), max(sid1, best_sid))
            if (a, b) not in existing:
                crowd = round(random.uniform(0.4, 0.9), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(best_d, 2), crowd, "地铁"),
                )
                existing.add((a, b))
                new_edges += 1
                print(f"    地铁线路(补): {sname1} <-> {best_name} ({best_d:.0f}m)")

    conn.commit()
    print(f"  新增 {new_edges} 条地铁线路边")


def step4_ensure_station_connections(conn):
    """确保每个站点都有步行边连接到附近的普通节点（步行可达）"""
    cur = conn.cursor()

    # 获取所有站点
    cur.execute("SELECT id, name, type, lng, lat FROM nodes WHERE type IN ('公交站', '地铁站')")
    stations = cur.fetchall()

    # 获取普通节点
    cur.execute("SELECT id, name, type, lng, lat FROM nodes WHERE type NOT IN ('公交站', '地铁站')")
    regular_nodes = cur.fetchall()

    # 已有边
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    existing = set()
    for src, tgt in cur.fetchall():
        existing.add((min(src, tgt), max(src, tgt)))

    new_edges = 0
    random.seed(44)

    for sid, sname, stype, slng, slat in stations:
        # 检查该站是否已经有连接
        cur.execute("""
            SELECT COUNT(*) FROM edges
            WHERE source_node_id = ? OR target_node_id = ?
        """, (sid, sid))
        conn_count = cur.fetchone()[0]

        if conn_count >= 3:
            # 已经有足够连接，跳过
            continue

        # 找最近的普通节点
        dists = []
        for nid, nname, ntype, nlng, nlat in regular_nodes:
            d = haversine(slng, slat, nlng, nlat)
            if 0 < d < 500:
                dists.append((d, nid, nname))

        dists.sort()

        # 连接最近的 3 个
        for d, nid, nname in dists[:3]:
            a, b = (min(sid, nid), max(sid, nid))
            if (a, b) not in existing:
                vehicles = ["步行"]
                if d >= 50:
                    vehicles.append("自行车")
                if d >= 200:
                    vehicles.append("电瓶车")

                crowd = round(random.uniform(0.3, 0.7), 2)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, ",".join(vehicles)),
                )
                existing.add((a, b))
                new_edges += 1

    conn.commit()
    print(f"  补充 {new_edges} 条站点步行连接边")


def print_stats(conn):
    """打印最终统计"""
    cur = conn.cursor()

    cur.execute('SELECT COUNT(*) FROM edges')
    total = cur.fetchone()[0]

    print(f"\n  交通工具分布:")
    cur.execute('SELECT vehicles, COUNT(*) as cnt FROM edges GROUP BY vehicles ORDER BY cnt DESC')
    for v, c in cur.fetchall():
        pct = c / total * 100
        print(f"    {v}: {c} 条 ({pct:.1f}%)")

    print(f"\n  各交通工具覆盖:")
    for v in ["步行", "自行车", "电瓶车", "公交", "地铁", "出租车"]:
        cur.execute('SELECT COUNT(*) FROM edges WHERE vehicles = ?', (v,))
        exact = cur.fetchone()[0]
        cur.execute('SELECT COUNT(*) FROM edges WHERE vehicles LIKE ?', (f'%{v}%',))
        total_v = cur.fetchone()[0]
        print(f"    {v}: 独占 {exact} 条, 含该工具 {total_v} 条")

    # 公交线路
    cur.execute("""
        SELECT n1.name, n2.name, e.distance_meters
        FROM edges e
        JOIN nodes n1 ON e.source_node_id = n1.id
        JOIN nodes n2 ON e.target_node_id = n2.id
        WHERE e.vehicles = '公交'
    """)
    bus_routes = cur.fetchall()
    print(f"\n  公交线路 ({len(bus_routes)} 条):")
    for n1, n2, d in bus_routes:
        print(f"    {n1} <-> {n2} ({d:.0f}m)")

    # 地铁线路
    cur.execute("""
        SELECT n1.name, n2.name, e.distance_meters
        FROM edges e
        JOIN nodes n1 ON e.source_node_id = n1.id
        JOIN nodes n2 ON e.target_node_id = n2.id
        WHERE e.vehicles = '地铁'
    """)
    subway_routes = cur.fetchall()
    print(f"\n  地铁线路 ({len(subway_routes)} 条):")
    for n1, n2, d in subway_routes:
        print(f"    {n1} <-> {n2} ({d:.0f}m)")

    print(f"\n  边总数: {total}")


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    print("=" * 60)
    print("  修正公交/地铁模型")
    print("=" * 60)

    print(f"\n--- 第一步：从普通边移除公交/地铁 ---")
    step1_remove_transit_from_regular_edges(conn)

    print(f"\n--- 第二步：建立公交线路（公交站之间） ---")
    step2_create_bus_routes(conn)

    print(f"\n--- 第三步：建立地铁线路（地铁站之间） ---")
    step3_create_subway_routes(conn)

    print(f"\n--- 第四步：确保站点有步行连接 ---")
    step4_ensure_station_connections(conn)

    print(f"\n--- 最终统计 ---")
    print_stats(conn)

    conn.close()
    print("\n完成！")


if __name__ == "__main__":
    main()
