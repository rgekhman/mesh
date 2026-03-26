#pip install paho-mqtt
import json
import signal
import sys
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = "mqtt.meshtastic.org"
PORT = 1883
USERNAME = "meshdev"
PASSWORD = "large4cats"

# Use the JSON topic, not /e/, for readable telemetry
TOPIC = "msh/US/2/json/LongFast/!cd2a3adf"

# Optional: keep packet IDs we've already seen, because duplicates can occur
seen_ids = set()


def ts_to_str(ts):
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().isoformat()
    except Exception:
        return str(ts)


def print_device_metrics(payload):
    dm = payload.get("deviceMetrics", {})
    print("  batteryLevel       :", dm.get("batteryLevel"))
    print("  voltage            :", dm.get("voltage"))
    print("  channelUtilization :", dm.get("channelUtilization"))
    print("  airUtilTx          :", dm.get("airUtilTx"))
    print("  uptimeSeconds      :", dm.get("uptimeSeconds"))


def print_environment_metrics(payload):
    em = payload.get("environmentMetrics", {})
    print("  temperature        :", em.get("temperature"))
    print("  relativeHumidity   :", em.get("relativeHumidity"))
    print("  barometricPressure :", em.get("barometricPressure"))
    print("  gasResistance      :", em.get("gasResistance"))
    print("  iaq                :", em.get("iaq"))
    print("  distance           :", em.get("distance"))
    print("  lux                :", em.get("lux"))
    print("  whiteLux           :", em.get("whiteLux"))
    print("  uvLux              :", em.get("uvLux"))
    print("  windDirection      :", em.get("windDirection"))
    print("  windSpeed          :", em.get("windSpeed"))
    print("  weight             :", em.get("weight"))


def on_connect(client, userdata, flags, reason_code, properties=None):
    print(f"Connected with result code: {reason_code}")
    client.subscribe(TOPIC)
    print(f"Subscribed to: {TOPIC}")


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except Exception as e:
        print(f"Could not parse JSON from {msg.topic}: {e}")
        print(msg.payload[:200])
        return

    packet_id = data.get("id")
    if packet_id is not None:
        if packet_id in seen_ids:
            return
        seen_ids.add(packet_id)

    msg_type = data.get("type")
    if msg_type != "telemetry":
        return

    print("\n=== TELEMETRY RECEIVED ===")
    print("topic     :", msg.topic)
    print("packet id :", packet_id)
    print("from      :", data.get("from"))
    print("sender    :", data.get("sender"))
    print("channel   :", data.get("channel"))
    print("to        :", data.get("to"))
    print("timestamp :", ts_to_str(data.get("timestamp", 0)))

    payload = data.get("payload", {})

    if "deviceMetrics" in payload:
        print("kind      : deviceMetrics")
        print_device_metrics(payload)
    elif "environmentMetrics" in payload:
        print("kind      : environmentMetrics")
        print_environment_metrics(payload)
    else:
        print("kind      : other telemetry")
        print(json.dumps(payload, indent=2))


def handle_exit(signum, frame):
    print("\nStopping...")
    sys.exit(0)


def main():
    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    # ADD AUTH HERE
    client.username_pw_set(USERNAME, PASSWORD)

    client.connect(BROKER, PORT, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()