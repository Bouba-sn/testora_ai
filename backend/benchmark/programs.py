"""15 small Python programs for TESTORA reliability evaluation (10 buggy, 5 correct)."""

BENCHMARK_CASES = [
    # --- 10 BUGGY PROGRAMS ---
    {
        "id": "bug_01_email",
        "buggy": True,
        "spec": "Refuser un email invalide (ex: 'a@b', 'sans-arobase', '@x.sn') et accepter 'user@example.com'.",
        "code": (
            "def is_valid_email(email: str) -> bool:\n"
            "    return '@' in (email or '')\n"
        ),
    },
    {
        "id": "bug_02_discount",
        "buggy": True,
        "spec": "Calculer un prix remisé: appliquer percent% de réduction (0 à 100). Refuser un pourcentage < 0 ou > 100 par ValueError.",
        "code": (
            "def apply_discount(price: float, percent: float) -> float:\n"
            "    return price * (1 - percent / 100)\n"
        ),
    },
    {
        "id": "bug_03_age_limit",
        "buggy": True,
        "spec": "Autoriser l'inscription si l'âge est >= 18 ans (18 doit être accepté). Refuser si < 18.",
        "code": (
            "def is_adult(age: int) -> bool:\n"
            "    return age > 18\n"
        ),
    },
    {
        "id": "bug_04_password",
        "buggy": True,
        "spec": "Un mot de passe valide doit avoir au moins 8 caractères et contenir au moins un chiffre.",
        "code": (
            "def is_strong_password(password: str) -> bool:\n"
            "    return bool(password) and len(password) >= 8\n"
        ),
    },
    {
        "id": "bug_05_divide",
        "buggy": True,
        "spec": "Diviser a par b. Lever ValueError si b vaut 0.",
        "code": (
            "def safe_divide(a: float, b: float) -> float:\n"
            "    return a / b\n"
        ),
    },
    {
        "id": "bug_06_palindrome",
        "buggy": True,
        "spec": "Vérifier si un texte est un palindrome en ignorant la casse et les espaces (ex: 'Radar' et 'Engage le jeu que je le gagne').",
        "code": (
            "def is_palindrome(text: str) -> bool:\n"
            "    return text == text[::-1]\n"
        ),
    },
    {
        "id": "bug_07_average",
        "buggy": True,
        "spec": "Retourner la moyenne d'une liste de nombres. Retourner 0.0 si la liste est vide.",
        "code": (
            "def average(values: list[float]) -> float:\n"
            "    return sum(values) / len(values)\n"
        ),
    },
    {
        "id": "bug_08_withdraw",
        "buggy": True,
        "spec": "Retirer amount d'un solde balance. Refuser par ValueError si amount <= 0 ou si amount > balance.",
        "code": (
            "def withdraw(balance: float, amount: float) -> float:\n"
            "    return balance - amount\n"
        ),
    },
    {
        "id": "bug_09_username",
        "buggy": True,
        "spec": "Un nom d'utilisateur valide doit contenir entre 3 et 20 caractères inclus, sans espaces.",
        "code": (
            "def is_valid_username(username: str) -> bool:\n"
            "    return len(username) >= 3\n"
        ),
    },
    {
        "id": "bug_10_max_qty",
        "buggy": True,
        "spec": "Valider une quantité commandée comprise entre 1 et 10 inclus (refuser 0 et 11).",
        "code": (
            "def is_valid_quantity(qty: int) -> bool:\n"
            "    return 0 <= qty <= 10\n"
        ),
    },
    # --- 5 CORRECT PROGRAMS ---
    {
        "id": "ok_01_add",
        "buggy": False,
        "spec": "Retourner la somme exacte de deux nombres a et b.",
        "code": (
            "def add_numbers(a: float, b: float) -> float:\n"
            "    return a + b\n"
        ),
    },
    {
        "id": "ok_02_even",
        "buggy": False,
        "spec": "Retourner True si l'entier n est pair, False sinon (0 est pair).",
        "code": (
            "def is_even(n: int) -> bool:\n"
            "    return n % 2 == 0\n"
        ),
    },
    {
        "id": "ok_03_celsius",
        "buggy": False,
        "spec": "Convertir une température Celsius en Fahrenheit: F = C * 9 / 5 + 32.",
        "code": (
            "def celsius_to_fahrenheit(c: float) -> float:\n"
            "    return c * 9 / 5 + 32\n"
        ),
    },
    {
        "id": "ok_04_clamp",
        "buggy": False,
        "spec": "Borner x dans l'intervalle [low, high] inclus.",
        "code": (
            "def clamp(x: float, low: float, high: float) -> float:\n"
            "    if x < low:\n"
            "        return low\n"
            "    if x > high:\n"
            "        return high\n"
            "    return x\n"
        ),
    },
    {
        "id": "ok_05_discount",
        "buggy": False,
        "spec": "Appliquer un pourcentage de remise entre 0 et 100 inclus. Lever ValueError hors de [0, 100].",
        "code": (
            "def apply_discount(price: float, percent: float) -> float:\n"
            "    if percent < 0 or percent > 100:\n"
            "        raise ValueError('invalid percent')\n"
            "    return price * (1 - percent / 100)\n"
        ),
    },
]
