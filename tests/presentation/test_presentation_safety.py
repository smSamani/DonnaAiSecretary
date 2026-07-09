import unittest
from app.presentation.cards import CardPayload, CardSection
from app.presentation.note_cards import build_note_saved_card
from app.presentation.error_cards import build_safe_failure_card
from app.presentation.clarification_cards import build_ambiguous_company_card

class TestPresentationSafety(unittest.TestCase):
    def test_no_internal_words(self):
        bad_words = [
            "traceback", "stack trace", "raw sql", "checkpoint", 
            "graph node", "langgraph state", "semantic memory saved", 
            "debug", "v1"
        ]
        
        cards = [
            build_note_saved_card("Company A"),
            build_safe_failure_card(),
            build_ambiguous_company_card("Did you mean A or B?")
        ]
        
        for card in cards:
            text = f"{card.title} "
            if card.subtitle:
                text += f"{card.subtitle} "
            for s in card.sections:
                if s.title:
                    text += f"{s.title} "
                if s.content:
                    text += f"{s.content} "
            text = text.lower()
            
            for word in bad_words:
                self.assertNotIn(word, text, f"Found internal word '{word}' in card")

if __name__ == '__main__':
    unittest.main()
