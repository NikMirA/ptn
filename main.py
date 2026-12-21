# 192.168.1.160

"""
client.py — PyGame-клиент «Два Королевства» (LAN-версия)
Явные кнопки управления: покупка солдат, перемещение командиров, передача солдат.
Командиры под объектами — человечки, кликабельны.
"""

"""

import socket
import threading
import json
import sys
import pygame

# ==== НАСТРОЙКИ ====
SERVER_IP = "127.0.0.1"   # на ПК-2 поменять на IP ПК-1
PORT = 5555
# ===================

from constants import CommanderType, COMMANDERS, TerrainType, GAME_CONFIG

pygame.init()
W, H = 1400, 860
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Два Королевства — LAN")
clock = pygame.time.Clock()

font_sm = pygame.font.SysFont("segoeui", 14)
font_md = pygame.font.SysFont("segoeui", 18)
font_lg = pygame.font.SysFont("segoeui", 26)
font_xl = pygame.font.SysFont("segoeui", 34)

# --- Сеть ---
sock = None
running = True
my_id = None
my_name = "Player"
scene = "menu"
room_list = []
lobby_state = None
game_state = None
game_over_info = None

# --- Ввод ---
input_active = None
input_text = ""
room_name_input = ""

# --- Выбор командиров ---
all_cmd_types = list(CommanderType)
my_picks = []
cmd_scroll = 0
CMD_CARD_W, CMD_CARD_H = 250, 90
CMD_COLS = 4
CMD_ROWS_VISIBLE = 5

# --- Карта ---
MAP_POS = {
    "Столица_1":   (150, 430),
    "Крепость1_1": (270, 230),
    "Крепость2_1": (270, 620),
    "Город1_1":    (460, 160),
    "Город2_1":    (460, 430),
    "Город3_1":    (460, 700),
    "Деревня1_1":  (640, 260),
    "Деревня2_1":  (640, 430),
    "Деревня3_1":  (640, 600),

    "Столица_2":   (1250, 430),
    "Крепость1_2": (1130, 230),
    "Крепость2_2": (1130, 620),
    "Город1_2":    (940, 160),
    "Город2_2":    (940, 430),
    "Город3_2":    (940, 700),
    "Деревня1_2":  (760, 260),
    "Деревня2_2":  (760, 430),
    "Деревня3_2":  (760, 600),
}
RADIUS_UNIT = 22

cam_x, cam_y = 0.0, 0.0
cam_zoom = 1.0
MIN_ZOOM, MAX_ZOOM = 0.4, 2.2
dragging = False
drag_start = (0, 0)
drag_cam_start = (0.0, 0.0)

selected_territory = None
selected_commander = None
planned_moves = {}
planned_recruits = {}
planned_transfers = {}    # {"cmd:Имя": +N / -N} — для сервера (не используется в текущей версии сервера)
recruit_amount = 10
ui_hits = []
pending_clicks = []
chat_log = []
waiting_opponent = False
show_commanders = False
show_battle_history = False
terr_debug_printed = False
mode = "idle"             # idle | move_commander | transfer_to_commander | transfer_between_cmd
pending_transfer_from = None
pending_transfer_target_cmd = None
cmd_picker_list = []      # список командиров для «Передать другому»
show_cmd_picker = False


# ----------------------------------------------------------------------
#  СЕТЬ
# ----------------------------------------------------------------------
def connect():
    global sock
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((SERVER_IP, PORT))


def send(msg):
    try:
        sock.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass


def push_chat(text):
    chat_log.append(text)
    del chat_log[:-8]


def recv_loop():
    global my_id, room_list, lobby_state, game_state, scene
    global game_over_info, waiting_opponent, terr_debug_printed
    buf = b""
    while running:
        try:
            data = sock.recv(8192)
        except OSError:
            break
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
            t = msg.get("type")
            if t == "WELCOME":
                my_id = msg["id"]
                send({"type": "SET_NAME", "name": my_name})
            elif t == "ROOM_LIST":
                room_list = msg["rooms"]
            elif t == "LOBBY":
                lobby_state = msg
                in_room = any(p["id"] == my_id for p in msg.get("players", []))
                if in_room:
                    if scene in ("menu", "rooms"):
                        scene = "lobby"
                    elif scene not in ("pick_commanders", "lobby"):
                        scene = "lobby"
            elif t == "STATE":
                game_state = msg
                if not terr_debug_printed and msg.get("territories"):
                    names = [tt["name"] for tt in msg["territories"]]
                    print("[CLIENT] TERR NAMES:", names[:5], "... total:", len(names))
                    terr_debug_printed = True
                if msg["phase"] in ("PLANNING", "RESOLUTION", "INCOME", "FINISHED"):
                    if scene != "game":
                        scene = "game"
                        waiting_opponent = False
                        planned_moves.clear()
                        planned_recruits.clear()
            elif t == "ROUND_RESULT":
                waiting_opponent = False
                push_chat(f"Раунд {msg.get('round')} завершён.")
                for b in msg.get("bonus_msgs", []):
                    push_chat(b)
                planned_moves.clear()
                planned_recruits.clear()
            elif t == "GAME_OVER":
                game_over_info = {"winner": msg.get("winner"), "reason": msg.get("reason", "")}
                scene = "game_over"
            elif t == "ERROR":
                push_chat(f"Ошибка: {msg.get('msg')}")


# ----------------------------------------------------------------------
#  КАМЕРА
# ----------------------------------------------------------------------
def world_to_screen(wx, wy):
    return int(wx * cam_zoom + cam_x), int(wy * cam_zoom + cam_y)


def screen_to_world(sx, sy):
    return (sx - cam_x) / cam_zoom, (sy - cam_y) / cam_zoom


# ----------------------------------------------------------------------
#  UI-УТИЛИТЫ
# ----------------------------------------------------------------------
def draw_button(rect, text, base=(50, 90, 140), hover=(70, 130, 180),
                text_color=(255, 255, 255), f=None, disabled=False,
                action=None, payload=None):
    mouse = pygame.mouse.get_pos()
    if disabled:
        color = (80, 80, 80)
        text_color = (150, 150, 150)
    else:
        color = hover if rect.collidepoint(mouse) else base
    pygame.draw.rect(screen, color, rect, border_radius=6)
    f = f or font_md
    t = f.render(text, True, text_color)
    screen.blit(t, (rect.x + rect.w // 2 - t.get_width() // 2,
                    rect.y + rect.h // 2 - t.get_height() // 2))
    if action and not disabled:
        ui_hits.append((rect, action, payload))


def draw_text(text, pos, color=(230, 230, 230), f=None):
    screen.blit((f or font_md).render(text, True, color), pos)


def wrap_text(text, f, max_w):
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if f.size(test)[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def resolve_territory_name(name: str, t: dict, my_id=None):
    if name in MAP_POS:
        return name
    base = name.split("_")[0]
    owner = t.get("owner_id")
    if owner in (1, 2):
        cand = f"{base}_{owner}"
        if cand in MAP_POS:
            return cand
    if my_id is not None:
        side = "1" if owner == my_id else "2"
        cand = f"{base}_{side}"
        if cand in MAP_POS:
            return cand
    for suffix in ("_1", "_2"):
        cand = f"{base}{suffix}"
        if cand in MAP_POS:
            return cand
    return None


# ----------------------------------------------------------------------
#  РИСОВАНИЕ КОМАНДИРА (человечек)
# ----------------------------------------------------------------------
def draw_commander_person(sx, sy, selected=False, scale=1.0):
    """Голова + тело, цвет — жёлтый при выборе, иначе голубой."""
    body_color = (255, 220, 60) if selected else (120, 200, 255)
    # голова
    pygame.draw.circle(screen, body_color, (sx, sy - int(10 * scale)), int(5 * scale))
    # тело
    pygame.draw.rect(screen, body_color,
                     (sx - int(6 * scale), sy - int(4 * scale),
                      int(12 * scale), int(12 * scale)), border_radius=2)
    # ноги
    pygame.draw.line(screen, body_color, (sx - 3, sy + int(8 * scale)),
                     (sx - 5, sy + int(14 * scale)), 2)
    pygame.draw.line(screen, body_color, (sx + 3, sy + int(8 * scale)),
                     (sx + 5, sy + int(14 * scale)), 2)


# ----------------------------------------------------------------------
#  СЦЕНЫ
# ----------------------------------------------------------------------
def draw_menu():
    draw_text("Два Королевства", (W // 2 - 160, 60), f=font_xl)
    draw_text("Имя:", (W // 2 - 160, 180))
    pygame.draw.rect(screen, (60, 70, 100), (W // 2 - 160, 210, 320, 40), border_radius=6)
    draw_text(input_text if input_active == "name" else my_name,
              (W // 2 - 150, 220), (255, 255, 255))
    draw_text("Название комнаты:", (W // 2 - 160, 280))
    pygame.draw.rect(screen, (60, 70, 100), (W // 2 - 160, 310, 320, 40), border_radius=6)
    draw_text(room_name_input or "(авто)", (W // 2 - 150, 320), (255, 255, 255))
    draw_button(pygame.Rect(W // 2 - 160, 400, 320, 50), "Найти игру", action="list_rooms")
    draw_button(pygame.Rect(W // 2 - 160, 470, 320, 50), "Создать игру", action="create_room")


def draw_rooms():
    draw_button(pygame.Rect(20, 20, 140, 40), "< Назад", action="back_menu")
    draw_button(pygame.Rect(W - 180, 20, 160, 40), "Обновить", action="list_rooms")
    draw_text("Активные комнаты:", (W // 2 - 120, 60), f=font_lg)
    if not room_list:
        draw_text("Пусто. Создайте комнату.", (W // 2 - 120, 120))
    for i, r in enumerate(room_list):
        row = pygame.Rect(W // 2 - 300, 130 + i * 60, 600, 50)
        pygame.draw.rect(screen, (50, 60, 90), row, border_radius=8)
        status = "идёт" if r["started"] else "открыта"
        color = (200, 120, 120) if r["started"] else (150, 220, 150)
        draw_text(f"{r['name']}  —  игроков: {r['players']}  [{status}]",
                  (row.x + 12, row.y + 12), color=color)
        if not r["started"]:
            ui_hits.append((row, "join_room", r["id"]))


def draw_lobby():
    draw_text("Лобби", (20, 20), f=font_lg)
    if not lobby_state:
        return
    draw_text(f"Комната: {lobby_state.get('name', '')}", (20, 60), f=font_md)
    draw_text("Игроки:", (20, 110), f=font_md)
    for i, p in enumerate(lobby_state.get("players", [])):
        y = 150 + i * 50
        role = " (хост)" if p["id"] == lobby_state.get("host_id") else ""
        color = (120, 230, 120) if p["id"] == my_id else (200, 200, 255)
        ready = "ГОТОВ" if p["ready"] else "не готов"
        picks = len(p.get("commanders", []))
        draw_text(f"{p['name']}{role} — {ready}, командиров: {picks}/5", (40, y), color)

    draw_button(pygame.Rect(20, H - 140, 300, 50), "Выбрать 5 командиров", action="open_pick")
    me = next((p for p in lobby_state.get("players", []) if p["id"] == my_id), None)
    if me:
        label = "Отменить готовность" if me["ready"] else "Готов"
        draw_button(pygame.Rect(20, H - 80, 300, 50), label, action="toggle_ready")
    if lobby_state.get("host_id") == my_id:
        can_start = (len(lobby_state.get("players", [])) == 2
                     and all(p["ready"] for p in lobby_state["players"])
                     and all(len(p["commanders"]) == 5 for p in lobby_state["players"]))
        draw_button(pygame.Rect(W - 320, H - 80, 300, 50), "Начать игру",
                    base=(50, 130, 70) if can_start else (70, 70, 70),
                    disabled=not can_start, action="start_game")
    draw_button(pygame.Rect(W - 320, H - 140, 300, 50), "Выйти",
                base=(140, 50, 50), hover=(200, 70, 70), action="leave_room")


def draw_pick_commanders():
    draw_text("Выбор 5 командиров", (20, 20), f=font_lg)
    draw_text(f"Выбрано: {len(my_picks)}/5", (20, 60), f=font_md)
    start_x, start_y = 40, 110
    visible = CMD_COLS * CMD_ROWS_VISIBLE
    for idx in range(cmd_scroll, min(len(all_cmd_types), cmd_scroll + visible)):
        ct = all_cmd_types[idx]
        col = (idx - cmd_scroll) % CMD_COLS
        row = (idx - cmd_scroll) // CMD_COLS
        x = start_x + col * (CMD_CARD_W + 15)
        y = start_y + row * (CMD_CARD_H + 15)
        card = pygame.Rect(x, y, CMD_CARD_W, CMD_CARD_H)
        selected = ct in my_picks
        pygame.draw.rect(screen, (70, 110, 70) if selected else (50, 60, 90),
                         card, border_radius=8)
        stats = COMMANDERS[ct]
        draw_text(stats.name, (x + 10, y + 6), (255, 255, 255), font_md)
        lines = wrap_text(stats.description, font_sm, CMD_CARD_W - 20)[:3]
        for li, ln in enumerate(lines):
            draw_text(ln, (x + 10, y + 30 + li * 16), (200, 200, 200), font_sm)
        ui_hits.append((card, "toggle_pick", ct))

    draw_button(pygame.Rect(W - 180, 20, 140, 40), "Вниз", action="scroll_down")
    draw_button(pygame.Rect(W - 340, 20, 140, 40), "Вверх", action="scroll_up")
    draw_button(pygame.Rect(20, H - 80, 200, 50), "< Назад", action="back_lobby")
    draw_button(pygame.Rect(W - 240, H - 80, 220, 50), "Подтвердить",
                base=(50, 130, 70) if len(my_picks) == 5 else (70, 70, 70),
                disabled=len(my_picks) != 5, action="confirm_picks")


def draw_commanders_overlay():
    if not game_state:
        return
    me = next((p for p in game_state["players"] if p["id"] == my_id), None)
    if not me:
        return
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    screen.blit(overlay, (0, 0))
    box = pygame.Rect(200, 80, W - 400, H - 160)
    pygame.draw.rect(screen, (35, 40, 60), box, border_radius=12)
    pygame.draw.rect(screen, (90, 100, 140), box, 2, border_radius=12)
    draw_text("Мои командиры", (box.x + 20, box.y + 15), (255, 255, 255), font_lg)

    y = box.y + 60
    for c in me.get("commanders", []):
        try:
            ct = CommanderType[c["type"]]
            stats = COMMANDERS[ct]
        except Exception:
            continue
        line = f"{c['name']}  —  ур. {c['level']}, солдат: {c['soldiers']}, локация: {c['location']}"
        draw_text(line, (box.x + 20, y), (255, 220, 120), font_md)
        y += 24
        for ln in wrap_text(stats.description, font_sm, box.w - 40)[:2]:
            draw_text(ln, (box.x + 30, y), (200, 200, 200), font_sm)
            y += 16
        y += 10
        if y > box.y + box.h - 60:
            break

    draw_button(pygame.Rect(box.x + box.w - 160, box.y + box.h - 50, 140, 36),
                "Закрыть", action="close_commanders")


def draw_battle_history_overlay():
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 200))
    screen.blit(overlay, (0, 0))
    box = pygame.Rect(150, 60, W - 300, H - 120)
    pygame.draw.rect(screen, (30, 35, 55), box, border_radius=12)
    pygame.draw.rect(screen, (90, 100, 140), box, 2, border_radius=12)
    draw_text("История боёв", (box.x + 20, box.y + 15), (255, 255, 255), font_lg)

    y = box.y + 60
    logs = game_state.get("battle_logs", []) if game_state else []
    for rep in reversed(logs[-10:]):
        desc = rep.get("description", "")
        for ln in wrap_text(desc, font_sm, box.w - 40):
            draw_text(ln, (box.x + 20, y), (255, 220, 160), font_sm)
            y += 18
            if y > box.y + box.h - 60:
                break
        y += 8
        if y > box.y + box.h - 60:
            break

    draw_button(pygame.Rect(box.x + box.w - 160, box.y + box.h - 50, 140, 36),
                "Закрыть", action="close_history")


def draw_cmd_picker_overlay():
    """Окно выбора командира, которому передать солдат."""
    global cmd_picker_list
    if not cmd_picker_list:
        return
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    screen.blit(overlay, (0, 0))
    box = pygame.Rect(350, 180, W - 700, H - 360)
    pygame.draw.rect(screen, (35, 40, 60), box, border_radius=12)
    pygame.draw.rect(screen, (90, 100, 140), box, 2, border_radius=12)
    draw_text("Кому передать солдат?", (box.x + 20, box.y + 15), (255, 255, 255), font_lg)

    y = box.y + 60
    for c in cmd_picker_list:
        rect = pygame.Rect(box.x + 20, y, box.w - 40, 30)
        pygame.draw.rect(screen, (55, 65, 95), rect, border_radius=4)
        draw_text(f"{c['name']} ({c['soldiers']})", (rect.x + 10, rect.y + 6),
                  (255, 255, 255), font_md)
        ui_hits.append((rect, "picker_select", c["name"]))
        y += 36

    draw_button(pygame.Rect(box.x + box.w - 160, box.y + box.h - 50, 140, 36),
                "Отмена", action="close_picker")


def draw_game():
    if not game_state:
        return

    terr_by_name = {t["name"]: t for t in game_state.get("territories", [])}
    me = next((p for p in game_state["players"] if p["id"] == my_id), None)

    # --- Связи ---
    for name, neighbors in game_state.get("connections", {}).items():
        if name not in MAP_POS:
            continue
        wx1, wy1 = MAP_POS[name]
        sx1, sy1 = world_to_screen(wx1, wy1)
        for nb in neighbors:
            if nb not in MAP_POS:
                continue
            wx2, wy2 = MAP_POS[nb]
            if name < nb:
                sx2, sy2 = world_to_screen(wx2, wy2)
                pygame.draw.line(screen, (0, 120, 120), (sx1, sy1), (sx2, sy2), 2)

    # --- Объекты ---
    for name, t in terr_by_name.items():
        key = resolve_territory_name(name, t, my_id)
        if key is None:
            continue
        wx, wy = MAP_POS[key]
        sx, sy = world_to_screen(wx, wy)
        try:
            ttype = TerrainType(str(t["type"]).lower())
        except Exception:
            ttype = TerrainType.VILLAGE
        r = max(12, int(ttype.radius_units * RADIUS_UNIT * cam_zoom))
        owner = t["owner_id"]
        if owner == my_id:
            color = (220, 40, 40)
        elif owner is None:
            color = (140, 140, 140)
        else:
            color = (40, 70, 220)

        if key == selected_territory:
            pygame.draw.circle(screen, (255, 255, 0), (sx, sy), r + 5, 3)

        # подсветка соседних объектов для перемещения
        if selected_commander and me:
            cmd = next((c for c in me["commanders"] if c["name"] == selected_commander), None)
            if cmd and cmd["location"] in MAP_POS:
                if key in game_state.get("connections", {}).get(cmd["location"], []):
                    pygame.draw.circle(screen, (100, 220, 255), (sx, sy), r + 8, 2)

        pygame.draw.circle(screen, color, (sx, sy), r)
        pygame.draw.circle(screen, (255, 255, 255), (sx, sy), r, 2)
        label = key.split("_")[0]
        draw_text(label, (sx - 30, sy - r - 20), (255, 255, 255), font_sm)
        if t.get("soldiers", 0) > 0:
            draw_text(str(t["soldiers"]), (sx - 10, sy - 10), (255, 255, 255), font_md)

        # --- командиры под объектом (человечки) ---
        if owner == my_id and t.get("garrison"):
            n = len(t["garrison"])
            start_x = sx - 20 * (n - 1)
            for i, c in enumerate(t["garrison"]):
                px = start_x + i * 40
                py = sy + r + 26
                sel = (selected_commander == c["name"])
                draw_commander_person(px, py, selected=sel, scale=1.0)
                draw_text(f"{c['name']} ({c['soldiers']})",
                          (px - 40, py + 14), (255, 255, 200), font_sm)
                hit = pygame.Rect(px - 22, py - 18, 44, 48)
                ui_hits.append((hit, "select_commander", c["name"]))

    # --- Предпросмотр перемещений ---
    if me:
        for cname, target in planned_moves.items():
            cmd = next((c for c in me["commanders"] if c["name"] == cname), None)
            if cmd and cmd["location"] in MAP_POS and target in MAP_POS:
                wx1, wy1 = MAP_POS[cmd["location"]]
                wx2, wy2 = MAP_POS[target]
                sx1, sy1 = world_to_screen(wx1, wy1)
                sx2, sy2 = world_to_screen(wx2, wy2)
                dist = max(1, int(((sx2 - sx1) ** 2 + (sy2 - sy1) ** 2) ** 0.5))
                steps = dist // 12
                for s in range(0, steps, 2):
                    px = sx1 + (sx2 - sx1) * s / steps
                    py = sy1 + (sy2 - sy1) * s / steps
                    pygame.draw.circle(screen, (255, 220, 0), (int(px), int(py)), 3)
                pygame.draw.polygon(screen, (255, 60, 60),
                                    [(sx2, sy2), (sx2, sy2 - 22), (sx2 + 22, sy2 - 11)])

    # --- Правая панель ---
    panel = pygame.Rect(W - 360, 0, 360, H)
    pygame.draw.rect(screen, (40, 45, 65), panel)
    pygame.draw.line(screen, (90, 100, 130), (panel.x, 0), (panel.x, H), 2)

    opp = next((p for p in game_state["players"] if p["id"] != my_id), None)
    y = 10
    if me:
        draw_text(f"{me['username']} ({me['country']})", (panel.x + 10, y), (255, 180, 180), font_md); y += 24
        draw_text(f"Ресурсы: {me['resources']}", (panel.x + 10, y), (255, 255, 255), font_md); y += 24
        draw_text(f"Очки: {me['points']} / {GAME_CONFIG['victory_points']}", (panel.x + 10, y), (255, 255, 255), font_md); y += 24
        draw_text(f"Армия: {me['army']}", (panel.x + 10, y), (255, 255, 255), font_md); y += 28
    if opp:
        draw_text(f"Противник: {opp['username']}", (panel.x + 10, y), (180, 200, 255), font_md); y += 24
        draw_text(f"Очки: {opp['points']}  Армия: {opp['army']}", (panel.x + 10, y), (180, 200, 255), font_md); y += 30

    draw_text(f"Раунд {game_state['round']}, фаза: {game_state['phase']}", (panel.x + 10, y), (255, 255, 180), font_sm); y += 24

    draw_button(pygame.Rect(panel.x + 10, y, 150, 30), "Командиры",
                base=(60, 90, 160), hover=(80, 120, 200), f=font_sm,
                action="show_commanders")
    draw_button(pygame.Rect(panel.x + 170, y, 150, 30), "История",
                base=(60, 90, 160), hover=(80, 120, 200), f=font_sm,
                action="show_history")
    y += 40

    # выбор количества
    draw_text(f"Шаг покупки/передачи: {recruit_amount}", (panel.x + 10, y), (200, 200, 200), font_sm); y += 22
    draw_button(pygame.Rect(panel.x + 10, y, 50, 28), "-", base=(90, 70, 70), f=font_sm, action="recruit_minus")
    draw_button(pygame.Rect(panel.x + 70, y, 50, 28), "+", base=(90, 90, 70), f=font_sm, action="recruit_plus")
    y += 36

    # Информация о выбранном объекте
    if selected_territory and selected_territory in terr_by_name:
        t = terr_by_name[selected_territory]
        draw_text(f"Объект: {selected_territory}", (panel.x + 10, y), (255, 255, 255), font_md); y += 26
        draw_text(f"Тип: {t['type']}, Очки: {t['points']}", (panel.x + 10, y), (220, 220, 220), font_sm); y += 22
        draw_text(f"Гарнизон: {t['soldiers']} солдат", (panel.x + 10, y), (220, 220, 220), font_sm); y += 22

        if me and t["owner_id"] == my_id:
            draw_button(pygame.Rect(panel.x + 10, y, 160, 28), "Купить в объект",
                        base=(40, 120, 60), hover=(60, 160, 80), f=font_sm,
                        action="buy_territory", payload=(selected_territory, recruit_amount))
            y += 36

            # Передача объект → выбранный командир
            if selected_commander and any(c["name"] == selected_commander for c in t["garrison"]):
                draw_button(pygame.Rect(panel.x + 10, y, 160, 28),
                            f"Объект → {selected_commander} ({recruit_amount})",
                            base=(60, 100, 160), hover=(80, 130, 200), f=font_sm,
                            action="transfer_obj_to_cmd",
                            payload=(selected_territory, selected_commander, recruit_amount))
                y += 36
                draw_button(pygame.Rect(panel.x + 10, y, 160, 28),
                            f"{selected_commander} → Объект ({recruit_amount})",
                            base=(60, 100, 160), hover=(80, 130, 200), f=font_sm,
                            action="transfer_cmd_to_obj",
                            payload=(selected_territory, selected_commander, recruit_amount))
                y += 36

        if selected_territory:
            draw_button(pygame.Rect(panel.x + 180, y - 36, 160, 28),
                        "Переместить командира",
                        base=(140, 90, 40), hover=(180, 120, 60), f=font_sm,
                        action="start_move_commander")

    # Информация о выбранном командире
    if selected_commander and me:
        c = next((cc for cc in me["commanders"] if cc["name"] == selected_commander), None)
        if c:
            draw_text(f"Командир: {c['name']}", (panel.x + 10, y), (255, 220, 120), font_md); y += 24
            draw_text(f"Ур: {c['level']}  Солдаты: {c['soldiers']}  Локация: {c['location']}",
                      (panel.x + 10, y), (220, 220, 220), font_sm); y += 22
            draw_button(pygame.Rect(panel.x + 10, y, 160, 28), "Купить командиру",
                        base=(40, 120, 60), hover=(60, 160, 80), f=font_sm,
                        action="buy_commander", payload=(selected_commander, recruit_amount))
            y += 36

            # Передача другому командиру в том же объекте
            t_obj = terr_by_name.get(c["location"])
            if t_obj and len(t_obj.get("garrison", [])) > 1:
                draw_button(pygame.Rect(panel.x + 180, y - 36, 160, 28),
                            "Передать другому",
                            base=(60, 100, 160), hover=(80, 130, 200), f=font_sm,
                            action="open_cmd_picker")
                y += 36

    phase = game_state.get("phase")
    can_plan = phase == "PLANNING"
    if waiting_opponent:
        draw_text("Ожидание второго игрока...", (panel.x + 10, H - 150), (255, 220, 120), font_sm)
    draw_button(pygame.Rect(panel.x + 10, H - 120, 150, 40), "Конец хода",
                base=(40, 120, 60), hover=(60, 160, 80),
                disabled=not can_plan or waiting_opponent, action="end_plan")
    draw_button(pygame.Rect(panel.x + 170, H - 120, 150, 40), "Сдаться",
                base=(140, 50, 50), hover=(200, 70, 70), action="surrender")

    cy = H - 74
    for msg in chat_log[-4:]:
        draw_text(msg[:50], (panel.x + 10, cy), (255, 220, 120), font_sm)
        cy += 18

    if show_commanders:
        draw_commanders_overlay()
    if show_battle_history:
        draw_battle_history_overlay()
    if show_cmd_picker:
        draw_cmd_picker_overlay()


def draw_game_over():
    screen.fill((20, 20, 30))
    draw_text("ИГРА ЗАВЕРШЕНА", (W // 2 - 140, H // 2 - 80), (255, 255, 255), font_xl)
    if game_over_info:
        winner = game_over_info.get("winner")
        if winner == my_id:
            txt, color = "ПОБЕДА!", (120, 230, 120)
        elif winner == -1:
            txt, color = "НИЧЬЯ", (240, 200, 80)
        else:
            txt, color = "ПОРАЖЕНИЕ", (240, 80, 80)
        draw_text(txt, (W // 2 - 60, H // 2 - 20), color, font_lg)
        draw_text(f"Причина: {game_over_info.get('reason', '')}",
                  (W // 2 - 200, H // 2 + 30), (220, 220, 220), font_md)
    draw_button(pygame.Rect(W // 2 - 100, H // 2 + 100, 200, 50), "В меню", action="back_menu")


# ----------------------------------------------------------------------
#  ДЕЙСТВИЯ
# ----------------------------------------------------------------------
def handle_action(action, payload):
    global scene, lobby_state, game_state, game_over_info
    global selected_territory, selected_commander, recruit_amount, my_name
    global input_active, input_text, waiting_opponent, cmd_scroll
    global show_commanders, show_battle_history, mode
    global pending_transfer_from, pending_transfer_target_cmd
    global cmd_picker_list, show_cmd_picker

    if action == "list_rooms":
        send({"type": "LIST_ROOMS"})
        scene = "rooms"
    elif action == "create_room":
        name = (input_text.strip() if input_active == "name" else my_name) or "Player"
        my_name = name
        send({"type": "CREATE", "name": name,
              "room_name": room_name_input.strip() or f"{name}'s room"})
    elif action == "back_menu":
        if scene in ("game", "game_over"):
            send({"type": "LEAVE"})
            game_state = None
            game_over_info = None
        scene = "menu"
        send({"type": "LIST_ROOMS"})
    elif action == "join_room":
        send({"type": "JOIN", "room_id": payload, "name": my_name})
    elif action == "open_pick":
        me = next((p for p in lobby_state.get("players", []) if p["id"] == my_id), None)
        if me and me.get("commanders"):
            my_picks[:] = [CommanderType[n] for n in me["commanders"]]
        scene = "pick_commanders"
    elif action == "back_lobby":
        scene = "lobby"
    elif action == "toggle_ready":
        me = next((p for p in lobby_state.get("players", []) if p["id"] == my_id), None)
        if me:
            send({"type": "READY", "value": not me["ready"]})
    elif action == "start_game":
        send({"type": "START"})
    elif action == "leave_room":
        send({"type": "LEAVE"})
        lobby_state = None
        scene = "menu"
        send({"type": "LIST_ROOMS"})
    elif action == "toggle_pick":
        ct = payload
        if ct in my_picks:
            my_picks.remove(ct)
        elif len(my_picks) < 5:
            my_picks.append(ct)
    elif action == "scroll_down":
        max_scroll = max(0, len(all_cmd_types) - CMD_COLS * CMD_ROWS_VISIBLE)
        cmd_scroll = min(max_scroll, cmd_scroll + CMD_COLS)
    elif action == "scroll_up":
        cmd_scroll = max(0, cmd_scroll - CMD_COLS)
    elif action == "confirm_picks":
        if len(my_picks) == 5:
            send({"type": "PICK_COMMANDERS", "commanders": [c.name for c in my_picks]})
            scene = "lobby"
    elif action == "recruit_minus":
        recruit_amount = max(1, recruit_amount - 5)
    elif action == "recruit_plus":
        recruit_amount = min(200, recruit_amount + 5)
    elif action == "buy_territory":
        terr_name, amount = payload
        key = f"Terr:{terr_name}"
        planned_recruits[key] = planned_recruits.get(key, 0) + amount
    elif action == "select_commander":
        selected_commander = None if selected_commander == payload else payload
        if selected_commander:
            # при выборе командира автоматически открываем его объект
            me = next((p for p in game_state["players"] if p["id"] == my_id), None) if game_state else None
            if me:
                cmd = next((c for c in me["commanders"] if c["name"] == selected_commander), None)
                if cmd:
                    selected_territory = cmd["location"]
        mode = "idle"
    elif action == "buy_commander":
        cname, amount = payload
        key = f"Cmd:{cname}"
        planned_recruits[key] = planned_recruits.get(key, 0) + amount
    elif action == "start_move_commander":
        if selected_commander:
            mode = "move_commander"
            push_chat("Выберите объект для перемещения командира")
    elif action == "end_plan":
        send({"type": "PLAN", "moves": planned_moves, "recruits": planned_recruits})
        send({"type": "END_PLAN"})
        planned_moves.clear()
        planned_recruits.clear()
        selected_commander = None
        waiting_opponent = True
        mode = "idle"
    elif action == "surrender":
        send({"type": "SURRENDER"})
    elif action == "show_commanders":
        show_commanders = True
    elif action == "close_commanders":
        show_commanders = False
    elif action == "show_history":
        show_battle_history = True
    elif action == "close_history":
        show_battle_history = False
    elif action == "open_cmd_picker":
        if selected_commander and game_state:
            me = next((p for p in game_state["players"] if p["id"] == my_id), None)
            if me:
                cmd = next((c for c in me["commanders"] if c["name"] == selected_commander), None)
                if cmd:
                    t = next((tt for tt in game_state["territories"] if tt["name"] == cmd["location"]), None)
                    if t:
                        cmd_picker_list = [c for c in t.get("garrison", [])
                                           if c["name"] != selected_commander]
                        show_cmd_picker = True
    elif action == "close_picker":
        show_cmd_picker = False
        cmd_picker_list = []
    elif action == "picker_select":
        # Выбран командир для передачи — сохраняем
        pending_transfer_target_cmd = payload
        show_cmd_picker = False
        push_chat(f"Передать {selected_commander} → {payload} ({recruit_amount})")
        # В текущем сервере нет передачи командир-командир, поэтому просто фиксируем выбор
        mode = "transfer_between_cmd"


# ----------------------------------------------------------------------
#  ЗАПУСК
# ----------------------------------------------------------------------
connect()
threading.Thread(target=recv_loop, daemon=True).start()

while running:
    clock.tick(60)

    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

        elif e.type == pygame.KEYDOWN:
            if scene == "menu":
                if input_active == "name":
                    if e.key == pygame.K_BACKSPACE:
                        input_text = input_text[:-1]
                    elif e.key == pygame.K_RETURN:
                        my_name = input_text.strip() or "Player"
                        input_active = None
                        send({"type": "SET_NAME", "name": my_name})
                    elif e.unicode.isprintable() and len(input_text) < 16:
                        input_text += e.unicode
                elif input_active == "room_name":
                    if e.key == pygame.K_BACKSPACE:
                        room_name_input = room_name_input[:-1]
                    elif e.key == pygame.K_RETURN:
                        input_active = None
                    elif e.unicode.isprintable() and len(room_name_input) < 24:
                        room_name_input += e.unicode
            elif scene == "game" and e.key == pygame.K_r:
                cam_x, cam_y, cam_zoom = 0.0, 0.0, 1.0
            elif scene == "game" and e.key == pygame.K_ESCAPE:
                if show_commanders:
                    show_commanders = False
                if show_battle_history:
                    show_battle_history = False
                if show_cmd_picker:
                    show_cmd_picker = False
                    cmd_picker_list = []
                mode = "idle"

        elif e.type == pygame.MOUSEBUTTONDOWN:
            if e.button == 1:
                pending_clicks.append(e.pos)
            elif e.button in (2, 3):
                dragging = True
                drag_start = e.pos
                drag_cam_start = (cam_x, cam_y)
            elif e.button == 4:
                cam_zoom = min(MAX_ZOOM, cam_zoom * 1.1)
            elif e.button == 5:
                cam_zoom = max(MIN_ZOOM, cam_zoom / 1.1)

        elif e.type == pygame.MOUSEBUTTONUP:
            if e.button in (2, 3):
                dragging = False

        elif e.type == pygame.MOUSEMOTION and dragging:
            dx = e.pos[0] - drag_start[0]
            dy = e.pos[1] - drag_start[1]
            cam_x = drag_cam_start[0] + dx
            cam_y = drag_cam_start[1] + dy

    # ====== РИСОВАНИЕ ======
    ui_hits.clear()
    screen.fill((30, 40, 50))
    if scene == "menu":
        draw_menu()
    elif scene == "rooms":
        draw_rooms()
    elif scene == "lobby":
        draw_lobby()
    elif scene == "pick_commanders":
        draw_pick_commanders()
    elif scene == "game":
        draw_game()
    elif scene == "game_over":
        draw_game_over()

    pygame.display.flip()

    # ====== КЛИКИ ======
    for pos in pending_clicks:
        mx, my = pos
        hit = None
        for rect, action, payload in reversed(ui_hits):
            if rect.collidepoint(mx, my):
                hit = (action, payload)
                break
        if hit:
            handle_action(*hit)
            continue

        if scene == "menu":
            if pygame.Rect(W // 2 - 160, 210, 320, 40).collidepoint(mx, my):
                input_active = "name"
                input_text = my_name
            elif pygame.Rect(W // 2 - 160, 310, 320, 40).collidepoint(mx, my):
                input_active = "room_name"
        elif scene == "game" and game_state and game_state.get("phase") == "PLANNING" \
                and not show_commanders and not show_battle_history and not show_cmd_picker:
            wx, wy = screen_to_world(mx, my)
            clicked_name = None
            terr_by_name = {t["name"]: t for t in game_state.get("territories", [])}
            for name, t in terr_by_name.items():
                key = resolve_territory_name(name, t, my_id)
                if key is None:
                    continue
                if t.get("owner_id") is not None and t.get("owner_id") != my_id:
                    continue
                tx, ty = MAP_POS[key]
                r_world = TerrainType(str(t["type"]).lower()).radius_units * RADIUS_UNIT
                if (wx - tx) ** 2 + (wy - ty) ** 2 <= r_world ** 2:
                    clicked_name = key
                    break
            if clicked_name:
                if mode == "move_commander" and selected_commander:
                    planned_moves[selected_commander] = clicked_name
                    push_chat(f"{selected_commander} → {clicked_name}")
                    mode = "idle"
                else:
                    selected_territory = clicked_name

    pending_clicks.clear()

try:
    send({"type": "LEAVE"})
    sock.close()
except OSError:
    pass
pygame.quit()
sys.exit()

"""