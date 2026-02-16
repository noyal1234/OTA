import paho.mqtt.client as mqtt
import json
import logging
from .database import SessionLocal
from . import models

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("ota.log"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

class OTA_MQTT_Client:
    def __init__(self, broker_host="localhost", broker_port=8883):
        self.client = mqtt.Client()
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.client.tls_set(
            ca_certs="/home/noyalbastinbeny/Desktop/OTA/ca/ca.crt",
            certfile="/home/noyalbastinbeny/Desktop/OTA/ca/control_server.crt",
            keyfile="/home/noyalbastinbeny/Desktop/OTA/ca/control_server.key"
        )
        self.client.tls_insecure_set(False)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT Broker!")
            # Subscribe to all status topics
            client.subscribe("ota/device/+/status")
        else:
            logger.error(f"Failed to connect, return code {rc}")

    def on_message(self, client, userdata, msg):
        try:
            topic = msg.topic
            payload = json.loads(msg.payload.decode())
            logger.info(f"Received message on {topic}: {payload}")

            # Expected topic format:
            # ota/device/<device_id>/status
            parts = topic.split("/")
            if len(parts) != 4:
                return

            device_id = parts[2]    
            state = payload.get("state")

            if state == "SUCCESS":
                logger.info(f"Device {device_id} update successful. Clearing retained OTA.")
                self.mark_job_success(device_id)
                self.clear_update(device_id)

            elif state == "IDLE":
                # Device reports it's already on the target version
                # Clear the retained update to prevent continuous redelivery
                logger.info(f"Device {device_id} already up-to-date. Clearing retained OTA.")
                self.clear_update(device_id)

            elif state == "FAILED":
                logger.warning(f"Device {device_id} update failed.")
                # You might decide NOT to clear retain
                # so device retries on next reboot

        except Exception as e:
            logger.error(f"Error processing message: {e}")


    def start(self):
        try:
            # Use connect_async to avoid blocking the event loop on startup
            # if the broker is unreachable.
            self.client.connect_async(self.broker_host, self.broker_port, 60)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"Could not connect to MQTT Broker: {e}")

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def publish_update(self, device_id: str, manifest: dict):
        topic = f"ota/device/{device_id}/update"
        payload_str = json.dumps(manifest)
        self.client.publish(topic, payload_str, qos=1, retain=True)
        logger.info(f"Published update to {topic}")
    
    def clear_update(self, device_id: str):
        topic = f"ota/device/{device_id}/update"
        self.client.publish(topic, payload="", qos=1, retain=True)
        logger.info(f"Cleared retained update for {topic}")

    def mark_job_success(self, device_id: str):
        db = SessionLocal()
        try:
            job = (
                db.query(models.Job)
                .filter(models.Job.device_id == device_id)
                .order_by(models.Job.id.desc())
                .first()
            )

            if job:
                job.status = models.JobStatus.SUCCESS
                db.commit()
                logger.info(f"Marked job {job.id} as SUCCESS")

        except Exception as e:
            logger.error(f"DB update error: {e}")
        finally:
            db.close()



# Singleton instance
mqtt_service = OTA_MQTT_Client()
