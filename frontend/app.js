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

let selectedFile = null;
let loadedImage = null;

async function checkServerHealth() {
    try {
        const res = await fetch("/health");
        if (!res.ok) throw new Error("Server lỗi");
        const data = await res.json();
        serverStatus.textContent = `Sẵn sàng (${data.classes.length} nhóm rác)`;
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

    detections.forEach((item) => {
        const [x1, y1, x2, y2] = item.bbox;
        const color = CLASS_COLORS[item.label] || "#1f7a4c";
        const text = `${item.label} ${Math.round(item.confidence * 100)}%`;

        // Vẽ khung
        ctx.strokeStyle = color;
        ctx.lineWidth = lineWidth;
        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

        // Tính kích thước nền nhãn và kẹp không tràn viền ảnh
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

    metaInfo.textContent = `Kích thước ảnh: ${data.width} × ${data.height} px • Thời gian xử lý: ${data.inference_ms} ms • Phát hiện: ${data.detections.length} vật thể`;
    metaInfo.classList.remove("hidden");

    // 1. Thống kê số lượng
    countsList.innerHTML = "";
    const entries = Object.entries(data.counts);
    if (entries.length === 0) {
        countsList.innerHTML = `<div class="count-item">Không phát hiện vật thể nào vượt ngưỡng tin cậy.</div>`;
    } else {
        entries.forEach(([label, count]) => {
            const color = CLASS_COLORS[label] || "#1f7a4c";
            const guide = data.guides?.[label];
            const viName = guide ? guide.ten_tieng_viet : label;

            const div = document.createElement("div");
            div.className = "count-item";
            div.style.borderTop = `4px solid ${color}`;
            div.innerHTML = `
        <div class="count-label" style="color:${color}">${label}</div>
        <div style="font-size:0.84rem;color:#4a5850">${viName}</div>
        <div class="count-num">${count}</div>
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
            const g = data.guides?.[label];
            if (!g) return;
            const color = CLASS_COLORS[label] || "#1f7a4c";
            const card = document.createElement("div");
            card.className = "guide-card";
            card.style.borderLeftColor = color;
            card.innerHTML = `
        <div class="guide-title">${g.ten_tieng_viet} (${label})</div>
        <div class="guide-bin">${g.nhom_thung}</div>
        <p><strong>Cách xử lý:</strong> ${g.huong_dan}</p>
        ${g.tai_che ? `<p><strong>Tái chế:</strong> ${g.tai_che}</p>` : ""}
      `;
            guidesList.appendChild(card);
        });
    }

    // 3. Bảng chi tiết từng khung
    detectionsBody.innerHTML = "";
    data.detections.forEach((d, idx) => {
        const tr = document.createElement("tr");
        tr.innerHTML = `
      <td>${idx + 1}</td>
      <td><strong>${d.label}</strong></td>
      <td>${(d.confidence * 100).toFixed(1)}%</td>
      <td>[${d.bbox.map((v) => Math.round(v)).join(", ")}]</td>
    `;
        detectionsBody.appendChild(tr);
    });
}

function handleFileSelect(file) {
    if (!file) return;
    clearError();

    selectedFile = file;
    const reader = new FileReader();
    reader.onload = (e) => {
        const img = new Image();
        img.onload = () => {
            loadedImage = img;
            drawImageOnly(img);
            predictBtn.disabled = false;
            clearBtn.disabled = false;
            metaInfo.classList.add("hidden");
            resultPanel.classList.add("hidden");
            emptyResult.classList.remove("hidden");
        };
        img.src = e.target.result;
    };
    reader.readAsDataURL(file);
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

predictBtn.addEventListener("click", async () => {
    if (!selectedFile || !loadedImage) return;
    clearError();
    predictBtn.disabled = true;
    predictBtn.textContent = "Đang nhận diện...";

    try {
        const formData = new FormData();
        formData.append("file", selectedFile);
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
    } catch (err) {
        showError(err.message || "Không thể kết nối tới server.");
    } finally {
        predictBtn.disabled = false;
        predictBtn.textContent = "Nhận diện rác";
    }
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
    predictBtn.disabled = true;
    clearBtn.disabled = true;
    clearError();
});

checkServerHealth();