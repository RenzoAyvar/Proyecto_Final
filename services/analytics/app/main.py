from fastapi import FastAPI

app = FastAPI(title="EduTrack Analytics")


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "analytics"}
