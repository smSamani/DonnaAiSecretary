import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.memory.context_resolver import ContextResolver

def main():
    resolver = ContextResolver()
    class WM:
        active_company = "Steel Door"
        
    wm = WM()
    
    print("--- Explicit Company beats Active Context ---")
    res = resolver.resolve(explicit_company="Driving Test", working_memory=wm)
    print(f"Active: Steel Door | Explicit: Driving Test -> Resolved: {res.company} (Source: {res.source})")
    
    print("\n--- Reply Context beats Generic Active Context ---")
    res = resolver.resolve(reply_company="Meta", working_memory=wm)
    print(f"Active: Steel Door | Reply: Meta -> Resolved: {res.company} (Source: {res.source})")
    
    print("\n--- Ambiguous target requires clarification ---")
    res = resolver.resolve(explicit_company=None, working_memory=wm, message_text="new application for them")
    print(f"Active: Steel Door | Text: 'new application for them' -> Needs Clarification: {res.needs_clarification}")

if __name__ == '__main__':
    main()
