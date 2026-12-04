"""Run with: python -m unittest test_shop"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from actors import Player
from main import Game, NPC_DIALOGUES
from shop import ITEMS, SKILL_ITEMS, Shop


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.player = SimpleNamespace(WALK=Player.WALK, SPRINT=Player.SPRINT,
                                      skill_levels={"dash_upgrade": 0, "dog_bash_upgrade": 0},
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

    def test_merchant_catalog_rejects_another_merchants_item(self):
        shop = Shop(items=SKILL_ITEMS)
        shop.purchase("ball", self.player)
        self.assertEqual(shop.gold, 200)
        self.assertFalse(shop.owned)
        self.assertEqual(self.player.THROW_SPEED, Player.THROW_SPEED)

    def test_skills_cost_100_more_each_level_and_stop_at_ten(self):
        shop = Shop(gold=12000, items=SKILL_ITEMS)
        for item in SKILL_ITEMS:
            for level in range(10):
                self.assertEqual(shop.price(item), (level + 1) * 100)
                shop.purchase(item.id, self.player)
                self.assertEqual(self.player.skill_levels[item.id], level + 1)
            balance = shop.gold
            self.assertIn("최대", shop.purchase(item.id, self.player))
            self.assertEqual(shop.gold, balance)
        self.assertEqual(shop.gold, 1000)

    def test_insufficient_skill_funds_preserve_both_levels_and_balance(self):
        shop = Shop(items=SKILL_ITEMS)
        shop.purchase("dash_upgrade", self.player)
        shop.purchase("dash_upgrade", self.player)
        self.assertEqual(shop.gold, 100)
        self.assertEqual(shop.levels["dash_upgrade"], 1)
        self.assertEqual(self.player.skill_levels["dash_upgrade"], 1)
        self.assertEqual(self.player.skill_levels["dog_bash_upgrade"], 0)


class ShopInteractionTests(unittest.TestCase):
    def setUp(self):
        self.game = Game.__new__(Game)
        self.game.player = SimpleNamespace(pos=np.zeros(3), inst=SimpleNamespace(heading=0),
                                           hp=100,
                                           skill_levels={"dash_upgrade": 0, "dog_bash_upgrade": 0},
                                           WALK=Player.WALK, SPRINT=Player.SPRINT,
                                           THROW_SPEED=Player.THROW_SPEED)
        self.game.dialogue_panel = Mock()
        self.game.sound = Mock()
        self.game.combat = Mock()
        self.game.statue = None
        self.game.shops = {name: Shop(items=dialogue["items"])
                           for name, dialogue in NPC_DIALOGUES.items()}
        self.game.conversation = None
        self.npc = SimpleNamespace(name="character-female-b", pos=np.array([1., 0., 0.]))
        self.other_npc = SimpleNamespace(name="character-female-c", pos=np.array([3., 0., 0.]))
        self.game.scene = SimpleNamespace(props=[self.other_npc, self.npc])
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
        self.click_action("buy:shoes")
        self.game.close_conversation()
        self.game.start_conversation(self.npc)
        self.assertFalse(self.game.shop_open)
        self.assertIn("shoes", self.game.shop.owned)

    def test_merchants_keep_separate_balance_catalog_and_purchase_history(self):
        self.click_action("shop")
        self.click_action("buy:shoes")
        first_shop = self.game.shop
        self.assertEqual([item.id for item in first_shop.items], ["shoes", "ball"])
        self.click_action("buy:ball")
        self.game.close_conversation()
        self.game.start_conversation(self.other_npc)
        self.assertIsNot(self.game.shop, first_shop)
        self.assertEqual(self.game.shop.gold, 200)
        self.assertFalse(self.game.shop.owned)
        self.assertEqual([item.id for item in self.game.shop.items],
                         ["dash_upgrade", "dog_bash_upgrade"])
        self.click_action("shop")
        self.click_action("buy:dash_upgrade")
        self.assertEqual(self.game.shop.gold, 100)
        self.assertEqual(self.game.shop.levels["dash_upgrade"], 1)
        self.assertEqual(first_shop.gold, 70)
        self.assertEqual(first_shop.owned, {"shoes", "ball"})

    def test_interact_chooses_nearest_and_ignores_input_during_dialogue(self):
        self.game.close_conversation()
        self.game.interact()
        self.assertIs(self.game.conversation, self.npc)
        self.game.player.pos[:] = self.other_npc.pos
        self.game.interact()
        self.assertIs(self.game.conversation, self.npc)

    def test_interaction_range_and_distance_order(self):
        self.game.close_conversation()
        self.game.player.pos[:] = (8., 0., 0.)
        self.assertEqual(self.game.nearby_npcs(), [self.other_npc])
        self.game.interact()
        self.assertIs(self.game.conversation, self.other_npc)
        self.game.close_conversation()
        self.game.player.pos[:] = (8.01, 0., 0.)
        self.assertEqual(self.game.nearby_npcs(), [])
        self.game.interact()
        self.game.start_conversation(self.npc)
        self.assertIsNone(self.game.conversation)


if __name__ == "__main__":
    unittest.main()
