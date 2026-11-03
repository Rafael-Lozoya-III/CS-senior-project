
document.addEventListener("DOMContentLoaded", () => {
    const monthLabel = document.getElementById("tm-calendar-month");
    const calendarGrid = document.getElementById("tm-calendar-grid");
    const previousButton = document.getElementById("tm-calendar-prev");
    const nextButton = document.getElementById("tm-calendar-next");
    const todayButton = document.getElementById("tm-calendar-today");
    const eventFormPanel = document.getElementById("tm-event-form-panel");
    const eventModal = document.getElementById("tm-event-modal");
    const discardButton = document.getElementById("tm-event-discard");
    const eventDateInput = document.getElementById("event-date");

    const todayDate = new Date();
    const minimumDate = [
        todayDate.getFullYear(),
        String(todayDate.getMonth() + 1).padStart(2, "0"),
        String(todayDate.getDate()).padStart(2, "0")
    ].join("-");

    if (eventDateInput) {
        eventDateInput.min = minimumDate;
    }

    if (!monthLabel || !calendarGrid) return;

    const eventsElement = document.getElementById("tm-calendar-events");

    const calendarEvents = eventsElement
        ? JSON.parse(eventsElement.textContent)
        : [];
    
    const detailsPanel = document.getElementById("tm-event-details");
    const detailsTitle = document.getElementById("tm-event-details-title");
    const detailsDate = document.getElementById("tm-event-details-date");
    const detailsDescription = document.getElementById("tm-event-details-description");
    const detailsCloseButton = document.getElementById("tm-event-details-close");
    const completeForm = document.getElementById("tm-event-complete-form");
    const completeCheckbox = document.getElementById("tm-event-complete-checkbox");
    const completeText = document.getElementById("tm-event-complete-text");

    if (completeCheckbox && completeForm) {
        completeCheckbox.addEventListener("change", () => {
            completeForm.submit();
        });
    }

    const editButton = document.getElementById("tm-event-edit-button");
    const editForm = document.getElementById("tm-event-edit-form");
    const editTitle = document.getElementById("tm-edit-title");
    const editDate = document.getElementById("tm-edit-date");
    const editDescription = document.getElementById("tm-edit-description");
    const editCancel = document.getElementById("tm-event-edit-cancel");
    const deleteForm = document.getElementById("tm-event-delete-form");
    const viewActions = document.getElementById("tm-event-view-actions");
    const editModal = document.getElementById("tm-event-edit-modal");
    const editClose = document.getElementById("tm-event-edit-close");

    let activeEvent = null;

    
    if (editButton) {
    editButton.addEventListener("click", () => {
        if (!activeEvent || !editModal || !editForm) return;

        editForm.action = activeEvent.edit_url;
        editTitle.value = activeEvent.title;
        editDate.value = activeEvent.date;
        editDescription.value = activeEvent.description || "";

        editModal.hidden = false;
        document.body.classList.add("tm-modal-open");

        editTitle.focus();
    });
}

    function closeEditModal() {
        if (!editModal) return;

        editModal.hidden = true;
        document.body.classList.remove("tm-modal-open");
    }

    if (editCancel) {
        editCancel.addEventListener("click", closeEditModal);
    }

    if (editClose) {
        editClose.addEventListener("click", closeEditModal);
    }

    if (editModal) {
        editModal.addEventListener("click", (event) => {
            if (event.target === editModal) {
                closeEditModal();
            }
        });
    }


function showEventDetails(event) {
    activeEvent = event;

    if (viewActions) {
        viewActions.hidden = false;
    }

    if (deleteForm) {
        deleteForm.action = event.delete_url;
    }

    if (editModal) {
        editModal.hidden = true;
        document.body.classList.remove("tm-modal-open");
    }
    if (!detailsPanel) return;

    detailsTitle.textContent = event.title;

    const [year, month, day] = event.date.split("-").map(Number);
    const eventDate = new Date(year, month - 1, day);

    detailsDate.textContent = eventDate.toLocaleDateString("en-US", {
        month: "long",
        day: "numeric",
        year: "numeric"
    });

    detailsDescription.textContent =
        event.description || "No description provided.";

    if (completeForm && completeCheckbox && completeText) {
        completeForm.action = event.toggle_url;
        completeCheckbox.checked = event.is_completed;
        completeText.textContent = event.is_completed
            ? "Completed (uncheck to undo)"
            : "Mark as Complete";
    }

    if (eventModal) {
    eventModal.hidden = true;
    document.body.classList.remove("tm-modal-open");
}

    detailsPanel.hidden = false;

    detailsPanel.scrollIntoView({
        behavior: "smooth",
        block: "nearest"
    });
    }

    
    
function closeEventModal() {
    if (!eventModal) return;

    const form = eventFormPanel?.querySelector("form");

    if (form) {
        form.reset();
    }

    eventModal.hidden = true;
    document.body.classList.remove("tm-modal-open");

    selectedDate = null;
    renderCalendar();
}

    if (discardButton) {
        discardButton.addEventListener("click", closeEventModal);
    }

    if (eventModal) {
        eventModal.addEventListener("click", (event) => {
            if (event.target === eventModal) {
                closeEventModal();
            }
        });
    }

    document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape") return;

        if (editModal && !editModal.hidden) {
            closeEditModal();
        } else if (eventModal && !eventModal.hidden) {
            closeEventModal();
        }
    });



    
    if (deleteForm) {
        deleteForm.addEventListener("submit", (event) => {
            const eventName = activeEvent?.title || "this event";

            const confirmed = window.confirm(
                `Are you sure you want to delete "${eventName}"? This cannot be undone.`
            );

            if (!confirmed) {
                event.preventDefault();
            }
        });
    }


    if (detailsCloseButton) {
        detailsCloseButton.addEventListener("click", () => {
            detailsPanel.hidden = true;
        });
    }


    const today = new Date();
    let currentYear = today.getFullYear();
    let currentMonth = today.getMonth();
    let selectedDate = null;

    function formatDate(year, month, day) {
        return `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    }

    function selectDate(dateString) {
        selectedDate = dateString;

    // Close the form when switching dates.
    if (eventModal) {
        eventModal.hidden = true;
        document.body.classList.remove("tm-modal-open");
    }

        renderCalendar();
    }

    
function openEventForm(dateString) {
    if (!eventModal || !eventFormPanel || !eventDateInput) return;

    if (dateString < minimumDate) return;

    eventDateInput.value = dateString;

    if (detailsPanel) {
        detailsPanel.hidden = true;
    }

    eventModal.hidden = false;
    document.body.classList.add("tm-modal-open");

    document.getElementById("event-title")?.focus();
}


    function renderCalendar() {
        const firstDay = new Date(currentYear, currentMonth, 1);
        const daysInMonth = new Date(currentYear, currentMonth + 1, 0).getDate();

        monthLabel.textContent = firstDay.toLocaleDateString("en-US", {
            month: "long",
            year: "numeric"
        });

        calendarGrid.innerHTML = "";

        // Empty spaces before the first day of the month.
        for (let i = 0; i < firstDay.getDay(); i++) {
            const emptyDay = document.createElement("div");
            emptyDay.className = "tm-calendar-empty";
            calendarGrid.appendChild(emptyDay);
        }

        // Create each day of the month.
        for (let day = 1; day <= daysInMonth; day++) {
            const dateString = formatDate(currentYear, currentMonth, day);

            const dayElement = document.createElement("div");
            dayElement.className = "tm-calendar-day";

            const dayNumber = document.createElement("span");
            dayNumber.textContent = day;
            dayElement.appendChild(dayNumber);

            
            const eventsForDay = calendarEvents.filter(
                event => event.date === dateString
            );

            
        eventsForDay.forEach(event => {
            const eventLabel = document.createElement("button");

            eventLabel.type = "button";
            eventLabel.className = "tm-calendar-event";
            if (event.is_completed) {
                eventLabel.classList.add("tm-calendar-event-completed");
                eventLabel.textContent = "✓ " + event.title;
            } else {
                eventLabel.textContent = event.title;
            }
            eventLabel.title = event.description || event.title;

            eventLabel.addEventListener("click", (clickEvent) => {
                clickEvent.stopPropagation();
                showEventDetails(event);
            });

            dayElement.appendChild(eventLabel);
        });



            // Highlight today.
            if (
                day === today.getDate() &&
                currentMonth === today.getMonth() &&
                currentYear === today.getFullYear()
            ) {
                dayElement.classList.add("tm-calendar-current");
            }

            // Highlight selected date and show Add Event.
            if (selectedDate === dateString) {
                dayElement.classList.add("tm-calendar-selected");

                if (dateString >= minimumDate) {
                    const addButton = document.createElement("button");
                    addButton.type = "button";
                    addButton.className = "tm-calendar-add-button";
                    addButton.textContent = "+ Add Event";

                    addButton.addEventListener("click", (event) => {
                        event.stopPropagation();
                        openEventForm(dateString);
                    });

                    dayElement.appendChild(addButton);
                }
            }

            dayElement.addEventListener("click", () => {
                selectDate(dateString);
            });

            calendarGrid.appendChild(dayElement);
        }
    }

    previousButton.addEventListener("click", () => {
        currentMonth--;

        if (currentMonth < 0) {
            currentMonth = 11;
            currentYear--;
        }

        selectedDate = null;
        if (eventModal) {
            eventModal.hidden = true;
            document.body.classList.remove("tm-modal-open");
        }

        renderCalendar();
    });

    nextButton.addEventListener("click", () => {
        currentMonth++;

        if (currentMonth > 11) {
            currentMonth = 0;
            currentYear++;
        }

        selectedDate = null;
        if (eventModal) {
            eventModal.hidden = true;
            document.body.classList.remove("tm-modal-open");
        }

        renderCalendar();
    });

    todayButton.addEventListener("click", () => {
        currentYear = today.getFullYear();
        currentMonth = today.getMonth();
        selectedDate = null;

        if (eventModal) {
            eventModal.hidden = true;
            document.body.classList.remove("tm-modal-open");
        }

        renderCalendar();
    });

    renderCalendar();
});
