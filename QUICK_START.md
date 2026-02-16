# OTA System Quick Start Guide

## Prerequisites
```bash
# Stop system PostgreSQL to avoid port conflicts
sudo systemctl stop postgresql

# Ensure you're in the project directory
cd /home/noyalbastinbeny/Desktop/OTA
```

## 1. Start Infrastructure (MQTT Broker + PostgreSQL)
```bash
cd infrastructure
docker-compose up -d
cd ..
```

Verify services are running:
```bash
docker-compose -f infrastructure/docker-compose.yml ps
```

## 2. Start OTA Server
```bash
# Make sure virtual environment is activated
.venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 8000 --log-level info
```

Server will be available at `http://localhost:8000`

## 3. Start OTA Client
```bash
# In a new terminal
.venv/bin/python client/main.py --device-id device-001
```

For remote client:
```bash
.venv/bin/python client/main.py --device-id device-002 --server http://YOUR_SERVER_IP:8000 --broker YOUR_SERVER_IP
```

---

## API Endpoints (Postman/cURL)

### 1. Health Check
```bash
curl http://localhost:8000/health
```

**Response:**
```json
{"status": "ok"}
```

---

### 2. Register Device
```bash
curl -X POST "http://localhost:8000/devices/register?device_id=device-001&name=TestDevice"
```

**Response:**
```json
{
  "name": "TestDevice",
  "device_id": "device-001",
  "last_seen": "2026-02-06T09:30:00.000000",
  "current_version": "unknown",
  "status": "online"
}
```

---

### 3. Get Public Key
```bash
curl http://localhost:8000/auth/public-key
```

**Response:**
```json
{
  "key": "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA...\n-----END PUBLIC KEY-----\n"
}
```

---

### 4. Upload Firmware
```bash
curl -X POST \
  "http://localhost:8000/firmware/upload?version=2.1.0&hardware_model=device-001&chunk_size=1048576" \
  -F "file=@firmware_chunk_test.bin"
```

**Parameters:**
- `version` (required): Semantic version (e.g., "2.1.0")
- `hardware_model` (optional): Target hardware identifier (default: "default-model")
- `chunk_size` (optional): Chunk size in bytes (default: 1048576 = 1MB)

**Response:**
```json
{
  "id": 1,
  "version": "2.1.0",
  "file_path": "uploads/firmware_chunk_test.bin",
  "checksum": "b02ae7ee537ba48069daa7a2b37498591a5eae0fd1c6b12f54fc370c36123770",
  "signature": "RIMoh500sg0OuBoHF4U8V2NMg3...",
  "manifest": {
    "schema_version": 1,
    "firmware_version": "2.1.0",
    "hardware_model": "device-001",
    "chunk_size": 1048576,
    "hash_algo": "sha256",
    "chunks": [
      {"id": 0, "hash": "719cae17a7c2bc0ab5883f0904b8c6e404638cff831c4ec62feae4442f773989"},
      {"id": 1, "hash": "8cd6f2cc89e3150c95c0d4279194f2ad6ffa6b79b469728e599c1ccd69a4a296"}
    ],
    "full_image_hash": "b02ae7ee537ba48069daa7a2b37498591a5eae0fd1c6b12f54fc370c36123770",
    "created_at": "2026-02-06T09:24:02.097975Z",
    "signature": "RIMoh500sg0OuBoHF4U8V2NMg3..."
  },
  "created_at": "2026-02-06T09:24:02.098123"
}
```

---

### 5. Trigger OTA Update
```bash
curl -X POST "http://localhost:8000/updates/trigger/device-001?firmware_id=1"
```

**Parameters:**
- `device_id` (path): Target device identifier
- `firmware_id` (query): Firmware ID from upload response

**Response:**
```json
{
  "message": "Update triggered",
  "job_id": 1
}
```

**What happens:**
1. Server publishes manifest to MQTT topic `ota/device/device-001/update`
2. Client receives manifest via MQTT
3. Client verifies signature
4. Client downloads chunks with Range requests
5. Client verifies each chunk hash
6. Client verifies full image hash
7. Client simulates installation
8. Client publishes status to `ota/device/device-001/status`

---

### 6. Download Firmware (Manual)
```bash
curl -O http://localhost:8000/firmware/1/download
```

Supports HTTP Range requests for resumable downloads:
```bash
curl -H "Range: bytes=0-1048575" http://localhost:8000/firmware/1/download
```

---

## Postman Collection

### Import Settings
1. Create new Collection: "OTA System"
2. Base URL variable: `{{base_url}}` = `http://localhost:8000`

### Requests to Add:

#### 1. Health Check
- **Method**: GET
- **URL**: `{{base_url}}/health`

#### 2. Register Device
- **Method**: POST
- **URL**: `{{base_url}}/devices/register`
- **Params**: 
  - `device_id`: device-001
  - `name`: TestDevice

#### 3. Get Public Key
- **Method**: GET
- **URL**: `{{base_url}}/auth/public-key`
---

## Complete Workflow Example

```bash
# Terminal 1: Start Infrastructure
cd infrastructure && docker-compose up -d && cd ..

# Terminal 2: Start Server
.venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 8000 --log-level info

# Terminal 3: Start Client
.venv/bin/python client/main.py --device-id device-001

# Terminal 4: Execute Commands
# 1. Register device
curl -X POST "http://localhost:8000/devices/register?device_id=device-001"

# 2. Create test firmware (5MB random data)
dd if=/dev/urandom of=test_firmware.bin bs=1M count=5

# 3. Upload firmware
curl -X POST \
  "http://localhost:8000/firmware/upload?version=2.1.0&hardware_model=device-001" \
  -F "file=@test_firmware.bin"

# 4. Trigger update (watch Terminal 3 for client logs)
curl -X POST "http://localhost:8000/updates/trigger/device-001?firmware_id=1"

# 5. Verify client received and installed update
# Check client logs for:
# - "Manifest Signature Verified"
# - "Chunk X Verified and Written" (for each chunk)
# - "Successfully updated to 2.1.0!"

# 6. Verify downloaded file
sha256sum client/downloads/firmware_2.1.0.bin test_firmware.bin
```

---

## Troubleshooting

### Port 5432 already in use
```bash
sudo systemctl stop postgresql
```

### MQTT Connection Failed
```bash
# Check Mosquitto is running
docker-compose -f infrastructure/docker-compose.yml ps

# Check logs
docker-compose -f infrastructure/docker-compose.yml logs mqtt
```

### Database Schema Errors
```bash
# Delete and recreate database
rm ota_server.db
# Restart server - it will auto-create tables
```

### Client Not Receiving Updates
1. Check MQTT broker is running
2. Verify server logs for "Connected to MQTT Broker!"
3. Verify device is registered
4. Check client is connected ("Connected to MQTT Broker")
