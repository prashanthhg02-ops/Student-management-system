const rowsElement = document.querySelector("#student-rows");
const emptyState = document.querySelector("#empty-state");
const searchInput = document.querySelector("#search-input");
const statusFilter = document.querySelector("#status-filter");
const modalBackdrop = document.querySelector("#modal-backdrop");
const studentForm = document.querySelector("#student-form");
const formError = document.querySelector("#form-error");
const toastElement = document.querySelector("#toast");

let students = [];
let editingId = null;
let toastTimer;
let searchTimer;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function initials(name) {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0] || "").join("").toUpperCase();
}

function statusClass(status) {
  return status.toLowerCase().replace(/\s+/g, "-");
}

async function request(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Something went wrong.");
  return payload;
}

function renderStudents() {
  const status = statusFilter.value;
  const filtered = students.filter((student) => status === "All" || student.status === status);
  rowsElement.innerHTML = filtered.map((student) => `
    <tr>
      <td><div class="student-cell">
        <span class="student-avatar">${escapeHtml(initials(student.full_name))}</span>
        <span class="student-details"><strong>${escapeHtml(student.full_name)}</strong><span>${escapeHtml(student.email)}</span></span>
      </div></td>
      <td class="program-name">${escapeHtml(student.program)}</td>
      <td><span class="year-chip">Year ${escapeHtml(student.year)}</span></td>
      <td><span class="status-badge status-${escapeHtml(statusClass(student.status))}">${escapeHtml(student.status)}</span></td>
      <td><div class="row-actions">
        <button class="icon-button edit-student" type="button" data-id="${student.id}" aria-label="Edit ${escapeHtml(student.full_name)}" title="Edit student">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></svg>
        </button>
        <button class="icon-button delete-student" type="button" data-id="${student.id}" aria-label="Delete ${escapeHtml(student.full_name)}" title="Delete student">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6m5 4v6m4-6v6"/></svg>
        </button>
      </div></td>
    </tr>`).join("");

  emptyState.hidden = filtered.length !== 0;
  document.querySelector("#empty-title").textContent = students.length ? "No matching students" : "No students yet";
  document.querySelector("#empty-copy").textContent = students.length
    ? "Try a different search or status filter."
    : "Add your first student to get the directory started.";
  document.querySelector("#empty-add").hidden = students.length !== 0;
  document.querySelector("#results-label").textContent =
    `Showing ${filtered.length} of ${students.length} student${students.length === 1 ? "" : "s"}`;
  document.querySelector("#title-count").textContent = students.length;
  document.querySelector("#sidebar-count").textContent = students.length;
  document.querySelector("#export-csv").disabled = filtered.length === 0;
}

async function refreshStudents() {
  const query = searchInput.value.trim();
  const result = await request(`/api/students?q=${encodeURIComponent(query)}`);
  students = result.students;
  renderStudents();
}

async function refreshStats() {
  const stats = await request("/api/stats");
  document.querySelector("#stat-total").textContent = stats.total;
  document.querySelector("#stat-active").textContent = stats.active;
  document.querySelector("#stat-leave").textContent = stats.on_leave;
  document.querySelector("#stat-programs").textContent = stats.programs;
}

function showToast(message, isError = false) {
  clearTimeout(toastTimer);
  toastElement.textContent = message;
  toastElement.classList.toggle("error", isError);
  toastElement.classList.add("show");
  toastTimer = setTimeout(() => toastElement.classList.remove("show"), 2800);
}

function openModal(student = null) {
  editingId = student?.id ?? null;
  studentForm.reset();
  formError.hidden = true;
  formError.textContent = "";
  document.querySelector("#modal-title").textContent = student ? "Edit student" : "Add a student";
  document.querySelector("#save-student").textContent = student ? "Save changes" : "Save student";
  if (student) {
    for (const [key, value] of Object.entries(student)) {
      const field = studentForm.elements.namedItem(key);
      if (field) field.value = value;
    }
  }
  modalBackdrop.hidden = false;
  studentForm.elements.namedItem("full_name").focus();
}

function closeModal() {
  modalBackdrop.hidden = true;
  editingId = null;
}

async function saveStudent(event) {
  event.preventDefault();
  const isEditing = editingId !== null;
  const formData = new FormData(studentForm);
  const student = Object.fromEntries(formData.entries());
  student.year = Number(student.year);
  const url = editingId ? `/api/students/${editingId}` : "/api/students";
  const method = editingId ? "PUT" : "POST";
  const button = document.querySelector("#save-student");
  button.disabled = true;
  button.textContent = "Saving...";
  formError.hidden = true;
  try {
    try {
      await request(url, { method, body: JSON.stringify(student) });
    } catch (error) {
      formError.textContent = error.message;
      formError.hidden = false;
      return;
    }
    closeModal();
    try {
      await Promise.all([refreshStudents(), refreshStats()]);
    } catch (error) {
      showToast(`Student saved, but the directory could not refresh: ${error.message}`, true);
      return;
    }
    showToast(isEditing ? "Student updated successfully." : "Student added successfully.");
  } finally {
    button.disabled = false;
    button.textContent = isEditing ? "Save changes" : "Save student";
  }
}

function downloadCsv() {
  const exportStudents = students.filter((student) =>
    statusFilter.value === "All" || student.status === statusFilter.value);
  const columns = ["full_name", "email", "phone", "program", "year", "status"];
  const quote = (value) => `"${String(value).replace(/"/g, '""')}"`;
  const csv = [
    ["Full name", "Email", "Phone", "Program", "Year", "Status"].map(quote).join(","),
    ...exportStudents.map((student) => columns.map((column) => quote(student[column])).join(",")),
  ].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  link.download = "students.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

document.querySelector("#add-student").addEventListener("click", () => openModal());
document.querySelector("#empty-add").addEventListener("click", () => openModal());
document.querySelector("#close-modal").addEventListener("click", closeModal);
document.querySelector("#cancel-modal").addEventListener("click", closeModal);
studentForm.addEventListener("submit", saveStudent);
statusFilter.addEventListener("change", renderStudents);
document.querySelector("#export-csv").addEventListener("click", downloadCsv);

searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    refreshStudents().catch((error) => showToast(error.message, true));
  }, 180);
});

rowsElement.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-id]");
  if (!button) return;
  const student = students.find((item) => item.id === Number(button.dataset.id));
  if (button.classList.contains("edit-student") && student) {
    openModal(student);
    return;
  }
  if (button.classList.contains("delete-student") && student &&
      window.confirm(`Delete ${student.full_name} from the student directory?`)) {
    try {
      await request(`/api/students/${student.id}`, { method: "DELETE" });
      await Promise.all([refreshStudents(), refreshStats()]);
      showToast("Student deleted.");
    } catch (error) {
      showToast(error.message, true);
    }
  }
});

modalBackdrop.addEventListener("click", (event) => {
  if (event.target === modalBackdrop) closeModal();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !modalBackdrop.hidden) closeModal();
  if (event.key === "/" && !modalBackdrop.hidden && event.target.tagName !== "INPUT") {
    event.preventDefault();
    searchInput.focus();
  }
});

document.querySelector("#today-label").textContent = new Intl.DateTimeFormat(undefined, {
  weekday: "short", month: "short", day: "numeric", year: "numeric",
}).format(new Date());

Promise.all([refreshStudents(), refreshStats()]).catch((error) => showToast(error.message, true));
