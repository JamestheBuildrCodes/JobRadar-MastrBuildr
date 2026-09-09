from fastapi import FastAPI
from jobradar.db.init import init_db
from jobradar.services.billing import billing_status
app=FastAPI(title="JobRadar API", version="0.1.0")
@app.on_event("startup")
def startup(): init_db()
@app.get("/health")
def health(): return {"ok":True,"product":"JobRadar","billing":billing_status()}
