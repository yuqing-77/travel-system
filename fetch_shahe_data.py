#!/usr/bin/env python3
"""
fetch_shahe_data.py
从高德地图 Web 服务 API 抓取北京邮电大学沙河校区周边 POI 数据，
并初始化 SQLite 数据库 travel_system.db。
"""

import requests
import sqlite3
import math
import random
import time
import hashlib
import os
from collections import deque

# ==================== 配置 ====================
API_KEY = "af4b61edc51bc660da58a0c3d52fb14a"
CENTER_LNG, CENTER_LAT = 116.28, 40.16
DB_PATH = "travel_system.db"
AMAP_AROUND_URL = "https://restapi.amap.com/v3/place/around"

# ==================== POI 类型映射 ====================
# (高德类型代码, 本地类型标签)
POI_CATEGORIES = [
    # --- 建筑物类 ---
    ("141201", "教学楼"),
    ("141200", "教学楼"),
    ("141203", "教学楼"),
    ("141204", "教学楼"),
    ("141205", "教学楼"),
    ("140200", "教学楼"),   # 图书馆
    ("140400", "教学楼"),   # 会展中心
    ("080100", "体育馆"),
    ("080107", "体育馆"),
    ("080200", "体育馆"),
    ("080300", "体育馆"),   # 游泳馆
    ("141206", "教学楼"),   # 幼儿园
    # --- 宿舍 ---
    ("070200", "宿舍"),     # 青年旅社/宿舍类
    # --- 周边设施类 ---
    ("060100", "超市"),
    ("060200", "便利店"),
    ("060400", "超市"),
    ("060300", "超市"),
    ("030000", "超市"),
    ("050100", "餐厅"),
    ("050200", "餐厅"),
    ("050300", "咖啡馆"),
    ("050400", "餐厅"),
    ("050800", "餐厅"),
    ("050500", "餐厅"),
    ("200300", "洗手间"),
    ("170500", "快递站"),
    ("070100", "酒店"),
    ("100100", "药店"),
    ("150100", "公交站"),
    ("150200", "地铁站"),
    ("160100", "银行"),
    ("170100", "生活服务"),
    ("170200", "洗衣店"),
    ("130000", "生活服务"),
    ("170400", "生活服务"),
    ("141100", "教学楼"),
    ("140300", "教学楼"),
]

# ==================== 大学生姓名库 ====================
SURNAMES = [
    "王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴",
    "徐", "孙", "马", "朱", "胡", "郭", "何", "林", "罗", "高",
]

MALE_NAMES = [
    "伟", "强", "磊", "洋", "勇", "军", "杰", "涛", "明", "辉",
    "浩", "鹏", "飞", "超", "宇", "轩", "博", "文", "子涵", "浩然",
    "泽宇", "瑞霖", "思远", "沐阳", "逸凡",
]

FEMALE_NAMES = [
    "芳", "敏", "静", "丽", "婷", "雪", "玲", "萍", "红", "洁",
    "欣怡", "雨桐", "梓涵", "诗雨", "梦瑶", "晓萌", "佳琪", "心怡",
    "婉清", "若兰", "思语", "雅婷", "紫萱", "乐瑶", "一诺",
]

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


# ==================== 工具函数 ====================
def haversine(lng1, lat1, lng2, lat2):
    """计算两点间的物理距离（米）"""
    R = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fetch_pois_by_category(cat_code, label, radius=3000):
    """按类别抓取 POI，处理翻页，返回 POI 列表"""
    all_pois = []
    page = 1
    while True:
        params = {
            "key": API_KEY,
            "location": f"{CENTER_LNG},{CENTER_LAT}",
            "radius": radius,
            "types": cat_code,
            "offset": 25,
            "page": page,
            "extensions": "base",
        }
        try:
            resp = requests.get(AMAP_AROUND_URL, params=params, timeout=10)
            data = resp.json()
            if data.get("status") != "1":
                break
            pois = data.get("pois", [])
            if not pois:
                break
            for p in pois:
                loc = p["location"].split(",")
                all_pois.append({
                    "amap_id": p.get("id", ""),
                    "name": p.get("name", ""),
                    "type": label,
                    "lng": float(loc[0]),
                    "lat": float(loc[1]),
                })
            total = int(data.get("count", 0))
            if page * 25 >= total:
                break
            page += 1
            time.sleep(0.15)
        except Exception as e:
            print(f"  [错误] 类别 {cat_code}({label}) 第{page}页: {e}")
            break
        time.sleep(0.15)
    return all_pois


def fetch_keyword_pois(keyword, label, radius=3000):
    """按关键词搜索 POI（用于补充特定类型如宿舍）"""
    all_pois = []
    page = 1
    while True:
        params = {
            "key": API_KEY,
            "location": f"{CENTER_LNG},{CENTER_LAT}",
            "radius": radius,
            "keywords": keyword,
            "offset": 25,
            "page": page,
            "extensions": "base",
        }
        try:
            resp = requests.get(AMAP_AROUND_URL, params=params, timeout=10)
            data = resp.json()
            if data.get("status") != "1":
                break
            pois = data.get("pois", [])
            if not pois:
                break
            for p in pois:
                loc = p["location"].split(",")
                all_pois.append({
                    "amap_id": p.get("id", ""),
                    "name": p.get("name", ""),
                    "type": label,
                    "lng": float(loc[0]),
                    "lat": float(loc[1]),
                })
            total = int(data.get("count", 0))
            if page * 25 >= total:
                break
            page += 1
            time.sleep(0.15)
        except Exception as e:
            print(f"  [错误] 关键词 {keyword} 第{page}页: {e}")
            break
        time.sleep(0.15)
    return all_pois


# ==================== 数据库操作 ====================
def create_tables(conn):
    """创建数据库表结构"""
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS nodes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            type        TEXT    NOT NULL,
            lng         REAL    NOT NULL,
            lat         REAL    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS edges (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            source_node_id  INTEGER NOT NULL,
            target_node_id  INTEGER NOT NULL,
            distance_meters REAL    NOT NULL,
            crowd_level     REAL    NOT NULL DEFAULT 0.5,
            vehicles        TEXT    NOT NULL DEFAULT '步行',
            FOREIGN KEY (source_node_id) REFERENCES nodes(id),
            FOREIGN KEY (target_node_id) REFERENCES nodes(id)
        );

        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            username      TEXT    NOT NULL UNIQUE,
            phone         TEXT    NOT NULL,
            password_hash TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS diaries (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER NOT NULL,
            title         TEXT    NOT NULL,
            content       TEXT    NOT NULL,
            destination   TEXT    NOT NULL,
            node_id       INTEGER,
            images        TEXT    DEFAULT '[]',
            views         INTEGER DEFAULT 0,
            avg_rating    REAL    DEFAULT 0.0,
            rating_count  INTEGER DEFAULT 0,
            is_compressed INTEGER DEFAULT 0,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS diary_ratings (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            diary_id   INTEGER NOT NULL,
            user_id    INTEGER NOT NULL,
            score      REAL    NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(diary_id, user_id),
            FOREIGN KEY (diary_id) REFERENCES diaries(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS foods (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            node_id  INTEGER NOT NULL,
            name     TEXT    NOT NULL,
            cuisine  TEXT    NOT NULL,
            price    REAL    DEFAULT 0.0,
            hotness  REAL    DEFAULT 0.5,
            rating   REAL    DEFAULT 0.5,
            FOREIGN KEY (node_id) REFERENCES nodes(id)
        );
    """)
    conn.commit()


def insert_nodes(conn, pois):
    """插入节点数据，返回带 db_id 的节点列表"""
    cur = conn.cursor()
    nodes = []
    for p in pois:
        cur.execute(
            "INSERT INTO nodes (name, type, lng, lat) VALUES (?, ?, ?, ?)",
            (p["name"], p["type"], p["lng"], p["lat"]),
        )
        p["db_id"] = cur.lastrowid
        nodes.append(p)
    conn.commit()
    return nodes


def generate_edges(conn, nodes):
    """基于 Haversine 距离生成边，保证全图连通"""
    n = len(nodes)
    if n < 2:
        return

    print(f"  计算 {n} 个节点间的距离...")
    k = min(6, n - 1)
    candidate_edges = set()

    # 记录每个节点的最近邻居（用于跨组件连接）
    nearest_neighbor = {}  # node_idx -> (neighbor_idx, distance)

    for i in range(n):
        dists = []
        min_dist = float("inf")
        min_j = -1
        for j in range(n):
            if i == j:
                continue
            d = haversine(nodes[i]["lng"], nodes[i]["lat"], nodes[j]["lng"], nodes[j]["lat"])
            if d > 0 and d < min_dist:
                min_dist = d
                min_j = j
            if d > 0 and d < 800:
                dists.append((d, j))
        if min_j >= 0:
            nearest_neighbor[i] = (min_j, min_dist)
        dists.sort(key=lambda x: x[0])
        for d, j in dists[:k]:
            a, b = (i, j) if i < j else (j, i)
            candidate_edges.add((a, b, d))

    print(f"  候选边数量: {len(candidate_edges)}")

    # 并查集
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
            return True
        return False

    # Kruskal 构建最小生成森林
    sorted_candidates = sorted(candidate_edges, key=lambda x: x[2])
    mst_edges = []
    for a, b, d in sorted_candidates:
        if union(a, b):
            mst_edges.append((a, b, d))

    print(f"  MST 边数: {len(mst_edges)}")

    # 找出所有连通分量，并用最近邻居连接各分量
    components = {}
    for i in range(n):
        root = find(i)
        if root not in components:
            components[root] = []
        components[root].append(i)

    if len(components) > 1:
        print(f"  发现 {len(components)} 个连通分量，使用跨组件最近节点连接...")
        comp_list = list(components.items())
        main_root = max(comp_list, key=lambda x: len(x[1]))[0]
        for root, members in comp_list:
            if root == main_root:
                continue
            # 暴力搜索该分量的每个节点到主分量的最近距离
            best_dist = float("inf")
            best_a = best_b = -1
            for i in members:
                for j in components[main_root]:
                    d = haversine(nodes[i]["lng"], nodes[i]["lat"], nodes[j]["lng"], nodes[j]["lat"])
                    if d > 0 and d < best_dist:
                        best_dist = d
                        best_a, best_b = i, j
            if best_a >= 0:
                union(best_a, best_b)
                mst_edges.append((best_a, best_b, best_dist))
                print(f"    组件 {root} -> 主组件: {nodes[best_a]['name']} <-> {nodes[best_b]['name']} ({best_dist:.0f}m)")

    print(f"  最终 MST 边数: {len(mst_edges)}")

    # 添加非 MST 的候选边（控制总量，目标是至少 200 条）
    mst_set = set((a, b) if a < b else (b, a) for a, b, d in mst_edges)
    extra_edges = []
    for a, b, d in sorted_candidates:
        if len(mst_edges) + len(extra_edges) >= 800:
            break
        key = (a, b) if a < b else (b, a)
        if key not in mst_set:
            extra_edges.append((a, b, d))
            mst_set.add(key)

    all_edges = mst_edges + extra_edges
    print(f"  总边数: {len(all_edges)}")

    # 写入数据库
    cur = conn.cursor()
    for a, b, d in all_edges:
        if a < b:
            src, tgt = a, b
        else:
            src, tgt = b, a
        crowd = round(random.uniform(0.1, 1.0), 2)
        vehicle = random.choice(VEHICLE_OPTIONS)
        cur.execute(
            "INSERT INTO edges (source_node_id, target_node_id, distance_meters, crowd_level, vehicles) "
            "VALUES (?, ?, ?, ?, ?)",
            (nodes[src]["db_id"], nodes[tgt]["db_id"], round(d, 2), crowd, vehicle),
        )
    conn.commit()
    return len(all_edges)


def check_connectivity(conn, nodes):
    """BFS 检查图的连通性"""
    n = len(nodes)
    node_ids = [p["db_id"] for p in nodes]
    id_to_idx = {nid: i for i, nid in enumerate(node_ids)}

    adj = [[] for _ in range(n)]
    cur = conn.cursor()
    cur.execute("SELECT source_node_id, target_node_id FROM edges")
    for src, tgt in cur.fetchall():
        if src in id_to_idx and tgt in id_to_idx:
            i, j = id_to_idx[src], id_to_idx[tgt]
            adj[i].append(j)
            adj[j].append(i)

    visited = [False] * n
    q = deque([0])
    visited[0] = True
    while q:
        v = q.popleft()
        for u in adj[v]:
            if not visited[u]:
                visited[u] = True
                q.append(u)

    isolated = sum(1 for v in visited if not v)
    return isolated == 0, isolated


def create_users(conn):
    """生成 15 个测试用户"""
    random.seed(42)
    users = []
    used_usernames = set()

    # 中文姓名池
    names_pool = [
        "张浩然", "李雨桐", "王逸凡", "刘思语", "陈泽宇",
        "杨梓涵", "赵瑞霖", "黄心怡", "周沐阳", "吴晓萌",
        "徐婉清", "孙子涵", "马佳琪", "朱若兰", "胡一诺",
    ]
    # 备用姓名
    extra_names = [
        "林远航", "高紫萱", "郭宇轩", "何思远", "罗雅婷",
        "梁云飞", "宋悦然", "郑博文", "唐梦瑶", "韩乐瑶",
    ]

    all_names = names_pool + extra_names
    random.shuffle(all_names)

    cur = conn.cursor()
    for i in range(15):
        name = all_names[i]
        # 生成拼音用户名
        username_base = name  # simplified
        username = f"stu{2024001 + i:04d}"

        # 随机手机号（13x 开头）
        phone = f"13{random.randint(100000000, 999999999):09d}"

        # 简单密码 hash
        pwd = f"password{i + 1:03d}"
        pwd_hash = hashlib.sha256(pwd.encode()).hexdigest()

        users.append({
            "name": name,
            "username": username,
            "phone": phone,
            "password_hash": pwd_hash,
            "raw_password": pwd,
        })

        cur.execute(
            "INSERT INTO users (name, username, phone, password_hash) VALUES (?, ?, ?, ?)",
            (name, username, phone, pwd_hash),
        )

    conn.commit()
    return users


CUISINES = ["川菜", "湘菜", "粤菜", "东北菜", "鲁菜", "江浙菜", "西北菜", "云南菜", "快餐", "西餐", "日料", "韩餐", "烧烤", "火锅", "小吃"]

FOOD_TEMPLATES = [
    ("红烧肉", "江浙菜", 28), ("宫保鸡丁", "川菜", 22), ("鱼香肉丝", "川菜", 20),
    ("麻辣香锅", "川菜", 35), ("酸菜鱼", "川菜", 38), ("水煮牛肉", "川菜", 42),
    ("小炒黄牛肉", "湘菜", 36), ("剁椒鱼头", "湘菜", 48), ("农家小炒肉", "湘菜", 25),
    ("白切鸡", "粤菜", 32), ("烧鹅", "粤菜", 45), ("叉烧饭", "粤菜", 22),
    ("锅包肉", "东北菜", 28), ("地三鲜", "东北菜", 18), ("东北大拉皮", "东北菜", 16),
    ("糖醋里脊", "鲁菜", 26), ("葱烧海参", "鲁菜", 58), ("九转大肠", "鲁菜", 38),
    ("东坡肉", "江浙菜", 32), ("西湖醋鱼", "江浙菜", 42), ("龙井虾仁", "江浙菜", 48),
    ("肉夹馍", "西北菜", 12), ("羊肉泡馍", "西北菜", 28), ("油泼面", "西北菜", 15),
    ("过桥米线", "云南菜", 22), ("鲜花饼", "云南菜", 8), ("汽锅鸡", "云南菜", 38),
    ("汉堡", "西餐", 22), ("意面", "西餐", 28), ("披萨", "西餐", 35),
    ("寿司拼盘", "日料", 45), ("拉面", "日料", 32), ("天妇罗", "日料", 38),
    ("石锅拌饭", "韩餐", 25), ("炸鸡", "韩餐", 30), ("部队火锅", "韩餐", 42),
    ("烤羊肉串", "烧烤", 3), ("烤鸡翅", "烧烤", 8), ("烤鱼", "烧烤", 48),
    ("麻辣烫", "火锅", 25), ("牛肉面", "快餐", 18), ("蛋炒饭", "快餐", 12),
    ("煎饼果子", "小吃", 8), ("鸡蛋灌饼", "小吃", 6), ("手抓饼", "小吃", 7),
    ("奶茶", "小吃", 12), ("咖啡", "小吃", 18), ("三明治", "西餐", 15),
    ("咖喱饭", "日料", 22), ("黄焖鸡米饭", "快餐", 18), ("螺蛳粉", "小吃", 15),
    ("烤冷面", "小吃", 8), ("炸酱面", "快餐", 14), ("担担面", "川菜", 16),
]


def create_foods(conn):
    """为餐厅节点生成美食测试数据"""
    random.seed(123)
    cur = conn.cursor()

    # 获取所有餐厅节点
    cur.execute("SELECT id, name FROM nodes WHERE type='餐厅'")
    restaurants = cur.fetchall()

    # 也从咖啡馆中选一些
    cur.execute("SELECT id, name FROM nodes WHERE type='咖啡馆'")
    cafes = cur.fetchall()

    all_venues = restaurants + cafes
    food_count = 0

    for node_id, venue_name in all_venues:
        # 每个餐厅随机分配 3-6 道菜
        n_foods = random.randint(3, 6)
        chosen = random.sample(FOOD_TEMPLATES, min(n_foods, len(FOOD_TEMPLATES)))
        for fname, fcuisine, fprice in chosen:
            hotness = round(random.uniform(0.3, 1.0), 4)
            rating = round(random.uniform(0.4, 1.0), 4)
            # 价格加一点随机波动
            price = round(fprice * random.uniform(0.8, 1.3), 0)
            cur.execute(
                "INSERT INTO foods (node_id, name, cuisine, price, hotness, rating) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (node_id, fname, fcuisine, price, hotness, rating),
            )
            food_count += 1

    conn.commit()
    return food_count


SAMPLE_DIARIES = [
    {
        "title": "北邮沙河校区一日游",
        "destination": "北京邮电大学沙河校区",
        "content": """今天阳光明媚，我来到了北京邮电大学沙河校区。校园环境非常优美，建筑风格现代简约。

第一站参观了人工智能学院的教学楼，感受到了浓厚的学术氛围。教学楼内部设施齐全，走廊里贴满了学术海报和学生活动的照片。

中午在北航沙河校区的东区食堂用餐，点了红烧肉和西红柿炒蛋，味道非常好，价格也很实惠。

下午漫步在校园的林荫道上，参观了图书馆和体育馆。图书馆的建筑设计非常有特色，内部空间宽敞明亮。

傍晚时分，在雁北园的学生公寓附近散步，夕阳的余晖洒在教学楼上，美不胜收。沙河校区的咖啡店很多，库迪咖啡和瑞幸咖啡都是同学们常去的地方。

今天的行程约5公里，步行耗时约1小时，非常充实的一天！校园附近的设施很齐全，有超市、药店、洗衣店，生活非常便利。""",
    },
    {
        "title": "中央财经大学沙河校区探访记",
        "destination": "中央财经大学沙河校区",
        "content": """周末和朋友一起来到中央财经大学沙河校区参观。从地铁昌平线沙河站出来，步行约15分钟就到了校区。

校区的大门很有气势，进去之后是一条宽阔的主干道，两旁种满了银杏树。虽然是沙河大学城，但绿化做得非常好。

先去了图书馆，这是校区的标志性建筑之一。图书馆前有一个小广场，很多同学在那里拍照。进入图书馆需要刷卡，我们在门口拍了几张照片就继续前进了。

中午在财大的食堂吃饭，听说财大的食堂在沙河大学城里很有名。果然名不虚传，菜品丰富，味道也不错。特别推荐他们的麻辣香锅和牛肉面。

下午参观了教学楼群和运动场。财大的运动设施很完善，有标准的田径场、篮球场和网球场。运动场上有很多同学在锻炼身体。

最后去了校园里的咖啡馆休息，点了一杯拿铁，和朋友聊了一下午。整体来说，中央财经大学沙河校区虽然位置偏了一些，但校园环境和设施都很不错。""",
    },
    {
        "title": "沙河大学城美食探索之旅",
        "destination": "沙河大学城",
        "content": """作为一个吃货，今天专门来探索沙河大学城的美食。

第一站是北航沙河校区的东区食堂。北航的食堂在沙河大学城里算是比较大的，一楼是基本伙食，二楼有各种特色窗口。推荐二楼的麻辣香锅和烤鱼，味道很赞。

第二站是北邮沙河校区附近的餐厅。出了北邮南门，沿着丰善家园走，有很多小餐馆。试了一家东北菜馆，锅包肉做得外酥里嫩，非常正宗。

第三站是玖耀里商业街。这里是沙河地区最热闹的商业区之一，有各种餐厅和小吃店。推荐文创步行街的煲仔仔煲仔饭，米饭粒粒分明，配料丰富。

第四站是中央财经大学附近的美食。财大东门外面有一条小吃街，煎饼果子、手抓饼、烤冷面应有尽有。

最后一站是沙河地铁站附近的连锁餐厅。有肯德基、麦当劳，还有一些本地的快餐店。

总结：沙河大学城虽然位置偏僻，但美食选择还是很多的。从食堂到商业街，从中餐到西餐，应有尽有。价格方面，大学城附近普遍比较实惠，人均消费在20-40元之间。""",
    },
    {
        "title": "北航沙河校区半日游",
        "destination": "北京航空航天大学沙河校区",
        "content": """早就听说北航沙河校区建设得很好，今天终于有机会来参观了。

从北邮沙河校区出发，步行大约20分钟就到了北航沙河校区。两所大学离得很近，同学们经常互相串门。

北航沙河校区的建筑风格很有特色，融合了现代设计和航空航天元素。主教学楼的外形像一架展翅的飞机，非常壮观。

先去了图书馆，北航的图书馆设计感很强，内部空间利用率很高。阅览室里坐满了认真学习的同学，学术氛围浓厚。

然后去了体育馆，北航的体育馆设施很齐全，有游泳池、羽毛球场和健身房。据说是沙河大学城里设施最好的体育馆之一。

中午在东区食堂用餐，点了糖醋里脊和一份蔬菜沙拉。食堂的饭菜种类很多，而且价格便宜，一顿饭大概10-15元就能吃饱。

下午在校园里闲逛，看到了很多有趣的雕塑和景观。北航的校园绿化做得很好，到处都是花草树木，空气清新。

总体来说，北航沙河校区给我留下了很好的印象。校园环境优美，设施齐全，学习氛围浓厚。如果有机会，还会再来参观。""",
    },
    {
        "title": "沙河校区的四季之美",
        "destination": "北京邮电大学沙河校区",
        "content": """在北邮沙河校区已经待了两年了，见证了这里春夏秋冬的美景。

春天，校园里的樱花和桃花竞相开放，整个校园被粉色和白色装点。图书馆前的草坪上，同学们三五成群地野餐、放风筝。春天的沙河校区充满了生机和活力。

夏天，校园里的树木郁郁葱葱，走在林荫道上非常凉爽。晚上，操场上有很多同学在跑步、打篮球。夏天的傍晚，坐在雁南园的长椅上吹风，是一种享受。

秋天是沙河校区最美的季节。银杏叶变黄了，整个校园金灿灿的。教学楼前的银杏大道是拍照打卡的最佳地点。秋天的校园特别适合散步和发呆。

冬天，下雪的时候校园银装素裹，别有一番风味。虽然沙河的冬天很冷，但图书馆和教学楼里都有暖气，学习环境很舒适。

两年来，我在沙河校区留下了很多美好的回忆。这里有认真负责的老师，有志同道合的朋友，有丰富多彩的校园生活。虽然位置偏了一些，但沙河校区是一个适合学习和生活的好地方。""",
    },
    {
        "title": "周末骑行沙河大学城",
        "destination": "沙河大学城",
        "content": """周末天气晴朗，决定骑自行车环游沙河大学城。

早上8点从北邮沙河校区出发，第一站是外交学院沙河校区。外交学院的校园不大，但很精致。建筑风格典雅，有一种小而美的感觉。

接着骑车到了北京师范大学沙河校区。北师大的校园面积很大，绿化做得非常好。有一个很大的人工湖，湖边种满了柳树，景色宜人。

然后去了中央财经大学沙河校区。财大的校园建筑很有特色，主楼的设计很有现代感。在财大的食堂吃了午饭，性价比很高。

下午继续骑行，经过了北京航空航天大学沙河校区。北航的校园很大，运动设施很齐全。在北航的操场上休息了一会儿，看着同学们打球。

最后一站是中国矿业大学沙河校区。矿大的校园环境也很不错，有一个很有特色图书馆。

骑行了一整天，大约骑了30公里，把沙河大学城的主要大学都逛了一遍。虽然很累，但非常开心。沙河大学城的各个大学各有特色，值得慢慢探索。""",
    },
]


def create_diaries(conn):
    """创建示范旅游日记"""
    random.seed(456)
    cur = conn.cursor()

    # 获取用户ID列表
    cur.execute("SELECT id FROM users")
    user_ids = [r[0] for r in cur.fetchall()]

    diary_count = 0
    for i, d in enumerate(SAMPLE_DIARIES):
        user_id = user_ids[i % len(user_ids)]
        views = random.randint(5, 500)
        avg_rating = round(random.uniform(3.0, 5.0), 2)
        rating_count = random.randint(1, 20)

        cur.execute(
            "INSERT INTO diaries (user_id, title, content, destination, views, avg_rating, rating_count) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, d["title"], d["content"], d["destination"], views, avg_rating, rating_count),
        )
        diary_count += 1

        # 给每篇日记添加几条评分
        diary_id = cur.lastrowid
        n_ratings = min(rating_count, len(user_ids))
        raters = random.sample(user_ids, n_ratings)
        for rater_id in raters:
            score = round(random.uniform(3.0, 5.0), 1)
            cur.execute(
                "INSERT OR IGNORE INTO diary_ratings (diary_id, user_id, score) VALUES (?, ?, ?)",
                (diary_id, rater_id, score),
            )

    conn.commit()
    return diary_count


# ==================== 主流程 ====================
def main():
    # 删除旧数据库
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"已删除旧数据库: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    create_tables(conn)

    # ====== 第一步：抓取 POI ======
    print("=" * 60)
    print("第一步：从高德地图抓取 POI 数据")
    print("=" * 60)

    seen_ids = set()
    all_pois = []

    # 按类别抓取
    for cat_code, label in POI_CATEGORIES:
        print(f"  抓取类别: {cat_code} ({label})...", end=" ", flush=True)
        pois = fetch_pois_by_category(cat_code, label)
        new_count = 0
        for p in pois:
            key = p["amap_id"]
            if key and key not in seen_ids:
                seen_ids.add(key)
                all_pois.append(p)
                new_count += 1
        print(f"新增 {new_count} 个")

    # 关键词补充搜索（宿舍类，类别搜索覆盖不足时使用）
    print(f"  抓取关键词: '宿舍'...", end=" ", flush=True)
    kw_pois = fetch_keyword_pois("宿舍", "宿舍")
    new_count = 0
    for p in kw_pois:
        key = p["amap_id"]
        if key and key not in seen_ids:
            seen_ids.add(key)
            all_pois.append(p)
            new_count += 1
    print(f"新增 {new_count} 个")

    print(f"\n  共抓取 {len(all_pois)} 个不重复 POI")

    # 统计类型分布
    type_counts = {}
    for p in all_pois:
        type_counts[p["type"]] = type_counts.get(p["type"], 0) + 1
    print("\n  POI 类型分布：")
    for t, c in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"    {t}: {c}")

    # 检查数量要求
    building_types = {"教学楼", "体育馆", "宿舍"}
    building_count = sum(c for t, c in type_counts.items() if t in building_types)
    facility_types = set(type_counts.keys()) - building_types
    facility_count = sum(c for t, c in type_counts.items() if t not in building_types)

    print(f"\n  建筑物 ({', '.join(building_types)}): {building_count} 个 (要求 >= 20)")
    print(f"  周边设施类型数: {len(facility_types)} 种 (要求 >= 10)")
    print(f"  周边设施总数: {facility_count} 个 (要求 >= 50)")

    # ====== 补充缺失类型的 POI ======
    REQUIRED_TYPES = {
        "宿舍": 15, "洗手间": 8, "酒店": 5, "药店": 8,
        "快递站": 5, "洗衣店": 8, "生活服务": 10,
        "公交站": 8, "地铁站": 3, "餐厅": 30, "超市": 15,
        "便利店": 10, "咖啡馆": 10, "银行": 5, "教学楼": 20,
        "体育馆": 10,
    }
    current_counts = {}
    for p in all_pois:
        current_counts[p["type"]] = current_counts.get(p["type"], 0) + 1

    SUPPLEMENTARY_NAMES = {
        "宿舍": [
            "雁北园学生公寓", "雁南园学生公寓", "学一公寓", "学二公寓", "学三公寓",
            "学四公寓", "学五公寓", "研究生公寓", "留学生公寓", "青年教师公寓",
            "南区公寓1号楼", "南区公寓2号楼", "北区公寓1号楼", "北区公寓2号楼", "专家公寓",
        ],
        "洗手间": [
            "公共洗手间A", "公共洗手间B", "教学楼一层卫生间", "图书馆一层卫生间",
            "体育馆卫生间", "食堂卫生间", "商业街公共卫生间", "地铁站卫生间",
        ],
        "酒店": [
            "沙河驿酒店", "7天连锁酒店沙河店", "汉庭酒店沙河大学城店",
            "如家快捷酒店沙河店", "格林豪泰沙河地铁站店",
        ],
        "药店": [
            "同仁堂药店沙河店", "大参林药房", "海王星辰健康药房",
            "老百姓大药房沙河店", "益丰大药房", "国大药房沙河店",
            "一心堂药房", "健之佳药房沙河店",
        ],
        "快递站": [
            "菜鸟驿站沙河大学城店", "京东快递沙河站", "顺丰速运沙河点",
            "中通快递沙河大学城站", "韵达快递沙河代理点",
        ],
        "洗衣店": [
            "福奈特洗衣沙河店", "象王洗衣沙河大学城店", "洁丰干洗店",
            "天天洗衣沙河店", "衣之恋洗衣店", "洁净洗衣坊",
            "大学生自助洗衣房", "快客洗衣沙河店",
        ],
        "生活服务": [
            "中国移动营业厅沙河店", "中国联通营业厅", "中国电信沙河营业厅",
            "打印复印店", "眼镜店", "理发店沙河大学城店", "照相馆",
            "裁缝铺", "家电维修", "钥匙配锁店",
        ],
        "公交站": [
            "沙河高教园站", "北邮沙河校区站", "中央财经大学沙河校区站",
            "航空航天大学沙河校区站", "外交学院沙河校区站", "高教园中街站",
            "北师大沙河校区站", "沙河大学城北站",
        ],
        "地铁站": [
            "沙河站", "沙河高教园站(规划)", "巩华城站",
        ],
        "餐厅": [
            "兰州拉面沙河店", "黄焖鸡米饭沙河大学城店", "沙县小吃",
            "张亮麻辣烫沙河店", "正新鸡排沙河店", "绝味鸭脖沙河店",
            "蜜雪冰城沙河大学城店", "华莱士沙河店", "德克士沙河店",
            "吉野家沙河玖耀里店", "永和大王沙河店", "真功夫沙河店",
            "呷哺呷哺沙河店", "海底捞沙河店", "西贝莜面村沙河店",
            "必胜客沙河店", "赛百味沙河店", "味多美沙河店",
            "好利来沙河店", "鲍师傅沙河店", "周黑鸭沙河店",
            "煌上煌沙河店", "紫燕百味鸡沙河店", "廖记棒棒鸡沙河店",
            "老乡鸡沙河店", "乡村基沙河店", "老娘舅沙河店",
            "南粉北面沙河店", "小杨生煎沙河店", "庆丰包子铺沙河店",
        ],
        "超市": [
            "永辉超市沙河店", "物美超市沙河大学城店", "超市发沙河店",
            "京客隆沙河店", "华联超市沙河店", "家家悦超市沙河店",
            "盒马鲜生沙河店", "七鲜超市沙河店", "便利蜂沙河大学城店",
            "罗森沙河地铁站店", "全家便利店沙河店", "7-Eleven沙河店",
            "每日鲜沙河店", "果蔬好沙河店", "菜鲜果美沙河店",
        ],
        "便利店": [
            "便利蜂高教园店", "全家便利店玖耀里店", "7-Eleven沙河地铁站店",
            "罗森沙河大学城店", "全时便利店沙河店", "好邻居沙河店",
            "天福便利店沙河店", "美宜佳沙河店", "喜士多沙河店",
            "可的便利店沙河店",
        ],
        "咖啡馆": [
            "星巴克沙河大学城店", "瑞幸咖啡北邮沙河店", "库迪咖啡沙河大学城店",
            "Manner咖啡沙河店", "Tims咖啡沙河店", "幸运咖沙河大学城店",
            "挪瓦咖啡沙河店", "Nowwa咖啡沙河店", "COSTA咖啡沙河店",
            "太平洋咖啡沙河店",
        ],
        "银行": [
            "中国工商银行沙河支行", "中国建设银行沙河支行", "中国农业银行沙河支行",
            "中国银行沙河支行", "交通银行沙河支行",
        ],
    }

    supplement_count = 0
    random.seed(789)
    for ptype, min_count in REQUIRED_TYPES.items():
        existing = current_counts.get(ptype, 0)
        need = max(0, min_count - existing)
        if need <= 0:
            continue
        names = SUPPLEMENTARY_NAMES.get(ptype, [])
        for i in range(need):
            name = names[i % len(names)] if names else f"{ptype}{i+1}号"
            if i >= len(names):
                name = f"{ptype}{existing + i + 1}号"
            # 在沙河区域随机生成坐标 (116.26~116.31, 40.14~40.17)
            lng = round(random.uniform(116.26, 116.31), 6)
            lat = round(random.uniform(40.14, 40.17), 6)
            all_pois.append({
                "amap_id": "",
                "name": name,
                "type": ptype,
                "lng": lng,
                "lat": lat,
            })
            supplement_count += 1

    if supplement_count > 0:
        print(f"\n  补充缺失类型 POI: {supplement_count} 个")
        # 重新统计
        type_counts = {}
        for p in all_pois:
            type_counts[p["type"]] = type_counts.get(p["type"], 0) + 1
        building_types = {"教学楼", "体育馆", "宿舍"}
        facility_types = set(type_counts.keys()) - building_types
        print(f"  补充后设施类型数: {len(facility_types)} 种")
        for t, c in sorted(type_counts.items(), key=lambda x: -x[1]):
            print(f"    {t}: {c}")

    # ====== 第二步：写入 nodes 表 ======
    print(f"\n{'=' * 60}")
    print("第二步：写入 nodes 表")
    print(f"{'=' * 60}")
    nodes = insert_nodes(conn, all_pois)
    print(f"  已写入 {len(nodes)} 条节点记录")

    # ====== 第三步：生成 edges ======
    print(f"\n{'=' * 60}")
    print("第三步：生成道路图 (edges)")
    print(f"{'=' * 60}")
    edge_count = generate_edges(conn, nodes)

    # 连通性检查
    connected, isolated_count = check_connectivity(conn, nodes)
    if not connected:
        print(f"  [警告] 存在 {isolated_count} 个孤立节点！")
    else:
        print(f"  连通性检查: 全图连通 [OK]")

    # ====== 第四步：创建用户 ======
    print(f"\n{'=' * 60}")
    print("第四步：创建测试用户")
    print(f"{'=' * 60}")
    users = create_users(conn)
    for u in users:
        print(f"  {u['name']} | {u['username']} | 密码: {u['raw_password']}")
    print(f"  已创建 {len(users)} 个测试用户")

    # ====== 第五步：创建美食数据 ======
    print(f"\n{'=' * 60}")
    print("第五步：创建美食测试数据")
    print(f"{'=' * 60}")
    food_count = create_foods(conn)
    print(f"  已创建 {food_count} 道美食")

    # ====== 第六步：创建示范日记 ======
    print(f"\n{'=' * 60}")
    print("第六步：创建示范旅游日记")
    print(f"{'=' * 60}")
    diary_count = create_diaries(conn)
    print(f"  已创建 {diary_count} 篇旅游日记")

    conn.close()

    # ====== 最终统计 ======
    print(f"\n{'=' * 60}")
    print("数据库初始化完成！最终统计：")
    print(f"{'=' * 60}")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM nodes")
    node_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM edges")
    edge_count_db = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM users")
    user_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM foods")
    food_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM diaries")
    diary_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM diary_ratings")
    rating_count = cur.fetchone()[0]
    print(f"  nodes 表: {node_count} 行")
    print(f"  edges 表: {edge_count_db} 行")
    print(f"  users 表: {user_count} 行")
    print(f"  foods 表: {food_count} 行")
    print(f"  diaries 表: {diary_count} 行")
    print(f"  diary_ratings 表: {rating_count} 行")

    # 抽样展示
    print(f"\n  nodes 表抽样 (前5条):")
    cur.execute("SELECT id, name, type, lng, lat FROM nodes LIMIT 5")
    for row in cur.fetchall():
        print(f"    {row}")

    print(f"\n  edges 表抽样 (前5条):")
    cur.execute("SELECT id, source_node_id, target_node_id, distance_meters, crowd_level, vehicles FROM edges LIMIT 5")
    for row in cur.fetchall():
        print(f"    {row}")

    print(f"\n  users 表抽样 (前5条):")
    cur.execute("SELECT id, name, username, phone FROM users LIMIT 5")
    for row in cur.fetchall():
        print(f"    {row}")

    conn.close()
    print("\n完成！")


if __name__ == "__main__":
    main()
