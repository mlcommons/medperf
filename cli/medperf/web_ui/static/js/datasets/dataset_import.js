/*
 * Dataset import page.
 */

var REDIRECT_BASE = "/datasets/ui/display/";

/** The dataset chosen in the picker (with its state), or null. */
function getSelectedDataset() {
    var picker = document.getElementById("dataset-id").closest(".searchable-select");
    return picker.selectedItem || null;
}

/**
 * Development datasets keep their raw data in the backup: show the raw data
 * path input only for them.
 */
function updateRawDataGroup() {
    var dataset = getSelectedDataset();
    var isDevelopment = !!dataset && dataset.state === "DEVELOPMENT";
    var rawGroup = document.getElementById("raw-data-group");
    var rawPath = document.getElementById("raw-path");
    rawGroup.classList.toggle("hidden", !isDevelopment);
    rawPath.disabled = !isDevelopment || window.taskRunning;
}

/** Enable the Import button only when the form is valid, and show the user what is missing (see form_validation.js). */
function checkImportFormValidity() {
    var datasetIdEl = document.getElementById("dataset-id");
    var inputPathEl = document.getElementById("input-path");
    var rawPathEl = document.getElementById("raw-path");
    var dataset = getSelectedDataset();

    var problems = [];
    if (!datasetIdEl.value) problems.push({ field: datasetIdEl, message: "Choose the dataset to import" });
    requireValue(problems, inputPathEl, "Enter the path of the dataset backup file");
    if (dataset && dataset.state === "DEVELOPMENT") {
        requireValue(problems, rawPathEl, "Enter the new path for the raw data");
    }

    var btn = document.getElementById("import-dataset-btn");
    if (btn) btn.disabled = !showFormProblems(btn, problems);
}

/** Bind the import form, its dataset picker and its path pickers. */
function init() {
    var form = document.getElementById("dataset-import-form");
    form.addEventListener("submit", submitActionForm);
    form.querySelectorAll("input").forEach(function (el) {
        el.addEventListener("change", checkImportFormValidity);
        el.addEventListener("keyup", checkImportFormValidity);
    });
    document.getElementById("dataset-id").addEventListener("change", function () {
        updateRawDataGroup();
        checkImportFormValidity();
    });

    var browseInput = document.getElementById("browse-input-btn");
    var browseRaw = document.getElementById("browse-raw-btn");
    if (browseInput) browseInput.addEventListener("click", function () { browseWithFiles = true; browseFolderHandler("input-path"); });
    if (browseRaw) browseRaw.addEventListener("click", function () { browseWithFiles = false; browseFolderHandler("raw-path"); });

    updateRawDataGroup();
    checkImportFormValidity();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
