"""Currency and numeric formatting helpers for Indian financial conventions."""

from __future__ import annotations

import math
from typing import Optional


def format_inr(amount: Optional[float], include_decimals: bool = False) -> str:
    """Format a numeric amount in Indian Rupee (INR) numbering format (e.g. ₹12,50,000)."""
    if amount is None or (isinstance(amount, float) and (math.isnan(amount) or math.isinf(amount))):
        return "N/A"

    sign = "-" if amount < 0 else ""
    abs_val = abs(float(amount))

    if include_decimals:
        formatted = f"{abs_val:.2f}"
        int_part, dec_part = formatted.split(".")
    else:
        int_part = str(int(round(abs_val)))
        dec_part = ""

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        remaining = int_part[:-3]
        groups = []
        while len(remaining) > 2:
            groups.append(remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.append(remaining)
        grouped = ",".join(reversed(groups)) + "," + last_three

    if include_decimals:
        return f"{sign}₹{grouped}.{dec_part}"
    return f"{sign}₹{grouped}"


def format_inr_ascii(amount: Optional[float], include_decimals: bool = False) -> str:
    """Format INR using 'INR ' prefix for PDF/fonts that do not render the Rupee glyph cleanly."""
    formatted = format_inr(amount, include_decimals=include_decimals)
    return formatted.replace("₹", "INR ")


def format_percentage(value: Optional[float], decimals: int = 2) -> str:
    """Format a percentage value cleanly."""
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return "N/A"
    return f"{value:.{decimals}f}%"
