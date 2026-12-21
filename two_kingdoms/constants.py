"""
constants.py — Константы игры «Два Королевства» (PyGame LAN-версия)
"""

from enum import Enum
from dataclasses import dataclass
from typing import Dict, List, Optional


class TerrainType(Enum):
    CAPITAL = "столица"
    FORTRESS = "крепость"
    CITY = "город"
    VILLAGE = "деревня"

    @property
    def icon(self) -> str:
        return {
            TerrainType.CAPITAL: "Ст",
            TerrainType.FORTRESS: "Кр",
            TerrainType.CITY: "Гор",
            TerrainType.VILLAGE: "Д",
        }[self]

    @property
    def points(self) -> int:
        # Обновлённые очки: 5 / 4 / 3 / 2
        return {
            TerrainType.CAPITAL: 5,
            TerrainType.FORTRESS: 4,
            TerrainType.CITY: 3,
            TerrainType.VILLAGE: 2,
        }[self]

    @property
    def base_income(self) -> int:
        return {
            TerrainType.CAPITAL: 100,
            TerrainType.FORTRESS: 40,
            TerrainType.CITY: 30,
            TerrainType.VILLAGE: 20,
        }[self]

    @property
    def radius_units(self) -> float:
        """Условный размер кружка на карте (для отрисовки)"""
        return {
            TerrainType.CAPITAL: 3.0,
            TerrainType.FORTRESS: 2.5,
            TerrainType.CITY: 2.0,
            TerrainType.VILLAGE: 1.3,
        }[self]


class CommanderType(Enum):
    LEVI = 1
    MIKASA = 2
    LANCELOT = 3
    ARMIN = 4
    EREN = 5
    HISTORIA = 6
    JEAN = 7
    SASHA = 8
    CONNIE = 9
    ANNI = 10
    GOSSEN = 11
    ODETTA = 12
    NIKITUMBA = 13
    DRACO = 14
    BARANTSEV = 15
    DART_VEYPER = 16
    RICHARD = 17
    SIN_DZIN_PIN = 18
    SPIDERMAN = 19
    CHEBURASHKA = 20
    TERMINATOR = 21
    ITACHI = 22
    NEUTRINA = 23
    VALIR = 24
    LOKI = 25


@dataclass
class CommanderStats:
    name: str
    description: str
    attack_modifier: float = 1.0
    defense_modifier: float = 1.0
    resource_modifier: float = 1.0
    special_ability: Optional[str] = None
    ability_params: Optional[Dict] = None


COMMANDERS: Dict[CommanderType, CommanderStats] = {
    CommanderType.LEVI: CommanderStats("Леви", "Легендарный капитан", attack_modifier=1.35,
                                       special_ability="berserk", ability_params={"bonus": 0.35}),
    CommanderType.MIKASA: CommanderStats("Микаса", "Непобедимый воин", defense_modifier=1.30,
                                         special_ability="shield", ability_params={"bonus": 0.30}),
    CommanderType.LANCELOT: CommanderStats("Ланселот", "Рыцарь Круглого Стола", attack_modifier=1.40,
                                            special_ability="double_attack", ability_params={"chance": 0.30}),
    CommanderType.ARMIN: CommanderStats("Армин", "Стратег и тактик", attack_modifier=1.20, defense_modifier=1.20,
                                         special_ability="scout", ability_params={"bonus": 0.50}),
    CommanderType.EREN: CommanderStats("Эрен", "Атакующий Титан", attack_modifier=1.50,
                                        special_ability="titan_transform", ability_params={"bonus": 2.0, "cooldown": 3}),
    CommanderType.HISTORIA: CommanderStats("История", "Королева людей", resource_modifier=1.40,
                                            special_ability="royal_income", ability_params={"bonus": 0.40}),
    CommanderType.JEAN: CommanderStats("Жан", "Тактик и лидер", attack_modifier=1.20, defense_modifier=1.20,
                                        special_ability="patrol_bonus", ability_params={"bonus": 0.20}),
    CommanderType.SASHA: CommanderStats("Саша", "Мастер выживания", resource_modifier=1.30,
                                         special_ability="hunter", ability_params={"bonus": 0.30}),
    CommanderType.CONNIE: CommanderStats("Конни", "Быстрый и ловкий", attack_modifier=1.15,
                                          special_ability="fast_movement", ability_params={"extra_moves": 1}),
    CommanderType.ANNI: CommanderStats("Анни", "Кристаллическая женщина", defense_modifier=1.50,
                                        special_ability="crystalize", ability_params={"bonus": 0.50}),
    CommanderType.GOSSEN: CommanderStats("Госсен", "Боевой маг", attack_modifier=1.35,
                                          special_ability="magic_attack", ability_params={"bonus": 0.35}),
    CommanderType.ODETTA: CommanderStats("Одетта", "Защитница королевства", defense_modifier=1.25,
                                          special_ability="guardian", ability_params={"bonus": 0.25}),
    CommanderType.NIKITUMBA: CommanderStats("Никитумба", "Повелитель зверей",
                                             special_ability="animal_friend", ability_params={"soldiers_per_round": 5}),
    CommanderType.DRACO: CommanderStats("Драко", "Огненный дракон", attack_modifier=1.45,
                                         special_ability="fire_breath", ability_params={"bonus": 0.45}),
    CommanderType.BARANTSEV: CommanderStats("Баранцев", "Старый воин", attack_modifier=1.20, defense_modifier=1.20,
                                             special_ability="veteran", ability_params={"bonus": 0.20}),
    CommanderType.DART_VEYPER: CommanderStats("Дарт Вейпер", "Темный лорд", attack_modifier=1.30,
                                               special_ability="exp_bonus", ability_params={"multiplier": 2.0}),
    CommanderType.RICHARD: CommanderStats("Ричард", "Львиное Сердце", attack_modifier=1.15, defense_modifier=1.15,
                                           special_ability="all_rounder", ability_params={"bonus": 0.15}),
    CommanderType.SIN_DZIN_PIN: CommanderStats("Син Дзин Пинь", "Мастер защиты", defense_modifier=1.50,
                                                special_ability="fortress_wall", ability_params={"bonus": 0.50}),
    CommanderType.SPIDERMAN: CommanderStats("Человек-паук", "Паутина судьбы",
                                             special_ability="spider_sense", ability_params={"scout_range": 2}),
    CommanderType.CHEBURASHKA: CommanderStats("Чебурашка", "Неизвестный науке зверь",
                                               special_ability="veteran_bonus", ability_params={"battles": 3, "bonus": 0.50}),
    CommanderType.TERMINATOR: CommanderStats("Терминатор", "Кибернетический организм", attack_modifier=1.25,
                                              defense_modifier=1.25, special_ability="immortal",
                                              ability_params={"survive_chance": 0.50}),
    CommanderType.ITACHI: CommanderStats("Итачи", "Гений клана Учиха", attack_modifier=1.30,
                                          special_ability="genjutsu", ability_params={"debuff": 0.30}),
    CommanderType.NEUTRINA: CommanderStats("Нейтрина", "Хранительница энергии", resource_modifier=1.50,
                                            special_ability="energy_boost", ability_params={"bonus": 0.50}),
    CommanderType.VALIR: CommanderStats("Валир", "Теневой убийца",
                                         special_ability="booby_trap", ability_params={"damage": 0.60}),
    CommanderType.LOKI: CommanderStats("Локи", "Бог обмана",
                                        special_ability="illusion", ability_params={"dodge_chance": 0.30}),
}

# Игровые параметры
GAME_CONFIG = {
    "total_points": 56,          # 28 у каждого игрока
    "victory_points": 48,        # 85% всей карты
    "patrols_per_turn": 0,       # патруль отключён
    "initial_resources": 100,
    "max_commanders": 5,
    "soldiers_per_resource": 1,
    "min_harvest": 0,
    "max_harvest": 60,
    "harvest_min": 0.8,
    "harvest_max": 1.2,
    "battle_random_min": -0.20,
    "battle_random_max": 0.20,
    "winner_loss_min": 0.35,
    "winner_loss_max": 0.50,
    "base_survival_chance": 0.30,
}

BATTLE_CONFIG = {
    "attacker_loss_min": 0.35,
    "attacker_loss_max": 0.50,
    "defender_loss": 1.0,
    "random_factor": 0.20,
    "commander_survive_chance": 0.30,
    "capital_defense_bonus": 1.50,
    "fortress_defense_bonus": 1.30,
    "city_defense_bonus": 1.10,
    "village_defense_bonus": 1.0,
}


def _build_internal_connections(player_suffix: str) -> List[tuple]:
    """
    Внутренние связи (I) для одного игрока.
    Имена объектов: Столица{suffix}, Крепость1{suffix}, ..., Деревня3{suffix}
    """
    s = player_suffix
    cap = f"Столица{s}"
    f1, f2 = f"Крепость1{s}", f"Крепость2{s}"
    c1, c2, c3 = f"Город1{s}", f"Город2{s}", f"Город3{s}"
    v1, v2, v3 = f"Деревня1{s}", f"Деревня2{s}", f"Деревня3{s}"

    edges = [
        (cap, f1), (cap, f2),
        (f1, c1), (f1, c2),
        (f2, c2), (f2, c3),
        (c1, c2), (c1, c3),
        (c2, c3),
    ]
    # города <-> деревни (все со всеми)
    for c in (c1, c2, c3):
        for v in (v1, v2, v3):
            edges.append((c, v))
    # деревни <-> деревни
    edges += [(v1, v2), (v1, v3), (v2, v3)]
    return edges


def _build_inter_connections() -> List[tuple]:
    """
    Межгосударственные связи (II):
    города и деревни 1-го игрока <-> города и деревни 2-го игрока.
    """
    edges = []
    # Города1/2/3 ↔ Города1/2/3
    for i in (1, 2, 3):
        edges.append((f"Город{i}_1", f"Город{i}_2"))
    # Деревни1/2/3 ↔ Деревни1/2/3
    for i in (1, 2, 3):
        edges.append((f"Деревня{i}_1", f"Деревня{i}_2"))
    # Города 1-го ↔ Деревни 2-го
    for ci in (1, 2, 3):
        for vi in (1, 2, 3):
            edges.append((f"Город{ci}_1", f"Деревня{vi}_2"))
    # Города 2-го ↔ Деревни 1-го
    for ci in (1, 2, 3):
        for vi in (1, 2, 3):
            edges.append((f"Город{ci}_2", f"Деревня{vi}_1"))
    return edges


def get_all_connections() -> Dict[str, List[str]]:
    """Вернуть словарь связей: имя объекта -> список соседей (двунаправленно)."""
    edges = _build_internal_connections("_1") + _build_internal_connections("_2") + _build_inter_connections()
    conn: Dict[str, List[str]] = {}
    for a, b in edges:
        conn.setdefault(a, [])
        conn.setdefault(b, [])
        if b not in conn[a]:
            conn[a].append(b)
        if a not in conn[b]:
            conn[b].append(a)
    return conn


def can_move_by_type(from_type: TerrainType, to_type: TerrainType) -> bool:
    """
    Разрешено ли перемещение по своим/нейтральным территориям.
    По новым правилам (I):
      Столица -> Крепость
      Крепость -> Столица, Город
      Город -> Крепость, Город, Деревня
      Деревня -> Город, Деревня
    """
    allowed = {
        TerrainType.CAPITAL: {TerrainType.FORTRESS},
        TerrainType.FORTRESS: {TerrainType.CAPITAL, TerrainType.CITY},
        TerrainType.CITY: {TerrainType.FORTRESS, TerrainType.CITY, TerrainType.VILLAGE},
        TerrainType.VILLAGE: {TerrainType.CITY, TerrainType.VILLAGE},
    }
    return to_type in allowed.get(from_type, set())


def can_attack_by_type(from_type: TerrainType, to_type: TerrainType) -> bool:
    """
    Атака (II): на вражеский город/деревню можно из города/деревни.
    На вражескую крепость/столицу — только из захваченного вражеского города
    (это проверяется уже по фактическим владельцам в движке).
    """
    if to_type in (TerrainType.CITY, TerrainType.VILLAGE):
        return from_type in (TerrainType.CITY, TerrainType.VILLAGE)
    # крепость/столица врага — только если from_type == CITY и это город врага
    # (фактическая проверка владельца — в GameEngine)
    return from_type == TerrainType.CITY


def validate_config() -> List[str]:
    errors = []
    names = [c.name for c in COMMANDERS.values()]
    if len(names) != len(set(names)):
        errors.append("Дублирующиеся имена командиров")
    conn = get_all_connections()
    # проверим, что все 18 объектов присутствуют
    expected = []
    for s in ("_1", "_2"):
        expected += [f"Столица{s}", f"Крепость1{s}", f"Крепость2{s}",
                     f"Город1{s}", f"Город2{s}", f"Город3{s}",
                     f"Деревня1{s}", f"Деревня2{s}", f"Деревня3{s}"]
    for e in expected:
        if e not in conn:
            errors.append(f"Объект без связей: {e}")
    return errors


if __name__ == "__main__":
    errs = validate_config()
    if errs:
        print("Ошибки конфигурации:")
        for x in errs:
            print(" -", x)
    else:
        print("Конфигурация корректна")
        print("Командиров:", len(COMMANDERS))
        print("Объектов:", len(get_all_connections()))
        total_pts = sum(t.points for t in TerrainType)
        print("Очков на игрока:", sum([TerrainType.CAPITAL.points,
                                       2 * TerrainType.FORTRESS.points,
                                       3 * TerrainType.CITY.points,
                                       3 * TerrainType.VILLAGE.points]))