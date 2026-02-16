# OTA Server Implementation Plan (Python)

## Overview
This document outlines the architecture, stages, and flow for the OTA (Over-The-Air) Server built with Python (FastAPI). The server acts as the control plane for managing firmware updates for IoT devices.

## 1. Technology Stack
- **Language:** Python 3.10+
- **Web Framework:** FastAPI (High performance, async support)
- **MQTT Client:** Eclipse Paho MQTT (Asyncio wrapper or background thread)
- **Database:** PostgreSQL (Metadata for devices, firmware, jobs)
- **ORM:** SQLAlchemy (Async)
- **Object Storage:** Local filesystem (or MinIO/S3 compliant)
- **Containerization:** Docker

## 2. System Stages & Flow

### Stage 1: Device Registration & Authentication
**Flow:**
1.  **Device** connects to OTA Server via HTTPS (initial provisioning) or MQTT.
2.  **Server** validates device credentials (API Key / Certificate).
3.  **Server** registers device in Postgres `devices` table (if new) or updates `last_seen`.
4.  **Server** assigns authorized MQTT topics to the device (ACLs).

### Stage 2: Firmware Management (Upload)
**Flow:**
1.  **Admin** uploads a new firmware binary (`firmware-v1.1.bin`) via REST API (`POST /api/firmware`).
2.  **Server** calculates SHA256 checksum and verifies signature (if provided).
3.  **Server** stores binary in Object Storage (e.g., `./uploads/` or S3).
4.  **Server** records metadata in Postgres `firmware` table (Version, Checksum, URL, DeviceCompat).

### Stage 3: Update Orchestration (The Push)
**Flow:**
1.  **Admin** triggers an update for a device group or single device via API (`POST /api/rollouts`).
2.  **Server** creates a `job` record in Postgres.
3.  **Server** publishes a notification to MQTT topic: `ota/device/{device_id}/update`.
    *   **Payload:** Manifest JSON (Version, URL, Checksum, Signature).
4.  **Device** (subscribed to topic) receives the message.

### Stage 4: Device Update & Telemetry
**Flow:**
1.  **Device** parses MQTT message and validates version.
2.  **Device** downloads firmware via HTTPS (`GET /api/firmware/{id}/download`).
3.  **Device** reports progress via MQTT `ota/device/{device_id}/status`.
    *   Status: `DOWNLOADING`, `VERIFYING`, `INSTALLING`, `REBOOTING`.
4.  **Server** listens to status topics and updates the `job` status in Postgres.

### Stage 5: Completion & Verification
**Flow:**
1.  **Device** reboots into new firmware.
2.  **Device** publishes `SUCCESS` status with new version number to MQTT.
3.  **Server** verifies the reported version matches the target version.
4.  **Server** marks the update job as `COMPLETED`.

## 3. Database Schema (Simplified)

- **Devices**: `id`, `name`, `current_version`, `last_seen`, `status`
- **Firmware**: `id`, `version`, `file_path`, `checksum`, `created_at`
- **Jobs**: `id`, `device_id`, `firmware_id`, `status` (PENDING, IN_PROGRESS, SUCCESS, FAILED)

## 4. API Endpoints

- `POST /devices/register`: Register a new device.
- `POST /firmware/upload`: Upload new firmware.
- `POST /updates/trigger`: Start an update for a device.
- `GET /updates/{job_id}/status`: Check update status.
