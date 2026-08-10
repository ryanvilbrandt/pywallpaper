"""Small assertion for wx-owned operations."""

import wx


def require_gui_thread(operation: str = "wx operation") -> None:
    """Reject a GUI-only operation invoked from a foreign thread."""
    if not wx.IsMainThread():
        raise RuntimeError(f"{operation} must run on the wx main thread")
