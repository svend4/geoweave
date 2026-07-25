(() => {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const API = {
    scene: "/api/scene",
    assembly: "/api/assembly",
    history: "/api/history",
    rebuild: "/api/demo/rebuild",
  };

  const els = Object.fromEntries(
    [
      "connectionBadge", "connectionText", "revisionValue", "hashValue",
      "rebuildButton", "sceneIdValue", "crsValue", "atlasMap", "mapViewport",
      "fogLayer", "fragmentLayer", "seamLayer", "labelLayer", "mapLoading",
      "mapEmpty", "zoomOutButton", "zoomInButton", "fitButton", "selectionTitle",
      "selectionDetail", "verificationBadge", "verificationMetrics",
      "verificationIssues", "hypothesisCount", "hypothesisList", "evidenceContent",
      "historyRevision", "historyList", "updatedAt", "toastRegion",
    ].map((id) => [id, document.getElementById(id)])
  );

  const state = {
    scene: null,
    assembly: null,
    history: null,
    view: { x: 0, y: 0, width: 1000, height: 650 },
    fittedView: null,
    selected: null,
    isDragging: false,
    pointer: null,
    loadToken: 0,
  };

  const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
  const percent = new Intl.NumberFormat("ru-RU", {
    style: "percent",
    maximumFractionDigits: 1,
  });
  const dateTime = new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "medium",
    timeStyle: "short",
  });

  function svg(tag, attributes = {}) {
    const node = document.createElementNS(NS, tag);
    Object.entries(attributes).forEach(([name, value]) => {
      if (value !== undefined && value !== null) node.setAttribute(name, String(value));
    });
    return node;
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clear(node) {
    node.replaceChildren();
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function finite(value, fallback = 0) {
    const result = Number(value);
    return Number.isFinite(result) ? result : fallback;
  }

  function shortHash(value) {
    if (!value || typeof value !== "string") return "—";
    return `${value.slice(0, 8)}…${value.slice(-6)}`;
  }

  function formatDate(value) {
    if (!value) return "Время не указано";
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? String(value) : dateTime.format(parsed);
  }

  function describeOperation(value) {
    return ({
      upsert: "обновление",
      delete: "удаление",
      move: "перемещение",
      style: "стиль",
    })[value] || value;
  }

  async function getJson(url, options = {}) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(url, {
        ...options,
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        signal: controller.signal,
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.detail || `HTTP ${response.status}`);
      }
      return payload;
    } catch (error) {
      if (error.name === "AbortError") throw new Error("API не ответил за 12 секунд");
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function setConnection(mode, text) {
    els.connectionBadge.className = `connection-badge is-${mode}`;
    els.connectionText.textContent = text;
  }

  function setLoading(active) {
    els.mapLoading.classList.toggle("is-visible", active);
    els.rebuildButton.disabled = active;
    els.rebuildButton.classList.toggle("is-busy", active);
    if (active) setConnection("loading", "Синхронизация…");
  }

  function showToast(message, tone = "success") {
    const toast = element("div", `toast toast-${tone}`);
    toast.setAttribute("role", tone === "error" ? "alert" : "status");
    toast.textContent = message;
    els.toastRegion.append(toast);
    requestAnimationFrame(() => toast.classList.add("is-visible"));
    window.setTimeout(() => {
      toast.classList.remove("is-visible");
      window.setTimeout(() => toast.remove(), 240);
    }, 3800);
  }

  function setView(view) {
    state.view = {
      x: finite(view.x),
      y: finite(view.y),
      width: Math.max(1, finite(view.width, 1000)),
      height: Math.max(1, finite(view.height, 650)),
    };
    const { x, y, width, height } = state.view;
    els.atlasMap.setAttribute("viewBox", `${x} ${y} ${width} ${height}`);
  }

  function fitMap() {
    if (state.fittedView) setView(state.fittedView);
  }

  function buildFittedView(bounds) {
    const minX = finite(bounds?.min_x);
    const minY = finite(bounds?.min_y);
    const maxX = finite(bounds?.max_x, minX + 1);
    const maxY = finite(bounds?.max_y, minY + 1);
    const width = Math.max(1, maxX - minX);
    const height = Math.max(1, maxY - minY);
    const pad = Math.max(34, Math.max(width, height) * 0.1);
    return {
      x: minX - pad,
      y: minY - pad,
      width: width + pad * 2,
      height: height + pad * 2,
    };
  }

  function zoomAt(factor, clientX, clientY) {
    const rect = els.atlasMap.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const u = clamp((clientX - rect.left) / rect.width, 0, 1);
    const v = clamp((clientY - rect.top) / rect.height, 0, 1);
    const nextWidth = clamp(state.view.width * factor, 70, 8000);
    const nextHeight = nextWidth * (state.view.height / state.view.width);
    const worldX = state.view.x + state.view.width * u;
    const worldY = state.view.y + state.view.height * v;
    setView({
      x: worldX - nextWidth * u,
      y: worldY - nextHeight * v,
      width: nextWidth,
      height: nextHeight,
    });
  }

  function points(coordinates) {
    return (coordinates || [])
      .filter((point) => Array.isArray(point) && point.length >= 2)
      .map((point) => `${finite(point[0])},${finite(point[1])}`)
      .join(" ");
  }

  function centroid(coordinates) {
    const usable = (coordinates || []).slice(0, -1);
    if (!usable.length) return [0, 0];
    return [
      usable.reduce((sum, point) => sum + finite(point[0]), 0) / usable.length,
      usable.reduce((sum, point) => sum + finite(point[1]), 0) / usable.length,
    ];
  }

  function featureEntries(type) {
    return Object.values(state.scene?.features || {}).filter(
      (feature) => feature?.properties?.type === type
    );
  }

  function fragmentById(id) {
    return (state.assembly?.fragments || []).find((fragment) => fragment.id === id);
  }

  function transformPoint(point, transform = {}) {
    const scale = finite(transform.scale, 1);
    const angle = finite(transform.rotation_deg) * Math.PI / 180;
    const x = finite(point[0]) * scale;
    const y = finite(point[1]) * scale;
    return [
      finite(transform.dx) + x * Math.cos(angle) - y * Math.sin(angle),
      finite(transform.dy) + x * Math.sin(angle) + y * Math.cos(angle),
    ];
  }

  function boundaryMidpoint(fragment, side) {
    if (!fragment?.placement?.transform) return null;
    const local = {
      top: [fragment.width / 2, 0],
      right: [fragment.width, fragment.height / 2],
      bottom: [fragment.width / 2, fragment.height],
      left: [0, fragment.height / 2],
    }[String(side || "").toLowerCase()];
    return local ? transformPoint(local, fragment.placement.transform) : null;
  }

  function hypothesisLine(hypothesis) {
    const source = fragmentById(hypothesis.source_fragment_id);
    const target = fragmentById(hypothesis.target_fragment_id);
    const start = boundaryMidpoint(source, hypothesis.evidence?.source_side);
    const end = boundaryMidpoint(target, hypothesis.evidence?.target_side);
    return start && end ? [start, end] : null;
  }

  function activateSelection(kind, id) {
    state.selected = { kind, id };
    document.querySelectorAll(".is-selected").forEach((item) => item.classList.remove("is-selected"));
    document.querySelectorAll(`[data-selection-id="${CSS.escape(id)}"]`).forEach((item) => {
      item.classList.add("is-selected");
    });

    if (kind === "hypothesis") {
      const hypothesis = (state.assembly?.hypotheses || []).find((item) => item.id === id);
      if (!hypothesis) return;
      els.selectionTitle.textContent = `${hypothesis.source_fragment_id} ↔ ${hypothesis.target_fragment_id}`;
      els.selectionDetail.textContent = `${hypothesis.source_edge_id} / ${hypothesis.target_edge_id} · уверенность ${percent.format(finite(hypothesis.confidence))}`;
      renderEvidence(hypothesis);
    } else {
      const feature = state.scene?.features?.[id];
      if (!feature) return;
      const props = feature.properties || {};
      els.selectionTitle.textContent = props.fragment_id || id;
      const provenance = props.provenance || {};
      els.selectionDetail.textContent = `Уверенность ${percent.format(finite(props.confidence))} · ${provenance.dataset || "источник не указан"}`;
      renderFragmentEvidence(feature);
    }
  }

  function bindSelectable(node, kind, id, label) {
    node.dataset.selectionId = id;
    node.setAttribute("tabindex", "0");
    node.setAttribute("role", "button");
    node.setAttribute("aria-label", label);
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      activateSelection(kind, id);
    });
    node.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activateSelection(kind, id);
      }
    });
  }

  function renderMap() {
    [els.fogLayer, els.fragmentLayer, els.seamLayer, els.labelLayer].forEach(clear);
    const fragments = featureEntries("fragment");
    const acceptedSeams = new Map(
      featureEntries("seam").map((feature) => [feature.properties?.hypothesis_id, feature])
    );

    fragments.forEach((feature, index) => {
      const coordinates = feature.geometry?.coordinates?.[0] || [];
      const confidence = clamp(finite(feature.properties?.confidence), 0, 1);
      const group = svg("g", { class: "fragment-group" });
      const polygon = svg("polygon", {
        points: points(coordinates),
        class: "fragment-shape",
        fill: feature.style?.fill || "#dbe9dc",
        stroke: feature.style?.stroke || "#456b5b",
        opacity: finite(feature.style?.opacity, 0.86),
      });
      group.append(polygon);
      bindSelectable(group, "fragment", feature.id, `Фрагмент ${feature.properties?.fragment_id || index + 1}, уверенность ${percent.format(confidence)}`);
      els.fragmentLayer.append(group);

      if (confidence < 0.88) {
        const fog = svg("polygon", {
          points: points(coordinates),
          class: "confidence-fog",
          opacity: clamp((0.9 - confidence) * 2.2, 0.08, 0.55),
        });
        els.fogLayer.append(fog);
      }

      const center = centroid(coordinates);
      const label = svg("text", { x: center[0], y: center[1], class: "fragment-label" });
      const name = String(feature.properties?.fragment_id || `F${index + 1}`).replace("fragment-", "");
      label.textContent = name;
      els.labelLayer.append(label);
    });

    (state.assembly?.hypotheses || [])
      .slice()
      .sort((a, b) => Number(a.accepted) - Number(b.accepted) || finite(a.confidence) - finite(b.confidence))
      .forEach((hypothesis) => {
        const accepted = Boolean(hypothesis.accepted);
        const feature = acceptedSeams.get(hypothesis.id);
        const coordinates = feature?.geometry?.coordinates || hypothesisLine(hypothesis);
        if (!coordinates) return;
        const group = svg("g", { class: `seam-group ${accepted ? "is-accepted" : "is-candidate"}` });
        const hit = svg("polyline", { points: points(coordinates), class: "seam-hit" });
        const line = svg("polyline", {
          points: points(coordinates),
          class: "seam-line",
          "stroke-width": accepted ? 2.2 + finite(hypothesis.confidence) * 2.4 : 1.6,
        });
        group.append(hit, line);
        bindSelectable(group, "hypothesis", hypothesis.id, `${accepted ? "Принятый стык" : "Гипотеза"} ${hypothesis.source_fragment_id} и ${hypothesis.target_fragment_id}, уверенность ${percent.format(finite(hypothesis.confidence))}`);
        els.seamLayer.append(group);
      });

    els.mapEmpty.classList.toggle("is-visible", fragments.length === 0);
    state.fittedView = buildFittedView(state.scene?.bounds || {});
    fitMap();
  }

  function metricRow(label, value, accent = false) {
    const row = document.createElement("div");
    if (accent) row.classList.add("is-accent");
    const dt = element("dt", null, label);
    const dd = element("dd", null, value);
    row.append(dt, dd);
    return row;
  }

  function renderVerification() {
    const verification = state.assembly?.verification || {};
    const valid = verification.valid === true;
    els.verificationBadge.className = `quality-badge ${valid ? "is-good" : "is-warning"}`;
    els.verificationBadge.textContent = valid ? "Проверено" : "Есть риски";
    clear(els.verificationMetrics);
    els.verificationMetrics.append(
      metricRow("Размещено", `${finite(verification.placed_count)} / ${finite(verification.fragment_count)}`, true),
      metricRow("Средняя уверенность", percent.format(finite(verification.mean_confidence))),
      metricRow("Площадь перекрытий", number.format(finite(verification.overlap_area))),
      metricRow("Доля разрывов", percent.format(finite(verification.gaps?.enclosure_ratio)))
    );

    clear(els.verificationIssues);
    const issues = [];
    (verification.unplaced || []).forEach((id) => issues.push(`Не размещён: ${id}`));
    (verification.overlaps || []).forEach((overlap) => {
      issues.push(`Перекрытие ${overlap.fragment_a} / ${overlap.fragment_b}: ${number.format(finite(overlap.area))}`);
    });
    if (!state.history?.replay_verified) issues.push("Повтор истории не подтверждён");
    if (!issues.length) {
      const item = element("li", "issue-ok", "Топология MVP и повтор истории согласованы.");
      els.verificationIssues.append(item);
    } else {
      issues.forEach((issue) => els.verificationIssues.append(element("li", "issue-warning", issue)));
    }
  }

  function hypothesisCard(hypothesis, rank) {
    const accepted = Boolean(hypothesis.accepted);
    const button = element("button", `hypothesis-card ${accepted ? "is-accepted" : ""}`);
    button.type = "button";
    button.dataset.selectionId = hypothesis.id;
    button.setAttribute("aria-label", `Открыть доказательства гипотезы ${rank}`);

    const top = element("span", "hypothesis-topline");
    top.append(
      element("span", `hypothesis-status ${accepted ? "status-accepted" : "status-alternative"}`, accepted ? "Принято" : "Альтернатива"),
      element("strong", "confidence-value", percent.format(finite(hypothesis.confidence)))
    );
    const route = element("span", "hypothesis-route");
    route.append(
      element("span", null, hypothesis.source_fragment_id),
      element("span", "route-arrow", "→"),
      element("span", null, hypothesis.target_fragment_id)
    );
    const edges = element("span", "hypothesis-edges", `${hypothesis.source_edge_id} ↔ ${hypothesis.target_edge_id}`);
    const meter = element("span", "confidence-meter");
    const fill = element("span", "confidence-meter-fill");
    fill.style.width = `${clamp(finite(hypothesis.confidence), 0, 1) * 100}%`;
    meter.append(fill);
    button.append(top, route, edges, meter);
    button.addEventListener("click", () => activateSelection("hypothesis", hypothesis.id));
    return button;
  }

  function renderHypotheses() {
    const hypotheses = (state.assembly?.hypotheses || []).slice().sort(
      (a, b) => Number(b.accepted) - Number(a.accepted) || finite(b.confidence) - finite(a.confidence)
    );
    els.hypothesisCount.textContent = String(hypotheses.length);
    clear(els.hypothesisList);
    if (!hypotheses.length) {
      els.hypothesisList.append(element("p", "rail-empty", "Гипотез пока нет."));
      return;
    }
    hypotheses.forEach((hypothesis, index) => els.hypothesisList.append(hypothesisCard(hypothesis, index + 1)));
    const initial = hypotheses.find((item) => item.accepted) || hypotheses[0];
    activateSelection("hypothesis", initial.id);
  }

  function scoreLabel(key) {
    return ({
      profile_rmse: "Сходство профиля",
      profile_correlation: "Корреляция формы",
      labels: "Совпадение подписей",
      boundary_confidence: "Качество границ",
    })[key] || key.replaceAll("_", " ");
  }

  function renderEvidence(hypothesis) {
    clear(els.evidenceContent);
    const intro = element("p", "evidence-summary");
    intro.textContent = hypothesis.accepted
      ? "Стык включён в текущую сборку. Исходные границы и компоненты оценки остаются доступными для аудита."
      : "Кандидат сохранён как альтернатива и не изменяет текущую карту.";
    els.evidenceContent.append(intro);

    const scoreList = element("dl", "score-list");
    Object.entries(hypothesis.component_scores || {}).forEach(([key, value]) => {
      const row = element("div", "score-row");
      const dt = element("dt", null, scoreLabel(key));
      const dd = element("dd");
      const meter = element("span", "score-meter");
      const fill = element("span", "score-fill");
      fill.style.width = `${clamp(finite(value), 0, 1) * 100}%`;
      meter.append(fill);
      dd.append(meter, element("span", "score-value", percent.format(finite(value))));
      row.append(dt, dd);
      scoreList.append(row);
    });
    els.evidenceContent.append(scoreList);

    const evidence = hypothesis.evidence || {};
    const facts = element("dl", "evidence-facts");
    const entries = [
      ["Matcher", evidence.matcher || "—"],
      ["Образцов профиля", evidence.profile_samples ?? "—"],
      ["Ориентация", evidence.target_profile_reversed ? "профиль развёрнут" : "прямая"],
      ["Решение сборщика", evidence.assembly_reason || "—"],
    ];
    entries.forEach(([label, value]) => facts.append(metricRow(label, String(value))));
    els.evidenceContent.append(facts);
  }

  function renderFragmentEvidence(feature) {
    clear(els.evidenceContent);
    const props = feature.properties || {};
    const provenance = props.provenance || {};
    els.evidenceContent.append(element("p", "evidence-summary", "Фрагмент — первичный объект карты. Его геометрия, источник и положение связаны стабильным feature ID."));
    const facts = element("dl", "evidence-facts");
    [
      ["Feature ID", feature.id],
      ["Источник", props.source_uri || "—"],
      ["Набор данных", provenance.dataset || "—"],
      ["Тип данных", provenance.kind || "—"],
      ["Лицензия", provenance.license || "—"],
    ].forEach(([label, value]) => facts.append(metricRow(label, String(value))));
    els.evidenceContent.append(facts);
  }

  function renderHistory() {
    const history = state.history || {};
    els.historyRevision.textContent = `r${finite(history.current_revision)}`;
    clear(els.historyList);
    const deltas = (history.deltas || []).slice().sort((a, b) => finite(b.new_revision) - finite(a.new_revision));
    if (!deltas.length) {
      els.historyList.append(element("li", "rail-empty", "Изменений пока нет."));
      return;
    }
    deltas.forEach((delta) => {
      const item = element("li", "history-item");
      const marker = element("span", "history-marker", `r${finite(delta.new_revision)}`);
      const body = element("div", "history-body");
      const title = element("strong", null, `${delta.operations?.length || 0} операций · ${delta.author || "неизвестный автор"}`);
      const operationKinds = [...new Set((delta.operations || []).map((op) => describeOperation(op.op)))];
      const detail = element("span", null, operationKinds.join(", ") || "ревизия без операций");
      const time = element("time", null, formatDate(delta.created_at));
      if (delta.created_at) time.dateTime = delta.created_at;
      const hash = element("code", null, shortHash(delta.new_hash));
      body.append(title, detail, time, hash);
      item.append(marker, body);
      els.historyList.append(item);
    });
  }

  function renderMetadata() {
    const scene = state.scene || {};
    els.revisionValue.textContent = scene.revision ?? "—";
    els.hashValue.textContent = shortHash(scene.hash);
    els.hashValue.title = scene.hash || "Хеш отсутствует";
    els.sceneIdValue.textContent = `Сцена ${scene.scene_id || "—"}`;
    els.crsValue.textContent = `CRS ${scene.crs || "—"}`;
    els.updatedAt.textContent = `Обновлено ${formatDate(state.assembly?.generated_at)}`;
  }

  function renderAll() {
    renderMetadata();
    renderMap();
    renderVerification();
    renderHypotheses();
    renderHistory();
  }

  async function loadAll({ announce = false } = {}) {
    const token = ++state.loadToken;
    setLoading(true);
    try {
      const [scene, assembly, history] = await Promise.all([
        getJson(API.scene),
        getJson(API.assembly),
        getJson(API.history),
      ]);
      if (token !== state.loadToken) return;
      state.scene = scene;
      state.assembly = assembly;
      state.history = history;
      renderAll();
      setConnection("online", "API подключён");
      if (announce) showToast(`Загружена ревизия ${scene.revision}`);
    } catch (error) {
      if (token !== state.loadToken) return;
      setConnection("error", "API недоступен");
      els.mapEmpty.classList.add("is-visible");
      els.mapEmpty.querySelector("strong").textContent = "Не удалось загрузить атлас";
      els.mapEmpty.querySelector("span").textContent = error.message;
      showToast(`Ошибка загрузки: ${error.message}`, "error");
    } finally {
      if (token === state.loadToken) setLoading(false);
    }
  }

  async function rebuild() {
    els.rebuildButton.disabled = true;
    els.rebuildButton.classList.add("is-busy");
    setConnection("loading", "Пересборка…");
    try {
      const result = await getJson(API.rebuild, {
        method: "POST",
        body: JSON.stringify({ author: "evidence-viewer" }),
      });
      await loadAll();
      showToast(`Демо пересобрано: ревизия ${result.revision}, повтор ${result.replay_verified ? "подтверждён" : "не подтверждён"}`);
    } catch (error) {
      setConnection("error", "Ошибка пересборки");
      showToast(`Пересборка не выполнена: ${error.message}`, "error");
    } finally {
      els.rebuildButton.disabled = false;
      els.rebuildButton.classList.remove("is-busy");
    }
  }

  function setupMapControls() {
    els.zoomInButton.addEventListener("click", () => {
      const rect = els.atlasMap.getBoundingClientRect();
      zoomAt(0.78, rect.left + rect.width / 2, rect.top + rect.height / 2);
    });
    els.zoomOutButton.addEventListener("click", () => {
      const rect = els.atlasMap.getBoundingClientRect();
      zoomAt(1.28, rect.left + rect.width / 2, rect.top + rect.height / 2);
    });
    els.fitButton.addEventListener("click", fitMap);
    els.atlasMap.addEventListener("wheel", (event) => {
      event.preventDefault();
      zoomAt(event.deltaY > 0 ? 1.12 : 0.89, event.clientX, event.clientY);
    }, { passive: false });

    els.atlasMap.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || event.target.closest("[data-selection-id]")) return;
      state.isDragging = true;
      state.pointer = { x: event.clientX, y: event.clientY, view: { ...state.view } };
      els.atlasMap.setPointerCapture(event.pointerId);
      els.atlasMap.classList.add("is-dragging");
    });
    els.atlasMap.addEventListener("pointermove", (event) => {
      if (!state.isDragging || !state.pointer) return;
      const rect = els.atlasMap.getBoundingClientRect();
      setView({
        ...state.pointer.view,
        x: state.pointer.view.x - (event.clientX - state.pointer.x) * state.pointer.view.width / rect.width,
        y: state.pointer.view.y - (event.clientY - state.pointer.y) * state.pointer.view.height / rect.height,
      });
    });
    const endDrag = (event) => {
      if (!state.isDragging) return;
      state.isDragging = false;
      state.pointer = null;
      els.atlasMap.classList.remove("is-dragging");
      if (els.atlasMap.hasPointerCapture(event.pointerId)) els.atlasMap.releasePointerCapture(event.pointerId);
    };
    els.atlasMap.addEventListener("pointerup", endDrag);
    els.atlasMap.addEventListener("pointercancel", endDrag);
    els.atlasMap.addEventListener("click", (event) => {
      if (event.target === els.atlasMap || event.target.classList.contains("map-paper") || event.target.classList.contains("map-grid")) {
        document.querySelectorAll(".is-selected").forEach((item) => item.classList.remove("is-selected"));
      }
    });
  }

  function setupKeyboard() {
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        state.selected = null;
        document.querySelectorAll(".is-selected").forEach((item) => item.classList.remove("is-selected"));
        els.selectionTitle.textContent = "Ничего не выбрано";
        els.selectionDetail.textContent = "Выберите фрагмент или линию стыка на карте.";
      }
    });
  }

  els.rebuildButton.addEventListener("click", rebuild);
  setupMapControls();
  setupKeyboard();
  loadAll();
})();
