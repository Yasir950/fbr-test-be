from typing import Any, Coroutine
from urllib.parse import urlparse

import jwt
from fastapi import Depends, HTTPException, status

import src.api_models as models
import src.mongo_storage as mongo_storage
from fastapi import Request
from fastapi.security import OAuth2PasswordBearer, HTTPAuthorizationCredentials, HTTPBearer

from src.acl import VALID_ADMINS, ACL, get_acl_by_id
from src.constants import HASH_SECRET_KEY, HASH_ALGORITHM

# Security scheme
http_bearer = HTTPBearer()


# Middleware to verify JWT token
async def auth_user_via_token(request: Request, credentials: HTTPAuthorizationCredentials = Depends(http_bearer)) -> models.User:
    token = credentials.credentials
    return validate_user(request, token)


def auth_admin_user_via_token(request: Request, credentials: HTTPAuthorizationCredentials = Depends(http_bearer)) -> models.User:
    token = credentials.credentials
    user = validate_user(request=request, token=token)
    admin_type = user.adminType
    if admin_type not in VALID_ADMINS:
        raise HTTPException(status_code=401, detail=f"Only admins are allowed to perform this task.")

    # Step 2: Get current request path
    path = request.url.path
    # Step 3: Find the matching ACL ID for the path
    acl_id = None
    for _id, config in ACL.items():
        if f"/api{config['endpoint']}" == path:
            acl_id = _id
            break
    if acl_id:
        allowed_roles = get_acl_by_id(acl_id)
        if not (admin_type in allowed_roles):
            raise HTTPException(status_code=403, detail="You are not allowed to access this admin API.")
    return user


def validate_user(request: Request, token: str) -> Any:
    try:
        payload = jwt.decode(token, HASH_SECRET_KEY, algorithms=[HASH_ALGORITHM])
        _id = payload.get("_id")
        if _id is None:
            raise_exception_401("Could not validate credentials")
        user = mongo_storage.find_admin_by_id(_id)
        if user is None:
            raise_exception_401("User not found")
        return models.User.transform(self=user)
    except jwt.PyJWTError:
        raise_exception_401("Unale to validate user")


def raise_exception_401(message: str):
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def clean_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    return parsed.netloc.rstrip('/')
