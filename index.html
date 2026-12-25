<!doctype html>
<html lang="zh-HK">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>港股風險評分與北水 Dashboard</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 24px; }
    .header-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
    h2 { margin: 0; }
    .nav-links { display: flex; gap: 8px; flex-wrap: wrap; }
    .nav-link {
      display: inline-block; padding: 6px 12px; border-radius: 6px;
      border: 1px solid #334155; background: #1e293b; color: #93c5fd;
      text-decoration: none; font-size: 13px; font-weight: 500;
    }
    .nav-link:hover { border-color: #22c55e; color: #86efac; }
    .meta-bar {
      display: flex; gap: 14px; flex-wrap: wrap; align-items: center;
      font-size: 13px; color: #94a3b8; margin-bottom: 12px;
      padding: 8px 12px; background: #111827; border: 1px solid #1e293b; border-radius: 6px;
    }
    .meta-bar strong { color: #e2e8f0; }
    .filter-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    .filter-btn {
      padding: 6px 12px; border: 1px solid #475569; background: #1e293b;
      color: #e2e8f0; border-radius: 6px; cursor: pointer; font-size: 13px;
    }
    .filter-btn.active { background: #16a34a; border-color: #22c55e; color: #fff; font-weight: 600; }
    .table-wrap { overflow-x: auto; border-radius: 8px; border: 1px solid #334155; }
    table { width: 100%; border-collapse: collapse; background: #1e293b; }
    th, td { padding: 10px 12px; border-bottom: 1px solid #334155; text-align: left; font-size: 14px; white-space: nowrap; }
    th.sortable { cursor: pointer; user-select: none; }
    th.sortable:hover { background: #273549; }
    th.sort-active { color: #86efac; }
    .sort-indicator { margin-left: 4px; font-size: 11px; color: #4ade80; }
    .badge { padding: 2px 7px; border-radius: 4px; font-size: 12px; font-weight: 600; }
    .badge-OK { background: #14532d; color: #86efac; }
    .badge-PARTIAL { background: #713f12; color: #fde047; }
    .badge-NA { background: #334155; color: #cbd5e1; }
    .badge-S2_BO { background: #15803d; color: #bbf7d0; border: 1px solid #4ade80; }
    .badge-S2_PRE { background: #0f766e; color: #99f6e4; border: 1px solid #2dd4bf; }
    .badge-S2 { background: #14532d; color: #86efac; }
    .badge-S1 { background: #713f12; color: #fde047; }
    .badge-S34 { background: #7f1d1d; color: #fca5a5; }
    .error-box { color: #fca5a5; background: #450a0a; border: 1px solid #991b1b; }
  </style>
</head>
<body>
  <div class="header-row">
    <h2>港股風險評分與北水監控</h2>
    <nav class="nav-links" aria-label="相關 Dashboard">
      <a class="nav-link" href="https://gtong814.github.io/hk-robotics-dashboard/" target="_blank" rel="noopener noreferrer">Robotics Dashboard</a>
      <a class="nav-link" href="https://gtong814.github.io/hsbio-dashboard/" target="_blank" rel="noopener noreferrer">HSBio Dashboard</a>
      <a class="nav-link" href="https://gtong814.github.io/hk-trampoline-hsbio-dashboard/" target="_blank" rel="noopener noreferrer">Trampoline + HSBIO</a>
    </nav>
  </div>

  <div class="meta-bar" id="meta-bar">
    <span>更新時間：<strong id="meta-updated">載入中...</strong></span>
    <span>股票數：<strong id="meta-universe">-</strong></span>
    <span>價數達標：<strong id="meta-bars">-</strong></span>
    <span>S2 突破：<strong id="meta-s2bo">0</strong></span>
    <span>S2 準突破：<strong id="meta-s2pre">0</strong></span>
    <span>北水分佈：OK <strong id="meta-ok">0</strong> / PARTIAL <strong id="meta-partial">0</strong> / NA <strong id="meta-na">0</strong></span>
  </div>

  <div class="filter-bar" id="flow-filter-bar">
    <button type="button" class="filter-btn active" data-flow="ALL">全部 (0)</button>
    <button type="button" class="filter-btn" data-flow="S2_BO">S2 突破 (0)</button>
    <button type="button" class="filter-btn" data-flow="S2_PRE">S2 準突破 (0)</button>
    <button type="button" class="filter-btn" data-flow="OK">OK 完整北水 (0)</button>
    <button type="button" class="filter-btn" data-flow="PARTIAL">PARTIAL 單邊 (0)</button>
    <button type="button" class="filter-btn" data-flow="NA">NA 缺資料 (0)</button>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th class="sortable" data-sort="ticker">代號<span class="sort-indicator"></span></th>
          <th>名稱</th>
          <th class="sortable" data-sort="source_label">來源<span class="sort-indicator"></span></th>
          <th class="sortable" data-sort="stage_status">Stage<span class="sort-indicator"></span></th>
          <th class="sortable" data-sort="risk_score_40_35_25">40/35/25 分<span class="sort-indicator"></span></th>
          <th class="sortable" data-sort="flow_status">Flow 狀態<span class="sort-indicator"></span></th>
          <th class="sortable sort-active" data-sort="final_score">最終分<span class="sort-indicator">▼</span></th>
        </tr>
      </thead>
      <tbody id="stock-tbody">
        <tr><td colspan="7">正在載入 data/latest.json ...</td></tr>
      </tbody>
    </table>
  </div>

  <script>
    let currentRows = [];
    let metaInfo = {};
    let flowFilter = "ALL";
    let sortState = { key: "final_score", dir: "desc" };

    function normalizeFlowStatus(r) {
      const s = String(r.flow_status || "NA").toUpperCase();
      return ["OK", "PARTIAL", "NA"].includes(s) ? s : "NA";
    }

    function isStage2Breakout(r) {
      return r.stage_status === "S2_BO" || r.stage2_breakout === true;
    }

    function isStage2PreBreakout(r) {
      return r.stage_status === "S2_PRE" || r.stage2_pre_breakout === true;
    }

    function renderFlowBadge(status) {
      return `<span class="badge badge-${status}">${status}</span>`;
    }

    function renderStageBadge(r) {
      const s = String(r.stage_status || "NA");
      if (isStage2Breakout(r)) return `<span class="badge badge-S2_BO">S2 突破</span>`;
      if (isStage2PreBreakout(r)) return `<span class="badge badge-S2_PRE">S2 準突破</span>`;
      if (s === "S2") return `<span class="badge badge-S2">S2</span>`;
      if (s === "S1") return `<span class="badge badge-S1">S1</span>`;
      if (s === "S3/4") return `<span class="badge badge-S34">S3/4</span>`;
      return `<span class="badge badge-NA">NA</span>`;
    }

    function fmtNum(v) {
      return (v === null || v === undefined || Number.isNaN(Number(v))) ? "-" : Number(v).toFixed(2);
    }

    function formatUpdatedAt(isoStr) {
      if (!isoStr) return "-";
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return isoStr;
      return d.toLocaleString("zh-HK", { hour12: false });
    }

    function updateMetaBar(counts) {
      document.getElementById("meta-updated").textContent = formatUpdatedAt(metaInfo.updated_at);
      document.getElementById("meta-universe").textContent = metaInfo.universe_count ?? currentRows.length;
      document.getElementById("meta-bars").textContent = metaInfo.bars_ok_count ?? "-";
      document.getElementById("meta-s2bo").textContent = counts.S2_BO ?? 0;
      document.getElementById("meta-s2pre").textContent = counts.S2_PRE ?? 0;
      document.getElementById("meta-ok").textContent = counts.OK ?? 0;
      document.getElementById("meta-partial").textContent = counts.PARTIAL ?? 0;
      document.getElementById("meta-na").textContent = counts.NA ?? 0;
    }

    function updateSortHeaders() {
      document.querySelectorAll("th.sortable").forEach(th => {
        const key = th.dataset.sort;
        const ind = th.querySelector(".sort-indicator");
        const active = sortState.key === key;
        th.classList.toggle("sort-active", active);
        if (ind) ind.textContent = active ? (sortState.dir === "asc" ? "▲" : "▼") : "";
      });
    }

    function updateFilterCounts(counts) {
      const labels = {
        ALL: "全部",
        S2_BO: "S2 突破",
        S2_PRE: "S2 準突破",
        OK: "OK 完整北水",
        PARTIAL: "PARTIAL 單邊",
        NA: "NA 缺資料"
      };
      document.querySelectorAll("#flow-filter-bar .filter-btn").forEach(btn => {
        const key = btn.dataset.flow;
        btn.textContent = `${labels[key]} (${counts[key] ?? 0})`;
        btn.classList.toggle("active", key === flowFilter);
      });
    }

    function sortRows(rows, key, dir) {
      const mul = dir === "asc" ? 1 : -1;
      return [...rows].sort((a, b) => {
        const va = a[key], vb = b[key];
        const aNull = va === null || va === undefined || va === "";
        const bNull = vb === null || vb === undefined || vb === "";
        if (aNull && bNull) return 0;
        if (aNull) return 1;
        if (bNull) return -1;
        if (typeof va === "number" && typeof vb === "number") return (va - vb) * mul;
        return String(va).localeCompare(String(vb)) * mul;
      });
    }

    function renderTable() {
      const counts = { ALL: currentRows.length, S2_BO: 0, S2_PRE: 0, OK: 0, PARTIAL: 0, NA: 0 };
      for (const r of currentRows) {
        counts[normalizeFlowStatus(r)] += 1;
        if (isStage2Breakout(r)) counts.S2_BO += 1;
        else if (isStage2PreBreakout(r)) counts.S2_PRE += 1;
      }

      updateMetaBar(counts);
      updateFilterCounts(counts);
      updateSortHeaders();

      const tbody = document.getElementById("stock-tbody");
      const filtered = flowFilter === "ALL"
        ? currentRows
        : flowFilter === "S2_BO"
          ? currentRows.filter(r => isStage2Breakout(r))
          : flowFilter === "S2_PRE"
            ? currentRows.filter(r => isStage2PreBreakout(r))
            : currentRows.filter(r => normalizeFlowStatus(r) === flowFilter);
      const sorted = sortRows(filtered, sortState.key, sortState.dir);

      if (!sorted.length) {
        tbody.innerHTML = `<tr><td colspan="7">目前沒有符合「${flowFilter}」條件的股票</td></tr>`;
        return;
      }
      tbody.innerHTML = sorted.map(r => {
        const status = normalizeFlowStatus(r);
        return `
          <tr>
            <td>${r.ticker ?? ""}</td>
            <td>${r.name ?? ""}</td>
            <td>${r.source_label ?? ""}</td>
            <td>${renderStageBadge(r)}</td>
            <td>${fmtNum(r.risk_score_40_35_25)}</td>
            <td>${renderFlowBadge(status)}</td>
            <td><strong>${fmtNum(r.final_score)}</strong></td>
          </tr>
        `;
      }).join("");
    }

    document.querySelectorAll("#flow-filter-bar .filter-btn").forEach(btn => {
      btn.addEventListener("click", () => { flowFilter = btn.dataset.flow; renderTable(); });
    });

    document.querySelectorAll("th.sortable").forEach(th => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        sortState.dir = (sortState.key === key && sortState.dir === "desc") ? "asc" : "desc";
        sortState.key = key;
        renderTable();
      });
    });

    fetch("./data/latest.json?t=" + Date.now())
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        if (Array.isArray(data)) {
          currentRows = data;
          metaInfo = { universe_count: data.length };
        } else {
          currentRows = data.rows || data.stocks || [];
          metaInfo = data;
        }
        renderTable();
      })
      .catch(err => {
        document.getElementById("meta-updated").textContent = "讀取失敗";
        document.getElementById("stock-tbody").innerHTML =
          `<tr><td colspan="7" class="error-box">無法載入 data/latest.json：${err.message}</td></tr>`;
      });
  </script>
</body>
</html>
