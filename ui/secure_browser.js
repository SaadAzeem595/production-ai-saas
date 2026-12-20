const coachElement = (id) => document.getElementById(id);
const checkoutButtons = () => document.querySelectorAll("[data-checkout-plan]");
let currentSession = null;
let accountVersion = 0;
let initialized = false;
let refreshing = false;
let analysisPending = false;
let checkoutPending = false;
let lastHistory = 0;
let exampleImage = null;
let previewUrl = null;

// Retain only opaque intent IDs for uncertain requests in this signed-in page.
const intents = new Map();

async function accountRequest(url, body) {
    const operation = url === "/api/analyze" || url === "/create-checkout-session";
    const key = url + (body?.plan || "");
    const options = {credentials: "same-origin", cache: "no-store", redirect: "error"};
    if (body !== undefined) {
        options.method = "POST";
        options.headers = {"Content-Type": "application/json"};
        if (operation) {
            if (!intents.has(key)) intents.set(key, crypto.randomUUID());
            options.headers["Idempotency-Key"] = intents.get(key);
        }
        options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    const result = await response.json();
    if (operation && (response.status < 500 || response.headers?.get("X-AI-Terminal") === "true") && response.status !== 429 &&
        options.headers["Idempotency-Key"] === intents.get(key)) intents.delete(key);
    if (!response.ok) {
        const message = response.status === 401
            ? "Your session expired. Sign in again before retrying."
            : (result.error || "The request could not be completed.");
        const failure = new Error(message);
        failure.status = response.status;
        throw failure;
    }
    return result;
}

function clearPrivateState() {
    intents.clear();
    const form = coachElement("coach-form");
    if (form) form.reset();
    selectImage(null);
    for (const id of ["coach-result", "billing-history-body", "coach-status", "billing-status", "welcome-name"]) {
        const node = coachElement(id);
        if (node) node.replaceChildren();
    }
    for (const id of ["user-credits-val", "payment-credits-val"]) {
        const node = coachElement(id);
        if (node) node.textContent = "…";
    }
    if (coachElement("credits-badge-container")) coachElement("credits-badge-container").style.display = "none";
    if (coachElement("buy-credits-btn-container")) coachElement("buy-credits-btn-container").style.display = "none";
}

function selectImage(source) {
    exampleImage = typeof source === "string" ? source : null;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = source instanceof File ? URL.createObjectURL(source) : null;
    const preview = coachElement("coach-preview");
    if (!preview) return;
    if (previewUrl || exampleImage) {
        preview.src = previewUrl || exampleImage;
        preview.hidden = false;
    } else {
        preview.removeAttribute("src");
        preview.hidden = true;
    }
}

async function refreshAccount() {
    if (!currentSession || refreshing || !coachElement("payment-credits-val")) return;
    refreshing = true;
    const version = accountVersion;
    try {
        if (!initialized) {
            try {
                await accountRequest("/api/credits/initialize", {});
                if (version === accountVersion) initialized = true;
            } catch (error) {
                // Read-only configurations can still display an existing balance.
                if (version === accountVersion && error.status === 503) initialized = true;
            }
            if (version !== accountVersion) return;
        }
        const balance = await accountRequest("/api/credits");
        if (version !== accountVersion) return;
        coachElement("user-credits-val").textContent = balance.credits;
        coachElement("payment-credits-val").textContent = balance.credits;
        coachElement("credits-badge-container").style.display = "";
        coachElement("buy-credits-btn-container").style.display = "";
        if (Date.now() - lastHistory >= 10000) {
            const {history: rows} = await accountRequest("/api/payment-history");
            if (version !== accountVersion) return;
            lastHistory = Date.now();
            const table = coachElement("billing-history-body");
            table.replaceChildren();
            for (const entry of rows) {
                const row = table.insertRow();
                const date = new Date(entry.created * 1000).toLocaleDateString();
                for (const value of [date, `${Number(entry.amount).toFixed(2)} ${entry.currency}`, entry.status, entry.credits]) {
                    row.insertCell().textContent = value;
                }
            }
            if (!rows.length) {
                const cell = table.insertRow().insertCell();
                cell.colSpan = 4;
                cell.textContent = "No verified purchases in recent history.";
            }
        }
        if (coachElement("billing-status").dataset.refreshError === "true") {
            const status = coachElement("billing-status");
            status.replaceChildren();
            delete status.dataset.refreshError;
        }
    } catch (error) {
        if (version === accountVersion) {
            for (const id of ["user-credits-val", "payment-credits-val"]) coachElement(id).textContent = "…";
            coachElement("billing-history-body").replaceChildren();
            const status = coachElement("billing-status");
            status.textContent = error.message;
            status.dataset.refreshError = "true";
        }
    } finally {
        refreshing = false;
    }
}

async function imagePayload(source) {
    let file = source;
    if (typeof source === "string") {
        const response = await fetch(source, {credentials: "same-origin"});
        if (!response.ok) throw new Error("The example image is unavailable.");
        file = await response.blob();
    }
    if (!file || file.size > 5 * 1024 * 1024) {
        throw new Error("Choose a JPEG, PNG or WebP image no larger than 5 MB.");
    }
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(",", 2)[1]);
        reader.onerror = () => reject(new Error("The selected image could not be read."));
        reader.readAsDataURL(file);
    });
}

document.addEventListener("change", (event) => {
    if (event.target.id === "coach-image") selectImage(event.target.files[0] || null);
});

document.addEventListener("submit", async (event) => {
    if (event.target.id !== "coach-form") return;
    event.preventDefault();
    if (analysisPending || !currentSession) return;
    analysisPending = true;
    const version = accountVersion;
    const submit = coachElement("coach-submit");
    const status = coachElement("coach-status");
    submit.disabled = true;
    status.textContent = "Analyzing the photo…";
    coachElement("coach-result").replaceChildren();
    try {
        const workflow = coachElement("coach-workflow").value;
        const dietary = coachElement("coach-dietary").value;
        const image = await imagePayload(exampleImage || coachElement("coach-image").files[0]);
        if (version !== accountVersion) return;
        const data = await accountRequest("/api/analyze", {image, workflow, dietary_restrictions: dietary});
        if (version !== accountVersion) return;
        coachElement("coach-result").innerHTML = data.html;
        status.textContent = "";
    } catch (error) {
        if (version === accountVersion) status.textContent = error.message;
    } finally {
        analysisPending = false;
        submit.disabled = false;
        if (version === accountVersion) refreshAccount();
    }
});

document.addEventListener("click", async (event) => {
    const example = event.target.closest("[data-example]");
    if (example && currentSession) {
        coachElement("coach-image").value = "";
        coachElement("coach-dietary").value = example.dataset.dietary || "";
        coachElement("coach-workflow").value = example.dataset.workflow;
        selectImage(`/examples/food-${example.dataset.example}.jpg`);
    }
    const purchase = event.target.closest("[data-checkout-plan]");
    if (!purchase || checkoutPending || !currentSession) return;
    checkoutPending = true;
    const version = accountVersion;
    checkoutButtons().forEach((button) => { button.disabled = true; });
    const status = coachElement("billing-status");
    delete status.dataset.refreshError;
    status.textContent = "Opening Checkout…";
    try {
        const {url} = await accountRequest("/create-checkout-session", {plan: purchase.dataset.checkoutPlan});
        if (version === accountVersion && new URL(url).origin === "https://checkout.stripe.com") location.assign(url);
    } catch (error) {
        if (version === accountVersion) {
            status.textContent = error.message;
            switchGradioTab("Payment Dashboard");
            purchase.setAttribute("aria-describedby", "billing-status");
            status.focus();
        }
    } finally {
        checkoutPending = false;
        checkoutButtons().forEach((button) => { button.disabled = false; });
    }
});

function initClerk() {
    const landing = coachElement("landing-page-template").content.cloneNode(true);
    document.body.appendChild(landing);
    document.body.classList.add("clerk-unauthenticated");
    const clerk = window.Clerk;
    if (!clerk) {
        coachElement("clerk-sign-in-mount").textContent = "Sign-in is temporarily unavailable.";
        return;
    }
    clerk.load().then(() => {
        const userButton = coachElement("clerk-user-button-mount");
        if (userButton) clerk.mountUserButton(userButton);
        const signIn = coachElement("clerk-sign-in-mount");
        let signInMounted = false;
        const onSession = ({session}) => {
            const key = session?.id || null;
            if (key && signInMounted) {
                clerk.unmountSignIn(signIn);
                signInMounted = false;
            } else if (!key && !signInMounted) {
                clerk.mountSignIn(signIn);
                signInMounted = true;
            }
            if (key === currentSession) return;
            currentSession = key;
            accountVersion += 1;
            initialized = false;
            lastHistory = 0;
            clearPrivateState();
            document.body.classList.toggle("clerk-authenticated", Boolean(key));
            document.body.classList.toggle("clerk-unauthenticated", !key);
            if (key) {
                closeAuthModal();
                refreshAccount();
            }
        };
        window.addEventListener("pagehide", () => {
            accountVersion += 1;
            clearPrivateState();
        });
        window.addEventListener("pageshow", () => {
            onSession(clerk);
            refreshAccount();
        });
        clerk.addListener(onSession);
        onSession(clerk);
        // Gradio asynchronously hydrates the HTML components.
        window.setInterval(() => {
            const mount = coachElement("clerk-user-button-mount");
            if (currentSession && mount && !mount.hasChildNodes()) clerk.mountUserButton(mount);
            refreshAccount();
        }, 5000);
    }).catch(() => {
        coachElement("clerk-sign-in-mount").textContent = "Sign-in is temporarily unavailable.";
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initClerk, {once: true});
} else {
    initClerk();
}
