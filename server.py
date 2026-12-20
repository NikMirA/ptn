import socket
import threading
import json
import time
import uuid

HOST = "0.0.0.0"
PORT = 5555

lock = threading.Lock()
rooms = {}
connections = {}

def send_line(conn, obj):
    try:
        conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass

def build_state(room):
    return {
        "type": "STATE",
        "room_id": room["id"],
        "room_name": room["name"],
        "host_id": room["host_id"],
        "started": room["started"],
        "players": [
            {
                "id": pid,
                "name": p["name"],
                "ready": p["ready"],
                "online": p.get("online", True),
                "symbol": p.get("symbol", ""),
            }
            for pid, p in room["players"].items()
        ],
        "board": room["board"],
        "turn": room["turn"],
        "winner": room["winner"],
        "chat": room["chat"][-5:],
    }

def broadcast_room(room_id):
    with lock:
        room = rooms.get(room_id)
        if not room:
            return
        state = build_state(room)
        conns = [connections[pid]["conn"] for pid in room["players"] if pid in connections]
    for c in conns:
        send_line(c, state)

def send_room_list(conn):
    with lock:
        lst = [
            {
                "id": rid,
                "name": r["name"],
                "players": len(r["players"]),
                "started": r["started"],
            }
            for rid, r in rooms.items()
        ]
    send_line(conn, {"type": "ROOM_LIST", "rooms": lst})

def new_room(room_id, name, host_id, host_name):
    return {
        "id": room_id,
        "name": name,
        "host_id": host_id,
        "started": False,
        "players": {
            host_id: {
                "name": host_name,
                "ready": False,
                "online": True,
                "symbol": "",
            }
        },
        "board": [""] * 9,
        "turn": "",
        "winner": "",
        "chat": [],
    }

def check_winner(board):
    lines = [
        (0, 1, 2), (3, 4, 5), (6, 7, 8),
        (0, 3, 6), (1, 4, 7), (2, 5, 8),
        (0, 4, 8), (2, 4, 6),
    ]
    for a, b, c in lines:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    if all(board):
        return "draw"
    return ""

def process_msg(pid, msg):
    t = msg.get("type")
    with lock:
        info = connections.get(pid)
        if not info:
            return
        rid = info["room_id"]
        room = rooms.get(rid) if rid else None

    if t == "SET_NAME":
        with lock:
            connections[pid]["name"] = msg.get("name", "Player")[:16]

    elif t == "LIST_ROOMS":
        send_room_list(info["conn"])

    elif t == "CREATE":
        name = (msg.get("name") or "Player")[:16]
        room_name = (msg.get("room_name") or f"{name}'s room")[:24]
        with lock:
            rid = uuid.uuid4().hex[:8]
            rooms[rid] = new_room(rid, room_name, pid, name)
            connections[pid]["room_id"] = rid
            connections[pid]["name"] = name
        broadcast_room(rid)

    elif t == "JOIN":
        rid = msg.get("room_id")
        name = (msg.get("name") or "Player")[:16]
        with lock:
            room = rooms.get(rid)
            ok = room and not room["started"] and len(room["players"]) < 2
            if ok:
                room["players"][pid] = {
                    "name": name,
                    "ready": False,
                    "online": True,
                    "symbol": "",
                }
                connections[pid]["room_id"] = rid
                connections[pid]["name"] = name
        if ok:
            broadcast_room(rid)
        else:
            send_line(info["conn"], {"type": "ERROR", "msg": "Нельзя войти"})

    elif t == "READY":
        if room and pid in room["players"]:
            with lock:
                room["players"][pid]["ready"] = bool(msg.get("value"))
            broadcast_room(rid)

    elif t == "KICK":
        if room and room["host_id"] == pid:
            target = msg.get("target")
            with lock:
                if target in room["players"] and target != pid:
                    nm = room["players"][target]["name"]
                    del room["players"][target]
                    room["chat"].append(f"Игрок {nm} выгнан")
                    if target in connections:
                        connections[target]["room_id"] = None
                        send_line(connections[target]["conn"], {"type": "KICKED"})
            broadcast_room(rid)

    elif t == "START":
        if room and room["host_id"] == pid:
            with lock:
                if len(room["players"]) == 2 and all(p["ready"] for p in room["players"].values()):
                    room["started"] = True
                    room["board"] = [""] * 9
                    room["winner"] = ""
                    ids = list(room["players"].keys())
                    room["players"][ids[0]]["symbol"] = "X"
                    room["players"][ids[1]]["symbol"] = "O"
                    room["turn"] = ids[0]
            broadcast_room(rid)

    elif t == "CELL":
        if room and room["started"] and not room["winner"]:
            idx = msg.get("idx")
            with lock:
                if (
                    0 <= idx <= 8
                    and room["board"][idx] == ""
                    and room["turn"] == pid
                ):
                    sym = room["players"][pid]["symbol"]
                    room["board"][idx] = sym
                    w = check_winner(room["board"])
                    if w:
                        room["winner"] = w
                        room["chat"].append(
                            "Ничья" if w == "draw" else f"Победил {sym}"
                        )
                    else:
                        # ход переходит другому
                        others = [p for p in room["players"] if p != pid]
                        if others:
                            room["turn"] = others[0]
            broadcast_room(rid)

    elif t == "LEAVE":
        leave_room(pid)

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
        nm = room["players"].get(pid, {}).get("name", "Player")
        room["players"].pop(pid, None)
        room["chat"].append(f"Игрок {nm} покинул игру")
        if not room["players"]:
            rooms.pop(rid, None)
            return
        if room["host_id"] == pid:
            room["host_id"] = next(iter(room["players"].keys()))
    broadcast_room(rid)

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

def disconnect(pid):
    with lock:
        info = connections.pop(pid, None)
    if info:
        try:
            info["conn"].close()
        except OSError:
            pass
        leave_room(pid)

def broadcaster():
    while True:
        time.sleep(0.05)
        with lock:
            ids = list(rooms.keys())
        for rid in ids:
            broadcast_room(rid)

def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    print(f"[SERVER] listening on {HOST}:{PORT}")
    threading.Thread(target=broadcaster, daemon=True).start()
    while True:
        conn, addr = srv.accept()
        pid = uuid.uuid4().hex[:8]
        with lock:
            connections[pid] = {
                "conn": conn,
                "addr": addr,
                "room_id": None,
                "name": "Player",
            }
        send_line(conn, {"type": "WELCOME", "id": pid})
        print(f"[+] {pid} from {addr}")
        threading.Thread(
            target=handle_client, args=(conn, addr, pid), daemon=True
        ).start()

if __name__ == "__main__":
    main()