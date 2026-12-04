import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Dog, Player
from skills import Combat, Enemy, skill_stats


def instance(pos):
    anim = Mock()
    anim.has.return_value = False
    return SimpleNamespace(pos=np.array(pos, float), heading=0., animator=anim)


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.player = Player(instance([0, 0, 0]))
        self.dog = Dog(instance([10, 0, 0]), [10, 0, 0])
        self.enemies = []
        self.reward = Mock()
        self.combat = Combat(self.player, self.dog, self.enemies, on_defeat=self.reward)

    def enemy(self, pos, hp=100):
        enemy = Enemy(instance(pos), hp)
        self.enemies.append(enemy)
        return enemy

    def test_dash_travels_fixed_distance_and_cannot_restart_mid_dash(self):
        self.assertTrue(self.combat.cast_dash())
        self.combat.update_player(0.1)
        self.assertFalse(self.combat.cast_dash())
        self.combat.update_player(1)
        np.testing.assert_allclose(self.player.pos, [0, 0, 4])
        self.assertFalse(self.combat.dashing)

    def test_dash_sweeps_through_large_frame_and_hits_only_first_enemy_once(self):
        first = self.enemy([0, 0, 2])
        second = self.enemy([0, 0, 3.5])
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertLess(self.player.pos[2], 1.251)
        self.assertEqual(first.hp, 80)
        self.assertEqual(second.hp, 100)
        self.combat.update_player(1)
        self.assertEqual(first.hp, 80)

    def test_dash_stops_at_walls_and_friendly_entities_without_damage(self):
        self.combat.colliders = [("box", np.array([-1., 2.]), np.array([1., 2.1]), 2.)]
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertLess(self.player.pos[2], 1.651)
        self.player.pos[:] = 0
        self.combat.colliders = []
        self.dog.pos[:] = [0, 0, 2]
        self.combat.update_cooldowns(2)
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertLess(self.player.pos[2], 1.351)
        self.reward.assert_not_called()

    def test_dog_selects_nearest_alive_enemy_in_its_range(self):
        far = self.enemy([10, 0, 5])
        nearest = self.enemy([10, 0, 2])
        dead = self.enemy([10, 0, 1])
        dead.hp = 0
        self.assertTrue(self.combat.cast_dog())
        self.assertIs(self.combat.target, nearest)
        self.assertFalse(self.combat.cast_dog())
        self.combat.update_dog(1)
        self.assertEqual(nearest.hp, 75)
        self.assertEqual(far.hp, 100)
        self.assertIsNone(self.combat.target)
        self.assertEqual(self.dog.state, "FOLLOW")

    def test_dog_range_upgrade_and_no_target_behavior(self):
        enemy = self.enemy([10, 0, 9])
        self.assertFalse(self.combat.cast_dog())
        self.player.skill_levels["dog_bash_upgrade"] = 1
        self.assertTrue(self.combat.cast_dog())
        self.combat.update_dog(1)
        self.assertEqual(enemy.hp, 65)

    def test_dog_is_blocked_by_wall_without_damaging_target(self):
        enemy = self.enemy([10, 0, 4])
        self.combat.colliders = [("box", np.array([9., 1.]), np.array([11., 1.1]), 2.)]
        self.combat.cast_dog()
        self.combat.update_dog(1)
        self.assertEqual(enemy.hp, 100)
        self.assertIsNone(self.combat.target)

    def test_defeat_reward_is_once_and_training_enemy_respawns(self):
        enemy = self.enemy([0, 0, 2], hp=20)
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertEqual(enemy.hp, 0)
        self.reward.assert_called_once_with(enemy)
        self.combat._damage(enemy, 100)
        self.reward.assert_called_once()
        enemy.update(4.99)
        self.assertEqual(enemy.hp, 0)
        enemy.update(0.02)
        self.assertEqual(enemy.hp, 20)

    def test_cancel_and_dead_player_cannot_cast(self):
        self.enemy([10, 0, 2])
        self.combat.cast_dash()
        self.combat.cast_dog()
        self.combat.cancel()
        self.assertFalse(self.combat.dashing)
        self.assertIsNone(self.combat.target)
        self.player.take_damage(100)
        self.assertFalse(self.combat.cast_dash())
        self.assertFalse(self.combat.cast_dog())

    def test_both_stats_improve_with_skill_level(self):
        self.assertEqual(skill_stats("dash_upgrade", 10), (9., 120))
        self.assertEqual(skill_stats("dog_bash_upgrade", 10), (18., 125))

    def test_dash_upgrade_applies_extra_reach_and_damage_to_the_attack(self):
        enemy = self.enemy([0, 0, 4.8])
        self.player.skill_levels["dash_upgrade"] = 2
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertGreater(self.player.pos[2], 4)
        self.assertEqual(enemy.hp, 60)

    def test_dash_two_second_cooldown_starts_on_successful_cast(self):
        self.combat.cast_dash()
        self.combat.update_player(1)
        self.assertEqual(self.combat.dash_cooldown, 2)
        self.combat.update_cooldowns(1.99)
        self.assertFalse(self.combat.cast_dash())
        self.combat.update_cooldowns(.01)
        self.assertTrue(self.combat.cast_dash())

    def test_dog_ten_second_cooldown_does_not_start_without_target(self):
        self.assertFalse(self.combat.cast_dog())
        self.assertEqual(self.combat.dog_cooldown, 0)
        self.enemy([10, 0, 2])
        self.combat.cast_dog()
        self.combat.update_dog(1)
        self.combat.update_cooldowns(9.99)
        self.assertFalse(self.combat.cast_dog())
        self.combat.update_cooldowns(.01)
        self.assertTrue(self.combat.cast_dog())

    def test_cancel_preserves_cooldown_death_freezes_and_reset_clears_it(self):
        self.enemy([10, 0, 2])
        self.combat.cast_dash()
        self.combat.cast_dog()
        self.combat.cancel()
        self.assertEqual((self.combat.dash_cooldown, self.combat.dog_cooldown), (2, 10))
        self.player.take_damage(100)
        self.combat.update_cooldowns(20)
        self.assertEqual((self.combat.dash_cooldown, self.combat.dog_cooldown), (2, 10))
        self.combat.reset_cooldowns()
        self.assertEqual((self.combat.dash_cooldown, self.combat.dog_cooldown), (0, 0))


if __name__ == "__main__":
    unittest.main()
