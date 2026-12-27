// Snap & Switch upload flow: pick or drop a photo, shrink it in the browser,
// send it to the API and show what came back.

const MAX_SIDE = 2000;            // px on the long side; plenty to read small print
const JPEG_QUALITY = 0.9;
const MAX_UPLOAD_BYTES = 4 * 1024 * 1024; // the server refuses anything larger

const els = {
  dropzone: document.getElementById("dropzone"),
  empty: document.getElementById("empty"),
  preview: document.getElementById("preview"),
  busy: document.getElementById("busy"),
  status: document.getElementById("status"),
  error: document.getElementById("error"),
  reset: document.getElementById("reset"),
  input: document.getElementById("photo-input"),
};

let localPreviewUrl = null;

els.input.addEventListener("change", () => {
  const file = els.input.files && els.input.files[0];
  els.input.value = ""; // allow picking the same file again
  if (file) handleFile(file);
});

els.reset.addEventListener("click", resetView);

// Drag and drop onto the card.
["dragenter", "dragover"].forEach((type) =>
  els.dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    els.dropzone.classList.add("is-over");
  })
);
["dragleave", "drop"].forEach((type) =>
  els.dropzone.addEventListener(type, () => els.dropzone.classList.remove("is-over"))
);
els.dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  const file = event.dataTransfer.files && event.dataTransfer.files[0];
  if (file) handleFile(file);
});

async function handleFile(file) {
  clearMessages();
  if (!file.type.startsWith("image/")) {
    showError("That file isn't an image. Choose a photo of a business card.");
    return;
  }

  let upload;
  try {
    upload = await shrink(file);
  } catch {
    // Some formats (for example HEIC outside Safari) can't be decoded here.
    if (file.size > MAX_UPLOAD_BYTES) {
      showError("This browser can't open this photo format. Save it as a JPG and try again.");
      return;
    }
    upload = file;
  }

  showLocalPreview(upload);
  setBusy(true);

  try {
    const body = new FormData();
    body.append("photo", upload, "card.jpg");
    const response = await fetch("/api/photo", { method: "POST", body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || "The upload didn't go through. Check your connection and try again.");
    }
    els.preview.src = data.preview;
    els.status.textContent = data.card_found
      ? "Card found and straightened. Reading the text on it is the next step being built."
      : "No card found in this photo. Lay the card flat on a plain table in a different colour, with all four corners in view, and try again.";
    els.reset.hidden = false;
  } catch (err) {
    showError(err.message);
    resetView({ keepError: true });
  } finally {
    setBusy(false);
  }
}

// Decode with EXIF orientation applied, scale down, re-encode as JPEG.
async function shrink(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
  if (!blob) throw new Error("encode failed");
  return blob;
}

function showLocalPreview(blob) {
  if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
  localPreviewUrl = URL.createObjectURL(blob);
  els.preview.src = localPreviewUrl;
  els.preview.hidden = false;
  els.empty.hidden = true;
}

function setBusy(isBusy) {
  els.busy.hidden = !isBusy;
  els.dropzone.setAttribute("aria-busy", String(isBusy));
}

function resetView({ keepError = false } = {}) {
  if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
  localPreviewUrl = null;
  els.preview.hidden = true;
  els.preview.removeAttribute("src");
  els.empty.hidden = false;
  els.reset.hidden = true;
  els.status.textContent = "";
  if (!keepError) clearMessages();
}

function showError(message) {
  els.error.textContent = message;
  els.error.hidden = false;
}

function clearMessages() {
  els.error.hidden = true;
  els.error.textContent = "";
}
