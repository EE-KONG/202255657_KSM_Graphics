"""Skill balance, swept collisions, and player/dog combat."""

import math

import numpy as np


MAX_SKILL_LEVEL = 10


def skill_stats(skill, level):
    if skill == "dash_upgrade":
        return 4.0 + 0.5 * level, 20 + 10 * level
    return 8.0 + level, 25 + 10 * level


def skill_description(skill, level):
    reach, damage = skill_stats(skill, level)
    label = "돌진 거리" if skill == "dash_upgrade" else "인식 사거리"
    if level >= MAX_SKILL_LEVEL:
        return f"{label} {reach:g}m · 피해 {damage} (최대 강화)"
    next_reach, next_damage = skill_stats(skill, level + 1)
    return f"{label} {reach:g} → {next_reach:g}m · 피해 {damage} → {next_damage}"


def circle_hit(origin, direction, center, radius):
    delta = origin - center
    along = float(np.dot(delta, direction))
    outside = float(np.dot(delta, delta)) - radius * radius
    if outside <= 1e-9:
        return 0.0 if along <= 0 else None
    discriminant = along * along - outside
    if discriminant < 0:
        return None
    t = -along - math.sqrt(discriminant)
    return t if t >= 0 else None


def box_hit(origin, direction, lo, hi):
    entry, exit = -math.inf, math.inf
    for axis in range(2):
        if abs(direction[axis]) < 1e-9:
            if origin[axis] < lo[axis] or origin[axis] > hi[axis]:
                return None
            continue
        a, b = sorted(((lo[axis] - origin[axis]) / direction[axis],
                       (hi[axis] - origin[axis]) / direction[axis]))
        entry, exit = max(entry, a), min(exit, b)
    if exit <= 1e-9 or exit < entry:
        return None
    return max(0.0, entry)


def sweep(pos, direction, distance, radius, colliders, entities):
    """Sweep a ground circle through a complete frame, preventing tunneling."""
    origin, axis = pos[[0, 2]], direction[[0, 2]]
    travel, hit, blocked = distance, None, False
    for collider in colliders:
        if collider[0] == "box":
            t = box_hit(origin, axis, collider[1] - radius, collider[2] + radius)
        else:
            t = circle_hit(origin, axis, collider[1], collider[2] + radius)
        if t is not None and t <= travel:
            travel, hit, blocked = t, None, True
    for entity in entities:
        t = circle_hit(origin, axis, entity.pos[[0, 2]], radius + getattr(entity, "RADIUS", 0.4))
        if t is not None and t <= travel:
            travel, hit, blocked = t, entity, True
    return max(0.0, travel - (1e-4 if blocked else 0)), hit, blocked


class Enemy:
    RADIUS = 0.4

    def __init__(self, inst, hp=100, name="훈련용 적"):
        self.inst, self.max_hp, self.name = inst, hp, name
        self.hp = hp
        self.respawn_timer = 0.0
        if inst.animator:
            inst.animator.play("idle")

    @property
    def pos(self):
        return self.inst.pos

    def take_damage(self, amount):
        if self.hp <= 0:
            return False
        self.hp = max(0, self.hp - amount)
        if self.hp == 0:
            self.respawn_timer = 5.0
            return True
        return False

    def update(self, dt):
        if self.hp <= 0:
            self.respawn_timer -= dt
            if self.respawn_timer <= 0:
                self.hp = self.max_hp
        if self.hp > 0 and self.inst.animator:
            self.inst.animator.update(dt)


class Combat:
    DASH_SPEED = 14.0
    DOG_SPEED = 10.0
    DASH_COOLDOWN = 2.0
    DOG_COOLDOWN = 10.0

    def __init__(self, player, dog, enemies, colliders=(), bystanders=(), on_defeat=None):
        self.player, self.dog, self.enemies = player, dog, enemies
        self.colliders, self.bystanders = colliders, bystanders
        self.on_defeat = on_defeat
        self.dash_remaining = 0.0
        self.dash_direction = np.zeros(3)
        self.dash_damage = 0
        self.target = None
        self.dog_remaining = 0.0
        self.dog_damage = 0
        self.dash_cooldown = 0.0
        self.dog_cooldown = 0.0

    def update_cooldowns(self, dt):
        if self.player.hp > 0:
            self.dash_cooldown = max(0.0, self.dash_cooldown - max(0., dt))
            self.dog_cooldown = max(0.0, self.dog_cooldown - max(0., dt))

    def reset_cooldowns(self):
        self.dash_cooldown = self.dog_cooldown = 0.0

    @property
    def dashing(self):
        return self.dash_remaining > 0

    def cancel(self):
        self.dash_remaining = 0.0
        if self.target is not None:
            self.dog.set_state("FOLLOW")
        self.target = None

    def cast_dash(self):
        if self.dashing or self.player.hp <= 0 or self.dash_cooldown > 1e-9:
            return False
        self.dash_remaining, self.dash_damage = skill_stats(
            "dash_upgrade", self.player.skill_levels["dash_upgrade"])
        h = self.player.inst.heading
        self.dash_direction = np.array([math.sin(h), 0., math.cos(h)])
        self.player.look_at, self.player.emote = None, 0.0
        self.dash_cooldown = self.DASH_COOLDOWN
        return True

    def cast_dog(self):
        if self.target is not None or self.player.hp <= 0 or self.dog_cooldown > 1e-9:
            return False
        reach, damage = skill_stats("dog_bash_upgrade", self.player.skill_levels["dog_bash_upgrade"])
        nearby = [(float(np.linalg.norm((enemy.pos - self.dog.pos)[[0, 2]])), enemy)
                  for enemy in self.enemies if enemy.hp > 0]
        nearby = [(distance, enemy) for distance, enemy in nearby if distance <= reach]
        if not nearby:
            return False
        self.target = min(nearby, key=lambda pair: pair[0])[1]
        self.dog_remaining, self.dog_damage = reach + 1, damage
        self.dog.inst.pos[1] = 0
        self.dog.set_state("ATTACK")
        self.dog_cooldown = self.DOG_COOLDOWN
        return True

    def _damage(self, enemy, damage):
        if isinstance(enemy, Enemy) and enemy.take_damage(damage) and self.on_defeat:
            self.on_defeat(enemy)

    def update_player(self, dt):
        if not self.dashing:
            return False
        entities = [self.dog, *self.bystanders, *(e for e in self.enemies if e.hp > 0)]
        distance = min(self.dash_remaining, self.DASH_SPEED * dt)
        step, hit, blocked = sweep(self.player.pos, self.dash_direction, distance,
                                   self.player.RADIUS, self.colliders, entities)
        self.player.inst.pos += self.dash_direction * step
        self.dash_remaining = max(0.0, self.dash_remaining - distance)
        if blocked:
            self._damage(hit, self.dash_damage)
            self.dash_remaining = 0.0
        self.player.anim.play("sprint")
        self.player.anim.update(dt)
        return True

    def update_dog(self, dt):
        if self.target is None:
            return False
        if self.target.hp <= 0:
            self.dog.set_state("FOLLOW")
            self.target = None
            return True
        direction = self.target.pos - self.dog.pos
        direction[1] = 0
        distance = float(np.linalg.norm(direction))
        if distance <= self.dog.RADIUS + self.target.RADIUS:
            self._damage(self.target, self.dog_damage)
            self.dog.set_state("FOLLOW")
            self.target = None
            return True
        direction /= distance
        self.dog.inst.heading = math.atan2(direction[0], direction[2])
        budget = min(self.dog_remaining, self.DOG_SPEED * dt, distance)
        entities = [*(e for e in self.enemies if e.hp > 0), *self.bystanders]
        step, hit, blocked = sweep(self.dog.pos, direction, budget, self.dog.RADIUS,
                                   self.colliders, entities)
        self.dog.inst.pos += direction * step
        self.dog_remaining -= budget
        self.dog.anim.play("run")
        self.dog.anim.update(dt)
        if blocked or self.dog_remaining <= 0:
            if blocked:
                self._damage(hit, self.dog_damage)
            self.dog.set_state("FOLLOW")
            self.dog.greeted = True
            self.target = None
        return True
