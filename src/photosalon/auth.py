import re

def parse_token(token: str) -> tuple[str, str]:
    token = token.strip()
    
    match = re.fullmatch(
        r"PS-([1-9][0-9]{0,9})-(Aa1![0-9A-Fa-f]{64})",
        token,
    )

    if match is None:
        raise ValueError("Неверный формат токена")
    employee_id = int(match.group(1))
    if employee_id > 2_147_483_647:
        raise ValueError("Неверный формат токена")

    username = f"ps_emp_{employee_id}"
    password = match.group(2)
    return username, password

