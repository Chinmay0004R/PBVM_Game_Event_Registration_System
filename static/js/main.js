document.addEventListener("DOMContentLoaded", function () {
    // Live fee calculator on registration page
    const checkboxes = document.querySelectorAll(".event-checkbox");
    const totalFeeEl = document.getElementById("total-fee-display");
    const selectedCountEl = document.getElementById("selected-count-display");

    function updateRegistrationTotal() {
        if (!totalFeeEl) return;
        let total = 0;
        let count = 0;
        checkboxes.forEach((cb) => {
            const card = cb.closest(".event-select-card");
            if (cb.checked) {
                count += 1;
                total += parseFloat(cb.dataset.fee || "0");
                if (card) card.classList.add("selected");
            } else {
                if (card) card.classList.remove("selected");
            }
        });
        totalFeeEl.textContent = "₹" + total.toFixed(2).replace(/\.00$/, "");
        if (selectedCountEl) {
            selectedCountEl.textContent = count;
        }
    }

    checkboxes.forEach((cb) => {
        cb.addEventListener("change", updateRegistrationTotal);
    });
    updateRegistrationTotal();

    // Admin event form: toggle fee input when is_paid changes
    const isPaidCheckbox = document.getElementById("is_paid");
    const feeWrapper = document.getElementById("fee-field-wrapper");
    const feeInput = document.getElementById("fee");
    if (isPaidCheckbox && feeWrapper) {
        function toggleFeeField() {
            if (isPaidCheckbox.checked) {
                feeWrapper.style.opacity = "1";
                if (feeInput) feeInput.removeAttribute("readonly");
            } else {
                feeWrapper.style.opacity = "0.5";
                if (feeInput) {
                    feeInput.value = "0";
                    feeInput.setAttribute("readonly", "readonly");
                }
            }
        }
        isPaidCheckbox.addEventListener("change", toggleFeeField);
        toggleFeeField();
    }

    // Restrict numeric-only inputs (mobile, GPay, coordinator phone) to digits 0-9
    document.querySelectorAll(".numeric-only").forEach((el) => {
        el.addEventListener("input", function () {
            this.value = this.value.replace(/\D/g, "").slice(0, 10);
        });
    });

    // Client-side validation for registration form
    const regForm = document.getElementById("registrationForm");
    if (regForm) {
        regForm.addEventListener("submit", function (e) {
            let valid = regForm.checkValidity();
            regForm.classList.add("was-validated");

            const anyChecked = Array.from(checkboxes).some((cb) => cb.checked);
            if (!anyChecked) {
                valid = false;
                alert("Please select at least one event to register.");
            }
            if (!valid) {
                e.preventDefault();
                e.stopPropagation();
            }
        });
    }
});

function copyText(value, btnId) {
    if (navigator.clipboard) {
        navigator.clipboard.writeText(value).then(() => {
            const btn = document.getElementById(btnId);
            if (btn) {
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="bi bi-check2"></i> Copied!';
                setTimeout(() => (btn.innerHTML = orig), 2000);
            }
        });
    }
}

function copyUpiId(upiId) {
    copyText(upiId, "copy-upi-btn");
}
