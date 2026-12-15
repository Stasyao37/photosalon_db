from __future__ import annotations

from .repository import Record


def phone_digits(value: str) -> str:
    digits = "".join(character for character in value if character.isdecimal())
    if len(digits) == 11 and digits[0] in {"7", "8"}:
        return digits[1:]
    return digits


def matches_record(record: Record, query: str) -> bool:
    query = query.strip().casefold()
    if not query:
        return True
    if query in " ".join(str(value) for value in record.values()).casefold():
        return True
    # Разделители номера не участвуют в поиске, исходное значение сохраняется.
    if not all(character.isdecimal() or character in "+()- .\u00a0" for character in query):
        return False
    digits = phone_digits(query)
    if not digits:
        return False
    phone_fields = ("phone", "client_phone", "Телефон", "Номер_телефона")
    return any(digits in phone_digits(str(record.get(field) or "")) for field in phone_fields)
