
const searchInput = document.querySelector("#project-search");

const projectCards = document.querySelectorAll(".searchable-project");
const studentCards = document.querySelectorAll(".searchable-student");

const projectSection = document.querySelector("#explore-projects");
const studentSection = document.querySelector("#discover-students");

const noProjectResults = document.querySelector("#no-project-results");
const noStudentResults = document.querySelector("#no-student-results");

const projectResultCount = document.querySelector("#project-result-count");
const studentResultCount = document.querySelector("#student-result-count");

const filterButton = document.querySelector("#discover-filter-button");
const filterOptions = document.querySelector("#discover-filter-options");

const projectList = document.querySelector("#discover-project-list");

let activeFilter = "all";

function normalizeSearch(text) {
    return text
        .toLowerCase()
        .replace(/\bwebdev\b/g, "web development")
        .replace(/\bdev\b/g, "development")
        .replace(/\s+/g, " ")
        .trim();
}


function updateSearch() {
    const searchTerm = normalizeSearch(searchInput.value);
    const words = searchTerm.split(" ").filter(Boolean);
    const hasSearch = words.length > 0;

    let visibleProjects = 0;
    let visibleStudents = 0;

    // Search projects
    projectCards.forEach((card) => {
        const cardText = normalizeSearch(card.textContent);

        const matches = words.every((word) =>
            cardText.includes(word)
        );

        card.hidden = !matches;

        if (matches) {
            visibleProjects++;
        }
    });

    // Search students
    studentCards.forEach((card) => {
        const cardText = normalizeSearch(card.textContent);

        const matches = words.every((word) =>
            cardText.includes(word)
        );

        card.hidden = !matches;

        if (matches) {
            visibleStudents++;
        }
    });

    // Determine which sections should appear
    let showProjects = activeFilter !== "students";
    let showStudents =
        activeFilter === "students" ||
        (activeFilter === "all" && hasSearch);

    // Hide the empty student section when projects match
    if (
        activeFilter === "all" &&
        hasSearch &&
        visibleStudents === 0 &&
        visibleProjects > 0
    ) {
        showStudents = false;
    }

    projectSection.hidden = false;
    studentSection.hidden = !showStudents;

    projectList.hidden =
        activeFilter === "students" ||
        (hasSearch && visibleProjects === 0);

    // Update counters
    if (projectResultCount) {
        if (activeFilter === "students") {
            projectResultCount.textContent =
                `${visibleStudents} ${visibleStudents === 1 ? "student" : "students"}`;
        } else if (activeFilter === "all" && showStudents) {
            const total = visibleProjects + visibleStudents;

            projectResultCount.textContent =
                `${total} ${total === 1 ? "result" : "results"}`;
        } else {
            projectResultCount.textContent =
                `${visibleProjects} ${visibleProjects === 1 ? "project" : "projects"}`;
        }
    }

    if (studentResultCount) {
        studentResultCount.textContent =
            `${visibleStudents} ${visibleStudents === 1 ? "student" : "students"}`;
    }

    // Show empty messages only when appropriate
    noProjectResults.hidden =
        activeFilter === "students" ||
        !hasSearch ||
        visibleProjects > 0 ||
        visibleStudents > 0;

        noStudentResults.hidden =
            !showStudents || !hasSearch || visibleStudents > 0;
    }


if (searchInput && projectSection && studentSection) {
    searchInput.addEventListener("input", updateSearch);

    if (filterButton && filterOptions) {
        filterButton.addEventListener("click", () => {
            const willOpen = filterOptions.hidden;

            filterOptions.hidden = !willOpen;
            filterButton.setAttribute(
                "aria-expanded",
                String(willOpen)
            );
        });

        document.querySelectorAll(".discover-filter-option")
            .forEach((button) => {
                button.addEventListener("click", () => {
                    activeFilter = button.dataset.filter;

                    filterButton.textContent =
                        `Filter: ${button.textContent.trim()}`;

                    filterOptions.hidden = true;
                    filterButton.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                    updateSearch();
                });
            });
    }

    updateSearch();
}
