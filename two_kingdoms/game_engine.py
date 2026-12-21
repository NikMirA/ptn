"""
game_engine.py — Игровая логика «Два Королевства» (PyGame LAN-версия)
Все 23 пассивные способности командиров реализованы.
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
    #  ФАЗА ПЛАНИРОВАНИЯ
    # ------------------------------------------------------------------
    @staticmethod
    def apply_plans(game: Game):
        # 1. Покупки
        for player in game.players.values():
            GameEngine._apply_recruits(game, player)

        # 2. Собираем планы перемещений
        moves = []
        for player in game.players.values():
            for cmd_name, target in player.planned_moves.items():
                cmd = player.get_commander(cmd_name)
                if not cmd or cmd.soldiers <= 0 or not cmd.location:
                    continue

                # Ланселот: из столицы может пройти 2 объекта (доп. шаг)
                allowed_targets = GameEngine._get_valid_targets(game, player, cmd)
                if target not in allowed_targets:
                    logger.info(f"Недопустимый ход {cmd_name}: {cmd.location} -> {target}")
                    continue
                moves.append((player, cmd, cmd.location, target))

        # 3. Мирные и атакующие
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

        # 4. Мирные сразу
        for player, cmd, src, dst in peaceful:
            GameEngine._move_commander(game, player, cmd, src, dst)

        # 5. Атаки группируем по целям
        attacks_by_target: Dict[str, List[Tuple[Player, Commander]]] = {}
        for player, cmd, src, dst in attacks:
            attacks_by_target.setdefault(dst, []).append((player, cmd))

        for target_name, attackers in attacks_by_target.items():
            GameEngine._resolve_battle(game, target_name, attackers)

        # 6. Способности после боёв: Итачи (кража), Мышка (кража солдат), и т.д.
        GameEngine._post_battle_abilities(game)

        # 7. Очистка планов
        for player in game.players.values():
            player.planned_moves = {}
            player.planned_recruits = {}
            player.actions = {}

    @staticmethod
    def _get_valid_targets(game: Game, player: Player, cmd: Commander) -> List[str]:
        """Допустимые цели с учётом Ланселота (2 шага из столицы)."""
        base_targets = [
            t for t in game.get_connected_territories(cmd.location)
            if game.can_move(cmd.location, t, cmd)
        ]
        # Ланселот из столицы: +1 шаг (через соседний свой объект)
        if (cmd.commander_type == CommanderType.LANCELOT
                and cmd.location and cmd.location.startswith("Столица")):
            src_t = game.find_territory(cmd.location)
            if src_t and src_t.terrain_type == TerrainType.CAPITAL:
                extra = set()
                for nb in game.get_connected_territories(cmd.location):
                    nb_t = game.find_territory(nb)
                    if not nb_t or nb_t.owner_id != player.user_id:
                        continue
                    for nb2 in game.get_connected_territories(nb):
                        if nb2 == cmd.location:
                            continue
                        t2 = game.find_territory(nb2)
                        if not t2:
                            continue
                        if t2.owner_id is None or t2.owner_id == player.user_id:
                            if can_move_by_type(src_t.terrain_type, t2.terrain_type):
                                extra.add(nb2)
                base_targets.extend(extra)
        return base_targets

    @staticmethod
    def _apply_recruits(game: Game, player: Player):
        for key, amount in list(player.planned_recruits.items()):
            if amount <= 0:
                continue
            if key.startswith("Terr:"):
                tname = key[5:]
                terr = game.find_territory(tname)
                if not terr or terr.owner_id != player.user_id:
                    continue
                cost = min(amount, player.resources)
                terr.soldiers += cost
                player.resources -= cost
            elif key.startswith("Cmd:"):
                cname = key[4:]
                cmd = player.get_commander(cname)
                if not cmd or cmd.soldiers <= 0:
                    continue
                cost = min(amount, player.resources)
                cmd.soldiers += cost
                player.resources -= cost

    @staticmethod
    def _move_commander(game: Game, player: Player, cmd: Commander,
                        src: str, dst: str):
        src_t = game.find_territory(src)
        dst_t = game.find_territory(dst)
        if not src_t or not dst_t:
            return
        if cmd in src_t.garrison:
            src_t.garrison.remove(cmd)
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
        target = game.find_territory(target_name)
        if not target:
            return
        defender_id = target.owner_id
        defender = game.get_player(defender_id) if defender_id is not None else None

        attacker_player = attackers[0][0] if attackers else None
        attacker_id = attacker_player.user_id if attacker_player else None

        # --- Валир: ловушка на территории
        if target.has_trap and attacker_player:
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
                target.has_trap = False
                game.battle_logs.append({
                    "territory": target_name,
                    "description": f"💣 Ловушка Валира убила {dmg} солдат атакующих!"
                })

        # --- Баранцев: крепость +25 солдат в обороне (даже без гарнизона)
        defenders_cmds = [c for c in target.garrison if c.soldiers > 0] if defender else []
        garrison_soldiers = target.soldiers

        # Проверяем, есть ли у защитника Баранцев (где угодно) и цель — крепость
        if defender and target.terrain_type == TerrainType.FORTRESS:
            if any(c.commander_type == CommanderType.BARANTSEV for c in defender.alive_commanders):
                garrison_soldiers += 25
                game.battle_logs.append({
                    "territory": target_name,
                    "description": "🛡 Баранцев: +25 солдат в обороне крепости!"
                })

        # --- Подсчёт сил
        attacker_power = 0
        attacker_details = []
        for _, cmd in attackers:
            pw = cmd.calculate_power(True, target.terrain_type)
            attacker_power += pw
            attacker_details.append(f"{cmd.name}: {pw}")
        defender_power = garrison_soldiers
        defender_details = []
        if garrison_soldiers > 0:
            defender_details.append(f"Гарнизон: {garrison_soldiers}")
        for c in defenders_cmds:
            pw = c.calculate_power(False, target.terrain_type)
            defender_power += pw
            defender_details.append(f"{c.name}: {pw}")

        rf = random.uniform(-BATTLE_CONFIG["random_factor"], BATTLE_CONFIG["random_factor"])
        attacker_power_final = max(0, int(attacker_power * (1 + rf)))
        defender_power_final = max(0, int(defender_power * (1 - rf)))

        attacker_won = attacker_power_final > defender_power_final
        if defender_power == 0:
            attacker_won = True
            defender_power_final = 0

        # --- Нана: если её сторона проигрывает и она в бою — сбегает в свой тыл
        # Проверяем до применения потерь: если Нана среди проигрывающих — она не умирает
        nana_escaped = False
        if not attacker_won:
            # Проигрывают атакующие
            for p, cm in attackers:
                if cm.commander_type == CommanderType.NANA and cm.soldiers > 0:
                    GameEngine._nana_escape(game, p, cm)
                    nana_escaped = True
        else:
            # Проигрывают защитники
            for cm in defenders_cmds:
                if cm.commander_type == CommanderType.NANA and cm.soldiers > 0:
                    GameEngine._nana_escape(game, defender, cm)
                    nana_escaped = True

        # --- Потери победителя
        if attacker_won:
            total_loser = sum(cm.soldiers for cm in defenders_cmds) + garrison_soldiers
            winner_cmds = [cm for _, cm in attackers]
        else:
            total_loser = sum(cm.soldiers for _, cm in attackers)
            winner_cmds = defenders_cmds

        loss_pct = random.uniform(BATTLE_CONFIG["attacker_loss_min"],
                                  BATTLE_CONFIG["attacker_loss_max"])

        # Жан — снижение потерь победителя
        if any(cm.commander_type == CommanderType.JEAN for cm in winner_cmds):
            jean = next(cm for cm in winner_cmds if cm.commander_type == CommanderType.JEAN)
            reduction = 0.20 + 0.03 * jean.level
            reduction = min(0.50, reduction)
            loss_pct = max(0.0, loss_pct - reduction)

        winner_loss = int(total_loser * loss_pct)
        total_winner_soldiers = sum(cm.soldiers for cm in winner_cmds)
        if total_winner_soldiers > 0:
            for cm in winner_cmds:
                share = int((cm.soldiers / total_winner_soldiers) * winner_loss)
                cm.soldiers = max(0, cm.soldiers - share)
                if share > 0:
                    cm.gain_experience()
                    GameEngine._check_level_rewards(game, cm)

        # --- Обработка проигравших (смерть/выживание, Терминатор, Локи, Нейтрина)
        loser_cmds = []
        if attacker_won:
            loser_cmds = defenders_cmds
        else:
            loser_cmds = [cm for _, cm in attackers]

        # Ричард в бою — снижает выживаемость проигравших на 40%
        richard_in_battle = False
        all_battle_cmds = [cm for _, cm in attackers] + defenders_cmds
        if any(cm.commander_type == CommanderType.RICHARD for cm in all_battle_cmds):
            richard_in_battle = True

        survivors, killed = GameEngine._process_defeated(
            game, loser_cmds, winner_cmds, richard_in_battle
        )

        # --- Нейтрина: если у любой стороны проигравший союзник, забирает 35% павших
        # (упрощённо: для всех погибших в этом бою, если у их союзника есть Нейтрина)
        for dead in killed:
            owner = game.get_player(dead.player_id)
            if not owner:
                continue
            neutrina = owner.commanders.get("Нейтрина")
            if neutrina and neutrina.soldiers > 0:
                harvest = int(dead.pre_battle_soldiers * 0.35)
                if harvest > 0:
                    neutrina.soldiers += harvest
                    game.battle_logs.append({
                        "territory": target_name,
                        "description": f"⚡ Нейтрина призвала {harvest} солдат павшего {dead.name}"
                    })

        # --- Захват территории
        if attacker_won:
            # Одетта: 2 раза не даёт захватить (если она у защитника)
            deny = False
            if defender:
                odetta = None
                for c in defender.alive_commanders:
                    if c.commander_type == CommanderType.ODETTA and c.deny_capture_uses_left > 0:
                        odetta = c
                        break
                if odetta:
                    odetta.deny_capture_uses_left -= 1
                    deny = True
                    game.battle_logs.append({
                        "territory": target_name,
                        "description": f"🛡 Одетта не дала захватить {target_name}! (осталось {odetta.deny_capture_uses_left})"
                    })
                    # Противники отступают в свою столицу с остатками войск
                    for p, cm in attackers:
                        if cm.soldiers > 0:
                            cap = next((t for t in p.territories.values()
                                        if t.terrain_type == TerrainType.CAPITAL), None)
                            if cap:
                                cap.garrison.append(cm)
                                cm.location = cap.name
            if not deny:
                target.garrison = [c for c in target.garrison if c.soldiers > 0]
                target.soldiers = 0
                old_owner_id = target.owner_id
                target.owner_id = attacker_id
                if old_owner_id is not None:
                    old_p = game.get_player(old_owner_id)
                    if old_p:
                        old_p.total_points -= target.point_value
                win_p = game.get_player(attacker_id)
                if win_p:
                    win_p.total_points += target.point_value
                for p, cm in attackers:
                    if cm.soldiers > 0:
                        cm.location = target_name
                        if cm not in target.garrison:
                            target.garrison.append(cm)
                        cm.add_win()
                        GameEngine._check_level_rewards(game, cm)
                # Эрен: захваченный объект получает +100 солдат
                for p, cm in attackers:
                    if cm.commander_type == CommanderType.EREN:
                        target.soldiers += 100
                        game.battle_logs.append({
                            "territory": target_name,
                            "description": "🏰 Эрен: +100 солдат в захваченном объекте!"
                        })
                        break
        # --- Опыт за защиту (если защитники победили)
        if not attacker_won and defender:
            for cm in defenders_cmds:
                if cm.soldiers > 0:
                    cm.gain_experience()
                    GameEngine._check_level_rewards(game, cm)

        # --- Логи
        winner_name = "Атакующие" if attacker_won else "Защитники"
        report = {
            "territory": target_name,
            "attacker_power": attacker_power_final,
            "defender_power": defender_power_final,
            "winner": winner_name,
            "winner_loss": winner_loss,
            "survivors": [c.name for c in survivors],
            "killed": [c.name for c in killed],
            "description": (
                f"⚔ БИТВА ЗА {target_name}\n"
                f"Атакующие ({attacker_power_final}): " + "; ".join(attacker_details) + "\n"
                f"Защитники ({defender_power_final}): " + "; ".join(defender_details) + "\n"
                f"Итог: {'ПОБЕДА АТАКУЮЩИХ' if attacker_won else 'ОБОРОНА УСПЕШНА'}\n"
                f"Потери победителя: {winner_loss}\n"
                + (f"Выжили: {', '.join(c.name for c in survivors)}\n" if survivors else "")
                + (f"Погибли: {', '.join(c.name for c in killed)}\n" if killed else "")
            ),
            "is_capture": attacker_won,
        }
        game.battle_logs.append(report)
        logger.info(report["description"])

    @staticmethod
    def _nana_escape(game: Game, player: Player, cmd: Commander):
        """Нана сбегает в случайный союзный объект."""
        candidates = [t for t in player.territories.values()
                      if t.owner_id == player.user_id]
        if not candidates:
            return
        dst = random.choice(candidates)
        cmd.location = dst.name
        if cmd not in dst.garrison:
            dst.garrison.append(cmd)
        cmd.escaped = True
        game.battle_logs.append({
            "territory": dst.name,
            "description": f"🏃 Нана сбежала в {dst.name}"
        })

    @staticmethod
    def _process_defeated(game: Game,
                          loser_cmds: List[Commander],
                          winner_cmds: List[Commander],
                          richard_in_battle: bool) -> Tuple[List[Commander], List[Commander]]:
        survivors: List[Commander] = []
        killed: List[Commander] = []

        for cm in loser_cmds:
            cm.pre_battle_soldiers = cm.soldiers

            # Микаса: шанс смерти 5%
            death_chance = GAME_CONFIG["death_chance_base"]  # 40%
            if cm.commander_type == CommanderType.MIKASA:
                death_chance = 0.05

            # Ричард в бою: снижение выживания на 40%
            if richard_in_battle:
                death_chance += 0.40

            death_chance = max(0.0, min(death_chance, 1.0))

            # Терминатор: может воскресить (проверяем победителей)
            resurrected = False
            for w in winner_cmds:
                if (w.commander_type == CommanderType.TERMINATOR
                        and w.resurrect_uses_left > 0 and w.soldiers > 0):
                    # Воскрешение срабатывает, если командир должен был умереть
                    if random.random() < death_chance:
                        w.resurrect_uses_left -= 1
                        cm.soldiers = 1
                        respawn = GameEngine._find_respawn_location(game, cm.player_id)
                        if respawn:
                            cm.location = respawn.name
                            if cm not in respawn.garrison:
                                respawn.garrison.append(cm)
                        survivors.append(cm)
                        resurrected = True
                        game.battle_logs.append({
                            "territory": cm.location or "",
                            "description": f"🤖 Терминатор воскресил {cm.name}! (осталось {w.resurrect_uses_left})"
                        })
                        break
            if resurrected:
                continue

            if random.random() < death_chance:
                killed.append(cm)
                # Локи: 35% шанс переманить
                for w in winner_cmds:
                    if w.commander_type == CommanderType.LOKI:
                        if random.random() <= 0.35:
                            new_cm = Commander(
                                commander_type=cm.commander_type,
                                player_id=w.player_id,
                                soldiers=50,
                                location=None
                            )
                            wp = game.get_player(w.player_id)
                            if wp:
                                cap = next((t for t in wp.territories.values()
                                            if t.terrain_type == TerrainType.CAPITAL), None)
                                if cap:
                                    new_cm.location = cap.name
                                    cap.garrison.append(new_cm)
                                wp.commanders[new_cm.name] = new_cm
                            if cm in killed:
                                killed.remove(cm)
                            survivors.append(new_cm)
                            game.battle_logs.append({
                                "territory": "",
                                "description": f"👁 Локи переманил {cm.name} в столицу с 50 солдатами!"
                            })
                            break
                cm.soldiers = 0
                cm.location = None
            else:
                # Выжил
                survivors.append(cm)
                respawn = GameEngine._find_respawn_location(game, cm.player_id)
                if respawn:
                    cm.location = respawn.name
                    cm.soldiers = max(1, int(cm.soldiers * 0.5))
                    if cm not in respawn.garrison:
                        respawn.garrison.append(cm)
                    cm.gain_experience(0.5)
                else:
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

    @staticmethod
    def _check_level_rewards(game: Game, cmd: Commander):
        """Награды за 5 уровень (Син Дзин Пинь)."""
        if (cmd.commander_type == CommanderType.SIN_DZIN_PIN
                and cmd.level >= 5 and not cmd.level5_reward_claimed):
            cmd.level5_reward_claimed = True
            p = game.get_player(cmd.player_id)
            if p:
                # случайный командир в случайном союзном объекте
                territories = [t for t in p.territories.values()
                               if t.owner_id == p.user_id]
                if territories:
                    t = random.choice(territories)
                    ct = random.choice(list(CommanderType))
                    new_cm = Commander(commander_type=ct, player_id=p.user_id,
                                       soldiers=GAME_CONFIG["start_soldiers"],
                                       location=t.name)
                    p.commanders[new_cm.name] = new_cm
                    t.garrison.append(new_cm)
                    game.battle_logs.append({
                        "territory": t.name,
                        "description": f"✨ Син Дзин Пинь призвал {new_cm.name} в {t.name}!"
                    })

    # ------------------------------------------------------------------
    #  ПОСТБОЕВЫЕ СПОСОБНОСТИ (Итачи, Мышка)
    # ------------------------------------------------------------------
    @staticmethod
    def _post_battle_abilities(game: Game):
        # Итачи: 25% шанс украсть вражеский город/деревню
        for p in game.players.values():
            itachi = p.commanders.get("Итачи")
            if not itachi or itachi.steal_uses_left <= 0 or itachi.soldiers <= 0:
                continue
            if random.random() > 0.25:
                continue
            opp = game.get_opponent(p.user_id)
            if not opp:
                continue
            candidates = [t for t in opp.territories.values()
                          if t.owner_id == opp.user_id
                          and t.terrain_type in (TerrainType.CITY, TerrainType.VILLAGE)
                          and not any(c.soldiers > 0 for c in t.garrison)]
            if not candidates:
                continue
            target = random.choice(candidates)
            old_owner = target.owner_id
            target.owner_id = p.user_id
            opp.total_points -= target.point_value
            p.total_points += target.point_value
            itachi.steal_uses_left -= 1
            game.battle_logs.append({
                "territory": target.name,
                "description": f"🥷 Итачи украл {target.name}! (осталось {itachi.steal_uses_left})"
            })

        # Мышка: крадёт солдат у вражеских командиров, если у них <50
        for p in game.players.values():
            mouse = p.commanders.get("Мышка")
            if not mouse:
                continue
            opp = game.get_opponent(p.user_id)
            if not opp:
                continue
            for cm in opp.alive_commanders:
                if cm.soldiers < 50:
                    stolen = max(0, cm.soldiers - 1)
                    if stolen > 0:
                        cm.soldiers = 1
                        mouse.soldiers += stolen
                        game.battle_logs.append({
                            "territory": "",
                            "description": f"🐭 Мышка украла {stolen} солдат у {cm.name}!"
                        })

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
        # История +20%
        if any(c.commander_type == CommanderType.HISTORIA for c in p.alive_commanders):
            income = int(income * 1.20)
        # Базовый рандом 0..60
        income += random.randint(GAME_CONFIG["min_harvest"], GAME_CONFIG["max_harvest"])
        income = int(income * game.harvest_multiplier)
        return max(0, income)

    @staticmethod
    def apply_round_bonuses(game: Game):
        msgs = []
        for p in game.players.values():
            for c in p.alive_commanders:
                b = c.apply_round_bonus()
                if b > 0:
                    msgs.append(f"{c.name} получает +{b} солдат")
        return msgs

    @staticmethod
    def check_victory(game: Game) -> Optional[int]:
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
    #  КОНЕЦ ПЛАНИРОВАНИЯ
    # ------------------------------------------------------------------
    @staticmethod
    def end_planning_and_resolve(game: Game) -> Dict:
        GameEngine.apply_plans(game)

        winner = GameEngine.check_victory(game)
        if winner is not None:
            game.phase = GamePhase.FINISHED
            return {"finished": True, "winner": winner}

        game.phase = GamePhase.INCOME
        incomes = {}
        for pid in game.players:
            inc = GameEngine.calculate_income(game, pid)
            game.players[pid].resources += inc
            incomes[pid] = inc
        bonus_msgs = GameEngine.apply_round_bonuses(game)

        winner = GameEngine.check_victory(game)
        if winner is not None:
            game.phase = GamePhase.FINISHED
            return {"finished": True, "winner": winner}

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

    @staticmethod
    def get_available_moves(game: Game, player_id: int, commander_name: str) -> List[str]:
        p = game.get_player(player_id)
        if not p:
            return []
        cmd = p.get_commander(commander_name)
        if not cmd or cmd.soldiers <= 0 or not cmd.location:
            return []
        return GameEngine._get_valid_targets(game, p, cmd)