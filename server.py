import socket
import threading
import json
import time
import uuid

HOST = "0.0.0.0"
PORT = 5555

lock = threading.Lock()
# rooms: {room_id: {"name": str, "host_id": str, "players": {pid: {...}}, "started": bool}}
rooms = {}
# connections: {pid: {"conn": socket, "addr": addr, "room_id": str|None, "name": str}}
connections = {}

def send_line(conn, obj):
    try:
        conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass

def broadcast_room(room_id):
    with lock:
        room = rooms.get(room_id)
        if not room:
            return
        state = build_state(room)
        pids = list(room["players"].keys())
        conns = [connections[p]["conn"] for p in pids if p in connections]
    for c in conns:
        send_line(c, state)

def build_state(room):
    players = []
    for pid, p in room["players"].items():
        players.append({
            "id": pid,
            "name": p["name"],
            "ready": p["ready"],
            "x": p["x"],
            "y": p["y"],
            "online": p.get("online", True),
        })
    return {
        "type": "STATE",
        "room_id": room["id"],
        "room_name": room["name"],
        "host_id": room["host_id"],
        "started": room["started"],
        "players": players,
    }

def send_room_list(conn):
    with lock:
        lst = [{"id": rid, "name": r["name"], "players": len(r["players"]),
                "started": r["started"]} for rid, r in rooms.items()]
    send_line(conn, {"type": "ROOM_LIST", "rooms": lst})

def handle_client(conn, addr, pid):
    buf = b""
    try:
        while True:
            data = conn.recv(4096)
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line.decode("utf-8"))
                except Exception:
                    continue
                process_msg(pid, msg)
    except OSError:
        pass
    finally:
        disconnect(pid)

def process_msg(pid, msg):
    t = msg.get("type")
    with lock:
        conn_info = connections.get(pid)
        if not conn_info:
            return
        room_id = conn_info["room_id"]
        room = rooms.get(room_id) if room_id else None

    if t == "SET_NAME":
        with lock:
            connections[pid]["name"] = msg.get("name", "Player")
        return

    if t == "LIST_ROOMS":
        send_room_list(conn_info["conn"])
        return

    if t == "CREATE":
        name = msg.get("name", "Player")
        room_name = msg.get("room_name") or f"{name}'s room"
        with lock:
            rid = uuid.uuid4().hex[:8]
            rooms[rid] = {
                "id": rid, "name": room_name, "host_id": pid, "started": False,
                "players": {pid: {"name": name, "ready": False,
                                  "x": 0, "y": 0, "online": True}}
            }
            connections[pid]["room_id"] = rid
            connections[pid]["name"] = name
        broadcast_room(rid)
        return

    if t == "JOIN":
        rid = msg.get("room_id")
        name = msg.get("name", "Player")
        with lock:
            room = rooms.get(rid)
            if not room or room["started"]:
                send_line(conn_info["conn"], {"type": "ERROR", "msg": "Нельзя войти"})
                return
            room["players"][pid] = {"name": name, "ready": False,
                                    "x": 0, "y": 0, "online": True}
            connections[pid]["room_id"] = rid
            connections[pid]["name"] = name
        broadcast_room(rid)
        return

    if t == "READY":
        if room and pid in room["players"]:
            with lock:
                room["players"][pid]["ready"] = bool(msg.get("value"))
            broadcast_room(room_id)
        return

    if t == "KICK":
        with lock:
            if room and room["host_id"] == pid:
                target = msg.get("target")
                if target in room["players"] and target != pid:
                    room["players"].pop(target, None)
                    if target in connections:
                        connections[target]["room_id"] = None
                        send_line(connections[target]["conn"],
                                  {"type": "KICKED"})
                    broadcast_room(room_id)
        return

    if t == "START":
        with lock:
            if room and room["host_id"] == pid:
                if all(p["ready"] for p in room["players"].values()):
                    room["started"] = True
                    # раздадим стартовые позиции
                    for i, p in enumerate(room["players"].values()):
                        p["x"] = 100 + i * 60
                        p["y"] = 100
                    broadcast_room(room_id)
        return

    if t == "MOVE":
        if room and room["started"] and pid in room["players"]:
            with lock:
                room["players"][pid]["x"] = int(msg.get("x", 0))
                room["players"][pid]["y"] = int(msg.get("y", 0))
            broadcast_room(room_id)
        return

    if t == "LEAVE":
        leave_room(pid)
        return

def leave_room(pid):
    with lock:
        info = connections.get(pid)
        if not info:
            return
        rid = info["room_id"]
        info["room_id"] = None
        room = rooms.get(rid) if rid else None
        if not room:
            return
        room["players"].pop(pid, None)
        if not room["players"]:
            rooms.pop(rid, None)
            return
        if room["host_id"] == pid:
            # хост ушёл — назначаем нового
            room["host_id"] = next(iter(room["players"].keys()))
        broadcast_room(rid)

def disconnect(pid):
    with lock:
        info = connections.pop(pid, None)
    if info:
        try:
            info["conn"].close()
        except OSError:
            pass
        leave_room(pid)

def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    print(f"[SERVER] listening on {HOST}:{PORT}")
    while True:
        conn, addr = srv.accept()
        pid = uuid.uuid4().hex[:8]
        with lock:
            connections[pid] = {"conn": conn, "addr": addr,
                                "room_id": None, "name": "Player"}
        send_line(conn, {"type": "WELCOME", "id": pid})
        print(f"[+] {pid} from {addr}")
        threading.Thread(target=handle_client,
                         args=(conn, addr, pid), daemon=True).start()

if __name__ == "__main__":
    main()