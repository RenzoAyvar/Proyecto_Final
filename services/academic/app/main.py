from fastapi import FastAPI

app = FastAPI(title="EduTrack Academic")


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "academic"}
