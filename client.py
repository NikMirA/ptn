import socket
import threading
import json
import sys
import pygame

# ==== НАСТРОЙКИ ====
SERVER_IP = "127.0.0.1"   # ← ПК-2 меняет на IP ПК-1
PORT = 5555
# ===================

pygame.init()
W, H = 1000, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Multiplayer Demo")
clock = pygame.time.Clock()
font = pygame.font.SysFont(None, 22)
font_big = pygame.font.SysFont(None, 32)

# --- Состояние клиента ---
my_id = None
my_name = "Player"
room_state = None       # dict STATE от сервера
room_list = []          # список комнат
scene = "menu"          # menu | rooms | lobby | game
chat_log = []           # последние сообщения (справа)
chat_t = 0              # таймер отображения

# --- Ввод текста ---
input_active = None     # какое поле редактируется
input_text = ""
room_name_input = ""

# --- UI: кнопки (простые прямоугольники) ---
def draw_button(rect, text, hover_color=(70, 130, 180), base=(50, 90, 140), text_color=(255, 255, 255)):
    mouse = pygame.mouse.get_pos()
    color = hover_color if rect.collidepoint(mouse) else base
    pygame.draw.rect(screen, color, rect, border_radius=6)
    t = font.render(text, True, text_color)
    screen.blit(t, (rect.x + rect.w // 2 - t.get_width() // 2,
                    rect.y + rect.h // 2 - t.get_height() // 2))

def draw_text(text, pos, color=(230, 230, 230), f=None):
    f = f or font
    screen.blit(f.render(text, True, color), pos)

# --- Сетевой поток ---
sock = None
running = True
recv_buf = b""

def connect():
    global sock
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((SERVER_IP, PORT))

def send(msg):
    try:
        sock.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError:
        pass

def recv_loop():
    global room_state, room_list, my_id, scene, running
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
            elif t == "STATE":
                old = room_state
                room_state = msg
                if msg["started"]:
                    if scene != "game":
                        scene = "game"
                else:
                    if scene in ("menu", "rooms") or room_state is not None:
                        if msg["room_id"] != (old["room_id"] if old else None):
                            scene = "lobby"
                        elif scene != "lobby":
                            scene = "lobby"
                # уведомление о выходе игрока
                if old and old["room_id"] == msg["room_id"]:
                    old_ids = {p["id"]: p["name"] for p in old["players"]}
                    new_ids = {p["id"] for p in msg["players"]}
                    for pid, nm in old_ids.items():
                        if pid not in new_ids and pid != my_id:
                            push_chat(f"Игрок {nm} покинул игру")
            elif t == "KICKED":
                push_chat("Вас выгнал хост")
                room_state = None
                scene = "menu"
                send({"type": "LIST_ROOMS"})
            elif t == "ERROR":
                push_chat(f"Ошибка: {msg.get('msg', '')}")

def push_chat(text):
    global chat_log, chat_t
    chat_log.append(text)
    chat_log = chat_log[-8:]
    chat_t = 200

# --- Запуск ---
connect()
threading.Thread(target=recv_loop, daemon=True).start()

# --- Главный цикл ---
while running:
    dt = clock.tick(60)
    if chat_t > 0:
        chat_t -= 1

    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

        elif e.type == pygame.KEYDOWN:
            if scene == "menu" and input_active == "name":
                if e.key == pygame.K_BACKSPACE:
                    input_text = input_text[:-1]
                elif e.key == pygame.K_RETURN:
                    my_name = input_text.strip() or "Player"
                    input_active = None
                    send({"type": "SET_NAME", "name": my_name})
                elif e.unicode.isprintable() and len(input_text) < 16:
                    input_text += e.unicode
            elif scene == "menu" and input_active == "room_name":
                if e.key == pygame.K_BACKSPACE:
                    room_name_input = room_name_input[:-1]
                elif e.key == pygame.K_RETURN:
                    input_active = None
                elif e.unicode.isprintable() and len(room_name_input) < 20:
                    room_name_input += e.unicode

        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            mx, my = e.pos

            # ---------- MENU ----------
            if scene == "menu":
                # поле имени
                name_rect = pygame.Rect(350, 120, 300, 34)
                if name_rect.collidepoint(mx, my):
                    input_active = "name"
                    input_text = my_name
                # поле названия комнаты
                room_rect = pygame.Rect(350, 260, 300, 34)
                if room_rect.collidepoint(mx, my):
                    input_active = "room_name"
                # кнопка "Найти игру"
                find_rect = pygame.Rect(350, 340, 300, 44)
                if find_rect.collidepoint(mx, my):
                    send({"type": "LIST_ROOMS"})
                    scene = "rooms"
                # кнопка "Создать игру"
                create_rect = pygame.Rect(350, 400, 300, 44)
                if create_rect.collidepoint(mx, my):
                    my_name = my_name.strip() or "Player"
                    send({"type": "CREATE", "name": my_name,
                          "room_name": room_name_input.strip() or f"{my_name}'s room"})

            # ---------- ROOMS ----------
            elif scene == "rooms":
                # кнопка "Назад"
                back_rect = pygame.Rect(20, 20, 120, 34)
                if back_rect.collidepoint(mx, my):
                    scene = "menu"
                # клик по строке комнаты
                for i, r in enumerate(room_list):
                    row = pygame.Rect(200, 120 + i * 50, 600, 42)
                    if row.collidepoint(mx, my) and not r["started"]:
                        my_name = my_name.strip() or "Player"
                        send({"type": "JOIN", "room_id": r["id"], "name": my_name})
                        break
                # обновление списка
                refresh_rect = pygame.Rect(820, 20, 140, 34)
                if refresh_rect.collidepoint(mx, my):
                    send({"type": "LIST_ROOMS"})

            # ---------- LOBBY ----------
            elif scene == "lobby" and room_state:
                # кнопка "Готов"
                ready_rect = pygame.Rect(400, 620, 200, 44)
                if ready_rect.collidepoint(mx, my):
                    me = next((p for p in room_state["players"] if p["id"] == my_id), None)
                    if me:
                        send({"type": "READY", "value": not me["ready"]})
                # кнопка "Начать" (только хост)
                if room_state["host_id"] == my_id:
                    start_rect = pygame.Rect(620, 620, 200, 44)
                    if start_rect.collidepoint(mx, my):
                        send({"type": "START"})
                # крестики рядом с игроками (только хост)
                if room_state["host_id"] == my_id:
                    for i, p in enumerate(room_state["players"]):
                        if p["id"] == my_id:
                            continue
                        row_y = 140 + i * 42
                        x_rect = pygame.Rect(720, row_y, 26, 26)
                        if x_rect.collidepoint(mx, my):
                            send({"type": "KICK", "target": p["id"]})
                # кнопка "Выйти"
                leave_rect = pygame.Rect(20, 620, 140, 34)
                if leave_rect.collidepoint(mx, my):
                    send({"type": "LEAVE"})
                    room_state = None
                    scene = "menu"
                    send({"type": "LIST_ROOMS"})

            # ---------- GAME ----------
            elif scene == "game":
                # кнопка "Выйти"
                leave_rect = pygame.Rect(20, 20, 140, 34)
                if leave_rect.collidepoint(mx, my):
                    send({"type": "LEAVE"})
                    room_state = None
                    scene = "menu"
                    send({"type": "LIST_ROOMS"})

        elif e.type == pygame.MOUSEMOTION and scene == "game":
            send({"type": "MOVE", "x": e.pos[0], "y": e.pos[1]})

    # ========== РИСОВАНИЕ ==========
    screen.fill((25, 28, 40))

    if scene == "menu":
        draw_text("Главное меню", (W // 2 - 80, 40), f=font_big)
        draw_text("Имя:", (350, 95))
        pygame.draw.rect(screen, (60, 70, 100), (350, 120, 300, 34), border_radius=4)
        draw_text(input_text if input_active == "name" else my_name,
                  (360, 128), color=(255, 255, 255))
        draw_text("Название комнаты (для создания):", (350, 235))
        pygame.draw.rect(screen, (60, 70, 100), (350, 260, 300, 34), border_radius=4)
        draw_text(room_name_input if input_active == "room_name" else room_name_input or "(авто)",
                  (360, 268), color=(255, 255, 255))
        draw_button(pygame.Rect(350, 340, 300, 44), "Найти игру")
        draw_button(pygame.Rect(350, 400, 300, 44), "Создать игру")

    elif scene == "rooms":
        draw_button(pygame.Rect(20, 20, 120, 34), "← Назад")
        draw_button(pygame.Rect(820, 20, 140, 34), "Обновить")
        draw_text("Активные комнаты:", (200, 70), f=font_big)
        if not room_list:
            draw_text("Пусто. Создайте игру.", (200, 120))
        for i, r in enumerate(room_list):
            row = pygame.Rect(200, 120 + i * 50, 600, 42)
            pygame.draw.rect(screen, (50, 60, 90), row, border_radius=6)
            status = "▶ идёт" if r["started"] else "открыта"
            color = (200, 120, 120) if r["started"] else (150, 220, 150)
            draw_text(f"{r['name']}  —  игроков: {r['players']}  [{status}]",
                      (row.x + 10, row.y + 10), color=color)

    elif scene == "lobby" and room_state:
        draw_text(f"Лобби: {room_state['room_name']}", (20, 20), f=font_big)
        draw_text("Игроки:", (20, 70))
        for i, p in enumerate(room_state["players"]):
            row_y = 140 + i * 42
            # цвет: свой — зелёный, остальные — по online
            if p["id"] == my_id:
                color = (120, 230, 120)
            elif not p.get("online", True):
                color = (240, 200, 80)
            else:
                color = (120, 230, 120)
            mark = "✔" if p["ready"] else "…"
            host_tag = "  (хост)" if p["id"] == room_state["host_id"] else ""
            draw_text(f"{mark}  {p['name']}{host_tag}", (40, row_y), color=color)
            if room_state["host_id"] == my_id and p["id"] != my_id:
                x_rect = pygame.Rect(720, row_y, 26, 26)
                draw_button(x_rect, "✕", base=(140, 50, 50), hover_color=(200, 70, 70))

        me = next((p for p in room_state["players"] if p["id"] == my_id), None)
        if me:
            label = "Отменить готовность" if me["ready"] else "Готов"
            draw_button(pygame.Rect(400, 620, 200, 44), label)
        if room_state["host_id"] == my_id:
            all_ready = all(p["ready"] for p in room_state["players"]) and len(room_state["players"]) >= 1
            draw_button(pygame.Rect(620, 620, 200, 44),
                        "Начать игру", base=(50, 130, 70) if all_ready else (70, 70, 70))
        draw_button(pygame.Rect(20, 620, 140, 34), "Выйти",
                    base=(140, 50, 50), hover_color=(200, 70, 70))

    elif scene == "game" and room_state:
        for p in room_state["players"]:
            color = (120, 230, 120) if p["id"] != my_id else (100, 200, 255)
            pygame.draw.rect(screen, color, (p["x"] - 20, p["y"] - 20, 40, 40), border_radius=6)
            draw_text(p["name"], (p["x"] - 20, p["y"] - 40), color=(255, 255, 255))
        draw_button(pygame.Rect(20, 20, 140, 34), "Выйти",
                    base=(140, 50, 50), hover_color=(200, 70, 70))

    # --- Чат-уведомления справа ---
    if chat_log:
        y = 100
        for msg in chat_log[-6:]:
            t = font.render(msg, True, (255, 220, 120))
            screen.blit(t, (W - t.get_width() - 20, y))
            y += 26

    pygame.display.flip()

# Выход
try:
    send({"type": "LEAVE"})
    sock.close()
except OSError:
    pass
pygame.quit()
sys.exit()