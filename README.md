# OTA (Over-The-Air) Update System

A complete over-the-air firmware update system for IoT devices built with Python, FastAPI, MQTT, and PostgreSQL. This project demonstrates a production-ready architecture for managing firmware updates across distributed IoT devices with secure delivery, verification, and status tracking.

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [API Documentation](#api-documentation)
- [Client Walkthrough](#client-walkthrough)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)

## Features

- **Secure Firmware Delivery**: Digital signatures and SHA256 checksum verification
- **Chunked Downloads**: Support for resumable downloads via HTTP Range requests
- **Real-time Status Tracking**: MQTT-based device status updates and telemetry
- **Device Management**: Register, monitor, and manage IoT devices
- **Async Architecture**: Built with FastAPI for high performance and scalability
- **Docker Support**: Containerized MQTT broker and PostgreSQL database
- **Simulated IoT Client**: Python-based client that simulates firmware update workflow
- **Comprehensive Logging**: Detailed logs for debugging and monitoring

## Architecture

The OTA system follows a three-tier architecture:

```
┌─────────────────────────────────────────────────────────────┐
│                     OTA Server (FastAPI)                    │
│  - Device Registration & Management                         │
│  - Firmware Upload & Storage                                │
│  - Update Orchestration                                     │
│  - Status Tracking & Telemetry                              │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ MQTT / HTTP
                              │
        ┌─────────────────────┴─────────────────────┐
        │                                           │
┌───────▼──────────┐                     ┌─────────▼──────────┐
│   MQTT Broker    │                     │   IoT Client       │
│  (Mosquitto)     │                     │   (Python)         │
│                  │                     │                    │
│ - Device Topics  │◄───Status Updates───┤ - Firmware Download│
│ - Update Notify  │                     │ - Verification     │
└──────────────────┘                     │ - Installation     │
        │                                │ - Reporting        │
        │                                └────────────────────┘
        │
┌───────▼──────────────────────────────┐
│      PostgreSQL Database             │
│  - Devices                           │
│  - Firmware Metadata                 │
│  - Update Jobs                       │
│  - Telemetry                         │
└──────────────────────────────────────┘
```

## Project Structure

```
OTA/
├── ca/                          # Certificate Authority files
│   └── (TLS/SSL certificates)
├── client/                      # IoT Client Application
│   ├── main.py                 # Client entry point
│   ├── current_version.txt     # Local firmware version
│   └── downloads/              # Downloaded firmware storage
├── server/                      # OTA Server Application
│   ├── main.py                 # FastAPI application
│   ├── models.py               # Database models
│   ├── schemas.py              # Request/response schemas
│   ├── database.py             # Database configuration
│   └── mqtt_handler.py         # MQTT integration
├── infrastructure/              # Docker Compose Configuration
│   ├── docker-compose.yml      # MQTT + PostgreSQL services
│   └── mosquitto/              # Mosquitto configuration
├── scripts/                     # Utility scripts
│   └── (Helper scripts)
├── QUICK_START.md              # Quick start guide
├── OTA_Server_Flow.md          # Server architecture documentation
├── Client_Walkthrough_Design.md # Client design documentation
├── version.txt                 # Project version
└── README.md                   # This file
```

## Prerequisites

### System Requirements

- Python 3.10 or higher
- Docker and Docker Compose
- Git

### Python Dependencies

```bash
paho-mqtt        # MQTT client
requests         # HTTP client
fastapi          # Web framework
uvicorn          # ASGI server
sqlalchemy       # ORM
psycopg2-binary  # PostgreSQL adapter
cryptography     # For signature verification
```

### Ports Required

- `8000` - OTA Server (FastAPI)
- `1883` - MQTT Broker (Mosquitto)
- `5432` - PostgreSQL Database

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/noyal1234/OTA.git
cd OTA
```

### 2. Set Up Python Environment

```bash
# Create virtual environment
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Stop System PostgreSQL (if running)

```bash
# On Linux/Mac
sudo systemctl stop postgresql

# On Windows, use Services management or:
net stop postgresql-x64-XX
```

### 4. Start Infrastructure Services

```bash
cd infrastructure
docker-compose up -d
cd ..

# Verify services are running
docker-compose -f infrastructure/docker-compose.yml ps
```

### 5. Start the OTA Server

```bash
.venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 8000 --log-level info
```

Server will be available at `http://localhost:8000`

### 6. Start the IoT Client (in a new terminal)

```bash
# Activate virtual environment first
source .venv/bin/activate

# Local client
.venv/bin/python client/main.py --device-id device-001

# Remote client (different machine)
.venv/bin/python client/main.py --device-id device-002 --server http://YOUR_SERVER_IP:8000 --broker YOUR_SERVER_IP
```

### 7. Test the Complete Workflow

```bash
# Terminal 4: Create test firmware (5MB random data)
dd if=/dev/urandom of=test_firmware.bin bs=1M count=5

# Register device
curl -X POST "http://localhost:8000/devices/register?device_id=device-001&name=TestDevice"

# Upload firmware
curl -X POST "http://localhost:8000/firmware/upload?version=2.1.0&hardware_model=device-001" \
  -F "file=@test_firmware.bin"

# Trigger update (watch Terminal 3 for client logs)
curl -X POST "http://localhost:8000/updates/trigger/device-001?firmware_id=1"
```

## API Documentation

### Health Check

```bash
curl http://localhost:8000/health
```

**Response:**
```json
{"status": "ok"}
```

### Register Device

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

### Get Public Key

```bash
curl http://localhost:8000/auth/public-key
```

**Response:**
```json
{
  "key": "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA...\n-----END PUBLIC KEY-----\n"
}
```

### Upload Firmware

```bash
curl -X POST \
  "http://localhost:8000/firmware/upload?version=2.1.0&hardware_model=device-001&chunk_size=1048576" \
  -F "file=@firmware_chunk_test.bin"
```

**Parameters:**
- `version` (required): Semantic version (e.g., "2.1.0")
- `hardware_model` (optional): Target hardware identifier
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

### Trigger OTA Update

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

### Download Firmware

```bash
# Standard download
curl -O http://localhost:8000/firmware/1/download

# Resume download with Range request
curl -H "Range: bytes=0-1048575" http://localhost:8000/firmware/1/download
```

## Client Walkthrough

The IoT client simulates a real device that receives and installs firmware updates. Here's the lifecycle:

### 1. Boot & Provisioning

- Loads device configuration (Device ID, Server URL)
- Reads local firmware version from `version.txt`
- Connects to MQTT broker
- Publishes online status: `{"state": "ONLINE", "version": "1.0.0"}`

### 2. Idle & Listening

- Subscribes to `ota/device/{device_id}/update`
- Waits for update notifications
- Sends periodic heartbeats (optional)

### 3. Receiving Update Notification

Server publishes manifest to MQTT topic with payload:
```json
{
  "version": "1.1.0",
  "url": "http://server:8000/firmware/1/download",
  "checksum": "abc123..."
}
```

Client compares version and begins update if newer.

### 4. Update Process

1. **Download**: Streams firmware from server with progress updates
2. **Verification**: Calculates SHA256 and compares with manifest checksum
3. **Installation**: Simulates firmware flashing (writes new version to `version.txt`)
4. **Reboot**: Simulates device restart
5. **Post-Update**: Comes back online and reports success

### 5. Status Reporting

Client publishes status updates to `ota/device/{device_id}/status`:
- `DOWNLOADING` - Firmware download in progress
- `INSTALLING` - Installation in progress
- `REBOOTING` - Device restarting
- `SUCCESS` - Update completed successfully
- `FAILED` - Update failed with error details

## Configuration

### Server Configuration

Edit `server/main.py` or environment variables:

```python
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
DATABASE_URL = "postgresql://user:password@localhost:5432/ota_db"
UPLOAD_DIR = "./uploads"
```

### Client Configuration

Pass arguments to `client/main.py`:

```bash
python client/main.py \
  --device-id device-001 \
  --server http://localhost:8000 \
  --broker localhost \
  --broker-port 1883
```

### MQTT Topics

**Device to Server:**
- `ota/device/{device_id}/status` - Device status updates

**Server to Device:**
- `ota/device/{device_id}/update` - Update notifications

## Troubleshooting

### Port 5432 Already in Use

```bash
# Stop system PostgreSQL
sudo systemctl stop postgresql

# Or kill the process
lsof -i :5432
kill -9 <PID>
```

### MQTT Connection Failed

```bash
# Check Mosquitto is running
docker-compose -f infrastructure/docker-compose.yml ps

# Check logs
docker-compose -f infrastructure/docker-compose.yml logs mqtt

# Restart MQTT
docker-compose -f infrastructure/docker-compose.yml restart mqtt
```

### Database Schema Errors

```bash
# Delete and recreate database
rm ota_server.db

# Or with Docker
docker-compose -f infrastructure/docker-compose.yml down -v
docker-compose -f infrastructure/docker-compose.yml up -d
```

### Client Not Receiving Updates

1. Verify MQTT broker is running: `docker-compose -f infrastructure/docker-compose.yml ps`
2. Check server logs for "Connected to MQTT Broker!"
3. Ensure device is registered: `curl http://localhost:8000/devices/register?device_id=device-001`
4. Verify client shows "Connected to MQTT Broker" in logs
5. Check MQTT topic subscription: `mosquitto_sub -h localhost -t 'ota/device/+/status'`

### Firmware Verification Failed

- Ensure the uploaded file matches the checksum
- Check that the server calculated the checksum correctly
- Verify the download completed without corruption
- Check network stability during download

## Development

### Running Tests

```bash
pytest tests/
```

### Building Docker Images

```bash
docker build -f server/Dockerfile -t ota-server:latest .
docker build -f client/Dockerfile -t ota-client:latest .
```

### Viewing Logs

```bash
# Server logs
tail -f server.log

# MQTT logs
docker-compose -f infrastructure/docker-compose.yml logs -f mqtt

# Database logs
docker-compose -f infrastructure/docker-compose.yml logs -f postgres
```

## Architecture Details

For detailed information about the system architecture, refer to:
- **[OTA_Server_Flow.md](OTA_Server_Flow.md)** - Server implementation and database schema
- **[Client_Walkthrough_Design.md](Client_Walkthrough_Design.md)** - Client lifecycle and technical details
- **[QUICK_START.md](QUICK_START.md)** - Detailed quick start with examples

## License

This project is provided as-is for educational and commercial use.

## Support

For issues, questions, or contributions, please refer to the project documentation or contact the maintainers.

---

**Project Version:** 1.0.0  
**Last Updated:** February 2026
