"""
game_engine.py — Игровая логика «Два Королевства» (PyGame LAN-версия)

Фазы:
  1. PLANNING — игроки одновременно делают покупки и задают перемещения
  2. RESOLUTION — применяются покупки, затем перемещения/бои, захват объектов
  3. INCOME — доход, бонусы, проверка победы
"""

import random
import logging
from typing import Dict, List, Optional, Tuple

from constants import (
    TerrainType, CommanderType, COMMANDERS,
    GAME_CONFIG, BATTLE_CONFIG,
    can_move_by_type, can_attack_by_type,
)
from models import Game, Player, Territory, Commander, GamePhase

logger = logging.getLogger(__name__)


class GameEngine:
    """Вся логика игры"""

    # ------------------------------------------------------------------
    #  ИНИЦИАЛИЗАЦИЯ
    # ------------------------------------------------------------------
    @staticmethod
    def setup_game(game: Game, p1_id: int, p2_id: int,
                   p1_commanders: List[CommanderType],
                   p2_commanders: List[CommanderType]):
        """Полная инициализация матча после выбора командиров."""
        game.players[p1_id].country_name = "Королевство 1"
        game.players[p2_id].country_name = "Королевство 2"

        game.initialize_territories(p1_id)
        game.initialize_territories(p2_id)
        game.initialize_commanders(p1_id, p1_commanders)
        game.initialize_commanders(p2_id, p2_commanders)

        game.phase = GamePhase.PLANNING
        game.round = 1
        game.harvest_multiplier = random.uniform(
            GAME_CONFIG["harvest_min"], GAME_CONFIG["harvest_max"]
        )
        logger.info(f"Игра {game.game_id} инициализирована. Раунд 1.")

    # ------------------------------------------------------------------
    #  ФАЗА ПЛАНИРОВАНИЯ — применение приказов
    # ------------------------------------------------------------------
    @staticmethod
    def apply_plans(game: Game):
        """
        Применить планы обоих игроков:
          1) Покупка солдат (в объекты или командирам)
          2) Перемещения (в порядке очереди: сначала свои/нейтральные,
             потом атаки)
        """
        # 1. Покупки
        for player in game.players.values():
            GameEngine._apply_recruits(game, player)

        # 2. Перемещения (сначала сбор атакующих по территориям)
        # Собираем все запланированные перемещения
        moves = []  # (player, commander, from_name, to_name)
        for player in game.players.values():
            for cmd_name, target in player.planned_moves.items():
                cmd = player.get_commander(cmd_name)
                if not cmd or cmd.soldiers <= 0 or not cmd.location:
                    continue
                if not game.can_move(cmd.location, target, cmd):
                    logger.info(f"Недопустимый ход {cmd_name}: {cmd.location} -> {target}")
                    continue
                moves.append((player, cmd, cmd.location, target))

        # 3. Разделяем на мирные и атакующие
        peaceful = []
        attacks = []
        for player, cmd, src, dst in moves:
            dst_t = game.find_territory(dst)
            if dst_t is None:
                continue
            if dst_t.owner_id is None or dst_t.owner_id == player.user_id:
                peaceful.append((player, cmd, src, dst))
            else:
                attacks.append((player, cmd, src, dst))

        # 4. Мирные перемещения — сразу
        for player, cmd, src, dst in peaceful:
            GameEngine._move_commander(game, player, cmd, src, dst)

        # 5. Атаки — собираем по целевым территориям и разрешаем бои
        attacks_by_target: Dict[str, List[Tuple[Player, Commander]]] = {}
        for player, cmd, src, dst in attacks:
            attacks_by_target.setdefault(dst, []).append((player, cmd))

        # Для каждой цели — бой (атака может идти несколькими командирами;
        # защитники — гарнизон + командиры в гарнизоне + обычные солдаты)
        for target_name, attackers in attacks_by_target.items():
            GameEngine._resolve_battle(game, target_name, attackers)

        # Очищаем планы
        for player in game.players.values():
            player.planned_moves = {}
            player.planned_recruits = {}
            player.actions = {}

    @staticmethod
    def _apply_recruits(game: Game, player: Player):
        """Применить покупки: в гарнизон объекта и/или командиру."""
        for key, amount in list(player.planned_recruits.items()):
            if amount <= 0:
                continue
            # key может быть:
            #   "Terr:ИмяОбъекта" — купить в гарнизон объекта
            #   "Cmd:ИмяКомандира" — купить командиру
            if key.startswith("Terr:"):
                tname = key[5:]
                terr = game.find_territory(tname)
                if not terr or terr.owner_id != player.user_id:
                    continue
                cost = amount
                if player.resources < cost:
                    amount = max(0, player.resources)
                    cost = amount
                if amount <= 0:
                    continue
                terr.soldiers += amount
                player.resources -= cost
            elif key.startswith("Cmd:"):
                cname = key[4:]
                cmd = player.get_commander(cname)
                if not cmd or cmd.soldiers <= 0:
                    continue
                cost = amount
                if player.resources < cost:
                    amount = max(0, player.resources)
                    cost = amount
                if amount <= 0:
                    continue
                cmd.soldiers += amount
                player.resources -= cost

    @staticmethod
    def _move_commander(game: Game, player: Player, cmd: Commander,
                        src: str, dst: str):
        """Перемещение в свою/нейтральную территорию."""
        src_t = game.find_territory(src)
        dst_t = game.find_territory(dst)
        if not src_t or not dst_t:
            return
        # Убираем из старого гарнизона
        if cmd in src_t.garrison:
            src_t.garrison.remove(cmd)
        # Если dst нейтральная — становится нашей (мирный захват)
        if dst_t.owner_id is None:
            dst_t.owner_id = player.user_id
            player.total_points += dst_t.point_value
        cmd.location = dst
        if cmd not in dst_t.garrison:
            dst_t.garrison.append(cmd)

    # ------------------------------------------------------------------
    #  БОЙ
    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_battle(game: Game, target_name: str,
                        attackers: List[Tuple[Player, Commander]]):
        """
        Разрешить бой за территорию target_name.
        attackers — список (player, commander) для атакующих.
        """
        target = game.find_territory(target_name)
        if not target:
            return
        defender_id = target.owner_id
        defender = game.get_player(defender_id) if defender_id is not None else None

        # Собираем защитников
        defenders_cmds: List[Commander] = []
        if defender:
            # командиры в гарнизоне
            defenders_cmds = [c for c in target.garrison if c.soldiers > 0]
        garrison_soldiers = target.soldiers

        # Подготовка предбоевых способностей
        abilities_msgs = []
        # Валир — ловушка
        if defender:
            for c in defender.alive_commanders:
                if c.commander_type == CommanderType.VALIR and c.booby_trap_target == target_name:
                    total_att = sum(cm.soldiers for _, cm in attackers)
                    dmg = int(total_att * 0.60)
                    if dmg > 0:
                        remaining = dmg
                        for _, cm in attackers:
                            if remaining <= 0:
                                break
                            if cm.soldiers > remaining:
                                cm.soldiers -= remaining
                                remaining = 0
                            else:
                                remaining -= cm.soldiers
                                cm.soldiers = 0
                        c.booby_trap_target = None
                        abilities_msgs.append(f"💣 Ловушка Валира убила {dmg} солдат атакующих")
        # Баранцев в крепости — +50 солдат
        if target.terrain_type == TerrainType.FORTRESS and defenders_cmds:
            for c in defenders_cmds:
                if c.commander_type == CommanderType.BARANTSEV:
                    c.soldiers += 50
                    abilities_msgs.append(f"🛡 Баранцев усилил оборону крепости на +50")
        # Ричард — снижение шанса выживания врагов
        enemy_survival_reduction = 0.0
        for c in defenders_cmds:
            if c.commander_type == CommanderType.RICHARD:
                enemy_survival_reduction = 0.15
                abilities_msgs.append("🦁 Ричард снижает шанс выживания врагов на 15%")
                break

        # Мощь атакующих
        attacker_power = 0
        attacker_details = []
        for p, cmd in attackers:
            pw = cmd.calculate_power(True, target.terrain_type)
            attacker_power += pw
            attacker_details.append(
                f"{cmd.name} (Ур.{cmd.level}): {cmd.soldiers}⚔ × {cmd.get_power_multiplier(True, target.terrain_type):.2f} = {pw}⚔"
            )
        # Мощь защитников
        defender_power = garrison_soldiers
        defender_details = []
        if garrison_soldiers > 0:
            defender_details.append(f"Гарнизон: {garrison_soldiers}⚔")
        for c in defenders_cmds:
            pw = c.calculate_power(False, target.terrain_type)
            defender_power += pw
            defender_details.append(
                f"{c.name} (Ур.{c.level}): {c.soldiers}⚔ × {c.get_power_multiplier(False, target.terrain_type):.2f} = {pw}⚔"
            )

        # Случайный фактор ±20%
        rf = random.uniform(-BATTLE_CONFIG["random_factor"], BATTLE_CONFIG["random_factor"])
        attacker_power_final = max(0, int(attacker_power * (1 + rf)))
        defender_power_final = max(0, int(defender_power * (1 - rf)))

        attacker_won = attacker_power_final > defender_power_final

        # Если защитников нет вообще — захват без потерь
        if defender_power == 0:
            attacker_won = True
            defender_power_final = 0

        winner_id = None
        loser_units_cmds = []
        winner_units_cmds = []
        if attacker_won:
            winner_id = attackers[0][0].user_id
            winner_units_cmds = [cm for _, cm in attackers]
            loser_units_cmds = defenders_cmds
        else:
            winner_id = defender_id
            winner_units_cmds = defenders_cmds
            loser_units_cmds = [cm for _, cm in attackers]

        # Потери победителя: 35–50% от общего числа солдат проигравшего
        total_loser_soldiers = sum(cm.soldiers for cm in loser_units_cmds)
        if defender_id is not None and not attacker_won:
            total_loser_soldiers += garrison_soldiers if not attacker_won else 0
        # Для атакующих проигравших гарнизон защитника не считается проигравшим
        if attacker_won:
            # проигравшие — защитники: командиры + гарнизон
            total_loser_soldiers = sum(cm.soldiers for cm in defenders_cmds) + garrison_soldiers
        else:
            total_loser_soldiers = sum(cm.soldiers for cm in winner_units_cmds)

        # Базовый процент потерь
        loss_pct = random.uniform(BATTLE_CONFIG["attacker_loss_min"],
                                  BATTLE_CONFIG["attacker_loss_max"])
        # Жан снижает потери на 20%
        if any(cm.commander_type == CommanderType.JEAN for cm in winner_units_cmds):
            loss_pct = max(0.0, loss_pct - 0.20)
        winner_loss = int(total_loser_soldiers * loss_pct)

        # Распределяем потери между победителями
        total_winner_soldiers = sum(cm.soldiers for cm in winner_units_cmds)
        if total_winner_soldiers > 0:
            for cm in winner_units_cmds:
                share = int((cm.soldiers / total_winner_soldiers) * winner_loss)
                cm.soldiers = max(0, cm.soldiers - share)
                if share > 0:
                    cm.gain_experience()

        # Обработка проигравших командиров
        survivors, killed = GameEngine._process_defeated(
            game, loser_units_cmds, winner_units_cmds, enemy_survival_reduction
        )

        # Уничтожение/смена владельца и захват территории
        if attacker_won:
            # Все защитники-командиры либо погибли, либо отступили/возродились
            # Очищаем гарнизон от мёртвых
            target.garrison = [c for c in target.garrison if c.soldiers > 0]
            # Гарнизон (простые солдаты) обнуляется, если победили атакующие
            target.soldiers = 0
            # Смена владельца
            old_owner_id = target.owner_id
            target.owner_id = winner_id
            if old_owner_id is not None:
                old_p = game.get_player(old_owner_id)
                if old_p:
                    old_p.total_points -= target.point_value
            win_p = game.get_player(winner_id)
            if win_p:
                win_p.total_points += target.point_value
            # Атакующие командиры входят в гарнизон
            for _, cm in attackers:
                if cm.soldiers > 0:
                    cm.location = target_name
                    if cm not in target.garrison:
                        target.garrison.append(cm)
                    cm.add_win()
        else:
            # Защитники победили — атакующие отступают/гибнут
            # Атакующие командиры либо в списке survivors (возрождены), либо убиты
            pass

        # Формируем отчёт
        winner_name = "Атакующие" if attacker_won else "Защитники"
        report = {
            "territory": target_name,
            "attacker_power": attacker_power_final,
            "defender_power": defender_power_final,
            "winner": winner_name,
            "winner_loss": winner_loss,
            "survivors": [c.name for c in survivors],
            "killed": [c.name for c in killed],
            "abilities": abilities_msgs,
            "description": (
                f"⚔ БИТВА ЗА {target_name}\n"
                f"Атакующие ({attacker_power_final}): " + "; ".join(attacker_details) + "\n"
                f"Защитники ({defender_power_final}): " + "; ".join(defender_details) + "\n"
                + ("\n".join(abilities_msgs) + "\n" if abilities_msgs else "")
                + f"Итог: {'ПОБЕДА АТАКУЮЩИХ' if attacker_won else 'ОБОРОНА УСПЕШНА'}\n"
                + f"Потери победителя: {winner_loss}\n"
                + (f"Выжили: {', '.join(c.name for c in survivors)}\n" if survivors else "")
                + (f"Погибли: {', '.join(c.name for c in killed)}\n" if killed else "")
            ),
            "is_capture": attacker_won,
        }
        game.battle_logs.append(report)
        logger.info(report["description"])

    @staticmethod
    def _process_defeated(game: Game,
                          loser_cmds: List[Commander],
                          winner_cmds: List[Commander],
                          enemy_survival_reduction: float) -> Tuple[List[Commander], List[Commander]]:
        """Обработка проигравших командиров: выживание/гибель, воскрешение."""
        survivors: List[Commander] = []
        killed: List[Commander] = []

        for cm in loser_cmds:
            if cm.soldiers <= 0:
                killed.append(cm)
                cm.location = None
                continue

            # Терминатор может воскресить
            resurrected = False
            for w in winner_cmds:
                if w.commander_type == CommanderType.TERMINATOR and w.can_resurrect(cm):
                    if w.resurrect_commander(cm):
                        survivors.append(cm)
                        resurrected = True
                        break
            if resurrected:
                continue

            # Шанс выживания
            sc = BATTLE_CONFIG["commander_survive_chance"] + cm.level * 0.02
            sc -= enemy_survival_reduction
            sc = max(0.05, min(sc, 0.95))
            if random.random() < sc:
                survivors.append(cm)
                respawn = GameEngine._find_respawn_location(game, cm.player_id)
                if respawn:
                    cm.location = respawn.name
                    cm.soldiers = 1
                    if cm not in respawn.garrison:
                        respawn.garrison.append(cm)
                    cm.gain_experience(0.5)
                else:
                    cm.soldiers = 0
                    cm.location = None
            else:
                killed.append(cm)
                # Нейтрина — поглощение душ
                for w in winner_cmds:
                    if w.commander_type == CommanderType.NEUTRINA:
                        harvest = int(cm.pre_battle_soldiers * 0.30)
                        if harvest > 0:
                            w.soldiers += harvest
                        break
                # Локи — контроль разума (30%)
                for w in winner_cmds:
                    if (w.commander_type == CommanderType.LOKI
                            and cm.name not in w.mind_control_used
                            and random.random() <= 0.30):
                        new_cm = Commander(commander_type=cm.commander_type,
                                           player_id=w.player_id,
                                           soldiers=1,
                                           location=w.location)
                        wp = game.get_player(w.player_id)
                        if wp:
                            wp.commanders[new_cm.name] = new_cm
                        w.mind_control_used.append(cm.name)
                        if cm in killed:
                            killed.remove(cm)
                        survivors.append(new_cm)
                        break
                cm.soldiers = 0
                cm.location = None

        return survivors, killed

    @staticmethod
    def _find_respawn_location(game: Game, player_id: int) -> Optional[Territory]:
        p = game.get_player(player_id)
        if not p:
            return None
        for tt in (TerrainType.CAPITAL, TerrainType.FORTRESS,
                   TerrainType.CITY, TerrainType.VILLAGE):
            for t in p.territories.values():
                if t.terrain_type == tt and t.owner_id == player_id:
                    return t
        return None

    # ------------------------------------------------------------------
    #  ДОХОД, БОНУСЫ, ПОБЕДА
    # ------------------------------------------------------------------
    @staticmethod
    def calculate_income(game: Game, player_id: int) -> int:
        p = game.get_player(player_id)
        if not p:
            return 0
        income = 0
        for t in p.territories.values():
            if t.owner_id == player_id:
                income += t.base_income
        # История (+40%)
        for c in p.alive_commanders:
            if c.commander_type == CommanderType.HISTORIA:
                income = int(income * (1 + COMMANDERS[CommanderType.HISTORIA].ability_params["bonus"]))
        # Нейтрина (+50%)
        for c in p.alive_commanders:
            if c.commander_type == CommanderType.NEUTRINA:
                income = int(income * (1 + COMMANDERS[CommanderType.NEUTRINA].ability_params["bonus"]))
        # Случайный бонус 0..60
        income += random.randint(GAME_CONFIG["min_harvest"], GAME_CONFIG["max_harvest"])
        income = int(income * game.harvest_multiplier)
        return max(0, income)

    @staticmethod
    def apply_round_bonuses(game: Game):
        """Бонусы за раунд (Никитумба). Вызывать один раз за раунд."""
        msgs = []
        for p in game.players.values():
            for c in p.alive_commanders:
                b = c.apply_round_bonus()
                if b > 0:
                    msgs.append(f"{c.name} получает +{b} солдат")
        return msgs

    @staticmethod
    def check_victory(game: Game) -> Optional[int]:
        """Победа: 48 очков контроля или уничтожение армии противника."""
        vp = GAME_CONFIG["victory_points"]
        for pid, p in game.players.items():
            if p.total_points >= vp:
                return pid
        if len(game.players) == 2:
            ids = list(game.players.keys())
            a, b = game.players[ids[0]], game.players[ids[1]]
            aa, ba = a.get_total_army(), b.get_total_army()
            if aa == 0 and ba > 0:
                return b.user_id
            if ba == 0 and aa > 0:
                return a.user_id
            if aa == 0 and ba == 0:
                return -1
        return None

    # ------------------------------------------------------------------
    #  ПОЛНЫЙ ЦИКЛ ХОДА
    # ------------------------------------------------------------------
    @staticmethod
    def end_planning_and_resolve(game: Game) -> Dict:
        """
        Вызывается сервером, когда оба игрока завершили планирование:
        1) apply_plans
        2) доход и бонусы
        3) проверка победы
        Возвращает сводку для отправки клиентам.
        """
        GameEngine.apply_plans(game)

        # Проверка победы после боёв
        winner = GameEngine.check_victory(game)
        if winner is not None:
            game.phase = GamePhase.FINISHED
            return {"finished": True, "winner": winner}

        # Доход
        game.phase = GamePhase.INCOME
        incomes = {}
        for pid in game.players:
            inc = GameEngine.calculate_income(game, pid)
            game.players[pid].resources += inc
            incomes[pid] = inc
        bonus_msgs = GameEngine.apply_round_bonuses(game)

        # Проверка победы после дохода (маловероятно, но на всякий случай)
        winner = GameEngine.check_victory(game)
        if winner is not None:
            game.phase = GamePhase.FINISHED
            return {"finished": True, "winner": winner}

        # Новый раунд
        game.round += 1
        game.harvest_multiplier = random.uniform(
            GAME_CONFIG["harvest_min"], GAME_CONFIG["harvest_max"]
        )
        game.phase = GamePhase.PLANNING
        for p in game.players.values():
            p.clear_actions()

        return {
            "finished": False,
            "incomes": incomes,
            "bonus_msgs": bonus_msgs,
            "round": game.round,
        }

    # ------------------------------------------------------------------
    #  ВСПОМОГАТЕЛЬНОЕ ДЛЯ КЛИЕНТА
    # ------------------------------------------------------------------
    @staticmethod
    def get_available_moves(game: Game, player_id: int, commander_name: str) -> List[str]:
        p = game.get_player(player_id)
        if not p:
            return []
        cmd = p.get_commander(commander_name)
        if not cmd or cmd.soldiers <= 0 or not cmd.location:
            return []
        out = []
        for tname in game.get_connected_territories(cmd.location):
            if game.can_move(cmd.location, tname, cmd):
                out.append(tname)
        return out