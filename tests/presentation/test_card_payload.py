import unittest
from app.presentation.buttons import ButtonSpec
from app.presentation.cards import CardPayload, CardSection

class TestCardPayload(unittest.TestCase):
    def test_button_validation(self):
        b1 = ButtonSpec(text="Ok", callback_data="agent:test")
        self.assertTrue(b1.validate())
        
        b2 = ButtonSpec(text="Ok", callback_data="other:test")
        self.assertFalse(b2.validate()) # must start with agent:
        
        b3 = ButtonSpec(text="", callback_data="agent:test")
        self.assertFalse(b3.validate())
        
        long_data = "agent:" + "a" * 60
        b4 = ButtonSpec(text="Long", callback_data=long_data)
        self.assertFalse(b4.validate()) # too long

    def test_card_payload_creation(self):
        card = CardPayload(
            title="My Card",
            subtitle="Subtitle",
            sections=[
                CardSection(title="Sec 1", content="Content 1")
            ],
            buttons=[
                [ButtonSpec(text="A", callback_data="agent:a")]
            ]
        )
        self.assertEqual(card.title, "My Card")
        self.assertEqual(len(card.sections), 1)

if __name__ == '__main__':
    unittest.main()
