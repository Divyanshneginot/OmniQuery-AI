import asyncio
import io
import json
import logging
from typing import Optional, List, Tuple
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import pandas as pd

from app.db.duckdb_engine import db_engine
from app.agent.orchestrator import agent_orchestrator

logger = logging.getLogger(__name__)

APP_VERSION = "2.0.1"
router = APIRouter()

MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_BATCH_SIZE = 200 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    model: Optional[str] = None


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


async def _read_upload_capped(file: UploadFile, max_bytes: int, error_detail: Optional[str] = None) -> bytes:
    buf = bytearray()
    detail = error_detail or f"File size exceeds maximum allowed limit of {max_bytes // (1024 * 1024)}MB."
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(status_code=413, detail=detail)
    return bytes(buf)


def _parse_dataframe(filename: str, contents: bytes) -> pd.DataFrame:
    lower_name = filename.lower()
    if lower_name.endswith(".csv") or lower_name.endswith(".txt"):
        return pd.read_csv(io.BytesIO(contents))
    if lower_name.endswith(".parquet"):
        return pd.read_parquet(io.BytesIO(contents))
    if lower_name.endswith(".json"):
        return pd.read_json(io.BytesIO(contents))
    if lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
        return pd.read_excel(io.BytesIO(contents))
    return pd.read_csv(io.BytesIO(contents))


def _parse_and_register_one(table_name: str, filename: str, contents: bytes):
    df = _parse_dataframe(filename, contents)
    return db_engine.register_uploaded_dataset(table_name, df)


def _parse_and_register_batch(raw_items: List[Tuple[str, str, bytes]]):
    datasets: List[Tuple[str, pd.DataFrame]] = []
    total_rows = 0
    for table_name, filename, contents in raw_items:
        df = _parse_dataframe(filename, contents)
        datasets.append((table_name, df))
        total_rows += len(df)
    ingested = db_engine.register_batch_datasets(datasets)
    return ingested, total_rows


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "version": APP_VERSION,
        "service": "OmniQuery AI Autonomous BI",
        "database_mode": db_engine.mode,
        "storage_mode": db_engine.storage_mode,
        "db_file": db_engine.db_file,
        "is_cloud_clickhouse": False,
        "active_template": db_engine.active_template,
        "available_templates": db_engine.available_templates,
        "gemini_active": agent_orchestrator.client_initialized,
        "llm_configured": agent_orchestrator.client_initialized,
        "model": agent_orchestrator.model_name,
        "allowed_models": agent_orchestrator.allowed_models,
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
async def stream_query(req: QueryRequest, request: Request):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    if req.model is not None and req.model not in agent_orchestrator.allowed_models:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid model '{req.model}'. Allowed models: {agent_orchestrator.allowed_models}",
        )

    async def event_generator():
        queue: asyncio.Queue = asyncio.Queue()

        async def produce_events():
            try:
                async for event in agent_orchestrator.run_pipeline(
                    req.query,
                    req.session_id,
                    model=req.model,
                ):
                    await queue.put(f"data: {json.dumps(event)}\n\n")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.exception("Unhandled error during SSE query pipeline")
                if isinstance(e, ValueError):
                    msg = "Query rejected due to validation or security policy."
                elif isinstance(e, asyncio.TimeoutError):
                    msg = "Query timed out while waiting for the AI service."
                else:
                    msg = "An internal error occurred while processing the query."
                err_event = {"type": "error", "message": msg}
                await queue.put(f"data: {json.dumps(err_event)}\n\n")
            finally:
                await queue.put(None)

        producer_task = asyncio.create_task(produce_events())
        try:
            yield ": connected\n\n"

            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=2.5)
                    if item is None:
                        break
                    yield item
                except asyncio.TimeoutError:
                    if await request.is_disconnected():
                        break
                    yield ": keep-alive\n\n"
        finally:
            if not producer_task.done():
                producer_task.cancel()
            await asyncio.gather(producer_task, return_exceptions=True)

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

    contents = await _read_upload_capped(
        file,
        MAX_FILE_SIZE,
        error_detail=f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB.",
    )

    try:
        res = await asyncio.to_thread(_parse_and_register_one, table_name, filename, contents)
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

    raw_items: List[Tuple[str, str, bytes]] = []
    total_batch_bytes = 0

    for file in files:
        filename = file.filename or "dataset.csv"
        table_name = filename.rsplit('.', 1)[0]

        if file.size and file.size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"File '{filename}' exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB."
            )

        contents = await _read_upload_capped(
            file,
            MAX_FILE_SIZE,
            error_detail=f"File '{filename}' exceeds maximum allowed limit of {MAX_FILE_SIZE // (1024 * 1024)}MB.",
        )

        total_batch_bytes += len(contents)
        if total_batch_bytes > MAX_BATCH_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"Total batch size exceeds maximum limit of {MAX_BATCH_SIZE // (1024 * 1024)}MB."
            )
        raw_items.append((table_name, filename, contents))

    try:
        ingested, total_rows = await asyncio.to_thread(_parse_and_register_batch, raw_items)
        return {
            "success": True,
            "ingested_tables": ingested,
            "total_tables": len(ingested),
            "total_rows": total_rows,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse or register batch datasets: {str(e)}")


@router.post("/dataset/remote")
def register_remote_dataset(req: RemoteDatasetRequest):
    if not req.table_name.strip():
        raise HTTPException(status_code=400, detail="Table name cannot be empty.")
    if not req.url.strip():
        raise HTTPException(status_code=400, detail="URL cannot be empty.")
    try:
        return db_engine.register_remote_url(req.table_name, req.url)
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
            return db_engine.switch_storage_mode(path)
        if mode == "memory":
            return db_engine.switch_storage_mode(":memory:")
        raise HTTPException(status_code=400, detail=f"Invalid storage_mode '{req.storage_mode}'. Must be 'memory' or 'disk'.")
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/database/reset")
def reset_database():
    try:
        return db_engine.reset_database()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
