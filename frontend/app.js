const TOKEN_KEY = "ecosort_access_token";
const USER_KEY = "ecosort_user";

const CLASS_COLORS = {
    BIODEGRADABLE: "#2e7d32",
    CARDBOARD: "#ef6c00",
    GLASS: "#0277bd",
    METAL: "#546e7a",
    PAPER: "#6a1b9a",
    PLASTIC: "#c62828",
};

const fileInput = document.getElementById("fileInput");
const dropZone = document.getElementById("dropZone");
const confRange = document.getElementById("confRange");
const confValue = document.getElementById("confValue");
const predictBtn = document.getElementById("predictBtn");
const clearBtn = document.getElementById("clearBtn");
const cameraToggleBtn = document.getElementById("cameraToggleBtn");
const capturePredictBtn = document.getElementById("capturePredictBtn");
const cameraPanel = document.getElementById("cameraPanel");
const cameraVideo = document.getElementById("cameraVideo");
const cameraCanvas = document.getElementById("cameraCanvas");
const errorBox = document.getElementById("errorBox");
const canvas = document.getElementById("resultCanvas");
const ctx = canvas.getContext("2d");
const placeholderText = document.getElementById("placeholderText");
const metaInfo = document.getElementById("metaInfo");
const emptyResult = document.getElementById("emptyResult");
const resultPanel = document.getElementById("resultPanel");
const countsList = document.getElementById("countsList");
const guidesList = document.getElementById("guidesList");
const detectionsBody = document.getElementById("detectionsBody");
const serverStatus = document.getElementById("serverStatus");
const feedbackBox = document.getElementById("feedbackBox");
const statsBox = document.getElementById("statsBox");
const historyBox = document.getElementById("historyBox");
const refreshHistoryBtn = document.getElementById("refreshHistoryBtn");
const clearMyHistoryBtn = document.getElementById("clearMyHistoryBtn");

// Auth, Account & Admin elements
const authStatusEl = document.getElementById("auth-status");
const openAuthBtn = document.getElementById("btn-open-auth");
const logoutBtn = document.getElementById("btn-logout");
const authModal = document.getElementById("auth-modal");
const authModalTitle = document.getElementById("auth-modal-title");
const authModalSub = document.getElementById("auth-modal-sub");
const authCloseBtn = document.getElementById("auth-close");
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const forgotPanel = document.getElementById("forgot-panel");
const forgotRequestForm = document.getElementById("forgot-request-form");
const resetConfirmForm = document.getElementById("reset-confirm-form");
const resetTokenHint = document.getElementById("reset-token-hint");
const authErrorEl = document.getElementById("auth-error");
const switchRegisterBtn = document.getElementById("btn-switch-register");
const switchLoginBtn = document.getElementById("btn-switch-login");
const switchForgotBtn = document.getElementById("btn-switch-forgot");

const accountSection = document.getElementById("account-section");
const deleteMyAccountBtn = document.getElementById("btn-delete-my-account");

const adminSection = document.getElementById("admin-section");
const adminOutput = document.getElementById("admin-output");
const loadUsersBtn = document.getElementById("btn-load-users");
const loadFeedbacksBtn = document.getElementById("btn-load-feedbacks");
const loadAdminDetectionsBtn = document.getElementById("btn-load-admin-detections");
const adminDeleteUserIdInput = document.getElementById("admin-delete-user-id");
const adminDeleteUserBtn = document.getElementById("btn-admin-delete-user");

let selectedFile = null;
let loadedImage = null;
let currentDetectionId = null;
let classNames = [];
let cameraStream = null;
let isBusy = false;

function setButtonVisible(el, visible) {
    if (!el) return;
    el.hidden = !visible;
    el.classList.toggle("hidden", !visible);
    el.style.display = visible ? "" : "none";
}

function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
}

function getCurrentUser() {
    try {
        return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
        return null;
    }
}

function setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    renderAuthUI();
}

function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    if (adminOutput) adminOutput.innerHTML = "";
    renderAuthUI();
}

function authHeaders(extra = {}) {
    const token = getToken();
    return token ? { Authorization: `Bearer ${token}`, ...extra } : { ...extra };
}

function isAdminUser() {
    const u = getCurrentUser();
    return Boolean(u && u.role === "admin");
}

function renderAuthUI() {
    const user = getCurrentUser();
    if (user) {
        if (authStatusEl) authStatusEl.textContent = `Xin chào ${user.username} (${user.role})`;
        setButtonVisible(openAuthBtn, false);
        setButtonVisible(logoutBtn, true);
        setButtonVisible(clearMyHistoryBtn, true);
        if (accountSection) accountSection.hidden = user.role === "admin";
        if (adminSection) adminSection.hidden = user.role !== "admin";
    } else {
        if (authStatusEl) authStatusEl.textContent = "Đang dùng chế độ khách";
        setButtonVisible(openAuthBtn, true);
        setButtonVisible(logoutBtn, false);
        setButtonVisible(clearMyHistoryBtn, false);
        if (accountSection) accountSection.hidden = true;
        if (adminSection) adminSection.hidden = true;
    }
}

async function syncCurrentSession() {
    const token = getToken();
    if (!token) {
        clearSession();
        return;
    }
    try {
        const res = await fetch("/auth/me", { headers: authHeaders() });
        if (!res.ok) {
            clearSession();
            return;
        }
        const freshUser = await res.json();
        localStorage.setItem(USER_KEY, JSON.stringify(freshUser));
        renderAuthUI();
    } catch {
        renderAuthUI();
    }
}

function switchAuthTab(mode) {
    if (authErrorEl) authErrorEl.textContent = "";
    if (loginForm) loginForm.hidden = mode !== "login";
    if (registerForm) registerForm.hidden = mode !== "register";
    if (forgotPanel) forgotPanel.hidden = mode !== "forgot";

    if (switchRegisterBtn) switchRegisterBtn.hidden = mode === "register";
    if (switchLoginBtn) switchLoginBtn.hidden = mode === "login";
    if (switchForgotBtn) switchForgotBtn.hidden = mode === "forgot";

    if (mode === "register") {
        authModalTitle.textContent = "Đăng ký tài khoản";
        authModalSub.textContent = "Tạo tài khoản bằng tên đăng nhập, email và mật khẩu";
    } else if (mode === "forgot") {
        authModalTitle.textContent = "Quên mật khẩu";
        authModalSub.textContent = "Nhập email để lấy mã xác nhận và đặt lại mật khẩu mới";
    } else {
        authModalTitle.textContent = "Đăng nhập";
        authModalSub.textContent = "Đăng nhập để lưu lịch sử nhận diện của bạn";
    }
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function setBusyState(busy) {
    isBusy = busy;
    predictBtn.disabled = busy || !selectedFile || !loadedImage;
    clearBtn.disabled = busy || (!selectedFile && !loadedImage);
    capturePredictBtn.disabled = busy || !cameraStream;
    cameraToggleBtn.disabled = busy;
    refreshHistoryBtn.disabled = busy;
    if (clearMyHistoryBtn) clearMyHistoryBtn.disabled = busy;
}

async function checkServerHealth() {
    try {
        const res = await fetch("/health");
        if (!res.ok) throw new Error("Server lỗi");
        const data = await res.json();
        if (data.status !== "ok") throw new Error("Chưa nạp được mô hình");
        classNames = Array.isArray(data.classes) ? data.classes : [];
        serverStatus.textContent = `Sẵn sàng (${classNames.length} nhóm rác)`;
        serverStatus.className = "status-badge status-ok";
    } catch {
        serverStatus.textContent = "Mất kết nối API";
        serverStatus.className = "status-badge status-err";
    }
}

function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
}

function clearError() {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
}

function drawImageOnly(img) {
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0);
    canvas.style.display = "block";
    placeholderText.classList.add("hidden");
}

function hexToRgba(hex, alpha) {
    const clean = String(hex || "").replace("#", "").trim();
    if (clean.length !== 6) return `rgba(31, 122, 76, ${alpha})`;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function getValidPolygon(polygon) {
    if (!Array.isArray(polygon) || polygon.length < 3) return null;
    const pts = polygon
        .map((pt) => (Array.isArray(pt) && pt.length >= 2 ? [Number(pt[0]), Number(pt[1])] : null))
        .filter((pt) => pt && Number.isFinite(pt[0]) && Number.isFinite(pt[1]));
    return pts.length >= 3 ? pts : null;
}

function drawDetections(img, detections) {
    drawImageOnly(img);

    const lineWidth = Math.max(3, Math.round(Math.min(img.naturalWidth, img.naturalHeight) * 0.004));
    const fontSize = Math.max(16, Math.round(Math.min(img.naturalWidth, img.naturalHeight) * 0.024));
    ctx.font = `bold ${fontSize}px "Segoe UI", sans-serif`;
    ctx.textBaseline = "top";

    (detections || []).forEach((item) => {
        const poly = getValidPolygon(item.polygon);
        const hasBbox = Array.isArray(item.bbox) && item.bbox.length >= 4;
        if (!poly && !hasBbox) return;

        const color = CLASS_COLORS[item.label] || "#1f7a4c";
        const text = `${item.label} ${Math.round((item.confidence || 0) * 100)}%`;

        let anchorX = 0;
        let anchorY = 0;

        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = lineWidth;
        ctx.lineJoin = "round";

        if (poly) {
            ctx.beginPath();
            poly.forEach(([px, py], idx) => {
                if (idx === 0) {
                    ctx.moveTo(px, py);
                    anchorX = px;
                    anchorY = py;
                } else {
                    ctx.lineTo(px, py);
                }
                if (px < anchorX) anchorX = px;
                if (py < anchorY) anchorY = py;
            });
            ctx.closePath();
            ctx.fillStyle = hexToRgba(color, 0.24);
            ctx.fill();
            ctx.stroke();
        } else {
            const [x1, y1, x2, y2] = item.bbox.map(Number);
            ctx.fillStyle = hexToRgba(color, 0.14);
            ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
            ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
            anchorX = x1;
            anchorY = y1;
        }

        const padX = Math.round(fontSize * 0.35);
        const padY = Math.round(fontSize * 0.2);
        const textW = ctx.measureText(text).width;
        const boxW = textW + padX * 2;
        const boxH = fontSize + padY * 2;

        let labelX = Math.max(0, anchorX);
        if (labelX + boxW > canvas.width) {
            labelX = Math.max(0, canvas.width - boxW);
        }

        let labelY = anchorY - boxH;
        if (labelY < 0) {
            labelY = Math.max(0, anchorY);
        }

        ctx.fillStyle = color;
        ctx.fillRect(labelX, labelY, boxW, boxH);

        ctx.fillStyle = "#ffffff";
        ctx.fillText(text, labelX + padX, labelY + padY);
        ctx.restore();
    });
}

function renderResults(data) {
    emptyResult.classList.add("hidden");
    resultPanel.classList.remove("hidden");

    const detections = Array.isArray(data.detections) ? data.detections : [];
    const counts = data.counts || {};
    const guides = data.guides || {};
    const polyCount = detections.filter((d) => Boolean(getValidPolygon(d.polygon))).length;
    const modeNote = polyCount > 0 ? ` • Vùng phân đoạn: ${polyCount}/${detections.length} đa giác` : "";

    metaInfo.textContent = `Kích thước ảnh: ${data.width} × ${data.height} px • Thời gian xử lý: ${data.inference_ms} ms • Phát hiện: ${detections.length} vật thể${modeNote}`;
    metaInfo.classList.remove("hidden");

    countsList.innerHTML = "";
    const entries = Object.entries(counts);
    if (entries.length === 0) {
        countsList.innerHTML = `<div class="count-item">Không phát hiện vật thể nào vượt ngưỡng tin cậy.</div>`;
    } else {
        entries.forEach(([label, count]) => {
            const color = CLASS_COLORS[label] || "#1f7a4c";
            const guide = guides[label];
            const viName = guide ? guide.ten_tieng_viet : label;

            const div = document.createElement("div");
            div.className = "count-item";
            div.style.borderTop = `4px solid ${color}`;
            div.innerHTML = `
        <div class="count-label" style="color:${escapeHtml(color)}">${escapeHtml(label)}</div>
        <div style="font-size:0.84rem;color:#4a5850">${escapeHtml(viName)}</div>
        <div class="count-num">${escapeHtml(count)}</div>
      `;
            countsList.appendChild(div);
        });
    }

    guidesList.innerHTML = "";
    if (entries.length === 0) {
        guidesList.innerHTML = `<p style="color:#5c6b63;font-size:0.9rem">Thử giảm ngưỡng tin cậy (conf) hoặc chụp rõ vật thể hơn.</p>`;
    } else {
        entries.forEach(([label]) => {
            const g = guides[label];
            if (!g) return;
            const color = CLASS_COLORS[label] || "#1f7a4c";
            const card = document.createElement("div");
            card.className = "guide-card";
            card.style.borderLeftColor = color;
            card.innerHTML = `
        <div class="guide-title">${escapeHtml(g.ten_tieng_viet)} (${escapeHtml(label)})</div>
        <div class="guide-bin">${escapeHtml(g.nhom_thung)}</div>
        <p><strong>Cách xử lý:</strong> ${escapeHtml(g.huong_dan)}</p>
        ${g.tai_che ? `<p><strong>Tái chế:</strong> ${escapeHtml(g.tai_che)}</p>` : ""}
      `;
            guidesList.appendChild(card);
        });
    }

    detectionsBody.innerHTML = "";
    detections.forEach((d, idx) => {
        const poly = getValidPolygon(d.polygon);
        const bboxText = Array.isArray(d.bbox)
            ? `[${d.bbox.map((v) => Math.round(v)).join(", ")}]`
            : "";
        const shapeInfo = poly ? `Polygon (${poly.length} điểm) • ${bboxText}` : bboxText;
        const tr = document.createElement("tr");
        tr.innerHTML = `
      <td>${idx + 1}</td>
      <td><strong>${escapeHtml(d.label)}</strong></td>
      <td>${(Number(d.confidence || 0) * 100).toFixed(1)}%</td>
      <td>${escapeHtml(shapeInfo)}</td>
    `;
        detectionsBody.appendChild(tr);
    });
}

function loadImageFromBlobOrFile(blobOrFile) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => {
            const img = new Image();
            img.onload = () => resolve(img);
            img.onerror = () => reject(new Error("Không đọc được ảnh đã chọn."));
            img.src = e.target.result;
        };
        reader.onerror = () => reject(new Error("Không đọc được file ảnh."));
        reader.readAsDataURL(blobOrFile);
    });
}

async function handleFileSelect(file) {
    if (!file) return;
    clearError();
    try {
        const img = await loadImageFromBlobOrFile(file);
        selectedFile = file;
        loadedImage = img;
        drawImageOnly(img);
        metaInfo.classList.add("hidden");
        resultPanel.classList.add("hidden");
        emptyResult.classList.remove("hidden");
        feedbackBox.innerHTML = "";
        currentDetectionId = null;
        setBusyState(false);
    } catch (err) {
        showError(err.message || "Không mở được ảnh.");
    }
}

async function runPredict(fileOrBlob, filename = "upload.jpg", previewImg = null) {
    if (!fileOrBlob) return;
    clearError();
    setBusyState(true);
    const prevPredictLabel = predictBtn.textContent;
    predictBtn.textContent = "Đang nhận diện...";

    try {
        const img = previewImg || (await loadImageFromBlobOrFile(fileOrBlob));
        loadedImage = img;

        const formData = new FormData();
        formData.append("file", fileOrBlob, filename);
        formData.append("conf", confRange.value);

        const res = await fetch("/predict", {
            method: "POST",
            headers: authHeaders(),
            body: formData,
        });

        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Lỗi khi nhận diện ảnh.");
        }

        drawDetections(loadedImage, data.detections);
        renderResults(data);
        currentDetectionId = data.detection_id ?? null;
        renderFeedback();

        if (getCurrentUser()) {
            await loadHistory();
        }
        if (isAdminUser()) {
            await loadStats();
        }
    } catch (err) {
        showError(err.message || "Không thể kết nối tới server.");
    } finally {
        predictBtn.textContent = prevPredictLabel;
        setBusyState(false);
    }
}

function stopCamera() {
    const activeStream = cameraStream || cameraVideo.srcObject;
    if (activeStream && typeof activeStream.getTracks === "function") {
        activeStream.getTracks().forEach((track) => {
            try {
                track.enabled = false;
                track.stop();
            } catch {
                // bỏ qua nếu track đã dừng
            }
        });
    }
    cameraStream = null;
    cameraVideo.pause();
    cameraVideo.srcObject = null;
    cameraPanel.classList.add("hidden");
    cameraToggleBtn.textContent = "Bật camera";
    capturePredictBtn.disabled = true;
}

async function toggleCamera() {
    clearError();
    if (cameraStream) {
        stopCamera();
        return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showError("Trình duyệt không hỗ trợ camera hoặc đang mở qua kết nối không an toàn (cần localhost hoặc HTTPS).");
        return;
    }

    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: "environment" } },
            audio: false,
        });
        cameraVideo.srcObject = cameraStream;
        await cameraVideo.play();
        cameraPanel.classList.remove("hidden");
        cameraToggleBtn.textContent = "Tắt camera";
        capturePredictBtn.disabled = isBusy;
    } catch (err) {
        stopCamera();
        showError("Không bật được camera: " + (err.message || "Vui lòng kiểm tra quyền truy cập camera."));
    }
}

function captureFromCamera() {
    if (!cameraStream || !cameraVideo.videoWidth || !cameraVideo.videoHeight) {
        showError("Camera chưa sẵn sàng khung hình.");
        return;
    }

    cameraCanvas.width = cameraVideo.videoWidth;
    cameraCanvas.height = cameraVideo.videoHeight;
    const camCtx = cameraCanvas.getContext("2d");
    camCtx.drawImage(cameraVideo, 0, 0, cameraCanvas.width, cameraCanvas.height);

    stopCamera();

    cameraCanvas.toBlob(
        async (blob) => {
            if (!blob) {
                showError("Không chụp được ảnh từ camera.");
                return;
            }
            const shotFile = new File([blob], `camera_${Date.now()}.jpg`, { type: "image/jpeg" });
            selectedFile = shotFile;
            const snapImg = await loadImageFromBlobOrFile(shotFile);
            await runPredict(shotFile, shotFile.name, snapImg);
        },
        "image/jpeg",
        0.92
    );
}

fileInput.addEventListener("change", (e) => handleFileSelect(e.target.files[0]));

dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
});

dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("dragover");
});

dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelect(file);
});

confRange.addEventListener("input", () => {
    confValue.textContent = Number(confRange.value).toFixed(2);
});

predictBtn.addEventListener("click", () => {
    if (!selectedFile) return;
    runPredict(selectedFile, selectedFile.name || "upload.jpg", loadedImage);
});

clearBtn.addEventListener("click", () => {
    selectedFile = null;
    loadedImage = null;
    fileInput.value = "";
    canvas.style.display = "none";
    placeholderText.classList.remove("hidden");
    metaInfo.classList.add("hidden");
    resultPanel.classList.add("hidden");
    emptyResult.classList.remove("hidden");
    feedbackBox.innerHTML = "";
    currentDetectionId = null;
    clearError();
    setBusyState(false);
});

cameraToggleBtn.addEventListener("click", toggleCamera);
capturePredictBtn.addEventListener("click", captureFromCamera);
refreshHistoryBtn.addEventListener("click", () => loadHistory());
window.addEventListener("beforeunload", stopCamera);

function renderFeedback() {
    if (currentDetectionId === null) {
        feedbackBox.innerHTML = `<p class="fb-note">Chế độ khách không lưu lịch sử nên không có mã phản hồi.</p>`;
        return;
    }
    const options = classNames
        .map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`)
        .join("");
    feedbackBox.innerHTML = `
      <p class="fb-note">Kết quả nhận diện có đúng không?</p>
      <div class="action-row">
        <button id="fbYes" class="btn-primary" type="button">✅ Chính xác</button>
        <button id="fbNo" class="btn-secondary" type="button">❌ Sai rồi</button>
      </div>
      <div id="fbWrong" class="hidden fb-wrong">
        <label for="fbLabel">Loại rác bị nhận sai thật ra là:</label>
        <select id="fbLabel"><option value="">(không chọn)</option>${options}</select>
        <button id="fbSend" class="btn-primary" type="button">Gửi phản hồi</button>
      </div>`;
    document.getElementById("fbYes").onclick = () => sendFeedback(true, null);
    document.getElementById("fbNo").onclick = () => document.getElementById("fbWrong").classList.remove("hidden");
    document.getElementById("fbSend").onclick = () => {
        const label = document.getElementById("fbLabel").value;
        sendFeedback(false, label || null);
    };
}

async function sendFeedback(isCorrect, label) {
    try {
        const res = await fetch("/feedback", {
            method: "POST",
            headers: authHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify({
                detection_id: currentDetectionId,
                is_correct: isCorrect,
                correct_label: label,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Không gửi được phản hồi.");
        feedbackBox.innerHTML = `<p class="fb-note">Cảm ơn bạn đã phản hồi!</p>`;
        if (isAdminUser()) {
            await loadStats();
        }
    } catch (err) {
        showError(err.message || "Không gửi được phản hồi.");
    }
}

async function loadStats() {
    if (!isAdminUser() || !statsBox) return;
    try {
        const res = await fetch("/stats", { headers: authHeaders() });
        if (!res.ok) throw new Error("stats");
        const s = await res.json();
        const entries = Object.entries(s.by_class || {}).sort((a, b) => b[1] - a[1]);
        const max = entries.length ? Math.max(1, entries[0][1]) : 1;
        const rate =
            s.accuracy_rate === null || s.accuracy_rate === undefined
                ? "chưa có phản hồi"
                : `${(Number(s.accuracy_rate) * 100).toFixed(0)}% (${s.feedback_correct}/${s.feedback_total})`;
        const bars = entries
            .map(([label, n]) => {
                const color = CLASS_COLORS[label] || "#1f7a4c";
                const pct = Math.round((Number(n) / max) * 100);
                return `<div class="bar-row"><span class="bar-label">${escapeHtml(label)}</span>
              <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${escapeHtml(color)}"></div></div>
              <span class="bar-num">${escapeHtml(n)}</span></div>`;
            })
            .join("");
        statsBox.className = "";
        statsBox.innerHTML = `
          <p class="meta-info">Số ảnh đã nhận diện: <strong>${escapeHtml(s.images)}</strong> • Tổng số khung: <strong>${escapeHtml(s.detections)}</strong> • Đánh giá đúng: <strong>${escapeHtml(rate)}</strong></p>
          ${bars || '<p class="fb-note">Chưa có dữ liệu.</p>'}`;
    } catch {
        statsBox.className = "empty-state";
        statsBox.textContent = "Chưa tải được thống kê.";
    }
}

function formatCountsSummary(item) {
    if (item.counts && typeof item.counts === "object") {
        const parts = Object.entries(item.counts).filter(([, v]) => Number(v) > 0).map(([k, v]) => `${k}: ${v}`);
        if (parts.length) return parts.join(", ");
    }
    return "0 vật thể";
}

function formatCountsMap(countsObj) {
    if (!countsObj || typeof countsObj !== "object") return "-";
    const entries = Object.entries(countsObj).filter(([, v]) => Number(v) > 0);
    if (!entries.length) return "0 vật thể";
    return entries.map(([k, v]) => `${k}: ${v}`).join(", ");
}

function formatTimeLocal(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr);
    return d.toLocaleString("vi-VN");
}

function renderAdminTable(headers, rowsHtml) {
    if (!adminOutput) return;
    if (!rowsHtml) {
        adminOutput.innerHTML = `<p class="empty-state">Không có dữ liệu để hiển thị.</p>`;
        return;
    }
    adminOutput.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead><tr>${headers.map((h) => `<th>${escapeHtml(h)}</th>`).join("")}</tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>`;
}

async function loadAdminUsersTable() {
    if (!adminOutput) return;
    try {
        const res = await fetch("/admin/users", { headers: authHeaders() });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || "Không tải được danh sách người dùng.");
        const list = Array.isArray(data) ? data : [];
        const rows = list
            .map(
                (u) => `<tr>
                  <td>#${escapeHtml(u.id)}</td>
                  <td><strong>${escapeHtml(u.username)}</strong></td>
                  <td>${escapeHtml(u.email || "-")}</td>
                  <td>${escapeHtml(u.role || "user")}</td>
                  <td>${escapeHtml(formatTimeLocal(u.created_at))}</td>
                </tr>`
            )
            .join("");
        renderAdminTable(["ID", "Tên đăng nhập", "Email", "Vai trò", "Ngày tạo"], rows);
    } catch (err) {
        adminOutput.innerHTML = `<p class="error-box">${escapeHtml(err.message)}</p>`;
    }
}

async function loadAdminFeedbacksTable() {
    if (!adminOutput) return;
    try {
        const res = await fetch("/admin/feedbacks", { headers: authHeaders() });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || "Không tải được phản hồi.");
        const list = Array.isArray(data) ? data : [];
        const rows = list
            .map(
                (f) => `<tr>
                  <td>#${escapeHtml(f.id)}</td>
                  <td>#${escapeHtml(f.detection_id ?? "-")}</td>
                  <td><strong>${escapeHtml(f.correct_label || "-")}</strong></td>
                  <td>${escapeHtml(f.note || "-")}</td>
                  <td>${escapeHtml(formatTimeLocal(f.created_at))}</td>
                  <td>${f.conf !== undefined && f.conf !== null ? escapeHtml(Number(f.conf).toFixed(2)) : "-"}</td>
                  <td>${escapeHtml(formatCountsMap(f.detected_counts))}</td>
                </tr>`
            )
            .join("");
        renderAdminTable(["ID", "Detection", "Nhãn đúng", "Ghi chú", "Thời gian", "conf", "Phát hiện"], rows);
    } catch (err) {
        adminOutput.innerHTML = `<p class="error-box">${escapeHtml(err.message)}</p>`;
    }
}

async function loadAdminDetectionsTable() {
    if (!adminOutput) return;
    try {
        const res = await fetch("/admin/detections?limit=50", { headers: authHeaders() });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || "Không tải được lịch sử hệ thống.");
        const list = Array.isArray(data) ? data : [];
        const rows = list
            .map((d) => {
                const userLabel = d.username ? `${d.username} (#${d.user_id ?? ""})` : d.user_id ? `User #${d.user_id}` : "Khách";
                const sizeText = d.width && d.height ? `${d.width}×${d.height}` : "-";
                const confText = d.conf !== undefined && d.conf !== null ? Number(d.conf).toFixed(2) : "-";
                const msText = d.inference_ms !== undefined && d.inference_ms !== null ? `${d.inference_ms} ms` : "-";
                return `<tr>
                  <td>#${escapeHtml(d.id)}</td>
                  <td>${escapeHtml(userLabel)}</td>
                  <td>${escapeHtml(formatTimeLocal(d.created_at))}</td>
                  <td>${escapeHtml(sizeText)}</td>
                  <td>${escapeHtml(confText)}</td>
                  <td><strong>${escapeHtml(d.total ?? 0)}</strong> (${escapeHtml(formatCountsMap(d.counts))})</td>
                  <td>${escapeHtml(msText)}</td>
                </tr>`;
            })
            .join("");
        renderAdminTable(["ID", "Người dùng", "Thời gian", "Kích thước", "conf", "Phát hiện", "Xử lý"], rows);
    } catch (err) {
        adminOutput.innerHTML = `<p class="error-box">${escapeHtml(err.message)}</p>`;
    }
}

async function loadHistory() {
    if (!getCurrentUser()) {
        historyBox.className = "empty-state";
        historyBox.textContent = "Khách chưa đăng nhập sẽ không lưu lịch sử. Hãy đăng nhập tài khoản để lưu và xem lịch sử của bạn.";
        return;
    }

    try {
        const res = await fetch("/history?limit=15", { headers: authHeaders() });
        if (!res.ok) throw new Error("history");
        const items = await res.json();
        if (!Array.isArray(items) || items.length === 0) {
            historyBox.className = "empty-state";
            historyBox.textContent = "Tài khoản này chưa có lịch sử nhận diện nào.";
            return;
        }

        const rows = items
            .map((row) => {
                const id = row.id ?? "";
                const timeText = formatTimeLocal(row.created_at);
                const sizeText = row.width && row.height ? `${row.width}×${row.height}` : "-";
                const confText = row.conf !== undefined && row.conf !== null ? Number(row.conf).toFixed(2) : "-";
                const totalText = row.total ?? 0;
                const detailText = formatCountsSummary(row);
                const msText = row.inference_ms !== undefined && row.inference_ms !== null ? `${row.inference_ms} ms` : "-";
                return `<tr>
                  <td>#${escapeHtml(id)}</td>
                  <td>${escapeHtml(timeText)}</td>
                  <td>${escapeHtml(sizeText)}</td>
                  <td>${escapeHtml(confText)}</td>
                  <td><strong>${escapeHtml(totalText)}</strong> (${escapeHtml(detailText)})</td>
                  <td>${escapeHtml(msText)}</td>
                  <td><button class="btn-secondary btn-del-history" type="button" data-id="${escapeHtml(id)}">Xóa</button></td>
                </tr>`;
            })
            .join("");

        historyBox.className = "table-wrap";
        historyBox.innerHTML = `
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Thời gian</th>
                <th>Kích thước</th>
                <th>conf</th>
                <th>Phát hiện</th>
                <th>Xử lý</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>`;

        historyBox.querySelectorAll(".btn-del-history").forEach((btn) => {
            btn.addEventListener("click", async () => {
                const itemId = btn.getAttribute("data-id");
                if (!itemId) return;
                clearError();
                try {
                    const resDel = await fetch(`/history/${itemId}`, {
                        method: "DELETE",
                        headers: authHeaders(),
                    });
                    const dataDel = await resDel.json().catch(() => ({}));
                    if (!resDel.ok) {
                        throw new Error(dataDel.detail || "Không xóa được bản ghi lịch sử.");
                    }
                    await loadHistory();
                    if (isAdminUser()) {
                        await loadStats();
                    }
                } catch (err) {
                    showError(err.message || "Không xóa được bản ghi lịch sử.");
                }
            });
        });
    } catch {
        historyBox.className = "empty-state";
        historyBox.textContent = "Chưa tải được lịch sử nhận diện.";
    }
}

function initAuthAndAdmin() {
    openAuthBtn?.addEventListener("click", () => {
        switchAuthTab("login");
        authModal?.showModal();
    });

    switchRegisterBtn?.addEventListener("click", () => switchAuthTab("register"));
    switchLoginBtn?.addEventListener("click", () => switchAuthTab("login"));
    switchForgotBtn?.addEventListener("click", () => switchAuthTab("forgot"));
    authCloseBtn?.addEventListener("click", () => authModal?.close());

    loginForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        authErrorEl.textContent = "";
        const identifier = document.getElementById("login-identifier").value.trim();
        const password = document.getElementById("login-password").value;

        try {
            const res = await fetch("/auth/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ identifier, password }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                authErrorEl.textContent = data.detail || "Đăng nhập thất bại.";
                return;
            }
            setSession(data.access_token, data.user);
            authModal?.close();
            loginForm.reset();
            await loadHistory();
            if (isAdminUser()) await loadStats();
        } catch (err) {
            authErrorEl.textContent = err.message || "Lỗi kết nối tới server.";
        }
    });

    registerForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        authErrorEl.textContent = "";
        const username = document.getElementById("reg-username").value.trim();
        const email = document.getElementById("reg-email").value.trim();
        const password = document.getElementById("reg-password").value;
        const passwordConfirm = document.getElementById("reg-password-confirm").value;

        if (password !== passwordConfirm) {
            authErrorEl.textContent = "Mật khẩu nhập lại không khớp.";
            return;
        }

        try {
            const res = await fetch("/auth/register", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username, email, password }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                authErrorEl.textContent = data.detail || "Đăng ký thất bại.";
                return;
            }
            setSession(data.access_token, data.user);
            authModal?.close();
            registerForm.reset();
            await loadHistory();
        } catch (err) {
            authErrorEl.textContent = err.message || "Lỗi kết nối tới server.";
        }
    });

    forgotRequestForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        authErrorEl.textContent = "";
        resetTokenHint.textContent = "";
        const email = document.getElementById("forgot-email").value.trim();

        try {
            const res = await fetch("/auth/forgot-password", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                authErrorEl.textContent = data.detail || "Không gửi được yêu cầu.";
                return;
            }
            if (data.reset_token) {
                document.getElementById("reset-token").value = data.reset_token;
                resetTokenHint.textContent = `Mã xác nhận (15 phút): ${data.reset_token}`;
            } else {
                resetTokenHint.textContent = data.message || "Đã xử lý yêu cầu.";
            }
        } catch (err) {
            authErrorEl.textContent = err.message || "Lỗi kết nối tới server.";
        }
    });

    resetConfirmForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        authErrorEl.textContent = "";
        const token = document.getElementById("reset-token").value.trim();
        const newPassword = document.getElementById("reset-new-password").value;

        try {
            const res = await fetch("/auth/reset-password", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ token, new_password: newPassword }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                authErrorEl.textContent = data.detail || "Đặt lại mật khẩu thất bại.";
                return;
            }
            forgotRequestForm.reset();
            resetConfirmForm.reset();
            resetTokenHint.textContent = "";
            switchAuthTab("login");
            authErrorEl.style.color = "#4ade80";
            authErrorEl.textContent = data.message || "Đổi mật khẩu thành công.";
            setTimeout(() => {
                authErrorEl.style.color = "";
            }, 4000);
        } catch (err) {
            authErrorEl.textContent = err.message || "Lỗi kết nối tới server.";
        }
    });

    logoutBtn?.addEventListener("click", async () => {
        clearSession();
        await loadHistory();
    });

    clearMyHistoryBtn?.addEventListener("click", async () => {
        if (!getToken()) return;
        if (!confirm("Xóa toàn bộ lịch sử nhận diện của tài khoản này?")) return;
        clearError();
        try {
            const res = await fetch("/history", {
                method: "DELETE",
                headers: authHeaders(),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                throw new Error(data.detail || "Không xóa được lịch sử.");
            }
            await loadHistory();
            if (isAdminUser()) {
                await loadStats();
            }
        } catch (err) {
            showError(err.message || "Không xóa được lịch sử.");
        }
    });

    deleteMyAccountBtn?.addEventListener("click", async () => {
        if (!getToken()) return;
        if (!confirm("Xóa vĩnh viễn tài khoản và toàn bộ lịch sử nhận diện liên quan?")) return;
        clearError();
        try {
            const res = await fetch("/users/me", {
                method: "DELETE",
                headers: authHeaders(),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                throw new Error(data.detail || "Không xóa được tài khoản.");
            }
            clearSession();
            await loadHistory();
        } catch (err) {
            showError(err.message || "Không xóa được tài khoản.");
        }
    });

    loadUsersBtn?.addEventListener("click", loadAdminUsersTable);
    loadFeedbacksBtn?.addEventListener("click", loadAdminFeedbacksTable);
    loadAdminDetectionsBtn?.addEventListener("click", loadAdminDetectionsTable);

    adminDeleteUserBtn?.addEventListener("click", async () => {
        const targetId = Number(adminDeleteUserIdInput?.value);
        if (!targetId) return;
        if (!confirm(`Xóa người dùng ID #${targetId} và toàn bộ lịch sử của họ?`)) return;
        clearError();
        try {
            const res = await fetch(`/admin/users/${targetId}`, {
                method: "DELETE",
                headers: authHeaders(),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                throw new Error(data.detail || "Không xóa được người dùng.");
            }
            adminDeleteUserIdInput.value = "";
            await loadAdminUsersTable();
            await loadStats();
            await loadHistory();
        } catch (err) {
            showError(err.message || "Không xóa được người dùng.");
        }
    });

    renderAuthUI();
}

initAuthAndAdmin();

(async () => {
    await checkServerHealth();
    await syncCurrentSession();
    await loadHistory();
    if (isAdminUser()) {
        await loadStats();
    }
})();