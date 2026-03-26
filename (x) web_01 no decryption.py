import json
import threading
from collections import deque
from datetime import datetime

import pandas as pd
import paho.mqtt.client as mqtt
import streamlit as st

# =========================
# Config
# =========================
BROKER = "mqtt.meshtastic.org"
PORT = 1883

# Put your working broker credentials here
USERNAME = "meshdev"
PASSWORD = "large4cats"

#TOPIC = "msh/US/2/json/LongFast/!cd2a3adf"
#TOPIC = "msh/US/NY/hartsdale/2/LongFast/!cd2a3adf"
TOPIC = "msh/US/2/json/#"

# Keep recent packets in memory
MAX_PACKETS = 200
MAX_POINTS = 200

# Shared state
lock = threading.Lock()
recent_packets = deque(maxlen=MAX_PACKETS)
seen_ids = set()

latest = {
    "sender": None,
    "timestamp": None,
    "batteryLevel": None,
    "voltage": None,
    "channelUtilization": None,
    "airUtilTx": None,
    "uptimeSeconds": None,
}

history = {
    "time": deque(maxlen=MAX_POINTS),
    "batteryLevel": deque(maxlen=MAX_POINTS),
    "voltage": deque(maxlen=MAX_POINTS),
    "channelUtilization": deque(maxlen=MAX_POINTS),
    "airUtilTx": deque(maxlen=MAX_POINTS),
}

mqtt_started = False


# =========================
# MQTT callbacks
# =========================
def on_connect(client, userdata, flags, reason_code, properties=None):
    print("Connected with result code:", reason_code)
    client.subscribe(TOPIC)
    print("Subscribed to:", TOPIC)


def on_message(client, userdata, msg):
    global latest


    print(msg.payload)

    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except Exception as e:
        print("JSON decode failed:", e)
        return

    packet_id = data.get("id")
    if packet_id is not None:
        with lock:
            if packet_id in seen_ids:
                return
            seen_ids.add(packet_id)

    if data.get("type") != "telemetry":
        return

    payload = data.get("payload", {})
    dm = payload.get("deviceMetrics", {})
    if not dm:
        return

    ts = data.get("timestamp")
    dt = datetime.fromtimestamp(ts) if ts else datetime.now()

    packet_row = {
        "time": dt,
        "sender": data.get("sender"),
        "from": data.get("from"),
        "packet_id": packet_id,
        "batteryLevel": dm.get("batteryLevel"),
        "voltage": dm.get("voltage"),
        "channelUtilization": dm.get("channelUtilization"),
        "airUtilTx": dm.get("airUtilTx"),
        "uptimeSeconds": dm.get("uptimeSeconds"),
        "topic": msg.topic,
    }

    with lock:
        recent_packets.appendleft(packet_row)

        latest = {
            "sender": packet_row["sender"],
            "timestamp": dt,
            "batteryLevel": packet_row["batteryLevel"],
            "voltage": packet_row["voltage"],
            "channelUtilization": packet_row["channelUtilization"],
            "airUtilTx": packet_row["airUtilTx"],
            "uptimeSeconds": packet_row["uptimeSeconds"],
        }

        history["time"].append(dt)
        history["batteryLevel"].append(packet_row["batteryLevel"])
        history["voltage"].append(packet_row["voltage"])
        history["channelUtilization"].append(packet_row["channelUtilization"])
        history["airUtilTx"].append(packet_row["airUtilTx"])


def start_mqtt():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(USERNAME, PASSWORD)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(BROKER, PORT, keepalive=60)
    client.loop_forever()


def ensure_mqtt_started():
    global mqtt_started
    if not mqtt_started:
        thread = threading.Thread(target=start_mqtt, daemon=True)
        thread.start()
        mqtt_started = True


# =========================
# Streamlit UI
# =========================
st.set_page_config(page_title="Meshtastic Telemetry Dashboard", layout="wide")
ensure_mqtt_started()

st.title("Meshtastic Telemetry Dashboard")
st.caption(f"Broker: {BROKER}:{PORT} | Topic: {TOPIC}")

refresh = st.sidebar.slider("Refresh every N seconds", 1, 10, 2)
show_rows = st.sidebar.slider("Rows to show", 10, 200, 50)

st.sidebar.markdown("### Notes")
st.sidebar.write("This view updates from the Meshtastic JSON MQTT topic.")

with lock:
    latest_copy = latest.copy()
    packets_df = pd.DataFrame(list(recent_packets))
    chart_df = pd.DataFrame(
        {
            "time": list(history["time"]),
            "batteryLevel": list(history["batteryLevel"]),
            "voltage": list(history["voltage"]),
            "channelUtilization": list(history["channelUtilization"]),
            "airUtilTx": list(history["airUtilTx"]),
        }
    )

c1, c2, c3, c4 = st.columns(4)
c1.metric("Battery %", latest_copy["batteryLevel"] if latest_copy["batteryLevel"] is not None else "-")
c2.metric("Voltage", latest_copy["voltage"] if latest_copy["voltage"] is not None else "-")
c3.metric("Channel Utilization", latest_copy["channelUtilization"] if latest_copy["channelUtilization"] is not None else "-")
c4.metric("Air Util TX", latest_copy["airUtilTx"] if latest_copy["airUtilTx"] is not None else "-")

c5, c6 = st.columns(2)
with c5:
    st.markdown("**Latest sender**")
    st.write(latest_copy["sender"] or "-")
with c6:
    st.markdown("**Last packet time**")
    st.write(str(latest_copy["timestamp"]) if latest_copy["timestamp"] else "-")

st.markdown("## Charts")
if not chart_df.empty:
    chart_df = chart_df.set_index("time")

    st.markdown("**Voltage**")
    st.line_chart(chart_df["voltage"])

    st.markdown("**Battery Level**")
    st.line_chart(chart_df["batteryLevel"])

    st.markdown("**Channel Utilization**")
    st.line_chart(chart_df["channelUtilization"])

    st.markdown("**Air Util TX**")
    st.line_chart(chart_df["airUtilTx"])
else:
    st.info("Waiting for telemetry packets...")

st.markdown("## Recent packets")
if not packets_df.empty:
    st.dataframe(packets_df.head(show_rows), use_container_width=True)
else:
    st.info("No telemetry received yet.")

st.markdown("## Raw topic")
st.code(TOPIC)

# Auto-refresh
st.markdown(
    f"""
    <script>
        setTimeout(function() {{
            window.location.reload();
        }}, {refresh * 1000});
    </script>
    """,
    unsafe_allow_html=True,
)