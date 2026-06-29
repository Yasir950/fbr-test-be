import random
import string
import uuid
from datetime import datetime, timedelta
import jwt

from src.constants import ACCESS_TOKEN_EXPIRE_MINUTES, HASH_SECRET_KEY, HASH_ALGORITHM


def verify_password(provided_password, user_password):
    return provided_password == user_password


def create_access_token(data: dict, expires_delta: int = ACCESS_TOKEN_EXPIRE_MINUTES):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=expires_delta)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, HASH_SECRET_KEY, algorithm=HASH_ALGORITHM)
    return encoded_jwt


def random_uuid() -> str:
    return uuid.uuid4().hex


def generate_alphanumeric_string(length=14):
    chars = string.ascii_lowercase + string.digits
    return ''.join(random.choice(chars) for _ in range(length))
