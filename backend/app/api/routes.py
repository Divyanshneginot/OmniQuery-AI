import io
import json
import asyncio
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import pandas as pd

from app.db.duckdb_engine import db_engine
from app.agent.orchestrator import agent_orchestrator

router = APIRouter()

class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None

class RawSqlRequest(BaseModel):
    sql: str

class TemplateSwitchRequest(BaseModel):
    template: str

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "OmniQuery AI Autonomous BI",
        "database_mode": db_engine.mode,
        "is_cloud_clickhouse": False,
        "active_template": db_engine.active_template,
        "available_templates": db_engine.available_templates,
        "gemini_active": agent_orchestrator.client_initialized,
        "model": agent_orchestrator.model_name
    }

@router.get("/schema")
def get_database_schema():
    try:
        return db_engine.get_schema_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/template/switch")
def switch_template(req: TemplateSwitchRequest):
    try:
        res = db_engine.load_template(req.template)
        schema = db_engine.get_schema_summary()
        return {
            "success": True,
            "message": f"Successfully activated starter template '{req.template}'",
            "active_template": res["active_template"],
            "schema": schema
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/session/{session_id}")
def clear_session_memory(session_id: str):
    agent_orchestrator.sessions.pop(session_id, None)
    return {"status": "cleared", "session_id": session_id}

@router.post("/query/stream")
async def stream_query(req: QueryRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    async def event_generator():
        queue: asyncio.Queue = asyncio.Queue()

        async def produce_events():
            try:
                async for event in agent_orchestrator.run_pipeline(req.query, req.session_id):
                    await queue.put(f"data: {json.dumps(event)}\n\n")
            except Exception as e:
                err_event = {"type": "error", "message": str(e)}
                await queue.put(f"data: {json.dumps(err_event)}\n\n")
            finally:
                await queue.put(None)

        producer_task = asyncio.create_task(produce_events())

        # Yield immediate comment to flush HTTP response headers
        yield ": connected\n\n"

        while True:
            try:
                # Send keep-alive comment every 2.5 seconds if waiting on agent
                item = await asyncio.wait_for(queue.get(), timeout=2.5)
                if item is None:
                    break
                yield item
            except asyncio.TimeoutError:
                # Keeps connection active so proxies and browsers never time out
                yield ": keep-alive\n\n"

        await producer_task

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@router.post("/sql/raw")
def execute_raw_sql(req: RawSqlRequest):
    if not req.sql.strip():
        raise HTTPException(status_code=400, detail="SQL cannot be empty")
    try:
        return db_engine.execute_query(req.sql)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/dataset/upload")
async def upload_dataset(file: UploadFile = File(...)):
    filename = file.filename or "custom_dataset.csv"
    table_name = filename.rsplit('.', 1)[0]
    
    try:
        contents = await file.read()
        lower_name = filename.lower()
        if lower_name.endswith(".csv") or lower_name.endswith(".txt"):
            df = pd.read_csv(io.BytesIO(contents))
        elif lower_name.endswith(".parquet"):
            df = pd.read_parquet(io.BytesIO(contents))
        elif lower_name.endswith(".json"):
            df = pd.read_json(io.BytesIO(contents))
        elif lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            df = pd.read_csv(io.BytesIO(contents))
            
        res = db_engine.register_uploaded_dataset(table_name, df)
        return {
            "success": True,
            "message": f"Successfully ingested {res['row_count']} rows into DuckDB table '{res['table_name']}'",
            "dataset": res
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse and ingest dataset: {str(e)}")
