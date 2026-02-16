# OTA Client Walkthrough & Design

## Overview
This document describes the lifecycle and workflow of the **OTA Client**. This client simulates an IoT device that listens for updates, downloads them, simulated installation, and reports status back to the server.

## 1. Client Lifecycle Walkthrough

### Step 1: Boot & Provisioning
*   **Action**: Client starts up (`main.py`).
*   **Behavior**:
    1.  Loads configuration (Device ID, Server URL).
    2.  Check for local firmware version (stored in a `version.txt`).
    3.  Connects to MQTT Broker.
*   **Status Report**: Publishes `{"state": "ONLINE", "version": "1.0.0"}` to `ota/device/{id}/status`.

### Step 2: Idle & Listening
*   **Action**: Client enters main loop.
*   **Behavior**:
    *   Subscribes to `ota/device/{id}/update`.
    *   Waits for messages.
    *   periodically sends heartbeats (optional).

### Step 3: Receiving Update Notification
*   **Event**: Server publishes Manifest to `ota/device/{id}/update`.
*   **Payload**:
    ```json
    {
      "version": "1.1.0",
      "url": "http://server:8000/firmware/1/download",
      "checksum": "abc123..."
    }
    ```
*   **Client Logic**:
    1.  Compares received `version` vs current `version`.
    2.  If new, begins Update Process.
    3.  Publishes Status: `{"state": "DOWNLOADING", "progress": 0}`.

### Step 4: Time to Update (The "Walkthrough")
1.  **Download**:
    *   Client performs HTTP GET to `url`.
    *   Streams content to a temporary file (`/tmp/upt_1.1.0.bin`).
    *   *Updates MQTT Status*: `{"state": "DOWNLOADING", "progress": 50}...`

2.  **Verification**:
    *   Client calculates SHA256 of downloaded file.
    *   Compares with `checksum` from Manifest.
    *   **If Mismatch**:
        *   Delete file.
        *   Publish `{"state": "FAILED", "error": "Checksum mismatch"}`.
        *   Abort.
    *   **If Match**: Proceed.

3.  **Installation (Simulated)**:
    *   Publish `{"state": "INSTALLING"}`.
    *   Simulate delay (sleep 2s).
    *   "Flash" the firmware (Write new version to `version.txt`).

4.  **Reboot**:
    *   Publish `{"state": "REBOOTING"}`.
    *   Restart client process (or simulate by reloading config).

5.  **Post-Update**:
    *   Client comes back online.
    *   Publishes `{"state": "SUCCESS", "version": "1.1.0"}`.

## 2. Technical Implementation (Python)
*   **Libraries**:
    *   `paho-mqtt`: For signaling.
    *   `requests`: For downloading firmware.
    *   `hashlib`: For verification.
*   **Storage**:
    *   `client/current_version.txt`: Persists simulated firmware version.
    *   `client/downloads/`: Directory for downloaded artifacts.

## 3. How to Run (Once Built)
## 4. Running on a Different System (Remote Client)
To run the client on a separate machine (e.g., a Raspberry Pi or another laptop) while the Server/Broker runs on your main machine:

1.  **Get Server IP**: Find the IP of your main machine (e.g., `192.168.1.5`).
2.  **Copy Files**: Transfer the `client/` folder and `version.txt` to the remote machine.
3.  **Install Dependencies**:
    ```bash
    pip install paho-mqtt requests cryptography
    ```
4.  **Run Client**:
    Point the client to your server's IP:
    ```bash
    python client/main.py --device-id device-002 --server http://192.168.1.5:8000 --broker 192.168.1.5
    ```

