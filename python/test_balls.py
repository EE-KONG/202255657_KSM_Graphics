import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Dog, Player
from main import Game
from physics import Ball
from scene import SphereModel


class BallTests(unittest.TestCase):
    def setUp(self):
        animator = Mock()
        animator.has.return_value = False
        self.game = Game.__new__(Game)
        self.game.player = Player(SimpleNamespace(pos=np.zeros(3), heading=0, animator=animator))
        self.game.dog = Dog(SimpleNamespace(pos=np.array([1., 0., 0.]), heading=0,
                                             animator=Mock()), home=(1, 0, 0))
        self.game.ball_model = SphereModel(Ball.RADIUS, (0.85, 0.08, 0.06))
        self.game.balls = []
        self.game.everything = []
        self.game.conversation = None
        self.game.walk_target = None
        self.game.npc_animators = []
        self.game.scene = SimpleNamespace(colliders=[])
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

    def test_dialogue_and_game_over_cannot_spawn_balls(self):
        self.game.conversation = object()
        self.game.throw()
        self.game.conversation = None
        self.game.player.take_damage(100)
        self.game.throw()
        self.assertEqual(self.game.balls, [])

    def test_balls_expire_individually_after_seven_and_a_half_seconds(self):
        first = self.game.throw()
        self.game.update(7.0, np.zeros(3), False)
        second = self.game.throw()
        self.game.update(0.49, np.zeros(3), False)
        self.assertIn(first, self.game.balls)
        self.game.update(0.01, np.zeros(3), False)
        self.assertNotIn(first, self.game.balls)
        self.assertNotIn(first.inst, self.game.everything)
        self.assertIn(second, self.game.balls)
        self.assertIn(second.inst, self.game.everything)
        self.game.update(7.0, np.zeros(3), False)
        self.assertEqual(self.game.balls, [])
        self.assertEqual(self.game.everything, [])


if __name__ == "__main__":
    unittest.main()
