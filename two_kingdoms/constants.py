"""
constants.py — Константы игры «Два Королевства» (PyGame LAN-версия)
Обновлённые командиры (23 шт) и способности под новые правила.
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
    NANA = 9          # бывшая Конни
    ANNI = 10
    GOSSEN = 11
    ODETTA = 12
    NIKITUMBA = 13
    BARANTSEV = 15
    DART_VEYPER = 16
    RICHARD = 17
    SIN_DZIN_PIN = 18
    TERMINATOR = 21
    ITACHI = 22
    NEUTRINA = 23
    VALIR = 24
    LOKI = 25
    MOUSE = 20        # бывшая Чебурашка (Мышка)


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
    CommanderType.LEVI: CommanderStats(
        name="Леви",
        description="+35% мощи армии навсегда",
        attack_modifier=1.35,
        special_ability="always_bonus",
        ability_params={"bonus": 0.35}
    ),
    CommanderType.MIKASA: CommanderStats(
        name="Микаса",
        description="Шанс выжить в проигранной битве +35% (шанс смерти 5%)",
        special_ability="high_survival",
        ability_params={"death_chance": 0.05}
    ),
    CommanderType.LANCELOT: CommanderStats(
        name="Ланселот",
        description="Из столицы может пройти через 2 объекта",
        special_ability="double_move_from_capital",
        ability_params={"extra_hops": 1}
    ),
    CommanderType.ARMIN: CommanderStats(
        name="Армин",
        description="Начинает с 4 уровня. Максимальный уровень — 15",
        special_ability="high_start_level",
        ability_params={"start_level": 4, "max_level": 15}
    ),
    CommanderType.EREN: CommanderStats(
        name="Эрен",
        description="Захваченный объект получает +100 солдат в оборону",
        attack_modifier=1.50,
        special_ability="capture_garrison",
        ability_params={"soldiers": 100}
    ),
    CommanderType.HISTORIA: CommanderStats(
        name="История",
        description="Доход всей страны +20%",
        resource_modifier=1.20,
        special_ability="income_boost",
        ability_params={"bonus": 0.20}
    ),
    CommanderType.JEAN: CommanderStats(
        name="Жан",
        description="Потери победителя −20% (+3% за уровень Жана, до −50%)",
        special_ability="loss_reduction",
        ability_params={"base": 0.20, "per_level": 0.03, "max": 0.50}
    ),
    CommanderType.SASHA: CommanderStats(
        name="Саша",
        description="Всем союзным командирам +2 уровня",
        resource_modifier=1.30,
        special_ability="level_boost",
        ability_params={"levels": 2}
    ),
    CommanderType.NANA: CommanderStats(
        name="Нана",
        description="При вражеском преимуществе сбегает в случайный союзный объект",
        special_ability="escape_on_disadvantage",
        ability_params={}
    ),
    CommanderType.ANNI: CommanderStats(
        name="Анни",
        description="+50% мощи при обороне объекта",
        defense_modifier=1.50,
        special_ability="defense_bonus",
        ability_params={"bonus": 0.50}
    ),
    CommanderType.GOSSEN: CommanderStats(
        name="Госсен",
        description="+60% мощи при атаке/обороне на деревнях",
        special_ability="village_bonus",
        ability_params={"bonus": 0.60}
    ),
    CommanderType.ODETTA: CommanderStats(
        name="Одетта",
        description="2 раза за игру не даёт захватить объект (противники отступают в столицу)",
        defense_modifier=1.25,
        special_ability="deny_capture",
        ability_params={"uses": 2}
    ),
    CommanderType.NIKITUMBA: CommanderStats(
        name="Никитумба",
        description="+6 бесплатных солдат каждый раунд",
        special_ability="round_soldiers",
        ability_params={"soldiers_per_round": 6}
    ),
    CommanderType.BARANTSEV: CommanderStats(
        name="Баранцев",
        description="Оборона любой крепости +25 солдат (даже без гарнизона)",
        special_ability="fortress_bonus",
        ability_params={"soldiers": 25}
    ),
    CommanderType.DART_VEYPER: CommanderStats(
        name="Дарт Вейпер",
        description="На 5 уровне получает 300 солдат",
        special_ability="level_reward_soldiers",
        ability_params={"level": 5, "soldiers": 300}
    ),
    CommanderType.RICHARD: CommanderStats(
        name="Ричард",
        description="Снижает шанс выжить проигравшему командиру на 40%",
        attack_modifier=1.15,
        defense_modifier=1.15,
        special_ability="survival_reduction",
        ability_params={"reduction": 0.40}
    ),
    CommanderType.SIN_DZIN_PIN: CommanderStats(
        name="Син Дзин Пинь",
        description="На 5 уровне получает случайного командира в случайном союзном объекте",
        defense_modifier=1.50,
        special_ability="level_reward_commander",
        ability_params={"level": 5}
    ),
    CommanderType.TERMINATOR: CommanderStats(
        name="Терминатор",
        description="Воскрешает павших командиров (максимум 2 раза за игру)",
        attack_modifier=1.25,
        defense_modifier=1.25,
        special_ability="resurrect",
        ability_params={"uses": 2}
    ),
    CommanderType.ITACHI: CommanderStats(
        name="Итачи",
        description="25% шанс украсть вражеский город/деревню за раунд (до 3 раз)",
        attack_modifier=1.30,
        special_ability="steal_territory",
        ability_params={"chance": 0.25, "uses": 3}
    ),
    CommanderType.NEUTRINA: CommanderStats(
        name="Нейтрина",
        description="При проигранной битве союзника забирает 35% павших солдат",
        resource_modifier=1.30,
        special_ability="soul_harvest",
        ability_params={"fraction": 0.35}
    ),
    CommanderType.VALIR: CommanderStats(
        name="Валир",
        description="2 скрытые ловушки: атакующий теряет 60% армии перед боем",
        special_ability="booby_trap",
        ability_params={"traps": 2, "damage": 0.60}
    ),
    CommanderType.LOKI: CommanderStats(
        name="Локи",
        description="35% шанс переманить погибшего врага в столицу с 50 солдатами",
        special_ability="mind_control",
        ability_params={"chance": 0.35, "soldiers": 50}
    ),
    CommanderType.MOUSE: CommanderStats(
        name="Мышка",
        description="Крадёт солдат у вражеских командиров (<50 → оставляет 1)",
        special_ability="steal_soldiers",
        ability_params={"threshold": 50}
    ),
}

GAME_CONFIG = {
    "total_points": 56,
    "victory_points": 48,
    "patrols_per_turn": 0,
    "initial_resources": 100,
    "max_commanders": 5,
    "start_soldiers": 50,
    "start_level": 1,
    "max_level": 10,
    "level_bonus_per_lvl": 0.05,
    "death_chance_base": 0.40,
    "soldiers_per_resource": 1,
    "min_harvest": 0,
    "max_harvest": 60,
    "harvest_min": 0.8,
    "harvest_max": 1.2,
    "battle_random_min": -0.20,
    "battle_random_max": 0.20,
    "winner_loss_min": 0.35,
    "winner_loss_max": 0.50,
}

BATTLE_CONFIG = {
    "attacker_loss_min": 0.35,
    "attacker_loss_max": 0.50,
    "random_factor": 0.20,
    "capital_defense_bonus": 1.50,
    "fortress_defense_bonus": 1.30,
    "city_defense_bonus": 1.10,
    "village_defense_bonus": 1.0,
}


def _build_internal_connections(player_suffix: str) -> List[tuple]:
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
    for c in (c1, c2, c3):
        for v in (v1, v2, v3):
            edges.append((c, v))
    edges += [(v1, v2), (v1, v3), (v2, v3)]
    return edges


def _build_inter_connections() -> List[tuple]:
    edges = []
    for i in (1, 2, 3):
        edges.append((f"Город{i}_1", f"Город{i}_2"))
    for i in (1, 2, 3):
        edges.append((f"Деревня{i}_1", f"Деревня{i}_2"))
    for ci in (1, 2, 3):
        for vi in (1, 2, 3):
            edges.append((f"Город{ci}_1", f"Деревня{vi}_2"))
    for ci in (1, 2, 3):
        for vi in (1, 2, 3):
            edges.append((f"Город{ci}_2", f"Деревня{vi}_1"))
    return edges


def get_all_connections() -> Dict[str, List[str]]:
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
    allowed = {
        TerrainType.CAPITAL: {TerrainType.FORTRESS},
        TerrainType.FORTRESS: {TerrainType.CAPITAL, TerrainType.CITY},
        TerrainType.CITY: {TerrainType.FORTRESS, TerrainType.CITY, TerrainType.VILLAGE},
        TerrainType.VILLAGE: {TerrainType.CITY, TerrainType.VILLAGE},
    }
    return to_type in allowed.get(from_type, set())


def can_attack_by_type(from_type: TerrainType, to_type: TerrainType) -> bool:
    if to_type in (TerrainType.CITY, TerrainType.VILLAGE):
        return from_type in (TerrainType.CITY, TerrainType.VILLAGE)
    return from_type == TerrainType.CITY


def validate_config() -> List[str]:
    errors = []
    names = [c.name for c in COMMANDERS.values()]
    if len(names) != len(set(names)):
        errors.append("Дублирующиеся имена командиров")
    conn = get_all_connections()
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