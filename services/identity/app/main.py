from fastapi import FastAPI

app = FastAPI(title="EduTrack Identity")


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "identity"}
