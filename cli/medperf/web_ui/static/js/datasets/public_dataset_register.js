/*
 * Public dataset registration page.
 */

var REDIRECT_BASE = "/datasets/ui/display/";

/** Enable the Register button only when the form is valid, and show the user what is missing (see form_validation.js). */
function checkPublicDatasetFormValidity() {
    var problems = [];
    requireValue(problems, document.getElementById("url"), "Enter the dataset tarball URL");
    requireValue(problems, document.getElementById("name"), "Enter the dataset name");
    requireValue(problems, document.getElementById("description"), "Enter a description");
    requireValue(problems, document.getElementById("location"), "Enter the dataset location");

    var btn = document.getElementById("register-public-dataset-btn");
    if (btn) btn.disabled = !showFormProblems(btn, problems);
}

/** Bind the registration form. */
function init() {
    var form = document.getElementById("register-public-dataset-form");
    if (form) {
        form.addEventListener("submit", submitActionForm);
        form.querySelectorAll("input, textarea").forEach(function (el) {
            el.addEventListener("change", checkPublicDatasetFormValidity);
            el.addEventListener("keyup", checkPublicDatasetFormValidity);
        });
    }
    checkPublicDatasetFormValidity();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
