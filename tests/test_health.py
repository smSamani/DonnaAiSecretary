import unittest
from app.health import get_health_status

class TestHealth(unittest.TestCase):
    def test_health_response_is_minimal_and_safe(self):
        response = get_health_status()
        
        self.assertIn("status", response)
        self.assertEqual(response["status"], "ok")
        
        self.assertIn("service", response)
        self.assertEqual(response["service"], "jobhunting-ai-secretary-v3")
        
        for key, value in response.items():
            k_lower = str(key).lower()
            v_lower = str(value).lower()
            
            # Key checks
            self.assertNotIn("token", k_lower)
            self.assertNotIn("secret", k_lower)
            self.assertNotIn("url", k_lower)
            self.assertNotIn("password", k_lower)
            
            # Value checks
            if v_lower != "jobhunting-ai-secretary-v3":
                self.assertNotIn("token", v_lower)
                self.assertNotIn("secret", v_lower)
                self.assertNotIn("url", v_lower)
                self.assertNotIn("password", v_lower)

if __name__ == "__main__":
    unittest.main()
