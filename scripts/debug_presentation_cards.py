import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.presentation.note_cards import build_note_saved_card
from app.presentation.reminder_cards import build_missing_time_card
from app.presentation.error_cards import build_unsupported_action_card
from app.transport.telegram_delivery import TelegramDelivery

def print_card(card):
    class MockBot: pass
    delivery = TelegramDelivery(MockBot())
    print("="*40)
    print(delivery._format_card(card))
    print("="*40)
    print()

def main():
    print("--- Note Card ---")
    print_card(build_note_saved_card("OpenAI", "AI Engineer", is_new=True))

    print("--- Clarification Card ---")
    print_card(build_missing_time_card("Interview preparation"))

    print("--- Error Card ---")
    print_card(build_unsupported_action_card())

if __name__ == '__main__':
    main()
