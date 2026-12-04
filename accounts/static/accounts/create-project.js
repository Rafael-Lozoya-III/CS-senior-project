
document.addEventListener("DOMContentLoaded", function () {
    const dropdowns = document.querySelectorAll(".cp-multiselect");

    dropdowns.forEach(function (dropdown) {
        const fieldset = dropdown.closest(".cp-fieldset");
        const search = dropdown.querySelector(".cp-search");
        const options = dropdown.querySelectorAll(".cp-option");
        const checkboxes = dropdown.querySelectorAll(
            'input[type="checkbox"]'
        );

        const summary = dropdown.querySelector(
            ".cp-selection-label"
        );

        const tags = fieldset.querySelector(".cp-selected-tags");
        const noResults = dropdown.querySelector(".cp-no-results");
        const defaultLabel = summary.textContent.trim();

        function updateSelections() {
            tags.replaceChildren();

            let count = 0;

            checkboxes.forEach(function (checkbox) {
                if (!checkbox.checked) {
                    return;
                }

                count++;

                const label = checkbox
                    .closest(".cp-option")
                    .querySelector("label")
                    .textContent.trim();

                const tag = document.createElement("span");
                tag.className = "cp-tag";

                const text = document.createElement("span");
                text.textContent = label;

                const remove = document.createElement("button");
                remove.type = "button";
                remove.className = "cp-tag-remove";
                remove.textContent = "×";
                remove.setAttribute("aria-label", "Remove " + label);

                remove.addEventListener("click", function () {
                    checkbox.checked = false;

                    checkbox.dispatchEvent(
                        new Event("change", { bubbles: true })
                    );
                });

                tag.append(text, remove);
                tags.appendChild(tag);
            });

            summary.textContent = count
                ? count + " selected"
                : defaultLabel;
        }

        function filterOptions() {
            const query = search.value.trim().toLowerCase();
            let visible = 0;

            options.forEach(function (option) {
                const label = option.textContent.toLowerCase();

                option.hidden = !label.includes(query);

                if (!option.hidden) {
                    visible++;
                }
            });

            noResults.hidden = visible !== 0;
        }

        search.addEventListener("input", filterOptions);

        checkboxes.forEach(function (checkbox) {
            checkbox.addEventListener("change", updateSelections);
        });

        dropdown.addEventListener("toggle", function () {
            if (dropdown.open) {
                dropdowns.forEach(function (other) {
                    if (other !== dropdown) {
                        other.open = false;
                    }
                });

                search.focus();
            } else {
                search.value = "";
                filterOptions();
            }
        });

        updateSelections();
    });

    document.addEventListener("click", function (event) {
        dropdowns.forEach(function (dropdown) {
            if (!dropdown.contains(event.target)) {
                dropdown.open = false;
            }
        });
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            dropdowns.forEach(function (dropdown) {
                if (dropdown.open) {
                    dropdown.open = false;
                    dropdown.querySelector("summary").focus();
                }
            });
        }
    });
});
