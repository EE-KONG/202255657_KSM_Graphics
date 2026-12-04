import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Dog, Player
from main import Game
from physics import Ball
from scene import SphereModel
from skills import Combat, Enemy
from loot import GoldLoot


class BallTests(unittest.TestCase):
    def setUp(self):
        animator = Mock()
        animator.has.return_value = False
        self.game = Game.__new__(Game)
        self.game.player = Player(SimpleNamespace(pos=np.zeros(3), heading=0, animator=animator))
        # Isolate projectile/capacity tests from the separately verified firing delay.
        self.game.player.THROW_COOLDOWN = 0.0
        self.game.dog = Dog(SimpleNamespace(pos=np.array([1., 0., 0.]), heading=0,
                                             animator=Mock()), home=(1, 0, 0))
        self.game.ball_model = SphereModel(Ball.RADIUS, (0.85, 0.08, 0.06))
        self.game.balls = []
        self.game.everything = []
        self.game.conversation = None
        self.game.walk_target = None
        self.game.npc_animators = []
        self.game.scene = SimpleNamespace(colliders=[])
        self.game.enemies = []
        self.game.combat = Combat(self.game.player, self.game.dog, [])
        self.game.encounter = Mock()
        self.game.loot = GoldLoot(Mock())
        self.game.sound = Mock()
        self.game.cam = Mock()
        self.game.cam.forward_xz.return_value = np.array([0., 0., 1.])

    def test_successive_throws_preserve_existing_balls_and_share_only_the_mesh(self):
        first = self.game.throw()
        first.update(0.1, [])
        old_pos, old_velocity = first.pos.copy(), first.vel.copy()
        self.game.player.inst.pos[:] = (3, 0, 0)
        second = self.game.throw(np.array([1., 0., 0.]))
        self.assertIsNot(first, second)
        self.assertIsNot(first.inst, second.inst)
        self.assertIs(first.inst.model, second.inst.model)
        np.testing.assert_array_equal(first.pos, old_pos)
        np.testing.assert_array_equal(first.vel, old_velocity)
        self.assertEqual(self.game.balls, [first, second])
        self.assertEqual(self.game.everything, [first.inst, second.inst])
        self.game.update(0.1, np.zeros(3), False)
        self.assertFalse(np.array_equal(first.pos, old_pos))
        self.assertGreater(second.pos[0], 3)

    def test_every_ball_keeps_its_bounce_sound(self):
        for _ in range(3):
            ball = self.game.throw()
            ball.pos[:] = (0, Ball.RADIUS, 0)
            ball.vel[:] = (0, -5, 0)
        self.game.update(0.1, np.zeros(3), False)
        self.assertEqual(self.game.sound.play.call_count, 3)

    def test_fetch_is_locked_but_dog_still_notices_player(self):
        self.game.throw()
        self.assertEqual(self.game.dog.state, "WANDER")
        self.assertIsNone(self.game.dog.ball)
        self.game.dog.update(0.1, self.game.player.pos)
        self.assertEqual(self.game.dog.state, "NOTICE")

    def test_firing_delay_blocks_spending_and_spawning_until_one_and_a_half_seconds(self):
        self.game.player.THROW_COOLDOWN = Player.THROW_COOLDOWN
        self.assertEqual(Player.THROW_COOLDOWN, 1.5)
        self.assertIsNotNone(self.game.throw())
        self.assertIsNone(self.game.throw())
        self.assertEqual(self.game.player.ammo, 14)
        self.assertEqual(len(self.game.balls), 1)
        self.game.update(1.49, np.zeros(3), False)
        self.assertIsNone(self.game.throw())
        self.game.update(.01, np.zeros(3), False)
        self.assertIsNotNone(self.game.throw())
        self.assertEqual(self.game.player.ammo, 13)
        self.assertEqual(len(self.game.balls), 2)

    def test_dialogue_and_game_over_cannot_spawn_balls(self):
        self.game.conversation = object()
        self.game.throw()
        self.game.conversation = None
        self.game.player.take_damage(100)
        self.game.throw()
        self.assertEqual(self.game.balls, [])
        self.assertEqual(self.game.player.ammo, 15)

    def test_fifteen_shots_then_five_seconds_refills_the_magazine(self):
        for _ in range(15):
            self.assertIsNotNone(self.game.throw())
        self.assertEqual(self.game.player.ammo, 0)
        self.assertIsNone(self.game.throw())
        self.assertEqual(len(self.game.balls), 15)
        self.game.update(4.99, np.zeros(3), False)
        self.assertEqual(self.game.player.ammo, 0)
        self.game.update(0.01, np.zeros(3), False)
        self.assertEqual(self.game.player.ammo, 15)
        self.assertIsNotNone(self.game.throw())
        self.assertEqual(self.game.player.ammo, 14)

    def test_balls_expire_individually_after_three_seconds(self):
        first = self.game.throw()
        self.game.update(2.5, np.zeros(3), False)
        second = self.game.throw()
        self.game.update(0.49, np.zeros(3), False)
        self.assertIn(first, self.game.balls)
        self.game.update(0.01, np.zeros(3), False)
        self.assertNotIn(first, self.game.balls)
        self.assertNotIn(first.inst, self.game.everything)
        self.assertIn(second, self.game.balls)
        self.assertIn(second.inst, self.game.everything)
        self.game.update(2.5, np.zeros(3), False)
        self.assertEqual(self.game.balls, [])
        self.assertEqual(self.game.everything, [])

    def target(self, x, hp=100):
        enemy = Enemy(SimpleNamespace(pos=np.array([x, 0., 0.]), animator=None), hp)
        return (enemy, np.array([x - .4, 0., -.4]), np.array([x + .4, 2., .4]))

    def projectile(self):
        ball = self.game.throw()
        ball.pos[:] = (0, 1, 0)
        ball.vel[:] = (40, 0, 0)
        return ball

    def test_fast_ball_hits_first_enemy_once_and_is_consumed(self):
        first, second = self.target(2, 20), self.target(3)
        reward = Mock()
        self.game.combat.on_defeat = reward
        ball = self.projectile()
        ball.update(.1, [], [second, first], self.game.combat._damage)
        self.assertEqual(first[0].hp, 0)
        self.assertEqual(second[0].hp, 100)
        self.assertTrue(ball.expired)
        ball.update(.1, [], [second, first], self.game.combat._damage)
        reward.assert_called_once_with(first[0])

    def test_dead_targets_are_ignored_and_boss_takes_damage(self):
        dead, boss = self.target(1, 0), self.target(3, 1000)
        self.projectile().update(.1, [], [dead, boss], self.game.combat._damage)
        self.assertEqual(boss[0].hp, 980)

    def test_ball_above_enemy_does_not_hit(self):
        target = self.target(2)
        ball = self.projectile()
        ball.pos[1] = 4
        ball.update(.1, [], [target], self.game.combat._damage)
        self.assertEqual(target[0].hp, 100)
        self.assertFalse(ball.expired)

    def test_wall_or_tree_before_enemy_blocks_ball_damage(self):
        for collider in (("box", np.array([1., -1.]), np.array([1.1, 1.]), 2.),
                         ("circle", np.array([1., 0.]), .2, 2.)):
            target = self.target(3)
            ball = self.projectile()
            ball.update(.1, [collider], [target], self.game.combat._damage)
            self.assertEqual(target[0].hp, 100)
            self.assertLess(ball.pos[0], 1)
            self.assertLess(ball.vel[0], 0)


class AmmoTests(unittest.TestCase):
    def setUp(self):
        self.player = Player(SimpleNamespace(pos=np.zeros(3), heading=0, animator=Mock()))

    def test_partial_progress_survives_additional_shots(self):
        self.player.consume_ammo()
        self.player.recharge_ammo(3)
        self.player.consume_ammo()
        self.assertEqual(self.player.ammo, 13)
        self.assertEqual(self.player.ammo_recharge_remaining, 2)
        self.player.recharge_ammo(2)
        self.assertEqual(self.player.ammo, 15)

    def test_full_magazine_does_not_bank_time_and_long_frame_refills_once(self):
        self.player.recharge_ammo(100)
        for _ in range(15):
            self.player.consume_ammo()
        self.assertEqual(self.player.ammo_recharge_remaining, 5)
        self.player.recharge_ammo(25)
        self.assertEqual(self.player.ammo, 15)
        self.assertEqual(self.player.ammo_recharge_elapsed, 0)
        self.player.consume_ammo()
        self.assertEqual(self.player.ammo_recharge_remaining, 5)

    def test_game_over_freezes_recharge_and_revive_refills_magazine(self):
        self.player.consume_ammo()
        self.player.recharge_ammo(4)
        self.player.take_damage(100)
        self.player.recharge_ammo(20)
        self.assertEqual(self.player.ammo, 14)
        self.assertEqual(self.player.ammo_recharge_elapsed, 4)
        self.assertFalse(self.player.consume_ammo())
        self.player.revive([0, 0, 0], 0)
        self.assertEqual(self.player.ammo, 15)
        self.assertEqual(self.player.ammo_recharge_elapsed, 0)


if __name__ == "__main__":
    unittest.main()
