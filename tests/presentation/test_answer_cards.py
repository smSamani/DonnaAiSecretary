import unittest
from app.presentation.answer_cards import (
    build_answer_card,
    build_no_memory_card,
    build_ambiguous_company_card
)

class TestAnswerCards(unittest.TestCase):
    def test_build_answer_card_full(self):
        card = build_answer_card(
            company="Steel Door Company Limited",
            what_we_know="The application handler is out of office.",
            contact_name="Jordan",
            contact_phone="01785 526016",
            open_reminder="Follow up Monday"
        )
        self.assertEqual(card.title, "📌 Steel Door Company Limited")
        self.assertEqual(len(card.sections), 3)
        self.assertEqual(card.sections[0].title, "What we know")
        self.assertEqual(card.sections[1].title, "Contact")
        self.assertEqual(card.sections[1].content, "Jordan\n01785 526016")
        self.assertEqual(card.sections[2].title, "Open reminder")
        
    def test_build_no_memory_card(self):
        card = build_no_memory_card("Unknown Corp")
        self.assertEqual(card.title, "📌 Unknown Corp")
        self.assertIn("don't have any saved notes", card.sections[0].content)

    def test_build_ambiguous_company_card(self):
        card = build_ambiguous_company_card("Did you mean A or B?")
        self.assertEqual(card.title, "❓ Which company?")
        self.assertEqual(card.sections[0].content, "Did you mean A or B?")

if __name__ == '__main__':
    unittest.main()
