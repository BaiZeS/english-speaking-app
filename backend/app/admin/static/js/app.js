/**
 * 视频课管理后台交互逻辑（纯原生 ES Module，无外部依赖）。
 * 仅通过同源 cookie 与管理端接口通信。
 */
import { ApiError, apiRequest, uploadLessonVideo } from "./api.js";

const DEFAULT_MASK = { top: 0.78, bottom: 1.0 };
const ROLE_KEY_RE = /^[a-z0-9_]+$/;

class ValidationError extends Error {}

const $ = (id) => document.getElementById(id);
const el = {
  bootLoading: $("boot-loading"),
  viewLogin: $("view-login"),
  viewList: $("view-list"),
  viewEditor: $("view-editor"),
  loginForm: $("login-form"),
  loginPassword: $("login-password"),
  togglePassword: $("toggle-password"),
  passwordToggleIcon: $("password-toggle-icon"),
  loginError: $("login-error"),
  loginSubmit: $("login-submit"),
  listRefreshBtn: $("list-refresh-btn"),
  newLessonBtn: $("new-lesson-btn"),
  listLogoutBtn: $("list-logout-btn"),
  listSummary: $("list-summary"),
  listAlert: $("list-alert"),
  listLoading: $("list-loading"),
  listEmpty: $("list-empty"),
  listEmptyNewBtn: $("list-empty-new-btn"),
  listErrorBlock: $("list-error-block"),
  listErrorText: $("list-error-text"),
  listRetryBtn: $("list-retry-btn"),
  listTableWrap: $("list-table-wrap"),
  lessonTbody: $("lesson-tbody"),
  editorBackBtn: $("editor-back-btn"),
  editorLogoutBtn: $("editor-logout-btn"),
  editorTitle: $("editor-title"),
  editorStatusBadge: $("editor-status-badge"),
  editorDirty: $("editor-dirty"),
  editorSubtitle: $("editor-subtitle"),
  editorAlignBtn: $("editor-align-btn"),
  editorAlignLabel: $("editor-align-label"),
  editorSaveBtn: $("editor-save-btn"),
  editorSaveLabel: $("editor-save-label"),
  editorPublishBtn: $("editor-publish-btn"),
  editorPublishLabel: $("editor-publish-label"),
  editorAlert: $("editor-alert"),
  scriptCard: $("script-card"),
  scriptFileInput: $("script-file-input"),
  scriptFileBtn: $("script-file-btn"),
  scriptFileName: $("script-file-name"),
  scriptJson: $("script-json"),
  scriptError: $("script-error"),
  scriptOk: $("script-ok"),
  scriptApplyBtn: $("script-apply-btn"),
  fieldBook: $("field-book"),
  fieldBookHint: $("field-book-hint"),
  fieldLessonNo: $("field-lesson-no"),
  fieldLessonNoHint: $("field-lesson-no-hint"),
  fieldTitleEn: $("field-title-en"),
  fieldTitleZh: $("field-title-zh"),
  rolesCount: $("roles-count"),
  addRoleBtn: $("add-role-btn"),
  rolesTableWrap: $("roles-table-wrap"),
  rolesTbody: $("roles-tbody"),
  rolesEmpty: $("roles-empty"),
  rolesError: $("roles-error"),
  turnsSummary: $("turns-summary"),
  addTurnBtn: $("add-turn-btn"),
  turnsTableWrap: $("turns-table-wrap"),
  turnsTbody: $("turns-tbody"),
  turnsEmpty: $("turns-empty"),
  previewCard: $("preview-card"),
  videoStateText: $("video-state-text"),
  videoFrame: $("video-frame"),
  player: $("player"),
  maskOverlay: $("mask-overlay"),
  videoEmpty: $("video-empty"),
  videoEmptyText: $("video-empty-text"),
  videoEmptySub: $("video-empty-sub"),
  videoError: $("video-error"),
  playerControls: $("player-controls"),
  previewPlayBtn: $("preview-play-btn"),
  previewPlayIcon: $("preview-play-icon"),
  previewSeek: $("preview-seek"),
  previewTime: $("preview-time"),
  previewRangeHint: $("preview-range-hint"),
  videoFileInput: $("video-file-input"),
  videoPickBtn: $("video-pick-btn"),
  videoPickLabel: $("video-pick-label"),
  videoPending: $("video-pending"),
  videoPendingName: $("video-pending-name"),
  videoPendingSize: $("video-pending-size"),
  videoPendingClear: $("video-pending-clear"),
  videoUploadBtn: $("video-upload-btn"),
  videoUploadLabel: $("video-upload-label"),
  uploadProgress: $("upload-progress"),
  uploadProgressFill: $("upload-progress-fill"),
  uploadProgressText: $("upload-progress-text"),
  videoUploadHint: $("video-upload-hint"),
  maskResetBtn: $("mask-reset-btn"),
  maskTopRange: $("mask-top-range"),
  maskTop: $("mask-top"),
  maskBottomRange: $("mask-bottom-range"),
  maskBottom: $("mask-bottom"),
  maskError: $("mask-error"),
  toastRegion: $("toast-region"),
};

/* ================= 工具函数 ================= */

function esc(value) {
  return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, (ch) => {
    if (ch === "&") return "&amp;";
    if (ch === "<") return "&lt;";
    if (ch === ">") return "&gt;";
    if (ch === '"') return "&quot;";
    return "&#39;";
  });
}

function clampNumber(value, min, max) {
  const n = Number(value);
  if (!Number.isFinite(n)) return min;
  return Math.min(max, Math.max(min, n));
}

function formatMaskNumber(value) {
  if (!Number.isFinite(value)) return "";
  return String(Math.round(value * 10000) / 10000);
}

function normalizeTimeValue(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function normalizeMaskValue(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? Math.round(n * 10000) / 10000 : null;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function formatDateTime(value) {
  if (!value) return "—";
  let s = String(value).trim();
  if (!s) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    s = s + "T00:00:00Z";
  } else if (!/[zZ]$|[+-]\d{2}:?\d{2}$/.test(s)) {
    s = s.includes("T") ? s + "Z" : s.replace(" ", "T") + "Z";
  }
  const date = new Date(s);
  if (Number.isNaN(date.getTime())) return String(value);
  const pad = (n) => String(n).padStart(2, "0");
  return (
    date.getFullYear() +
    "-" +
    pad(date.getMonth() + 1) +
    "-" +
    pad(date.getDate()) +
    " " +
    pad(date.getHours()) +
    ":" +
    pad(date.getMinutes())
  );
}

function formatClock(seconds) {
  let totalMs = Math.round((Number.isFinite(seconds) && seconds > 0 ? seconds : 0) * 1000);
  const minutes = Math.floor(totalMs / 60000);
  const secs = Math.floor((totalMs % 60000) / 1000);
  const ms = totalMs % 1000;
  return minutes + ":" + String(secs).padStart(2, "0") + "." + String(ms).padStart(3, "0");
}

function setInlineError(element, message) {
  if (message) {
    element.textContent = message;
    element.hidden = false;
  } else {
    element.textContent = "";
    element.hidden = true;
  }
}

/* ================= 状态 ================= */

function blankLesson() {
  return {
    book: "",
    lesson_no: "",
    title_en: "",
    title_zh: "",
    roles: [],
    turns: [],
    mask: { top: DEFAULT_MASK.top, bottom: DEFAULT_MASK.bottom },
    status: "draft",
    video_url: "",
    updated_at: null,
  };
}

function createEditorState() {
  return {
    mode: "new",
    id: null,
    lesson: blankLesson(),
    serverSnapshot: null,
    pendingVideoFile: null,
    uploadInProgress: false,
    busy: false,
    action: null,
    videoVersion: 0,
    previewRange: null,
    rangeRaf: 0,
    seekDragging: false,
  };
}

const state = {
  view: "boot",
  authReturnView: null,
  loginBusy: false,
  list: { lessons: [], loaded: false, loading: false, loadingDetail: false },
  editor: createEditorState(),
};

function canonicalEditable(lesson) {
  return {
    title_en: String(lesson.title_en || "").trim(),
    title_zh: String(lesson.title_zh || "").trim(),
    roles: (lesson.roles || []).map((role) => ({
      key: String(role.key || "").trim(),
      name_en: String(role.name_en || "").trim(),
      name_zh: String(role.name_zh || "").trim(),
    })),
    turns: (lesson.turns || []).map((turn) => ({
      key: String(turn.key || "").trim(),
      role_key: String(turn.role_key || "").trim(),
      text_en: String(turn.text_en || "").trim(),
      text_zh: String(turn.text_zh || "").trim(),
      start_ms: normalizeTimeValue(turn.start_ms),
      end_ms: normalizeTimeValue(turn.end_ms),
    })),
    mask: {
      top: normalizeMaskValue(lesson.mask ? lesson.mask.top : null),
      bottom: normalizeMaskValue(lesson.mask ? lesson.mask.bottom : null),
    },
  };
}

function dirtySnapshot() {
  const ed = state.editor;
  const snapshot = canonicalEditable(ed.lesson);
  if (ed.mode === "new") {
    snapshot.book = String(ed.lesson.book || "").trim();
    snapshot.lesson_no = String(ed.lesson.lesson_no || "").trim();
  }
  return JSON.stringify(snapshot);
}

function isDirty() {
  const ed = state.editor;
  return ed.serverSnapshot !== null && dirtySnapshot() !== ed.serverSnapshot;
}

function hasUnsavedChanges() {
  return isDirty() || Boolean(state.editor.pendingVideoFile);
}

function recordServerSnapshot() {
  state.editor.serverSnapshot = dirtySnapshot();
}

function normalizeServerLesson(detail) {
  const data = detail && typeof detail === "object" ? detail : {};
  const roles = Array.isArray(data.roles)
    ? data.roles.map((role) => ({
        key: String(role && role.key !== undefined && role.key !== null ? role.key : ""),
        name_en: String(role && role.name_en !== undefined && role.name_en !== null ? role.name_en : ""),
        name_zh: String(role && role.name_zh !== undefined && role.name_zh !== null ? role.name_zh : ""),
      }))
    : [];
  const turns = Array.isArray(data.turns)
    ? data.turns.map((turn, index) => ({
        key: String(turn && turn.key !== undefined && turn.key !== null ? turn.key : "t" + (index + 1)),
        role_key: String(turn && turn.role_key !== undefined && turn.role_key !== null ? turn.role_key : ""),
        text_en: String(turn && turn.text_en !== undefined && turn.text_en !== null ? turn.text_en : ""),
        text_zh: String(turn && turn.text_zh !== undefined && turn.text_zh !== null ? turn.text_zh : ""),
        start_ms: normalizeTimeValue(turn ? turn.start_ms : null),
        end_ms: normalizeTimeValue(turn ? turn.end_ms : null),
      }))
    : [];
  const maskTop = data.mask && data.mask.top !== undefined && data.mask.top !== null ? data.mask.top : DEFAULT_MASK.top;
  const maskBottom = data.mask && data.mask.bottom !== undefined && data.mask.bottom !== null ? data.mask.bottom : DEFAULT_MASK.bottom;
  return {
    book: String(data.book !== undefined && data.book !== null ? data.book : ""),
    lesson_no: data.lesson_no !== undefined && data.lesson_no !== null ? String(data.lesson_no) : "",
    title_en: String(data.title_en !== undefined && data.title_en !== null ? data.title_en : ""),
    title_zh: String(data.title_zh !== undefined && data.title_zh !== null ? data.title_zh : ""),
    roles: roles,
    turns: turns,
    mask: { top: normalizeMaskValue(maskTop), bottom: normalizeMaskValue(maskBottom) },
    status: data.status === "published" ? "published" : "draft",
    video_url: String(data.video_url !== undefined && data.video_url !== null ? data.video_url : ""),
    updated_at: data.updated_at || null,
  };
}

function setLessonFromDetail(detail) {
  const ed = state.editor;
  ed.lesson = normalizeServerLesson(detail);
  if (detail && detail.id) ed.id = detail.id;
  recordServerSnapshot();
}

function applyMediaFromDetail(detail) {
  if (!detail || typeof detail !== "object") return;
  const ed = state.editor;
  if (typeof detail.video_url === "string") ed.lesson.video_url = detail.video_url;
  if (detail.updated_at) ed.lesson.updated_at = detail.updated_at;
  if (detail.status === "published" || detail.status === "draft") ed.lesson.status = detail.status;
}

/* ================= 提示 / Toast ================= */

const ALERT_ICONS = { error: "alert", warning: "alert", success: "check", info: "info" };
const TOAST_ICONS = { error: "alert", warning: "alert", success: "check", info: "info" };

function setAlert(element, message, type) {
  if (!message) {
    hideAlert(element);
    return;
  }
  const alertType = type || "error";
  element.hidden = false;
  element.className = "alert alert-" + alertType;
  element.innerHTML =
    '<svg class="icon alert-icon" aria-hidden="true"><use href="#icon-' +
    (ALERT_ICONS[alertType] || "info") +
    '"></use></svg>' +
    '<span class="alert-text"></span>' +
    '<button type="button" class="icon-btn alert-close" aria-label="关闭提示" title="关闭">' +
    '<svg class="icon"><use href="#icon-x"></use></svg></button>';
  element.querySelector(".alert-text").textContent = message;
  const closeBtn = element.querySelector(".alert-close");
  if (closeBtn) {
    closeBtn.addEventListener("click", () => hideAlert(element));
  }
}

function hideAlert(element) {
  element.hidden = true;
  element.className = "alert";
  element.innerHTML = "";
}

function showEditorAlert(message, type) {
  setAlert(el.editorAlert, message, type || "error");
  if (el.editorAlert.hidden) return;
  const rect = el.editorAlert.getBoundingClientRect();
  if (rect.top < 70 || rect.top > window.innerHeight - 80) {
    el.editorAlert.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

function showListAlert(message, type) {
  setAlert(el.listAlert, message, type || "error");
}

function showToast(message, type, duration) {
  const toastType = type || "info";
  const region = el.toastRegion;
  while (region.children.length >= 4) {
    region.firstElementChild.remove();
  }
  const toast = document.createElement("div");
  toast.className = "toast toast-" + toastType;
  toast.title = "点击关闭";
  toast.setAttribute("role", toastType === "error" ? "alert" : "status");
  toast.innerHTML =
    '<svg class="icon" aria-hidden="true"><use href="#icon-' +
    (TOAST_ICONS[toastType] || "info") +
    '"></use></svg><span class="toast-text"></span>';
  toast.querySelector(".toast-text").textContent = message;
  let removed = false;
  const remove = () => {
    if (removed || !toast.isConnected) return;
    removed = true;
    toast.classList.add("is-leaving");
    setTimeout(() => toast.remove(), 200);
  };
  toast.addEventListener("click", remove);
  region.appendChild(toast);
  setTimeout(remove, typeof duration === "number" ? duration : 3800);
}

/* ================= 视图切换与鉴权 ================= */

function showView(name) {
  state.view = name;
  el.viewLogin.hidden = name !== "login";
  el.viewList.hidden = name !== "list";
  el.viewEditor.hidden = name !== "editor";
  el.bootLoading.hidden = true;
}

function handleUnauthorized() {
  if (state.view === "login") return;
  state.authReturnView = state.view === "editor" ? "editor" : null;
  cancelAnimationFrame(state.editor.rangeRaf);
  state.editor.rangeRaf = 0;
  try {
    el.player.pause();
  } catch (err) {
    /* ignore */
  }
  showView("login");
  showLoginError("登录已过期，请重新登录。");
  el.loginPassword.value = "";
  setTimeout(() => {
    try {
      el.loginPassword.focus();
    } catch (err) {
      /* ignore */
    }
  }, 0);
}

async function apiCall(path, options) {
  try {
    return await apiRequest(path, options);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      handleUnauthorized();
      err.handled = true;
    }
    throw err;
  }
}

function handleEditorError(err) {
  if (!err || err.handled) return;
  if (err instanceof ApiError && err.status === 401) {
    handleUnauthorized();
    return;
  }
  showEditorAlert(err.message || "操作失败，请稍后重试。", "error");
}

function showLoginError(message) {
  if (!message) {
    el.loginError.hidden = true;
    el.loginError.textContent = "";
  } else {
    el.loginError.hidden = false;
    el.loginError.textContent = message;
  }
}

function updatePasswordToggleUI(visible) {
  el.passwordToggleIcon.setAttribute("href", visible ? "#icon-eye-off" : "#icon-eye");
  el.togglePassword.setAttribute("aria-pressed", String(visible));
  el.togglePassword.setAttribute("aria-label", visible ? "隐藏密码" : "显示密码");
  el.togglePassword.title = visible ? "隐藏密码" : "显示密码";
}

function setLoginBusy(busy) {
  state.loginBusy = busy;
  el.loginSubmit.disabled = busy;
  el.loginSubmit.textContent = busy ? "登录中…" : "登录";
  el.loginPassword.disabled = busy;
  el.togglePassword.disabled = busy;
}

async function handleLoginSubmit(event) {
  event.preventDefault();
  if (state.loginBusy) return;
  const password = el.loginPassword.value;
  if (!password) {
    showLoginError("请输入管理密码。");
    el.loginPassword.focus();
    return;
  }
  showLoginError("");
  setLoginBusy(true);
  try {
    await apiRequest("/login", { method: "POST", body: { password: password } });
    el.loginPassword.value = "";
    el.loginPassword.type = "password";
    updatePasswordToggleUI(false);
    const returnView = state.authReturnView;
    state.authReturnView = null;
    if (returnView === "editor") {
      showView("editor");
      renderEditorHeader();
      updateActionButtons();
      syncVideoUI();
      showToast("已重新登录，可继续操作。", "success");
    } else {
      await enterListView();
    }
  } catch (err) {
    showLoginError((err && err.message) || "登录失败，请稍后重试。");
  } finally {
    setLoginBusy(false);
  }
}

function resetClientState() {
  cancelAnimationFrame(state.editor.rangeRaf);
  try {
    el.player.pause();
  } catch (err) {
    /* ignore */
  }
  try {
    el.player.removeAttribute("src");
    el.player.load();
  } catch (err) {
    /* ignore */
  }
  state.editor = createEditorState();
  state.list = { lessons: [], loaded: false, loading: false, loadingDetail: false };
  state.authReturnView = null;
}

async function handleLogout() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  if (state.view === "editor" && hasUnsavedChanges() && !window.confirm("当前有未保存的修改，确定退出登录吗？")) {
    return;
  }
  try {
    await apiRequest("/logout", { method: "POST" });
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) {
      const message = (err && err.message) || "退出登录失败，请重试。";
      if (state.view === "list") showListAlert(message, "error");
      else if (state.view === "editor") showEditorAlert(message, "error");
      return;
    }
  }
  resetClientState();
  showView("login");
  showLoginError("");
  el.loginPassword.value = "";
  el.loginPassword.type = "password";
  updatePasswordToggleUI(false);
  showToast("已退出登录。", "info");
  setTimeout(() => {
    try {
      el.loginPassword.focus();
    } catch (err) {
      /* ignore */
    }
  }, 0);
}

/* ================= 课程列表 ================= */

async function enterListView() {
  stopVideoPlayback();
  showView("list");
  window.scrollTo(0, 0);
  await loadLessons();
}

async function loadLessons() {
  if (state.list.loading) return;
  state.list.loading = true;
  const refreshSpan = el.listRefreshBtn.querySelector("span");
  el.listRefreshBtn.disabled = true;
  if (refreshSpan) refreshSpan.textContent = "刷新中…";
  hideAlert(el.listAlert);
  if (!state.list.loaded) {
    el.listLoading.hidden = false;
    el.listEmpty.hidden = true;
    el.listErrorBlock.hidden = true;
    el.listTableWrap.hidden = true;
    el.listSummary.textContent = "正在加载课程…";
  } else {
    el.listErrorBlock.hidden = true;
  }
  try {
    const data = await apiCall("/lessons", { method: "GET" });
    state.list.lessons = Array.isArray(data && data.lessons) ? data.lessons : [];
    state.list.loaded = true;
    renderLessonList();
  } catch (err) {
    if (!err || !err.handled) {
      const message = (err && err.message) || "加载课程列表失败，请稍后重试。";
      showListAlert(message, "error");
      if (!state.list.loaded) {
        el.listSummary.textContent = "课程列表加载失败";
        el.listLoading.hidden = true;
        el.listEmpty.hidden = true;
        el.listTableWrap.hidden = true;
        el.listErrorBlock.hidden = false;
        el.listErrorText.textContent = message;
      }
    }
  } finally {
    state.list.loading = false;
    el.listRefreshBtn.disabled = false;
    if (refreshSpan) refreshSpan.textContent = "刷新";
    el.listLoading.hidden = true;
  }
}

function renderLessonList() {
  const lessons = state.list.lessons.slice().sort((a, b) => {
    const bookA = String((a && a.book) || "");
    const bookB = String((b && b.book) || "");
    if (bookA !== bookB) return bookA.localeCompare(bookB);
    return Number((a && a.lesson_no) || 0) - Number((b && b.lesson_no) || 0);
  });
  const total = lessons.length;
  const published = lessons.filter((lesson) => lesson && lesson.status === "published").length;
  const drafts = total - published;
  el.listSummary.textContent = total
    ? "共 " + total + " 门课程 · " + published + " 门已发布 · " + drafts + " 门草稿"
    : "暂无课程";
  el.listLoading.hidden = true;
  el.listErrorBlock.hidden = true;
  if (!total) {
    el.lessonTbody.innerHTML = "";
    el.listEmpty.hidden = false;
    el.listTableWrap.hidden = true;
    return;
  }
  el.listEmpty.hidden = true;
  el.listTableWrap.hidden = false;
  el.lessonTbody.innerHTML = lessons
    .map((lesson) => {
      const id = String((lesson && lesson.id) || "");
      const isPublished = lesson && lesson.status === "published";
      const statusClass = isPublished ? "badge-published" : "badge-draft";
      const statusText = isPublished ? "已发布" : "草稿";
      const book = String((lesson && lesson.book) || "");
      const no = lesson && lesson.lesson_no !== null && lesson.lesson_no !== undefined ? lesson.lesson_no : "?";
      const titleEn = String((lesson && lesson.title_en) || "");
      const titleZh = String((lesson && lesson.title_zh) || "");
      const turnCount = lesson && lesson.turn_count !== undefined && lesson.turn_count !== null ? lesson.turn_count : 0;
      const roleCount = lesson && lesson.role_count !== undefined && lesson.role_count !== null ? lesson.role_count : 0;
      return (
        "<tr>" +
        '<td><span class="lesson-no">第 ' + esc(no) + ' 课</span>' +
        (book ? '<span class="lesson-book">' + esc(book) + "</span>" : "") +
        "</td>" +
        '<td class="lesson-title-en">' + esc(titleEn || "—") + "</td>" +
        "<td>" + esc(titleZh || "—") + "</td>" +
        '<td><span class="badge ' + statusClass + '">' + statusText + "</span></td>" +
        '<td class="num">' + esc(turnCount) + "</td>" +
        '<td class="num">' + esc(roleCount) + "</td>" +
        '<td><span class="lesson-updated">' + esc(formatDateTime(lesson && lesson.updated_at)) + "</span></td>" +
        '<td class="actions-col"><button type="button" class="btn btn-secondary btn-sm" data-edit-id="' +
        esc(id) +
        '">编辑</button></td>' +
        "</tr>"
      );
    })
    .join("");
}

async function openExistingLesson(id) {
  if (!id || state.list.loadingDetail) return;
  state.list.loadingDetail = true;
  hideAlert(el.listAlert);
  const buttons = Array.from(el.lessonTbody.querySelectorAll("[data-edit-id]"));
  buttons.forEach((button) => {
    button.disabled = true;
  });
  try {
    const detail = await apiCall("/lessons/" + encodeURIComponent(id), { method: "GET" });
    openEditorWithLesson(detail);
  } catch (err) {
    if (err && err.handled) return;
    showListAlert((err && err.message) || "加载课程详情失败，请稍后重试。", "error");
  } finally {
    state.list.loadingDetail = false;
    buttons.forEach((button) => {
      if (button.isConnected) button.disabled = false;
    });
  }
}

/* ================= 视频播放器与遮挡预览 ================= */

function buildVideoSrc(url) {
  if (!url) return "";
  try {
    const parsed = new URL(url, window.location.href);
    parsed.searchParams.set("_v", String(state.editor.videoVersion));
    return parsed.toString();
  } catch (err) {
    return url;
  }
}

function updatePlayButtonUI() {
  const paused = el.player.paused || el.player.ended;
  el.previewPlayIcon.setAttribute("href", paused ? "#icon-play" : "#icon-pause");
  el.previewPlayBtn.setAttribute("aria-label", paused ? "播放" : "暂停");
  el.previewPlayBtn.title = paused ? "播放" : "暂停";
}

function updateTimeUI() {
  const player = el.player;
  const cur = Number.isFinite(player.currentTime) ? player.currentTime : 0;
  const dur = Number.isFinite(player.duration) && player.duration > 0 ? player.duration : 0;
  el.previewTime.textContent = formatClock(cur) + " / " + formatClock(dur);
  el.previewSeek.max = String(dur);
  if (!state.editor.seekDragging) {
    el.previewSeek.value = String(Math.min(cur, dur || cur));
  }
}

function clearPreviewRange() {
  cancelAnimationFrame(state.editor.rangeRaf);
  state.editor.rangeRaf = 0;
  state.editor.previewRange = null;
  if (el.previewRangeHint) {
    el.previewRangeHint.hidden = true;
    el.previewRangeHint.textContent = "";
  }
  if (el.turnsTbody) {
    el.turnsTbody.querySelectorAll("tr.is-previewing").forEach((row) => row.classList.remove("is-previewing"));
  }
}

function updatePreviewRangeHint(loading) {
  const range = state.editor.previewRange;
  if (!range) {
    el.previewRangeHint.hidden = true;
    el.previewRangeHint.textContent = "";
    return;
  }
  el.previewRangeHint.hidden = false;
  el.previewRangeHint.textContent = loading
    ? "正在加载视频，准备试看第 " + (range.index + 1) + " 轮…"
    : "正在试看第 " + (range.index + 1) + " 轮（" + range.startMs + " – " + range.endMs + " ms）";
}

function startRangeWatch() {
  cancelAnimationFrame(state.editor.rangeRaf);
  const tick = () => {
    const range = state.editor.previewRange;
    if (!range || el.player.paused) return;
    if (el.player.currentTime * 1000 >= range.endMs) {
      finishPreviewRange(range);
      return;
    }
    state.editor.rangeRaf = requestAnimationFrame(tick);
  };
  state.editor.rangeRaf = requestAnimationFrame(tick);
}

function finishPreviewRange(range) {
  const player = el.player;
  const endSec = range.endMs / 1000;
  try {
    player.pause();
  } catch (err) {
    /* ignore */
  }
  try {
    player.currentTime = Number.isFinite(player.duration) ? Math.min(endSec, player.duration) : endSec;
  } catch (err) {
    /* ignore */
  }
  clearPreviewRange();
  updateTimeUI();
}

function ensurePreviewVisible() {
  const card = el.previewCard;
  if (!card) return;
  const rect = card.getBoundingClientRect();
  if (rect.bottom < 80 || rect.top > window.innerHeight - 40) {
    card.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function loadVideoSource() {
  const ed = state.editor;
  const url = String(ed.lesson.video_url || "");
  clearPreviewRange();
  el.videoError.hidden = true;
  try {
    el.player.pause();
  } catch (err) {
    /* ignore */
  }
  if (!url) {
    try {
      el.player.removeAttribute("src");
      el.player.load();
    } catch (err) {
      /* ignore */
    }
    el.videoFrame.hidden = true;
    el.videoEmpty.hidden = false;
    el.playerControls.hidden = true;
    el.previewSeek.max = "0";
    el.previewSeek.value = "0";
    el.previewTime.textContent = "0:00.000 / 0:00.000";
    updatePlayButtonUI();
    syncVideoUI();
    return;
  }
  el.videoFrame.hidden = false;
  el.videoEmpty.hidden = true;
  el.playerControls.hidden = false;
  el.previewSeek.max = "0";
  el.previewSeek.value = "0";
  el.previewTime.textContent = "0:00.000 / 0:00.000";
  el.player.src = buildVideoSrc(url);
  try {
    el.player.load();
  } catch (err) {
    /* ignore */
  }
  updatePlayButtonUI();
  syncVideoUI();
}

function previewTurn(turn, index) {
  if (!state.editor.lesson.video_url) {
    showEditorAlert("还没有可播放的视频，请先上传视频。", "error");
    return;
  }
  const timeState = getTurnTimeState(turn);
  if (timeState.status !== "ok") {
    showEditorAlert("第 " + (index + 1) + " 轮的时间尚未设置完整或无效，无法试看。", "error");
    return;
  }
  const player = el.player;
  const startMs = turn.start_ms;
  const endMs = turn.end_ms;
  if (Number.isFinite(player.duration) && startMs / 1000 >= player.duration) {
    showEditorAlert(
      "第 " + (index + 1) + " 轮的开始时间（" + startMs + " ms）超出视频时长，请检查时间设置。",
      "error"
    );
    return;
  }
  clearPreviewRange();
  state.editor.previewRange = { startMs: startMs, endMs: endMs, turnKey: turn.key, index: index };
  const rows = el.turnsTbody.querySelectorAll("tr[data-index]");
  if (rows[index]) rows[index].classList.add("is-previewing");
  updatePreviewRangeHint(true);
  ensurePreviewVisible();
  const begin = () => {
    const range = state.editor.previewRange;
    if (!range || range.turnKey !== turn.key) return;
    try {
      player.currentTime = startMs / 1000;
    } catch (err) {
      /* ignore */
    }
    updatePreviewRangeHint(false);
    const playPromise = player.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch(() => {
        showToast("浏览器阻止了自动播放，请点击预览区的播放按钮重试。", "warning");
      });
    }
    startRangeWatch();
  };
  if (player.readyState >= 1) {
    begin();
  } else {
    player.addEventListener("loadedmetadata", begin, { once: true });
  }
}

function syncVideoUI() {
  const ed = state.editor;
  const lesson = ed.lesson;
  const hasVideo = Boolean(lesson.video_url);
  const hasPending = Boolean(ed.pendingVideoFile);
  const isNew = ed.mode === "new";
  const uploading = ed.uploadInProgress;

  el.videoStateText.textContent = hasVideo ? "已上传" : "未上传";
  el.videoStateText.className = "pill " + (hasVideo ? "pill-success" : "pill-muted");

  if (hasVideo) {
    el.videoFrame.hidden = false;
    el.videoEmpty.hidden = true;
    el.playerControls.hidden = false;
  } else {
    el.videoFrame.hidden = true;
    el.videoEmpty.hidden = false;
    el.playerControls.hidden = true;
    if (isNew) {
      el.videoEmptyText.textContent = hasPending ? "已选择视频，创建课程后自动上传" : "尚未上传视频";
      el.videoEmptySub.textContent = "选择 MP4 文件，创建课程时一并上传";
    } else {
      el.videoEmptyText.textContent = hasPending ? "已选择视频，点击「上传视频」" : "尚未上传视频";
      el.videoEmptySub.textContent = hasPending ? "上传后即可预览视频" : "选择 MP4 文件后点击「上传视频」";
    }
  }

  el.videoPickLabel.textContent = hasVideo ? "更换视频文件（MP4）" : "选择视频文件（MP4）";

  if (hasPending && ed.pendingVideoFile) {
    el.videoPending.hidden = false;
    el.videoPendingName.textContent = ed.pendingVideoFile.name;
    el.videoPendingName.title = ed.pendingVideoFile.name;
    el.videoPendingSize.textContent = formatBytes(ed.pendingVideoFile.size);
  } else {
    el.videoPending.hidden = true;
    el.videoPendingName.textContent = "";
    el.videoPendingName.title = "";
    el.videoPendingSize.textContent = "";
  }

  const showUploadButton = !isNew && hasPending;
  el.videoUploadBtn.hidden = !showUploadButton;
  el.videoUploadLabel.textContent = uploading ? "上传中…" : hasVideo ? "上传并替换视频" : "上传视频";

  let hint = "";
  if (isNew) {
    hint = hasPending ? "创建课程时会自动上传所选视频。" : "支持 MP4 格式；也可以先创建课程，稍后再上传视频。";
  } else if (uploading) {
    hint = "正在上传视频，请勿关闭页面。";
  } else if (hasPending) {
    hint = hasVideo ? "点击「上传并替换视频」后生效；当前预览仍为已上传的视频。" : "点击「上传视频」后即可预览、自动切分和发布。";
  } else if (hasVideo) {
    hint = "视频已上传，可直接预览；选择新文件可替换当前视频。";
  } else {
    hint = "上传视频后才能预览、自动切分和发布。";
  }
  el.videoUploadHint.textContent = hint;
  el.uploadProgress.hidden = !uploading;
}

/* ================= 遮挡配置 ================= */

function maskValuesValid(mask) {
  const top = mask.top;
  const bottom = mask.bottom;
  return (
    typeof top === "number" &&
    typeof bottom === "number" &&
    Number.isFinite(top) &&
    Number.isFinite(bottom) &&
    top >= 0 &&
    top <= 1 &&
    bottom >= 0 &&
    bottom <= 1 &&
    top < bottom
  );
}

function updateMaskOverlay() {
  const mask = state.editor.lesson.mask;
  if (maskValuesValid(mask)) {
    el.maskOverlay.hidden = false;
    el.maskOverlay.style.top = mask.top * 100 + "%";
    el.maskOverlay.style.height = (mask.bottom - mask.top) * 100 + "%";
  } else {
    el.maskOverlay.hidden = true;
  }
}

function validateMaskLive() {
  const valid = maskValuesValid(state.editor.lesson.mask);
  setInlineError(el.maskError, valid ? "" : "上沿必须小于下沿，且都在 0 到 1 之间。");
  el.maskTop.classList.toggle("input-invalid", !valid);
  el.maskBottom.classList.toggle("input-invalid", !valid);
  return valid;
}

function syncMaskUI(source) {
  const mode = source || "init";
  const mask = state.editor.lesson.mask;
  const topValid = typeof mask.top === "number" && Number.isFinite(mask.top);
  const bottomValid = typeof mask.bottom === "number" && Number.isFinite(mask.bottom);
  if (mode !== "top-num" || document.activeElement !== el.maskTop) {
    el.maskTop.value = topValid ? formatMaskNumber(mask.top) : "";
  }
  if (mode !== "bottom-num" || document.activeElement !== el.maskBottom) {
    el.maskBottom.value = bottomValid ? formatMaskNumber(mask.bottom) : "";
  }
  if (mode !== "top-range" || document.activeElement !== el.maskTopRange) {
    el.maskTopRange.value = String(clampNumber(topValid ? mask.top : 0, 0, 1));
  }
  if (mode !== "bottom-range" || document.activeElement !== el.maskBottomRange) {
    el.maskBottomRange.value = String(clampNumber(bottomValid ? mask.bottom : 1, 0, 1));
  }
  updateMaskOverlay();
  validateMaskLive();
}

/* ================= 角色编辑 ================= */

function roleLabel(role) {
  const en = String((role && role.name_en) || "").trim();
  const zh = String((role && role.name_zh) || "").trim();
  if (en && zh) return en + " / " + zh;
  if (en) return en;
  if (zh) return zh;
  return String((role && role.key) || "未命名角色");
}

function buildTurnRoleOptions(selectedKey) {
  const roles = state.editor.lesson.roles;
  if (!roles.length) return '<option value="">请先添加角色</option>';
  const key = selectedKey === null || selectedKey === undefined ? "" : String(selectedKey);
  const hasMatch = roles.some((role) => String(role.key || "") === key);
  let html = "";
  if (!key) html += '<option value="">请选择角色</option>';
  html += roles
    .map((role) => '<option value="' + esc(role.key) + '">' + esc(roleLabel(role)) + "</option>")
    .join("");
  if (key && !hasMatch) {
    html += '<option value="' + esc(key) + '">未匹配角色：' + esc(key) + "</option>";
  }
  return html;
}

function refreshRoleSelects() {
  const turns = state.editor.lesson.turns;
  el.turnsTbody.querySelectorAll("tr[data-index]").forEach((row) => {
    const idx = Number(row.dataset.index);
    const turn = turns[idx];
    const select = row.querySelector("select.turn-role");
    if (!turn || !select) return;
    select.innerHTML = buildTurnRoleOptions(turn.role_key);
    select.value = turn.role_key || "";
    refreshTurnRow(row, turn);
  });
}

function validateRolesLive() {
  const roles = state.editor.lesson.roles;
  let message = "";
  const seen = new Set();
  for (let i = 0; i < roles.length; i += 1) {
    const key = String(roles[i].key || "").trim();
    if (!key) continue;
    if (!ROLE_KEY_RE.test(key)) {
      message = "角色标识「" + key + "」只能使用小写英文、数字或下划线（如 mr）。";
      break;
    }
    if (seen.has(key)) {
      message = "角色标识不能重复：" + key;
      break;
    }
    seen.add(key);
  }
  setInlineError(el.rolesError, message);
}

function renderRoles() {
  const roles = state.editor.lesson.roles;
  el.rolesCount.textContent = roles.length + " 个";
  if (!roles.length) {
    el.rolesTbody.innerHTML = "";
    el.rolesTableWrap.hidden = true;
    el.rolesEmpty.hidden = false;
  } else {
    el.rolesTableWrap.hidden = false;
    el.rolesEmpty.hidden = true;
    el.rolesTbody.innerHTML = roles
      .map((role, i) => {
        return (
          '<tr data-role-index="' + i + '">' +
          '<td><input type="text" class="role-field" data-field="key" value="' + esc(role.key) +
          '" maxlength="64" placeholder="如 mr" aria-label="第 ' + (i + 1) +
          ' 个角色的角色标识" autocomplete="off" spellcheck="false"></td>' +
          '<td><input type="text" class="role-field" data-field="name_en" value="' + esc(role.name_en) +
          '" maxlength="128" placeholder="如 MR" aria-label="第 ' + (i + 1) +
          ' 个角色的英文名" autocomplete="off"></td>' +
          '<td><input type="text" class="role-field" data-field="name_zh" value="' + esc(role.name_zh) +
          '" maxlength="128" placeholder="如 先生" aria-label="第 ' + (i + 1) +
          ' 个角色的中文名" autocomplete="off"></td>' +
          '<td class="narrow"><button type="button" class="icon-btn icon-btn-sm icon-btn-danger" data-role-action="delete" title="删除角色" aria-label="删除角色 ' +
          esc(roleLabel(role)) + '"><svg class="icon"><use href="#icon-trash"></use></svg></button></td>' +
          "</tr>"
        );
      })
      .join("");
    el.rolesTbody.querySelectorAll("tr[data-role-index]").forEach((row) => {
      const idx = Number(row.dataset.roleIndex);
      const keyInput = row.querySelector('input[data-field="key"]');
      const role = roles[idx];
      if (keyInput && role) keyInput.dataset.prevKey = role.key || "";
    });
  }
  validateRolesLive();
  updateTurnsSummary();
}

function handleRoleInput(event) {
  const target = event.target;
  if (!(target instanceof HTMLInputElement)) return;
  if (!target.matches("input.role-field")) return;
  if (state.editor.busy) return;
  const row = target.closest("tr[data-role-index]");
  const idx = Number(row && row.dataset.roleIndex);
  const role = state.editor.lesson.roles[idx];
  if (!role) return;
  const field = target.dataset.field;
  if (field === "key") {
    const committedKey = target.dataset.prevKey !== undefined ? target.dataset.prevKey : role.key || "";
    const newKey = target.value;
    role.key = newKey;
    const trimmedKey = newKey.trim();
    const keyUsable =
      trimmedKey !== "" &&
      ROLE_KEY_RE.test(trimmedKey) &&
      !state.editor.lesson.roles.some((other, otherIndex) => {
        if (otherIndex === idx) return false;
        return String(other.key || "").trim() === trimmedKey;
      });
    if (keyUsable) {
      if (committedKey !== newKey) {
        state.editor.lesson.turns.forEach((turn) => {
          if (turn.role_key === committedKey) turn.role_key = newKey;
        });
        target.dataset.prevKey = newKey;
      }
      refreshRoleSelects();
    }
  } else if (field === "name_en" || field === "name_zh") {
    role[field] = target.value;
    refreshRoleSelects();
  } else {
    return;
  }
  validateRolesLive();
  refreshDirtyState();
}

function addRole() {
  if (state.editor.busy || state.editor.uploadInProgress) return;
  const roles = state.editor.lesson.roles;
  const used = new Set(roles.map((role) => String(role.key || "")));
  let n = 1;
  while (used.has("role" + n)) n += 1;
  roles.push({ key: "role" + n, name_en: "", name_zh: "" });
  renderRoles();
  renderTurns();
  refreshDirtyState();
  const rows = el.rolesTbody.querySelectorAll("tr[data-role-index]");
  const lastKeyInput = rows.length ? rows[rows.length - 1].querySelector('input[data-field="key"]') : null;
  if (lastKeyInput) {
    lastKeyInput.focus();
    if (typeof lastKeyInput.select === "function") lastKeyInput.select();
  }
}

function deleteRole(index) {
  if (state.editor.busy) return;
  const roles = state.editor.lesson.roles;
  const role = roles[index];
  if (!role) return;
  if (roles.length <= 1) {
    showEditorAlert("至少需要保留一个角色。", "error");
    return;
  }
  const usedCount = state.editor.lesson.turns.filter((turn) => turn.role_key === role.key).length;
  if (usedCount > 0) {
    showEditorAlert(
      "无法删除角色「" + roleLabel(role) + "」：还有 " + usedCount + " 个轮次在使用它，请先调整这些轮次的角色。",
      "error"
    );
    return;
  }
  roles.splice(index, 1);
  renderRoles();
  renderTurns();
  refreshDirtyState();
}

/* ================= 轮次编辑 ================= */

function getTurnTimeState(turn) {
  const start = turn.start_ms;
  const end = turn.end_ms;
  const hasStart = typeof start === "number" && Number.isFinite(start);
  const hasEnd = typeof end === "number" && Number.isFinite(end);
  if (!hasStart && !hasEnd) return { status: "pending", durationMs: null };
  if (!hasStart || !hasEnd) return { status: "partial", durationMs: null };
  if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end < 0) {
    return { status: "invalid", durationMs: end - start };
  }
  if (end <= start) return { status: "invalid", durationMs: end - start };
  return { status: "ok", durationMs: end - start };
}

function durationDisplay(turn) {
  const timeState = getTurnTimeState(turn);
  if (timeState.status === "ok") {
    return { text: (timeState.durationMs / 1000).toFixed(2) + " 秒", cls: "turn-duration" };
  }
  if (timeState.status === "pending") return { text: "待设置", cls: "turn-duration is-pending" };
  if (timeState.status === "partial") return { text: "待补全", cls: "turn-duration is-invalid" };
  return { text: "无效", cls: "turn-duration is-invalid" };
}

function refreshTurnRow(row, turn) {
  const durationEl = row.querySelector("[data-duration]");
  if (durationEl) {
    const display = durationDisplay(turn);
    durationEl.textContent = display.text;
    durationEl.className = display.cls;
  }
  const timeState = getTurnTimeState(turn);
  const invalidTime = timeState.status === "partial" || timeState.status === "invalid";
  const startInput = row.querySelector(".turn-start");
  const endInput = row.querySelector(".turn-end");
  if (startInput) startInput.classList.toggle("input-invalid", invalidTime);
  if (endInput) endInput.classList.toggle("input-invalid", invalidTime);
  const roleSelect = row.querySelector("select.turn-role");
  if (roleSelect) {
    const roleValid = state.editor.lesson.roles.some((role) => role.key === turn.role_key);
    roleSelect.classList.toggle("input-invalid", !roleValid);
  }
  updateTurnsSummary();
}

function updateTurnsSummary() {
  const turns = state.editor.lesson.turns;
  const roleKeys = new Set(state.editor.lesson.roles.map((role) => role.key));
  let timeIssues = 0;
  let textIssues = 0;
  let roleIssues = 0;
  turns.forEach((turn) => {
    if (getTurnTimeState(turn).status !== "ok") timeIssues += 1;
    if (!String(turn.text_en || "").trim()) textIssues += 1;
    if (!roleKeys.has(turn.role_key)) roleIssues += 1;
  });
  const parts = [];
  if (timeIssues) parts.push(timeIssues + " 轮时间待修正");
  if (textIssues) parts.push(textIssues + " 轮缺英文");
  if (roleIssues) parts.push(roleIssues + " 轮缺角色");
  el.turnsSummary.textContent =
    turns.length > 0 ? "共 " + turns.length + " 轮" + (parts.length ? " · " + parts.join("，") : "") : "共 0 轮";
  el.turnsSummary.className = "pill " + (parts.length ? "pill-warning" : "pill-muted");
  el.turnsSummary.title = parts.length ? "待处理：" + parts.join("；") : "所有轮次时间、英文台词与角色均已设置";
}

function renderTurns() {
  clearPreviewRange();
  const turns = state.editor.lesson.turns;
  if (!turns.length) {
    el.turnsTbody.innerHTML = "";
    el.turnsTableWrap.hidden = true;
    el.turnsEmpty.hidden = false;
    updateTurnsSummary();
    return;
  }
  el.turnsTableWrap.hidden = false;
  el.turnsEmpty.hidden = true;
  el.turnsTbody.innerHTML = turns
    .map((turn, i) => {
      const display = durationDisplay(turn);
      const startVal = turn.start_ms === null || turn.start_ms === undefined ? "" : String(turn.start_ms);
      const endVal = turn.end_ms === null || turn.end_ms === undefined ? "" : String(turn.end_ms);
      return (
        '<tr data-index="' + i + '" data-key="' + esc(turn.key) + '">' +
        '<td><div class="turn-index"><span>' + (i + 1) +
        '</span><span class="turn-key" title="轮次标识">' + esc(turn.key) + "</span></div></td>" +
        '<td><select class="turn-input turn-role" aria-label="第 ' + (i + 1) +
        ' 轮角色" data-field="role_key">' + buildTurnRoleOptions(turn.role_key) + "</select></td>" +
        '<td><textarea class="turn-input turn-en" rows="2" maxlength="2000" placeholder="如 Excuse me!" spellcheck="false" aria-label="第 ' +
        (i + 1) + ' 轮英文台词" data-field="text_en">' + esc(turn.text_en) + "</textarea></td>" +
        '<td><textarea class="turn-input turn-zh" rows="2" maxlength="2000" placeholder="如 对不起。" aria-label="第 ' +
        (i + 1) + ' 轮中文意思" data-field="text_zh">' + esc(turn.text_zh) + "</textarea></td>" +
        '<td><input type="number" class="turn-input turn-time turn-start" min="0" step="1" placeholder="开始" inputmode="numeric" value="' +
        esc(startVal) + '" aria-label="第 ' + (i + 1) + ' 轮开始时间（毫秒）" data-field="start_ms"></td>' +
        '<td><input type="number" class="turn-input turn-time turn-end" min="0" step="1" placeholder="结束" inputmode="numeric" value="' +
        esc(endVal) + '" aria-label="第 ' + (i + 1) + ' 轮结束时间（毫秒）" data-field="end_ms"></td>' +
        '<td><span data-duration class="' + display.cls + '">' + esc(display.text) + "</span></td>" +
        '<td><div class="row-ops">' +
        '<button type="button" class="icon-btn icon-btn-play" data-turn-action="preview" title="试看本轮" aria-label="试看第 ' +
        (i + 1) + ' 轮"><svg class="icon"><use href="#icon-play"></use></svg></button>' +
        '<button type="button" class="icon-btn" data-turn-action="up" title="上移" aria-label="上移第 ' + (i + 1) +
        ' 轮"' + (i === 0 ? " disabled" : "") + '><svg class="icon"><use href="#icon-arrow-up"></use></svg></button>' +
        '<button type="button" class="icon-btn" data-turn-action="down" title="下移" aria-label="下移第 ' + (i + 1) +
        ' 轮"' + (i === turns.length - 1 ? " disabled" : "") +
        '><svg class="icon"><use href="#icon-arrow-down"></use></svg></button>' +
        '<button type="button" class="icon-btn icon-btn-danger" data-turn-action="delete" title="删除本轮" aria-label="删除第 ' +
        (i + 1) + ' 轮"><svg class="icon"><use href="#icon-trash"></use></svg></button>' +
        "</div></td>" +
        "</tr>"
      );
    })
    .join("");
  el.turnsTbody.querySelectorAll("tr[data-index]").forEach((row) => {
    const idx = Number(row.dataset.index);
    const turn = turns[idx];
    if (!turn) return;
    const select = row.querySelector("select.turn-role");
    if (select) select.value = turn.role_key || "";
    refreshTurnRow(row, turn);
  });
  updateTurnsSummary();
}

function handleTurnInput(event) {
  const target = event.target;
  if (!(target instanceof HTMLElement)) return;
  if (!target.matches("textarea.turn-input, input.turn-input")) return;
  if (state.editor.busy) return;
  const row = target.closest("tr[data-index]");
  const idx = Number(row && row.dataset.index);
  const turn = state.editor.lesson.turns[idx];
  if (!turn) return;
  const field = target.dataset.field;
  if (field === "start_ms" || field === "end_ms") {
    const raw = target.value;
    if (raw === "") {
      turn[field] = null;
    } else {
      const value = Number(raw);
      turn[field] = Number.isFinite(value) ? value : null;
    }
    refreshTurnRow(row, turn);
  } else if (field === "text_en" || field === "text_zh") {
    turn[field] = target.value;
    updateTurnsSummary();
  } else {
    return;
  }
  refreshDirtyState();
}

function handleTurnChange(event) {
  const target = event.target;
  if (!(target instanceof HTMLSelectElement)) return;
  if (!target.matches("select.turn-role")) return;
  if (state.editor.busy) return;
  const row = target.closest("tr[data-index]");
  const idx = Number(row && row.dataset.index);
  const turn = state.editor.lesson.turns[idx];
  if (!turn) return;
  turn.role_key = target.value;
  refreshTurnRow(row, turn);
  refreshDirtyState();
}

function addTurn() {
  if (state.editor.busy || state.editor.uploadInProgress) return;
  const roles = state.editor.lesson.roles;
  if (!roles.length) {
    showEditorAlert("请先添加角色，再添加轮次。", "error");
    return;
  }
  const turns = state.editor.lesson.turns;
  const used = new Set(turns.map((turn) => String(turn.key || "")));
  let n = 1;
  while (used.has("t" + n)) n += 1;
  const prev = turns.length ? turns[turns.length - 1] : null;
  let start = null;
  if (prev && typeof prev.end_ms === "number" && Number.isFinite(prev.end_ms)) start = prev.end_ms;
  turns.push({ key: "t" + n, role_key: roles[0].key, text_en: "", text_zh: "", start_ms: start, end_ms: null });
  renderTurns();
  refreshDirtyState();
  const rows = el.turnsTbody.querySelectorAll("tr[data-index]");
  const lastRow = rows.length ? rows[rows.length - 1] : null;
  if (lastRow) {
    const textarea = lastRow.querySelector("textarea.turn-en");
    if (textarea) textarea.focus();
  }
}

function moveTurn(index, delta) {
  if (state.editor.busy) return;
  const turns = state.editor.lesson.turns;
  const targetIndex = index + delta;
  if (targetIndex < 0 || targetIndex >= turns.length) return;
  clearPreviewRange();
  const moved = turns[index];
  turns[index] = turns[targetIndex];
  turns[targetIndex] = moved;
  renderTurns();
  refreshDirtyState();
  const rows = el.turnsTbody.querySelectorAll("tr[data-index]");
  const row = rows[targetIndex];
  if (row) {
    const preferredAction = delta < 0 ? "up" : "down";
    const fallbackAction = delta < 0 ? "down" : "up";
    const preferred = row.querySelector('button[data-turn-action="' + preferredAction + '"]');
    const fallback = row.querySelector('button[data-turn-action="' + fallbackAction + '"]');
    const focusTarget = preferred && !preferred.disabled ? preferred : fallback;
    if (focusTarget && !focusTarget.disabled) focusTarget.focus();
  }
}

function deleteTurn(index) {
  if (state.editor.busy) return;
  const turns = state.editor.lesson.turns;
  const turn = turns[index];
  if (!turn) return;
  if (!window.confirm("确定删除第 " + (index + 1) + " 轮吗？保存后生效。")) return;
  clearPreviewRange();
  turns.splice(index, 1);
  renderTurns();
  refreshDirtyState();
}

function handleTurnsClick(event) {
  const button = event.target.closest("button[data-turn-action]");
  if (!button) return;
  if (state.editor.busy) return;
  const row = button.closest("tr[data-index]");
  const idx = Number(row && row.dataset.index);
  const turn = state.editor.lesson.turns[idx];
  if (!turn) return;
  const action = button.dataset.turnAction;
  if (action === "preview") previewTurn(turn, idx);
  else if (action === "up") moveTurn(idx, -1);
  else if (action === "down") moveTurn(idx, 1);
  else if (action === "delete") deleteTurn(idx);
}

/* ================= 表单校验与请求体构造 ================= */

function buildRolesPayload() {
  const roles = state.editor.lesson.roles;
  if (!roles.length) throw new ValidationError("请至少添加一个角色。");
  const seen = new Set();
  const normalized = [];
  const rawToKey = new Map();
  const trimmedKeys = new Set();
  roles.forEach((role, index) => {
    const label = "第 " + (index + 1) + " 个角色";
    const rawKey = String(role.key === null || role.key === undefined ? "" : role.key);
    const key = rawKey.trim();
    const nameEn = String(role.name_en === null || role.name_en === undefined ? "" : role.name_en).trim();
    const nameZh = String(role.name_zh === null || role.name_zh === undefined ? "" : role.name_zh).trim();
    if (!key) throw new ValidationError(label + "缺少角色标识。");
    if (!ROLE_KEY_RE.test(key)) {
      throw new ValidationError(label + "的角色标识「" + key + "」只能使用小写英文、数字或下划线（如 mr）。");
    }
    if (seen.has(key)) throw new ValidationError("角色标识不能重复：" + key);
    seen.add(key);
    if (!nameEn) throw new ValidationError("角色「" + key + "」缺少英文名。");
    if (!nameZh) throw new ValidationError("角色「" + key + "」缺少中文名。");
    normalized.push({ key: key, name_en: nameEn, name_zh: nameZh });
    rawToKey.set(rawKey, key);
    trimmedKeys.add(key);
  });
  const resolveRoleKey = (raw) => {
    const value = String(raw === null || raw === undefined ? "" : raw);
    if (rawToKey.has(value)) return rawToKey.get(value);
    const trimmed = value.trim();
    if (trimmedKeys.has(trimmed)) return trimmed;
    return null;
  };
  return { roles: normalized, resolveRoleKey: resolveRoleKey };
}

function buildMaskPayload() {
  const mask = state.editor.lesson.mask || {};
  const top = Number(mask.top);
  const bottom = Number(mask.bottom);
  if (
    mask.top === null ||
    mask.top === "" ||
    mask.bottom === null ||
    mask.bottom === "" ||
    !Number.isFinite(top) ||
    !Number.isFinite(bottom) ||
    top < 0 ||
    top > 1 ||
    bottom < 0 ||
    bottom > 1 ||
    top >= bottom
  ) {
    throw new ValidationError("字幕遮挡区域不合法：上沿必须小于下沿，且都在 0 到 1 之间。");
  }
  const roundedTop = Math.round(top * 10000) / 10000;
  const roundedBottom = Math.round(bottom * 10000) / 10000;
  if (roundedTop < 0 || roundedBottom > 1 || roundedTop >= roundedBottom) {
    throw new ValidationError("字幕遮挡区域过小，请调整上沿或下沿。");
  }
  return { top: roundedTop, bottom: roundedBottom };
}

function buildCreatePayload() {
  const lesson = state.editor.lesson;
  const book = String(lesson.book || "").trim();
  if (!book) throw new ValidationError("请填写教材代号（如 nce1）。");
  const lessonNoRaw = String(lesson.lesson_no === null || lesson.lesson_no === undefined ? "" : lesson.lesson_no).trim();
  if (!/^[0-9]+$/.test(lessonNoRaw) || Number(lessonNoRaw) < 1) {
    throw new ValidationError("课号必须是正整数。");
  }
  const titleEn = String(lesson.title_en || "").trim();
  const titleZh = String(lesson.title_zh || "").trim();
  if (!titleEn) throw new ValidationError("请填写英文标题。");
  if (!titleZh) throw new ValidationError("请填写中文标题。");
  const roleResult = buildRolesPayload();
  const mask = buildMaskPayload();
  const turnsPayload = [];
  const seenKeys = new Set();
  for (let i = 0; i < lesson.turns.length; i += 1) {
    const turn = lesson.turns[i];
    const label = "第 " + (i + 1) + " 轮";
    const key = String(turn.key || "").trim();
    if (!key) throw new ValidationError(label + "缺少轮次标识。");
    if (seenKeys.has(key)) throw new ValidationError("轮次标识重复：" + key);
    seenKeys.add(key);
    const roleKey = roleResult.resolveRoleKey(turn.role_key);
    if (!roleKey) throw new ValidationError(label + "的角色无效，请重新选择角色。");
    const item = {
      key: key,
      role_key: roleKey,
      text_en: String(turn.text_en || "").trim(),
      text_zh: String(turn.text_zh || "").trim(),
    };
    const start = normalizeTimeValue(turn.start_ms);
    const end = normalizeTimeValue(turn.end_ms);
    const bothMissing = start === null && end === null;
    const bothZero = start === 0 && end === 0;
    if (bothMissing || bothZero) {
      /* 按契约：创建时可省略时间，先作为未对齐草稿保存 */
    } else if (start === null || end === null) {
      throw new ValidationError(label + "请同时填写开始和结束时间，或都留空稍后自动切分。");
    } else if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end < 0) {
      throw new ValidationError(label + "的起止时间必须是非负整数（毫秒）。");
    } else if (end <= start) {
      throw new ValidationError(label + "的结束时间必须大于开始时间（当前 " + start + " → " + end + " ms）。");
    } else {
      item.start_ms = start;
      item.end_ms = end;
    }
    turnsPayload.push(item);
  }
  return {
    book: book,
    lesson_no: Number(lessonNoRaw),
    title_en: titleEn,
    title_zh: titleZh,
    roles: roleResult.roles,
    turns: turnsPayload,
    mask: mask,
  };
}

function buildSavePayload() {
  const ed = state.editor;
  const lesson = ed.lesson;
  if (!ed.serverSnapshot) throw new ValidationError("课程尚未加载完成，请稍后重试。");
  const base = JSON.parse(ed.serverSnapshot);
  const roleResult = buildRolesPayload();
  const mask = buildMaskPayload();
  const titleEn = String(lesson.title_en || "").trim();
  const titleZh = String(lesson.title_zh || "").trim();
  if (!titleEn) throw new ValidationError("请填写英文标题。");
  if (!titleZh) throw new ValidationError("请填写中文标题。");

  const payload = {};
  if (titleEn !== base.title_en) payload.title_en = titleEn;
  if (titleZh !== base.title_zh) payload.title_zh = titleZh;
  if (JSON.stringify(roleResult.roles) !== JSON.stringify(base.roles)) payload.roles = roleResult.roles;

  const currentTurns = [];
  const seenKeys = new Set();
  for (let i = 0; i < lesson.turns.length; i += 1) {
    const turn = lesson.turns[i];
    const label = "第 " + (i + 1) + " 轮";
    const key = String(turn.key || "").trim();
    if (!key) throw new ValidationError(label + "缺少轮次标识。");
    if (seenKeys.has(key)) throw new ValidationError("轮次标识重复：" + key);
    seenKeys.add(key);
    const roleKey = roleResult.resolveRoleKey(turn.role_key);
    if (!roleKey) throw new ValidationError(label + "的角色无效，请重新选择角色。");
    currentTurns.push({
      key: key,
      role_key: roleKey,
      text_en: String(turn.text_en || "").trim(),
      text_zh: String(turn.text_zh || "").trim(),
      start_ms: normalizeTimeValue(turn.start_ms),
      end_ms: normalizeTimeValue(turn.end_ms),
    });
  }
  const turnsChanged = JSON.stringify(currentTurns) !== JSON.stringify(base.turns);
  if (turnsChanged) {
    payload.turns = currentTurns.map((turn, i) => {
      const label = "第 " + (i + 1) + " 轮";
      const start = turn.start_ms;
      const end = turn.end_ms;
      if (start === null || end === null) {
        throw new ValidationError(label + "缺少起止时间，请填写后再保存。");
      }
      if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end < 0) {
        throw new ValidationError(label + "的起止时间必须是非负整数（毫秒）。");
      }
      if (end <= start) {
        throw new ValidationError(label + "的结束时间必须大于开始时间（当前 " + start + " → " + end + " ms）。");
      }
      return {
        key: turn.key,
        role_key: turn.role_key,
        text_en: turn.text_en,
        text_zh: turn.text_zh,
        start_ms: start,
        end_ms: end,
      };
    });
  }
  if (JSON.stringify(mask) !== JSON.stringify(base.mask)) payload.mask = mask;
  return payload;
}

function validatePublishable() {
  const lesson = state.editor.lesson;
  if (!lesson.video_url) return { ok: false, message: "发布前请先上传课程视频。" };
  if (!lesson.turns.length) return { ok: false, message: "发布前至少需要一个轮次。" };
  let roleResult;
  try {
    roleResult = buildRolesPayload();
  } catch (err) {
    if (err instanceof ValidationError) return { ok: false, message: err.message };
    throw err;
  }
  const roleKeys = new Set(roleResult.roles.map((role) => role.key));
  for (let i = 0; i < lesson.turns.length; i += 1) {
    const turn = lesson.turns[i];
    const label = "第 " + (i + 1) + " 轮";
    if (!String(turn.text_en || "").trim()) {
      return { ok: false, message: label + "缺少英文台词，无法发布。" };
    }
    if (!roleKeys.has(String(turn.role_key || "").trim())) {
      return { ok: false, message: label + "的角色无效，无法发布。" };
    }
    if (getTurnTimeState(turn).status !== "ok") {
      return { ok: false, message: label + "的起止时间无效，发布前请填写有效时间或使用自动切分。" };
    }
  }
  try {
    buildMaskPayload();
  } catch (err) {
    if (err instanceof ValidationError) return { ok: false, message: err.message };
    throw err;
  }
  return { ok: true };
}

/* ================= 脚本 JSON 导入 ================= */

function hideScriptFeedback() {
  setInlineError(el.scriptError, "");
  setInlineError(el.scriptOk, "");
}

function normalizeImportedScript(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new ValidationError("脚本必须是一个 JSON 对象。");
  }
  if (!Array.isArray(raw.roles)) throw new ValidationError("脚本缺少 roles 数组。");
  if (!Array.isArray(raw.turns)) throw new ValidationError("脚本缺少 turns 数组。");
  if (!raw.roles.length) throw new ValidationError("脚本中至少需要一个角色（roles）。");
  const roleKeys = new Set();
  const roles = [];
  raw.roles.forEach((role, index) => {
    const label = "第 " + (index + 1) + " 个角色";
    if (!role || typeof role !== "object" || Array.isArray(role)) {
      throw new ValidationError(label + "格式不正确。");
    }
    const key = String(role.key === null || role.key === undefined ? "" : role.key).trim();
    if (!key) throw new ValidationError(label + "缺少 key。");
    if (roleKeys.has(key)) throw new ValidationError("角色 key 重复：" + key);
    if (!ROLE_KEY_RE.test(key)) {
      throw new ValidationError("角色 key「" + key + "」只能使用小写英文、数字或下划线（如 mr）。");
    }
    roleKeys.add(key);
    roles.push({
      key: key,
      name_en: String(role.name_en === null || role.name_en === undefined ? "" : role.name_en).trim(),
      name_zh: String(role.name_zh === null || role.name_zh === undefined ? "" : role.name_zh).trim(),
    });
  });

  const usedKeys = new Set();
  const nextKey = () => {
    let n = 1;
    while (usedKeys.has("t" + n)) n += 1;
    return "t" + n;
  };
  const parseTime = (value, label, index) => {
    if (value === null || value === undefined || value === "") return null;
    const n = Number(value);
    if (!Number.isFinite(n)) {
      throw new ValidationError("第 " + (index + 1) + " 轮的 " + label + " 不是有效数字。");
    }
    return n;
  };
  const turns = [];
  raw.turns.forEach((turn, index) => {
    if (!turn || typeof turn !== "object" || Array.isArray(turn)) {
      throw new ValidationError("第 " + (index + 1) + " 轮格式不正确。");
    }
    const roleKey = String(turn.role_key === null || turn.role_key === undefined ? "" : turn.role_key).trim();
    if (!roleKeys.has(roleKey)) {
      throw new ValidationError("第 " + (index + 1) + " 轮引用了不存在的角色：" + (roleKey || "（空）"));
    }
    let key = String(turn.key === null || turn.key === undefined ? "" : turn.key).trim();
    if (!key || usedKeys.has(key)) key = nextKey();
    usedKeys.add(key);
    turns.push({
      key: key,
      role_key: roleKey,
      text_en: String(turn.text_en === null || turn.text_en === undefined ? "" : turn.text_en).trim(),
      text_zh: String(turn.text_zh === null || turn.text_zh === undefined ? "" : turn.text_zh).trim(),
      start_ms: parseTime(turn.start_ms, "start_ms", index),
      end_ms: parseTime(turn.end_ms, "end_ms", index),
    });
  });

  let mask = { top: DEFAULT_MASK.top, bottom: DEFAULT_MASK.bottom };
  if (raw.mask !== undefined && raw.mask !== null) {
    if (typeof raw.mask !== "object" || Array.isArray(raw.mask)) {
      throw new ValidationError("mask 必须是包含 top 和 bottom 的对象。");
    }
    const top = raw.mask.top === undefined ? DEFAULT_MASK.top : Number(raw.mask.top);
    const bottom = raw.mask.bottom === undefined ? DEFAULT_MASK.bottom : Number(raw.mask.bottom);
    if (
      !Number.isFinite(top) ||
      !Number.isFinite(bottom) ||
      top < 0 ||
      top > 1 ||
      bottom < 0 ||
      bottom > 1 ||
      top >= bottom
    ) {
      throw new ValidationError("mask 不合法：需满足 0 <= top < bottom <= 1。");
    }
    mask = { top: Math.round(top * 10000) / 10000, bottom: Math.round(bottom * 10000) / 10000 };
  }

  const result = { roles: roles, turns: turns, mask: mask };
  if (raw.book !== undefined && raw.book !== null) result.book = String(raw.book).trim();
  if (raw.lesson_no !== undefined && raw.lesson_no !== null) {
    const no = Number(raw.lesson_no);
    if (!Number.isInteger(no) || no < 1) throw new ValidationError("lesson_no 必须是正整数。");
    result.lesson_no = String(no);
  }
  if (raw.title_en !== undefined && raw.title_en !== null) result.title_en = String(raw.title_en).trim();
  if (raw.title_zh !== undefined && raw.title_zh !== null) result.title_zh = String(raw.title_zh).trim();
  return result;
}

function applyScriptFromTextarea(fromFile) {
  if (state.editor.busy) return false;
  if (state.editor.mode !== "new") return false;
  hideScriptFeedback();
  const text = el.scriptJson.value;
  if (!text.trim()) {
    setInlineError(el.scriptError, "请先粘贴脚本 JSON，或选择 JSON 文件。");
    return false;
  }
  let raw;
  try {
    raw = JSON.parse(text);
  } catch (err) {
    setInlineError(el.scriptError, "JSON 解析失败：" + ((err && err.message) || "格式错误"));
    return false;
  }
  let script;
  try {
    script = normalizeImportedScript(raw);
  } catch (err) {
    if (err instanceof ValidationError) setInlineError(el.scriptError, err.message);
    else setInlineError(el.scriptError, "脚本格式有误：" + ((err && err.message) || "未知错误"));
    return false;
  }
  const ed = state.editor;
  if (script.book !== undefined) ed.lesson.book = script.book;
  if (script.lesson_no !== undefined) ed.lesson.lesson_no = script.lesson_no;
  if (script.title_en !== undefined) ed.lesson.title_en = script.title_en;
  if (script.title_zh !== undefined) ed.lesson.title_zh = script.title_zh;
  ed.lesson.roles = script.roles;
  ed.lesson.turns = script.turns;
  ed.lesson.mask = script.mask;
  fillMetadataInputs();
  renderRoles();
  renderTurns();
  syncMaskUI("init");
  refreshDirtyState();
  hideAlert(el.editorAlert);
  const message = "已应用脚本：" + script.roles.length + " 个角色、" + script.turns.length + " 个轮次";
  el.scriptOk.textContent = message + "，可在下方继续修改。";
  el.scriptOk.hidden = false;
  if (!fromFile) showToast(message + "。", "success");
  return true;
}

async function handleScriptFileSelected(file) {
  if (!file || state.editor.busy) return;
  hideScriptFeedback();
  if (file.size > 2 * 1024 * 1024) {
    setInlineError(el.scriptError, "脚本文件超过 2 MB，请确认选择的是课程脚本 JSON。");
    return;
  }
  try {
    const text = await file.text();
    el.scriptJson.value = text;
    el.scriptFileName.textContent = "已选择：" + file.name;
    const applied = applyScriptFromTextarea(true);
    if (applied) showToast("已从文件导入并应用脚本。", "success");
  } catch (err) {
    setInlineError(el.scriptError, "读取脚本文件失败：" + ((err && err.message) || "未知错误"));
  }
}

/* ================= 编辑器渲染 ================= */

function fillMetadataInputs() {
  const ed = state.editor;
  const lesson = ed.lesson;
  const isNew = ed.mode === "new";
  el.fieldBook.value = String(lesson.book || "");
  el.fieldLessonNo.value = String(lesson.lesson_no || "");
  el.fieldTitleEn.value = String(lesson.title_en || "");
  el.fieldTitleZh.value = String(lesson.title_zh || "");
  el.fieldBook.readOnly = !isNew;
  el.fieldLessonNo.readOnly = !isNew;
  el.fieldBook.classList.toggle("is-readonly", !isNew);
  el.fieldLessonNo.classList.toggle("is-readonly", !isNew);
  el.fieldBook.title = isNew ? "" : "教材代号创建后不可修改";
  el.fieldLessonNo.title = isNew ? "" : "课号创建后不可修改";
  el.fieldBookHint.textContent = isNew ? "同一教材内课号不能重复" : "创建后不可修改";
  el.fieldLessonNoHint.textContent = isNew ? "正整数" : "创建后不可修改";
  el.scriptCard.hidden = !isNew;
}

function renderEditorHeader() {
  const ed = state.editor;
  const lesson = ed.lesson;
  if (ed.mode === "new") {
    el.editorTitle.textContent = "新建课程";
    el.editorSubtitle.textContent = "填写基本信息并导入脚本，创建后可上传视频、自动切分并发布";
    el.editorStatusBadge.hidden = true;
    el.editorStatusBadge.textContent = "";
  } else {
    const no = String(lesson.lesson_no === null || lesson.lesson_no === undefined ? "" : lesson.lesson_no).trim();
    const titleEn = String(lesson.title_en || "").trim();
    el.editorTitle.textContent = "第 " + (no || "?") + " 课" + (titleEn ? " · " + titleEn : "");
    const parts = [];
    const book = String(lesson.book || "").trim();
    const titleZh = String(lesson.title_zh || "").trim();
    if (book) parts.push(book);
    if (titleZh) parts.push(titleZh);
    parts.push("最近更新 " + formatDateTime(lesson.updated_at));
    el.editorSubtitle.textContent = parts.join(" · ");
    const published = lesson.status === "published";
    el.editorStatusBadge.hidden = false;
    el.editorStatusBadge.className = "badge " + (published ? "badge-published" : "badge-draft");
    el.editorStatusBadge.textContent = published ? "已发布" : "草稿";
  }
  el.editorTitle.title = el.editorTitle.textContent;
  el.editorSubtitle.title = el.editorSubtitle.textContent;
  el.editorDirty.hidden = !hasUnsavedChanges();
}

function refreshDirtyState() {
  renderEditorHeader();
  updateActionButtons();
}

function updateActionButtons() {
  const ed = state.editor;
  const busy = ed.busy || ed.uploadInProgress;
  const isNew = ed.mode === "new";
  const published = ed.lesson.status === "published";
  const hasPending = Boolean(ed.pendingVideoFile);
  const hasVideo = Boolean(ed.lesson.video_url);

  el.editorSaveBtn.disabled = busy;
  el.editorSaveLabel.textContent =
    busy && (ed.action === "save" || ed.action === "create")
      ? isNew
        ? "创建中…"
        : "保存中…"
      : isNew
      ? "创建课程"
      : "保存修改";
  el.editorSaveBtn.classList.toggle("btn-primary", isNew);
  el.editorSaveBtn.classList.toggle("btn-secondary", !isNew);

  el.editorAlignBtn.disabled = busy || isNew;
  el.editorAlignLabel.textContent = busy && ed.action === "align" ? "正在自动切分…" : "自动切分";
  el.editorAlignBtn.title = isNew
    ? "创建课程后可使用自动切分"
    : "根据视频口播和当前台词自动计算每轮起止时间";

  el.editorPublishBtn.disabled = busy || isNew;
  el.editorPublishLabel.textContent =
    busy && ed.action === "publish"
      ? "发布中…"
      : busy && ed.action === "unpublish"
      ? "下架中…"
      : published
      ? "下架课程"
      : "发布课程";
  el.editorPublishBtn.title = isNew
    ? "创建课程后可发布"
    : published
    ? "下架后学员端不再显示该课程"
    : "发布后学员端可见";
  if (isNew) {
    el.editorPublishBtn.classList.remove("btn-primary");
    el.editorPublishBtn.classList.add("btn-secondary");
  } else {
    el.editorPublishBtn.classList.toggle("btn-primary", !published);
    el.editorPublishBtn.classList.toggle("btn-secondary", published);
  }

  el.editorBackBtn.disabled = busy;
  el.editorLogoutBtn.disabled = busy;
  el.addRoleBtn.disabled = busy;
  el.addTurnBtn.disabled = busy;
  el.scriptApplyBtn.disabled = busy;
  el.scriptFileBtn.disabled = busy;
  el.maskResetBtn.disabled = busy;
  el.videoPickBtn.disabled = busy;
  el.videoPendingClear.disabled = busy;
  el.videoUploadBtn.disabled = busy;
  el.videoUploadLabel.textContent = ed.uploadInProgress ? "上传中…" : hasVideo ? "上传并替换视频" : "上传视频";
  el.videoUploadBtn.hidden = !(!isNew && hasPending);

  el.editorSaveBtn.classList.toggle("is-dirty", isDirty());
}

function setEditorBusy(action) {
  const ed = state.editor;
  ed.busy = Boolean(action);
  ed.action = action || null;
  updateActionButtons();
}

function renderEditorAll(options) {
  const opts = options || {};
  fillMetadataInputs();
  renderRoles();
  renderTurns();
  syncMaskUI("init");
  renderEditorHeader();
  updateActionButtons();
  syncVideoUI();
  if (opts.reloadVideo) loadVideoSource();
}

function stopVideoPlayback() {
  cancelAnimationFrame(state.editor.rangeRaf);
  state.editor.rangeRaf = 0;
  try {
    el.player.pause();
  } catch (err) {
    /* ignore */
  }
  try {
    el.player.removeAttribute("src");
    el.player.load();
  } catch (err) {
    /* ignore */
  }
  clearPreviewRange();
  el.videoError.hidden = true;
  el.videoFrame.hidden = true;
  el.videoEmpty.hidden = false;
  el.playerControls.hidden = true;
  el.previewSeek.max = "0";
  el.previewSeek.value = "0";
  el.previewTime.textContent = "0:00.000 / 0:00.000";
  updatePlayButtonUI();
}

function resetEditorTransient() {
  const ed = state.editor;
  cancelAnimationFrame(ed.rangeRaf);
  ed.rangeRaf = 0;
  ed.pendingVideoFile = null;
  ed.uploadInProgress = false;
  ed.busy = false;
  ed.action = null;
  ed.previewRange = null;
  ed.seekDragging = false;
  el.uploadProgressFill.style.width = "0%";
  el.uploadProgressText.textContent = "上传中 0%";
  el.uploadProgress.hidden = true;
}

function openEditorWithLesson(detail) {
  stopVideoPlayback();
  const ed = state.editor;
  resetEditorTransient();
  ed.mode = "edit";
  ed.id = detail && detail.id ? detail.id : null;
  ed.lesson = normalizeServerLesson(detail);
  ed.videoVersion = 0;
  hideAlert(el.editorAlert);
  hideScriptFeedback();
  el.scriptJson.value = "";
  el.scriptFileName.textContent = "";
  ed.serverSnapshot = null;
  recordServerSnapshot();
  renderEditorAll({ reloadVideo: true });
  showView("editor");
  window.scrollTo(0, 0);
  updateActionButtons();
}

function openNewLesson() {
  stopVideoPlayback();
  const ed = state.editor;
  resetEditorTransient();
  ed.mode = "new";
  ed.id = null;
  ed.lesson = blankLesson();
  ed.videoVersion = 0;
  hideAlert(el.editorAlert);
  hideScriptFeedback();
  el.scriptJson.value = "";
  el.scriptFileName.textContent = "";
  el.scriptFileInput.value = "";
  ed.serverSnapshot = null;
  recordServerSnapshot();
  renderEditorAll({ reloadVideo: true });
  showView("editor");
  window.scrollTo(0, 0);
  updateActionButtons();
  try {
    el.fieldBook.focus();
  } catch (err) {
    /* ignore */
  }
}

function goBackToList() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  if (hasUnsavedChanges() && !window.confirm("当前有未保存的修改，确定返回课程列表吗？")) return;
  stopVideoPlayback();
  enterListView();
}

/* ================= 保存 / 创建 / 发布 / 切分 / 上传 ================= */

async function saveEditor(options) {
  const opts = options || {};
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return false;
  if (ed.mode === "new") return createLesson();
  let payload;
  try {
    payload = buildSavePayload();
  } catch (err) {
    if (err instanceof ValidationError) showEditorAlert(err.message, "error");
    else handleEditorError(err);
    return false;
  }
  if (Object.keys(payload).length === 0) {
    if (!opts.silent) showToast("当前没有未保存的修改。", "info");
    return true;
  }
  setEditorBusy("save");
  hideAlert(el.editorAlert);
  try {
    const detail = await apiCall("/lessons/" + encodeURIComponent(ed.id), { method: "PUT", body: payload });
    setLessonFromDetail(detail);
    renderEditorAll();
    if (!opts.silent) showToast("已保存修改。", "success");
    return true;
  } catch (err) {
    handleEditorError(err);
    return false;
  } finally {
    setEditorBusy(null);
  }
}

async function createLesson() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return false;
  let payload;
  try {
    payload = buildCreatePayload();
  } catch (err) {
    if (err instanceof ValidationError) showEditorAlert(err.message, "error");
    else handleEditorError(err);
    return false;
  }
  setEditorBusy("create");
  hideAlert(el.editorAlert);
  let detail;
  try {
    detail = await apiCall("/lessons", { method: "POST", body: payload });
  } catch (err) {
    setEditorBusy(null);
    handleEditorError(err);
    return false;
  }
  ed.mode = "edit";
  setLessonFromDetail(detail);
  ed.videoVersion = 0;
  ed.busy = false;
  ed.action = null;
  ed.uploadInProgress = false;
  renderEditorAll();
  loadVideoSource();
  hideAlert(el.editorAlert);
  showToast("课程已创建，当前为草稿。", "success");
  const hasPending = Boolean(ed.pendingVideoFile);
  updateActionButtons();
  if (hasPending) await uploadPendingVideo();
  return true;
}

async function uploadPendingVideo() {
  const ed = state.editor;
  const file = ed.pendingVideoFile;
  if (!file || !ed.id) return false;
  if (ed.busy || ed.uploadInProgress) return false;
  ed.uploadInProgress = true;
  ed.action = "upload";
  el.uploadProgress.hidden = false;
  el.uploadProgressFill.style.width = "0%";
  el.uploadProgressText.textContent = "准备上传…";
  syncVideoUI();
  updateActionButtons();
  try {
    const detail = await uploadLessonVideo(ed.id, file, {
      onProgress: (loaded, total) => {
        const pct = total > 0 ? Math.min(100, Math.round((loaded / total) * 100)) : 0;
        el.uploadProgressFill.style.width = pct + "%";
        el.uploadProgressText.textContent =
          "上传中 " + pct + "%（" + formatBytes(loaded) + " / " + formatBytes(total) + "）";
      },
    });
    applyMediaFromDetail(detail);
    ed.pendingVideoFile = null;
    ed.videoVersion += 1;
    loadVideoSource();
    hideAlert(el.editorAlert);
    showToast("视频已上传。", "success");
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      handleUnauthorized();
      return false;
    }
    if (err && err.handled) return false;
    showEditorAlert((err && err.message) || "视频上传失败，请重试。", "error");
    return false;
  } finally {
    ed.uploadInProgress = false;
    ed.action = null;
    syncVideoUI();
    refreshDirtyState();
  }
}

async function publishEditor() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  if (ed.mode === "new" || !ed.id) return;
  if (ed.pendingVideoFile) {
    showEditorAlert("已选择新的视频文件，请先点击「上传视频」后再发布。", "error");
    return;
  }
  if (isDirty()) {
    const saved = await saveEditor({ silent: true });
    if (!saved) return;
    if (state.view !== "editor") return;
  }
  const precheck = validatePublishable();
  if (!precheck.ok) {
    showEditorAlert(precheck.message, "error");
    return;
  }
  setEditorBusy("publish");
  hideAlert(el.editorAlert);
  try {
    const detail = await apiCall("/lessons/" + encodeURIComponent(ed.id) + "/publish", { method: "POST" });
    setLessonFromDetail(detail);
    renderEditorAll();
    showToast("课程已发布，学员端现在可见。", "success");
  } catch (err) {
    handleEditorError(err);
  } finally {
    setEditorBusy(null);
  }
}

async function unpublishLesson() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  if (ed.mode === "new" || !ed.id) return;
  if (!window.confirm("下架后，学员端将不再显示该课程。确定下架吗？")) return;
  setEditorBusy("unpublish");
  hideAlert(el.editorAlert);
  try {
    const detail = await apiCall("/lessons/" + encodeURIComponent(ed.id) + "/unpublish", { method: "POST" });
    const status = detail && detail.status === "published" ? "published" : "draft";
    ed.lesson.status = status;
    if (detail && detail.updated_at) ed.lesson.updated_at = detail.updated_at;
    renderEditorHeader();
    updateActionButtons();
    syncVideoUI();
    showToast("课程已下架，当前为草稿。", "success");
  } catch (err) {
    handleEditorError(err);
  } finally {
    setEditorBusy(null);
  }
}

async function alignLesson() {
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  if (ed.mode === "new" || !ed.id) return;
  if (ed.pendingVideoFile) {
    showEditorAlert("已选择新的视频文件，请先点击「上传视频」后再使用自动切分。", "error");
    return;
  }
  if (!ed.lesson.video_url) {
    showEditorAlert("请先上传课程视频，再使用自动切分。", "error");
    return;
  }
  if (isDirty()) {
    const saved = await saveEditor({ silent: true });
    if (!saved) return;
    if (state.view !== "editor") return;
  }
  setEditorBusy("align");
  hideAlert(el.editorAlert);
  try {
    const detail = await apiCall("/lessons/" + encodeURIComponent(ed.id) + "/align", { method: "POST" });
    setLessonFromDetail(detail);
    renderEditorAll();
    const warning = detail && detail.align_warning ? String(detail.align_warning) : "";
    if (warning) {
      showEditorAlert("自动切分已完成，但有以下提示：" + warning, "warning");
      showToast("自动切分完成，请逐轮试看核对。", "success");
    } else {
      showToast("自动切分完成，请逐轮试看核对时间。", "success");
    }
  } catch (err) {
    handleEditorError(err);
  } finally {
    setEditorBusy(null);
  }
}

function handleSaveClick() {
  if (state.editor.mode === "new") createLesson();
  else saveEditor();
}

function handlePublishClick() {
  if (state.editor.lesson.status === "published") unpublishLesson();
  else publishEditor();
}

function handleVideoFileSelected(file) {
  if (!file) return;
  const ed = state.editor;
  if (ed.busy || ed.uploadInProgress) return;
  const mp4Name = /\.mp4$/i.test(file.name || "");
  if (!mp4Name && file.type !== "video/mp4") {
    showEditorAlert("首版仅支持 MP4 视频文件，请选择 .mp4 文件。", "error");
    return;
  }
  if (file.size === 0) {
    showEditorAlert("所选视频文件为空，请重新选择。", "error");
    return;
  }
  ed.pendingVideoFile = file;
  hideAlert(el.editorAlert);
  syncVideoUI();
  refreshDirtyState();
  showToast(
    "已选择视频：" + file.name + (ed.mode === "edit" ? "，请点击「上传视频」。" : "，创建课程时自动上传。"),
    "info"
  );
}

function handlePreviewPlayClick() {
  if (!state.editor.lesson.video_url) return;
  const player = el.player;
  if (player.paused || player.ended) {
    const range = state.editor.previewRange;
    if (range) {
      const currentMs = player.currentTime * 1000;
      if (currentMs < range.startMs - 20 || currentMs >= range.endMs - 20) {
        try {
          player.currentTime = range.startMs / 1000;
        } catch (err) {
          /* ignore */
        }
      }
    }
    const promise = player.play();
    if (promise && typeof promise.catch === "function") {
      promise.catch(() => showToast("视频无法播放，请检查视频文件是否完整。", "error"));
    }
  } else {
    player.pause();
  }
}

function handleSeekInput() {
  if (!state.editor.lesson.video_url) return;
  clearPreviewRange();
  const target = Number(el.previewSeek.value);
  if (Number.isFinite(target)) {
    try {
      el.player.currentTime = target;
    } catch (err) {
      /* ignore */
    }
  }
  updateTimeUI();
}

/* ================= 事件绑定 ================= */

function bindMetadataField(element, field) {
  element.addEventListener("input", () => {
    if (state.editor.busy) return;
    state.editor.lesson[field] = element.value;
    refreshDirtyState();
  });
}

function bindEvents() {
  /* 登录 */
  el.loginForm.addEventListener("submit", handleLoginSubmit);
  el.loginPassword.addEventListener("input", () => {
    if (!el.loginError.hidden) showLoginError("");
  });
  el.togglePassword.addEventListener("click", () => {
    const show = el.loginPassword.type === "password";
    el.loginPassword.type = show ? "text" : "password";
    updatePasswordToggleUI(show);
    el.loginPassword.focus();
  });

  /* 课程列表 */
  el.listRefreshBtn.addEventListener("click", () => {
    if (!state.list.loading) loadLessons();
  });
  el.listRetryBtn.addEventListener("click", () => {
    if (!state.list.loading) loadLessons();
  });
  el.newLessonBtn.addEventListener("click", openNewLesson);
  el.listEmptyNewBtn.addEventListener("click", openNewLesson);
  el.listLogoutBtn.addEventListener("click", handleLogout);
  el.lessonTbody.addEventListener("click", (event) => {
    const button = event.target.closest("[data-edit-id]");
    if (!button) return;
    openExistingLesson(button.dataset.editId);
  });

  /* 编辑器顶栏 */
  el.editorBackBtn.addEventListener("click", goBackToList);
  el.editorLogoutBtn.addEventListener("click", handleLogout);
  el.editorSaveBtn.addEventListener("click", handleSaveClick);
  el.editorPublishBtn.addEventListener("click", handlePublishClick);
  el.editorAlignBtn.addEventListener("click", alignLesson);

  /* 基本信息 */
  bindMetadataField(el.fieldBook, "book");
  bindMetadataField(el.fieldLessonNo, "lesson_no");
  bindMetadataField(el.fieldTitleEn, "title_en");
  bindMetadataField(el.fieldTitleZh, "title_zh");

  /* 脚本导入 */
  el.scriptFileBtn.addEventListener("click", () => {
    if (state.editor.busy) return;
    el.scriptFileInput.click();
  });
  el.scriptFileInput.addEventListener("change", () => {
    const files = el.scriptFileInput.files;
    const file = files && files.length ? files[0] : null;
    el.scriptFileInput.value = "";
    if (file) handleScriptFileSelected(file);
  });
  el.scriptApplyBtn.addEventListener("click", () => {
    applyScriptFromTextarea(false);
  });
  el.scriptJson.addEventListener("input", hideScriptFeedback);

  /* 角色 */
  el.addRoleBtn.addEventListener("click", addRole);
  el.rolesTbody.addEventListener("input", handleRoleInput);
  el.rolesTbody.addEventListener("click", (event) => {
    const button = event.target.closest('button[data-role-action="delete"]');
    if (!button) return;
    const row = button.closest("tr[data-role-index]");
    const idx = Number(row && row.dataset.roleIndex);
    deleteRole(idx);
  });

  /* 轮次 */
  el.addTurnBtn.addEventListener("click", addTurn);
  el.turnsTbody.addEventListener("input", handleTurnInput);
  el.turnsTbody.addEventListener("change", handleTurnChange);
  el.turnsTbody.addEventListener("click", handleTurnsClick);

  /* 遮挡配置 */
  el.maskTopRange.addEventListener("input", () => {
    if (state.editor.busy) return;
    state.editor.lesson.mask.top = Number(el.maskTopRange.value);
    syncMaskUI("top-range");
    refreshDirtyState();
  });
  el.maskBottomRange.addEventListener("input", () => {
    if (state.editor.busy) return;
    state.editor.lesson.mask.bottom = Number(el.maskBottomRange.value);
    syncMaskUI("bottom-range");
    refreshDirtyState();
  });
  el.maskTop.addEventListener("input", () => {
    if (state.editor.busy) return;
    const raw = el.maskTop.value;
    state.editor.lesson.mask.top = raw === "" ? null : Number(raw);
    syncMaskUI("top-num");
    refreshDirtyState();
  });
  el.maskBottom.addEventListener("input", () => {
    if (state.editor.busy) return;
    const raw = el.maskBottom.value;
    state.editor.lesson.mask.bottom = raw === "" ? null : Number(raw);
    syncMaskUI("bottom-num");
    refreshDirtyState();
  });
  el.maskResetBtn.addEventListener("click", () => {
    if (state.editor.busy) return;
    state.editor.lesson.mask = { top: DEFAULT_MASK.top, bottom: DEFAULT_MASK.bottom };
    syncMaskUI("reset");
    refreshDirtyState();
  });

  /* 视频上传与预览 */
  el.videoPickBtn.addEventListener("click", () => {
    if (state.editor.busy || state.editor.uploadInProgress) return;
    el.videoFileInput.click();
  });
  el.videoFileInput.addEventListener("change", () => {
    const files = el.videoFileInput.files;
    const file = files && files.length ? files[0] : null;
    el.videoFileInput.value = "";
    handleVideoFileSelected(file);
  });
  el.videoPendingClear.addEventListener("click", () => {
    if (state.editor.busy || state.editor.uploadInProgress) return;
    state.editor.pendingVideoFile = null;
    syncVideoUI();
    refreshDirtyState();
  });
  el.videoUploadBtn.addEventListener("click", () => {
    if (state.editor.mode === "new") return;
    uploadPendingVideo();
  });
  el.previewPlayBtn.addEventListener("click", handlePreviewPlayClick);
  el.previewSeek.addEventListener("input", handleSeekInput);
  el.previewSeek.addEventListener("pointerdown", () => {
    state.editor.seekDragging = true;
  });
  window.addEventListener("pointerup", () => {
    state.editor.seekDragging = false;
  });
  window.addEventListener("pointercancel", () => {
    state.editor.seekDragging = false;
  });
  el.player.addEventListener("loadstart", () => {
    el.videoError.hidden = true;
  });
  el.player.addEventListener("loadedmetadata", () => {
    el.videoError.hidden = true;
    updateTimeUI();
    updatePlayButtonUI();
  });
  el.player.addEventListener("durationchange", updateTimeUI);
  el.player.addEventListener("timeupdate", () => {
    updateTimeUI();
    const range = state.editor.previewRange;
    if (range && !el.player.paused && el.player.currentTime * 1000 >= range.endMs) {
      finishPreviewRange(range);
    }
  });
  el.player.addEventListener("play", () => {
    updatePlayButtonUI();
    if (state.editor.previewRange) startRangeWatch();
  });
  el.player.addEventListener("pause", () => {
    cancelAnimationFrame(state.editor.rangeRaf);
    state.editor.rangeRaf = 0;
    updatePlayButtonUI();
  });
  el.player.addEventListener("ended", () => {
    clearPreviewRange();
    updatePlayButtonUI();
    updateTimeUI();
  });
  el.player.addEventListener("error", () => {
    if (!el.player.getAttribute("src")) return;
    el.videoError.hidden = false;
    updatePlayButtonUI();
  });

  /* 离开页面提醒 */
  window.addEventListener("beforeunload", (event) => {
    if (state.view === "editor" && hasUnsavedChanges()) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
}

/* ================= 启动 ================= */

async function boot() {
  bindEvents();
  try {
    const session = await apiRequest("/session", { method: "GET" });
    if (session && session.authenticated === true) {
      await enterListView();
    } else {
      showView("login");
      setTimeout(() => {
        try {
          el.loginPassword.focus();
        } catch (err) {
          /* ignore */
        }
      }, 0);
    }
  } catch (err) {
    showView("login");
    showLoginError((err && err.message) || "无法连接后台服务，请稍后重试。");
    setTimeout(() => {
      try {
        el.loginPassword.focus();
      } catch (e) {
        /* ignore */
      }
    }, 0);
  } finally {
    el.bootLoading.hidden = true;
  }
}

boot().catch((err) => {
  el.bootLoading.hidden = true;
  showView("login");
  showLoginError("页面初始化失败：" + ((err && err.message) || "未知错误"));
});
