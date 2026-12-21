"""
server.py — Локальный сервер «Два Королевства» (PyGame LAN-версия)
"""

import socket
import threading
import json
import time
import uuid
import random
import logging

from constants import CommanderType, GAME_CONFIG, TerrainType
from models import Game, Player, GamePhase
from game_engine import GameEngine

logging.basicConfig(level=logging.INFO, format="[SERVER] %(message)s")

HOST = "0.0.0.0"
PORT = 5555

lock = threading.Lock()
rooms = {}         # room_id -> dict {game: Game, host_id: str, started: bool, ...}
connections = {}   # pid -> {conn, room_id, name, commander_choices, ready, plan_done}

ALL_COMMANDER_TYPES = list(CommanderType)


# ----------------------------------------------------------------------
#  УТИЛИТЫ
# ----------------------------------------------------------------------
def send_line(conn, obj):
    try:
        conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass


def serialize_territory(t):
    return {
        "name": t.name,
        "type": t.terrain_type.value,
        "owner_id": t.owner_id,
        "soldiers": t.soldiers,
        "points": t.point_value,
        "garrison": [
            {
                "name": c.name,
                "soldiers": c.soldiers,
                "level": c.level,
                "type": c.commander_type.name,
            }
            for c in t.garrison if c.soldiers > 0
        ],
    }


def serialize_game(game: Game):
    players = []
    for pid, p in game.players.items():
        players.append({
            "id": pid,
            "username": p.username,
            "country": p.country_name,
            "resources": p.resources,
            "points": p.total_points,
            "army": p.get_total_army(),
            "commanders": [
                {
                    "name": c.name,
                    "type": c.commander_type.name,
                    "soldiers": c.soldiers,
                    "location": c.location,
                    "level": c.level,
                    "planned_move": p.planned_moves.get(c.name),
                }
                for c in p.commanders.values()
            ],
        })
    territories = []
    for p in game.players.values():
        for t in p.territories.values():
            territories.append(serialize_territory(t))
    return {
        "type": "STATE",
        "game_id": game.game_id,
        "phase": game.phase.name,
        "round": game.round,
        "harvest": round(game.harvest_multiplier, 2),
        "players": players,
        "territories": territories,
        "connections": game.connections,
        "battle_logs": game.battle_logs[-1:] if game.battle_logs else [],
    }


def broadcast_room(room_id):
    with lock:
        room = rooms.get(room_id)
        if not room:
            return
        game = room["game"]
        if game:
            state = serialize_game(game)
        else:
            state = {"type": "LOBBY", "room_id": room_id,
                     "host_id": room["host_id"],
                     "players": room["players_info"]}
        conns = [connections[pid]["conn"] for pid in room["members"] if pid in connections]
    for c in conns:
        send_line(c, state)


def send_room_list(conn):
    with lock:
        lst = []
        for rid, r in rooms.items():
            lst.append({
                "id": rid,
                "name": r["name"],
                "players": len(r["members"]),
                "started": r["started"],
            })
    send_line(conn, {"type": "ROOM_LIST", "rooms": lst})


# ----------------------------------------------------------------------
#  ОБРАБОТКА СООБЩЕНИЙ
# ----------------------------------------------------------------------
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
            rooms[rid] = {
                "id": rid, "name": room_name, "host_id": pid,
                "members": [pid], "started": False, "game": None,
                "players_info": [{"id": pid, "name": name,
                                  "ready": False, "commanders": []}],
            }
            connections[pid]["room_id"] = rid
            connections[pid]["name"] = name
        broadcast_room(rid)

    elif t == "JOIN":
        rid = msg.get("room_id")
        name = (msg.get("name") or "Player")[:16]
        ok = False
        with lock:
            room = rooms.get(rid)
            if room and not room["started"] and len(room["members"]) < 2:
                room["members"].append(pid)
                room["players_info"].append({
                    "id": pid, "name": name, "ready": False, "commanders": []
                })
                connections[pid]["room_id"] = rid
                connections[pid]["name"] = name
                ok = True
        if ok:
            broadcast_room(rid)
        else:
            send_line(info["conn"], {"type": "ERROR", "msg": "Нельзя войти"})

    elif t == "LEAVE":
        leave_room(pid)

    elif t == "PICK_COMMANDERS":
        # Клиент присылает список из 5 CommanderType.name
        picks = msg.get("commanders", [])
        if not room:
            return
        with lock:
            for p in room["players_info"]:
                if p["id"] == pid:
                    p["commanders"] = picks[:5]
                    break
        broadcast_room(rid)

    elif t == "READY":
        if not room:
            return
        with lock:
            for p in room["players_info"]:
                if p["id"] == pid:
                    p["ready"] = bool(msg.get("value"))
                    break
        broadcast_room(rid)

    elif t == "START":
        if not room or room["host_id"] != pid:
            return
        with lock:
            if len(room["members"]) != 2:
                return
            if not all(p["ready"] for p in room["players_info"]):
                return
            if not all(len(p["commanders"]) == GAME_CONFIG["max_commanders"]
                       for p in room["players_info"]):
                send_line(info["conn"], {"type": "ERROR",
                                         "msg": "Каждый игрок должен выбрать 5 командиров"})
                return
            # Создаём игру
            game = Game(game_id=rid)
            p1_id, p2_id = room["members"][0], room["members"][1]
            p1_name = next(p["name"] for p in room["players_info"] if p["id"] == p1_id)
            p2_name = next(p["name"] for p in room["players_info"] if p["id"] == p2_id)
            game.add_player(p1_id, p1_name)
            game.add_player(p2_id, p2_name)
            p1_cmds = [CommanderType[n] for n in room["players_info"][0]["commanders"]]
            p2_cmds = [CommanderType[n] for n in room["players_info"][1]["commanders"]]
            GameEngine.setup_game(game, p1_id, p2_id, p1_cmds, p2_cmds)
            room["game"] = game
            room["started"] = True
        broadcast_room(rid)

    elif t == "PLAN":
        # Клиент присылает план: {moves: {cmd: terr}, recruits: {key: amount}}
        if not room or not room["game"]:
            return
        game = room["game"]
        with lock:
            p = game.get_player(pid)
            if not p:
                return
            moves = msg.get("moves", {})
            recruits = msg.get("recruits", {})
            p.planned_moves = dict(moves)
            p.planned_recruits = dict(recruits)
            connections[pid]["plan_done"] = False
        broadcast_room(rid)

    elif t == "END_PLAN":
        if not room or not room["game"]:
            return
        game = room["game"]
        with lock:
            connections[pid]["plan_done"] = True
            # Проверяем, все ли сдали план
            members = room["members"]
            all_done = all(connections.get(m, {}).get("plan_done") for m in members)
            if all_done:
                for m in members:
                    connections[m]["plan_done"] = False
                # Разрешаем ход
                result = GameEngine.end_planning_and_resolve(game)
                # Отправляем результат
                if result.get("finished"):
                    winner = result["winner"]
                    for m in members:
                        send_line(connections[m]["conn"], {
                            "type": "GAME_OVER",
                            "winner": winner,
                            "reason": "48 очков контроля или уничтожение армии",
                        })
                else:
                    for m in members:
                        send_line(connections[m]["conn"], {
                            "type": "ROUND_RESULT",
                            "incomes": result["incomes"],
                            "bonus_msgs": result["bonus_msgs"],
                            "round": result["round"],
                        })
        broadcast_room(rid)

    elif t == "SURRENDER":
        if not room or not room["game"]:
            return
        game = room["game"]
        winner = game.get_opponent_id(pid)
        game.phase = GamePhase.FINISHED
        with lock:
            for m in room["members"]:
                send_line(connections[m]["conn"], {
                    "type": "GAME_OVER", "winner": winner, "reason": "Сдача"
                })
        broadcast_room(rid)

    elif t == "MOVE":
        # Мгновенное обновление не требуется; оставлено для совместимости
        pass


# ----------------------------------------------------------------------
#  ВЫХОД И ОТКЛЮЧЕНИЕ
# ----------------------------------------------------------------------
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
        if pid in room["members"]:
            room["members"].remove(pid)
        room["players_info"] = [p for p in room["players_info"] if p["id"] != pid]
        if not room["members"]:
            rooms.pop(rid, None)
            return
        # если ушёл хост — назначаем нового
        if room["host_id"] == pid:
            room["host_id"] = room["members"][0]
        # если игра шла и кто-то вышел — победа оставшемуся
        if room.get("game") and room["game"].phase != GamePhase.FINISHED:
            game = room["game"]
            winner = game.get_opponent_id(pid)
            game.phase = GamePhase.FINISHED
            for m in room["members"]:
                if m in connections:
                    send_line(connections[m]["conn"], {
                        "type": "GAME_OVER",
                        "winner": winner,
                        "reason": "Игрок покинул игру",
                    })
    if rid:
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


# ----------------------------------------------------------------------
#  ПОТОК КЛИЕНТА
# ----------------------------------------------------------------------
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


# ----------------------------------------------------------------------
#  ФОНОВАЯ РАССЫЛКА
# ----------------------------------------------------------------------
def broadcaster():
    while True:
        time.sleep(0.05)
        with lock:
            ids = list(rooms.keys())
        for rid in ids:
            broadcast_room(rid)


# ----------------------------------------------------------------------
#  MAIN
# ----------------------------------------------------------------------
def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    logging.info(f"listening on {HOST}:{PORT}")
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
                "plan_done": False,
            }
        send_line(conn, {"type": "WELCOME", "id": pid})
        logging.info(f"+ {pid} from {addr}")
        threading.Thread(target=handle_client, args=(conn, addr, pid), daemon=True).start()


if __name__ == "__main__":
    main()