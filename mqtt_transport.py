"""MQTT-transport for godkjent rapport-JSON over Tailscale."""
from dataclasses import dataclass
from hashlib import sha256
from ipaddress import ip_address, ip_network
import json
import os
from queue import Empty, Queue
import re
from secrets import token_hex
import socket
import sys
from sqlite3 import Error as DatabaseError
from threading import Event
from time import monotonic

import paho.mqtt.client as mqtt

REPORT_TOPIC = "loraedge/v4/reports"
ACK_PREFIX = "loraedge/v4/acks/"
TAILSCALE_NETWORKS = (ip_network("100.64.0.0/10"), ip_network("fd7a:115c:a1e0::/48"))
MAX_MESSAGE = 1_000_000
RECEIPT = re.compile(r"[0-9a-f]{32}")
KEY = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Broker:
    host: str
    port: int

    @property
    def destination(self):
        host = self.host.lower()
        if host == "localhost":
            host = "127.0.0.1"
        if ":" in host:
            host = f"[{host}]"
        return f"mqtt://{host}:{self.port}/{REPORT_TOPIC}"

    def address(self):
        if not 1 <= self.port <= 65535:
            raise ValueError("Ugyldig MQTT-port.")
        if self.host.lower() == "localhost":
            return "127.0.0.1"
        try:
            literal = ip_address(self.host)
        except ValueError:
            literal = None
        if literal is not None:
            if str(literal) == "127.0.0.1" or any(literal in network for network in TAILSCALE_NETWORKS):
                return str(literal)
            raise ValueError("MQTT-brokeren må bruke en Tailscale-IP eller 127.0.0.1.")
        if not self.host.lower().endswith(".ts.net"):
            raise ValueError("Bruk et Tailscale-navn under .ts.net, en Tailscale-IP eller localhost.")
        addresses = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        for _, _, _, _, address in sorted(addresses, key=lambda item: item[0] != socket.AF_INET):
            ip = ip_address(address[0])
            if any(ip in network for network in TAILSCALE_NETWORKS):
                return str(ip)
        raise ValueError("Tailscale-navnet peker ikke til en Tailscale-adresse.")


def new_client():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    username = os.environ.get("LORAEDGE_MQTT_USERNAME")
    password = os.environ.get("LORAEDGE_MQTT_PASSWORD")
    if password and not username:
        raise ValueError("Sett LORAEDGE_MQTT_USERNAME sammen med passordet.")
    if username:
        client.username_pw_set(username, password)
    client.connect_timeout = 5
    return client


def send_report(broker, payload, key, checksum, encode, timeout=20, *, save_copy):
    receipt = token_hex(16)
    topic = ACK_PREFIX + receipt
    subscribed = Event()
    messages = Queue(maxsize=1)

    def on_connect(client, userdata, flags, reason, properties):
        if not reason.is_failure:
            client.subscribe(topic, qos=1)

    def on_subscribe(client, userdata, mid, reasons, properties):
        if reasons and not any(reason.is_failure for reason in reasons):
            subscribed.set()

    def on_message(client, userdata, message):
        if message.retain or message.topic != topic or len(message.payload) > 2048:
            return
        try:
            answer = json.loads(message.payload)
            if (answer["idempotency_key"] == key and answer["sha256"] == checksum
                    and answer["receipt"] == receipt):
                code = answer["code"]
                if code in (200, 201, 409, 422) and not messages.full():
                    messages.put_nowait(code)
        except (ValueError, UnicodeError, TypeError, KeyError):
            pass

    try:
        client = new_client()
        client.on_connect = on_connect
        client.on_subscribe = on_subscribe
        client.on_message = on_message
        deadline = monotonic() + timeout
        client.connect(broker.address(), broker.port)
        client.loop_start()
        try:
            if not subscribed.wait(max(0, deadline - monotonic())):
                return "unconfirmed"
            outgoing = encode({"receipt": receipt, "idempotency_key": key, "payload": payload})
            if len(outgoing) > MAX_MESSAGE:
                return "rejected"
            try:
                save_copy(outgoing)
            except OSError:
                print("Kunne ikke skrive rapportkopi til json/. Sending avbrutt.", file=sys.stderr)
                return "unconfirmed"
            info = client.publish(REPORT_TOPIC, outgoing, qos=1, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                return "unconfirmed"
            # PUBACK fra Mosquitto er ikke en kvittering på registrering.
            code = messages.get(timeout=max(0, deadline - monotonic()))
            return {200: "already_delivered", 201: "delivered", 409: "conflict", 422: "rejected"}[code]
        finally:
            client.disconnect()
            client.loop_stop()
    except OSError:
        return "broker_unreachable"
    except (ValueError, Empty):
        return "unconfirmed"


def receive(broker, accept, encode):
    client = new_client()

    def on_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            print(f"Mosquitto avviste tilkoblingen: {reason}", flush=True)
            client.disconnect()
        else:
            client.subscribe(REPORT_TOPIC, qos=1)

    def on_subscribe(client, userdata, mid, reasons, properties):
        if not reasons or any(reason.is_failure for reason in reasons):
            print(f"Mosquitto avviste abonnementet på {REPORT_TOPIC}.", flush=True)
            client.disconnect()
        else:
            print(f"MQTT-mottaker lytter på {REPORT_TOPIC}", flush=True)

    def on_message(client, userdata, message):
        if message.retain or message.topic != REPORT_TOPIC or len(message.payload) > MAX_MESSAGE:
            return
        try:
            envelope = json.loads(message.payload)
            key, receipt, payload = envelope["idempotency_key"], envelope["receipt"], envelope["payload"]
            if not KEY.fullmatch(key) or not RECEIPT.fullmatch(receipt):
                return
            checksum = sha256(encode(payload)).hexdigest()
            code = accept(payload, key)
        except (KeyError, TypeError, ValueError, UnicodeError):
            return
        except (OSError, DatabaseError):
            print("Kunne ikke lagre MQTT-rapporten. Ingen lagringskvittering ble sendt.", flush=True)
            return
        client.publish(ACK_PREFIX + receipt, encode({
            "receipt": receipt, "idempotency_key": key, "sha256": checksum, "code": code,
        }), qos=1, retain=False)

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect(broker.address(), broker.port)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        client.disconnect()
