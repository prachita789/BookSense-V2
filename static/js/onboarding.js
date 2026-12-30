(() => {
    const sheet = document.querySelector('.bs-sheet');
    const find = selector => sheet.querySelector(selector);
    const form = find('#bs-preferences');
    const books = sheet.dataset.step === '1';
    const min = books ? 3 : 2;
    const max = books ? 5 : 3;
    const noun = books ? 'book' : 'preference';
    const field = books ? 'selected_books' : 'moods';
    const choices = new Map();
    const warning = find('.bs-warn');
    const tray = find('.bs-tray');
    const grid = find('.bs-grid');

    function message(text = '') {
        warning.textContent = text;
        warning.hidden = !text;
    }

    function fallback(image) {
        if (image.getAttribute('src') !== sheet.dataset.fallback) {
            image.src = sheet.dataset.fallback;
        }
    }

    sheet.addEventListener('error', event => {
        if (event.target instanceof HTMLImageElement) fallback(event.target);
    }, true);

    function remember(box) {
        const card = box.closest('label');
        choices.set(box.value, {
            title: books ? card.querySelector('.bs-title').textContent : box.value,
            cover: books ? card.querySelector('img').src : ''
        });
    }

    function drawTray() {
        tray.replaceChildren();
        for (const [id, book] of choices) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'bs-remove';
            button.dataset.id = id;
            button.title = book.title;
            button.setAttribute('aria-label', 'Remove ' + book.title);
            const cover = new Image();
            cover.alt = '';
            cover.src = book.cover;
            const cross = document.createElement('span');
            cross.className = 'bs-x';
            cross.textContent = '×';
            button.append(cover, cross);
            tray.append(button);
        }
        while (tray.children.length < max) {
            const slot = document.createElement('span');
            slot.className = 'bs-place';
            slot.setAttribute('aria-hidden', 'true');
            tray.append(slot);
        }
    }

    function update() {
        const n = choices.size;
        find('.bs-count').textContent = n + ' ' + noun + (n === 1 ? '' : 's') + ' selected';
        find('.bs-hint').textContent = n < min ? 'Choose ' + (min - n) + ' more'
            : n === max ? 'Maximum reached' : 'Ready to continue';
        find('.bs-go').disabled = n < min;
        sheet.querySelectorAll('.bs-choice').forEach(box => {
            box.checked = choices.has(box.value);
        });
        if (books) drawTray();
    }

    sheet.addEventListener('change', event => {
        const box = event.target;
        if (!box.matches('.bs-choice')) return;
        message();
        if (!box.checked) {
            choices.delete(box.value);
        } else if (choices.size >= max && !choices.has(box.value)) {
            box.checked = false;
            message('You can pick up to ' + max + ' ' + noun + 's. Remove one to choose another.');
            return;
        } else {
            remember(box);
        }
        update();
    });

    form.addEventListener('submit', event => {
        if (choices.size < min || choices.size > max) {
            event.preventDefault();
            message('Choose ' + min + '–' + max + ' ' + noun + 's to continue.');
        }
    });

    // Search can replace every visible checkbox. Submit the whole selection once.
    form.addEventListener('formdata', event => {
        event.formData.delete(field);
        for (const value of choices.keys()) event.formData.append(field, value);
    });

    sheet.querySelectorAll('.bs-choice:checked').forEach(remember);
    update();
    if (!books) return;

    tray.addEventListener('click', event => {
        const button = event.target.closest('.bs-remove');
        if (!button) return;
        const index = Array.from(choices.keys()).indexOf(button.dataset.id);
        choices.delete(button.dataset.id);
        message();
        update();
        const remaining = tray.querySelectorAll('button');
        (remaining[Math.min(index, remaining.length - 1)] || find('.bs-find input')).focus();
    });

    const search = find('.bs-find');
    const input = search.querySelector('input');
    const label = find('.bs-list-label');
    const pages = find('.bs-pages');
    const initialQuery = input.value.trim();
    const original = Array.from(grid.children);
    let page = 0;
    let pageCount = 1;
    let lastWidth = -1;

    function paginate() {
        const width = sheet.clientWidth;
        const size = width >= 870 ? 6 : width >= 720 ? 5 : 4;
        const total = grid.children.length;
        pageCount = Math.max(1, Math.ceil(total / size));
        page = Math.min(pageCount - 1, page);
        grid.style.setProperty('--bs-cols', String(size));
        Array.from(grid.children).forEach((card, i) => {
            card.hidden = Math.floor(i / size) !== page;
        });
        pages.hidden = pageCount <= 1;
        find('.bs-page').textContent = (page + 1) + ' / ' + pageCount;
        find('.bs-empty').hidden = total !== 0;
    }

    find('.bs-prev').addEventListener('click', () => {
        page = (page + pageCount - 1) % pageCount;
        paginate();
    });
    find('.bs-next').addEventListener('click', () => {
        page = (page + 1) % pageCount;
        paginate();
    });

    function resize() {
        if (lastWidth === sheet.clientWidth) return;
        lastWidth = sheet.clientWidth;
        paginate();
    }
    if ('ResizeObserver' in window) new ResizeObserver(resize).observe(sheet);
    else window.addEventListener('resize', resize);
    resize();
    grid.querySelectorAll('img').forEach(image => {
        if (image.complete && !image.naturalWidth) fallback(image);
    });

    // Reuse Flask's authenticated search. Only the search results are replaced.
    let timer;
    let request;
    let displayed = initialQuery;
    function list(cards, term) {
        grid.replaceChildren(...cards);
        displayed = term;
        page = 0;
        label.textContent = term ? 'Search results' : 'Popular books';
        paginate();
        update();
    }

    async function searchBooks(term) {
        if (term === displayed) return;
        if (term === initialQuery) {
            list(original, term);
            return;
        }
        const controller = new AbortController();
        request = controller;
        const url = new URL(search.action);
        if (term) url.searchParams.set('search', term);
        grid.setAttribute('aria-busy', 'true');
        label.textContent = 'Searching…';
        try {
            const response = await fetch(url, { signal: controller.signal });
            if (!response.ok || response.redirected) throw new Error('Search unavailable');
            const html = await response.text();
            if (controller.signal.aborted) return;
            const doc = new DOMParser().parseFromString(html, 'text/html');
            const results = doc.querySelector('.bs-grid');
            if (!results) throw new Error('No result grid');
            list(Array.from(results.children), term);
        } catch (error) {
            if (controller.signal.aborted) return;
            label.textContent = displayed ? 'Search results' : 'Popular books';
            message('Search is unavailable. Your picks are still here. Try again or refresh if your session expired.');
        } finally {
            if (request === controller) grid.removeAttribute('aria-busy');
        }
    }

    function schedule(delay) {
        clearTimeout(timer);
        request?.abort();
        message();
        grid.removeAttribute('aria-busy');
        label.textContent = displayed ? 'Search results' : 'Popular books';
        timer = setTimeout(() => searchBooks(input.value.trim()), delay);
    }

    search.addEventListener('submit', event => {
        event.preventDefault();
        schedule(0);
    });
    input.addEventListener('input', () => schedule(300));
    find('.bs-clear').addEventListener('click', event => {
        event.preventDefault();
        input.value = '';
        schedule(0);
        input.focus();
    });
})();
