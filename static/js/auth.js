// All links and forms have real Flask destinations, even without JavaScript.
(() => {
    const root = document.getElementById("auth");
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const pages = new Map(["login", "register"].map(name => [
        name, document.getElementById("view-" + name)
    ]));
    const titles = { login: "Log in", register: "Create account" };
    let current = root.dataset.initial;
    let finish = () => {};

    // Validate registration password before submission
    const password = document.getElementById("register-password");

    password.addEventListener("input", () => {
        password.setCustomValidity("");
    });

    password.form.addEventListener("submit", event => {
        const value = password.value;
        const length = Array.from(value).length;

        let error = "";

        if (length < 8 || length > 20) {
            error = "Use 8 to 20 characters.";
        } else if (/[\p{White_Space}\x1c-\x1f]/u.test(value)) {
            error = "Spaces are not allowed.";
        } else if (
            !/\p{Lu}/u.test(value) ||
            !/\p{Nd}/u.test(value) ||
            !/[\p{P}\p{S}]/u.test(value)
        ) {
            error = "Include an uppercase letter, a number and a special character.";
        }

        if (error) {
            event.preventDefault();
            password.setCustomValidity(error);
            password.reportValidity();
        }
    });

    function setPasswordVisible(button, visible) {
        const input = document.getElementById(button.getAttribute("aria-controls"));
        input.type = visible ? "text" : "password";
        button.setAttribute("aria-pressed", String(visible));
    }

    for (const eye of root.querySelectorAll(".eye")) {
        eye.hidden = false;
        eye.addEventListener("click", () => {
            setPasswordVisible(eye, eye.getAttribute("aria-pressed") !== "true");
        });
    }

    // Measure the lamp in the outgoing illustration before changing layouts.
    function reveal(previous, next) {
        const image = previous.querySelector("img").getBoundingClientRect();
        const bounds = root.getBoundingClientRect();
        const x = image.left - bounds.left + image.width * 0.285;
        const y = image.top - bounds.top + image.height * 0.44;
        const radius = Math.hypot(
            Math.max(x, bounds.width - x),
            Math.max(y, bounds.height - y)
        ) + 32;
        const origin = " at " + x + "px " + y + "px)";
        const timing = { duration: 840, easing: "cubic-bezier(.46,.04,.15,1)", fill: "both" };
        const transition = next.animate([
            { clipPath: "circle(0px" + origin },
            { clipPath: "circle(" + radius + "px" + origin }
        ], timing);

        function effect(name, size, frames, options) {
            const layer = document.createElement("div");
            layer.className = name;
            layer.setAttribute("aria-hidden", "true");
            Object.assign(layer.style, {
                left: x - size / 2 + "px", top: y - size / 2 + "px",
                width: size + "px", height: size + "px"
            });
            root.append(layer);
            layer.animate(frames, options);
            return layer;
        }

        const ring = effect("wave", radius * 2, [
            { transform: "scale(.001)", opacity: 0 },
            { opacity: 0.9, offset: 0.16 },
            { transform: "scale(1)", opacity: 0 }
        ], timing);
        const glow = effect("halo", Math.min(300, bounds.width * 0.65), [
            { transform: "scale(.1)", opacity: 0.5 },
            { transform: "scale(1)", opacity: 1, offset: 0.38 },
            { transform: "scale(1.28)", opacity: 0 }
        ], { duration: 540, fill: "both" });

        // Also run on a second click, resize or history navigation.
        finish = () => {
            transition.onfinish = null;
            transition.cancel();
            previous.hidden = true;
            ring.remove();
            glow.remove();
            finish = () => {};
        };
        transition.onfinish = finish;
    }

    function show(name) {
        finish();
        const previous = pages.get(current);
        const next = pages.get(name);
        document.title = titles[name] + " | BookSense";
        if (previous === next) return;

        const eye = previous.querySelector(".eye");
        if (eye) setPasswordVisible(eye, false);
        previous.inert = true;
        next.hidden = false;
        next.inert = false;
        current = name;

        if (!reduced.matches && next.animate && "inert" in HTMLElement.prototype) {
            reveal(previous, next);
        } else {
            previous.hidden = true;
        }

        window.scrollTo(0, 0);
        next.querySelector("h1").focus({ preventScroll: true });
    }

    // Keep the form Flask rendered on first load, including validation errors.
    history.replaceState({ authView: current }, "", root.dataset[current]);

    root.addEventListener("click", event => {
        const link = event.target.closest("a[data-view]");
        if (!link || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;

        const name = [...pages.keys()].find(key => root.dataset[key] === link.getAttribute("href"));
        if (!name) return;
        event.preventDefault();
        history.pushState({ authView: name }, "", root.dataset[name]);
        show(name);
    });

    window.addEventListener("popstate", event => {
        const name = event.state?.authView;
        if (pages.has(name)) show(name);
    });

    window.addEventListener("resize", () => finish());
})();
