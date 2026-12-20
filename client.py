import socket
import threading
import json
import sys
import pygame

# ==== НАСТРОЙКИ ====
SERVER_IP = "127.0.0.1"   # на ПК-2 поменять на IP ПК-1 (например "192.168.1.160")
PORT = 5555
# ===================

pygame.init()
W, H = 1000, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Multiplayer Tic-Tac-Toe")
clock = pygame.time.Clock()
font = pygame.font.SysFont("segoeui", 20)
font_big = pygame.font.SysFont("segoeui", 32)
font_cell = pygame.font.SysFont("segoeui", 90)

my_id = None
my_name = "Player"
room_state = None
room_list = []
scene = "menu"
chat_log = []

input_active = None
input_text = ""
room_name_input = ""

sock = None
running = True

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
    global room_state, room_list, my_id, scene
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
                in_room = any(p["id"] == my_id for p in msg["players"])
                if in_room:
                    scene = "game" if msg["started"] else "lobby"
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

def draw_button(rect, text, base=(50, 90, 140), hover=(70, 130, 180)):
    mouse = pygame.mouse.get_pos()
    color = hover if rect.collidepoint(mouse) else base
    pygame.draw.rect(screen, color, rect, border_radius=6)
    t = font.render(text, True, (255, 255, 255))
    screen.blit(
        t,
        (
            rect.x + rect.w // 2 - t.get_width() // 2,
            rect.y + rect.h // 2 - t.get_height() // 2,
        ),
    )

def draw_text(text, pos, color=(230, 230, 230), f=None):
    screen.blit((f or font).render(text, True, color), pos)

connect()
threading.Thread(target=recv_loop, daemon=True).start()

board_rect = pygame.Rect(300, 160, 420, 420)
cell_size = 140

def cell_at(mx, my):
    if not board_rect.collidepoint(mx, my):
        return -1
    cx = (mx - board_rect.x) // cell_size
    cy = (my - board_rect.y) // cell_size
    return int(cy * 3 + cx)

while running:
    clock.tick(60)

    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

        elif e.type == pygame.KEYDOWN:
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

        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            mx, my = e.pos

            if scene == "menu":
                if pygame.Rect(350, 120, 300, 34).collidepoint(mx, my):
                    input_active = "name"
                    input_text = my_name
                if pygame.Rect(350, 260, 300, 34).collidepoint(mx, my):
                    input_active = "room_name"
                if pygame.Rect(350, 340, 300, 44).collidepoint(mx, my):
                    send({"type": "LIST_ROOMS"})
                    scene = "rooms"
                if pygame.Rect(350, 400, 300, 44).collidepoint(mx, my):
                    name = (input_text.strip() if input_active == "name" else my_name) or "Player"
                    my_name = name
                    send({
                        "type": "CREATE",
                        "name": name,
                        "room_name": room_name_input.strip() or f"{name}'s room",
                    })

            elif scene == "rooms":
                if pygame.Rect(20, 20, 120, 34).collidepoint(mx, my):
                    scene = "menu"
                if pygame.Rect(820, 20, 140, 34).collidepoint(mx, my):
                    send({"type": "LIST_ROOMS"})
                for i, r in enumerate(room_list):
                    row = pygame.Rect(200, 120 + i * 50, 600, 42)
                    if row.collidepoint(mx, my) and not r["started"]:
                        send({"type": "JOIN", "room_id": r["id"], "name": my_name})
                        break

            elif scene == "lobby" and room_state:
                if pygame.Rect(400, 620, 200, 44).collidepoint(mx, my):
                    me = next((p for p in room_state["players"] if p["id"] == my_id), None)
                    if me:
                        send({"type": "READY", "value": not me["ready"]})
                if room_state["host_id"] == my_id and pygame.Rect(620, 620, 200, 44).collidepoint(mx, my):
                    send({"type": "START"})
                if room_state["host_id"] == my_id:
                    for i, p in enumerate(room_state["players"]):
                        if p["id"] == my_id:
                            continue
                        if pygame.Rect(720, 140 + i * 42, 26, 26).collidepoint(mx, my):
                            send({"type": "KICK", "target": p["id"]})
                if pygame.Rect(20, 620, 140, 34).collidepoint(mx, my):
                    send({"type": "LEAVE"})
                    room_state = None
                    scene = "menu"
                    send({"type": "LIST_ROOMS"})

            elif scene == "game":
                if pygame.Rect(20, 20, 140, 34).collidepoint(mx, my):
                    send({"type": "LEAVE"})
                    room_state = None
                    scene = "menu"
                    send({"type": "LIST_ROOMS"})
                else:
                    idx = cell_at(mx, my)
                    if idx >= 0:
                        send({"type": "CELL", "idx": idx})

    screen.fill((25, 28, 40))

    if scene == "menu":
        draw_text("Главное меню", (W // 2 - 90, 40), f=font_big)
        draw_text("Имя:", (350, 95))
        pygame.draw.rect(screen, (60, 70, 100), (350, 120, 300, 34), border_radius=4)
        draw_text(input_text if input_active == "name" else my_name, (360, 128), (255, 255, 255))
        draw_text("Название комнаты (необязательно):", (350, 235))
        pygame.draw.rect(screen, (60, 70, 100), (350, 260, 300, 34), border_radius=4)
        draw_text(room_name_input or "(авто)", (360, 268), (255, 255, 255))
        draw_button(pygame.Rect(350, 340, 300, 44), "Найти игру")
        draw_button(pygame.Rect(350, 400, 300, 44), "Создать игру")

    elif scene == "rooms":
        draw_button(pygame.Rect(20, 20, 120, 34), "< Назад")
        draw_button(pygame.Rect(820, 20, 140, 34), "Обновить")
        draw_text("Активные комнаты:", (200, 70), f=font_big)
        if not room_list:
            draw_text("Пусто. Создайте игру.", (200, 120))
        for i, r in enumerate(room_list):
            row = pygame.Rect(200, 120 + i * 50, 600, 42)
            pygame.draw.rect(screen, (50, 60, 90), row, border_radius=6)
            status = "идет" if r["started"] else "открыта"
            draw_text(f"{r['name']}  —  игроков: {r['players']}  [{status}]", (row.x + 10, row.y + 10))

    elif scene == "lobby" and room_state:
        draw_text(f"Лобби: {room_state['room_name']}", (20, 20), f=font_big)
        draw_text("Игроки:", (20, 70))
        for i, p in enumerate(room_state["players"]):
            y = 140 + i * 42
            color = (120, 230, 120) if p["id"] == my_id else (120, 230, 120 if p["online"] else 240, 200, 80)
            mark = "V" if p["ready"] else "..."
            host = " (хост)" if p["id"] == room_state["host_id"] else ""
            draw_text(f"{mark}  {p['name']}{host}", (40, y), color)
            if room_state["host_id"] == my_id and p["id"] != my_id:
                draw_button(pygame.Rect(720, y, 26, 26), "X", base=(140, 50, 50), hover=(200, 70, 70))
        me = next((p for p in room_state["players"] if p["id"] == my_id), None)
        if me:
            draw_button(pygame.Rect(400, 620, 200, 44), "Отменить готовность" if me["ready"] else "Готов")
        if room_state["host_id"] == my_id:
            ok = len(room_state["players"]) == 2 and all(p["ready"] for p in room_state["players"])
            draw_button(pygame.Rect(620, 620, 200, 44), "Начать игру", base=(50, 130, 70) if ok else (70, 70, 70))
        draw_button(pygame.Rect(20, 620, 140, 34), "Выйти", base=(140, 50, 50), hover=(200, 70, 70))

    elif scene == "game" and room_state:
        draw_button(pygame.Rect(20, 20, 140, 34), "Выйти", base=(140, 50, 50), hover=(200, 70, 70))
        # доска
        pygame.draw.rect(screen, (70, 80, 110), board_rect, 4)
        for i in range(1, 3):
            pygame.draw.line(screen, (70, 80, 110), (board_rect.x + i * cell_size, board_rect.y), (board_rect.x + i * cell_size, board_rect.y + 420), 4)
            pygame.draw.line(screen, (70, 80, 110), (board_rect.x, board_rect.y + i * cell_size), (board_rect.x + 420, board_rect.y + i * cell_size), 4)
        board = room_state["board"]
        for i, v in enumerate(board):
            if v:
                cx = board_rect.x + (i % 3) * cell_size + cell_size // 2
                cy = board_rect.y + (i // 3) * cell_size + cell_size // 2
                t = font_cell.render(v, True, (255, 255, 255))
                screen.blit(t, (cx - t.get_width() // 2, cy - t.get_height() // 2))
        turn_name = ""
        for p in room_state["players"]:
            if p["id"] == room_state["turn"]:
                turn_name = p["name"]
                break
        if room_state["winner"]:
            if room_state["winner"] == "draw":
                draw_text("Ничья!", (350, 120), (255, 220, 120), f=font_big)
            else:
                draw_text(f"Победил {room_state['winner']}!", (350, 120), (120, 230, 120), f=font_big)
        else:
            draw_text(f"Ход: {turn_name}", (350, 120), (220, 220, 220), f=font)
        # имена игроков
        for i, p in enumerate(room_state["players"]):
            draw_text(f"{p['symbol']} — {p['name']}", (20, 560 + i * 30), (150, 200, 255))

    # чат справа
    y = 100
    for msg in chat_log[-5:]:
        t = font.render(msg, True, (255, 220, 120))
        screen.blit(t, (W - t.get_width() - 20, y))
        y += 26

    pygame.display.flip()

try:
    send({"type": "LEAVE"})
    sock.close()
except OSError:
    pass

pygame.quit()
sys.exit() # пенис