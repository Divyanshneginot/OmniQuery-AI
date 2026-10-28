import io
import json
import asyncio
from typing import Dict, Any, Optional, List, Tuple
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import pandas as pd

from app.db.duckdb_engine import db_engine
from app.agent.orchestrator import agent_orchestrator

router = APIRouter()

MAX_FILE_SIZE = 50 * 1024 * 1024      # 50MB
MAX_BATCH_SIZE = 200 * 1024 * 1024    # 200MB


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class RawSqlRequest(BaseModel):
    sql: str


class TemplateSwitchRequest(BaseModel):
    template: str


class RemoteDatasetRequest(BaseModel):
    table_name: str
    url: str


class DatabaseConfigRequest(BaseModel):
    storage_mode: str
    file_path: Optional[str] = "omniquery.duckdb"
    file_name: Optional[str] = None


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

        yield ": connected\n\n"

        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=2.5)
                if item is None:
                    break
                yield item
            except asyncio.TimeoutError:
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
    if file.size and file.size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB."
        )

    filename = file.filename or "custom_dataset.csv"
    table_name = filename.rsplit('.', 1)[0]
    
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB."
        )

    try:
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
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse and ingest dataset: {str(e)}")


@router.post("/dataset/upload-batch")
async def upload_batch_datasets(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="Batch size exceeds limit of 10 files.")

    initial_total_size = sum(f.size for f in files if f.size)
    if initial_total_size > MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"Batch size exceeds maximum limit of {MAX_BATCH_SIZE // (1024 * 1024)}MB."
        )

    datasets: List[Tuple[str, pd.DataFrame]] = []
    total_rows = 0
    total_batch_bytes = 0

    for file in files:
        filename = file.filename or "dataset.csv"
        table_name = filename.rsplit('.', 1)[0]

        if file.size and file.size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"File '{filename}' exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB."
            )

        contents = await file.read()
        file_len = len(contents)
        if file_len > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"File '{filename}' exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB."
            )

        total_batch_bytes += file_len
        if total_batch_bytes > MAX_BATCH_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"Total batch size exceeds maximum limit of {MAX_BATCH_SIZE // (1024 * 1024)}MB."
            )

        try:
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

            datasets.append((table_name, df))
            total_rows += len(df)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse file '{filename}': {str(e)}")

    try:
        ingested = db_engine.register_batch_datasets(datasets)
        return {
            "success": True,
            "ingested_tables": ingested,
            "total_tables": len(ingested),
            "total_rows": total_rows,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to register batch datasets: {str(e)}")


@router.post("/dataset/remote")
def register_remote_dataset(req: RemoteDatasetRequest):
    if not req.table_name.strip():
        raise HTTPException(status_code=400, detail="Table name cannot be empty.")
    if not req.url.strip():
        raise HTTPException(status_code=400, detail="URL cannot be empty.")
    try:
        res = db_engine.register_remote_url(req.table_name, req.url)
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to ingest remote dataset: {str(e)}")


@router.post("/database/config")
def configure_database(req: DatabaseConfigRequest):
    mode = req.storage_mode.strip().lower()
    try:
        if mode == "disk":
            path = req.file_name or req.file_path or "omniquery.duckdb"
            res = db_engine.switch_storage_mode(path)
            return res
        elif mode == "memory":
            res = db_engine.switch_storage_mode(":memory:")
            return res
        else:
            raise HTTPException(status_code=400, detail=f"Invalid storage_mode '{req.storage_mode}'. Must be 'memory' or 'disk'.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/database/reset")
def reset_database():
    try:
        res = db_engine.reset_database()
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
