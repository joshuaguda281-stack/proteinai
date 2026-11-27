# ProteinAI MVP — Hack the Fork

A working MVP with:
- React + Vite frontend
- FastAPI backend
- Amazon Bedrock Converse API
- Image-based alternative-protein identification and visual quality screening
- Context-aware farmer guidance

## Architecture

Browser (React) → FastAPI → Boto3 → Amazon Bedrock Runtime (Nova Premier)

The image is validated and resized in the API, then sent as image bytes to Bedrock. This MVP does not persist uploaded images.

## 1. Backend

From the project root, activate the existing virtual environment and install dependencies:

```bash
source .venv/bin/activate
pip install -r backend/requirements.txt
```

Run the API:

```bash
export AWS_REGION=us-east-1
export BEDROCK_MODEL_ID=us.amazon.nova-premier-v1:0
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: http://localhost:8000/docs

## 2. Frontend

Open a second terminal:

```bash
cd ~/proteinai/frontend
npm install
npm run dev -- --host 0.0.0.0
```

Open the forwarded/preview port 5173 in the workshop VS Code environment.

## 3. AWS requirements

The workshop's attached role must be allowed to invoke the selected Bedrock inference profile/model using `bedrock:InvokeModel`. Do not create or paste long-lived AWS access keys. The app uses the workshop's existing AWS credential chain.

Default model:
`us.amazon.nova-premier-v1:0`

The model ID is configurable with `BEDROCK_MODEL_ID`. If the workshop facilitator provides a different approved vision model/profile, set that value in the backend terminal before starting the API.

## 4. API endpoints

- `GET /api/health`
- `POST /api/analyze-image` — multipart fields: `image`, optional `protein_context`, optional `location_context`
- `POST /api/farmer-guidance` — multipart fields: `question`, optional `protein_type`, `location`, `production_stage`

## Important scientific limitation

ProteinAI Vision is a visual screening aid, not a diagnostic laboratory. It can describe visible signs and suggest possible explanations, but a photograph cannot confirm a pathogen, toxin, food safety, or disease. Use expert and laboratory confirmation for consequential decisions. A lack of visible symptoms does not prove a sample is safe.

## Hackathon next steps

1. Add S3 storage only when the product needs image history or datasets, with explicit retention and access controls.
2. Add a reviewed African alternative-protein knowledge base and trusted agricultural sources (do not rely on model memory alone for local disease guidance).
3. Add user accounts and farmer profiles.
4. Evaluate image predictions against labelled, expert-verified samples before presenting disease detection as validated.
5. Add monitoring, rate limits, file retention rules and deployment configuration before public launch.
