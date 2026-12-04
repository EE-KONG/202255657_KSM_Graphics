import random
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Player
from encounter import Encounter, Mob, RoadNavigation


def instance(pos):
    return SimpleNamespace(pos=np.array(pos, float), heading=0., animator=Mock())


def navigation(colliders=()):
    road = SimpleNamespace(name="road-straight", aabb=lambda: (
        np.array([-30., 0., -30.]), np.array([30., 0., 30.])))
    return RoadNavigation([road], list(colliders))


class EncounterTests(unittest.TestCase):
    def setUp(self):
        self.navigation = navigation()
        self.player = Player(instance([0, 0, 0]))
        self.enemies = []
        self.encounter = Encounter(self.navigation, self.enemies,
                                   lambda pos, boss, index: Mob(instance(pos), boss, index),
                                   random.Random(7))

    def test_start_spawns_twenty_distinct_road_mobs_and_blocks_duplicate_start(self):
        self.assertTrue(self.encounter.start(self.player))
        self.assertEqual(len(self.enemies), 20)
        self.assertTrue(all(e.hp == 100 and not e.boss for e in self.enemies))
        self.assertEqual(len({tuple(e.pos) for e in self.enemies}), 20)
        for enemy in self.enemies:
            self.assertTrue(any(np.array_equal(enemy.pos, p) for p in self.navigation.nodes.values()))
            self.assertGreaterEqual(np.linalg.norm(enemy.pos - self.player.pos), 5)
        self.assertFalse(self.encounter.start(self.player))
        self.assertEqual(len(self.enemies), 20)

    def test_boss_only_spawns_after_all_twenty_die_and_never_duplicates(self):
        self.encounter.start(self.player)
        for enemy in self.enemies[:-1]:
            enemy.take_damage(100)
        self.encounter.update(0.01, self.player, Mock())
        self.assertEqual(self.encounter.stage, "WAVE")
        self.enemies[-1].take_damage(100)
        self.encounter.update(0.01, self.player, Mock())
        self.assertEqual(self.encounter.stage, "BOSS")
        bosses = [e for e in self.enemies if e.boss]
        self.assertEqual(len(bosses), 1)
        self.assertEqual(bosses[0].hp, 1000)
        self.encounter.update(0.01, self.player, Mock())
        self.assertEqual(len(self.enemies), 21)
        bosses[0].take_damage(1000)
        self.encounter.update(0.01, self.player, Mock())
        self.assertEqual(self.encounter.stage, "CLEARED")
        self.assertTrue(self.encounter.start(self.player))
        self.assertEqual(len(self.enemies), 20)

    def test_dead_mobs_never_revive_and_reset_preserves_shared_list(self):
        self.encounter.start(self.player)
        enemy = self.enemies[0]
        enemy.take_damage(100)
        enemy.update(100)
        self.assertEqual(enemy.hp, 0)
        shared = self.enemies
        removed = self.encounter.reset()
        self.assertEqual(len(removed), 20)
        self.assertIs(shared, self.enemies)
        self.assertEqual(self.enemies, [])
        self.assertEqual(self.encounter.stage, "IDLE")

    def test_patrol_detection_chase_and_return(self):
        mob = Mob(instance([0, 0, 0]), seed=1)
        self.player.pos[:] = [20, 0, 20]
        mob.update_ai(0.1, self.player, self.navigation, [mob], Mock())
        self.assertEqual(mob.state, "PATROL")
        self.assertTrue(mob.route)
        self.player.pos[:] = [4, 0, 0]
        before = mob.pos.copy()
        mob.update_ai(0.1, self.player, self.navigation, [mob], Mock())
        self.assertEqual(mob.state, "CHASE")
        self.assertGreater(mob.pos[0], before[0])
        mob.pos[:] = [5, 0, 0]
        self.player.pos[:] = [25, 0, 20]
        mob.update_ai(0.1, self.player, self.navigation, [mob], Mock())
        self.assertEqual(mob.state, "RETURN")

    def test_contact_damage_respects_cooldown_and_player_death(self):
        mob = Mob(instance([0, 0, 0]))
        self.player.pos[:] = [1, 0, 0]
        mob.update_ai(0.1, self.player, self.navigation, [mob], self.player.take_damage)
        self.assertEqual(self.player.hp, 90)
        mob.update_ai(0.1, self.player, self.navigation, [mob], self.player.take_damage)
        self.assertEqual(self.player.hp, 90)
        mob.update_ai(1., self.player, self.navigation, [mob], self.player.take_damage)
        self.assertEqual(self.player.hp, 80)
        self.player.take_damage(100)
        before = mob.pos.copy()
        mob.update_ai(1., self.player, self.navigation, [mob], self.player.take_damage)
        np.testing.assert_array_equal(before, mob.pos)

    def test_road_path_routes_around_obstacle_and_contact_attack_cannot_pass_wall(self):
        wall = ("box", np.array([-.2, -2.]), np.array([.2, 2.]), 2.)
        nav = navigation([wall])
        start, goal = np.array([-4., 0, 0]), np.array([4., 0, 0])
        self.assertFalse(nav.line_clear(start, goal, 0.4))
        route = nav.path(start, goal)
        self.assertTrue(route)
        self.assertTrue(all(nav.line_clear(a, b, 0.4) for a, b in zip(route, route[1:])))
        mob = Mob(instance([-.5, 0, 0]))
        self.player.pos[:] = [.5, 0, 0]
        attack = Mock()
        mob.update_ai(0.1, self.player, nav, [mob], attack)
        attack.assert_not_called()

    def test_no_roads_or_dead_player_cannot_start(self):
        encounter = Encounter(RoadNavigation([], []), [], Mock())
        self.assertFalse(encounter.start(self.player))
        self.player.take_damage(100)
        self.assertFalse(self.encounter.start(self.player))


if __name__ == "__main__":
    unittest.main()
