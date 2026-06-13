#!/usr/bin/env python3
"""
enrich_data.py
丰富节点数据：修分类 + 增加新类型 + 补充节点 + 生成边。
在现有 travel_system.db 上增量操作，不影响 users/diaries/foods 表。
"""

import sqlite3
import math
import random
import heapq
from collections import defaultdict

DB_PATH = "travel_system.db"

# ==================== 第一步：修分类 ====================

# 关键词 -> 正确类型 的映射规则（按优先级排列）
RECLASSIFY_RULES = [
    # 娱乐类（从"超市"、"体育馆"等错分的）
    ("网吧", "娱乐"), ("网咖", "娱乐"), ("电竞", "娱乐"),
    ("KTV", "娱乐"), ("ktv", "娱乐"), ("量贩", "娱乐"),
    ("棋牌", "娱乐"), ("桌游", "娱乐"), ("电玩", "娱乐"),
    ("游戏", "娱乐"), ("游艺", "娱乐"), ("酒吧", "娱乐"),
    ("台球", "娱乐"), ("剧本杀", "娱乐"), ("密室", "娱乐"),
    ("影院", "娱乐"), ("电影院", "娱乐"), ("影城", "娱乐"),
    ("足浴", "娱乐"), ("按摩", "娱乐"), ("SPA", "娱乐"),
    ("迪厅", "娱乐"), ("夜店", "娱乐"), ("俱乐部", "娱乐"),
    ("派对", "娱乐"), ("轰趴", "娱乐"),

    # 甜品店（从"餐厅"错分的蛋糕店、烘焙店）
    ("蛋糕", "甜品店"), ("烘焙", "甜品店"), ("糕点", "甜品店"),
    ("甜品", "甜品店"), ("面包", "甜品店"), ("泡芙", "甜品店"),
    ("冰淇淋", "甜品店"), ("奶茶", "甜品店"), ("茶饮", "甜品店"),
    ("果茶", "甜品店"), ("甜点", "甜品店"), ("饼干", "甜品店"),

    # 医院/诊所（从"生活服务"等错分的）
    ("医院", "医院"), ("诊所", "医院"), ("卫生院", "医院"),
    ("卫生室", "医院"), ("口腔", "医院"), ("牙科", "医院"),

    # 景点/公园
    ("公园", "景点"), ("景区", "景点"), ("花园", "景点"),
    ("广场", "景点"), ("纪念馆", "景点"), ("博物馆", "景点"),
    ("遗址", "景点"), ("古迹", "景点"), ("陵园", "景点"),

    # 运动场（真正的运动设施）
    ("篮球场", "运动场"), ("足球场", "运动场"), ("网球场", "运动场"),
    ("田径场", "运动场"), ("游泳池", "运动场"), ("游泳馆", "运动场"),
    ("羽毛球", "运动场"), ("乒乓球", "运动场"), ("健身房", "运动场"),

    # 图书馆
    ("图书馆", "图书馆"), ("书城", "图书馆"), ("书店", "图书馆"),
    ("书屋", "图书馆"), ("阅览室", "图书馆"),

    # 农场/苗圃 → 其他
    ("农场", "其他"), ("苗圃", "其他"), ("菜园", "其他"),
    ("农庄", "其他"), ("基地", "其他"),
]


def reclassify_nodes(conn):
    """根据节点名称重新分类"""
    cur = conn.cursor()
    cur.execute("SELECT id, name, type FROM nodes")
    all_nodes = cur.fetchall()

    changed = 0
    changes_log = []

    for nid, name, old_type in all_nodes:
        new_type = None
        for keyword, target_type in RECLASSIFY_RULES:
            if keyword in name:
                new_type = target_type
                break

        if new_type and new_type != old_type:
            cur.execute("UPDATE nodes SET type = ? WHERE id = ?", (new_type, nid))
            changes_log.append((nid, name, old_type, new_type))
            changed += 1

    conn.commit()

    print(f"  重新分类了 {changed} 个节点")
    # 按旧类型分组显示
    by_old_type = defaultdict(list)
    for nid, name, old_t, new_t in changes_log:
        by_old_type[old_t].append((nid, name, new_t))

    for old_t, items in sorted(by_old_type.items()):
        print(f"    从 [{old_t}] 移出 {len(items)} 个:")
        for nid, name, new_t in items[:5]:
            print(f"      {name} -> {new_t}")
        if len(items) > 5:
            print(f"      ... 还有 {len(items) - 5} 个")

    return changed


# ==================== 第二步：补充新节点 ====================

# 沙河大学城区域真实坐标（约 116.26~116.31, 40.14~40.17）
CENTER_LNG, CENTER_LAT = 116.28, 40.16

NEW_NODES = [
    # ===== 景点/公园 =====
    ("沙河水库", "景点", 116.295, 40.172),
    ("百善公园", "景点", 116.270, 40.155),
    ("沙河湿地公园", "景点", 116.300, 40.168),
    ("昌平新城滨河森林公园", "景点", 116.285, 40.175),
    ("大运河源头遗址公园", "景点", 116.265, 40.148),
    ("蟒山国家森林公园", "景点", 116.290, 40.180),
    ("十三陵水库景区", "景点", 116.275, 40.185),
    ("居庸关长城", "景点", 116.260, 40.190),
    ("银山塔林", "景点", 116.305, 40.155),
    ("明十三陵", "景点", 116.250, 40.175),

    # ===== 运动场 =====
    ("北邮沙河校区田径场", "运动场", 116.281, 40.161),
    ("北邮沙河校区篮球场", "运动场", 116.282, 40.160),
    ("北邮沙河校区网球场", "运动场", 116.283, 40.162),
    ("北航沙河校区足球场", "运动场", 116.288, 40.163),
    ("北航沙河校区游泳馆", "运动场", 116.289, 40.164),
    ("中央财经大学田径场", "运动场", 116.275, 40.158),
    ("外交学院运动场", "运动场", 116.270, 40.156),
    ("北师大沙河校区体育馆", "运动场", 116.278, 40.165),

    # ===== 图书馆 =====
    ("北邮沙河校区图书馆", "图书馆", 116.280, 40.162),
    ("北航沙河校区图书馆", "图书馆", 116.287, 40.163),
    ("中央财经大学图书馆", "图书馆", 116.276, 40.159),
    ("外交学院图书馆", "图书馆", 116.271, 40.157),
    ("北师大沙河校区图书馆", "图书馆", 116.279, 40.166),
    ("中国矿业大学图书馆", "图书馆", 116.268, 40.154),
    ("昌平区图书馆沙河分馆", "图书馆", 116.285, 40.155),
    ("新华书店沙河店", "图书馆", 116.290, 40.152),

    # ===== 医院 =====
    ("沙河医院", "医院", 116.285, 40.150),
    ("昌平区中医医院", "医院", 116.275, 40.145),
    ("北邮沙河校区校医院", "医院", 116.281, 40.163),
    ("沙河社区卫生服务中心", "医院", 116.288, 40.148),
    ("北京积水潭医院回龙观院区", "医院", 116.300, 40.140),
    ("昌平区妇幼保健院", "医院", 116.270, 40.142),

    # ===== 娱乐 =====
    ("万达影城沙河玖耀里店", "娱乐", 116.292, 40.153),
    ("CGV影城沙河店", "娱乐", 116.288, 40.155),
    ("星聚会KTV沙河店", "娱乐", 116.291, 40.154),
    ("好乐迪KTV沙河店", "娱乐", 116.286, 40.152),
    ("网鱼网咖沙河大学城店", "娱乐", 116.289, 40.156),
    ("杰拉网咖沙河店", "娱乐", 116.293, 40.151),
    ("密室逃脱沙河店", "娱乐", 116.290, 40.157),
    ("剧本杀沙河大学城店", "娱乐", 116.287, 40.154),
    ("台球俱乐部沙河店", "娱乐", 116.294, 40.152),
    ("沙河高教园体育公园", "运动场", 116.283, 40.158),

    # ===== 甜品店 =====
    ("蜜雪冰城北邮店", "甜品店", 116.282, 40.161),
    ("茶百道沙河大学城店", "甜品店", 116.290, 40.153),
    ("古茗沙河玖耀里店", "甜品店", 116.291, 40.154),
    ("沪上阿姨沙河店", "甜品店", 116.288, 40.155),
    ("书亦烧仙草沙河店", "甜品店", 116.286, 40.152),
    ("甜啦啦沙河大学城店", "甜品店", 116.284, 40.156),
    ("益禾堂沙河店", "甜品店", 116.292, 40.151),
    ("一点点沙河玖耀里店", "甜品店", 116.289, 40.157),
    ("哈根达斯沙河店", "甜品店", 116.295, 40.150),
    ("满记甜品沙河店", "甜品店", 116.287, 40.158),

    # ===== 教学楼（北邮沙河具体楼） =====
    ("北邮沙河校区S1教学楼", "教学楼", 116.279, 40.163),
    ("北邮沙河校区S2教学楼", "教学楼", 116.280, 40.164),
    ("北邮沙河校区实验楼", "教学楼", 116.281, 40.165),
    ("北邮沙河校区行政楼", "教学楼", 116.278, 40.162),
    ("北邮沙河校区学生活动中心", "教学楼", 116.282, 40.163),

    # ===== 餐厅（补充更多真实餐饮） =====
    ("肯德基沙河玖耀里店", "餐厅", 116.291, 40.153),
    ("麦当劳沙河地铁站店", "餐厅", 116.286, 40.150),
    ("海底捞沙河玖耀里店", "餐厅", 116.292, 40.154),
    ("西贝莜面村沙河店", "餐厅", 116.290, 40.152),
    ("必胜客沙河玖耀里店", "餐厅", 116.293, 40.151),
    ("呷哺呷哺沙河店", "餐厅", 116.288, 40.155),
    ("吉野家沙河玖耀里店", "餐厅", 116.289, 40.156),
    ("庆丰包子铺沙河店", "餐厅", 116.285, 40.154),
    ("老乡鸡沙河玖耀里店", "餐厅", 116.291, 40.152),
    ("兰州拉面沙河大学城店", "餐厅", 116.284, 40.157),
    ("黄焖鸡米饭沙河店", "餐厅", 116.287, 40.153),
    ("张亮麻辣烫沙河店", "餐厅", 116.286, 40.155),
    ("沙县小吃沙河店", "餐厅", 116.283, 40.156),
    ("正新鸡排沙河店", "餐厅", 116.290, 40.151),
    ("绝味鸭脖沙河店", "餐厅", 116.288, 40.154),

    # ===== 宿舍（补充） =====
    ("北邮沙河校区学六公寓", "宿舍", 116.280, 40.160),
    ("北邮沙河校区学七公寓", "宿舍", 116.281, 40.159),
    ("北邮沙河校区博士公寓", "宿舍", 116.279, 40.161),

    # ===== 公交站（补充） =====
    ("高教园南街东口站", "公交站", 116.290, 40.158),
    ("沙河地铁站", "公交站", 116.285, 40.150),
    ("丰善家园站", "公交站", 116.282, 40.155),

    # ===== 超市（补充真实超市，替换掉错分的） =====
    ("永辉超市沙河店", "超市", 116.288, 40.152),
    ("物美超市沙河大学城店", "超市", 116.290, 40.154),
    ("盒马鲜生沙河店", "超市", 116.292, 40.151),

    # ===== 其他服务 =====
    ("中国移动沙河营业厅", "生活服务", 116.286, 40.153),
    ("中国联通沙河营业厅", "生活服务", 116.288, 40.155),
    ("中国电信沙河营业厅", "生活服务", 116.284, 40.152),
    ("打印复印店北邮店", "生活服务", 116.281, 40.161),
    ("眼镜直通车沙河店", "生活服务", 116.289, 40.154),
]


def haversine(lng1, lat1, lng2, lat2):
    """计算两点间的物理距离（米）"""
    R = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


VEHICLE_OPTIONS = [
    "步行",
    "步行,自行车",
    "步行,自行车",
    "步行,自行车",
    "步行,电瓶车",
    "步行,自行车,电瓶车",
    "步行,自行车",
    "步行",
]


def insert_new_nodes(conn):
    """插入新节点"""
    cur = conn.cursor()

    # 检查是否已存在同名节点
    cur.execute("SELECT name FROM nodes")
    existing_names = set(r[0] for r in cur.fetchall())

    inserted = 0
    skipped = 0
    new_node_ids = []

    for name, ntype, lng, lat in NEW_NODES:
        if name in existing_names:
            skipped += 1
            # 获取已有节点的 ID
            cur.execute("SELECT id FROM nodes WHERE name = ?", (name,))
            row = cur.fetchone()
            if row:
                new_node_ids.append(row[0])
            continue

        cur.execute(
            "INSERT INTO nodes (name, type, lng, lat) VALUES (?, ?, ?, ?)",
            (name, ntype, lng, lat),
        )
        new_node_ids.append(cur.lastrowid)
        existing_names.add(name)
        inserted += 1

    conn.commit()
    print(f"  新增 {inserted} 个节点，跳过 {skipped} 个已存在节点")
    return new_node_ids


def generate_edges_for_new_nodes(conn, new_node_ids):
    """为新节点生成边：连接到最近的已有节点"""
    cur = conn.cursor()

    # 获取所有节点
    cur.execute("SELECT id, name, type, lng, lat FROM nodes")
    all_nodes = cur.fetchall()
    node_map = {nid: (name, ntype, lng, lat) for nid, name, ntype, lng, lat in all_nodes}

    # 已有的边集合
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    existing_edges = set()
    for src, tgt in cur.fetchall():
        key = (min(src, tgt), max(src, tgt))
        existing_edges.add(key)

    new_edges = 0
    random.seed(42)

    for nid in new_node_ids:
        if nid not in node_map:
            continue
        name, ntype, lng, lat = node_map[nid]

        # 找到距离最近的 3-5 个其他节点
        dists = []
        for other_id, (other_name, other_type, other_lng, other_lat) in node_map.items():
            if other_id == nid:
                continue
            d = haversine(lng, lat, other_lng, other_lat)
            if d < 2000:  # 2km 以内
                dists.append((d, other_id))

        dists.sort()
        # 连接最近的 3-5 个
        k = min(random.randint(3, 5), len(dists))
        for i in range(k):
            d, other_id = dists[i]
            a, b = (min(nid, other_id), max(nid, other_id))
            if (a, b) not in existing_edges:
                crowd = round(random.uniform(0.2, 1.0), 2)
                vehicle = random.choice(VEHICLE_OPTIONS)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(d, 2), crowd, vehicle),
                )
                existing_edges.add((a, b))
                new_edges += 1

    conn.commit()
    print(f"  新增 {new_edges} 条边")
    return new_edges


def check_and_fix_connectivity(conn):
    """检查图连通性，修复孤立节点"""
    cur = conn.cursor()
    cur.execute("SELECT id FROM nodes ORDER BY id")
    all_ids = [r[0] for r in cur.fetchall()]
    n = len(all_ids)
    id_to_idx = {nid: i for i, nid in enumerate(all_ids)}

    # 构建邻接表
    adj = [[] for _ in range(n)]
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    for src, tgt in cur.fetchall():
        if src in id_to_idx and tgt in id_to_idx:
            i, j = id_to_idx[src], id_to_idx[tgt]
            adj[i].append(j)
            adj[j].append(i)

    # BFS 找连通分量
    visited = [False] * n
    components = []
    for start in range(n):
        if visited[start]:
            continue
        comp = []
        queue = [start]
        visited[start] = True
        while queue:
            v = queue.pop(0)
            comp.append(v)
            for u in adj[v]:
                if not visited[u]:
                    visited[u] = True
                    queue.append(u)
        components.append(comp)

    if len(components) <= 1:
        print(f"  图连通性检查: 全图连通 [OK] ({n} 个节点)")
        return

    print(f"  图连通性检查: 发现 {len(components)} 个连通分量")
    # 将小分量连接到最大分量
    main_comp = max(components, key=len)
    main_ids = [all_ids[i] for i in main_comp]

    # 获取主分量节点的坐标
    cur.execute("SELECT id, lng, lat FROM nodes")
    coord_map = {nid: (lng, lat) for nid, lng, lat in cur.fetchall()}

    existing_edges = set()
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    for src, tgt in cur.fetchall():
        existing_edges.add((min(src, tgt), max(src, tgt)))

    fixed = 0
    for comp in components:
        if comp == main_comp:
            continue
        comp_ids = [all_ids[i] for i in comp]
        # 找该分量中离主分量最近的节点对
        best_dist = float("inf")
        best_pair = None
        for cid in comp_ids:
            if cid not in coord_map:
                continue
            clng, clat = coord_map[cid]
            for mid in main_ids:
                if mid not in coord_map:
                    continue
                mlng, mlat = coord_map[mid]
                d = haversine(clng, clat, mlng, mlat)
                if d < best_dist:
                    best_dist = d
                    best_pair = (cid, mid)

        if best_pair:
            a, b = (min(best_pair), max(best_pair))
            if (a, b) not in existing_edges:
                crowd = round(random.uniform(0.3, 1.0), 2)
                vehicle = random.choice(VEHICLE_OPTIONS)
                cur.execute(
                    "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (a, b, round(best_dist, 2), crowd, vehicle),
                )
                existing_edges.add((a, b))
                fixed += 1

    conn.commit()
    print(f"  修复了 {fixed} 个孤立分量")


def print_final_stats(conn):
    """打印最终统计"""
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM nodes")
    node_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM edges")
    edge_count = cur.fetchone()[0]

    print(f"\n  节点总数: {node_count}")
    print(f"  边总数: {edge_count}")

    print(f"\n  节点类型分布:")
    cur.execute("SELECT type, COUNT(*) FROM nodes GROUP BY type ORDER BY COUNT(*) DESC")
    for t, c in cur.fetchall():
        print(f"    {t}: {c}")

    # 检查要求
    print(f"\n  === 课程要求检查 ===")
    cur.execute("SELECT COUNT(*) FROM nodes")
    total = cur.fetchone()[0]
    print(f"  节点总数 {total} >= 200: {'OK' if total >= 200 else 'FAIL'}")

    cur.execute("SELECT COUNT(DISTINCT type) FROM nodes")
    type_count = cur.fetchone()[0]
    print(f"  节点类型数 {type_count} 种")

    building_types = ("教学楼", "宿舍", "体育馆")
    placeholders = ",".join("?" * len(building_types))
    cur.execute(f"SELECT COUNT(*) FROM nodes WHERE type IN ({placeholders})", building_types)
    building_count = cur.fetchone()[0]
    print(f"  建筑物数 {building_count} >= 20: {'OK' if building_count >= 20 else 'FAIL'}")

    exclude_types = ("教学楼", "宿舍", "体育馆")
    exclude_placeholders = ",".join("?" * len(exclude_types))
    cur.execute(f"SELECT COUNT(*) FROM nodes WHERE type NOT IN ({exclude_placeholders})", exclude_types)
    facility_count = cur.fetchone()[0]
    cur.execute(f"SELECT COUNT(DISTINCT type) FROM nodes WHERE type NOT IN ({exclude_placeholders})", exclude_types)
    facility_types = cur.fetchone()[0]
    print(f"  服务设施种类 {facility_types} >= 10: {'OK' if facility_types >= 10 else 'FAIL'}")
    print(f"  服务设施总数 {facility_count} >= 50: {'OK' if facility_count >= 50 else 'FAIL'}")

    cur.execute("SELECT COUNT(*) FROM edges")
    edge_total = cur.fetchone()[0]
    print(f"  边数 {edge_total} >= 200: {'OK' if edge_total >= 200 else 'FAIL'}")


# ==================== 主流程 ====================

def main():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    print("=" * 60)
    print("  丰富节点数据")
    print("=" * 60)

    # 第一步：修分类
    print(f"\n--- 第一步：修正节点分类 ---")
    reclassify_nodes(conn)

    # 第二步：补充新节点
    print(f"\n--- 第二步：补充新节点 ---")
    new_node_ids = insert_new_nodes(conn)

    # 第三步：为新节点生成边
    print(f"\n--- 第三步：为新节点生成边 ---")
    generate_edges_for_new_nodes(conn, new_node_ids)

    # 第四步：检查连通性
    print(f"\n--- 第四步：检查图连通性 ---")
    check_and_fix_connectivity(conn)

    # 最终统计
    print(f"\n{'=' * 60}")
    print("  最终统计")
    print(f"{'=' * 60}")
    print_final_stats(conn)

    conn.close()
    print("\n完成！")


if __name__ == "__main__":
    main()
