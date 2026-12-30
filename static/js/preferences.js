(() => {

    const get = id => document.getElementById(id);

    const form = get('pickForm');
    const search = get('pickSearch');
    const results = get('pickResults');

    const picks = new Map();

    let timer;
    let controller;


    // Clear previous search

    function clearSearch() {

        clearTimeout(timer);

        controller?.abort();

        results.replaceChildren();

    }


    // Create a book row

    function bookRow(book, remove) {

        const row = document.createElement('button');

        row.type = 'button';
        row.className = 'pick-row';

        const img = new Image();

        img.alt = '';

        img.onerror = () => {
            img.onerror = null;
            img.src = form.dataset.fallback;
        };

        img.src = book.image || form.dataset.fallback;


        // Book title and author

        const label = document.createElement('span');

        label.textContent = book.title;

        const author = document.createElement('small');

        author.textContent = book.authors || 'Unknown author';

        label.append(author);

        row.append(img, label, remove ? '×' : '+');

        row.setAttribute(
            'aria-label',
            (remove ? 'Remove ' : 'Add ') + book.title
        );


        // Add or remove a book

        row.onclick = () => {

            const id = String(book.goodreads_id);

            if (remove) {

                picks.delete(id);

            } else if (picks.size < 5) {

                picks.set(id, book);

            }

            search.value = '';

            clearSearch();

            draw();

            search.focus();

        };

        return row;

    }


    // Update selected books and moods

    function draw() {

        const n = picks.size;

        const m = form.querySelectorAll(
            '[name="moods"]:checked'
        ).length;


        get('pickList').replaceChildren(
            ...Array.from(
                picks.values(),
                book => bookRow(book, true)
            )
        );


        get('pickIds').value =
            Array.from(picks.keys()).join(',') || 'skip';


        get('pickCount').textContent =
            n + '/5 books · ' + m + '/3 moods';


        // Enable save only for valid selections

        get('pickSave').disabled =
            (n > 0 && n < 3) ||
            n > 5 ||
            m < 2 ||
            m > 3;


        // Maximum five favourite books

        search.disabled = n >= 5;

        search.placeholder = n >= 5
            ? 'Remove a book to add another'
            : 'Search by title or author';


        // Maximum three reading moods

        form.querySelectorAll('[name="moods"]').forEach(box => {

            box.disabled = !box.checked && m >= 3;

        });

    }


    // Restore saved preferences whenever editor opens

    get('pickEditor').addEventListener('show.bs.modal', () => {

        form.reset();

        clearSearch();

        picks.clear();

        for (const book of JSON.parse(form.dataset.books)) {

            picks.set(
                String(book.goodreads_id),
                book
            );

        }

        draw();

    });


    // Cancel pending searches when closing

    get('pickEditor').addEventListener(
        'hide.bs.modal',
        clearSearch
    );


    // Track mood selections

    form.querySelectorAll('[name="moods"]').forEach(box => {

        box.onchange = draw;

    });


    // Prevent accidental form submission during search

    search.onkeydown = event => {

        if (event.key === 'Enter') {
            event.preventDefault();
        }

    };


    // Live catalogue search

    search.oninput = () => {

        clearSearch();

        const query = search.value.trim();

        if (!query) return;

        results.textContent = 'Searching…';


        timer = setTimeout(async () => {

            controller = new AbortController();

            const { signal } = controller;

            try {

                const url = new URL(
                    form.dataset.search,
                    location.href
                );

                url.searchParams.set('q', query);

                const response = await fetch(url, { signal });

                if (!response.ok) {
                    throw new Error();
                }

                const data = await response.json();

                if (signal.aborted) return;


                // Exclude already selected books

                const matches = data.books.filter(book =>
                    !picks.has(String(book.goodreads_id))
                );


                results.replaceChildren(
                    ...matches.map(book => bookRow(book, false))
                );


                if (!matches.length) {

                    results.textContent =
                        'No new matches. Try a different search.';

                }

            } catch {

                if (!signal.aborted) {

                    results.textContent =
                        'Search failed. Please try again.';

                }

            }

        }, 300);

    };

})();