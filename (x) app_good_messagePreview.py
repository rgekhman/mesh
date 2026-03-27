import streamlit as st
import paho.mqtt.client as mqtt
import json
from datetime import datetime
import time

st.set_page_config(page_title="Meshtastic MQTT", layout="wide", page_icon="📡")

st.title("📡 Meshtastic MQTT Dashboard")
st.caption("Broker: 192.168.1.171:1883 | Topic: msh/US/2/json/LongSlow/!6985b5f4")

_msg = ""


BROKER = "192.168.1.171"
PORT = 1883
TOPIC = "msh/US/2/json/LongSlow/!6985b5f4"

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "connected" not in st.session_state:
    st.session_state.connected = False
if "client" not in st.session_state:
    st.session_state.client = None

# ====================== MQTT CALLBACKS ======================
def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        client.subscribe(TOPIC)
        st.session_state.connected = True
        print(f"✅ SUCCESS: Connected and subscribed to {TOPIC}")
    else:
        print(f"❌ Failed to connect: reason_code={reason_code}")

def on_message(client, userdata, msg):
    # Minimal work in thread - just print for now to confirm reception
    try:
        payload_str = msg.payload.decode("utf-8", errors="replace")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Received message on {msg.topic}")
        print(f"Payload length: {len(payload_str)} characters")
        # Optional: print first 200 chars to see if it's JSON
        print(f"Preview: {payload_str[:200]}...")
        _msg = f"[{datetime.now().strftime('%H:%M:%S')}] {payload_str}"
        st.info(_msg)
    except Exception as e:
        print(f"on_message error: {e}")

def on_disconnect(client, userdata, reason_code, properties=None):
    st.session_state.connected = False
    print(f"⚠️ Disconnected (reason: {reason_code})")

# ====================== SIDEBAR ======================
with st.sidebar:
    st.header("Connection")
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔌 Connect", type="primary", use_container_width=True):
            if st.session_state.client is None or not st.session_state.connected:
                try:
                    client = mqtt.Client(
                        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                        client_id=f"streamlit-mesh-{int(time.time())}"
                    )
                    client.on_connect = on_connect
                    client.on_message = on_message
                    client.on_disconnect = on_disconnect

                    client.connect(BROKER, PORT, keepalive=60)
                    client.loop_start()
                    st.session_state.client = client
                    st.success("Connecting... Watch the terminal for messages")
                    time.sleep(1.5)
                    st.rerun()
                except Exception as e:
                    st.error(f"Connection error: {e}")

    with col2:
        if st.button("⛔ Disconnect", use_container_width=True):
            if st.session_state.client:
                try:
                    st.session_state.client.loop_stop()
                    st.session_state.client.disconnect()
                except:
                    pass
                st.session_state.client = None
                st.session_state.connected = False
            st.success("Disconnected")
            st.rerun()

    st.divider()
    status = "🟢 Connected" if st.session_state.connected else "🔴 Disconnected"
    st.metric("Status", status)

# ====================== MAIN UI ======================
st.subheader("📥 Live Messages")
if not st.session_state.messages:
    st.info("Connected? Check the terminal window.\n\n"
            "If you see 'Received message' lines but nothing here, the data is arriving — we just need to safely display it.")
else:
    #for msg in st.session_state.messages:
    #    st.text(msg)
    st.text(_msg)

# For now we show nothing in UI until we confirm data is arriving

st.caption("This version prints all incoming messages to the terminal to confirm reception.")

# Auto refresh
time.sleep(2 if st.session_state.connected else 1)
st.rerun()