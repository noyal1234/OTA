from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from . import models, database, mqtt_client
import shutil
import os
import hashlib
from datetime import datetime
import json

# Initialize database tables
models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="OTA Control Server")

# Dependency
get_db = database.get_db

@app.on_event("startup")
async def startup_event():
    # In a real scenario, use env vars for host
    mqtt_client.mqtt_service.start()

@app.on_event("shutdown")
async def shutdown_event():
    mqtt_client.mqtt_service.stop()

@app.post("/devices/register")
def register_device(device_id: str, name: str = None, db: Session = Depends(get_db)):
    db_device = db.query(models.Device).filter(models.Device.device_id == device_id).first()
    if db_device:
        db_device.last_seen = datetime.utcnow()
        if name:
            db_device.name = name
    else:
        db_device = models.Device(device_id=device_id, name=name, status="online")
        db.add(db_device)
    db.commit()
    db.refresh(db_device)
    return db_device

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
import base64

# ... (Previous imports)

# Load Private Key
private_key = None
try:
    with open("keys/private_key.pem", "rb") as f:
        private_key = serialization.load_pem_private_key(
            f.read(),
            password=None
        )
except FileNotFoundError:
    print("Warning: keys/private_key.pem not found. Signing disabled.")

# @app.get("/auth/public-key")
# def get_public_key():
#     try:
#         with open("keys/public_key.pem", "r") as f:
#             return {"key": f.read()}
#     except FileNotFoundError:
#         raise HTTPException(status_code=404, detail="Public key not found on server")


@app.post("/firmware/upload")
async def upload_firmware(
    version: str, 
    hardware_model: str = "default-model",
    chunk_size: int = 1024 * 1024, # 1MB default
    file: UploadFile = File(...), 
    db: Session = Depends(get_db)
):
    os.makedirs("uploads", exist_ok=True)
    file_path = f"uploads/{file.filename}"
    
    # Save file and calculate hashes
    full_sha256 = hashlib.sha256()
    chunks = []
    
    with open(file_path, "wb") as buffer:
        chunk_id = 0
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            buffer.write(chunk)
            
            # Full Hash update
            full_sha256.update(chunk)
            
            # Chunk Hash (base64 encoded for modular client compatibility)
            chunk_hash_bytes = hashlib.sha256(chunk).digest()
            chunk_hash = base64.b64encode(chunk_hash_bytes).decode()
            chunks.append({
                "id": chunk_id,
                "hash": chunk_hash
            })
            chunk_id += 1
            
    full_image_hash = base64.b64encode(full_sha256.digest()).decode()

    # Create Manifest JSON WITHOUT signature first
    manifest = {
        "schema_version": 1,
        "firmware_version": version,
        "hardware_model": hardware_model,
        "chunk_size": chunk_size,
        "hash_algo": "sha256",
        "chunks": chunks,
        "full_image_hash": full_image_hash,
        "created_at": datetime.utcnow().isoformat() + "Z"
    }

    # Sign the ENTIRE manifest (serialized with sorted keys)
    signature_b64 = ""
    if private_key:
        manifest_json = json.dumps(manifest, sort_keys=True).encode()
        signature = private_key.sign(manifest_json)
        signature_b64 = base64.b64encode(signature).decode()
        
        # Add signature to manifest
        manifest["signature"] = signature_b64

    new_firmware = models.Firmware(
        version=version,
        file_path=file_path,
        checksum=full_image_hash,
        signature=signature_b64,
        manifest=manifest
    )
    
    try:
        db.add(new_firmware)
        db.commit()
        db.refresh(new_firmware)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Error saving firmware: {str(e)}")
        
    return new_firmware

@app.post("/updates/trigger/{device_id}")
def trigger_update(device_id: str, firmware_id: int, db: Session = Depends(get_db)):
    # Validate Device
    device = db.query(models.Device).filter(models.Device.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Validate Firmware
    firmware = db.query(models.Firmware).filter(models.Firmware.id == firmware_id).first()
    if not firmware:
        raise HTTPException(status_code=404, detail="Firmware not found")
        
    # Create Job
    new_job = models.Job(
        device_id=device_id,
        firmware_id=firmware_id,
        status=models.JobStatus.PENDING
    )
    db.add(new_job)
    db.commit()

    # Construct Payload
    # We wrap the strict manifest with the URL so client knows where to get chunks
    payload = {
        "manifest": firmware.manifest,
        "download_url": f"http://localhost:8000/firmware/{firmware.id}/download"
    }

    mqtt_client.mqtt_service.publish_update(device_id, payload)
    
    new_job.status = models.JobStatus.QUEUED
    db.commit()

    return {"message": "Update triggered", "job_id": new_job.id}

from fastapi.responses import FileResponse

@app.get("/firmware/{firmware_id}/download")
def download_firmware(firmware_id: int, db: Session = Depends(get_db)):
    firmware = db.query(models.Firmware).filter(models.Firmware.id == firmware_id).first()
    if not firmware:
        raise HTTPException(status_code=404, detail="Firmware not found")
    
    # FileResponse automatically supports Range requests
    return FileResponse(firmware.file_path, media_type="application/octet-stream", filename=f"firmware_{firmware.version}.bin")

@app.get("/firmware/{version}/chunk/{chunk_id}")
def get_firmware_chunk(version: str, chunk_id: int, db: Session = Depends(get_db)):
    """
    Serve individual firmware chunk by version and chunk ID.
    Used by modular clients that download chunks separately.
    """
    # Find firmware by version
    firmware = db.query(models.Firmware).filter(models.Firmware.version == version).first()
    if not firmware:
        raise HTTPException(status_code=404, detail=f"Firmware version {version} not found")
    
    # Extract chunk_size from manifest
    manifest = firmware.manifest
    if not manifest or "chunk_size" not in manifest:
        raise HTTPException(status_code=500, detail="Manifest missing chunk_size")
    
    chunk_size = manifest["chunk_size"]
    total_chunks = len(manifest.get("chunks", []))
    
    # Validate chunk_id
    if chunk_id < 0 or chunk_id >= total_chunks:
        raise HTTPException(status_code=404, detail=f"Chunk {chunk_id} not found (valid range: 0-{total_chunks-1})")
    
    # Calculate byte range for this chunk
    start_byte = chunk_id * chunk_size
    end_byte = start_byte + chunk_size
    
    # Read chunk from file
    try:
        with open(firmware.file_path, "rb") as f:
            f.seek(start_byte)
            chunk_data = f.read(chunk_size)
        
        if not chunk_data:
            raise HTTPException(status_code=404, detail=f"Chunk {chunk_id} is empty or beyond file size")
        
        # Return raw bytes
        from fastapi.responses import Response
        return Response(content=chunk_data, media_type="application/octet-stream")
    
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Firmware file not found on server")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading chunk: {str(e)}")

@app.get("/firmware")
def list_firmware(db: Session = Depends(get_db)):
    return db.query(models.Firmware).all()


@app.get("/health")
def health_check():
    return {"status": "ok"}
