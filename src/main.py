from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

import src.api as api
import src.subscription_api as subscription_api
import src.public_auth_api as public_auth_api
import src.account_status_api as account_status_api

app = FastAPI(docs_url="/_docs", redoc_url="/_redoc")


async def put_request_body_in_state(request: Request):
    if request.headers.get("content-type") == "application/json":
        body = await request.json()
        request.state.body = body


app.include_router(api.router, dependencies=[
                   Depends(put_request_body_in_state)])
app.include_router(subscription_api.router, dependencies=[
                   Depends(put_request_body_in_state)])
app.include_router(public_auth_api.router, dependencies=[
                   Depends(put_request_body_in_state)])
app.include_router(account_status_api.router, dependencies=[
                   Depends(put_request_body_in_state)])

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="FBR Digital Invoicing | Backend",
        version="1.0.0",
        description="API for managing FBR Digital Invoicingc",
        routes=app.routes
    )

    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT"
        }
    }

    # Optional: apply to all routes
    for path in openapi_schema["paths"]:
        for method in openapi_schema["paths"][path]:
            openapi_schema["paths"][path][method]["security"] = [
                {"BearerAuth": []}]

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi
