"""
parsers/fmfoods.py
Layer 2 (Parsing) - extracts structured order data from FM Foods Purchase
Order images (JPEG, JPG, PNG).

FM Foods sends POs as images. Uses Azure OpenAI GPT-4o vision to extract
structured data.

PDF/image characteristics (confirmed from sample PO S01/18082026):
  - PO has grouped line items under a S.No/Cylinders number
  - Each group can have multiple sub-items (e.g. Mix + Moth under cylinder 1)
  - Each sub-item has its own qty, rate, delivery date
  - No item code in PO — client_code = item description
    (excel_writer will fuzzy-match against Item name column in item_master)
  - Date format: DD-Mon-YYYY (e.g. "26-Aug-2026") -> DD/MM/YYYY
  - UOM: always KG for FM Foods
  - PO date format: "18 August 2026" -> DD/MM/YYYY

Environment variables required:
    AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT

Standalone test:
    python parsers/fmfoods.py "PO_Inbox/To Do/FM FOODS/Registered/<file>.jpg"
"""

import base64
import json
import os
import re
import sys
from datetime import date, datetime

try:
    from dotenv import load_dotenv
    import sys as _sys, os as _os
    if getattr(_sys, 'frozen', False):
        _env_path = _os.path.join(_os.path.dirname(_sys.executable), '.env')
    else:
        _env_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '.env')
    load_dotenv(_env_path)
except ImportError:
    pass


class FMFoodsParseError(Exception):
    pass


def _encode_image(image_path: str) -> tuple:
    ext = os.path.splitext(image_path)[1].lower()
    media_type_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
    media_type = media_type_map.get(ext, "image/jpeg")
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return b64, media_type


def _parse_date(text: str) -> str:
    """Convert any date format to DD/MM/YYYY."""
    text = (text or "").strip()
    if not text:
        return ""
    # DD-Mon-YYYY or DD-Mon-YY
    m = re.match(r"(\d{1,2})[-/\s]([A-Za-z]+)[-/\s](\d{2,4})", text)
    if m:
        months = {"jan":"01","feb":"02","mar":"03","apr":"04","may":"05","jun":"06",
                  "jul":"07","aug":"08","sep":"09","oct":"10","nov":"11","dec":"12"}
        dd = m.group(1).zfill(2)
        mm = months.get(m.group(2).lower()[:3], "")
        yr = m.group(3)
        if len(yr) == 2:
            yr = "20" + yr
        if mm:
            return f"{dd}/{mm}/{yr}"
    # DD/MM/YYYY already
    if re.match(r"\d{2}/\d{2}/\d{4}", text):
        return text
    return text


def _call_gpt4o(image_path: str) -> dict:
    try:
        from openai import AzureOpenAI
    except ImportError:
        raise FMFoodsParseError("openai not installed. Run: pip install openai")

    endpoint   = os.environ.get("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    api_key    = os.environ.get("AZURE_OPENAI_API_KEY", "")
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "")

    if not endpoint or not api_key or not deployment:
        raise FMFoodsParseError(
            "Missing Azure OpenAI env vars: AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT"
        )

    client = AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version="2024-02-01")
    b64, media_type = _encode_image(image_path)

    prompt = """Extract data from this FM Foods Purchase Order image.
Return ONLY valid JSON, no markdown, no explanation.

{
  "po_number": "PO number as string",
  "po_date": "DD/MM/YYYY",
  "items": [
    {
      "description": "exact item name as shown",
      "quantity_kgs": number,
      "rate": number,
      "delivery_date": "DD/MM/YYYY or DD-Mon-YYYY as shown"
    }
  ]
}

Rules:
- Extract ALL line items including sub-items within same cylinder group
- po_date: convert to DD/MM/YYYY (e.g. "18 August 2026" -> "18/08/2026")
- delivery_date: keep as shown, convert month names if needed to DD/MM/YYYY
- quantity_kgs: the "Quantity in Kgs" column value, plain number no commas
- rate: the "Rate" column value, plain number
- description: exact item name (e.g. "Standup Pouch Miilee Mix Rs.100")
- Return only JSON, nothing else"""

    response = client.chat.completions.create(
        model=deployment,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {
                    "url": f"data:{media_type};base64,{b64}",
                    "detail": "high"
                }},
            ],
        }],
        max_tokens=1000,
        temperature=0,
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise FMFoodsParseError(f"GPT-4o returned invalid JSON: {e}\nRaw:\n{raw}")


def parse(image_path: str) -> list[dict]:
    ext = os.path.splitext(image_path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png"):
        raise FMFoodsParseError(f"Unsupported format: {ext}")

    data = _call_gpt4o(image_path)

    po_number = str(data.get("po_number", "")).strip()
    po_date   = _parse_date(str(data.get("po_date", "")))
    raw_items = data.get("items", [])

    if not raw_items:
        raise FMFoodsParseError("No line items extracted from image.")

    today = date.today().strftime("%d/%m/%Y")
    if not po_date:
        po_date = today

    items = []
    for item in raw_items:
        description = str(item.get("description", "")).strip()
        del_raw     = str(item.get("delivery_date", "")).strip()

        try:
            quantity_value = float(str(item.get("quantity_kgs", 0)).replace(",", ""))
        except Exception:
            quantity_value = 0.0

        try:
            rate_value = float(str(item.get("rate", 0)).replace(",", ""))
        except Exception:
            rate_value = 0.0

        if not description:
            continue

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    description,   # fuzzy matched via item name in excel_writer
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  _parse_date(del_raw),
            "rate_value":     rate_value,
            "unit":           "KG",          # FM Foods always KG
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise FMFoodsParseError("No valid items after parsing.")

    return items


if __name__ == "__main__":
    import json as _json
    path = sys.argv[1] if len(sys.argv) > 1 else "fmfoods.jpg"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(_json.dumps(results, indent=2))
    except FMFoodsParseError as e:
        print(f"PARSE ERROR: {e}")