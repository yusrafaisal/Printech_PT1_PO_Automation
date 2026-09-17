"""
parsers/mezan.py
Layer 2 (Parsing) - extracts structured order data from Mezan Tea (Pvt) Ltd
Purchase Order images (JPEG, JPG, PNG).

Since Mezan sends POs as images (not PDFs), this parser uses Azure OpenAI
GPT-4o vision to extract structured data.

Environment variables required (set on RDP server):
    AZURE_OPENAI_ENDPOINT    e.g. https://your-resource.openai.azure.com/
    AZURE_OPENAI_API_KEY     your Azure OpenAI API key
    AZURE_OPENAI_DEPLOYMENT  your GPT-4o deployment name

Supported input formats: .jpg, .jpeg, .png

Standalone test:
    python parsers/mezan.py "PO_Inbox/To Do/MEZAN TEA/Registered/<file>.jpg"
"""

import base64
import json
import os
import re
import sys
from datetime import date

# load .env file if present (for local development)
try:
    from dotenv import load_dotenv
    import sys as _sys, os as _os
    if getattr(_sys, 'frozen', False):
        _env_path = _os.path.join(_os.path.dirname(_sys.executable), '.env')
    else:
        _env_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '.env')
    load_dotenv(_env_path)
except ImportError:
    pass  # dotenv not installed — env vars must be set manually


class MezanParseError(Exception):
    pass


def _encode_image(image_path: str) -> tuple[str, str]:
    """Base64-encode the image and return (b64_string, media_type)."""
    ext = os.path.splitext(image_path)[1].lower()
    media_type_map = {
        ".jpg":  "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png":  "image/png",
    }
    media_type = media_type_map.get(ext, "image/jpeg")
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return b64, media_type


def _call_gpt4o(image_path: str) -> dict:
    """Send image to Azure GPT-4o and return parsed JSON dict."""
    try:
        from openai import AzureOpenAI
    except ImportError:
        raise MezanParseError(
            "openai package not installed. Run: C:\\Python311\\python.exe -m pip install openai"
        )

    endpoint   = os.environ.get("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    api_key    = os.environ.get("AZURE_OPENAI_API_KEY", "")
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "")

    if not endpoint or not api_key or not deployment:
        raise MezanParseError(
            "Missing Azure OpenAI environment variables. "
            "Set AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT."
        )

    client = AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version="2024-02-01",
    )

    b64, media_type = _encode_image(image_path)

    prompt = """You are extracting data from a Purchase Order image. 
Return ONLY a valid JSON object with no explanation, no markdown, no backticks.

Extract:
{
  "po_number": "order number as string",
  "po_date": "DD/MM/YYYY format, convert from any format found",
  "items": [
    {
      "client_code": "item code exactly as shown",
      "description": "item description",
      "quantity": number,
      "unit": "KG or PC (NOS/EA/PCS = PC)",
      "rate": number
    }
  ]
}

Rules:
- po_number: just the number, no labels
- po_date: convert any date format to DD/MM/YYYY
- quantity and rate: plain numbers, no commas
- unit: if UOM is NOS, EA, PCS, PC → use "PC"; if KG, KGS → use "KG"
- If a field is missing or unclear, use "" for strings and 0 for numbers
- Return only the JSON, nothing else"""

    response = client.chat.completions.create(
        model=deployment,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{media_type};base64,{b64}",
                            "detail": "high",
                        },
                    },
                ],
            }
        ],
        max_tokens=1000,
        temperature=0,
    )

    raw = response.choices[0].message.content.strip()
    # strip markdown fences if model adds them despite instructions
    raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise MezanParseError(f"GPT-4o returned invalid JSON: {e}\nRaw response:\n{raw}")


def parse(image_path: str) -> list[dict]:
    """
    Parse a Mezan Tea PO image and return a list of line item dicts.

    Returns:
        list of dicts with keys:
            po_number, po_date, client_code, description,
            quantity_value, delivery_date, rate_value, unit,
            remarks, location

    Raises:
        MezanParseError on any parsing failure.
    """
    ext = os.path.splitext(image_path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png"):
        raise MezanParseError(f"Unsupported file format: {ext}. Expected .jpg, .jpeg, or .png")

    data = _call_gpt4o(image_path)

    po_number = str(data.get("po_number", "")).strip()
    po_date   = str(data.get("po_date", "")).strip()
    raw_items = data.get("items", [])

    if not raw_items:
        raise MezanParseError("GPT-4o returned no line items.")

    today = date.today().strftime("%d/%m/%Y")
    if not po_date:
        po_date = today

    items = []
    for item in raw_items:
        client_code = str(item.get("client_code", "")).strip()
        description = str(item.get("description", "")).strip()
        unit_raw    = str(item.get("unit", "PC")).strip().upper()
        unit        = "KG" if unit_raw in ("KG", "KGS") else "PC"

        try:
            quantity_value = float(str(item.get("quantity", 0)).replace(",", ""))
        except Exception:
            quantity_value = 0.0

        try:
            rate_value = float(str(item.get("rate", 0)).replace(",", ""))
        except Exception:
            rate_value = 0.0

        if not client_code and not description:
            continue  # skip empty rows

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    client_code,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  "",
            "rate_value":     rate_value,
            "unit":           unit,
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise MezanParseError("No valid line items extracted from image.")

    return items


if __name__ == "__main__":
    import json as _json
    path = sys.argv[1] if len(sys.argv) > 1 else "mezan.jpg"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(_json.dumps(results, indent=2))
    except MezanParseError as e:
        print(f"PARSE ERROR: {e}")