import re

import httpx


def normalize_sender(value: str) -> str:
    number = re.sub(r"[\s()-]", "", value)
    if re.fullmatch(r"[6-9][0-9]{9}", number):
        return "91" + number
    if not re.fullmatch(r"\+?[1-9][0-9]{7,14}", number):
        raise ValueError("Enter a WhatsApp sender number with its country code.")
    return number.removeprefix("+")


def approved_templates(result: dict) -> list[dict]:
    if (not isinstance(result, dict) or result.get("status") != "success"
            or result.get("hasError") or not isinstance(result.get("data"), list)):
        raise ValueError("Invalid template response")
    pairs = set()
    for item in result["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        for variant in item.get("languages") or []:
            if not isinstance(variant, dict):
                continue
            code = variant.get("language")
            if (str(variant.get("status")).lower() == "approved"
                    and isinstance(code, str) and code and item["name"]):
                pairs.add((item["name"], code))
    return [{"name": name, "language": code} for name, code in sorted(pairs)]


def fetch_templates(config: dict) -> list[dict]:
    number = normalize_sender(config["integrated_number"])
    response = httpx.get(
        f"https://control.msg91.com/api/v5/whatsapp/get-template-client/{number}",
        headers={"authkey": config["authkey"], "accept": "application/json"},
        timeout=10, follow_redirects=False,
    )
    if response.status_code != 200:
        raise ValueError("Template lookup failed")
    return approved_templates(response.json())
