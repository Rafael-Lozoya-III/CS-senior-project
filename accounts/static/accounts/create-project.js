
document.addEventListener("DOMContentLoaded", function () {
    const dropdowns = document.querySelectorAll(".cp-multiselect");

    const coreCheckboxes = Array.from(
        document.querySelectorAll(
            '[data-category="core"] input[type="checkbox"]'
        )
    );

    const supportingCheckboxes = Array.from(
        document.querySelectorAll(
            '[data-category="supporting"] input[type="checkbox"]'
        )
    );

    function getSkillId(checkbox) {
        return checkbox.name.replace(
            /^(core|supporting)_skill_/,
            ""
        );
    }

    function syncSkillOptions() {
        const selectedCore = new Set(
            coreCheckboxes
                .filter(checkbox => checkbox.checked)
                .map(getSkillId)
        );

        const selectedSupporting = new Set(
            supportingCheckboxes
                .filter(checkbox => checkbox.checked)
                .map(getSkillId)
        );

        function updateOptions(checkboxes, oppositeSkills) {
            checkboxes.forEach(function (checkbox) {
                checkbox.disabled =
                    !checkbox.checked &&
                    oppositeSkills.has(getSkillId(checkbox));

                checkbox.closest(".cp-option").classList.toggle(
                    "cp-option-disabled",
                    checkbox.disabled
                );
            });
        }

        updateOptions(coreCheckboxes, selectedSupporting);
        updateOptions(supportingCheckboxes, selectedCore);
    }

    dropdowns.forEach(function (dropdown) {
        const fieldset = dropdown.closest(".cp-fieldset");
        const category = dropdown.dataset.category;
        const search = dropdown.querySelector(".cp-search");
        const options = dropdown.querySelectorAll(".cp-option");

        const checkboxes = dropdown.querySelectorAll(
            'input[type="checkbox"]'
        );

        const summary = dropdown.querySelector(
            ".cp-selection-label"
        );

        const tags = fieldset.querySelector(".cp-selected-tags");

        const skillRows = Array.from(
            fieldset.querySelectorAll(".cp-skill-selection")
        );

        const noResults = dropdown.querySelector(".cp-no-results");
        const defaultLabel = summary.textContent.trim();

        function updateSelections() {
            let count = 0;

            if (tags) {
                tags.replaceChildren();
            }

            checkboxes.forEach(function (checkbox) {
                const selected = checkbox.checked;

                if (selected) {
                    count++;
                }

                const label = checkbox
                    .closest(".cp-option")
                    .querySelector("label")
                    .textContent.trim();

                if (category === "interests" && selected && tags) {
                    const tag = document.createElement("span");
                    tag.className = "cp-tag";

                    const text = document.createElement("span");
                    text.textContent = label;

                    const remove = document.createElement("button");
                    remove.type = "button";
                    remove.className = "cp-tag-remove";
                    remove.textContent = "\u00D7";

                    remove.setAttribute(
                        "aria-label",
                        "Remove " + label
                    );

                    remove.addEventListener("click", function () {
                        checkbox.checked = false;

                        checkbox.dispatchEvent(
                            new Event("change", { bubbles: true })
                        );
                    });

                    tag.append(text, remove);
                    tags.appendChild(tag);
                }

                const skillRow = skillRows.find(
                    row => row.dataset.checkboxId === checkbox.id
                );

                if (skillRow) {
                    const level = skillRow.querySelector("select");
                    const hasErrors = Boolean(
                        skillRow.querySelector(".form-errors")
                    );

                    skillRow.hidden = !selected && !hasErrors;

                    if (level) {
                        level.disabled = !selected;
                        level.required = selected;
                    }
                }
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

        skillRows.forEach(function (row) {
            const checkbox = document.getElementById(
                row.dataset.checkboxId
            );

            const remove = row.querySelector(".cp-skill-remove");

            remove.addEventListener("click", function () {
                checkbox.checked = false;

                const level = row.querySelector("select");

                if (level) {
                    level.value = "";
                }

                checkbox.dispatchEvent(
                    new Event("change", { bubbles: true })
                );
            });
        });

        search.addEventListener("input", filterOptions);

        checkboxes.forEach(function (checkbox) {
            checkbox.addEventListener("change", function () {
                updateSelections();
                syncSkillOptions();
            });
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

    syncSkillOptions();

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
