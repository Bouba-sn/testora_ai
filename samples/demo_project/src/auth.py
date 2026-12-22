# TESTORA sample project (for demo)

def is_valid_email(email: str) -> bool:
    # BUG (intentional for demo): accepts invalid emails like "a@b"
    return "@" in (email or "")


def register_user(username: str, email: str, password: str) -> dict:
    if not username or len(username) < 3:
        raise ValueError("username too short")
    if not is_valid_email(email):
        raise ValueError("invalid email")
    if not password or len(password) < 8:
        raise ValueError("password too weak")
    return {"username": username, "email": email, "status": "registered"}
