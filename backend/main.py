from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from botocore.exceptions import ClientError, BotoCoreError
from PIL import Image, UnidentifiedImageError
from io import BytesIO
import json
import logging
import os

import boto3
from botocore.config import Config
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("proteinai")

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_SIDE = 2048
ALLOWED_FORMATS = {"JPEG": "jpeg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}

app = FastAPI(
    title="ProteinAI API",
    description="AI-assisted alternative protein identification, visual quality screening and farmer guidance.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

bedrock = boto3.client(
    "bedrock-runtime",
    region_name=AWS_REGION,
    config=Config(connect_timeout=10, read_timeout=180, retries={"max_attempts": 2}),
)


def prepare_image(raw: bytes):
    """Validate, normalize and resize an uploaded image before sending it to Bedrock."""
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large. Please upload an image under 8 MB.")

    try:
        image = Image.open(BytesIO(raw))
        image.verify()
        image = Image.open(BytesIO(raw))
        image.seek(0)  # Use the first frame for animated formats.
        original_format = (image.format or "").upper()
        if original_format not in ALLOWED_FORMATS:
            raise HTTPException(status_code=415, detail="Use a JPEG, PNG, WebP or GIF image.")
        image = image.convert("RGB")
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        output = BytesIO()
        image.save(output, format="JPEG", quality=88, optimize=True)
        data = output.getvalue()
        if len(data) > 3_700_000:
            output = BytesIO()
            image.save(output, format="JPEG", quality=75, optimize=True)
            data = output.getvalue()
        return data, "jpeg"
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=400, detail="The file could not be read as a valid image.")


VISION_SYSTEM = """
You are ProteinAI Vision, an agricultural and alternative-protein visual screening assistant
supporting farmers, researchers, food innovators and communities in Africa.

Analyze only what is visible in the supplied photograph and the user's context.
Never claim that a pathogen, disease, toxin, contamination, or food-safety status is confirmed
from an image alone. Distinguish (1) visible observations, (2) possible explanations, and
(3) what would require laboratory or expert confirmation. Do not invent species-level identity
when the image is insufficient. If the subject is not an alternative protein or cannot be
identified, say so clearly.

Return ONLY valid JSON, no markdown fences, using exactly this structure:
{
  "identification": {
    "common_name": "string",
    "scientific_name": "string or Unknown",
    "protein_category": "string",
    "confidence": "Low | Medium | High",
    "reasoning": "short explanation"
  },
  "visible_observations": ["string"],
  "potential_issues": [
    {
      "issue": "string",
      "concern_level": "Low | Moderate | High | Unclear",
      "visual_evidence": "what is visible, not an assumed cause",
      "possible_explanations": ["string"],
      "confidence": "Low | Medium | High",
      "recommended_action": "practical next step"
    }
  ],
  "overall_assessment": "string",
  "immediate_actions": ["string"],
  "prevention_and_good_practice": ["string"],
  "expert_or_lab_confirmation": "what should be checked and when",
  "limitations": "state that visual screening is not a confirmed diagnosis"
}

If no abnormality is visible, return an empty potential_issues array and say that absence of visible signs
does not prove the sample is safe. Use clear, practical language. Avoid panic and avoid unsafe handling advice.
"""


def call_bedrock(content, system_text=VISION_SYSTEM, max_tokens=1600):
    response = bedrock.converse(
        modelId=BEDROCK_MODEL_ID,
        system=[{"text": system_text}],
        messages=[{"role": "user", "content": content}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.2, "topP": 0.85},
    )
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    return "\n".join(block["text"] for block in blocks if "text" in block).strip()


def parse_json_response(text):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                pass
    return {"raw_analysis": text}


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(FRONTEND_DIST / "index.html")

app.mount(
    "/assets",
    StaticFiles(directory=FRONTEND_DIST / "assets"),
    name="assets"
)

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "ProteinAI API",
        "region": AWS_REGION,
        "model": BEDROCK_MODEL_ID,
    }


@app.post("/api/analyze-image")
async def analyze_image(
    image: UploadFile = File(...),
    protein_context: str = Form(default=""),
    location_context: str = Form(default=""),
):
    raw = await image.read()
    image_bytes, image_format = prepare_image(raw)

    context = (
        f"User's protein/source context: {protein_context or 'Not provided'}.\n"
        f"Location or production context: {location_context or 'Not provided'}.\n"
        "Identify the visible sample and screen for visible signs of disease, pest damage, "
        "mould-like growth, spoilage or physical damage. Do not overstate certainty."
    )
    content = [
        {"text": context},
        {"image": {"format": image_format, "source": {"bytes": image_bytes}}},
    ]

    try:
        answer = call_bedrock(content)
        return JSONResponse({
            "success": True,
            "model": BEDROCK_MODEL_ID,
            "analysis": parse_json_response(answer),
        })
    except ClientError as exc:
        error = exc.response.get("Error", {})
        code = error.get("Code", "AWSServiceError")
        message = error.get("Message", "Amazon Bedrock request failed.")
        logger.exception("Bedrock request failed: %s", code)
        if code in {"AccessDeniedException", "UnauthorizedException"}:
            detail = (
                "The workshop role does not currently have permission to invoke this Bedrock model. "
                "Ask the workshop facilitator to enable Bedrock model invocation for the role."
            )
            raise HTTPException(status_code=403, detail=detail)
        if code in {"ResourceNotFoundException", "ValidationException"}:
            raise HTTPException(status_code=400, detail=f"Bedrock model/profile configuration error: {message}")
        raise HTTPException(status_code=502, detail=f"Bedrock returned {code}: {message}")
    except BotoCoreError:
        logger.exception("AWS SDK error")
        raise HTTPException(status_code=502, detail="Could not reach Amazon Bedrock. Check the workshop connection and try again.")


@app.post("/api/farmer-guidance")
async def farmer_guidance(
    question: str = Form(...),
    protein_type: str = Form(default=""),
    location: str = Form(default=""),
    production_stage: str = Form(default=""),
):
    if len(question.strip()) < 5:
        raise HTTPException(status_code=400, detail="Please enter a more specific question.")
    prompt = f"""
Give practical, context-aware guidance for an African alternative-protein farmer or producer.
Protein/source: {protein_type or 'Not specified'}
Location: {location or 'Not specified'}
Production stage: {production_stage or 'Not specified'}
Question: {question}

Structure the answer with:
1. Direct answer
2. Step-by-step actions
3. Inputs or conditions needed
4. Common mistakes and risks
5. When to consult an extension officer, veterinarian, food scientist or laboratory

Do not fabricate local regulations, product labels, prices, or guaranteed yields. State assumptions.
Use accessible language and metric units. Keep the response useful and specific.
"""
    system = (
        "You are ProteinAI Farmer Guide, an evidence-conscious alternative protein production "
        "assistant for Africa. Be practical, safe and honest about uncertainty. Never recommend "
        "consuming visibly spoiled or potentially contaminated material."
    )
    try:
        answer = call_bedrock([{"text": prompt}], system_text=system, max_tokens=1300)
        return {"success": True, "guidance": answer, "model": BEDROCK_MODEL_ID}
    except ClientError as exc:
        error = exc.response.get("Error", {})
        if error.get("Code") in {"AccessDeniedException", "UnauthorizedException"}:
            raise HTTPException(status_code=403, detail="The workshop role lacks permission to invoke this Bedrock model.")
        raise HTTPException(status_code=502, detail=f"Bedrock error: {error.get('Message', 'Request failed')}")
    except BotoCoreError:
        logger.exception("AWS SDK error")
        raise HTTPException(status_code=502, detail="Could not reach Amazon Bedrock. Please try again.")
