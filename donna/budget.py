"""Bounded cost estimate and usage accounting. All prices are operator-supplied settings,
not verified provider prices; the estimate is a heuristic ceiling, not a guarantee."""
from __future__ import annotations

def estimate_tokens(text):
    # Heuristic: one token per two UTF-8 bytes. Over-counts typical English/Persian prose,
    # but unusual text (digits, emoji) can still exceed it; settlement uses reported usage.
    return (len((text or '').encode('utf-8'))+1)//2

def estimate_run_cost(input_text,instructions,max_turns,max_output,in_price,out_price,tool_schema_tokens=3000,tool_growth_tokens=3000):
    """USD to reserve for one run. Input is measured; each extra model turn is assumed to
    re-send the input plus `tool_growth_tokens` of accumulated tool output; every turn may
    emit up to `max_output` tokens. Prices are USD per million tokens."""
    turns=max(1,int(max_turns))
    base=estimate_tokens(input_text)+estimate_tokens(instructions)+tool_schema_tokens
    tokens_in=sum(base+k*tool_growth_tokens for k in range(turns))
    return (tokens_in*in_price+turns*max_output*out_price)/1_000_000

def usage_cost(usage,in_price,out_price):
    """Actual USD from SDK usage, or None when usage was not reported (zero tokens).
    Cached-input discounts are ignored, so this errs high."""
    i=getattr(usage,'input_tokens',0) or 0
    o=getattr(usage,'output_tokens',0) or 0
    if i+o<=0:return None
    return (i*in_price+o*out_price)/1_000_000
