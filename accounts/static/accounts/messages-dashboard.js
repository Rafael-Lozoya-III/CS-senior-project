document.addEventListener("DOMContentLoaded", () => {

    const filters = document.querySelectorAll(".messages-filter");
    const sections = document.querySelectorAll(".messages-section");

    filters.forEach((button) => {

        button.addEventListener("click", () => {

            const selected = button.dataset.filter;

            filters.forEach((filter) => {
                const active = filter === button;

                filter.classList.toggle("active", active);

                filter.setAttribute(
                    "aria-pressed",
                    String(active)
                );
            });

            sections.forEach((section) => {
                section.hidden =
                    selected !== "all" &&
                    section.dataset.section !== selected;
            });

        });

    });

});