from fastapi import FastAPI

app = FastAPI(title="A11y Fix Agent")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
