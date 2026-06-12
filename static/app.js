// app.js — 沙河大学城旅游系统前端逻辑

// ==================== 地图初始化 ====================

const CENTER = [40.158, 116.29]; // 沙河校区中心
const map = L.map("map").setView(CENTER, 15);

L.tileLayer("https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}", {
  attribution: "&copy; 高德地图",
  maxZoom: 18,
}).addTo(map);

// 图层管理
let routeLayer = null;
let markerLayer = L.layerGroup().addTo(map);
let startMarker = null;
let endMarker = null;

const MARKER_ICONS = {
  default: L.divIcon({ className: "custom-marker", html: '<div style="background:#4fc3f7;width:12px;height:12px;border-radius:50%;border:2px solid #fff;"></div>', iconSize: [16, 16], iconAnchor: [8, 8] }),
  start: L.divIcon({ className: "custom-marker", html: '<div style="background:#4caf50;width:16px;height:16px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 8px #4caf50;"></div>', iconSize: [22, 22], iconAnchor: [11, 11] }),
  end: L.divIcon({ className: "custom-marker", html: '<div style="background:#f44336;width:16px;height:16px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 8px #f44336;"></div>', iconSize: [22, 22], iconAnchor: [11, 11] }),
  nearby: L.divIcon({ className: "custom-marker", html: '<div style="background:#ff9800;width:10px;height:10px;border-radius:50%;border:2px solid #fff;"></div>', iconSize: [14, 14], iconAnchor: [7, 7] }),
};

// ==================== 用户状态 ====================

let currentUser = null; // {id, name, username}

// ==================== API 基础 ====================

const API = "/api";

async function apiGet(path) {
  const resp = await fetch(API + path);
  return resp.json();
}

async function apiPost(path, body) {
  const resp = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return resp.json();
}

// ==================== 用户认证 ====================

function switchAuthTab(tab) {
  document.querySelectorAll(".auth-tab").forEach(el => el.classList.remove("active"));
  if (tab === "login") {
    document.querySelector(".auth-tab:first-child").classList.add("active");
    document.getElementById("login-form").style.display = "block";
    document.getElementById("register-form").style.display = "none";
  } else {
    document.querySelector(".auth-tab:last-child").classList.add("active");
    document.getElementById("login-form").style.display = "none";
    document.getElementById("register-form").style.display = "block";
  }
}

async function login() {
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value.trim();
  const msg = document.getElementById("auth-msg");

  if (!username || !password) {
    msg.textContent = "请输入用户名和密码";
    msg.className = "msg error";
    return;
  }

  const data = await apiPost("/login", { username, password });
  if (data.error) {
    msg.textContent = data.error;
    msg.className = "msg error";
    return;
  }

  currentUser = { id: data.id, name: data.name, username: data.username };
  document.getElementById("auth-form").style.display = "none";
  document.getElementById("user-info").style.display = "flex";
  document.getElementById("user-display").textContent = `${data.name} (${data.username})`;
  msg.textContent = "登录成功";
  msg.className = "msg success";
  setTimeout(() => msg.textContent = "", 2000);
}

async function register() {
  const name = document.getElementById("reg-name").value.trim();
  const username = document.getElementById("reg-username").value.trim();
  const phone = document.getElementById("reg-phone").value.trim();
  const password = document.getElementById("reg-password").value.trim();
  const msg = document.getElementById("auth-msg");

  if (!name || !username || !phone || !password) {
    msg.textContent = "请填写所有字段";
    msg.className = "msg error";
    return;
  }

  const data = await apiPost("/register", { name, username, phone, password });
  if (data.error) {
    msg.textContent = data.error;
    msg.className = "msg error";
    return;
  }

  msg.textContent = "注册成功，请登录";
  msg.className = "msg success";
  switchAuthTab("login");
}

function logout() {
  currentUser = null;
  document.getElementById("auth-form").style.display = "block";
  document.getElementById("user-info").style.display = "none";
  document.getElementById("auth-msg").textContent = "";
}

// ==================== 初始化下拉列表 ====================

async function initSelects() {
  const types = [
    "教学楼", "体育馆", "宿舍", "超市", "便利店",
    "餐厅", "咖啡馆", "洗手间", "酒店", "药店",
    "银行", "快递站", "洗衣店", "生活服务",
  ];

  for (const selId of ["search-type", "nearby-type", "top-type"]) {
    const sel = document.getElementById(selId);
    if (!sel) continue;
    const firstOpt = sel.options[0];
    sel.innerHTML = "";
    if (firstOpt) sel.appendChild(firstOpt);
    for (const t of types) {
      const opt = document.createElement("option");
      opt.value = t;
      opt.textContent = t;
      sel.appendChild(opt);
    }
  }

  // 加载菜系列表
  try {
    const cuisineData = await apiGet("/foods/cuisines");
    const cuisineSel = document.getElementById("food-cuisine");
    if (cuisineData.cuisines) {
      for (const c of cuisineData.cuisines) {
        const opt = document.createElement("option");
        opt.value = c;
        opt.textContent = c;
        cuisineSel.appendChild(opt);
      }
    }
  } catch (e) { console.log("菜系加载失败"); }

  // 加载建筑物列表
  try {
    const bData = await apiGet("/indoor/buildings");
    const bSel = document.getElementById("indoor-building");
    if (bData.buildings) {
      for (const b of bData.buildings) {
        const opt = document.createElement("option");
        opt.value = b.name;
        opt.textContent = `${b.name} (${b.room_count}间)`;
        bSel.appendChild(opt);
      }
    }
  } catch (e) { console.log("建筑物加载失败"); }
}

// ==================== 搜索节点 ====================

async function searchNodes() {
  const kw = document.getElementById("search-kw").value.trim();
  const type = document.getElementById("search-type").value;
  const div = document.getElementById("search-results");

  if (!kw && !type) {
    div.innerHTML = '<div class="result-item">请输入关键词或选择类型</div>';
    return;
  }

  const sortBy = document.getElementById("search-sort").value;
  let url = `/nodes?limit=30`;
  if (kw) url += `&keyword=${encodeURIComponent(kw)}`;
  if (type) url += `&node_type=${encodeURIComponent(type)}`;
  if (sortBy) url += `&sort_by=${sortBy}`;

  const data = await apiGet(url);
  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">找到 ${data.count} 个结果</div>`;

  markerLayer.clearLayers();

  for (const r of data.results) {
    const item = document.createElement("div");
    item.className = "result-item";
    item.innerHTML = `
      <span class="name">${r.name}</span>
      <span class="type">[${r.type}]</span>
      <span class="meta">ID: ${r.id}</span>
    `;
    item.onclick = () => {
      document.getElementById("start-id").value = r.id;
      map.setView([r.lat, r.lng], 17);
      document.querySelectorAll(".result-item.highlight").forEach(el => el.classList.remove("highlight"));
      item.classList.add("highlight");
      L.marker([r.lat, r.lng], { icon: MARKER_ICONS.default })
        .bindPopup(`<b>${r.name}</b><br>${r.type} | ID: ${r.id}`)
        .addTo(markerLayer);
    };
    div.appendChild(item);
    L.marker([r.lat, r.lng], { icon: MARKER_ICONS.nearby })
      .bindPopup(`<b>${r.name}</b><br>${r.type} | ID: ${r.id}`)
      .addTo(markerLayer);
  }
}

// ==================== 路径规划 ====================

function clearRoute() {
  if (routeLayer) { map.removeLayer(routeLayer); routeLayer = null; }
  if (startMarker) { map.removeLayer(startMarker); startMarker = null; }
  if (endMarker) { map.removeLayer(endMarker); endMarker = null; }
}

function drawRoute(routeData, infoDivId) {
  clearRoute();
  markerLayer.clearLayers();

  if (!routeData || routeData.error) {
    document.getElementById(infoDivId).innerHTML =
      `<div class="result-item" style="color:#f44336;">${routeData?.error || "无结果"}</div>`;
    return;
  }

  const route = routeData.route;
  if (!route || route.length === 0) return;

  const coords = route.map(p => [p.lat, p.lng]);
  routeLayer = L.polyline(coords, {
    color: "#f44336",
    weight: 4,
    opacity: 0.8,
  }).addTo(map);

  const start = route[0];
  startMarker = L.marker([start.lat, start.lng], { icon: MARKER_ICONS.start })
    .bindPopup(`<b>起点</b><br>${start.name}`)
    .addTo(map);

  const end = route[route.length - 1];
  endMarker = L.marker([end.lat, end.lng], { icon: MARKER_ICONS.end })
    .bindPopup(`<b>终点</b><br>${end.name}`)
    .addTo(map);

  map.fitBounds(coords, { padding: [50, 50] });

  let infoHtml = "";
  if (routeData.distance_meters !== undefined) {
    infoHtml += `<div>距离: <b>${routeData.distance_meters.toFixed(0)}</b> 米</div>`;
  }
  if (routeData.time_minutes !== undefined) {
    infoHtml += `<div>时间: <b>${routeData.time_minutes.toFixed(1)}</b> 分钟</div>`;
  }
  infoHtml += `<div>途径 ${routeData.node_count} 个节点</div>`;

  if (routeData.vehicle_details) {
    infoHtml += '<div style="margin-top:4px;font-size:10px;">前几段:</div>';
    for (const vd of routeData.vehicle_details.slice(0, 3)) {
      infoHtml += `<div style="font-size:10px;color:#aaa;">${vd.from.slice(0,12)} → ${vd.to.slice(0,12)} | ${vd.chosen} | ${vd.time_min}min</div>`;
    }
  }

  document.getElementById(infoDivId).innerHTML = infoHtml;
}

async function planDistance() {
  const startId = parseInt(document.getElementById("start-id").value);
  const endId = parseInt(document.getElementById("end-id").value);
  if (!startId || !endId) {
    document.getElementById("route-info").innerHTML = '<div class="result-item" style="color:#f44336;">请输入起点和终点 ID</div>';
    return;
  }
  document.getElementById("route-info").innerHTML = "查询中...";
  const data = await apiPost("/shortest_distance", { start_id: startId, end_id: endId });
  drawRoute(data, "route-info");
}

async function planTime() {
  const startId = parseInt(document.getElementById("start-id").value);
  const endId = parseInt(document.getElementById("end-id").value);
  const vehicle = document.getElementById("vehicle").value;
  if (!startId || !endId) {
    document.getElementById("route-info").innerHTML = '<div class="result-item" style="color:#f44336;">请输入起点和终点 ID</div>';
    return;
  }
  document.getElementById("route-info").innerHTML = "查询中...";
  const body = { start_id: startId, end_id: endId };
  if (vehicle) body.preferred_vehicle = vehicle;
  const data = await apiPost("/shortest_time", body);
  drawRoute(data, "route-info");
}

async function planMultiPoint() {
  const startId = parseInt(document.getElementById("start-id").value);
  const targetsStr = document.getElementById("multi-targets").value.trim();
  const infoDiv = document.getElementById("route-info");

  if (!startId || !targetsStr) {
    infoDiv.innerHTML = '<div class="result-item" style="color:#f44336;">请输入起点ID和目标点IDs</div>';
    return;
  }

  const targets = targetsStr.split(",").map(s => parseInt(s.trim())).filter(n => !isNaN(n));
  if (targets.length < 1) {
    infoDiv.innerHTML = '<div class="result-item" style="color:#f44336;">请至少输入一个目标点</div>';
    return;
  }

  infoDiv.innerHTML = "规划中...";
  const data = await apiPost("/multi_point", { start_id: startId, targets });
  drawRoute(data, "route-info");

  if (data.route) {
    const names = data.route.filter((_, i) => {
      // 只显示关键节点（起点、目标点、终点）
      return i === 0 || i === data.route.length - 1 || targets.includes(data.route[i].id);
    }).map(p => p.name.slice(0, 15));
    infoDiv.innerHTML += `<div style="margin-top:4px;font-size:10px;color:#aaa;">访问顺序: ${names.join(" → ")}</div>`;
  }
}

// ==================== 附近查询 ====================

async function searchNearby() {
  const nodeId = parseInt(document.getElementById("nearby-id").value);
  const type = document.getElementById("nearby-type").value;
  const div = document.getElementById("nearby-results");

  if (!nodeId || !type) {
    div.innerHTML = '<div class="result-item" style="color:#f44336;">请输入节点ID并选择类型</div>';
    return;
  }

  const data = await apiGet(`/nearby?node_id=${nodeId}&target_type=${encodeURIComponent(type)}&limit=15`);
  if (data.error) {
    div.innerHTML = `<div class="result-item" style="color:#f44336;">${data.error}</div>`;
    return;
  }

  markerLayer.clearLayers();
  clearRoute();

  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">附近 ${data.count} 个 ${type}</div>`;

  const src = data.source;
  L.marker([src.lat, src.lng], { icon: MARKER_ICONS.start })
    .bindPopup(`<b>查询点</b><br>${src.name}`)
    .addTo(markerLayer);

  for (const r of data.results) {
    const item = document.createElement("div");
    item.className = "result-item";
    item.innerHTML = `
      <span class="name">${r.name}</span>
      <span class="meta">${r.distance_meters.toFixed(0)}m</span>
    `;
    item.onclick = () => {
      document.getElementById("end-id").value = r.id;
      map.setView([r.lat, r.lng], 17);
    };
    div.appendChild(item);

    L.marker([r.lat, r.lng], { icon: MARKER_ICONS.nearby })
      .bindPopup(`<b>${r.name}</b><br>${type} | ${r.distance_meters.toFixed(0)}m`)
      .addTo(markerLayer);
  }

  if (data.results.length > 0) {
    const nearest = data.results[0];
    routeLayer = L.polyline([
      [src.lat, src.lng],
      [nearest.lat, nearest.lng],
    ], { color: "#ff9800", weight: 2, dashArray: "5,5", opacity: 0.6 }).addTo(map);
  }
}

// ==================== Top 推荐 ====================

async function getTopRecommend() {
  const type = document.getElementById("top-type").value;
  const div = document.getElementById("top-results");

  let url = "/top_recommend?n=10";
  if (type) url += `&node_type=${encodeURIComponent(type)}`;

  const data = await apiGet(url);
  markerLayer.clearLayers();
  clearRoute();

  div.innerHTML = "";
  for (let i = 0; i < data.results.length; i++) {
    const r = data.results[i];
    const item = document.createElement("div");
    item.className = "result-item";
    item.innerHTML = `
      <b>${i + 1}.</b>
      <span class="name">${r.name.slice(0, 25)}</span>
      <span class="type">[${r.type}]</span>
      <span class="meta">${r.composite.toFixed(3)}</span>
    `;
    item.onclick = () => {
      if (r.lat && r.lng) map.setView([r.lat, r.lng], 17);
    };
    div.appendChild(item);

    if (r.lat && r.lng) {
      L.marker([r.lat, r.lng], { icon: MARKER_ICONS.default })
        .bindPopup("<b>#" + (i + 1) + "</b> " + r.name + "<br>" + r.type + " | " + r.composite.toFixed(3))
        .addTo(markerLayer);
    }
  }
}

// ==================== 美食推荐 ====================

async function getFoodRecommend() {
  const cuisine = document.getElementById("food-cuisine").value;
  const div = document.getElementById("food-results");

  let url = "/foods?n=10";
  if (cuisine) url += `&cuisine=${encodeURIComponent(cuisine)}`;

  const data = await apiGet(url);
  div.innerHTML = "";

  for (let i = 0; i < data.results.length; i++) {
    const f = data.results[i];
    const item = document.createElement("div");
    item.className = "result-item food-item";
    item.innerHTML = `
      <b>${i + 1}.</b>
      <span class="name">${f.name}</span>
      <span class="type">[${f.cuisine}]</span>
      <span class="meta">¥${f.price.toFixed(0)}</span>
      <div class="food-detail">${f.venue_name} | 热度:${f.hotness.toFixed(2)} 评分:${f.rating.toFixed(2)}</div>
    `;
    div.appendChild(item);
  }
}

async function searchFoods() {
  const keyword = document.getElementById("food-search-kw").value.trim();
  const sortBy = document.getElementById("food-sort").value;
  const div = document.getElementById("food-results");

  if (!keyword) {
    div.innerHTML = '<div class="result-item">请输入搜索关键词</div>';
    return;
  }

  let url = `/foods/search?keyword=${encodeURIComponent(keyword)}&limit=15`;
  if (sortBy) url += `&sort_by=${sortBy}`;
  const data = await apiGet(url);
  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">找到 ${data.count} 个结果</div>`;

  for (const f of data.results) {
    const item = document.createElement("div");
    item.className = "result-item food-item";
    item.innerHTML = `
      <span class="name">${f.name}</span>
      <span class="type">[${f.cuisine}]</span>
      <span class="meta">¥${f.price.toFixed(0)}</span>
      <div class="food-detail">${f.venue_name} | 匹配:${f.match_field}</div>
    `;
    div.appendChild(item);
  }
}

async function nearbyFoods() {
  const nodeId = parseInt(document.getElementById("food-nearby-id").value);
  const div = document.getElementById("food-results");

  if (!nodeId) {
    div.innerHTML = '<div class="result-item" style="color:#f44336;">请输入当前节点ID</div>';
    return;
  }

  div.innerHTML = "查询中...";
  const data = await apiGet(`/foods/nearby?node_id=${nodeId}&limit=10`);

  if (data.error) {
    div.innerHTML = `<div class="result-item" style="color:#f44336;">${data.error}</div>`;
    return;
  }

  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">从 ${data.source.name} 附近美食:</div>`;

  for (const f of data.results) {
    const item = document.createElement("div");
    item.className = "result-item food-item";
    item.innerHTML = `
      <span class="name">${f.name}</span>
      <span class="type">[${f.cuisine}]</span>
      <span class="meta">${f.distance_meters.toFixed(0)}m</span>
      <div class="food-detail">${f.venue_name} | ¥${f.price.toFixed(0)}</div>
    `;
    div.appendChild(item);
  }
}

// ==================== 旅游日记 ====================

function switchDiaryTab(tab) {
  document.querySelectorAll(".diary-tab").forEach(el => el.classList.remove("active"));
  const tabs = ["list", "mine", "create", "search", "recommend"];
  const idx = tabs.indexOf(tab);
  if (idx >= 0) document.querySelectorAll(".diary-tab")[idx].classList.add("active");

  document.getElementById("diary-list-tab").style.display = tab === "list" ? "block" : "none";
  document.getElementById("diary-mine-tab").style.display = tab === "mine" ? "block" : "none";
  document.getElementById("diary-create-tab").style.display = tab === "create" ? "block" : "none";
  document.getElementById("diary-search-tab").style.display = tab === "search" ? "block" : "none";
  document.getElementById("diary-recommend-tab").style.display = tab === "recommend" ? "block" : "none";

  if (tab === "list") loadDiaries();
  if (tab === "mine") loadMyDiaries();
  if (tab === "recommend") recommendDiaries();
}

async function loadDiaries() {
  const sortBy = document.getElementById("diary-sort").value;
  const div = document.getElementById("diary-list");

  const data = await apiGet(`/diaries?sort_by=${sortBy}&limit=20`);
  div.innerHTML = "";

  for (const d of data.results) {
    const item = document.createElement("div");
    item.className = "result-item diary-card";
    item.innerHTML = `
      <div class="diary-title">${d.title}</div>
      <div class="diary-meta">
        <span>📍${d.destination}</span>
        <span>👁${d.views}</span>
        <span>⭐${d.avg_rating.toFixed(1)}</span>
        <span>👤${d.author_name}</span>
      </div>
    `;
    item.onclick = () => openDiaryDetail(d.id);
    div.appendChild(item);
  }
}

async function loadMyDiaries() {
  const div = document.getElementById("diary-mine-list");
  if (!currentUser) {
    div.innerHTML = '<div class="result-item" style="color:#f44336;">请先登录</div>';
    return;
  }

  const data = await apiGet(`/diaries?user_id=${currentUser.id}&limit=50`);
  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">我的日记 (${data.count} 篇)</div>`;

  for (const d of data.results) {
    const item = document.createElement("div");
    item.className = "result-item diary-card";
    item.innerHTML = `
      <div class="diary-title">${d.title}</div>
      <div class="diary-meta">
        <span>📍${d.destination}</span>
        <span>👁${d.views}</span>
        <span>⭐${d.avg_rating.toFixed(1)}</span>
      </div>
      <button class="btn-delete" onclick="event.stopPropagation(); deleteDiary(${d.id})">删除</button>
    `;
    item.onclick = () => openDiaryDetail(d.id);
    div.appendChild(item);
  }
}

async function deleteDiary(diaryId) {
  if (!currentUser) return;
  if (!confirm("确定要删除这篇日记吗？")) return;

  const data = await apiGet(`/diaries/${diaryId}/delete?user_id=${currentUser.id}`);
  // DELETE method 用 fetch 直接调
  try {
    const resp = await fetch(`${API}/diaries/${diaryId}?user_id=${currentUser.id}`, { method: "DELETE" });
    const result = await resp.json();
    if (result.error) {
      alert(result.error);
    } else {
      loadMyDiaries();
    }
  } catch (e) {
    alert("删除失败");
  }
}

async function openDiaryDetail(diaryId) {
  const data = await apiGet(`/diaries/${diaryId}`);
  if (data.error) return;

  const modal = document.getElementById("diary-modal");
  const body = document.getElementById("diary-modal-body");

  let ratingsHtml = "";
  if (data.recent_ratings && data.recent_ratings.length > 0) {
    ratingsHtml = '<div class="diary-ratings"><h4>最近评分</h4>';
    for (const r of data.recent_ratings) {
      ratingsHtml += `<span>${r.name}: ⭐${r.score}</span> `;
    }
    ratingsHtml += "</div>";
  }

  const isOwner = currentUser && currentUser.id === data.user_id;

  body.innerHTML = `
    <h2>${data.title}</h2>
    <div class="diary-detail-meta">
      <span>📍 ${data.destination}</span>
      <span>👤 ${data.author_name}</span>
      <span>👁 ${data.views} 次浏览</span>
      <span>⭐ ${data.avg_rating.toFixed(1)} (${data.rating_count} 人评分)</span>
      <span>📅 ${data.created_at}</span>
    </div>
    <div class="diary-content">${data.content.replace(/\n/g, "<br>")}</div>
    ${ratingsHtml}
    ${isOwner ? `<div style="margin-top:8px;"><button class="btn-delete" onclick="deleteDiaryFromDetail(${data.id})">删除这篇日记</button></div>` : ''}
    <div class="diary-rate-section">
      <h4>评分这篇日记</h4>
      <select id="rate-score">
        <option value="5">⭐⭐⭐⭐⭐ 5分</option>
        <option value="4">⭐⭐⭐⭐ 4分</option>
        <option value="3">⭐⭐⭐ 3分</option>
        <option value="2">⭐⭐ 2分</option>
        <option value="1">⭐ 1分</option>
      </select>
      <button onclick="rateDiary(${data.id})">提交评分</button>
      <div id="rate-msg" class="msg"></div>
    </div>
  `;

  modal.style.display = "flex";
}

function closeDiaryModal() {
  document.getElementById("diary-modal").style.display = "none";
}

async function deleteDiaryFromDetail(diaryId) {
  if (!currentUser) return;
  if (!confirm("确定要删除这篇日记吗？")) return;

  try {
    const resp = await fetch(`${API}/diaries/${diaryId}?user_id=${currentUser.id}`, { method: "DELETE" });
    const result = await resp.json();
    if (result.error) {
      alert(result.error);
    } else {
      closeDiaryModal();
      loadDiaries();
      loadMyDiaries();
    }
  } catch (e) {
    alert("删除失败");
  }
}

async function createDiary() {
  if (!currentUser) {
    document.getElementById("diary-create-msg").textContent = "请先登录";
    document.getElementById("diary-create-msg").className = "msg error";
    return;
  }

  const title = document.getElementById("diary-title").value.trim();
  const destination = document.getElementById("diary-destination").value.trim();
  const content = document.getElementById("diary-content").value.trim();
  const msg = document.getElementById("diary-create-msg");

  if (!title || !destination || !content) {
    msg.textContent = "请填写所有字段";
    msg.className = "msg error";
    return;
  }

  const compress = document.getElementById("diary-compress-check").checked;
  const data = await apiPost("/diaries", {
    user_id: currentUser.id,
    title, content, destination, compress,
  });

  if (data.error) {
    msg.textContent = data.error;
    msg.className = "msg error";
    return;
  }

  msg.textContent = "日记发布成功！";
  msg.className = "msg success";
  document.getElementById("diary-title").value = "";
  document.getElementById("diary-destination").value = "";
  document.getElementById("diary-content").value = "";
}

async function rateDiary(diaryId) {
  if (!currentUser) {
    document.getElementById("rate-msg").textContent = "请先登录";
    document.getElementById("rate-msg").className = "msg error";
    return;
  }

  const score = parseFloat(document.getElementById("rate-score").value);
  const data = await apiPost(`/diaries/${diaryId}/rate`, {
    user_id: currentUser.id, score,
  });

  const msg = document.getElementById("rate-msg");
  if (data.error) {
    msg.textContent = data.error;
    msg.className = "msg error";
  } else {
    msg.textContent = "评分成功！";
    msg.className = "msg success";
    // 刷新详情
    setTimeout(() => openDiaryDetail(diaryId), 1000);
  }
}

async function searchDiaries() {
  const keyword = document.getElementById("diary-search-kw").value.trim();
  const mode = document.getElementById("diary-search-mode").value;
  const div = document.getElementById("diary-search-results");

  if (!keyword) {
    div.innerHTML = '<div class="result-item">请输入搜索关键词</div>';
    return;
  }

  let url;
  if (mode === "fulltext") {
    url = `/diaries/search/fulltext?keyword=${encodeURIComponent(keyword)}`;
  } else if (mode === "destination") {
    url = `/diaries/search/destination?destination=${encodeURIComponent(keyword)}`;
  } else {
    url = `/diaries/search/title?keyword=${encodeURIComponent(keyword)}`;
  }

  const data = await apiGet(url);
  div.innerHTML = `<div style="color:#888;margin-bottom:4px;">找到 ${data.count} 篇日记</div>`;

  for (const d of data.results) {
    const item = document.createElement("div");
    item.className = "result-item diary-card";
    const scoreInfo = d.score ? ` | BM25:${d.score.toFixed(2)}` : "";
    item.innerHTML = `
      <div class="diary-title">${d.title}</div>
      <div class="diary-meta">
        <span>📍${d.destination}</span>
        <span>👁${d.views}</span>
        <span>⭐${d.avg_rating.toFixed(1)}${scoreInfo}</span>
      </div>
    `;
    item.onclick = () => openDiaryDetail(d.id);
    div.appendChild(item);
  }
}

async function recommendDiaries() {
  const div = document.getElementById("diary-recommend-results");
  div.innerHTML = "加载中...";

  const data = await apiGet("/diaries/recommend?n=10");
  div.innerHTML = "";

  for (let i = 0; i < data.results.length; i++) {
    const d = data.results[i];
    const item = document.createElement("div");
    item.className = "result-item diary-card";
    item.innerHTML = `
      <b>${i + 1}.</b>
      <div class="diary-title">${d.title}</div>
      <div class="diary-meta">
        <span>📍${d.destination}</span>
        <span>👁${d.views}</span>
        <span>⭐${d.avg_rating.toFixed(1)}</span>
        <span>综合:${d.composite.toFixed(3)}</span>
      </div>
    `;
    item.onclick = () => openDiaryDetail(d.id);
    div.appendChild(item);
  }
}

// ==================== 哈夫曼压缩 ====================

async function compressDiary() {
  const text = document.getElementById("diary-compress").value;
  const div = document.getElementById("compress-results");

  if (!text) {
    div.innerHTML = '<div class="result-item" style="color:#f44336;">请输入文本</div>';
    return;
  }

  div.innerHTML = "压缩中...";
  const data = await apiPost("/compress", { text });

  if (data.error) {
    div.innerHTML = `<div class="result-item" style="color:#f44336;">${data.error}</div>`;
    return;
  }

  div.innerHTML = `
    <div>原始: <b>${data.original_bytes}</b> bytes</div>
    <div>压缩后: <b>${data.compressed_bytes}</b> bytes</div>
    <div>压缩率: <b>${(data.ratio * 100).toFixed(1)}%</b></div>
    <div>节省: <b style="color:${data.saved_percent > 0 ? '#4caf50' : '#f44336'}">${data.saved_percent.toFixed(1)}%</b></div>
  `;
}

// ==================== 室内导航 ====================

async function loadIndoorRooms() {
  const building = document.getElementById("indoor-building").value;
  const startSel = document.getElementById("indoor-start");
  const endSel = document.getElementById("indoor-end");

  startSel.innerHTML = "";
  endSel.innerHTML = "";

  if (!building) return;

  const data = await apiGet(`/indoor/rooms?building=${encodeURIComponent(building)}`);
  if (data.error) return;

  // 添加通用选项
  const addOption = (sel, value, text) => {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = text;
    sel.appendChild(opt);
  };

  addOption(startSel, "大门", "大门 (入口)");
  addOption(endSel, "大门", "大门 (入口)");

  for (const [floor, rooms] of Object.entries(data.rooms)) {
    for (const room of rooms) {
      addOption(startSel, room.name, `${room.name}`);
      addOption(endSel, room.name, `${room.name}`);
    }
  }

  // 添加电梯和楼梯选项
  addOption(startSel, "电梯", "电梯");
  addOption(endSel, "电梯", "电梯");
  addOption(startSel, "楼梯", "楼梯");
  addOption(endSel, "楼梯", "楼梯");
}

async function planIndoorRoute() {
  const building = document.getElementById("indoor-building").value;
  const start = document.getElementById("indoor-start").value;
  const end = document.getElementById("indoor-end").value;
  const div = document.getElementById("indoor-results");

  if (!building || !start || !end) {
    div.innerHTML = '<div class="result-item" style="color:#f44336;">请选择建筑物、起点和终点</div>';
    return;
  }

  div.innerHTML = "导航中...";
  const data = await apiPost("/indoor/route", { building, start, end });

  if (data.error) {
    div.innerHTML = `<div class="result-item" style="color:#f44336;">${data.error}</div>`;
    return;
  }

  let html = `
    <div><b>${data.start}</b> → <b>${data.end}</b></div>
    <div>距离: ${data.distance_meters}m | 途经 ${data.node_count} 个节点</div>
    <div class="indoor-instructions">
  `;

  for (const inst of data.instructions) {
    let icon = "🚶";
    if (inst.includes("电梯")) icon = "🛗";
    if (inst.includes("楼梯")) icon = "🪜";
    html += `<div>${icon} ${inst}</div>`;
  }

  html += "</div>";
  div.innerHTML = html;
}

// ==================== 键盘快捷操作 ====================

document.addEventListener("DOMContentLoaded", () => {
  initSelects();
  loadDiaries();

  // 回车搜索
  document.getElementById("search-kw").addEventListener("keydown", (e) => {
    if (e.key === "Enter") searchNodes();
  });
  document.getElementById("food-search-kw").addEventListener("keydown", (e) => {
    if (e.key === "Enter") searchFoods();
  });
  document.getElementById("diary-search-kw").addEventListener("keydown", (e) => {
    if (e.key === "Enter") searchDiaries();
  });

  // 点击模态框外部关闭
  document.getElementById("diary-modal").addEventListener("click", (e) => {
    if (e.target === document.getElementById("diary-modal")) closeDiaryModal();
  });
});
