/* ========================================
   BOOKSENSE — WISHLIST
======================================== */

const grid = document.querySelector("#shelf");
const search = document.querySelector("#book-search");
const filter = document.querySelector("#book-filter");
const sort = document.querySelector("#book-sort");
const tabs = document.querySelectorAll("[data-filter]");
const empty = document.querySelector("#no-results");
const dialog = document.querySelector("#confirm-remove");


/* ========================================
   COLLECT BOOK INFORMATION
======================================== */

const books = Array.from(grid.children, card => {

    const title = card.querySelector("strong")
        .textContent.trim();

    const author = card.querySelector(".text-secondary")
        .textContent.trim();

    return {
        card,
        title,
        text: (title + " " + author).toLowerCase(),
        rating: Number(card.dataset.rating),
        status: card.dataset.status
    };

});


/* ========================================
   SEARCH AND FILTER BOOKS
======================================== */

function filterBooks() {

    const query = search.value.trim().toLowerCase();

    let visible = 0;

    // Update active desktop filter

    for (const tab of tabs) {

        tab.setAttribute(
            "aria-pressed",
            tab.dataset.filter === filter.value
        );

    }

    // Match search and reading status

    for (const book of books) {

        const matches =
            !filter.value || book.status === filter.value;

        book.card.hidden =
            !matches || !book.text.includes(query);

        if (!book.card.hidden) {
            visible++;
        }

    }

    // Show message when no books match

    empty.hidden = visible > 0;

}


/* ========================================
   SORT BOOKS
======================================== */

function sortBooks() {

    // Preserve the original recently added order

    const ordered = [...books];

    // Alphabetical order

    if (sort.value === "title") {

        ordered.sort((a, b) =>
            a.title.localeCompare(b.title)
        );

    }

    // Highest rating first

    else if (sort.value === "rating") {

        ordered.sort((a, b) =>
            b.rating - a.rating
        );

    }

    // Rearrange existing book cards

    grid.append(...ordered.map(book => book.card));

}


/* ========================================
   DESKTOP STATUS TABS
======================================== */

for (const tab of tabs) {

    tab.addEventListener("click", () => {

        filter.value = tab.dataset.filter;

        filterBooks();

    });

}


/* ========================================
   SEARCH AND DROPDOWN EVENTS
======================================== */

search.addEventListener("input", filterBooks);

filter.addEventListener("change", filterBooks);

sort.addEventListener("change", sortBooks);


/* ========================================
   REMOVE BOOK CONFIRMATION
======================================== */

grid.addEventListener("click", event => {

    const remove = event.target.closest("[data-remove]");

    if (!remove) return;

    const card = remove.closest("article");

    // Display the selected book title

    dialog.querySelector("strong").textContent =
        card.querySelector("strong").textContent.trim();

    // Use the selected book's existing wishlist endpoint

    const url = card.querySelector(".status-form")
        .getAttribute("action");

    dialog.querySelector("form")
        .setAttribute("action", url);

    // Restore focus to the menu button after closing

    card.querySelector(".more").focus();

    // Open confirmation dialog

    dialog.showModal();

});


/* ========================================
   INITIALIZE WISHLIST
======================================== */

sortBooks();

filterBooks();