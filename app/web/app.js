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
  const response = await fetch(path, { method, headers, body, cache: "no-store" });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    const message = Array.isArray(detail) ? detail.map((item) => item.msg).join(", ") : detail;
    const error = new Error(message || "HTTP " + response.status);
    error.status = response.status;
    throw error;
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
    try {
      await action(event.currentTarget);
    } catch (error) {
      notice(error.message, true);
    }
  };
}

function button(label, action) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = "secondary";
  element.textContent = label;
  element.onclick = handle(action);
  return element;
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
    currentJobs = await json("/conversions");
    const rows = currentJobs.map((job) => {
      const row = document.createElement("li");
      const file = documents.find((item) => item.id === job.file_id);
      const name = file?.filename ?? job.file_id;
      row.textContent = name + " → " + job.target_format.toUpperCase() + " · " + statuses[job.status];
      if (job.error) row.append(" — " + job.error);
      if (job.status === "completed") {
        const stem = name.replace(/\.[^.]+$/, "");
        row.append(button("Скачати", () => download(jobUrl(job) + "/result", stem + "." + job.result_format)));
      }
      if (job.status === "failed") {
        row.append(button("Повторити", async () => {
          await request(jobUrl(job) + "/retry", { method: "POST" });
          await refreshJobs();
        }));
      }
      if (["completed", "failed"].includes(job.status)) {
        row.append(button("Видалити", async () => {
          if (!window.confirm("Видалити цю конвертацію?")) return;
          await request(jobUrl(job), { method: "DELETE" });
          await refreshJobs();
        }));
      }
      return row;
    });
    byId("jobs").replaceChildren(...(rows.length ? rows : ["Конвертацій поки немає"]));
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
    await refreshFiles();
    await refreshJobs();
    byId("workspace").hidden = false;
    notice("");
  } catch (error) {
    const text = error.status === 401 && access === null ? "Для входу потрібне посилання доступу." : error.message;
    notice(text, true);
  }
}

openWorkspace();
window.addEventListener("hashchange", openWorkspace);

byId("upload").onsubmit = handle(async (form) => {
  const uploaded = await json("/files", { method: "POST", data: new FormData(form) });
  form.reset();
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
  byId("books").replaceChildren(...(list.length ? list : ["Збігів немає"]));
});

setInterval(() => {
  if (!refreshing && !byId("workspace").hidden && currentJobs.some((job) => ["queued", "running"].includes(job.status))) {
    refreshJobs().catch((error) => notice(error.message, true));
  }
}, 1500);
