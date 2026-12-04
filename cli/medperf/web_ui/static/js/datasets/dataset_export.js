/*
 * Dataset export page.
 */

var REDIRECT_BASE = "/datasets/ui/display/";

/** Enable the Export button only when the form is valid, and show the user what is missing (see form_validation.js). */
function checkExportFormValidity() {
    var problems = [];
    requireValue(problems, document.getElementById("output-path"), "Enter the output folder path");
    var btn = document.getElementById("export-dataset-btn");
    if (btn) btn.disabled = !showFormProblems(btn, problems);
}

/** Bind the export form and its folder picker. */
function init() {
    var form = document.getElementById("dataset-export-form");
    form.addEventListener("submit", submitActionForm);
    form.querySelectorAll("input").forEach(function (el) {
        el.addEventListener("change", checkExportFormValidity);
        el.addEventListener("keyup", checkExportFormValidity);
    });
    var browseOutput = document.getElementById("browse-output-btn");
    if (browseOutput) browseOutput.addEventListener("click", function () { browseWithFiles = false; browseFolderHandler("output-path"); });
    checkExportFormValidity();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
