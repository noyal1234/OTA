from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
import base64
import paho.mqtt.client as mqtt
import requests
import hashlib
import json
import time
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class OTAClient:
    def __init__(self, device_id, server_url, broker_host="localhost", broker_port=1883):
        self.device_id = device_id
        self.server_url = server_url.rstrip("/")
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.current_version = self.load_version()
        self.public_key = self.load_public_key()
        
        # Topics
        self.topic_update = f"ota/device/{self.device_id}/update"
        self.topic_status = f"ota/device/{self.device_id}/status"

        # MQTT Client
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def load_public_key(self):
        # 1. Try Local File
        try:
            with open("keys/public_key.pem", "rb") as f:
                logger.info("Loaded Public Key from local file.")
                return serialization.load_pem_public_key(f.read())
        except FileNotFoundError:
            logger.info("Local public key not found. Attempting to fetch from Server...")
        
        # 2. Try Fetching from Server (Dev/Bootstrap mode)
        try:
            r = requests.get(f"{self.server_url}/auth/public-key")
            if r.status_code == 200:
                key_pem = r.json().get("key")
                # Cache it locally
                os.makedirs("keys", exist_ok=True)
                with open("keys/public_key.pem", "w") as f:
                    f.write(key_pem)
                logger.info("Fetched and saved Public Key from Server.")
                return serialization.load_pem_public_key(key_pem.encode())
        except Exception as e:
            logger.warning(f"Could not fetch public key: {e}")

        logger.warning("Verification will fail if signature is present.")
        return None

    def load_version(self):
        try:
            with open("version.txt", "r") as f:
                return f.read().strip()
        except FileNotFoundError:
            return "1.0.0"

    def save_version(self, version):
        with open("version.txt", "w") as f:
            f.write(version)
        self.current_version = version

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT Broker")
            client.subscribe(self.topic_update)
            self.publish_status("ONLINE")
        else:
            logger.error(f"Failed to connect: {rc}")

    def on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            logger.info(f"Received update manifest: {payload}")
            self.handle_update(payload)
        except Exception as e:
            logger.error(f"Error processing message: {e}")

    def publish_status(self, state, **kwargs):
        status = {
            "state": state,
            "version": self.current_version,
            "device_id": self.device_id
        }
        status.update(kwargs)
        self.client.publish(self.topic_status, json.dumps(status))

    def handle_update(self, payload):
        # Unwrap payload
        manifest = payload.get("manifest")
        download_base_url = payload.get("download_url")
        
        if not manifest or not download_base_url:
            logger.error("Invalid payload received")
            return

        new_version = manifest.get("firmware_version")
        full_image_hash = manifest.get("full_image_hash")
        signature = manifest.get("signature")
        chunks = manifest.get("chunks", [])
        chunk_size = manifest.get("chunk_size")

        if new_version == self.current_version:
            logger.info(f"Already on version {new_version}.")
            self.publish_status("IDLE", message="Already up to date")
            return

        logger.info(f"Starting update to {new_version}...")
        self.publish_status("DOWNLOADING", progress=0)

        # 1. Verify Signature of the ENTIRE Manifest FIRST
        # This ensures all manifest fields (version, chunks, hash, etc.) are authentic
        if signature:
            logger.info("Verifying Manifest Signature...")
            if not self.verify_manifest_signature(manifest):
                logger.error("Manifest signature verification failed!")
                self.publish_status("FAILED", error="Signature mismatch")
                return
            logger.info("Manifest Signature Verified.")
        elif self.public_key:
             logger.warning("No signature provided but public key exists.")

        # 2. Download and Verify Chunks
        os.makedirs("downloads", exist_ok=True)
        local_filename = f"firmware_{new_version}.bin"
        save_path = os.path.join("downloads", local_filename)
        
        # Clear existing file to ensure clean write or strictly append if implementing resume logic properly
        # For safety/simplicity in this refactor, we overwrite
        with open(save_path, "wb") as f:
            pass

        total_chunks = len(chunks)
        for i, chunk in enumerate(chunks):
            chunk_id = chunk["id"]
            chunk_hash = chunk["hash"]
            
            # Calculate Range
            start_byte = chunk_id * chunk_size
            end_byte = start_byte + chunk_size - 1
            
            headers = {"Range": f"bytes={start_byte}-{end_byte}"}
            
            logger.info(f"Downloading Chunk {chunk_id} ({start_byte}-{end_byte})...")
            
            try:
                # We assume the server supports Range requests for the single file endpoint
                # In main.py, FastAPI FileResponse/StaticFiles supports this.
                r = requests.get(download_base_url, headers=headers)
                
                # Verify Range response
                if r.status_code not in [200, 206]:
                     logger.error(f"Failed to download chunk {chunk_id}: Status {r.status_code}")
                     self.publish_status("FAILED", error=f"Chunk {chunk_id} download failed")
                     return
                
                chunk_data = r.content
                
                # Verify Chunk Hash
                calculated_chunk_hash = hashlib.sha256(chunk_data).hexdigest()
                if calculated_chunk_hash != chunk_hash:
                    logger.error(f"Chunk {chunk_id} Hash Mismatch! Expected {chunk_hash}, got {calculated_chunk_hash}")
                    self.publish_status("FAILED", error=f"Chunk {chunk_id} verification failed")
                    return
                
                # Write Chunk
                with open(save_path, "ab") as f:
                    f.write(chunk_data)
                
                # Report Progress
                progress = int(((i + 1) / total_chunks) * 100)
                self.publish_status("DOWNLOADING", progress=progress)
                logger.info(f"Chunk {chunk_id} Verified and Written.")
                
            except Exception as e:
                logger.error(f"Error processing chunk {chunk_id}: {e}")
                self.publish_status("FAILED", error=str(e))
                return

        # 3. Final Verification (Full Image)
        logger.info("Verifying full image integrity...")
        if not self.verify_checksum(save_path, full_image_hash):
            logger.error("Full Image Checksum mismatch!")
            self.publish_status("FAILED", error="Full image checksum mismatch")
            return
        
        # Install
        self.publish_status("INSTALLING")
        self.simulate_install(new_version)

    def download_firmware(self, url):
        pass 

    def verify_manifest_signature(self, manifest):
        """Verify signature of entire manifest JSON"""
        if not self.public_key:
            logger.warning("No public key available for verification")
            return False
        
        try:
            # Extract signature (not part of signed payload)
            signature_b64 = manifest.get("signature")
            if not signature_b64:
                logger.error("Manifest missing signature")
                return False
            
            signature = base64.b64decode(signature_b64)
            
            # Create unsigned manifest copy
            unsigned_manifest = dict(manifest)
            unsigned_manifest.pop("signature")
            
            # Serialize with sorted keys (must match server)
            message = json.dumps(unsigned_manifest, sort_keys=True).encode()
            
            # Verify signature
            self.public_key.verify(signature, message)
            return True
            
        except Exception as e:
            logger.error(f"Manifest verification error: {e}")
            return False

    def verify_signature(self, checksum, signature_b64):
        """Legacy method - kept for compatibility"""
        if not self.public_key:
            return False
        try:
            signature = base64.b64decode(signature_b64)
            self.public_key.verify(signature, checksum.encode())
            return True
        except Exception as e:
            logger.error(f"Verification error: {e}")
            return False
            
    def verify_checksum(self, file_path, expected_checksum):
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        calculated = sha256_hash.hexdigest()
        logger.info(f"Calculated: {calculated}, Expected: {expected_checksum}")
        return calculated == expected_checksum

    def simulate_install(self, new_version):
        logger.info("Simulating installation (Writing to partition...)")
        time.sleep(2) # Simulate work
        
        logger.info("Rebooting...")
        self.publish_status("REBOOTING")
        time.sleep(1) 
        
        # Update local version
        self.save_version(new_version)
        
        logger.info(f"Successfully updated to {new_version}!")
        self.publish_status("SUCCESS", version=new_version)

    def start(self):
        try:
            self.client.connect(self.broker_host, self.broker_port, 60)
            self.client.loop_forever()
        except KeyboardInterrupt:
            logger.info("Stopping client...")
            self.client.disconnect()
        except Exception as e:
            logger.error(f"Connection error: {e}")
