#!/usr/bin/env python3
"""
main.py — 个性化旅游系统 FastAPI 应用入口
将所有手写算法封装为 RESTful API，并托管前端页面。
启动: uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""

import hashlib
import sqlite3
import base64
import os
import uuid
from fastapi import FastAPI, Query, Body, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from graph_algorithms import (
    AdjacencyListGraph,
    dijkstra_shortest_distance,
    tsp_multi_point,
    dijkstra_shortest_time,
    format_path,
)
from search_recommend import (
    top_n_recommend,
    nearby_search,
    fuzzy_search,
    levenshtein_distance,
)
from huffman_compression import (
    huffman_encode,
    huffman_decode,
    compression_stats,
)
from diary_manager import (
    create_diary,
    get_diary,
    list_diaries,
    update_diary,
    delete_diary,
    rate_diary as rate_diary_fn,
    search_diaries_by_destination,
    search_diaries_by_title,
    recommend_diaries,
    fulltext_search_diaries,
)
from food_recommend import (
    food_top_n,
    food_nearby,
    food_fuzzy_search,
    get_cuisines,
)
from indoor_navigation import (
    get_building_list,
    get_building_rooms,
    indoor_route,
    BUILDINGS,
)

# ==================== 初始化 ====================

app = FastAPI(title="沙河大学城个性化旅游系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

graph = AdjacencyListGraph("travel_system.db")


# ==================== 请求/响应模型 ====================

class RouteRequest(BaseModel):
    start_id: int
    end_id: int


class TimeRouteRequest(BaseModel):
    start_id: int
    end_id: int
    preferred_vehicle: Optional[str] = None  # "步行", "自行车", "电瓶车", None=自动


class MultiPointRequest(BaseModel):
    start_id: int
    end_id: Optional[int] = None
    targets: list[int]


class CompressRequest(BaseModel):
    text: str


class CompressResponse(BaseModel):
    original_bytes: int
    compressed_bytes: int
    ratio: float
    saved_percent: float
    compressed_b64: str




class RegisterRequest(BaseModel):
    name: str
    username: str
    phone: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateDiaryRequest(BaseModel):
    user_id: int
    title: str
    content: str
    destination: str
    node_id: Optional[int] = None
    images: Optional[list[str]] = None
    compress: Optional[bool] = False


class RateDiaryRequest(BaseModel):
    user_id: int
    score: float


class IndoorRouteRequest(BaseModel):
    building: str
    start: str
    end: str


# ==================== 基础接口 ====================

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "nodes": graph.node_count(),
        "edges": graph.edge_count(),
    }


def _fuzzy_score(name, keyword):
    """
    四级模糊匹配，返回匹配分数（0 表示不匹配）：
    - 精确子串匹配 → 100
    - 缩写匹配（每个字按顺序出现）→ 80
    - 首字相同 + 关键字作为容错子序列出现在名称中 → 65
    - Levenshtein 整体编辑距离容错 → 40 - dist * 10
    - 不匹配 → 0
    """
    # 1. 精确子串匹配
    if keyword in name:
        return 100

    # 2. 缩写匹配（精确子序列）：关键字每个字在名称中按顺序出现
    if len(keyword) >= 2:
        idx = 0
        for ch in name:
            if idx < len(keyword) and ch == keyword[idx]:
                idx += 1
        if idx == len(keyword):
            return 80

    # 3. 首字相同 + 容错子序列匹配：
    #    关键字中的字在名称中按顺序出现，允许部分字不匹配。
    #    例："北油" vs "北邮沙河校区站" → "北"匹配，"油"跳过 → 1/2=0.5 → 通过
    #    例："北油" vs "北京邮电大学" → "北"匹配，"油"跳过 → 1/2=0.5 → 通过
    #    例："超市" vs "北京邮电大学" → 首字"超"≠"北" → 不进入此分支
    if len(keyword) >= 2 and keyword[0] == name[0]:
        matched = 0
        ki = 0
        for ch in name:
            if ki < len(keyword) and ch == keyword[ki]:
                matched += 1
                ki += 1
        # 短关键词阈值更宽松：2字≥50%，3字≥55%，4字以上≥60%
        min_ratio = 0.5 if len(keyword) <= 2 else (0.55 if len(keyword) <= 3 else 0.6)
        if matched / len(keyword) >= min_ratio:
            return 65

    # 4. Levenshtein 整体编辑距离容错
    dist = levenshtein_distance(keyword, name)
    max_dist = 1 if len(keyword) <= 2 else 2
    if dist <= max_dist:
        return 40 - dist * 10

    return 0


@app.get("/api/nodes")
def list_nodes(
    keyword: str = Query(""),
    node_type: str = Query(""),
    sort_by: str = Query(""),
    limit: int = Query(50),
):
    """
    搜索/列出节点。
    sort_by: 可选 "hotness" / "rating" / "composite"，按热度/评价/综合排序
    """
    from search_recommend import _generate_scores, quicksort

    scores = _generate_scores(graph)
    results = []
    for nid, info in graph.nodes.items():
        if node_type and info["type"] != node_type:
            continue
        match_score = 0
        if keyword:
            match_score = _fuzzy_score(info["name"], keyword)
            if match_score == 0:
                continue
        s = scores.get(nid, {"hotness": 0, "rating": 0, "composite": 0})
        results.append({
            "id": nid,
            "name": info["name"],
            "type": info["type"],
            "lng": info["lng"],
            "lat": info["lat"],
            "hotness": s["hotness"],
            "rating": s["rating"],
            "composite": s["composite"],
            "match_score": match_score,
        })

    # 排序：有关键词时默认按匹配分数降序；否则按指定字段排序
    if keyword and not sort_by:
        results = quicksort(results, key_fn=lambda x: -x["match_score"])
    elif sort_by == "hotness":
        results = quicksort(results, key_fn=lambda x: -x["hotness"])
    elif sort_by == "rating":
        results = quicksort(results, key_fn=lambda x: -x["rating"])
    elif sort_by == "composite":
        results = quicksort(results, key_fn=lambda x: -x["composite"])

    results = results[:limit]
    return {"count": len(results), "results": results}


@app.get("/api/nodes/{node_id}")
def get_node(node_id: int):
    """获取节点详情"""
    if node_id not in graph.nodes:
        return {"error": "节点不存在"}
    info = graph.nodes[node_id]
    return {
        "id": node_id,
        "name": info["name"],
        "type": info["type"],
        "lng": info["lng"],
        "lat": info["lat"],
    }


# ==================== 寻路接口 ====================

@app.get("/api/search_nodes")
def api_search_nodes(
    keyword: str = Query(...),
    limit: int = Query(10),
):
    """
    按名称搜索节点（用于路径规划选点）。
    返回匹配的节点列表，按匹配度排序。
    """
    results = []
    for nid, info in graph.nodes.items():
        score = _fuzzy_score(info["name"], keyword)
        if score > 0:
            results.append({
                "id": nid,
                "name": info["name"],
                "type": info["type"],
                "lng": info["lng"],
                "lat": info["lat"],
                "match_score": score,
            })

    # 按匹配分数降序
    results.sort(key=lambda x: -x["match_score"])
    results = results[:limit]
    return {"keyword": keyword, "count": len(results), "results": results}


@app.post("/api/shortest_distance")
def api_shortest_distance(req: RouteRequest):
    """Dijkstra 最短距离寻路"""
    path, dist = dijkstra_shortest_distance(graph, req.start_id, req.end_id)
    if not path:
        return {"error": "两点之间不可达"}
    route = []
    for nid in path:
        if nid in graph.nodes:
            node = graph.nodes[nid]
            route.append({
                "id": nid,
                "name": node["name"],
                "type": node["type"],
                "lng": node["lng"],
                "lat": node["lat"],
            })
    # 生成分段详情
    steps = []
    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        for v, eid, edge_dist, crowd, vehicles in graph.adj.get(a, []):
            if v == b:
                steps.append({
                    "from": graph.nodes[a]["name"] if a in graph.nodes else str(a),
                    "to": graph.nodes[b]["name"] if b in graph.nodes else str(b),
                    "distance": edge_dist,
                    "crowd": crowd,
                    "available_vehicles": vehicles,
                })
                break
    return {
        "distance_meters": dist,
        "node_count": len(path),
        "route": route,
        "steps": steps,
    }


@app.post("/api/shortest_time")
def api_shortest_time(req: TimeRouteRequest):
    """多策略最短时间寻路"""
    path, total_time, vehicle_choices = dijkstra_shortest_time(
        graph, req.start_id, req.end_id, preferred_vehicle=req.preferred_vehicle
    )
    if not path:
        return {"error": "该交通方式下两点不可达"}
    route = []
    for nid in path:
        if nid in graph.nodes:
            node = graph.nodes[nid]
            route.append({
                "id": nid,
                "name": node["name"],
                "type": node["type"],
                "lng": node["lng"],
                "lat": node["lat"],
            })
    total_dist = sum(vc["distance"] for vc in vehicle_choices)
    return {
        "time_minutes": total_time,
        "distance_meters": round(total_dist, 2),
        "node_count": len(path),
        "preferred_vehicle": req.preferred_vehicle or "自动选择最快",
        "route": route,
        "vehicle_details": [
            {
                "from": graph.nodes[vc["from_node"]]["name"] if vc["from_node"] in graph.nodes else "",
                "to": graph.nodes[vc["to_node"]]["name"] if vc["to_node"] in graph.nodes else "",
                "distance": vc["distance"],
                "crowd": vc["crowd"],
                "chosen": vc["chosen_vehicle"],
                "wait_time": vc.get("wait_time", 0),
                "travel_time": vc.get("travel_time", vc["time_minutes"]),
                "time_min": vc["time_minutes"],
            }
            for vc in vehicle_choices
        ],
    }


@app.post("/api/multi_point")
def api_multi_point(req: MultiPointRequest):
    """TSP 多点规划（起点 → 途经点 → 终点）"""
    route_ids, total_dist, names = tsp_multi_point(
        graph, req.start_id, req.targets, end_id=req.end_id
    )
    if not route_ids:
        return {"error": "无法规划可行路线"}
    route = []
    for nid in route_ids:
        if nid in graph.nodes:
            node = graph.nodes[nid]
            route.append({
                "id": nid,
                "name": node["name"],
                "type": node["type"],
                "lng": node["lng"],
                "lat": node["lat"],
            })
    return {
        "distance_meters": total_dist,
        "node_count": len(route_ids),
        "route": route,
    }


# ==================== 搜索推荐接口 ====================

@app.get("/api/top_recommend")
def api_top_recommend(
    n: int = Query(10),
    node_type: str = Query(""),
):
    """Top-N 推荐"""
    type_filter = node_type if node_type else None
    results = top_n_recommend(graph, n=n, type_filter=type_filter)
    return {
        "count": len(results),
        "results": [
            {
                "id": nid,
                "name": name,
                "type": ntype,
                "composite": comp,
                "hotness": hot,
                "rating": rat,
                "lng": graph.nodes[nid]["lng"] if nid in graph.nodes else 0,
                "lat": graph.nodes[nid]["lat"] if nid in graph.nodes else 0,
            }
            for nid, name, ntype, comp, hot, rat in results
        ],
    }


@app.get("/api/nearby")
def api_nearby(
    node_id: int = Query(...),
    target_type: str = Query("餐厅"),
    limit: int = Query(20),
):
    """附近场所查询"""
    if node_id not in graph.nodes:
        return {"error": "节点不存在"}
    results = nearby_search(graph, node_id, target_type, limit=limit)
    return {
        "source": {
            "id": node_id,
            "name": graph.nodes[node_id]["name"],
            "lng": graph.nodes[node_id]["lng"],
            "lat": graph.nodes[node_id]["lat"],
        },
        "target_type": target_type,
        "count": len(results),
        "results": [
            {
                "id": nid,
                "name": name,
                "distance_meters": round(dist, 2),
                "lng": graph.nodes[nid]["lng"] if nid in graph.nodes else 0,
                "lat": graph.nodes[nid]["lat"] if nid in graph.nodes else 0,
            }
            for nid, name, dist in results
        ],
    }


@app.get("/api/fuzzy_search")
def api_fuzzy_search(
    keyword: str = Query(...),
    method: str = Query("kmp"),
    limit: int = Query(20),
):
    """模糊搜索"""
    results = fuzzy_search(graph, keyword, method=method, max_results=limit)
    return {
        "keyword": keyword,
        "method": method,
        "count": len(results),
        "results": [
            {
                "id": nid,
                "name": name,
                "type": ntype,
                "match_info": match_info,
                "lng": graph.nodes[nid]["lng"] if nid in graph.nodes else 0,
                "lat": graph.nodes[nid]["lat"] if nid in graph.nodes else 0,
            }
            for nid, name, ntype, match_info in results
        ],
    }


# ==================== 哈夫曼压缩接口 ====================

@app.post("/api/compress")
def api_compress(req: CompressRequest):
    """哈夫曼压缩"""
    import base64
    compressed, orig_size, comp_size = huffman_encode(req.text)
    stats = compression_stats(req.text)
    return {
        "original_bytes": stats["original_bytes"],
        "compressed_bytes": stats["compressed_bytes"],
        "ratio": stats["ratio"],
        "saved_percent": stats["saved_percent"],
        "compressed_b64": base64.b64encode(compressed).decode("ascii"),
    }


@app.post("/api/decompress")
def api_decompress(req: CompressRequest):
    """哈夫曼解压（用 text 字段传入 base64 编码的压缩数据）"""
    import base64
    try:
        compressed = base64.b64decode(req.text)
        decoded = huffman_decode(compressed)
        return {"decoded_text": decoded, "length": len(decoded)}
    except Exception as e:
        return {"error": f"解压失败: {str(e)}"}


# ==================== 用户认证接口 ====================

DB_PATH = "travel_system.db"


@app.post("/api/register")
def api_register(req: RegisterRequest):
    """用户注册"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # 检查用户名是否已存在
    cur.execute("SELECT id FROM users WHERE username = ?", (req.username,))
    if cur.fetchone():
        conn.close()
        return {"error": "用户名已存在"}
    pwd_hash = hashlib.sha256(req.password.encode()).hexdigest()
    cur.execute(
        "INSERT INTO users (name, username, phone, password_hash) VALUES (?, ?, ?, ?)",
        (req.name, req.username, req.phone, pwd_hash),
    )
    user_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": user_id, "name": req.name, "username": req.username, "message": "注册成功"}


@app.post("/api/login")
def api_login(req: LoginRequest):
    """用户登录"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    pwd_hash = hashlib.sha256(req.password.encode()).hexdigest()
    cur.execute(
        "SELECT id, name, username FROM users WHERE username = ? AND password_hash = ?",
        (req.username, pwd_hash),
    )
    user = cur.fetchone()
    conn.close()
    if not user:
        return {"error": "用户名或密码错误"}
    return {"id": user["id"], "name": user["name"], "username": user["username"], "message": "登录成功"}


# ==================== 旅游日记接口 ====================

@app.get("/api/diaries")
def api_list_diaries(
    sort_by: str = Query("created_at"),
    limit: int = Query(20),
    offset: int = Query(0),
    destination: str = Query(""),
    user_id: int = Query(0),
):
    """列出旅游日记，user_id 可选过滤只看某用户的"""
    dest = destination if destination else None
    uid = user_id if user_id else None
    diaries = list_diaries(DB_PATH, sort_by=sort_by, limit=limit, offset=offset, destination=dest, user_id=uid)
    return {"count": len(diaries), "results": diaries}


@app.get("/api/diaries/search/fulltext")
def api_diary_fulltext(
    keyword: str = Query(...),
    limit: int = Query(20),
):
    """BM25 全文检索日记"""
    results = fulltext_search_diaries(DB_PATH, keyword, limit=limit)
    return {
        "keyword": keyword,
        "count": len(results),
        "results": [
            {
                "id": d["id"],
                "title": d["title"],
                "destination": d["destination"],
                "views": d["views"],
                "avg_rating": d["avg_rating"],
                "score": round(score, 4),
                "author_name": d["author_name"],
            }
            for d, score in results
        ],
    }


@app.get("/api/diaries/search/destination")
def api_diary_by_destination(
    destination: str = Query(...),
):
    """按目的地查找日记"""
    results = search_diaries_by_destination(DB_PATH, destination)
    return {"destination": destination, "count": len(results), "results": results}


@app.get("/api/diaries/search/title")
def api_diary_by_title(
    keyword: str = Query(...),
):
    """按标题查找日记（KMP）"""
    results = search_diaries_by_title(DB_PATH, keyword)
    return {"keyword": keyword, "count": len(results), "results": results}


@app.get("/api/diaries/recommend")
def api_diary_recommend(
    n: int = Query(10),
    user_id: int = Query(0),
):
    """
    Top-N 日记推荐。
    如果指定 user_id，会根据用户历史偏好（评分过的日记目的地）进行个性化推荐。
    """
    results = recommend_diaries(DB_PATH, n=n, user_id=user_id if user_id else None)
    return {
        "count": len(results),
        "results": [
            {
                "id": d["id"],
                "title": d["title"],
                "destination": d["destination"],
                "views": d["views"],
                "avg_rating": d["avg_rating"],
                "composite": d["composite"],
                "author_name": d["author_name"],
            }
            for d in results
        ],
    }


@app.get("/api/diaries/{diary_id}")
def api_get_diary(diary_id: int):
    """获取日记详情（自动增加浏览量）"""
    diary = get_diary(DB_PATH, diary_id, increment_view=True)
    if not diary:
        return {"error": "日记不存在"}
    return diary


@app.post("/api/diaries")
def api_create_diary(req: CreateDiaryRequest):
    """
    创建旅游日记。
    compress=true 时使用哈夫曼压缩存储正文（节省空间）。
    """
    diary_id = create_diary(
        DB_PATH, req.user_id, req.title, req.content,
        req.destination, req.node_id, req.images, compress=req.compress,
    )
    return {"id": diary_id, "message": "日记创建成功"}


UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@app.post("/api/upload_image")
async def api_upload_image(file: UploadFile = File(...)):
    """上传图片，返回可访问的 URL"""
    ext = os.path.splitext(file.filename)[1] or ".jpg"
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)
    return {"url": f"/uploads/{filename}", "filename": filename}


@app.post("/api/diaries/{diary_id}/rate")
def api_rate_diary(diary_id: int, req: RateDiaryRequest):
    """评分日记"""
    success = rate_diary_fn(DB_PATH, diary_id, req.user_id, req.score)
    if not success:
        return {"error": "评分失败（分数范围1-5，或日记不存在）"}
    return {"message": "评分成功"}


@app.delete("/api/diaries/{diary_id}")
def api_delete_diary(diary_id: int, user_id: int = Query(...)):
    """删除日记（仅作者可删除）"""
    success = delete_diary(DB_PATH, diary_id, user_id)
    if not success:
        return {"error": "删除失败（无权限或日记不存在）"}
    return {"message": "删除成功"}


# ==================== 美食推荐接口 ====================

@app.get("/api/foods")
def api_food_top_n(
    n: int = Query(10),
    cuisine: str = Query(""),
    node_id: int = Query(0),
):
    """Top-N 美食推荐"""
    c = cuisine if cuisine else None
    nid = node_id if node_id else None
    results = food_top_n(DB_PATH, n=n, cuisine=c, node_id=nid, graph=graph)
    return {
        "count": len(results),
        "results": [
            {
                "id": f["id"],
                "name": f["name"],
                "cuisine": f["cuisine"],
                "price": f["price"],
                "hotness": f["hotness"],
                "rating": f["rating"],
                "composite": f["composite"],
                "venue_name": f["venue_name"],
                "distance": f.get("distance", 0),
            }
            for f in results
        ],
    }


@app.get("/api/foods/cuisines")
def api_food_cuisines():
    """获取所有菜系列表"""
    return {"cuisines": get_cuisines(DB_PATH)}


@app.get("/api/foods/nearby")
def api_food_nearby(
    node_id: int = Query(...),
    limit: int = Query(10),
):
    """附近美食（按图距离排序）"""
    if node_id not in graph.nodes:
        return {"error": "节点不存在"}
    results = food_nearby(DB_PATH, graph, node_id, limit=limit)
    return {
        "source": {
            "id": node_id,
            "name": graph.nodes[node_id]["name"],
        },
        "count": len(results),
        "results": [
            {
                "id": f["id"],
                "name": f["name"],
                "cuisine": f["cuisine"],
                "price": f["price"],
                "venue_name": f["venue_name"],
                "distance_meters": round(f["distance"], 2),
            }
            for f in results
        ],
    }


@app.get("/api/foods/search")
def api_food_search(
    keyword: str = Query(...),
    method: str = Query("kmp"),
    sort_by: str = Query(""),
    limit: int = Query(20),
):
    """
    美食模糊搜索。
    sort_by: 可选 "hotness" / "rating" / "price"，按热度/评价/价格排序
    """
    from search_recommend import quicksort
    results = food_fuzzy_search(DB_PATH, keyword, method=method, max_results=limit)

    if sort_by == "hotness":
        results = quicksort(results, key_fn=lambda x: -x.get("hotness", 0))
    elif sort_by == "rating":
        results = quicksort(results, key_fn=lambda x: -x.get("rating", 0))
    elif sort_by == "price":
        results = quicksort(results, key_fn=lambda x: x.get("price", 0))

    return {
        "keyword": keyword,
        "method": method,
        "count": len(results),
        "results": [
            {
                "id": f["id"],
                "name": f["name"],
                "cuisine": f["cuisine"],
                "price": f["price"],
                "venue_name": f["venue_name"],
                "match_field": f.get("match_field", ""),
            }
            for f in results
        ],
    }


# ==================== 室内导航接口 ====================

@app.get("/api/indoor/buildings")
def api_indoor_buildings():
    """获取可导航的建筑物列表"""
    return {"buildings": get_building_list()}


@app.get("/api/indoor/rooms")
def api_indoor_rooms(
    building: str = Query(...),
):
    """获取建筑物的房间列表（按楼层分组）"""
    rooms = get_building_rooms(building)
    if not rooms:
        return {"error": f"建筑物 '{building}' 不存在"}
    return {"building": building, "rooms": rooms}


@app.post("/api/indoor/route")
def api_indoor_route(req: IndoorRouteRequest):
    """室内导航"""
    result = indoor_route(req.building, req.start, req.end)
    return result


# ==================== 静态文件（前端） ====================

app.mount("/", StaticFiles(directory="static", html=True), name="static")
