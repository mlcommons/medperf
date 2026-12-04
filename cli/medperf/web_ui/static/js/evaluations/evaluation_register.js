/*
 * Evaluation experiment registration page.
 */

var REDIRECT_BASE = "/evaluations/ui/display/";

/** Enable the Register button only when the form is valid, and show the user what is missing (see form_validation.js). */
function checkEvaluationFormValidity() {
    var nameEl = document.getElementById("name");
    var problems = [];
    requireValue(problems, nameEl, "Enter the evaluation name");

    var btn = document.getElementById("register-evaluation-btn");
    if (btn) btn.disabled = !showFormProblems(btn, problems);
}

/** Bind the registration form. */
function init() {
    var form = document.getElementById("evaluation-register-form");
    if (form) {
        form.addEventListener("submit", submitActionForm);
        form.querySelectorAll("input, textarea").forEach(function (el) {
            el.addEventListener("keyup", checkEvaluationFormValidity);
            el.addEventListener("change", checkEvaluationFormValidity);
        });
    }
    checkEvaluationFormValidity();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
