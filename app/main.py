from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

app = FastAPI(title="gyrus")


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    return "ok"
