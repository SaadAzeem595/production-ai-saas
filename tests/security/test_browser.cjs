const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const browserScript = fs.readFileSync(path.join(__dirname, "../../ui/secure_browser.js"), "utf8");
const flush = () => new Promise((resolve) => setImmediate(resolve));

function element() {
    return {
        textContent: "", innerHTML: "", style: {}, dataset: {}, content: {cloneNode() {}},
        appendChild() {}, replaceChildren() { this.textContent = ""; this.innerHTML = ""; },
        removeAttribute() {}, reset() {}, setAttribute() {}, focus() {},
        insertRow() { return {insertCell: element}; },
    };
}

test("Clerk session changes suppress late Checkout and image analysis responses", async () => {
    const elements = new Map();
    const handlers = {};
    const mounted = [];
    const calls = [];
    const navigations = [];
    let sessionListener;
    let finishCheckout;
    let finishAnalysis;
    const clerk = {
        session: null,
        load: async () => {},
        mountUserButton: () => mounted.push("user"),
        mountSignIn: () => mounted.push("sign-in"),
        unmountSignIn: () => mounted.push("unmount-sign-in"),
        addListener: (listener) => { sessionListener = listener; },
    };
    const button = {dataset: {checkoutPlan: "pro"}, setAttribute() {}};
    const classes = new Set();
    const get = (id) => {
        if (!elements.has(id)) elements.set(id, element());
        return elements.get(id);
    };
    const document = {
        readyState: "complete",
        addEventListener: (name, callback) => { handlers[name] = callback; },
        getElementById: get,
        querySelectorAll: () => [button],
        body: {
            appendChild() {},
            classList: {
                add: (name) => classes.add(name),
                toggle: (name, enabled) => enabled ? classes.add(name) : classes.delete(name),
            },
        },
    };
    vm.runInNewContext(browserScript, {
        document, window: {Clerk: clerk, addEventListener() {}, setInterval() {}},
        crypto: require("node:crypto").webcrypto, URL, File: class {},
        FileReader: class {
            readAsDataURL() { this.result = "data:image/png;base64,dGVzdA=="; this.onload(); }
        },
        closeAuthModal() {}, switchGradioTab() {},
        location: {assign: (url) => navigations.push(url)},
        fetch: async (route, options) => {
            calls.push({route, options});
            if (route === "/create-checkout-session") {
                return new Promise((resolve) => { finishCheckout = resolve; });
            }
            if (route === "/api/analyze") {
                return new Promise((resolve) => { finishAnalysis = resolve; });
            }
            if (route === "/examples/food-1.jpg") {
                return {ok: true, blob: async () => ({size: 4})};
            }
            return {ok: true, json: async () => route === "/api/payment-history" ? {history: []} : {credits: 1}};
        },
    });

    await flush();
    assert.deepEqual(mounted, ["user", "sign-in"]);
    assert.equal(classes.has("clerk-unauthenticated"), true);
    assert.deepEqual(calls, []);
    clerk.session = {id: "synthetic-session"};
    sessionListener(clerk);
    await flush();
    assert.equal(get("user-credits-val").textContent, 1);
    assert.equal(classes.has("clerk-authenticated"), true);
    assert.deepEqual(calls.map(({route}) => route), [
        "/api/credits/initialize", "/api/credits", "/api/payment-history",
    ]);
    for (const {route, options} of calls) {
        assert.equal(route.includes("?"), false);
        assert.equal(options.credentials, "same-origin");
        assert.equal(options.headers?.Authorization, undefined);
    }
    const click = {target: {closest: (selector) => selector === "[data-checkout-plan]" ? button : null}};
    const pending = handlers.click(click);
    await handlers.click(click);
    assert.equal(calls.filter(({route}) => route === "/create-checkout-session").length, 1);
    assert.equal(calls.at(-1).options.body, '{"plan":"pro"}');

    const example = {dataset: {example: "1", workflow: "recipe", dietary: "vegan"}};
    await handlers.click({target: {closest: (selector) => selector === "[data-example]" ? example : null}});
    const submission = {target: {id: "coach-form"}, preventDefault() {}};
    const pendingAnalysis = handlers.submit(submission);
    await flush();
    await handlers.submit(submission);
    assert.equal(calls.filter(({route}) => route === "/api/analyze").length, 1);
    assert.deepEqual(JSON.parse(calls.at(-1).options.body), {
        image: "dGVzdA==", workflow: "recipe", dietary_restrictions: "vegan",
    });

    clerk.session = null;
    sessionListener(clerk);
    assert.equal(classes.has("clerk-unauthenticated"), true);
    assert.equal(get("user-credits-val").textContent, "…");
    finishCheckout({ok: true, json: async () => ({url: "https://checkout.stripe.com/mock"})});
    await pending;
    assert.deepEqual(navigations, []);

    clerk.session = {id: "second-session"};
    sessionListener(clerk);
    finishAnalysis({ok: true, json: async () => ({html: "<p>Previous account result</p>"})});
    await pendingAnalysis;
    assert.equal(get("coach-result").innerHTML, "");
});

test("Payment status auto-checks once and supports an explicit retry after sign-in", async () => {
    const returnPage = fs.readFileSync(path.join(__dirname, "../../ui/success.html"), "utf8");
    const script = returnPage.match(/<script>([\s\S]*?)<\/script>/)[1];
    const button = {hidden: false, addEventListener: (event, callback) => { button.click = callback; }};
    const signIn = {hidden: true};
    const status = element();
    const calls = [];
    const replaced = [];
    let resolveRequest;
    vm.runInNewContext(script, {
        URLSearchParams,
        location: {search: "?session_id=cs_test_Synthetic", pathname: "/payment-success"},
        history: {replaceState: (...args) => replaced.push(args)},
        document: {getElementById: (id) => ({
            "confirm-payment": button, "payment-sign-in": signIn, "payment-status": status,
        })[id]},
        fetch: (route, options) => {
            calls.push({route, options});
            return new Promise((resolve) => { resolveRequest = resolve; });
        },
    });
    assert.deepEqual(replaced, [[null, "", "/payment-success"]]);
    assert.equal(calls.length, 1);
    await button.click();
    assert.equal(calls.length, 1);
    resolveRequest({status: 401, ok: false});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(signIn.hidden, false);
    assert.match(status.textContent, /retry confirmation here/);
    assert.equal(calls.length, 1);
    const retry = button.click();
    resolveRequest({ok: true,json: async () => ({status:"fulfilled"})});
    await retry;
    assert.equal(button.hidden, true);
    assert.equal(signIn.hidden, true);
    assert.equal(calls.length, 2);
    assert.equal(calls[1].options.credentials, "same-origin");
});
