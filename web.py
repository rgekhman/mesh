# pip install paho-mqtt meshtastic pycryptodome protobuf

import base64
import json
import struct

import paho.mqtt.client as mqtt
from Crypto.Cipher import AES
from google.protobuf.json_format import MessageToDict
from meshtastic.protobuf import mqtt_pb2, mesh_pb2, telemetry_pb2, portnums_pb2

BROKER = "mqtt.meshtastic.org"
PORT = 1883
USERNAME = "meshdev"
PASSWORD = "large4cats"

TOPIC = "msh/US/NY/hartsdale/2/e/LongFast/!cd2a3adf"

# IMPORTANT:
# Use a REAL channel PSK from your private channel export, not the public default AQ==
# unless you specifically know how your firmware maps that shorthand.
PSK_B64 = "+A3eEMY/DaanvfZebWAMFfhEc5MtRquL/qYBy4FLtts="

# def psk_from_b64(psk_b64: str) -> bytes:
#     key = base64.b64decode(psk_b64)

#     # Meshtastic docs say PSKs are 0, 16, or 32 bytes for actual crypto usage.
#     # If you use the public default AQ== shorthand, handle it outside this script.
#     if len(key) not in (16, 32):
#         raise ValueError(
#             f"Decoded PSK length is {len(key)} bytes. "
#             "Use a real private-channel PSK (16 or 32 bytes), not shorthand AQ==."
#         )
#     return key

def psk_from_b64(psk_b64: str) -> bytes:
    psk_b64 = psk_b64.strip()
    key = base64.b64decode(psk_b64)

    print("PSK_B64:", repr(psk_b64))
    print("Decoded key length:", len(key))
    print("Decoded key hex:", key.hex())

    if len(key) not in (16, 32):
        raise ValueError(
            f"Decoded PSK length is {len(key)} bytes. "
            "Expected 16 or 32 bytes."
        )
    return key

CHANNEL_KEY = psk_from_b64(PSK_B64)

def make_nonce(from_node: int, packet_id: int) -> bytes:
    # Based on Meshtastic firmware discussions, packet crypto uses AES-CTR with a nonce
    # built from packet id + from node, zero-padded to 16 bytes.
    # packet_id is treated as 64-bit little-endian in the nonce construction.
    nonce = bytearray(16)
    nonce[0:8] = struct.pack("<Q", packet_id)
    nonce[8:12] = struct.pack("<I", from_node)
    # last 4 bytes remain zero
    return bytes(nonce)

def decrypt_meshtastic_payload(channel_key: bytes, from_node: int, packet_id: int, ciphertext: bytes) -> bytes:
    nonce = make_nonce(from_node, packet_id)

    # PyCryptodome CTR mode wants nonce/counter pieces split.
    # Here we use the first 12 bytes as nonce prefix and 4-byte counter suffix starting at 0.
    prefix = nonce[:12]
    initial_counter = int.from_bytes(nonce[12:], "big")

    cipher = AES.new(
        channel_key,
        AES.MODE_CTR,
        nonce=prefix,
        initial_value=initial_counter,
    )
    return cipher.decrypt(ciphertext)

def parse_telemetry_payload(payload_bytes: bytes):
    t = telemetry_pb2.Telemetry()
    t.ParseFromString(payload_bytes)
    return MessageToDict(t, preserving_proto_field_name=True)

def on_connect(client, userdata, flags, reason_code, properties=None):
    print("Connected:", reason_code)
    client.subscribe(TOPIC)
    print("Subscribed:", TOPIC)

def on_message(client, userdata, msg):
    try:
        env = mqtt_pb2.ServiceEnvelope()
        env.ParseFromString(msg.payload)

        packet = env.packet

        # If already decoded, use it directly
        # if packet.HasField("decoded"):
        #     decoded = packet.decoded
        #     portnum_name = portnums_pb2.PortNum.Name(decoded.portnum)
        #     print(f"decoded packet portnum={portnum_name}")

        #     if decoded.portnum == portnums_pb2.TELEMETRY_APP:
        #         telemetry = parse_telemetry_payload(decoded.payload)
        #         print(json.dumps(telemetry, indent=2))
        #     elif decoded.portnum == portnums_pb2.NODEINFO_APP:
        #         pass                
        #     return

        if packet.HasField("decoded"):
            decoded = packet.decoded
            portnum_name = portnums_pb2.PortNum.Name(decoded.portnum)
            print(f"decoded packet portnum={portnum_name}")

            if decoded.portnum == portnums_pb2.TELEMETRY_APP:
                telemetry = parse_telemetry_payload(decoded.payload)
                print("TELEMETRY:")
                print(json.dumps(telemetry, indent=2))
            else:
                print(f"Decoded non-telemetry packet: {portnum_name}")
            return
        
        print(f"\nTOPIC: {msg.topic}  BYTES: {len(msg.payload)}")

        # Raw encrypted path
        if packet.HasField("encrypted"):
            from_node = getattr(packet, "from")

            plaintext = decrypt_meshtastic_payload(
                CHANNEL_KEY,
                from_node,
                packet.id,
                packet.encrypted,
            )

            try:
                data = mesh_pb2.Data()
                data.ParseFromString(plaintext)
            except Exception as e:
                print(f"Decrypted bytes could not parse as mesh_pb2.Data: {e}")
                print("Plaintext hex:", plaintext.hex())
                return

            portnum_name = portnums_pb2.PortNum.Name(data.portnum)
            print(f"decrypted packet from={from_node} id={packet.id} portnum={portnum_name}")

            if data.portnum == portnums_pb2.TELEMETRY_APP:
                telemetry = parse_telemetry_payload(data.payload)
                print("TELEMETRY:")
                print(json.dumps(telemetry, indent=2))
            else:
                print(f"Not telemetry: {portnum_name}")
            return


        print("Packet had neither decoded nor encrypted payload")

    except Exception as e:
        print("Decode/decrypt failed:", e)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.username_pw_set(USERNAME, PASSWORD)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, 60)
client.loop_forever()