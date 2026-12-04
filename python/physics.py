"""Collision, a bouncing ball, and mouse picking with rays.

Colliders live on the ground plane (x, z), because characters only walk:
  ("box", lo, hi, height)       axis-aligned rectangle, from an AABB (houses, cars, fences)
  ("circle", center, r, height) a trunk (trees) or a small round thing
The three.js track (web/physics.js) uses the same rules and numbers.
"""
import math

import numpy as np

# models that never block anyone (flat or tiny)
SKIP = ("flower", "grass", "plant", "mushroom", "path", "driveway", "ground", "lily", "crop", "road", "tile")
# models where only a thin trunk or pole at the model origin blocks: (name part, radius in m)
POLES = (("tree", 0.35), ("light", 0.2), ("sign", 0.15), ("parasol", 0.15), ("pole", 0.2))


def make_collider(name, lo, hi, pos):
    """Pick a collider shape from the model name, its world AABB and its position."""
    height = hi[1] - lo[1]
    if any(k in name for k in SKIP) or height < 0.4:
        return None
    for part, r in POLES:                      # wide canopy or arm, only the pole blocks
        if part in name:
            return ("circle", np.array([pos[0], pos[2]]), r, height)
    return ("box", np.array([lo[0], lo[2]]), np.array([hi[0], hi[2]]), height)


def push_out(pos, radius, colliders):
    """Move a circle (pos.xz, radius) out of every collider. Sliding along walls
    comes for free: only the component into the wall is removed."""
    p = np.array([pos[0], pos[2]])
    for c in colliders:
        if c[0] == "box":
            lo, hi = c[1], c[2]
            q = np.clip(p, lo, hi)             # closest point of the box
            d = p - q
            dist = float(np.hypot(*d))
            if dist >= radius:
                continue
            if dist > 1e-9:                    # outside the box, but too close
                p = q + d / dist * radius
            else:                              # centre inside: leave by the nearest side
                gaps = [p[0] - lo[0], hi[0] - p[0], p[1] - lo[1], hi[1] - p[1]]
                k = int(np.argmin(gaps))
                if k == 0: p[0] = lo[0] - radius
                elif k == 1: p[0] = hi[0] + radius
                elif k == 2: p[1] = lo[1] - radius
                else: p[1] = hi[1] + radius
        else:
            center, r = c[1], c[2]
            d = p - center
            dist = float(np.hypot(*d))
            if dist < r + radius:
                n = d / dist if dist > 1e-9 else np.array([1.0, 0.0])
                p = center + n * (r + radius)
    pos[0], pos[2] = p[0], p[1]
    return pos


class Ball:
    DAMAGE = 20
    LIFETIME = 3.0          # seconds of active gameplay after being thrown
    RADIUS = 0.18            # m
    GRAVITY = 9.8            # m/s^2
    BOUNCE = 0.55            # restitution on the ground
    WALL_BOUNCE = 0.5        # restitution on walls
    ROLL_DRAG = 2.5          # 1/s, rolling friction while on the ground

    def __init__(self, inst):
        self.inst = inst         # the sphere instance that gets drawn
        self.vel = np.zeros(3)
        self.held = True         # in someone's hand or mouth: physics off
        self.age = 0.0
        self.on_hit = []         # observers: f(ball, kind, speed), kind is "ground" or "wall"
        self.inst.pos[:] = (0, -10, 0)

    @property
    def pos(self):
        return self.inst.pos

    @property
    def speed(self):
        return float(np.linalg.norm(self.vel))

    @property
    def expired(self):
        return self.age >= self.LIFETIME

    @property
    def resting(self):
        return not self.held and self.pos[1] <= self.RADIUS + 1e-3 and self.speed < 0.6

    def throw(self, start, velocity):
        self.age = 0.0
        self.inst.pos[:] = start
        self.vel = np.array(velocity, float)
        self.held = False

    def hold_at(self, p):
        self.held = True
        self.vel[:] = 0
        self.inst.pos[:] = p

    def drop_at(self, p):
        self.held = False
        self.vel[:] = 0
        self.inst.pos[:] = (p[0], self.RADIUS, p[2])

    def update(self, dt, colliders, targets=(), on_damage=None):
        self.age += dt
        if self.expired or self.held:
            return
        # semi-implicit Euler: update velocity first, then position
        self.vel[1] -= self.GRAVITY * dt
        start = self.pos.copy()
        end = start + self.vel * dt
        if self._hit_enemy(start, end, colliders, targets, on_damage):
            return
        self.inst.pos += self.vel * dt
        p = self.inst.pos
        if p[1] < self.RADIUS:                         # ground
            p[1] = self.RADIUS
            if self.vel[1] < 0:
                if self.vel[1] < -0.8:
                    for f in self.on_hit:
                        f(self, "ground", -self.vel[1])
                self.vel[1] = -self.vel[1] * self.BOUNCE
                if self.vel[1] < 0.4:
                    self.vel[1] = 0.0
        if p[1] <= self.RADIUS + 1e-3:                 # rolling
            self.vel[[0, 2]] *= math.exp(-self.ROLL_DRAG * dt)
            if np.hypot(self.vel[0], self.vel[2]) < 0.05:
                self.vel[[0, 2]] = 0.0
        for c in colliders:                            # walls: push out and reflect
            if p[1] > c[3]:
                continue
            before = np.array([p[0], p[2]])
            push_out(p, self.RADIUS, [c])
            moved = np.array([p[0], p[2]]) - before
            n = float(np.hypot(*moved))
            if n > 1e-9:
                n2 = moved / n
                vn = self.vel[0] * n2[0] + self.vel[2] * n2[1]
                if vn < 0:
                    if vn < -0.8:
                        for f in self.on_hit:
                            f(self, "wall", -vn)
                    self.vel[0] -= (1 + self.WALL_BOUNCE) * vn * n2[0]
                    self.vel[2] -= (1 + self.WALL_BOUNCE) * vn * n2[1]

    def _hit_enemy(self, start, end, colliders, targets, on_damage):
        """Sweep the ball's volume; the first live target takes a single hit."""
        delta = end - start
        distance = float(np.linalg.norm(delta))
        if distance < 1e-9:
            return False
        axis = delta / distance
        target, nearest = None, distance
        for enemy, lo, hi in targets:
            if enemy.hp <= 0:
                continue
            lo, hi = lo - self.RADIUS, hi + self.RADIUS
            t = 0.0 if np.all(start >= lo) and np.all(start <= hi) else ray_aabb(start, axis, lo, hi)
            if t is not None and t <= nearest:
                target, nearest = enemy, t
        if target is None:
            return False
        # A wall or tree before the target blocks the shot, even at high speed.
        wall, wall_t = None, nearest
        for collider in colliders:
            if collider[0] == "box":
                lo = np.array([collider[1][0], 0., collider[1][1]]) - self.RADIUS
                hi = np.array([collider[2][0], collider[3], collider[2][1]]) + self.RADIUS
                t = 0.0 if np.all(start >= lo) and np.all(start <= hi) else ray_aabb(start, axis, lo, hi)
                normal = None
                if t is not None:
                    point = start + axis * t
                    gaps = np.concatenate((np.abs(point - lo), np.abs(point - hi)))
                    face = int(np.argmin(gaps))
                    normal = np.zeros(3)
                    normal[face % 3] = -1. if face < 3 else 1.
            else:
                t, normal = ray_cylinder(start, axis, collider[1], collider[2] + self.RADIUS,
                                         -self.RADIUS, collider[3] + self.RADIUS)
            if t is not None and t <= wall_t:
                wall, wall_t = normal, t
        if wall is not None:
            self.inst.pos[:] = start + axis * max(0., wall_t - 1e-4)
            incoming = float(np.dot(self.vel, wall))
            if incoming < 0:
                self.vel -= (1 + self.WALL_BOUNCE) * incoming * wall
                for callback in self.on_hit:
                    callback(self, "wall", -incoming)
            return True
        self.inst.pos[:] = start + axis * nearest
        self.age = self.LIFETIME
        if on_damage is not None:
            on_damage(target, self.DAMAGE)
        else:
            target.take_damage(self.DAMAGE)
        return True


def ray_cylinder(origin, axis, center, radius, bottom, top):
    """Ray intersection with a vertical collision cylinder, including its caps."""
    delta = origin[[0, 2]] - center
    ground_axis = axis[[0, 2]]
    a = float(np.dot(ground_axis, ground_axis))
    b = float(np.dot(delta, ground_axis))
    c = float(np.dot(delta, delta)) - radius * radius
    candidates = []
    if c <= 0 and bottom <= origin[1] <= top:
        normal = np.array([delta[0], 0., delta[1]])
        norm = np.linalg.norm(normal)
        return 0., normal / norm if norm > 1e-9 else -axis
    if a > 1e-9 and b * b - a * c >= 0:
        root = math.sqrt(b * b - a * c)
        for t in ((-b - root) / a, (-b + root) / a):
            y = origin[1] + axis[1] * t
            if t >= 0 and bottom <= y <= top:
                point = origin + axis * t
                normal = np.array([point[0] - center[0], 0., point[2] - center[1]]) / radius
                candidates.append((t, normal))
    if abs(axis[1]) > 1e-9:
        for y, sign in ((bottom, -1.), (top, 1.)):
            t = (y - origin[1]) / axis[1]
            if t >= 0 and np.linalg.norm((origin + axis * t)[[0, 2]] - center) <= radius:
                candidates.append((t, np.array([0., sign, 0.])))
    return min(candidates, key=lambda pair: pair[0]) if candidates else (None, None)


# ---------------------------------------------------------------- picking
def mouse_ray(mx, my, width, height, view, proj):
    """World-space ray through pixel (mx, my). Pixel y grows downward."""
    ndc = np.array([2 * mx / width - 1, 1 - 2 * my / height])
    inv = np.linalg.inv(proj @ view)
    near = inv @ np.array([ndc[0], ndc[1], -1, 1])
    far = inv @ np.array([ndc[0], ndc[1], 1, 1])
    near, far = near[:3] / near[3], far[:3] / far[3]
    d = far - near
    return near, d / np.linalg.norm(d)


def ray_aabb(o, d, lo, hi):
    """Slab method: distance to the first hit, or None."""
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / d
        t1, t2 = (lo - o) * inv, (hi - o) * inv
    tmin = np.nanmax(np.minimum(t1, t2))
    tmax = np.nanmin(np.maximum(t1, t2))
    if tmax < max(tmin, 0.0):
        return None
    return float(tmin if tmin > 0 else tmax)


def ray_ground(o, d):
    """Distance to the plane y = 0, or None."""
    if abs(d[1]) < 1e-9:
        return None
    t = -o[1] / d[1]
    return t if t > 0 else None
