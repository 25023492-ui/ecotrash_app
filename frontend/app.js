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

let selectedFile = null;
let loadedImage = null;
let currentDetectionId = null;
let classNames = [];
let cameraStream = null;
let isBusy = false;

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

function drawDetections(img, detections) {
    drawImageOnly(img);

    const lineWidth = Math.max(3, Math.round(Math.min(img.naturalWidth, img.naturalHeight) * 0.004));
    const fontSize = Math.max(16, Math.round(Math.min(img.naturalWidth, img.naturalHeight) * 0.024));
    ctx.font = `bold ${fontSize}px "Segoe UI", sans-serif`;
    ctx.textBaseline = "top";

    (detections || []).forEach((item) => {
        if (!Array.isArray(item.bbox) || item.bbox.length < 4) return;
        const [x1, y1, x2, y2] = item.bbox;
        const color = CLASS_COLORS[item.label] || "#1f7a4c";
        const text = `${item.label} ${Math.round((item.confidence || 0) * 100)}%`;

        ctx.strokeStyle = color;
        ctx.lineWidth = lineWidth;
        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

        const padX = Math.round(fontSize * 0.35);
        const padY = Math.round(fontSize * 0.2);
        const textW = ctx.measureText(text).width;
        const boxW = textW + padX * 2;
        const boxH = fontSize + padY * 2;

        let labelX = Math.max(0, x1);
        if (labelX + boxW > canvas.width) {
            labelX = Math.max(0, canvas.width - boxW);
        }

        let labelY = y1 - boxH;
        if (labelY < 0) {
            labelY = Math.max(0, y1);
        }

        ctx.fillStyle = color;
        ctx.fillRect(labelX, labelY, boxW, boxH);

        ctx.fillStyle = "#ffffff";
        ctx.fillText(text, labelX + padX, labelY + padY);
    });
}

function renderResults(data) {
    emptyResult.classList.add("hidden");
    resultPanel.classList.remove("hidden");

    const detections = Array.isArray(data.detections) ? data.detections : [];
    const counts = data.counts || {};
    const guides = data.guides || {};

    metaInfo.textContent = `Kích thước ảnh: ${data.width} × ${data.height} px • Thời gian xử lý: ${data.inference_ms} ms • Phát hiện: ${detections.length} vật thể`;
    metaInfo.classList.remove("hidden");

    // 1. Thống kê số lượng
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

    // 2. Hướng dẫn xử lý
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

    // 3. Bảng chi tiết từng khung
    detectionsBody.innerHTML = "";
    detections.forEach((d, idx) => {
        const bboxText = Array.isArray(d.bbox)
            ? `[${d.bbox.map((v) => Math.round(v)).join(", ")}]`
            : "";
        const tr = document.createElement("tr");
        tr.innerHTML = `
      <td>${idx + 1}</td>
      <td><strong>${escapeHtml(d.label)}</strong></td>
      <td>${(Number(d.confidence || 0) * 100).toFixed(1)}%</td>
      <td>${escapeHtml(bboxText)}</td>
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
        await Promise.all([loadStats(), loadHistory()]);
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
        feedbackBox.innerHTML = `<p class="fb-note">Kết quả này chưa được lưu nên không gửi phản hồi được.</p>`;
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
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                detection_id: currentDetectionId,
                is_correct: isCorrect,
                correct_label: label,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Không gửi được phản hồi.");
        feedbackBox.innerHTML = `<p class="fb-note">Cảm ơn bạn đã phản hồi!</p>`;
        await Promise.all([loadStats(), loadHistory()]);
    } catch (err) {
        showError(err.message || "Không gửi được phản hồi.");
    }
}

async function loadStats() {
    try {
        const res = await fetch("/stats");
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
          <p class="meta-info">Số ảnh đã nhận diện: <strong>${escapeHtml(s.images)}</strong> • Tổng số khung: <strong>${escapeHtml(s.detections)}</strong> • Người dùng đánh giá đúng: <strong>${escapeHtml(rate)}</strong></p>
          ${bars || '<p class="fb-note">Chưa có dữ liệu. Hãy nhận diện một vài ảnh.</p>'}`;
    } catch {
        statsBox.className = "empty-state";
        statsBox.textContent = "Chưa tải được thống kê.";
    }
}

function formatCountsSummary(item) {
    if (item.counts && typeof item.counts === "object") {
        const parts = Object.entries(item.counts).map(([k, v]) => `${k}: ${v}`);
        if (parts.length) return parts.join(", ");
    }
    if (item.counts_json) {
        try {
            const parsed = JSON.parse(item.counts_json);
            const parts = Object.entries(parsed).map(([k, v]) => `${k}: ${v}`);
            if (parts.length) return parts.join(", ");
        } catch {
            return String(item.counts_json);
        }
    }
    return "0 vật thể";
}

function formatTimeLocal(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr);
    return d.toLocaleString("vi-VN");
}

async function loadHistory() {
    try {
        const res = await fetch("/history?limit=15");
        if (!res.ok) throw new Error("history");
        const items = await res.json();
        if (!Array.isArray(items) || items.length === 0) {
            historyBox.className = "empty-state";
            historyBox.textContent = "Chưa có lịch sử nhận diện nào.";
            return;
        }

        const rows = items
            .map((row) => {
                const id = row.id ?? row.detection_id ?? "";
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
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>`;
    } catch {
        historyBox.className = "empty-state";
        historyBox.textContent = "Chưa tải được lịch sử nhận diện.";
    }
}

checkServerHealth();
loadStats();
loadHistory();