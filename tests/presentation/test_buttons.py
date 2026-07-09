import unittest

try:
    from app.presentation.buttons import build_interrupt_keyboard, build_reminder_keyboard, build_job_context_keyboard
    import aiogram
    AIOGRAM_AVAILABLE = True
except ImportError:
    AIOGRAM_AVAILABLE = False

@unittest.skipUnless(AIOGRAM_AVAILABLE, "aiogram not installed")
class TestButtons(unittest.TestCase):
    def test_build_interrupt_keyboard(self):
        kb = build_interrupt_keyboard("t1")
        self.assertEqual(len(kb), 1)
        self.assertEqual(kb[0][0].callback_data, "agent:int:confirm:t1")
        self.assertEqual(kb[0][1].callback_data, "agent:int:cancel:t1")

    def test_build_reminder_keyboard(self):
        kb = build_reminder_keyboard("r1")
        self.assertEqual(len(kb), 2)
        self.assertEqual(kb[0][0].callback_data, "agent:rem:done:r1")
        self.assertEqual(kb[1][0].callback_data, "agent:rem:edit_time:r1")
        
    def test_build_job_context_keyboard(self):
        kb = build_job_context_keyboard("j1")
        self.assertEqual(len(kb), 1)
        self.assertEqual(kb[0][0].callback_data, "agent:ctx:job:j1")

if __name__ == '__main__':
    unittest.main()
