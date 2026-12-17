from __future__ import annotations

from typing import Annotated

from cheema import (
    APIRouter,
    BackgroundTask,
    Body,
    Cheema,
    ConnectionManager,
    Depends,
    EventSourceResponse,
    Header,
    Host,
    HTTPError,
    Model,
    NegotiatedResponse,
    Path,
    Query,
    RedirectResponse,
    Request,
    Security,
    SSEEvent,
    StreamingResponse,
    WebSocket,
    api_key_auth,
    bearer_auth,
    build_cache_control,
    field,
    field_validator,
    jwt_auth,
    model_validator,
    oauth2_authorization_code,
    oauth2_bearer,
    oauth2_client_credentials,
    status,
    websocket_token_auth,
    with_cache_headers,
)

from cheema_api_sample.core.config import settings

router = APIRouter(prefix="/advanced", tags=["advanced"])
ws_manager = ConnectionManager()

api_key_dep = api_key_auth("x-api-key")
bearer_dep = bearer_auth()
jwt_dep = jwt_auth(settings.JWT_SECRET, issuer="cheema-demo")
oauth_dep = oauth2_bearer(
    "/token",
    scopes={"read:advanced": "Read advanced endpoints"},
    secret=settings.JWT_SECRET,
)
oauth_authcode_dep = oauth2_authorization_code(
    "https://idp.example.com/oauth/authorize",
    "https://idp.example.com/oauth/token",
    refresh_url="https://idp.example.com/oauth/refresh",
    scopes={"read:profile": "Read profile"},
    secret=settings.JWT_SECRET,
)
oauth_client_dep = oauth2_client_credentials(
    "https://idp.example.com/oauth/token",
    scopes={"write:metrics": "Write metrics"},
    secret=settings.JWT_SECRET,
)
# auto_error=False: no token gives None, and the route closes with 1008 instead of raising.
ws_token_dep = websocket_token_auth("token", auto_error=False)


async def get_user_agent(req: Request):
    return req.headers.get("user-agent", "unknown")


# A reusable dependency alias (py-cheema-api 1.0.5): `ua: UserAgent` in any handler runs get_user_agent.
UserAgent = Annotated[str, Depends(get_user_agent)]


class UserIn(Model):
    model_config = {"populate_by_name": True, "schema_by_alias": True}
    name: str = field(min_len=2, max_len=40, alias="fullName")
    age: int = field(ge=0, le=130)

    @field_validator("name", mode="before")
    def strip_name(cls, value):
        return str(value).strip()

    @model_validator(mode="after")
    def validate_business_rules(cls, data):
        if data["name"].lower() == "admin":
            raise ValueError("reserved name")
        return data


class UserOut(Model):
    id: int
    name: str
    age: int


class Address(Model):
    city: str
    country: str


@router.head("/ping-head")
async def ping_head():
    return {"ok": True}


@router.options("/ping-options")
async def ping_options():
    return {"ok": True}


@router.get("/moved")
async def moved():
    return RedirectResponse("/api/v1/health/", status=302)


@router.get("/whoami", summary="Request context")
async def whoami(req: Request):
    return {"request_id": req.request_id, "session": req.session, "csrf_token": req.csrf_token}


@router.post("/session/login", summary="Set session value")
async def session_login(req: Request):
    req.set_session_value("user", "demo-user")
    return {"ok": True, "session": req.session}


@router.post("/session/logout", summary="Clear session")
async def session_logout(req: Request):
    req.clear_session()
    return {"ok": True}


@router.get("/negotiate", summary="Response content negotiation")
async def negotiate(req: Request):
    return NegotiatedResponse(
        req.headers.get("accept", ""),
        {
            "application/json": {"message": "json"},
            "text/plain; charset=utf-8": "plain",
        },
        default_media_type="application/json",
    )


@router.get("/stream", summary="Chunked streaming response")
async def stream():
    async def chunks():
        yield "hello "
        yield "stream"

    headers = with_cache_headers(cache_control=build_cache_control(public=True, max_age=60))
    return StreamingResponse(
        chunks(),
        media_type="text/plain",
        headers=headers,
        background=BackgroundTask(lambda: None),
    )


@router.get("/sse", summary="Server-Sent Events stream")
async def sse():
    async def events():
        yield SSEEvent(data={"status": "start"}, event="status", id="1")
        yield {"data": "ready", "event": "status"}

    return EventSourceResponse(events(), ping_interval=None)


@router.post("/plain-note", summary="Text body support")
async def plain_note(note: str = Body(media_type="text/plain")):
    return {"note": note}


@router.post("/binary-note", summary="Binary body support")
async def binary_note(data: bytes = Body(media_type="application/octet-stream")):
    return {"size": len(data)}


@router.get("/hello/{name}", summary="Dependency injection (Annotated style)")
async def hello(name: Annotated[str, Path(min_length=1, max_length=40)], ua: UserAgent):
    return {"hello": name, "ua": ua}


@router.get("/search", summary="Query + Header extraction (Annotated style)")
async def search(
    tags: Annotated[list[str], Query()],
    trace_id: Annotated[str | None, Header(alias="x-trace-id", max_length=64, pattern=r"^[A-Za-z0-9-]+$")] = None,
):
    return {"tags": tags, "trace_id": trace_id}


@router.get("/host", summary="Host-based extraction")
async def host_view(host: str = Host()):
    return {"host": host}


@router.patch("/users/{user_id:int}", operation_id="patchUser")
async def patch_user(user_id: int):
    return {"id": user_id, "patched": True}


@router.get("/keys/{key:uuid}")
async def key_view(key: str):
    return {"key": key}


@router.get("/files/{file_path:path}")
async def file_path_view(file_path: str):
    return {"path": file_path}


@router.post(
    "/users",
    response_model=UserOut,
    response_description="Created user payload",
    examples={
        "request": {"ok": {"value": {"fullName": "Paresh", "age": 28}}},
        "responses": {"200": {"ok": {"value": {"id": 1, "name": "Paresh", "age": 28}}}},
    },
    responses={409: {"description": "User conflict"}},
    openapi_extra={"x-demo-operation": "create-user"},
)
async def create_user(user: UserIn):
    if user["age"] == 0:
        raise HTTPError(status.HTTP_409_CONFLICT, "User conflict")
    return {"id": 1, "name": user["name"], "age": user["age"]}


@router.post("/users/with-address")
async def create_user_with_address(user: UserIn, address: Address):
    return {"user": user, "address": address}


@router.get("/secure/key", summary="API key auth")
async def secure_with_api_key(api_key=Depends(api_key_dep)):
    return {"auth": "api_key", "value": api_key}


@router.get("/secure/bearer", summary="Bearer auth")
async def secure_with_bearer(token=Depends(bearer_dep)):
    return {"auth": "bearer", "token": token}


@router.get("/secure/jwt", summary="JWT auth")
async def secure_with_jwt(payload=Depends(jwt_dep)):
    return {"auth": "jwt", "claims": payload}


@router.get("/secure/oauth", summary="OAuth2 bearer with scopes")
async def secure_with_oauth(payload=Security(oauth_dep, scopes=["read:advanced"])):
    return {"auth": "oauth2", "claims": payload}


@router.get("/secure/oauth-authcode")
async def secure_with_oauth_authcode(payload=Security(oauth_authcode_dep, scopes=["read:profile"])):
    return {"auth": "oauth2_auth_code", "claims": payload}


@router.post("/secure/oauth-client")
async def secure_with_oauth_client(payload=Security(oauth_client_dep, scopes=["write:metrics"])):
    return {"auth": "oauth2_client_credentials", "claims": payload}


@router.get("/demo-error", summary="Typed HTTP errors")
async def demo_error():
    raise HTTPError(status.HTTP_409_CONFLICT, "Conflict example")


def register_websocket_routes(app: Cheema, base_path: str) -> None:
    @app.websocket(f"{base_path}/ws/{{name}}", subprotocols=["chat.v1", "json.v1"])
    async def chat(ws: WebSocket, name: str):
        chosen = await ws.accept_subprotocol(["chat.v1", "json.v1"])
        heartbeat = ws.start_heartbeat(interval=10, idle_timeout=45)
        try:
            text = await ws.receive_text()
            await ws.send_text(f"{name}:{text} ({chosen or 'no-subprotocol'})")
        finally:
            heartbeat.cancel()
        await ws.close_with_reason(1000, "done")

    @app.websocket(f"{base_path}/ws-secure")
    async def secure_chat(ws: WebSocket, token=Depends(ws_token_dep)):
        if not token:
            await ws.close(1008)
            return
        await ws.accept()
        await ws.send_text(f"token:{token}")
        await ws.close()

    @app.websocket(f"{base_path}/ws/room/{{room}}")
    async def room_chat(ws: WebSocket, room: str):
        await ws_manager.connect(ws, groups=[room])
        try:
            msg = await ws.receive_text()
            await ws_manager.broadcast_text(f"[{room}] {msg}", group=room)
        finally:
            await ws_manager.disconnect(ws, code=1000, reason="room-exit")
