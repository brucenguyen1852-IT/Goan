from sqlalchemy import ColumnElement

from app.domains.users.models import User


def like_text(q: str) -> str:
    return f"%{q.replace(chr(0), '').strip().replace('%', '').replace('_', '')}%"


def user_matches(q: str) -> ColumnElement[bool]:
    digits = "".join(c for c in q if c.isdigit())
    if len(digits) >= 9:
        return User.phone == "0" + digits.removeprefix("84").removeprefix("0")
    return User.full_name.ilike(like_text(q))
