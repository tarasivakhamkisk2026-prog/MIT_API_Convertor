const byId = (id) => document.getElementById(id);
const fields = ["title", "author", "language", "isbn"];
const statuses = {
  queued: "У черзі",
  running: "Триває",
  completed: "Готово",
  failed: "Помилка",
};

let documents = [];
let currentJobs = [];
let refreshing;
let apiPrefix = "";
const selected = () => documents.find((file) => file.id === byId("files").value);
const fileUrl = (file) => "/files/" + file.id;
const jobUrl = (job) => "/conversions/" + job.id;

async function request(path, { data, method = "GET" } = {}) {
  const headers = {};
  let body = data;
  if (data && !(data instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  const url = path.startsWith("/") ? apiPrefix + path : path;
  const response = await fetch(url, { method, headers, body, cache: "no-store" });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    const message = Array.isArray(detail) ? detail.map((item) => item.msg).join(", ") : detail;
    throw new Error(message || "HTTP " + response.status);
  }
  return response;
}

async function json(path, options) {
  return (await request(path, options)).json();
}

function notice(message, error = false) {
  byId("notice").textContent = message;
  byId("notice").dataset.error = String(error);
}

function handle(action) {
  return async (event) => {
    event.preventDefault();
    const source = event.currentTarget;
    const control = event.submitter ?? (source.matches("button") ? source : null);
    if (control?.getAttribute("aria-busy") === "true") return;
    control?.setAttribute("aria-busy", "true");
    try {
      await action(source);
    } catch (error) {
      notice(error.message, true);
    } finally {
      control?.removeAttribute("aria-busy");
    }
  };
}

function button(label, action, appearance = "secondary") {
  const element = document.createElement("button");
  element.type = "button";
  element.className = appearance;
  element.textContent = label;
  element.onclick = handle(action);
  return element;
}

function emptyRow(text) {
  const row = document.createElement("li");
  row.className = "empty-state";
  row.textContent = text;
  return row;
}

async function download(path, filename) {
  const response = await request(path);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function showFile() {
  const file = selected();
  byId("file-actions").hidden = !file;
  byId("metadata-panel").hidden = !file;
  byId("metadata-empty").hidden = Boolean(file);
  byId("books").replaceChildren();
  if (!file) return;
  const formats = file.format === "md" ? ["epub", "docx"] : ["epub", "md"];
  byId("formats").replaceChildren(...formats.map((format) => new Option(format.toUpperCase(), format)));
  for (const field of fields) byId("metadata").elements[field].value = file.metadata[field] ?? "";
}

async function refreshFiles(preferred = byId("files").value) {
  documents = await json("/files");
  const options = documents.map((file) => new Option(file.filename, file.id));
  byId("files").replaceChildren(...(options.length ? options : [new Option("Файлів поки немає", "")]));
  if (documents.some((file) => file.id === preferred)) byId("files").value = preferred;
  showFile();
}

async function refreshJobs() {
  if (refreshing) await refreshing;
  refreshing = (async () => {
    const nextJobs = await json("/conversions");
    if (byId("jobs").children.length && JSON.stringify(nextJobs) === JSON.stringify(currentJobs)) return;
    const previousStates = new Map(currentJobs.map((job) => [job.id, job.status]));
    currentJobs = nextJobs;
    const rows = currentJobs.map((job) => {
      const row = document.createElement("li");
      row.className = "job-row";
      row.classList.toggle("is-new", previousStates.get(job.id) !== job.status);
      const file = documents.find((item) => item.id === job.file_id);
      const name = file?.filename ?? job.file_id;

      const info = document.createElement("div");
      info.className = "job-info";
      const title = document.createElement("div");
      title.className = "job-name";
      title.textContent = name;
      const detail = document.createElement("div");
      detail.className = "job-detail";
      const source = file ? file.format.toUpperCase() + " → " : "";
      detail.textContent = source + job.target_format.toUpperCase() + (job.result_format === "zip" ? " · ZIP" : "");
      info.append(title, detail);
      if (job.error) {
        const error = document.createElement("div");
        error.className = "job-detail job-error";
        error.textContent = job.error;
        info.append(error);
      }

      const actions = document.createElement("div");
      actions.className = "job-actions";
      const state = document.createElement("span");
      state.className = "job-state";
      state.dataset.state = job.status;
      state.textContent = statuses[job.status];
      actions.append(state);
      if (job.status === "completed" && job.result_format) {
        const stem = name.replace(/\.[^.]+$/, "");
        actions.append(button("Завантажити " + job.result_format.toUpperCase(),
          () => download(jobUrl(job) + "/result", stem + "." + job.result_format)));
      }
      if (job.status === "failed") {
        actions.append(button("Повторити", async () => {
          await request(jobUrl(job) + "/retry", { method: "POST" });
          await refreshJobs();
        }));
      }
      if (["completed", "failed"].includes(job.status)) {
        actions.append(button("Видалити", async () => {
          if (!window.confirm("Видалити цю конвертацію?")) return;
          await request(jobUrl(job), { method: "DELETE" });
          await refreshJobs();
        }, "quiet danger"));
      }
      row.append(info, actions);
      return row;
    });
    byId("jobs").replaceChildren(...(rows.length ? rows : [emptyRow("Конвертацій поки немає")]));
  })();
  try {
    await refreshing;
  } finally {
    refreshing = undefined;
  }
}

async function openWorkspace() {
  const access = new URLSearchParams(location.hash.slice(1)).get("access");
  if (access !== null) history.replaceState(null, "", location.pathname + location.search);
  byId("workspace").hidden = true;
  try {
    if (access !== null) await request("./session", { method: "POST", data: { access } });
    const workspace = await json("./workspace", { method: "POST" });
    apiPrefix = workspace.api_prefix;
    byId("guest-note").hidden = !apiPrefix;
    await refreshFiles();
    await refreshJobs();
    byId("workspace").hidden = false;
    notice("");
  } catch (error) {
    notice(error.message, true);
  }
}

openWorkspace();
window.addEventListener("hashchange", openWorkspace);

const uploadForm = byId("upload");
const fileInput = uploadForm.elements.file;
const dropzone = byId("dropzone");

function showUpload() {
  const file = fileInput.files[0];
  byId("file-choice").textContent = file?.name ?? "Вибрати або перетягнути файл";
  uploadForm.querySelector("button").disabled = !file;
}

fileInput.addEventListener("change", showUpload);
dropzone.addEventListener("dragover", (event) => {
  if (!event.dataTransfer.types.includes("Files")) return;
  event.preventDefault();
  dropzone.classList.add("is-dragging");
});
dropzone.addEventListener("dragleave", (event) => {
  if (!dropzone.contains(event.relatedTarget)) dropzone.classList.remove("is-dragging");
});
dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropzone.classList.remove("is-dragging");
  const file = event.dataTransfer.files[0];
  if (!file) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  showUpload();
});
showUpload();

uploadForm.onsubmit = handle(async (form) => {
  const uploaded = await json("/files", { method: "POST", data: new FormData(form) });
  form.reset();
  showUpload();
  await refreshFiles(uploaded.id);
  notice("Файл додано");
});

byId("files").onchange = showFile;
byId("original").onclick = handle(() => download(fileUrl(selected()) + "/original", selected().filename));
byId("delete-file").onclick = handle(async () => {
  if (!window.confirm("Видалити оригінал?")) return;
  await request(fileUrl(selected()), { method: "DELETE" });
  await refreshFiles();
  notice("Файл видалено");
});

byId("convert").onsubmit = handle(async (form) => {
  await request("/conversions", {
    method: "POST", data: { file_id: selected().id, target_format: form.elements.format.value },
  });
  await refreshJobs();
  notice("Завдання в черзі");
});

byId("metadata").onsubmit = handle(async (form) => {
  const data = Object.fromEntries(fields.map((field) => [field, form.elements[field].value.trim() || null]));
  const id = selected().id;
  await request("/files/" + id + "/metadata", { method: "PATCH", data });
  await refreshFiles(id);
  notice("Метадані збережено");
});

byId("search").onsubmit = handle(async (form) => {
  const file = selected();
  const books = await json("/catalog/books?" + new URLSearchParams({ q: form.elements.q.value }));
  if (selected()?.id !== file.id) return;
  const list = books.map((book) => {
    const item = document.createElement("li");
    item.textContent = [book.metadata.title, book.metadata.author].filter(Boolean).join(" — ");
    item.append(button("Імпортувати", async () => {
      await request(fileUrl(file) + "/metadata/import", {
        method: "POST", data: { work_id: book.work_id, isbn: book.metadata.isbn },
      });
      await refreshFiles(file.id);
      notice("Метадані імпортовано");
    }));
    return item;
  });
  byId("books").replaceChildren(...(list.length ? list : [emptyRow("Збігів немає")]));
});

setInterval(() => {
  if (!refreshing && !byId("workspace").hidden && currentJobs.some((job) => ["queued", "running"].includes(job.status))) {
    refreshJobs().catch((error) => notice(error.message, true));
  }
}, 1500);
