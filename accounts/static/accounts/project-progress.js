document.addEventListener("DOMContentLoaded", () => {
    const section = document.querySelector("#project-progress");

    if (!section) return;

    const filters = section.querySelectorAll(".progress-filter");

    const cards = section.querySelectorAll(
        ".progress-update-card"
    );

    const emptyState = section.querySelector(
        "#progress-filter-empty"
    );

    filters.forEach((button) => {
        button.addEventListener("click", () => {
            const status = button.dataset.status;

            let visibleCount = 0;

            filters.forEach((filter) => {
                filter.classList.toggle(
                    "active",
                    filter === button
                );
            });

            cards.forEach((card) => {
                const matches =
                    status === "all" ||
                    card.dataset.progressStatus === status;

                card.hidden = !matches;

                if (matches) {
                    visibleCount++;
                }
            });

            if (emptyState) {
                emptyState.hidden = visibleCount !== 0;
            }
        });
    });
});