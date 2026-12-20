import logging
import json
import os
import time
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from uuid import uuid4

import gradio as gr
import stripe
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from credits_manager import Credits, intent
from src.contracts import MEDIA, AIResponseEnvelope, VERSION, clean
from src.crew import NourishBotAnalysisCrew, NourishBotRecipeCrew, terminal, validated_output
from contextlib import ExitStack
from src.execution import Execution, capacity
from src.providers import Failure
from ui.structured import MESSAGES, render
from api_security import RequestLimits, limited_body, json_body, no_query
from checkout import Checkout
from database.session import DatabaseUnavailable, database_lifespan
from server_auth import ClerkVerifier, Principal, authenticated_user
from ui import (
    get_css, get_head, get_header_html, get_home_html, get_payment_html, read_ui_file,
)

load_dotenv()
logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
IMAGE_LIMIT = 5 * 1024 * 1024
IMAGE_TYPES = {"JPEG", "PNG", "WEBP"}
PUBLIC_GRADIO_ROUTES = {
    "/",
    "/favicon.ico", "/config", "/config/", "/theme.css", "/manifest.json",
    "/gradio_api/theme.css", "/gradio_api/robots.txt",
    "/gradio_api/pwa_icon", "/gradio_api/app_id",
}
clerk_publishable_key = os.getenv("CLERK_PUBLISHABLE_KEY", "")
sandbox_enabled = (
    os.getenv("APP_ISOLATED_MODE") == "true"
    and clerk_publishable_key.startswith("pk_test_")
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=database_lifespan)
app.state.clerk = ClerkVerifier.from_environment()
app.state.credit_issuer = os.getenv("CREDIT_STATE_ISSUER", "")
app.state.checkout = Checkout(sandbox_enabled and app.state.credit_issuer == app.state.clerk.issuer)
app.state.sandbox_enabled = sandbox_enabled
app.state.limits = RequestLimits()
app.state.slots = BoundedSemaphore(2)


@app.middleware("http")
async def security_headers(request, call_next):
    path = request.url.path
    private = path.startswith("/api/") or path.rstrip("/") in {
        "/create-checkout-session", "/payment-success"
    }
    request_id = uuid4().hex if private else None
    try:
        if private:
            address = request.client.host if request.client else "unknown"
            request.app.state.limits.check("ingress", address, 240)
        response = await call_next(request)
    except HTTPException as error:
        response = JSONResponse({"error": error.detail}, status_code=error.status_code, headers=error.headers)
    except Exception:
        if not private:
            raise
        response = JSONResponse({"error": "The request could not be completed."}, status_code=500)
    if private:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Request-ID"] = request_id
        if response.status_code >= 500:
            logger.warning("Protected request failed: request_id=%s status=%s", request_id, response.status_code)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(HTTPException)
async def controlled_error(request, error):
    return JSONResponse({"error": error.detail}, status_code=error.status_code, headers=error.headers)


@app.exception_handler(stripe.StripeError)
async def stripe_error(request, error):
    return JSONResponse({"error": "The payment service is temporarily unavailable."}, status_code=502)


@app.exception_handler(DatabaseUnavailable)
async def database_error(request, error):
    return JSONResponse({"error": str(error)}, status_code=503)


def require_credit_issuer(request):
    if request.app.state.credit_issuer != request.app.state.clerk.issuer:
        raise HTTPException(503, "Credits are currently unavailable.")


def require_sandbox(request):
    require_credit_issuer(request)
    if not request.app.state.sandbox_enabled:
        raise HTTPException(503, "This operation is currently unavailable.")


@app.get("/api/credits")
def api_get_credits(request: Request, owner: Principal = Depends(authenticated_user)):
    no_query(request)
    require_credit_issuer(request)
    return {"credits": Credits(request.app, owner).balance()}


@app.post("/api/credits/initialize")
async def api_initialize_credits(request: Request, owner: Principal = Depends(authenticated_user)):
    no_query(request)
    require_sandbox(request)
    await json_body(request, set())
    await run_in_threadpool(require_current_session, request.app, request.cookies.get("__session"), owner)
    return {"credits": await run_in_threadpool(Credits(request.app, owner).initialize)}


@app.get("/api/payment-history")
def api_payment_history(request: Request, owner: Principal = Depends(authenticated_user)):
    no_query(request)
    request.app.state.limits.check("history", owner.subject, 12)
    require_credit_issuer(request)
    return {"history": Credits(request.app, owner).history(payments=True)}


@app.get("/create-checkout-session")
def retired_checkout():
    raise HTTPException(405, "Open the payment dashboard to purchase credits.", headers={"Allow": "POST"})


@app.post("/create-checkout-session")
async def create_checkout_session(request: Request, owner: Principal = Depends(authenticated_user)):
    no_query(request)
    request.app.state.limits.check("checkout", owner.subject, 4)
    payload = await json_body(request, {"plan"})
    await run_in_threadpool(require_current_session, request.app, request.cookies.get("__session"), owner)
    require_sandbox(request)
    if request.app.state.fulfillment is None:
        raise HTTPException(503, "Checkout unavailable.")
    url = await run_in_threadpool(request.app.state.checkout.create, payload["plan"], Credits(request.app, owner), intent(request))
    return {"url": url}


@app.get("/payment-success")
def payment_success(request: Request):
    content = read_ui_file("success.html")
    if request.app.state.checkout.enabled:
        content = content.replace('id="confirm-payment" hidden', 'id="confirm-payment"')
    return HTMLResponse(content)


@app.post("/api/payment-return/confirm")
async def confirm_payment(request: Request, owner: Principal = Depends(authenticated_user)):
    no_query(request)
    request.app.state.limits.check("confirmation", owner.subject, 8)
    require_sandbox(request)
    payload = await json_body(request, {"session_id"})
    return await run_in_threadpool(Credits(request.app, owner).status, payload["session_id"])


@app.post("/api/stripe/webhook")
async def stripe_webhook(request: Request):
    no_query(request)
    require_sandbox(request)
    raw = await limited_body(request, 262144)
    await run_in_threadpool(request.app.state.checkout.webhook, request.app.state.fulfillment,
                            raw, request.headers.get("stripe-signature", ""))
    return {"received": True}


@app.get("/ui/secure_browser.js")
def browser_script():
    return FileResponse(ROOT / "ui" / "secure_browser.js", media_type="text/javascript")


@app.get("/examples/{example}")
def public_example(example: str):
    if example not in {"food-1.jpg", "food-2.jpg", "food-3.jpg", "food-4.jpg"}:
        raise HTTPException(404, "Example not found.")
    return FileResponse(ROOT / "examples" / example, media_type="image/jpeg")


def require_current_session(application, token, owner):
    if owner.expires_at <= int(time.time()) or application.state.clerk.verify(token) != owner:
        raise HTTPException(401, "Your session expired. Sign in again.")


AI_STATUS = {"PROVIDER_ERROR":503, "RATE_LIMITED":429, "INVALID_OUTPUT":502, "TIMEOUT":504, "INTERNAL_ERROR":500}
SETTLEMENT = {"TIMEOUT":"timeout", "INVALID_OUTPUT":"invalid", "PROVIDER_ERROR":"failed",
              "RATE_LIMITED":"failed", "INTERNAL_ERROR":"failed", "REFUSAL":"failed"}


def analyze_food(application, image_bytes, restrictions, workflow, token, owner, ref):
    """Private execution path. The HTTP bridge is its only application caller."""
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if (
                image.format not in IMAGE_TYPES or max(image.size) > 4096
                or image.width * image.height > 12_000_000 or getattr(image, "is_animated", False)
            ):
                raise ValueError("Unsupported image")
            pixels = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "Choose a valid JPEG, PNG or WebP image within the size limits.") from None

    with TemporaryDirectory(prefix="nutrition-coach-") as directory:
        path = Path(directory) / "food.jpg"
        pixels.save(path)
        # Repeat verification before spending in case admission waited for a worker.
        require_current_session(application, token, owner)
        try:
            execution = Execution(workflow, bool(restrictions.strip()))
        except (Failure, ValueError):
            raise HTTPException(503, "Analysis configuration unavailable. No credit used.") from None
        with ExitStack() as stack:
            try:
                execution.submit = stack.enter_context(capacity())
            except Failure:
                raise HTTPException(503, "Analysis capacity unavailable. No credit used.") from None
            credits = Credits(application, owner)
            fence = credits.reserve(ref, workflow, image_bytes, restrictions)
            try:
                require_current_session(application, token, owner)
                if execution.clock() >= execution.deadline:
                    raise HTTPException(503, "Analysis timed out before execution. No credit used.")
            except BaseException:
                credits.release(ref, fence)
                raise
            if not credits.capture(ref, fence):
                raise HTTPException(409, "Reservation is no longer active.")
            outcome = "cancelled"
            try:
                classes = getattr(application.state, "workflow_classes",
                                  {"analysis": NourishBotAnalysisCrew, "recipe": NourishBotRecipeCrew})
                runner = classes[workflow](image_data=str(path), execution=execution, operation_id=ref,
                                           dietary_restrictions=restrictions)
                output = runner.crew().kickoff(inputs={
                    "uploaded_image": str(path), "dietary_restrictions": restrictions, "workflow_type": workflow,
                })
                result = validated_output(output)
                if result.outcome == "INVALID_INPUT":
                    # Only preflight may report a no-charge input error.
                    raise Failure("protocol")
                if (result.workflow, result.operation_id, result.trace) != (workflow, ref, execution.trace):
                    raise Failure("protocol")
                if execution.clock() >= execution.deadline:
                    raise Failure("timeout")
            except Failure as error:
                result = terminal(execution, ref, error.outcome)
            except TimeoutError:
                result = terminal(execution, ref, "TIMEOUT")
            except (ValueError, TypeError):
                result = terminal(execution, ref, "INVALID_OUTPUT")
            except Exception:
                result = terminal(execution, ref, "INTERNAL_ERROR")
            except BaseException:
                credits.operate(outcome, ref, fence=fence)
                raise
            outcome = SETTLEMENT.get(result.outcome, "success")
            try:
                confirmed = credits.operate(outcome, ref, fence=fence)
            except Exception:
                confirmed = None
            if confirmed != outcome:
                logger.error("ai_reconciliation trace=%s expected=%s settlement=unconfirmed",
                             execution.trace, outcome)
                raise HTTPException(503, "One credit used. Result status is unconfirmed. Check your balance before retrying.") from None
            logger.info("ai_terminal %s", json.dumps({
                "trace": str(execution.trace), "workflow": workflow, "schema_version": result.schema_version,
                "outcome": result.outcome, "settlement": outcome, "retries": execution.retries,
                "fallback": execution.fallbacks, "duration_ms": int((time.monotonic()-execution.start)*1000)
            }))
            return result


@app.post("/api/analyze")
async def submit_analysis(request: Request, owner: Principal = Depends(authenticated_user)):
    from base64 import b64decode
    from binascii import Error

    no_query(request)
    require_sandbox(request)
    accept = request.headers.get("accept","").split(";")[0].strip()
    if "vnd.nutrition-coach.ai." in accept and accept != MEDIA:
        raise HTTPException(406, "Unsupported AI response version.")
    request.app.state.limits.check("analysis", owner.subject, 8)
    if not request.app.state.slots.acquire(blocking=False):
        raise HTTPException(429, "The nutrition coach is busy. Try again shortly.", headers={"Retry-After": "10"})
    ref = None
    workflow = None
    try:
        payload = await json_body(request, {"image", "dietary_restrictions", "workflow"}, maximum=7_000_000)
        workflow = payload["workflow"]
        restrictions = payload["dietary_restrictions"]
        if not isinstance(workflow, str) or workflow not in {"recipe", "analysis"}:
            raise HTTPException(400, "Choose a valid workflow.")
        if not isinstance(restrictions, str) or len(restrictions) > 500:
            raise HTTPException(400, "Dietary preferences may contain up to 500 characters.")
        ref = intent(request)
        try:
            if restrictions.strip():
                clean(restrictions)
            image = b64decode(payload["image"], validate=True)
        except (Error, ValueError, TypeError):
            raise HTTPException(422, "Choose a valid image.") from None
        if not image or len(image) > IMAGE_LIMIT:
            raise HTTPException(413, "Choose an image no larger than 5 MB.")
        result = await run_in_threadpool(
            analyze_food, request.app, image, restrictions, workflow, request.cookies.get("__session"), owner, ref
        )
        if accept == MEDIA:
            return JSONResponse(result.model_dump(mode="json"), media_type=MEDIA,
                                status_code=AI_STATUS.get(result.outcome,200), headers={"Vary":"Accept"})
        if result.outcome in AI_STATUS:
            return JSONResponse({"error": MESSAGES[result.outcome]+" One credit used."},
                                status_code=502, headers={"Vary":"Accept","X-AI-Terminal":"true"})
        return JSONResponse({"html": render(result)}, headers={"Vary":"Accept"})
    except HTTPException as error:
        if accept == MEDIA and ref is not None and error.status_code in (400,413,422):
            invalid = AIResponseEnvelope(schema_version=VERSION,operation_id=ref,trace=uuid4(),
                workflow=workflow,outcome="INVALID_INPUT",data=None,candidates=[],warnings=[],clarification=None)
            return JSONResponse(invalid.model_dump(mode="json"),media_type=MEDIA,
                                status_code=error.status_code,headers={"Vary":"Accept"})
        raise
    finally:
        request.app.state.slots.release()


with gr.Blocks(title="AI Saad • Smart Nutrition Coach") as demo:
    gr.HTML(get_header_html())
    with gr.Tabs():
        with gr.Tab("🏠 Home"):
            gr.HTML(get_home_html())
        with gr.Tab("🥗 Nutrition Coach"):
            gr.HTML(read_ui_file("coach.html"))
        with gr.Tab("💳 Payment Dashboard"):
            gr.HTML(get_payment_html())

app = gr.mount_gradio_app(
    app,
    demo,
    path="/",
    theme=gr.themes.Soft(primary_hue="emerald", neutral_hue="slate"),
    css=get_css(),
    head=get_head(clerk_publishable_key, clerk_publishable_key.startswith(("pk_test_", "pk_live_"))),
    enable_monitoring=False,
    app_kwargs={"docs_url": None, "redoc_url": None, "openapi_url": None},
)
# Expose only the static Gradio shell. The bridge owns every private operation.
@app.routes[-1].app.middleware("http")
async def public_gradio_shell(request, call_next):
    path = request.url.path
    asset = path.startswith(("/assets/", "/static/", "/svelte/", "/gradio_api/pwa_icon/"))
    if request.method not in {"GET", "HEAD"} or not (path in PUBLIC_GRADIO_ROUTES or asset):
        return JSONResponse({"error": "Not found."}, status_code=404)
    return await call_next(request)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "5000")), access_log=False)
