const historyRoot = document.querySelector("#account-history");
const historyMessage = document.querySelector("#history-message");
const selectAll = document.querySelector("#select-all-history");
const selectedCount = document.querySelector("#selected-history-count");
const deleteSelected = document.querySelector("#delete-selected-history");
const deleteAll = document.querySelector("#delete-all-history");

const labels = {
  session_created: "Created an analysis session", image_uploaded: "Uploaded an image",
  image_deleted: "Deleted an image", image_collection_deleted: "Cleared an image collection",
  session_deleted: "Deleted an analysis session", duplicate_check_completed: "Completed duplicate detection",
  official_image_verification_completed: "Completed official image verification",
  image_comparison_completed: "Compared images", ocr_extraction_completed: "Extracted text from an image",
  ocr_text_comparison_completed: "Compared text in images", official_document_verification_completed: "Verified a document against official records", stored_image_integrity_failure: "Image integrity check needs review",
};

document.querySelector("#account-sign-out").addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  location.assign("/auth");
});

function selectedCheckboxes() { return [...historyRoot.querySelectorAll("input[data-history-id]:checked")]; }
function updateSelectionUI() {
  const checkboxes = [...historyRoot.querySelectorAll("input[data-history-id]")];
  const selected = selectedCheckboxes();
  selectedCount.textContent = `${selected.length} selected`;
  deleteSelected.disabled = selected.length === 0;
  selectAll.checked = checkboxes.length > 0 && selected.length === checkboxes.length;
  selectAll.indeterminate = selected.length > 0 && selected.length < checkboxes.length;
}

async function deleteHistory({ deleteAll: removeAll = false } = {}) {
  const ids = selectedCheckboxes().map((checkbox) => checkbox.dataset.historyId);
  if (!removeAll && ids.length === 0) return;
  const question = removeAll
    ? "Delete all activity history? This only removes the history shown in your account."
    : `Delete ${ids.length} selected history entr${ids.length === 1 ? "y" : "ies"}?`;
  if (!window.confirm(question)) return;
  deleteSelected.disabled = true;
  deleteAll.disabled = true;
  historyMessage.textContent = "";
  try {
    const response = await fetch("/api/account/history/delete", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_ids: ids, delete_all: removeAll }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not delete history.");
    historyMessage.textContent = `${result.deleted} history entr${result.deleted === 1 ? "y" : "ies"} deleted.`;
    await loadHistory();
  } catch (error) { historyMessage.textContent = error.message; }
  finally { deleteAll.disabled = false; updateSelectionUI(); }
}

selectAll.addEventListener("change", () => {
  for (const checkbox of historyRoot.querySelectorAll("input[data-history-id]")) checkbox.checked = selectAll.checked;
  updateSelectionUI();
});
deleteSelected.addEventListener("click", () => deleteHistory());
deleteAll.addEventListener("click", () => deleteHistory({ deleteAll: true }));

async function loadHistory() {
  try {
    const response = await fetch("/api/account/history");
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not load account history.");
    historyRoot.replaceChildren();
    if (!result.events.length) {
      const empty = document.createElement("p"); empty.className = "empty";
      empty.textContent = "Your activity will appear here as you upload and review images.";
      historyRoot.append(empty); updateSelectionUI(); return;
    }
    const list = document.createElement("div"); list.className = "history-list";
    for (const event of result.events) {
      const item = document.createElement("article"); item.className = "history-item";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox"; checkbox.className = "history-select"; checkbox.dataset.historyId = event.id;
      checkbox.setAttribute("aria-label", `Select ${labels[event.event_type] || "history entry"}`);
      checkbox.addEventListener("change", updateSelectionUI);
      const title = document.createElement("strong"); title.textContent = labels[event.event_type] || event.event_type.replaceAll("_", " ");
      const session = document.createElement("span"); session.textContent = event.session_name || "Analysis workspace";
      const time = document.createElement("time"); time.dateTime = event.occurred_at; time.textContent = new Date(event.occurred_at).toLocaleString();
      item.append(checkbox, title, session, time); list.append(item);
    }
    historyRoot.append(list); updateSelectionUI();
  } catch (error) { historyRoot.textContent = error.message; }
}
loadHistory();
