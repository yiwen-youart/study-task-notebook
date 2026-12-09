document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const course = document.querySelector('.entry select[name="course_id"]');
const linkedTask = document.querySelector('.entry select[name="task_id"]');
if (course && linkedTask) {
  function filterTasks() {
    for (const option of linkedTask.options) {
      const hidden =
        Boolean(option.value) && option.dataset.course !== course.value;
      option.hidden = option.disabled = hidden;
      if (hidden && option.selected) linkedTask.value = "";
    }
  }
  course.addEventListener("change", filterTasks);
  filterTasks();
}

const kind = document.querySelector('.entry select[name="kind"]');
if (kind) {
  function showFields() {
    const web = kind.value === "web";
    const url = document.querySelector('input[name="url"]');
    url.disabled = !web;
    url.required = web;
    document.querySelector("#url-label").hidden = !web;
    document.querySelector('textarea[name="note"]').required = !web;
    document.querySelector("#note-label").textContent = web
      ? "附加笔记"
      : "笔记 *";
  }
  kind.addEventListener("change", showFields);
  showFields();
}
