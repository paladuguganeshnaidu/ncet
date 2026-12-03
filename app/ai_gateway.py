"""Server-side AI gateway for NVIDIA NIM and explicitly configured legacy providers.

Provider URLs are fixed server constants. Uploaded document text is untrusted data;
an unavailable model or malformed response must never become a fabricated pass.
"""
import json
import logging
import os
import re
import time
from dataclasses import dataclass

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from .database import IntegrationSetting

NVIDIA_URL = 'https://integrate.api.nvidia.com/v1/chat/completions'
NVIDIA_DEFAULT_MODEL = 'nvidia/nemotron-3-super-120b-a12b'
NVIDIA_ULTRA_MODEL = 'nvidia/nemotron-3-ultra-550b-a55b'
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Provider:
    name: str
    model: str
    url: str
    key: str


def _decrypt(setting, master):
    if not setting or not master:
        return None
    try:
        return Fernet(master.encode()).decrypt(setting.encrypted_value.encode()).decode()
    except (ValueError, InvalidToken):
        return None


def select_provider(db: Session) -> Provider | None:
    """NVIDIA takes priority; never switch provider after an API error.

    Existing DeepSeek and OpenRouter credentials remain usable only when NVIDIA
    is not configured, preventing a surprise migration outage for current users.
    """
    master = os.getenv('SETTINGS_ENCRYPTION_KEY')
    nvidia = _decrypt(db.get(IntegrationSetting, 'nvidia_key'), master) or os.getenv('NVIDIA_API_KEY')
    if nvidia:
        return Provider('NVIDIA NIM', os.getenv('NVIDIA_MODEL') or NVIDIA_DEFAULT_MODEL,
                        NVIDIA_URL, nvidia)
    direct = _decrypt(db.get(IntegrationSetting, 'deepseek_key'), master) or os.getenv('DEEPSEEK_API_KEY')
    if direct:
        return Provider('DeepSeek', os.getenv('DEEPSEEK_MODEL', 'deepseek-flash'),
                        'https://api.deepseek.com/chat/completions', direct)
    router = _decrypt(db.get(IntegrationSetting, 'openrouter_key'), master) or os.getenv('OPENROUTER_API_KEY')
    if router:
        return Provider('OpenRouter · DeepSeek',
                        os.getenv('OPENROUTER_DEEPSEEK_MODEL', 'deepseek/deepseek-v3.2'),
                        'https://openrouter.ai/api/v1/chat/completions', router)
    return None


def review_json(provider: Provider, system: str, payload: dict, *, max_tokens: int = 2200):
    """Request strict JSON text; independently parse and validate the result.

    NVIDIA's catalog models differ in their support for response_format, so
    avoid sending that optional argument to NVIDIA NIM.
    """
    body = {
        'model': provider.model,
        'max_tokens': max_tokens,
        'temperature': 0,
        'stream': False,
        'messages': [
            {'role': 'system', 'content': system + ' Respond using only one valid JSON object.'},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)},
        ],
    }
    if provider.url == NVIDIA_URL and provider.model == NVIDIA_DEFAULT_MODEL:
        # The hosted Nemotron API defaults to streaming and extended reasoning.
        # Explicit non-streaming, no-reasoning mode fits our bounded JSON parser.
        body.update(temperature=1.0, top_p=0.95, reasoning_effort='none')
    if provider.url == NVIDIA_URL and provider.model == NVIDIA_ULTRA_MODEL:
        # NVIDIA documents thinking via chat_template_kwargs. The model does not
        # advertise structured output, so parse its JSON locally as usual.
        body.update(temperature=1.0, top_p=0.95, chat_template_kwargs={'enable_thinking': True})
        body['max_tokens'] = max(16384, max_tokens)
    if provider.url == NVIDIA_URL and provider.model.startswith('nvidia/nemotron-3.5-'):
        # Nemotron 3.5 thinking consumes the bounded JSON answer budget by default.
        # Use its documented chat template option for a direct structured answer.
        body.update(temperature=1.0, top_p=0.95,
                    chat_template_kwargs={'enable_thinking': False},
                    response_format={'type': 'json_object'})
    if provider.url != NVIDIA_URL:
        body['response_format'] = {'type': 'json_object'}
    headers = {'Authorization': 'Bearer ' + provider.key, 'Content-Type': 'application/json'}
    with httpx.Client(timeout=httpx.Timeout(180.0 if provider.model == NVIDIA_ULTRA_MODEL else 95.0, connect=12.0),
                      follow_redirects=False) as client:
        for attempt in range(2):
            try:
                response = client.post(provider.url, headers=headers, json=body)
                if response.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1)
                    continue
                # Some hosted revisions expose the model before JSON mode. Retry
                # on the same provider, with strict prompting and local validation.
                if response.status_code == 422 and 'response_format' in body and attempt == 0:
                    body.pop('response_format')
                    continue
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    logger.warning('AI gateway rejected request: provider=%s model=%s status=%s',
                                   provider.name, provider.model, exc.response.status_code)
                    raise
            except httpx.TransportError:
                if attempt:
                    raise
                time.sleep(1)
                continue
            choices = response.json().get('choices', [])
            if not choices or not isinstance(choices[0], dict):
                raise ValueError('AI response has no completion choice.')
            choice = choices[0]
            message = choice.get('message') or {}
            raw = message.get('content') if isinstance(message, dict) else None
            if isinstance(raw, list):
                raw = ''.join(chunk.get('text', '') for chunk in raw if isinstance(chunk, dict))
            reason = 'truncated' if choice.get('finish_reason') == 'length' else 'invalid_json'
            try:
                if choice.get('finish_reason') == 'length':
                    raise ValueError('AI response exceeded its output budget.')
                if not isinstance(raw, str):
                    raise ValueError('AI response was not JSON text.')
                content = raw.strip()
                if content.startswith(chr(96) * 3):
                    content = re.sub(r'^\x60{3}(?:json)?\s*|\s*\x60{3}$', '', content, flags=re.I).strip()
                if len(content) > 100_000:
                    raise ValueError('AI response is too large.')
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise ValueError('AI response is not a JSON object.')
                return parsed
            except (ValueError, TypeError):
                # Metadata only: no prompt, credentials, reasoning, or source text.
                logger.warning('AI output rejected: provider=%s model=%s reason=%s output_chars=%s budget=%s',
                               provider.name, provider.model, reason,
                               len(raw) if isinstance(raw, str) else 0, body['max_tokens'])
                if attempt:
                    raise
                body['max_tokens'] = min(32768 if provider.model == NVIDIA_ULTRA_MODEL else 8192, max(4096, body['max_tokens'] * 2))
