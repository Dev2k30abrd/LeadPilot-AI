import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(override=True)

from app.qualification import qualify

result, model, version = qualify(
    "Test Lead",
    "test@example.com",
    None,
    "Demo Company",
    "I am the founder. We need an AI chatbot for our website. "
    "Budget is INR 50000 and we need it in 30 days."
)

print("Provider:", model)
print("Prompt version:", version)
print("Qualification:")
print(result.model_dump_json(indent=2))