from typing import Optional, Dict, Any
from dataclasses import dataclass

@dataclass
class ContextResolution:
    company: Optional[str] = None
    source: str = "none"
    needs_clarification: bool = False
    is_new_application: bool = False
    is_correction: bool = False

class ContextResolver:
    def resolve(
        self, 
        explicit_company: Optional[str] = None, 
        reply_company: Optional[str] = None,
        working_memory: Any = None, 
        message_text: Optional[str] = None
    ) -> ContextResolution:
        res = ContextResolution()
        
        msg_lower = (message_text or "").lower()
        if "jadid" in msg_lower or "new application" in msg_lower:
            res.is_new_application = True
            
        if "correction" in msg_lower or "wrong company" in msg_lower:
            res.is_correction = True
            
        if res.is_new_application or res.is_correction:
            if explicit_company:
                res.company = explicit_company
                res.source = "explicit_message"
            else:
                res.needs_clarification = True
                return res
        
        active_company = None
        if working_memory and hasattr(working_memory, "active_company"):
            active_company = working_memory.active_company

        if reply_company:
            res.company = reply_company
            res.source = "reply_context"
        elif explicit_company:
            res.company = explicit_company
            res.source = "explicit_message"
        elif active_company:
            res.company = active_company
            res.source = "working_memory"
        else:
            res.needs_clarification = True
            
        return res
        
    @staticmethod
    def resolve_company(extracted_company: Optional[str], active_company: Optional[str], reply_company: Optional[str] = None) -> tuple[Optional[str], str]:
        if reply_company:
            return reply_company, 'reply'
        if extracted_company and active_company:
            if extracted_company.lower() != active_company.lower():
                return extracted_company, 'conflict'
            return extracted_company, 'explicit'
        if extracted_company:
            return extracted_company, 'explicit'
        if active_company:
            return active_company, 'implicit'
        return None, 'ambiguous'
