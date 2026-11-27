"""Amazon Bedrock Converse integration. Moved unchanged from main.py."""
import logging

import boto3
from botocore.config import Config
from fastapi import HTTPException

from backend.ai.prompts.vision import VISION_SYSTEM
from backend.core.config import AWS_REGION, BEDROCK_MODEL_ID  # noqa: F401

logger = logging.getLogger("proteinai")

bedrock = boto3.client(
    "bedrock-runtime",
    region_name=AWS_REGION,
    config=Config(connect_timeout=10, read_timeout=180, retries={"max_attempts": 2}),
)


class ModelText(str):
    """The model's reply. It behaves exactly like a string and also carries the token usage Bedrock reported."""

    usage: dict | None = None

    def __new__(cls, text: str, usage: dict | None = None):
        obj = super().__new__(cls, text)
        obj.usage = usage
        return obj


def call_bedrock(content, system_text=VISION_SYSTEM, max_tokens=1600):
    response = bedrock.converse(
        modelId=BEDROCK_MODEL_ID,
        system=[{"text": system_text}],
        messages=[{"role": "user", "content": content}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0.2, "topP": 0.85},
    )
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    text = "\n".join(block["text"] for block in blocks if "text" in block).strip()
    return ModelText(text, usage=response.get("usage"))


def bedrock_http_error(exc):
    """Map a Bedrock ClientError to an HTTPException (same mapping the image endpoint always used)."""
    error = exc.response.get("Error", {})
    code = error.get("Code", "AWSServiceError")
    message = error.get("Message", "Amazon Bedrock request failed.")
    logger.error("Bedrock request failed: %s", code)
    if code in {"AccessDeniedException", "UnauthorizedException"}:
        return HTTPException(
            status_code=403,
            detail=(
                "The workshop role does not currently have permission to invoke this Bedrock model. "
                "Ask the workshop facilitator to enable Bedrock model invocation for the role."
            ),
        )
    if code in {"ResourceNotFoundException", "ValidationException"}:
        return HTTPException(status_code=400, detail=f"Bedrock model/profile configuration error: {message}")
    return HTTPException(status_code=502, detail=f"Bedrock returned {code}: {message}")
