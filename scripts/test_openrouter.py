
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(override=True)

import os
from openai import OpenAI
from app.qualification import _make_prompt

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
    timeout=20.0,
    max_retries=0,
)

primary = os.getenv(
    "OPENROUTER_MODEL",
    "nvidia/nemotron-3.5-lightning:free",
)
fallback = os.getenv(
    "OPENROUTER_FALLBACK_MODEL",
    "nvidia/nemotron-3.5-super-vl:free",
)

prompt = _make_prompt(
    "Test Lead",
    "Demo Company",
    "I am the founder. We need an AI chatbot for our website. "
    "Budget is INR 50000 and we need it in 30 days."
)

tests = [
    ("Primary only", {}),
    ("With NVIDIA fallback", {"extra_body": {"models": [fallback]}}),
]

for label, extra in tests:
    print(f"\n--- {label} ---")

    try:
        response = client.chat.completions.create(
            model=primary,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=1600,
            **extra,
        )

        print("Model:", response.model)
        print("Finish:", response.choices[0].finish_reason)
        print("Content:", repr(response.choices[0].message.content))
        print("Usage:", response.usage)

    except Exception as exc:
        print("Error:", type(exc).__name__, str(exc)[:1000])
