"""
models.py — Модели данных «Два Королевства» (PyGame LAN-версия)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional
import random
import logging

from constants import (
    TerrainType, CommanderType, CommanderStats, COMMANDERS,
    GAME_CONFIG, BATTLE_CONFIG, can_move_by_type, can_attack_by_type,
    get_all_connections
)

logger = logging.getLogger(__name__)


class GamePhase(Enum):
    WAITING = "ожидание"
    CHOOSING_COMMANDERS = "выбор командиров"
    PLANNING = "планирование"
    RESOLUTION = "разрешение"
    INCOME = "доход"
    FINISHED = "завершена"


@dataclass
class Territory:
    name: str
    terrain_type: TerrainType
    owner_id: Optional[int] = None
    soldiers: int = 0
    garrison: List['Commander'] = field(default_factory=list)
    point_value: int = 0
    base_income: int = 0
    # Координаты для отрисовки на карте (заполняются клиентом/сервером)
    pos_x: float = 0.0
    pos_y: float = 0.0

    def __post_init__(self):
        if self.point_value == 0:
            self.point_value = self.terrain_type.points
        if self.base_income == 0:
            self.base_income = self.terrain_type.base_income

    @property
    def total_defense(self) -> int:
        total = self.soldiers
        for c in self.garrison:
            if c.soldiers > 0:
                total += c.soldiers
        return total

    def get_garrison_info(self) -> str:
        if self.soldiers == 0 and not any(c.soldiers > 0 for c in self.garrison):
            return "пусто"
        parts = []
        if self.soldiers > 0:
            parts.append(f"{self.soldiers}⚔")
        for c in self.garrison:
            if c.soldiers > 0:
                parts.append(f"{c.name}:{c.soldiers}⚔")
        return ", ".join(parts)


@dataclass
class Commander:
    commander_type: CommanderType
    player_id: int
    soldiers: int = 0
    location: Optional[str] = None
    level: int = 1
    experience: int = 0
    wins: int = 0
    battles_participated: int = 0

    # Оставлено для совместимости (патруль отключён)
    is_patrolling: bool = False
    patrol_type: Optional[TerrainType] = None
    patrol_original_location: Optional[str] = None

    special_ability_used: bool = False
    ability_cooldown: int = 0
    max_ability_cooldown: int = 0

    pre_battle_soldiers: int = 0
    booby_trap_target: Optional[str] = None
    mind_control_used: List[str] = field(default_factory=list)
    veteran_battles_left: int = 3
    random_capture_used: int = 0
    random_capture_max: int = 2
    spider_sense_active: bool = False

    @property
    def name(self) -> str:
        return COMMANDERS[self.commander_type].name

    @property
    def description(self) -> str:
        return COMMANDERS[self.commander_type].description

    @property
    def stats(self) -> CommanderStats:
        return COMMANDERS[self.commander_type]

    def get_power_multiplier(self, is_attacker: bool, terrain_type: Optional[TerrainType] = None) -> float:
        m = 1.0
        if is_attacker:
            m *= self.stats.attack_modifier
        else:
            m *= self.stats.defense_modifier
        m *= (1 + (self.level - 1) * 0.05)
        if terrain_type:
            if terrain_type == TerrainType.CAPITAL:
                m *= BATTLE_CONFIG["capital_defense_bonus"]
            elif terrain_type == TerrainType.FORTRESS:
                m *= BATTLE_CONFIG["fortress_defense_bonus"]
            elif terrain_type == TerrainType.CITY:
                m *= BATTLE_CONFIG["city_defense_bonus"]
            elif terrain_type == TerrainType.VILLAGE:
                m *= BATTLE_CONFIG["village_defense_bonus"]
        if self.is_patrolling:
            # отключено, но оставим множитель 1.0
            pass
        return m

    def calculate_power(self, is_attacker: bool, terrain_type: Optional[TerrainType] = None) -> int:
        if self.soldiers == 0:
            return 0
        power = self.soldiers * self.get_power_multiplier(is_attacker, terrain_type)
        # Эрен — трансформация раз за бой
        if (self.commander_type == CommanderType.EREN and is_attacker
                and not self.special_ability_used and self.soldiers >= 10):
            power *= self.stats.ability_params.get("bonus", 2.0)
            self.special_ability_used = True
        # ±20% рандом
        power *= 1 + random.uniform(-0.20, 0.20)
        return max(0, int(power))

    def add_win(self):
        self.wins += 1
        self.gain_experience()

    def gain_experience(self, multiplier: float = 1.0):
        exp = int(10 * multiplier)
        if self.commander_type == CommanderType.DART_VEYPER:
            exp = int(exp * self.stats.ability_params.get("multiplier", 2.0))
        self.experience += exp
        req = self.get_experience_required()
        while self.experience >= req and self.level < self.get_max_level():
            self.level += 1
            self.experience -= req
            req = self.get_experience_required()

    def get_experience_required(self) -> int:
        return 10 * (self.level ** 2)

    def get_max_level(self) -> int:
        return 10

    def apply_round_bonus(self) -> int:
        if self.commander_type == CommanderType.NIKITUMBA and self.soldiers > 0:
            b = self.stats.ability_params.get("soldiers_per_round", 5)
            self.soldiers += b
            return b
        return 0

    def can_resurrect(self, dead: 'Commander') -> bool:
        return (self.commander_type == CommanderType.TERMINATOR
                and self.soldiers > 0 and not self.special_ability_used)

    def resurrect_commander(self, dead: 'Commander') -> bool:
        if not self.can_resurrect(dead):
            return False
        dead.soldiers = 1
        self.special_ability_used = True
        self.soldiers = int(self.soldiers * 0.5)
        return True

    def reset_special_abilities(self):
        self.special_ability_used = False
        if self.ability_cooldown > 0:
            self.ability_cooldown -= 1

    def to_dict(self) -> Dict:
        return {
            "commander_type": self.commander_type.name,
            "player_id": self.player_id,
            "soldiers": self.soldiers,
            "location": self.location,
            "level": self.level,
            "experience": self.experience,
            "wins": self.wins,
            "battles_participated": self.battles_participated,
        }


@dataclass
class Player:
    user_id: int
    username: str
    country_name: str = ""
    resources: int = GAME_CONFIG["initial_resources"]
    territories: Dict[str, Territory] = field(default_factory=dict)
    commanders: Dict[str, Commander] = field(default_factory=dict)
    total_points: int = 0
    is_ready: bool = False
    patrols_used: int = 0
    actions: Dict[str, Dict] = field(default_factory=dict)
    # Планы хода: {commander_name: target_territory} и покупки {territory: amount}
    planned_moves: Dict[str, str] = field(default_factory=dict)
    planned_recruits: Dict[str, int] = field(default_factory=dict)

    @property
    def alive_commanders(self) -> List[Commander]:
        return [c for c in self.commanders.values() if c.soldiers > 0]

    def get_commander(self, name: str) -> Optional[Commander]:
        return self.commanders.get(name)

    def get_territory(self, name: str) -> Optional[Territory]:
        return self.territories.get(name)

    def get_total_army(self) -> int:
        total = sum(c.soldiers for c in self.commanders.values())
        for t in self.territories.values():
            if t.owner_id == self.user_id:
                total += t.soldiers
        return total

    def clear_actions(self):
        self.actions = {}
        self.patrols_used = 0
        self.planned_moves = {}
        self.planned_recruits = {}

    def to_dict(self) -> Dict:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "country_name": self.country_name,
            "resources": self.resources,
            "total_points": self.total_points,
            "is_ready": self.is_ready,
        }


@dataclass
class Game:
    game_id: str
    phase: GamePhase = GamePhase.WAITING
    players: Dict[int, Player] = field(default_factory=dict)
    round: int = 0
    harvest_multiplier: float = 1.0
    battle_logs: List[Dict] = field(default_factory=list)
    connections: Dict[str, List[str]] = field(default_factory=get_all_connections)

    def add_player(self, user_id: int, username: str) -> Player:
        p = Player(user_id=user_id, username=username)
        self.players[user_id] = p
        return p

    def get_player(self, user_id: int) -> Optional[Player]:
        return self.players.get(user_id)

    def find_territory(self, name: str) -> Optional[Territory]:
        for p in self.players.values():
            if name in p.territories:
                return p.territories[name]
        return None

    def get_connected_territories(self, territory_name: str) -> List[str]:
        return self.connections.get(territory_name, [])

    def get_opponent_id(self, player_id: int) -> Optional[int]:
        for pid in self.players:
            if pid != player_id:
                return pid
        return None

    def get_opponent(self, player_id: int) -> Optional[Player]:
        oid = self.get_opponent_id(player_id)
        return self.players.get(oid) if oid else None

    def can_move(self, from_location: str, to_location: str, commander: Commander) -> bool:
        from_t = self.find_territory(from_location)
        to_t = self.find_territory(to_location)
        if not from_t or not to_t:
            return False
        if to_location not in self.get_connected_territories(from_location):
            return False

        # Нельзя входить в свою же локацию
        if from_location == to_location:
            return False

        is_own = to_t.owner_id == commander.player_id
        is_neutral = to_t.owner_id is None
        is_enemy = to_t.owner_id is not None and to_t.owner_id != commander.player_id

        if is_own or is_neutral:
            return can_move_by_type(from_t.terrain_type, to_t.terrain_type)

        if is_enemy:
            if not can_attack_by_type(from_t.terrain_type, to_t.terrain_type):
                return False
            # На вражескую крепость/столицу — только из захваченного вражеского города
            if to_t.terrain_type in (TerrainType.FORTRESS, TerrainType.CAPITAL):
                if from_t.terrain_type != TerrainType.CITY:
                    return False
                # город должен быть вражеским (захваченным)
                if from_t.owner_id == commander.player_id:
                    return False
            return True
        return False

    def initialize_territories(self, player_id: int, names: Optional[Dict[str, str]] = None):
        """Создать 9 территорий игрока с новыми названиями и очками."""
        p = self.get_player(player_id)
        if not p:
            return
        suffix = f"_{player_id}"
        # Имена можно передать, но по умолчанию — стандартные с суффиксом
        specs = [
            ("Столица", TerrainType.CAPITAL),
            ("Крепость1", TerrainType.FORTRESS),
            ("Крепость2", TerrainType.FORTRESS),
            ("Город1", TerrainType.CITY),
            ("Город2", TerrainType.CITY),
            ("Город3", TerrainType.CITY),
            ("Деревня1", TerrainType.VILLAGE),
            ("Деревня2", TerrainType.VILLAGE),
            ("Деревня3", TerrainType.VILLAGE),
        ]
        for base, ttype in specs:
            tname = f"{base}{suffix}"
            t = Territory(name=tname, terrain_type=ttype, owner_id=player_id)
            p.territories[tname] = t
        p.total_points = sum(t.point_value for t in p.territories.values())

    def initialize_commanders(self, player_id: int, selected_types: List[CommanderType]):
        p = self.get_player(player_id)
        if not p:
            return
        capital = next((t for t in p.territories.values() if t.terrain_type == TerrainType.CAPITAL), None)
        if not capital:
            return
        for ct in selected_types[:GAME_CONFIG["max_commanders"]]:
            c = Commander(commander_type=ct, player_id=player_id,
                          location=capital.name, soldiers=10)
            if ct == CommanderType.CHEBURASHKA:
                c.veteran_battles_left = 3
            if ct == CommanderType.NIKITUMBA:
                c.soldiers += 10
            p.commanders[c.name] = c
            capital.garrison.append(c)

    def to_dict(self) -> Dict:
        return {
            "game_id": self.game_id,
            "phase": self.phase.name,
            "round": self.round,
            "harvest_multiplier": self.harvest_multiplier,
            "players": {pid: p.to_dict() for pid, p in self.players.items()},
        }