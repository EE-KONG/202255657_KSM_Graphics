"""Run with: python -m unittest test_shop"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Player
from main import Game
from shop import ITEMS, Shop


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.player = SimpleNamespace(WALK=Player.WALK, SPRINT=Player.SPRINT,
                                      THROW_SPEED=Player.THROW_SPEED)

    def test_purchase_applies_both_effects_and_deducts_prices(self):
        self.shop.purchase("shoes", self.player)
        self.shop.purchase("ball", self.player)
        self.assertEqual(self.shop.gold, 200 - sum(item.price for item in ITEMS))
        self.assertAlmostEqual(self.player.WALK, Player.WALK * 1.25)
        self.assertAlmostEqual(self.player.SPRINT, Player.SPRINT * 1.25)
        self.assertAlmostEqual(self.player.THROW_SPEED[0], Player.THROW_SPEED[0] * 1.4)
        self.assertEqual(self.player.THROW_SPEED[1], Player.THROW_SPEED[1])

    def test_duplicate_purchase_cannot_charge_or_stack_effect(self):
        self.shop.purchase("shoes", self.player)
        gold, speed = self.shop.gold, self.player.WALK
        self.shop.purchase("shoes", self.player)
        self.assertEqual((self.shop.gold, self.player.WALK), (gold, speed))

    def test_insufficient_funds_and_unknown_item_do_not_mutate_state(self):
        self.shop.gold = 49
        self.shop.purchase("shoes", self.player)
        self.shop.purchase("unknown", self.player)
        self.assertEqual(self.shop.gold, 49)
        self.assertFalse(self.shop.owned)
        self.assertEqual(self.player.WALK, Player.WALK)

    def test_exact_balance_and_separate_player_sessions(self):
        self.shop.gold = 50
        self.shop.purchase("shoes", self.player)
        self.assertEqual(self.shop.gold, 0)
        self.assertEqual(Player.WALK, 2.2)
        self.assertFalse(Shop().owned)


class ShopInteractionTests(unittest.TestCase):
    def setUp(self):
        self.game = Game.__new__(Game)
        self.game.player = SimpleNamespace(pos=np.zeros(3), inst=SimpleNamespace(heading=0),
                                           WALK=Player.WALK, SPRINT=Player.SPRINT,
                                           THROW_SPEED=Player.THROW_SPEED)
        self.game.dialogue_panel = Mock()
        self.game.sound = Mock()
        self.game.shop = Shop()
        self.npc = SimpleNamespace(name="character-female-b", pos=np.array([1., 0., 0.]))
        self.game.start_conversation(self.npc)

    def click_action(self, action):
        self.game.dialogue_panel.action_at.return_value = action
        self.game.click(0, 0)

    def test_choice_purchase_back_and_close(self):
        self.click_action("shop")
        self.assertTrue(self.game.shop_open)
        self.click_action("buy:shoes")
        self.assertEqual(self.game.shop.owned, {"shoes"})
        self.click_action("back")
        self.assertFalse(self.game.shop_open)
        self.click_action("close")
        self.assertIsNone(self.game.conversation)

    def test_background_click_stays_modal_and_reopening_keeps_purchases(self):
        self.click_action(None)
        self.assertIs(self.game.conversation, self.npc)
        np.testing.assert_array_equal(self.game.move_input({}), np.zeros(3))
        self.click_action("shop")
        self.click_action("buy:ball")
        self.game.close_conversation()
        self.game.start_conversation(self.npc)
        self.assertFalse(self.game.shop_open)
        self.assertIn("ball", self.game.shop.owned)


if __name__ == "__main__":
    unittest.main()
