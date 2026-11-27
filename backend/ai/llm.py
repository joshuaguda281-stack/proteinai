"""One place that calls the model and turns failures into HTTP errors."""
import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.integrations import bedrock as bedrock_integration
from backend.integrations.bedrock import bedrock_http_error

logger = logging.getLogger("proteinai")


async def call_model(content, system_text: str, max_tokens: int):
    try:
        # The Bedrock call blocks, so it runs in a worker thread to keep the server responsive.
        return await run_in_threadpool(bedrock_integration.call_bedrock, content, system_text, max_tokens)
    except ClientError as exc:
        raise bedrock_http_error(exc)
    except BotoCoreError:
        logger.exception("AWS SDK error")
        raise HTTPException(status_code=502, detail="Could not reach Amazon Bedrock. Please try again.")
