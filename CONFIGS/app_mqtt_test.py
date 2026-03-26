import json
import time
import paho.mqtt.client as mqtt

BROKER = "test.mosquitto.org"
PORT = 1883
USERNAME = ""
PASSWORD = ""

TOPIC = "msh/US/2/json/mqtt/"          # ← correct command topic

payload = {
    "from": "!6985b5f4",                    # replace with a real node number (or any number you like)
    "type": "sendtext",
    "payload": "Hello from Python2!",
    "channel": 0
}

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✅ Connected to MQTT broker")
    else:
        print(f"❌ Connection failed with code {rc}")

def on_publish(client, userdata, mid):
    print(f"📤 Message published (mid={mid})")

client = mqtt.Client()
client.username_pw_set(USERNAME, PASSWORD)
client.on_connect = on_connect
client.on_publish = on_publish

client.connect(BROKER, PORT, keepalive=60)
client.loop_start()

time.sleep(1)          # give the connection a moment to settle

result = client.publish(TOPIC, json.dumps(payload), qos=0, retain=False)

# Better way than wait_for_publish() in this setup:
if result.rc == mqtt.MQTT_ERR_SUCCESS:
    print("Publish initiated successfully")
else:
    print(f"Publish failed with rc={result.rc}")

time.sleep(2)          # give the broker time to process

client.loop_stop()
client.disconnect()