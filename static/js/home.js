// Popular books carousel

const shelf = document.getElementById("popularShelf");

const prev = document.getElementById("prevPick");
const next = document.getElementById("nextPick");


// Enable or disable navigation arrows
function updateArrows() {

    prev.disabled = shelf.scrollLeft <= 1;

    next.disabled =
        shelf.scrollLeft + shelf.clientWidth
        >= shelf.scrollWidth - 1;

}


// Scroll one complete bookshelf page
function moveShelf(direction) {

    const gap = parseFloat(
        getComputedStyle(shelf).columnGap
    );

    shelf.scrollBy({
        left: direction * (shelf.clientWidth + gap)
    });

}


// Navigation controls
prev.onclick = () => moveShelf(-1);

next.onclick = () => moveShelf(1);


// Update controls while scrolling
shelf.addEventListener(
    "scroll",
    updateArrows,
    { passive: true }
);


// Handle changes in screen size
new ResizeObserver(updateArrows).observe(shelf);


// Initial navigation state
updateArrows();