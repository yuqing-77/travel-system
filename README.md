# 个性化旅游系统

数据结构课程设计项目 — 基于 FastAPI 的校园旅游导航系统。

## 功能模块

- **室内导航** — 基于图算法的校园路径规划（Dijkstra / TSP）
- **美食推荐** — 校园周边餐饮推荐
- **文字搜索** — 模糊搜索与搜索推荐
- **日记管理** — 个人旅游日记
- **行程规划** — 多点路径优化
- **数据压缩** — Huffman 编码压缩

## 运行方式

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动服务器
python -m uvicorn main:app --reload --port 8000

# 3. 打开浏览器
# http://localhost:8000
```

## 项目结构

```
├── main.py                 # FastAPI 应用入口
├── graph_algorithms.py     # 图算法（Dijkstra、TSP 等）
├── search_recommend.py     # 搜索推荐算法
├── indoor_navigation.py    # 室内导航模块
├── food_recommend.py       # 美食推荐模块
├── text_search.py          # 文字搜索模块
├── diary_manager.py        # 日记管理模块
├── huffman_compression.py  # Huffman 压缩模块
├── fetch_shahe_data.py     # 数据抓取
├── static/                 # 前端页面（HTML/JS/CSS）
├── travel_system.db        # SQLite 数据库
├── requirements.txt        # Python 依赖
└── test_algo.py            # 算法测试
```
