"""Gold dropped on defeat and collected by walking nearby."""

import numpy as np


class GoldLoot:
    MOB_AMOUNT = 300
    BOSS_AMOUNT = 1000
    PICKUP_RADIUS = 1.5

    def __init__(self, make_instance):
        self.make_instance = make_instance
        self.drops = []
        self.claimed = set()
        self.notice_timer = 0.0
        self.last_pickup = 0

    @property
    def notice(self):
        return f"+{self.last_pickup} G 획득" if self.notice_timer > 0 else ""

    def drop(self, enemy):
        if enemy.hp > 0 or enemy in self.claimed:
            return
        self.claimed.add(enemy)
        pos = enemy.pos.copy()
        pos[1] = 0.25
        inst = self.make_instance(pos)
        inst.gold_amount = self.BOSS_AMOUNT if getattr(enemy, "boss", False) else self.MOB_AMOUNT
        self.drops.append(inst)

    def update(self, dt, player):
        if player.hp <= 0:
            return [], 0
        self.notice_timer = max(0., self.notice_timer - dt)
        picked = []
        for inst in self.drops:
            if np.linalg.norm((inst.pos - player.pos)[[0, 2]]) <= self.PICKUP_RADIUS:
                picked.append(inst)
        if picked:
            self.drops[:] = [inst for inst in self.drops if not any(inst is item for item in picked)]
            self.last_pickup = sum(inst.gold_amount for inst in picked)
            self.notice_timer = 2.0
        return picked, sum(inst.gold_amount for inst in picked)
