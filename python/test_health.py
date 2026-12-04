import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Player
from main import Game


class HealthTests(unittest.TestCase):
    def setUp(self):
        inst = SimpleNamespace(pos=np.zeros(3), heading=0, animator=Mock())
        self.player = Player(inst)

    def test_initial_health_and_damage_clamp(self):
        self.assertEqual(self.player.hp, 100)
        self.player.take_damage(25)
        self.assertEqual(self.player.hp, 75)
        self.player.take_damage(-10)
        self.assertEqual(self.player.hp, 75)
        self.player.take_damage(1000)
        self.assertEqual(self.player.hp, 0)

    def test_healing_caps_at_maximum_and_cannot_revive(self):
        self.player.take_damage(40)
        self.player.heal(-20)
        self.assertEqual(self.player.hp, 60)
        self.player.heal(200)
        self.assertEqual(self.player.hp, 100)
        self.player.take_damage(100)
        self.player.heal(100)
        self.assertEqual(self.player.hp, 0)

    def test_death_blocks_gameplay_and_restart_restores_spawn_with_upgrades(self):
        game = Game.__new__(Game)
        game.player = self.player
        game.conversation = object()
        game.shop_open = True
        game.walk_target = np.ones(3)
        game.status_panel = Mock()
        game.scene = SimpleNamespace(data={"player": {"pos": [2, 0, 6], "rotY": 90}})
        game.cam = Mock()
        game.combat = Mock()
        game.combat.dashing = False
        game.combat.target = None
        game.encounter = Mock()
        game.loot = SimpleNamespace(notice="")
        game.shops = {"character-female-c": SimpleNamespace(gold=200)}
        game.reset_encounter = Mock()
        game.dog = Mock()
        ball = Mock()
        game.balls = [ball]
        self.player.WALK *= 1.25
        self.player.look_at = np.ones(3)
        self.player.emote = 2
        self.player.throw_cooldown = 1.5
        game.take_damage(100)
        self.assertTrue(game.game_over)
        self.assertIsNone(game.conversation)
        self.assertFalse(game.shop_open)
        self.assertIsNone(game.walk_target)
        np.testing.assert_array_equal(game.move_input({}), np.zeros(3))
        game.throw()
        game.interact()
        game.update(0.1, np.ones(3), True)
        game.dog.update.assert_not_called()
        ball.update.assert_not_called()
        game.status_panel.action_at.return_value = None
        game.click(0, 0)
        self.assertTrue(game.game_over)
        game.status_panel.action_at.return_value = "restart"
        game.click(0, 0)
        self.assertFalse(game.game_over)
        self.assertEqual(self.player.hp, 100)
        np.testing.assert_array_equal(self.player.pos, [2, 0, 6])
        self.assertAlmostEqual(self.player.inst.heading, np.pi / 2)
        self.assertAlmostEqual(self.player.WALK, Player.WALK * 1.25)
        self.assertIsNone(self.player.look_at)
        self.assertEqual(self.player.emote, 0)
        self.assertEqual(self.player.throw_cooldown, 0)


if __name__ == "__main__":
    unittest.main()
