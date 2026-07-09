import unittest
from app.presentation.note_cards import build_note_saved_card, build_clarification_required_card

class TestNoteCards(unittest.TestCase):
    def test_build_note_saved_card_new(self):
        card = build_note_saved_card(
            company="Google",
            role="Software Engineer",
            is_new=True
        )
        self.assertEqual(card.title, "📝 Application note saved")
        self.assertEqual(len(card.sections), 3)
        self.assertEqual(card.sections[0].title, "Company")
        self.assertEqual(card.sections[0].content, "Google")
        self.assertEqual(card.sections[1].title, "Role")
        self.assertEqual(card.sections[1].content, "Software Engineer")
        self.assertEqual(card.sections[2].title, "Memory updated")
        self.assertEqual(card.sections[2].content, "Saved as a new application for future recall.")
        
    def test_build_note_saved_card_existing(self):
        card = build_note_saved_card(
            company="Meta",
            is_new=False
        )
        self.assertEqual(len(card.sections), 2)
        self.assertEqual(card.sections[1].content, "Saved as an update to an existing application.")

    def test_build_note_saved_card_correction(self):
        card = build_note_saved_card(
            company="Apple",
            is_correction=True
        )
        self.assertEqual(card.title, "📝 Correction saved")
        self.assertEqual(card.sections[1].content, "Application record corrected.")
        
    def test_build_note_saved_card_warnings(self):
        card = build_note_saved_card(
            company="Amazon",
            warnings="Company name seems ambiguous."
        )
        self.assertEqual(len(card.sections), 3)
        self.assertEqual(card.sections[1].title, "Warnings")
        self.assertEqual(card.sections[1].content, "Company name seems ambiguous.")

    def test_build_clarification_required_card(self):
        card = build_clarification_required_card("Which company?")
        self.assertEqual(card.title, "❓ Clarification Required")
        self.assertEqual(card.sections[0].content, "Which company?")

if __name__ == '__main__':
    unittest.main()
