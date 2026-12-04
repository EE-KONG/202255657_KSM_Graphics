import unittest
from types import SimpleNamespace

import numpy as np

from loot import GoldLoot
from skills import Enemy


class LootTests(unittest.TestCase):
    def setUp(self):
        self.loot = GoldLoot(lambda pos: SimpleNamespace(pos=pos.copy()))
        self.player = SimpleNamespace(pos=np.zeros(3), hp=100)

    def enemy(self, x):
        enemy = Enemy(SimpleNamespace(pos=np.array([x, 0., 0.]), animator=None))
        enemy.take_damage(100)
        return enemy

    def test_defeat_drops_300_gold_at_enemy_and_cannot_duplicate_drop(self):
        enemy = self.enemy(5)
        self.loot.drop(enemy)
        self.loot.drop(enemy)
        self.assertEqual(len(self.loot.drops), 1)
        np.testing.assert_array_equal(self.loot.drops[0].pos, [5, .25, 0])
        self.assertEqual(self.loot.update(.1, self.player), ([], 0))
        self.player.pos[0] = 5
        picked, amount = self.loot.update(.1, self.player)
        self.assertEqual(len(picked), 1)
        self.assertEqual(amount, 300)
        self.assertIn("+300", self.loot.notice)
        self.assertEqual(self.loot.update(.1, self.player), ([], 0))

    def test_multiple_pickups_total_correctly_and_notice_expires(self):
        self.loot.drop(self.enemy(1))
        self.loot.drop(self.enemy(-1))
        picked, amount = self.loot.update(.1, self.player)
        self.assertEqual((len(picked), amount), (2, 600))
        self.assertFalse(self.loot.drops)
        self.loot.update(2.1, self.player)
        self.assertEqual(self.loot.notice, "")

    def test_boss_and_mob_rewards_are_preserved_and_added_correctly(self):
        boss = self.enemy(1)
        boss.boss = True
        self.loot.drop(boss)
        self.loot.drop(self.enemy(-1))
        self.assertEqual([inst.gold_amount for inst in self.loot.drops], [1000, 300])
        picked, amount = self.loot.update(.1, self.player)
        self.assertEqual((len(picked), amount), (2, 1300))
        self.assertEqual(self.loot.update(.1, self.player), ([], 0))

    def test_living_enemy_and_dead_player_cannot_generate_or_collect_rewards(self):
        enemy = self.enemy(0)
        enemy.hp = 100
        self.loot.drop(enemy)
        self.assertFalse(self.loot.drops)
        enemy.hp = 0
        self.loot.drop(enemy)
        self.player.hp = 0
        self.assertEqual(self.loot.update(.1, self.player), ([], 0))
        self.assertEqual(len(self.loot.drops), 1)


if __name__ == "__main__":
    unittest.main()
