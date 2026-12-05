/*
 * Evaluation experiment details page: running an evaluation and viewing results.
 */

/** Enable the Run button only when the form is valid, and show the user what is missing (see form_validation.js). */
function checkRunFormValidity() {
    var problems = [];
    requireValue(problems, document.getElementById("dataset-id"), "Select a public dataset");
    requireValue(problems, document.getElementById("model-id"), "Select a model");
    requireValue(problems, document.getElementById("evaluator-id"), "Select a metrics container");

    var btn = document.getElementById("run-evaluation-btn");
    if (btn) btn.disabled = !showFormProblems(btn, problems);
}

/** Bind the run form and the results buttons. */
function init() {
    var form = document.getElementById("run-evaluation-form");
    if (form) {
        form.addEventListener("submit", submitActionForm);
        form.querySelectorAll("input").forEach(function (el) {
            el.addEventListener("change", checkRunFormValidity);
        });
        checkRunFormValidity();
    }
    document.querySelectorAll("[id^='show-']").forEach(function (el) {
        el.addEventListener("click", function () { showResult(el); });
    });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
