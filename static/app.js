// Snap & Switch upload flow: pick or drop a photo, shrink it in the browser,
// send it to the API and show the straightened card with every line it read.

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
  layout: document.getElementById("layout"),
  sheet: document.getElementById("sheet"),
  marksLandscape: document.getElementById("marks-landscape"),
  marksPortrait: document.getElementById("marks-portrait"),
  outlines: document.getElementById("outlines"),
  reading: document.getElementById("reading"),
  lines: document.getElementById("lines"),
  input: document.getElementById("photo-input"),
};

// How sure the reader must be of a line before we stop asking for a second look.
const SURE = 0.94;

const ROLE_NAMES = {
  name: "Name",
  job_title: "Job title",
  company: "Company",
  tagline: "Tagline",
  phone: "Phone",
  mobile: "Mobile",
  fax: "Fax",
  email: "Email",
  website: "Website",
  address: "Address",
  social: "Social media",
  registration: "Registration",
  label: "Label",
  other: "Other text",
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
  resetView();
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
    els.status.textContent = describe(data);
    if (data.card) showCard(data.card);
    els.reset.hidden = false;
  } catch (err) {
    showError(err.message);
    resetView({ keepError: true });
  } finally {
    setBusy(false);
  }
}

function describe(data) {
  if (!data.card_found) {
    return "No card found in this photo. Lay the card flat on a plain table in a different colour, with all four corners in view, and try again.";
  }
  const count = data.card.front.lines.length;
  if (!count) return "Card found, but no text on it. Try a sharper photo in better light.";
  return `Card found, ${count} ${count === 1 ? "line" : "lines"} read. Changing the text and making the print file are the next steps being built.`;
}

function showCard(card) {
  setPortrait(card.orientation === "portrait");
  els.lines.replaceChildren();
  els.outlines.replaceChildren();
  for (const line of card.front.lines) {
    const outline = document.createElement("span");
    outline.className = "outline";
    outline.style.left = `${line.box.x * 100}%`;
    outline.style.top = `${line.box.y * 100}%`;
    outline.style.width = `${line.box.w * 100}%`;
    outline.style.height = `${line.box.h * 100}%`;

    const row = lineRow(line);
    // Pointing at a line in the list shows where it is on the card.
    row.addEventListener("pointerenter", () => outline.classList.add("is-active"));
    row.addEventListener("pointerleave", () => outline.classList.remove("is-active"));

    els.outlines.append(outline);
    els.lines.append(row);
  }
  els.reading.hidden = card.front.lines.length === 0;
  els.layout.classList.toggle("has-result", !els.reading.hidden);
}

function lineRow(line) {
  const { font, weight, italic, size_pt: size, colour } = line.style;
  const row = document.createElement("li");
  row.className = "line";
  row.append(span("line-role", ROLE_NAMES[line.role] || "Other text"));

  const body = span("line-body", "");
  body.append(span("line-text", line.text));
  const look = [font, weightName(weight), italic ? "italic" : ""].filter(Boolean).join(" ");
  const detail = span("line-detail", "");
  const swatch = span("swatch", "");
  swatch.style.background = colour;
  // Type is set in halves of a point; showing more decimals would suggest we know better.
  detail.append(swatch, `${look}, ${Math.round(size * 2) / 2} pt`);
  body.append(detail);
  if (line.confidence !== null && line.confidence < SURE) {
    body.append(span("line-check", "Hard to read. Check this line."));
  }
  row.append(body);
  return row;
}

function weightName(weight) {
  if (weight <= 300) return "light";
  if (weight >= 700) return "bold";
  if (weight >= 600) return "semibold";
  if (weight >= 500) return "medium";
  return "";
}

function span(className, text) {
  const el = document.createElement("span");
  el.className = className;
  el.textContent = text;
  return el;
}

function setPortrait(isPortrait) {
  els.sheet.classList.toggle("is-portrait", isPortrait);
  els.marksPortrait.toggleAttribute("hidden", !isPortrait);
  els.marksLandscape.toggleAttribute("hidden", isPortrait);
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
  els.reading.hidden = true;
  els.layout.classList.remove("has-result");
  els.lines.replaceChildren();
  els.outlines.replaceChildren();
  setPortrait(false);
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
