import argparse
from ota_client import OTAClient

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OTA Client Simulator")
    parser.add_argument("--device-id", default="device-001", help="Unique Device ID")
    parser.add_argument("--server", default="http://localhost:8000", help="OTA Server URL")
    parser.add_argument("--broker", default="localhost", help="MQTT Broker Host")
    
    args = parser.parse_args()

    print(f"Starting OTA Client: {args.device_id}")
    print(f"Server: {args.server}, Broker: {args.broker}")
    
    client = OTAClient(
        device_id=args.device_id, 
        server_url=args.server,
        broker_host=args.broker
    )
    client.start()
