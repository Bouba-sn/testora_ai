from src.auth import register_user

def test_register_user_nominal():
    user = register_user("alice", "alice@example.com", "password123")
    assert user["status"] == "registered"

def test_register_user_invalid_email_should_fail():
    # This will FAIL with the intentional bug (is_valid_email too permissive)
    try:
        register_user("bob", "a@b", "password123")
        assert False, "Expected ValueError for invalid email"
    except ValueError:
        assert True
