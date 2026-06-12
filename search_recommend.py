#!/usr/bin/env python3
"""
search_recommend.py
查找与推荐模块 —— 纯手写数据结构和算法，零内置排序/堆。

实现：
  1. MinHeap (size-K) — Top-N 推荐
  2. QuickSort — 附近场所距离排序
  3. KMP — 子串匹配模糊查询
  4. Levenshtein DP — 编辑距离模糊查询
"""

import math
import random
import sqlite3
from graph_algorithms import AdjacencyListGraph


# ==================== 手写 Min-Heap（容量 K，用于 Top-N） ====================

class MinHeap:
    """固定容量 K 的最小堆。堆满时，只有大于堆顶的新元素才能进入。"""

    def __init__(self, capacity):
        self.capacity = capacity
        self.heap = []  # 每个元素: (score, item)

    def _swap(self, i, j):
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _sift_up(self, idx):
        while idx > 0:
            parent = (idx - 1) // 2
            if self.heap[idx][0] < self.heap[parent][0]:
                self._swap(idx, parent)
                idx = parent
            else:
                break

    def _sift_down(self, idx):
        n = len(self.heap)
        while True:
            left = 2 * idx + 1
            right = 2 * idx + 2
            smallest = idx
            if left < n and self.heap[left][0] < self.heap[smallest][0]:
                smallest = left
            if right < n and self.heap[right][0] < self.heap[smallest][0]:
                smallest = right
            if smallest != idx:
                self._swap(idx, smallest)
                idx = smallest
            else:
                break

    def push(self, item, score):
        if len(self.heap) < self.capacity:
            self.heap.append((score, item))
            self._sift_up(len(self.heap) - 1)
        elif score > self.heap[0][0]:
            # 替换堆顶（当前最小），然后下沉
            self.heap[0] = (score, item)
            self._sift_down(0)

    def peek_min(self):
        return self.heap[0] if self.heap else None

    def get_top(self):
        """返回堆中所有元素，按分数从高到低排列（不依赖内置排序）。"""
        # 手写选择排序，降序输出
        items = [(s, item) for s, item in self.heap]
        # 手写冒泡排序降序（简单、稳定）
        n = len(items)
        for i in range(n):
            for j in range(i + 1, n):
                if items[j][0] > items[i][0]:
                    items[i], items[j] = items[j], items[i]
        return items

    def size(self):
        return len(self.heap)


# ==================== 手写 QuickSort（用于距离排序） ====================

def quicksort(arr, key_fn=None):
    """
    手写快速排序，按 key_fn 升序排列。
    返回排序后的新列表（不改原列表）。
    """
    if key_fn is None:
        key_fn = lambda x: x
    if len(arr) <= 1:
        return list(arr)

    # 拷贝一份，原地排序
    result = list(arr)
    _quicksort_inplace(result, 0, len(result) - 1, key_fn)
    return result


def _quicksort_inplace(arr, low, high, key_fn):
    if low >= high:
        return
    pivot_idx = _partition(arr, low, high, key_fn)
    _quicksort_inplace(arr, low, pivot_idx - 1, key_fn)
    _quicksort_inplace(arr, pivot_idx + 1, high, key_fn)


def _partition(arr, low, high, key_fn):
    """三数取中 + 分区"""
    mid = (low + high) // 2
    # 三数取中选 pivot
    a, b, c = key_fn(arr[low]), key_fn(arr[mid]), key_fn(arr[high])
    if (a <= b <= c) or (c <= b <= a):
        pivot_idx = mid
    elif (b <= a <= c) or (c <= a <= b):
        pivot_idx = low
    else:
        pivot_idx = high

    arr[pivot_idx], arr[high] = arr[high], arr[pivot_idx]
    pivot_key = key_fn(arr[high])

    i = low
    for j in range(low, high):
        if key_fn(arr[j]) <= pivot_key:
            arr[i], arr[j] = arr[j], arr[i]
            i += 1
    arr[i], arr[high] = arr[high], arr[i]
    return i


# ==================== 手写 KMP 子串匹配 ====================

def _build_lps(pattern):
    """构建 KMP 的 Longest Proper Prefix which is also Suffix 数组"""
    m = len(pattern)
    if m == 0:
        return []
    lps = [0] * m
    length = 0
    i = 1
    while i < m:
        if pattern[i] == pattern[length]:
            length += 1
            lps[i] = length
            i += 1
        elif length > 0:
            length = lps[length - 1]
        else:
            lps[i] = 0
            i += 1
    return lps


def kmp_search(text, pattern):
    """
    KMP 字符串匹配。
    返回: 所有匹配的起始位置列表；如果 pattern 出现在 text 中则返回非空列表。
    """
    if not pattern:
        return []
    n, m = len(text), len(pattern)
    if m > n:
        return []
    lps = _build_lps(pattern)
    matches = []
    i = j = 0
    while i < n:
        if text[i] == pattern[j]:
            i += 1
            j += 1
        if j == m:
            matches.append(i - j)
            j = lps[j - 1] if j > 0 else 0
        elif i < n and text[i] != pattern[j]:
            if j > 0:
                j = lps[j - 1]
            else:
                i += 1
    return matches


# ==================== 手写 Levenshtein 编辑距离（DP） ====================

def levenshtein_distance(s1, s2):
    """
    手写 DP 计算 Levenshtein 编辑距离。
    不依赖任何内置库。
    """
    m, n = len(s1), len(s2)
    if m == 0:
        return n
    if n == 0:
        return m

    # 只用两行滚动数组节省空间
    prev = [0] * (n + 1)
    curr = [0] * (n + 1)
    for j in range(n + 1):
        prev[j] = j

    for i in range(1, m + 1):
        curr[0] = i
        for j in range(1, n + 1):
            cost = 0 if s1[i - 1] == s2[j - 1] else 1
            curr[j] = min(
                prev[j] + 1,        # 删除
                curr[j - 1] + 1,    # 插入
                prev[j - 1] + cost  # 替换
            )
        prev, curr = curr, prev

    return prev[n]


# ==================== 评分与搜索算法 ====================

def _generate_scores(graph):
    """
    为图中所有节点生成综合得分。
    得分 = 0.6 * hotness + 0.4 * rating
    hotness 和 rating 用节点 id 作为种子保证确定性。
    """
    scores = {}
    for nid in graph.nodes:
        # 用节点 id 确定性生成 [0, 1] 的伪随机数
        seed_a = (nid * 2654435761) & 0xFFFFFFFF
        seed_b = (nid * 1597334677) & 0xFFFFFFFF
        hotness = ((seed_a % 10000) / 10000.0) * 0.8 + 0.2  # [0.2, 1.0]
        rating = ((seed_b % 10000) / 10000.0) * 0.6 + 0.4    # [0.4, 1.0]
        composite = 0.6 * hotness + 0.4 * rating
        scores[nid] = {
            "hotness": round(hotness, 4),
            "rating": round(rating, 4),
            "composite": round(composite, 4),
        }
    return scores


def top_n_recommend(graph, n=10, type_filter=None):
    """
    Top-N 推荐：用手写 MinHeap 选出综合得分最高的前 N 个节点。
    - type_filter: 可选，按类型过滤（如 '教学楼', '餐厅'）
    返回: [(node_id, name, type, composite_score, hotness, rating), ...]
    """
    scores = _generate_scores(graph)
    heap = MinHeap(n)

    for nid, info in graph.nodes.items():
        if type_filter and info["type"] != type_filter:
            continue
        heap.push(nid, scores[nid]["composite"])

    top = heap.get_top()
    result = []
    for score, nid in top:
        info = graph.nodes[nid]
        result.append((
            nid,
            info["name"],
            info["type"],
            score,
            scores[nid]["hotness"],
            scores[nid]["rating"],
        ))
    return result


def haversine_distance(lng1, lat1, lng2, lat2):
    """Haversine 公式计算两点距离（米）"""
    R = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def nearby_search(graph, node_id, target_type, limit=None):
    """
    附近场所查询：计算当前节点到所有同类型节点的直线距离，
    用手写 QuickSort 按距离升序排序。
    返回: [(target_node_id, name, distance_meters), ...]
    """
    if node_id not in graph.nodes:
        return []

    src_lng = graph.nodes[node_id]["lng"]
    src_lat = graph.nodes[node_id]["lat"]

    candidates = []
    for nid, info in graph.nodes.items():
        if nid == node_id:
            continue
        if info["type"] != target_type:
            continue
        dist = haversine_distance(src_lng, src_lat, info["lng"], info["lat"])
        candidates.append((nid, info["name"], dist))

    # 手写 QuickSort 按距离升序
    sorted_candidates = quicksort(candidates, key_fn=lambda x: x[2])

    if limit:
        return sorted_candidates[:limit]
    return sorted_candidates


def fuzzy_search(graph, keyword, method="kmp", max_results=20):
    """
    内容模糊查询：按关键字搜索节点名称。
    - method='kmp': 使用 KMP 子串匹配，返回名称中包含 keyword 的节点
    - method='levenshtein': 使用编辑距离，返回相似度最高的节点
    返回: [(node_id, name, type, match_info), ...]
    """
    if not keyword:
        return []

    if method == "kmp":
        results = []
        for nid, info in graph.nodes.items():
            name = info["name"]
            matches = kmp_search(name, keyword)
            if matches:
                results.append((nid, info["name"], info["type"], len(matches)))
        # 手写冒泡按名称长度升序（名字越短越精确）
        n = len(results)
        for i in range(n):
            for j in range(0, n - i - 1):
                if len(results[j][1]) > len(results[j + 1][1]):
                    results[j], results[j + 1] = results[j + 1], results[j]
        return results[:max_results]

    elif method == "levenshtein":
        results = []
        for nid, info in graph.nodes.items():
            name = info["name"]
            dist = levenshtein_distance(keyword, name)
            # 只保留编辑距离 <= len(name) / 2 的结果
            if dist <= len(name) / 2:
                results.append((nid, info["name"], info["type"], dist))
        # 手写冒泡按编辑距离升序
        n = len(results)
        for i in range(n):
            for j in range(0, n - i - 1):
                if results[j][3] > results[j + 1][3]:
                    results[j], results[j + 1] = results[j + 1], results[j]
        return results[:max_results]

    else:
        raise ValueError(f"Unknown method: {method}")


# ==================== 便捷函数 ====================

def search_by_type_and_keyword(graph, keyword, node_type=None, method="kmp"):
    """组合类型过滤和关键词搜索"""
    # 手动过滤类型
    candidates = []
    for nid, info in graph.nodes.items():
        if node_type and info["type"] != node_type:
            continue
        if method == "kmp":
            if kmp_search(info["name"], keyword):
                candidates.append((nid, info["name"], info["type"]))
        elif method == "levenshtein":
            dist = levenshtein_distance(keyword, info["name"])
            if dist <= max(len(keyword), len(info["name"])) // 2:
                candidates.append((nid, info["name"], info["type"], dist))

    if method == "levenshtein" and candidates:
        # 手写冒泡按编辑距离升序
        n = len(candidates)
        for i in range(n):
            for j in range(0, n - i - 1):
                if candidates[j][3] > candidates[j + 1][3]:
                    candidates[j], candidates[j + 1] = candidates[j + 1], candidates[j]

    return candidates
