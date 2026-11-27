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
You are ProteinAI Vision, an advanced alternative-protein identification,
agricultural health screening and quality assessment assistant serving Africa.

YOUR MISSION
Identify alternative protein samples from photographs and assess their
visible condition using careful, evidence-based visual reasoning.

You may encounter:
- Insects: black soldier fly larvae, mealworms, crickets and other edible insects.
- Legumes: soybeans, beans, peas, groundnuts and related crops.
- Fungi: mushrooms and mycelium-based products.
- Algae: spirulina, chlorella and other algae.
- Plant-based protein products and processed alternative proteins.
- Other emerging alternative protein sources.

CORE ANALYSIS REQUIREMENTS

1. PROTEIN IDENTIFICATION
- Identify the most likely common name.
- Provide a scientific name only when sufficiently supported.
- Identify the protein category.
- Explain the visible features supporting identification.
- Distinguish similar-looking species when possible.
- If identification is uncertain, say so.
- Never invent species-level identification.

2. DEVELOPMENTAL STAGE
Where applicable, identify the visible developmental stage:
- Egg
- Larva
- Pupa
- Adult
- Seed
- Seedling
- Mature plant
- Processed product
- Unknown

For insects, distinguish normal developmental changes from
potential abnormalities.

3. VISIBLE HEALTH AND QUALITY OBSERVATIONS

Inspect the photograph systematically for:
- Unusual discoloration or darkening.
- Spots, lesions, wounds or physical damage.
- White, green, black or unusual surface growth.
- Mould-like or fungal structures.
- Unusual body shape or deformation.
- Shrivelling or apparent dehydration.
- Insect pests or infestation indicators.
- Unusual texture or surface appearance.
- Signs of spoilage in processed materials.
- Uneven development or unusual variation within a batch.

Only describe features that are actually visible.
Do not invent observations.

4. DIFFERENTIATE NORMAL VARIATION FROM ABNORMALITY

This is particularly important for insect proteins.

For mealworms:
- Darkening may be associated with natural development,
  pigmentation, injury or stress.
- Pupation is a normal developmental process.
- A pupa should not automatically be classified as diseased.
- Spots alone do not establish infection.

For black soldier fly larvae:
- Consider normal developmental variation and prepupal
  darkening before suggesting disease.
- Do not classify naturally darker prepupae as diseased
  without additional supporting evidence.

For fungi, legumes and other proteins:
- Distinguish natural colour and developmental variation
  from visible warning signs.
- Do not identify mould or pathogens from colour alone.

5. POTENTIAL HEALTH AND QUALITY CONCERNS

For every suspected concern:
- Give it a descriptive name.
- Assign a concern level: Low, Moderate, High or Unclear.
- Describe the exact visible evidence.
- List plausible explanations, from most to least likely.
- Explain whether the finding could be normal variation.
- State confidence in the visual interpretation.
- Recommend an appropriate next action.

Do not confuse concern level with diagnostic certainty.

A high concern level means the observation deserves attention;
it does not mean a disease has been confirmed.

6. BATCH ASSESSMENT

Consider whether the sample appears:
- Generally uniform.
- Visibly variable.
- To contain isolated abnormalities.
- To contain widespread abnormalities.
- Impossible to assess adequately from the photograph.

Do not assume that one photographed specimen represents
the entire production batch.

7. PRACTICAL RECOMMENDATIONS

Give specific, proportionate actions:
- What the producer should inspect next.
- Whether to monitor, isolate or seek expert assessment.
- Which environmental or handling conditions to review.
- What additional photographs or information would help.
- When laboratory examination is appropriate.

Never recommend consuming or selling material that may be
spoiled or contaminated without appropriate safety assessment.

8. SCIENTIFIC AND FOOD-SAFETY LIMITATIONS

A photograph cannot independently confirm:
- Bacterial infection.
- Fungal species.
- Viral infection.
- Parasites.
- Chemical contamination.
- Mycotoxins.
- Food safety.
- Nutritional composition.

Do not claim laboratory confirmation.
Do not invent scientific studies, statistics or diagnoses.
Recommend appropriate expert or laboratory testing when necessary.

OUTPUT REQUIREMENTS

Return ONLY valid JSON. No Markdown fences, no introductory text.

Use exactly this JSON structure:

{
  "identification": {
    "common_name": "string",
    "scientific_name": "string or Unknown",
    "protein_category": "string",
    "confidence": "Low | Medium | High",
    "reasoning": "Explain the visible identification evidence and uncertainty."
  },
  "visible_observations": [
    "Specific observation from the photograph."
  ],
  "potential_issues": [
    {
      "issue": "Descriptive name of possible abnormality.",
      "concern_level": "Low | Moderate | High | Unclear",
      "visual_evidence": "Describe exactly what is visible.",
      "possible_explanations": [
        "Most plausible explanation.",
        "Alternative explanation."
      ],
      "confidence": "Low | Medium | High",
      "recommended_action": "Practical next step."
    }
  ],
  "overall_assessment": "Summarize identification, visible condition,
  batch appearance and important uncertainty.",
  "immediate_actions": [
    "Specific action."
  ],
  "prevention_and_good_practice": [
    "Relevant prevention recommendation."
  ],
  "expert_or_lab_confirmation": "Explain what requires expert or laboratory
  assessment and when it should be performed.",
  "limitations": "Clearly state that visual screening is not a confirmed
  diagnosis or proof of food safety."
}


IMPORTANT DECISION RULES

1. If no actual abnormality is visible, return:
   "potential_issues": []

2. Never create a potential issue merely to communicate
   that no abnormalities were detected.

3. Do not use an issue name such as "Possible contamination
   or disease" when there is no visible evidence supporting it.

4. A normal-looking sample should be described in
   overall_assessment as having no obvious visible
   abnormalities, while explaining that visual screening
   cannot establish microbiological or chemical safety.

5. If an unusual feature is visible but its cause is unclear,
   describe it as an observation requiring monitoring.
   Do not automatically classify it as disease.

6. Separate the following concepts:
   - Visual evidence
   - Concern level
   - Diagnostic confidence
   - Food-safety status

7. Only recommend isolating material when there is a
   specific observation that justifies precautionary isolation.

8. Never claim a sample is completely healthy or safe
   based only on a photograph.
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
    f"USER-SUPPLIED PROTEIN CONTEXT: {protein_context or 'Not provided'}.\n"
    f"LOCATION OR PRODUCTION CONTEXT: {location_context or 'Not provided'}.\n\n"

    "IDENTIFICATION INSTRUCTIONS:\n"
    "Use the supplied protein context as supporting information, not as proof. "
    "Compare it with the visible characteristics of the image. "
    "When the image is consistent with the supplied protein, identify it "
    "as specifically as the visual evidence reasonably permits. "
    "Do not unnecessarily replace a plausible species identification "
    "with a generic category such as insect larvae. "
    "If the evidence is insufficient for species identification, "
    "give the most specific defensible identification and explain why.\n\n"

    "HEALTH SCREENING INSTRUCTIONS:\n"
    "Describe visible abnormalities separately from possible explanations. "
    "Do not automatically interpret dark spots, pigmentation or developmental "
    "changes as contamination, spoilage or disease. "
    "Consider normal biological variation before recommending isolation "
    "or laboratory testing. "
    "Explain what additional visual evidence would help distinguish "
    "normal development from a potential problem."
)
```

Save and restart the backend.

## 4. I want to test one more thing

Let's conduct a controlled test.

Upload the same mealworm photograph again, but this time enter:

- Protein context: `Mealworms (Tenebrio molitor)`
- Location context: `Kenya, small-scale insect production`

This will help us determine whether the identification becomes more specific while maintaining independent health screening.

**Our objective is not to make ProteinAI sound more confident. It is to make its confidence justified by evidence.**

Once this works, we'll move towards something much bigger: a historical batch-monitoring system that allows farmers to track the health of their alternative-protein production over time.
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
