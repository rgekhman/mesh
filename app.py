#
# Meshtastic MQTT Dashboard
# pip install -r requirements.txt

import json
import time
import queue
import threading
from datetime import datetime

import pandas as pd
import paho.mqtt.client as mqtt
import streamlit as st


BROKER = "192.168.1.171"
PORT = 1883
USERNAME = ""
PASSWORD = ""
TOPIC = "msh/US/2/json/LongSlow/!6985b5f4"
CLIENT_ID = "streamlit-mesh-dashboard"

NODE_MAP = {
    3442096863: "OrSensor01",
    1770370548: "OrGateway01",
    4156545660: "OrSensor02",
    40757589: "OrSensor03"
}

def get_node_name(node_id):
    return NODE_MAP.get(node_id, f"Unknown ({node_id})")

def safe_json_decode(payload: bytes):
    text = payload.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


class MqttRuntime:
    def __init__(self):
        self.queue = queue.Queue()
        self.connected = False
        self.started = False
        self.thread = None
        self.lock = threading.Lock()

    def on_connect(self, client, userdata, flags, rc, properties=None):
        self.connected = (rc == 0)
        if rc == 0:
            print(f"Connected to MQTT broker, subscribing to {TOPIC}")
            client.subscribe(TOPIC)
        else:
            print(f"MQTT connection failed with rc={rc}")

    def on_message(self, client, userdata, msg):
        data = safe_json_decode(msg.payload)
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "topic": msg.topic,
            "payload": data,
        }
        self.queue.put(record)

    def mqtt_worker(self):
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=CLIENT_ID,
        )

        if USERNAME:
            client.username_pw_set(USERNAME, PASSWORD)

        client.on_connect = self.on_connect
        client.on_message = self.on_message

        client.connect(BROKER, PORT, keepalive=60)
        client.loop_forever()

    def start_once(self):
        with self.lock:
            if self.started:
                return

            self.thread = threading.Thread(
                target=self.mqtt_worker,
                daemon=True,
                name="mqtt-background",
            )
            self.thread.start()
            self.started = True


@st.cache_resource
def get_mqtt_runtime():
    runtime = MqttRuntime()
    runtime.start_once()
    return runtime


def init_state():
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "last_update" not in st.session_state:
        st.session_state.last_update = None


def drain_queue(runtime: MqttRuntime):
    updated = False

    while not runtime.queue.empty():
        item = runtime.queue.get_nowait()
        st.session_state.messages.append(item)
        st.session_state.last_update = item["timestamp"]
        updated = True

    max_messages = 100
    if len(st.session_state.messages) > max_messages:
        st.session_state.messages = st.session_state.messages[-max_messages:]

    return updated


def flatten_message(msg):
    """Flatten message for dataframe display with Arrow-safe string values."""
    payload = msg.get("payload", {})
    row = {
        "timestamp": str(msg.get("timestamp", "")),
        "topic": str(msg.get("topic", "")),
    }

    if isinstance(payload, dict):
        for k, v in payload.items():
            if isinstance(v, (dict, list)):
                row[k] = json.dumps(v, ensure_ascii=False)
            elif v is None:
                row[k] = ""
            else:
                row[k] = str(v)
    else:
        row["payload"] = str(payload)

    return row


st.set_page_config(page_title="Meshtastic MQTT Dashboard", layout="wide")

runtime = get_mqtt_runtime()
init_state()
drain_queue(runtime)

st.title("Meshtastic MQTT Dashboard")
st.caption(f"Broker: {BROKER}:{PORT} | Topic: {TOPIC}")

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Messages received", len(st.session_state.messages))
with col2:
    st.metric("Last update", st.session_state.last_update or "No data yet")
with col3:
    st.metric("Queue size", runtime.queue.qsize())

# left, right = st.columns([2, 1])

# with left:
#     st.subheader("Message Table")
#     if st.session_state.messages:
#         rows = [flatten_message(m) for m in st.session_state.messages]
#         df = pd.DataFrame(rows).fillna("")
#         df = df.astype(str)
#         st.dataframe(df, width='stretch')
#     else:
#         st.info("Waiting for MQTT messages...")

# with right:
st.subheader("Latest Message")
st.write("Connected:", runtime.connected)
if st.session_state.messages:
    st.json(st.session_state.messages[-1]["payload"])
else:
    st.write("No message received yet.")

st.subheader("Raw Message Log")
if st.session_state.messages:
    for msg in reversed(st.session_state.messages[-100:]):
        with st.expander(f'{msg["timestamp"]} | {msg["topic"]}'):
            st.json(msg["payload"])

time.sleep(2)
st.rerun()