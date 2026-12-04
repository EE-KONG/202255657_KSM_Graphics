"""Statue-triggered road encounters, navigation and patrol/chase enemy AI."""

import heapq
import math
import random

import numpy as np

from physics import push_out
from skills import Enemy, sweep


class RoadNavigation:
    STEP = 2.0

    def __init__(self, props, colliders):
        self.colliders = colliders
        self.bounds = [(c, (c[1][0], c[1][1], c[2][0], c[2][1]) if c[0] == "box"
                        else (c[1][0] - c[2], c[1][1] - c[2], c[1][0] + c[2], c[1][1] + c[2]))
                       for c in colliders]
        self.nodes = {}
        for inst in props:
            if "road" not in inst.name and "path" not in inst.name:
                continue
            lo, hi = inst.aabb()
            for x in range(math.ceil(lo[0] / self.STEP), math.floor(hi[0] / self.STEP) + 1):
                for z in range(math.ceil(lo[2] / self.STEP), math.floor(hi[2] / self.STEP) + 1):
                    point = np.array([x * self.STEP, 0., z * self.STEP])
                    if self.clear(point, 0.8):
                        self.nodes[x, z] = point
        self.edges = {}
        for key, point in self.nodes.items():
            neighbors = []
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                other = (key[0] + dx, key[1] + dz)
                if other in self.nodes and self.line_clear(point, self.nodes[other], 0.75):
                    neighbors.append(other)
            self.edges[key] = neighbors

    def clear(self, point, radius):
        x, z = point[0], point[2]
        for c in self.colliders:
            if c[0] == "box":
                dx = x - min(c[2][0], max(c[1][0], x))
                dz = z - min(c[2][1], max(c[1][1], z))
                if dx * dx + dz * dz < radius * radius:
                    return False
            elif (x - c[1][0]) ** 2 + (z - c[1][1]) ** 2 < (radius + c[2]) ** 2:
                return False
        return True

    def line_clear(self, a, b, radius):
        direction = b - a
        direction[1] = 0
        distance = float(np.linalg.norm(direction))
        if distance < 1e-6:
            return True
        left, right = min(a[0], b[0]) - radius, max(a[0], b[0]) + radius
        top, bottom = min(a[2], b[2]) - radius, max(a[2], b[2]) + radius
        nearby = [c for c, (x0, z0, x1, z1) in self.bounds
                  if x1 >= left and x0 <= right and z1 >= top and z0 <= bottom]
        return not sweep(a, direction / distance, distance, radius, nearby, [])[2]

    def nearest(self, pos):
        return min(self.nodes, key=lambda key: (self.nodes[key][0] - pos[0]) ** 2
                   + (self.nodes[key][2] - pos[2]) ** 2, default=None)

    def path(self, start, goal):
        source, target = self.nearest(start), self.nearest(goal)
        if source is None or target is None:
            return []
        queue = [(0., source)]
        cost, previous = {source: 0.}, {}
        while queue:
            _, key = heapq.heappop(queue)
            if key == target:
                route = [key]
                while key in previous:
                    key = previous[key]
                    route.append(key)
                return [self.nodes[node].copy() for node in reversed(route)]
            for neighbor in self.edges[key]:
                new_cost = cost[key] + math.hypot(neighbor[0] - key[0], neighbor[1] - key[1])
                if new_cost < cost.get(neighbor, math.inf):
                    cost[neighbor], previous[neighbor] = new_cost, key
                    heuristic = math.hypot(neighbor[0] - target[0], neighbor[1] - target[1])
                    heapq.heappush(queue, (new_cost + heuristic, neighbor))
        return []

    def spawn_positions(self, count, player_pos, rng, distance=5., radius=0.4):
        # Spawn only on the player's connected road network so every enemy is reachable.
        root = self.nearest(player_pos)
        if root is None:
            return []
        reachable, queue = {root}, [root]
        for key in queue:
            for neighbor in self.edges[key]:
                if neighbor not in reachable:
                    reachable.add(neighbor)
                    queue.append(neighbor)
        candidates = [self.nodes[key] for key in sorted(reachable)]
        rng.shuffle(candidates)
        positions = []
        for point in candidates:
            if np.linalg.norm((point - player_pos)[[0, 2]]) < distance:
                continue
            if not self.clear(point, radius):
                continue
            if all(np.linalg.norm((point - other)[[0, 2]]) >= 2.0 for other in positions):
                positions.append(point.copy())
                if len(positions) == count:
                    return positions
        return []


class Mob(Enemy):
    PATROL_RADIUS = 6.0

    def __init__(self, inst, boss=False, seed=None):
        super().__init__(inst, 1000 if boss else 100, "보스" if boss else "잡몹")
        self.boss = boss
        self.RADIUS = 0.7 if boss else 0.4
        self.home = self.pos.copy()
        self.state = "PATROL"
        self.detect_range = 12.0 if boss else 8.0
        self.lose_range = 20.0 if boss else 14.0
        self.damage = 20 if boss else 10
        self.attack_range = 1.5 if boss else 1.1
        self.attack_interval = 1.2 if boss else 1.0
        self.attack_cooldown = 0.
        self.route = []
        self.route_timer = 0.
        self.patrol_wait = 0.
        self.rng = random.Random(seed)

    def take_damage(self, amount):
        if self.hp <= 0:
            return False
        self.hp = max(0, self.hp - max(0, amount))
        return self.hp == 0

    def update(self, dt):
        # Encounter mobs never inherit the training dummy's automatic resurrection.
        if self.hp > 0 and self.inst.animator:
            self.inst.animator.update(dt)

    def update_ai(self, dt, player, navigation, peers, on_attack):
        if self.hp <= 0 or player.hp <= 0:
            return
        self.attack_cooldown = max(0., self.attack_cooldown - dt)
        self.route_timer -= dt
        delta = player.pos - self.pos
        distance = float(np.linalg.norm(delta[[0, 2]]))
        previous_state = self.state
        if distance <= self.detect_range:
            self.state = "CHASE"
        elif self.state == "CHASE" and distance > self.lose_range:
            self.state = "RETURN"
        if previous_state != self.state:
            self.route = []
            self.route_timer = 0.
        if self.state == "CHASE" and distance <= self.attack_range:
            if navigation.line_clear(self.pos, player.pos, self.RADIUS):
                if self.attack_cooldown <= 0:
                    on_attack(self.damage)
                    self.attack_cooldown = self.attack_interval
                self._animate(dt, "idle")
                return
        target = None
        speed = 2.8 if self.boss else 2.5
        if self.state == "CHASE":
            if navigation.line_clear(self.pos, player.pos, self.RADIUS):
                target = player.pos
            elif self.route_timer <= 0:
                self.route = navigation.path(self.pos, player.pos)
                self.route_timer = 0.7
        elif self.state == "RETURN":
            if np.linalg.norm((self.pos - self.home)[[0, 2]]) < 0.5:
                self.state, self.route = "PATROL", []
            elif self.route_timer <= 0:
                self.route = navigation.path(self.pos, self.home)
                self.route_timer = 1.
        else:
            speed = 1.2
            self.patrol_wait -= dt
            if not self.route and self.patrol_wait <= 0:
                nearby = [point for point in navigation.nodes.values()
                          if np.linalg.norm((point - self.home)[[0, 2]]) <= self.PATROL_RADIUS]
                if nearby:
                    self.route = navigation.path(self.pos, self.rng.choice(nearby))
                self.patrol_wait = self.rng.uniform(1., 2.)
        if target is None:
            while self.route and np.linalg.norm((self.route[0] - self.pos)[[0, 2]]) < 0.3:
                self.route.pop(0)
            if self.route:
                target = self.route[0]
        if target is None:
            self._animate(dt, "idle")
            return
        direction = target - self.pos
        direction[1] = 0
        length = float(np.linalg.norm(direction))
        if length < 1e-6:
            self._animate(dt, "idle")
            return
        direction /= length
        self.inst.heading = math.atan2(direction[0], direction[2])
        travel = min(speed * dt, length)
        steps = max(1, math.ceil(travel / 0.2))
        colliders = navigation.colliders + [
            ("circle", peer.pos[[0, 2]], peer.RADIUS, 2.)
            for peer in peers if peer is not self and peer.hp > 0]
        colliders.append(("circle", player.pos[[0, 2]], player.RADIUS, 2.))
        for _ in range(steps):
            candidate = self.pos + direction * (travel / steps)
            push_out(candidate, self.RADIUS, colliders)
            self.inst.pos[:] = candidate
        self._animate(dt, "run" if self.state == "CHASE" else "walk")

    def _animate(self, dt, clip):
        if self.inst.animator:
            self.inst.animator.play(clip)
            self.inst.animator.update(dt)


class Encounter:
    MOB_COUNT = 3  # reduced for testing

    def __init__(self, navigation, enemies, spawn, rng=None):
        self.navigation, self.enemies, self.spawn = navigation, enemies, spawn
        self.rng = rng or random.Random()
        self.stage = "IDLE"

    @property
    def active(self):
        return self.stage in ("WAVE", "BOSS")

    @property
    def status(self):
        if self.stage == "WAVE":
            return f"잡몹 남음: {sum(e.hp > 0 for e in self.enemies)} / {self.MOB_COUNT}"
        if self.stage == "BOSS":
            boss = next(e for e in self.enemies if e.boss)
            return f"보스 HP: {boss.hp} / {boss.max_hp}"
        return "전투 완료! 석상에서 재도전" if self.stage == "CLEARED" else "중앙 석상에서 전투 시작"

    def start(self, player):
        if self.active or player.hp <= 0:
            return False
        positions = self.navigation.spawn_positions(self.MOB_COUNT, player.pos, self.rng)
        if not positions:
            return False
        self.enemies[:] = [self.spawn(pos, False, index) for index, pos in enumerate(positions)]
        self.stage = "WAVE"
        return True

    def reset(self):
        removed = [enemy.inst for enemy in self.enemies]
        self.enemies.clear()
        self.stage = "IDLE"
        return removed

    def update(self, dt, player, on_attack):
        if not self.active or player.hp <= 0:
            return
        for enemy in self.enemies:
            enemy.update_ai(dt, player, self.navigation, self.enemies, on_attack)
            if player.hp <= 0:
                return
        if any(enemy.hp > 0 for enemy in self.enemies):
            return
        if self.stage == "WAVE":
            positions = self.navigation.spawn_positions(1, player.pos, self.rng, distance=8., radius=0.7)
            if positions:
                self.enemies.append(self.spawn(positions[0], True, 0))
                self.stage = "BOSS"
        else:
            self.stage = "CLEARED"
